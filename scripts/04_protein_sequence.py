#!/usr/bin/env python3
"""Fetch the UniProt sequence of a kit's protein, align it with the SEQRES of the structure, and map every residue
across PDB author, SEQRES (label) and UniProt numbering.

Usage: python scripts/04_protein_sequence.py <kit_dir> [--uniprot ACCESSION] [--min-identity 0.95]
       [--cache-dir DIR] [--force] [--verbose]

The script reads the `mutation` block written by scripts/03_design_mutation.py and the mmCIF file it refers to.
Author <-> label numbering is taken from `_pdbx_poly_seq_scheme`, which is authoritative; label <-> UniProt
numbering comes from a global alignment of the SEQRES with the full-length UniProt sequence. Every difference
between the two is recorded and classified, every ranked candidate is placed in all three numbering systems, and
the run aborts if a candidate does not map onto the UniProt residue of the same type, or if the two sequences are
too different to be the same protein. See doc/04_protein_sequence.md.
"""

import argparse
import io
import logging
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Final, List, Mapping, Optional, Sequence, Set, Tuple

import gemmi
import requests
from Bio import SeqIO
from Bio.Align import PairwiseAligner, substitution_matrices
from Bio.Seq import Seq
from Bio.SeqRecord import SeqRecord

from baxterlite import aminoacids as aa
from baxterlite import kitstate
from baxterlite.aminoacids import hgvs_protein
from baxterlite.cache import DEFAULT_CACHE, ResponseCache
from baxterlite.log import get_logger

SCRIPT: Final[str] = "scripts/04_protein_sequence.py"
LOGGER_NAME: Final[str] = "04_protein_sequence"
BLOCK: Final[str] = "protein"
MUTATION_BLOCK: Final[str] = "mutation"
MUTATION_SCRIPT: Final[str] = "scripts/03_design_mutation.py"
LIGAND_BLOCK: Final[str] = "ligand"
UNIPROT_FASTA: Final[str] = "work/protein_uniprot.fasta"
SEQRES_FASTA: Final[str] = "work/protein_seqres.fasta"
DEFAULT_MIN_IDENTITY: Final[float] = 0.95
HTTP_TIMEOUT: Final[float] = 60.0
CACHE_NAMESPACE: Final[str] = "uniprot"
UNIPROT_REST: Final[str] = "https://rest.uniprot.org/uniprotkb"
UNIPROT_ENTRY: Final[str] = "https://www.uniprot.org/uniprotkb"

# Alignment scoring: BLOSUM62 with EMBOSS-needle gap penalties inside the alignment and free end gaps, so that a
# construct that covers only part of the UniProt sequence costs nothing for the part it leaves out.
OPEN_GAP: Final[float] = -10.0
EXTEND_GAP: Final[float] = -0.5
END_GAP: Final[float] = 0.0

# Conflict classes, in the words the teacher documentation uses for them.
ENGINEERED: Final[str] = "engineered_mutation"
TAG: Final[str] = "expression_tag"
ARTEFACT: Final[str] = "cloning_artefact"
VARIANT: Final[str] = "sequence_variant"
MODIFIED: Final[str] = "modified_residue"
INSERTION: Final[str] = "insertion"
DELETION: Final[str] = "deletion"
NOT_IN_CONSTRUCT: Final[str] = "not_in_construct"
UNRESOLVED: Final[str] = "unresolved"
UNEXPLAINED: Final[str] = "unexplained_mismatch"
OTHER: Final[str] = "other_annotated"
CONFLICT_CLASSES: Final[Tuple[str, ...]] = (ENGINEERED, TAG, ARTEFACT, VARIANT, MODIFIED, INSERTION, DELETION,
                                            NOT_IN_CONSTRUCT, UNRESOLVED, UNEXPLAINED, OTHER)
N_TERMINAL: Final[str] = "N-terminal"
C_TERMINAL: Final[str] = "C-terminal"
INTERNAL: Final[str] = "internal"

# `_struct_ref_seq_dif.details` (lower case) -> conflict class; the first keyword found wins.
DETAILS_CLASSES: Final[Tuple[Tuple[str, str], ...]] = (
    ("engineered", ENGINEERED), ("mutation", ENGINEERED), ("expression tag", TAG), ("tag", TAG),
    ("cloning", ARTEFACT), ("linker", ARTEFACT), ("initiating methionine", ARTEFACT), ("leader", ARTEFACT),
    ("insertion", ARTEFACT), ("variant", VARIANT), ("conflict", VARIANT), ("remark 999", VARIANT),
    ("sequence details", VARIANT), ("microheterogeneity", VARIANT), ("deletion", DELETION),
    ("modified", MODIFIED), ("chromophore", MODIFIED))

# A UniProt FASTA header: `sp|P12345|NAME_ORG Protein name OS=Organism OX=562 GN=gene PE=1 SV=2`.
_HEADER_RE: Final[re.Pattern[str]] = re.compile(r"(?P<db>sp|tr)\|(?P<accession>[^|]+)\|(?P<entry_name>\S+)\s*"
                                                r"(?P<rest>.*)")
_FIELD_RE: Final[re.Pattern[str]] = re.compile(r"\b(?P<key>OS|OX|GN|PE|SV)=(?P<value>.*?)"
                                               r"(?=\s+(?:OS|OX|GN|PE|SV)=|$)")
_ACCESSION_RE: Final[re.Pattern[str]] = re.compile(r"[A-Z0-9]{6,10}(?:-\d+)?")


class MappingError(Exception):
    """The residue numbering cannot be established, or a candidate does not map where it should."""


class StructureError(Exception):
    """The structure file is missing or lacks what the mapping needs."""


class UniProtError(Exception):
    """The UniProt sequence could not be obtained."""


class InactiveAccession(UniProtError):
    """The accession is no longer an active UniProtKB entry; `replacements` are the entries it went to."""

    def __init__(self, accession: str, reason: str, replacements: List[str]) -> None:
        self.accession = accession
        self.reason = reason
        self.replacements = replacements
        targets = ", ".join(replacements) or "no other entry"
        super().__init__(f"UniProt {accession} is inactive ({reason.lower()}; replaced by {targets})")


# ---------------------------------------------------------------------------------------------------------------
# The structure: SEQRES, author numbering, database references
# ---------------------------------------------------------------------------------------------------------------

@dataclass
class SeqresResidue:
    """One residue of the SEQRES of the target chain, as `_pdbx_poly_seq_scheme` records it."""
    label_seq_id: int
    mon_id: str
    letter: str
    auth_seq_id: int
    auth_ins_code: Optional[str]
    observed: bool

    @property
    def author(self) -> str:
        return f"{self.auth_seq_id}{self.auth_ins_code or ''}"


@dataclass
class SeqDif:
    """One row of `_struct_ref_seq_dif`: where the depositors say the construct differs from the database."""
    label_seq_id: Optional[int]
    mon_id: Optional[str]
    db_mon_id: Optional[str]
    db_seq_num: Optional[int]
    details: str


@dataclass
class RefSegment:
    """One row of `_struct_ref_seq`: a stretch of SEQRES the depositors aligned to the database sequence."""
    label_begin: int
    label_end: int
    db_begin: int
    db_end: int


@dataclass
class Entity:
    """Everything the mmCIF file says about the target chain that the mapping needs."""
    pdb_id: str
    chain: str
    label_asym_id: str
    entity_id: str
    description: Optional[str]
    residues: List[SeqresResidue]
    accessions: List[Tuple[str, Optional[str]]] = field(default_factory=list)
    segments: Dict[str, List[RefSegment]] = field(default_factory=dict)
    seq_dif: List[SeqDif] = field(default_factory=list)
    source_organism: Dict[str, Any] = field(default_factory=dict)

    @property
    def sequence(self) -> str:
        return "".join(residue.letter for residue in self.residues)

    def tag_indices(self, accession: str) -> Set[int]:
        """SEQRES indices (0-based) the depositors say are not part of the database sequence: those that
        `_struct_ref_seq_dif` marks as tag or cloning artefact, and those outside every `_struct_ref_seq` segment
        of the accession (if the file has segments for it)."""
        marked = {dif.label_seq_id for dif in self.seq_dif
                  if dif.label_seq_id is not None and classify_details(dif.details) in (TAG, ARTEFACT)}
        segments = self.segments.get(accession, [])
        if segments:
            marked |= {residue.label_seq_id for residue in self.residues
                       if not any(segment.label_begin <= residue.label_seq_id <= segment.label_end
                                  for segment in segments)}
        return {index for index, residue in enumerate(self.residues) if residue.label_seq_id in marked}


def _clean(value: str) -> Optional[str]:
    if value in ("?", "."):
        return None
    return gemmi.cif.as_string(value)


def category(block: gemmi.cif.Block, name: str) -> List[Dict[str, Optional[str]]]:
    """All rows of an mmCIF category as dictionaries keyed by the item name; `?` and `.` become None."""
    table = block.find_mmcif_category(name)
    if not table:
        return []
    tags = [tag[len(name):] for tag in table.tags]
    return [{tag: _clean(row[index]) for index, tag in enumerate(tags)} for row in table]


def _as_int(value: Optional[str]) -> Optional[int]:
    try:
        return None if value is None else int(value)
    except ValueError:
        return None


def is_standard(mon_id: str) -> bool:
    return mon_id.upper() in aa.THREE_TO_ONE


def residue_letter(mon_id: str) -> str:
    """One-letter code of a SEQRES component: the standard letter, the parent of a modified residue, or X."""
    letter = aa.one_letter(mon_id)
    if letter:
        return letter
    info = gemmi.find_tabulated_residue(mon_id)
    if info is not None and info.is_amino_acid() and info.one_letter_code.strip():
        parent = info.one_letter_code.upper()
        return parent if parent in aa.ONE_TO_THREE else "X"
    return "X"


def _choose_chain(scheme: Sequence[Mapping[str, Optional[str]]], chain: Optional[str]) -> str:
    chains = list(dict.fromkeys(str(row["pdb_strand_id"]) for row in scheme))
    if chain is None:
        return chains[0]
    if chain not in chains:
        msg = f"chain {chain} has no polymer sequence in the structure file (polymer chains: {', '.join(chains)})"
        raise StructureError(msg)
    return chain


def _source_organism(block: gemmi.cif.Block, entity_id: str) -> Dict[str, Any]:
    """Organism, taxon, strain and gene of the entity, from whichever source category the entry uses."""
    sources = (("_entity_src_gen.", "pdbx_gene_src_scientific_name", "pdbx_gene_src_ncbi_taxonomy_id",
                "gene_src_strain", "pdbx_gene_src_gene"),
               ("_entity_src_nat.", "pdbx_organism_scientific", "pdbx_ncbi_taxonomy_id", "strain", None),
               ("_pdbx_entity_src_syn.", "organism_scientific", "ncbi_taxonomy_id", None, None))
    for name, organism, taxon, strain, gene in sources:
        for row in category(block, name):
            if row.get("entity_id") != entity_id:
                continue
            return {"organism": row.get(organism), "taxon_id": _as_int(row.get(taxon)),
                    "strain": row.get(strain) if strain else None, "gene": row.get(gene) if gene else None}
    return {"organism": None, "taxon_id": None, "strain": None, "gene": None}


def _apply_canonical_letters(block: gemmi.cif.Block, entity_id: str, residues: List[SeqresResidue]) -> None:
    """Give each non-standard residue the parent letter `_entity_poly.pdbx_seq_one_letter_code_can` assigns it."""
    for row in category(block, "_entity_poly."):
        if row.get("entity_id") != entity_id:
            continue
        canonical = re.sub(r"\s", "", row.get("pdbx_seq_one_letter_code_can") or "").upper()
        if len(canonical) != len(residues):
            return
        for residue, letter in zip(residues, canonical):
            if not is_standard(residue.mon_id):
                residue.letter = letter if letter in aa.ONE_TO_THREE else "X"
        return


def read_entity(path: Path, chain: Optional[str]) -> Entity:
    """Read the SEQRES of the target chain, its author numbering and its UniProt references from an mmCIF file."""
    try:
        block = gemmi.cif.read(str(path)).sole_block()
    except (RuntimeError, ValueError) as err:
        msg = f"cannot read the structure file {path}: {err}"
        raise StructureError(msg) from err
    scheme = category(block, "_pdbx_poly_seq_scheme.")
    if not scheme:
        msg = f"{path} has no _pdbx_poly_seq_scheme: the author <-> SEQRES correspondence cannot be read"
        raise StructureError(msg)
    chain_name = _choose_chain(scheme, chain)
    residues: List[SeqresResidue] = []
    seen: set = set()
    entity_id, label_asym_id = "", ""
    for row in scheme:
        if row["pdb_strand_id"] != chain_name:
            continue
        label_seq_id = int(str(row["seq_id"]))
        # Microheterogeneity lists one position more than once; the first component stands for it.
        if label_seq_id in seen:
            continue
        seen.add(label_seq_id)
        entity_id, label_asym_id = str(row["entity_id"]), str(row["asym_id"])
        mon_id = str(row["mon_id"])
        observed = row.get("auth_seq_num") is not None and row.get("pdb_mon_id") is not None
        residues.append(SeqresResidue(label_seq_id=label_seq_id, mon_id=mon_id, letter=residue_letter(mon_id),
                                      auth_seq_id=int(str(row["pdb_seq_num"])), auth_ins_code=row.get("pdb_ins_code"),
                                      observed=observed))
    residues.sort(key=lambda residue: residue.label_seq_id)
    _apply_canonical_letters(block, entity_id, residues)

    descriptions = {row.get("id"): row.get("pdbx_description") for row in category(block, "_entity.")}
    entity = Entity(pdb_id=str(block.name).upper(), chain=chain_name, label_asym_id=label_asym_id,
                    entity_id=entity_id, description=descriptions.get(entity_id), residues=residues,
                    source_organism=_source_organism(block, entity_id))
    ref_ids: Dict[str, str] = {}
    for row in category(block, "_struct_ref."):
        if row.get("entity_id") != entity_id or (row.get("db_name") or "").upper() != "UNP":
            continue
        accession = row.get("pdbx_db_isoform") or row.get("pdbx_db_accession") or ""
        if accession:
            entity.accessions.append((accession, row.get("db_code")))
            ref_ids[str(row.get("id"))] = accession
    for row in category(block, "_struct_ref_seq."):
        accession = ref_ids.get(str(row.get("ref_id")))
        if accession is None or row.get("pdbx_strand_id") != chain_name:
            continue
        numbers = [_as_int(row.get(key)) for key in ("seq_align_beg", "seq_align_end", "db_align_beg",
                                                     "db_align_end")]
        if None not in numbers:
            entity.segments.setdefault(accession, []).append(RefSegment(*numbers))
    for row in category(block, "_struct_ref_seq_dif."):
        if row.get("pdbx_pdb_strand_id") != chain_name:
            continue
        entity.seq_dif.append(SeqDif(label_seq_id=_as_int(row.get("seq_num")), mon_id=row.get("mon_id"),
                                     db_mon_id=row.get("db_mon_id"), db_seq_num=_as_int(row.get("pdbx_seq_db_seq_num")),
                                     details=(row.get("details") or "").strip()))
    return entity


# ---------------------------------------------------------------------------------------------------------------
# UniProt
# ---------------------------------------------------------------------------------------------------------------

@dataclass
class UniProtEntry:
    """A UniProtKB entry as its FASTA record describes it."""
    accession: str
    entry_name: str
    reviewed: bool
    protein_name: str
    organism: Optional[str]
    taxon_id: Optional[int]
    gene_names: List[str]
    sequence_version: Optional[int]
    sequence: str
    header: str

    @property
    def url(self) -> str:
        return f"{UNIPROT_ENTRY}/{self.accession}/entry"


def parse_uniprot_fasta(text: str) -> UniProtEntry:
    """Parse a UniProtKB FASTA record; raise `UniProtError` if it is not one."""
    try:
        record = SeqIO.read(io.StringIO(text), "fasta")
    except ValueError as err:
        msg = f"not a single FASTA record: {err}"
        raise UniProtError(msg) from err
    match = _HEADER_RE.match(record.description)
    if match is None:
        msg = f"not a UniProtKB FASTA header: {record.description!r}"
        raise UniProtError(msg)
    rest = match.group("rest")
    fields = {item.group("key"): item.group("value").strip() for item in _FIELD_RE.finditer(rest)}
    first_field = re.search(r"\s(?:OS|OX|GN|PE|SV)=", f" {rest}")
    protein_name = (rest if first_field is None else f" {rest}"[:first_field.start()]).strip()
    genes = fields.get("GN")
    return UniProtEntry(accession=match.group("accession"), entry_name=match.group("entry_name"),
                        reviewed=match.group("db") == "sp", protein_name=protein_name, organism=fields.get("OS"),
                        taxon_id=_as_int(fields.get("OX")), gene_names=[genes] if genes else [],
                        sequence_version=_as_int(fields.get("SV")), sequence=str(record.seq).upper(),
                        header=record.description)


def cached_fasta_path(cache_dir: Optional[Path], accession: str) -> Optional[Path]:
    return None if cache_dir is None else Path(cache_dir) / CACHE_NAMESPACE / "fasta" / f"{accession}.fasta"


def _get(url: str) -> requests.Response:
    try:
        response = requests.get(url, timeout=HTTP_TIMEOUT)
        response.raise_for_status()
    except requests.RequestException as err:
        msg = f"UniProt request {url} failed: {err}"
        raise UniProtError(msg) from err
    return response


def inactive_status(accession: str, cache_dir: Optional[Path], log: logging.Logger) -> InactiveAccession:
    """Why an accession returns no sequence, from its UniProtKB JSON record (cached under `uniprot/status/`)."""
    cache = ResponseCache(cache_dir, namespace=CACHE_NAMESPACE)
    body = cache.get("status", accession)
    if body is None:
        url = f"{UNIPROT_REST}/{accession}.json"
        msg = f"fetching {url}"
        log.info(msg)
        try:
            body = _get(url).json()
        except ValueError as err:
            msg = f"UniProt returned no readable record for {accession}: {err}"
            raise UniProtError(msg) from err
        cache.put("status", accession, body)
    reason = body.get("inactiveReason") or {}
    kind = str(reason.get("inactiveReasonType") or "deleted")
    return InactiveAccession(accession, kind, [str(item) for item in reason.get("mergeDemergeTo") or []])


def fetch_uniprot(accession: str, cache_dir: Optional[Path], log: logging.Logger) -> UniProtEntry:
    """The UniProtKB FASTA record of an accession, from `<cache_dir>/uniprot/fasta/<ACC>.fasta` or from the REST
    API.

    A merged accession is followed by the API to the entry it was merged into; the caller sees the new accession
    in the returned entry. A demerged or deleted accession comes back empty and raises `InactiveAccession`; its
    status is cached under `<cache_dir>/uniprot/status/`, so that a re-run does not ask again.
    """
    path = cached_fasta_path(cache_dir, accession)
    if path is not None and path.is_file():
        msg = f"UniProt {accession}: using the cached {path}"
        log.debug(msg)
        return parse_uniprot_fasta(path.read_text(encoding="utf-8"))
    if ResponseCache(cache_dir, namespace=CACHE_NAMESPACE).get("status", accession) is not None:
        raise inactive_status(accession, cache_dir, log)
    url = f"{UNIPROT_REST}/{accession}.fasta"
    msg = f"fetching {url}"
    log.info(msg)
    text = _get(url).text
    if not text.strip():
        raise inactive_status(accession, cache_dir, log)
    entry = parse_uniprot_fasta(text)
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return entry


# ---------------------------------------------------------------------------------------------------------------
# Alignment
# ---------------------------------------------------------------------------------------------------------------

# One alignment column: (SEQRES index, UniProt index), both 0-based, either None for a gap.
Column = Tuple[Optional[int], Optional[int]]


@dataclass
class Alignment:
    """The SEQRES-UniProt alignment as columns, after the terminal overhangs have been trimmed."""
    columns: List[Column]
    score: float
    trimmed: Dict[str, int]

    def seqres_to_uniprot(self) -> Dict[int, int]:
        """SEQRES index (0-based) -> UniProt position (1-based)."""
        return {seqres: uniprot + 1 for seqres, uniprot in self.columns if seqres is not None and uniprot is not None}


def make_aligner() -> PairwiseAligner:
    aligner = PairwiseAligner(mode="global")
    aligner.substitution_matrix = substitution_matrices.load("BLOSUM62")
    aligner.open_gap_score = OPEN_GAP
    aligner.extend_gap_score = EXTEND_GAP
    aligner.open_end_gap_score = END_GAP
    aligner.extend_end_gap_score = END_GAP
    return aligner


def _column_scores(columns: Sequence[Column], seqres: str, uniprot: str, matrix: Any) -> List[float]:
    """Score of each column as the aligner counts it inside the alignment: matrix value or gap penalty."""
    scores: List[float] = []
    previous_gap: Optional[str] = None
    for seqres_index, uniprot_index in columns:
        if seqres_index is not None and uniprot_index is not None:
            scores.append(float(matrix[seqres[seqres_index]][uniprot[uniprot_index]]))
            previous_gap = None
            continue
        kind = "seqres" if uniprot_index is None else "uniprot"
        scores.append(EXTEND_GAP if previous_gap == kind else OPEN_GAP)
        previous_gap = kind
    return scores


def _losing_prefix(scores: Sequence[float]) -> int:
    """Length of the prefix whose running score reaches its minimum below zero (0 if it never drops below)."""
    running, lowest, cut = 0.0, 0.0, 0
    for index, value in enumerate(scores):
        running += value
        if running < lowest:
            lowest, cut = running, index + 1
    return cut


def _unpair(columns: Sequence[Column]) -> List[Column]:
    """The same residues as unaligned overhangs: SEQRES residues first, then UniProt residues."""
    seqres = [(index, None) for index, _other in columns if index is not None]
    uniprot = [(None, index) for _other, index in columns if index is not None]
    return seqres + uniprot


def trim_terminals(columns: List[Column], seqres: str, uniprot: str,
                   matrix: Any) -> Tuple[List[Column], Dict[str, int]]:
    """Unpair the terminal stretches that only lower the score.

    With free end gaps, a construct whose tag replaces a signal peptide cannot have both overhangs as end gaps:
    the aligner pairs the tag with the signal peptide instead. Every terminal stretch whose running score is
    negative is therefore turned back into two unaligned overhangs, exactly as a local alignment would end there.
    """
    first = next((index for index, (a, b) in enumerate(columns) if a is not None and b is not None), None)
    if first is None:
        return columns, {"n_terminal": 0, "c_terminal": 0}
    last = max(index for index, (a, b) in enumerate(columns) if a is not None and b is not None)
    core = columns[first:last + 1]
    scores = _column_scores(core, seqres, uniprot, matrix)
    head = _losing_prefix(scores)
    tail = _losing_prefix(scores[head:][::-1])
    middle = core[head:len(core) - tail]
    trimmed = {"n_terminal": sum(1 for a, b in core[:head] if a is not None and b is not None),
               "c_terminal": sum(1 for a, b in core[len(core) - tail:] if a is not None and b is not None)}
    leading = _unpair(columns[:first] + core[:head])
    trailing = _unpair(core[len(core) - tail:] + columns[last + 1:])
    return leading + middle + trailing, trimmed


def unpair_annotated_ends(columns: List[Column], excluded: Set[int]) -> Tuple[List[Column], int]:
    """Unpair the terminal SEQRES residues the depositors annotated as a tag or a cloning artefact.

    Such residues are by definition not part of the database sequence, so they must not keep a UniProt position
    that a chance similarity to the end of a signal peptide gave them.
    """
    result = list(columns)
    count = 0
    for from_end in (False, True):
        while True:
            order = range(len(result) - 1, -1, -1) if from_end else range(len(result))
            index = next((i for i in order if result[i][0] is not None and result[i][1] is not None), None)
            if index is None or result[index][0] not in excluded:
                break
            seqres_index, uniprot_index = result[index]
            result[index:index + 1] = [(seqres_index, None), (None, uniprot_index)]
            count += 1
    return result, count


def align(seqres: str, uniprot: str, excluded: Optional[Set[int]] = None) -> Alignment:
    """Global alignment of the SEQRES with the full UniProt sequence, terminal overhangs trimmed.

    `excluded` holds the SEQRES indices (0-based) annotated as tag or cloning artefact; at the termini they are
    never paired with a UniProt residue.
    """
    aligner = make_aligner()
    try:
        best = aligner.align(seqres, uniprot)[0]
    except (ValueError, IndexError) as err:
        msg = f"the SEQRES and the UniProt sequence could not be aligned: {err}"
        raise MappingError(msg) from err
    indices = best.indices
    columns: List[Column] = [(None if a < 0 else int(a), None if b < 0 else int(b))
                             for a, b in zip(indices[0], indices[1])]
    columns, trimmed = trim_terminals(columns, seqres, uniprot, aligner.substitution_matrix)
    columns, annotated = unpair_annotated_ends(columns, excluded or set())
    trimmed["annotated_tag"] = annotated
    return Alignment(columns=columns, score=float(best.score), trimmed=trimmed)


def alignment_statistics(alignment: Alignment, seqres: str, uniprot: str) -> Dict[str, Any]:
    """Identity, coverage and gaps of the alignment; identity is counted over the aligned columns only."""
    pairs = [(a, b) for a, b in alignment.columns if a is not None and b is not None]
    identical = sum(1 for a, b in pairs if seqres[a] == uniprot[b])
    aligned = len(pairs)
    paired = [index for index, (a, b) in enumerate(alignment.columns) if a is not None and b is not None]
    internal = alignment.columns[paired[0]:paired[-1] + 1] if paired else []
    gap_openings, gap_residues, previous = 0, 0, None
    for a, b in internal:
        kind = None if a is not None and b is not None else ("seqres" if b is None else "uniprot")
        if kind is not None:
            gap_residues += 1
            if kind != previous:
                gap_openings += 1
        previous = kind
    return {"aligned_columns": aligned, "identical": identical,
            "identity": round(identical / aligned, 4) if aligned else 0.0,
            "seqres_coverage": round(aligned / len(seqres), 4) if seqres else 0.0,
            "uniprot_coverage": round(aligned / len(uniprot), 4) if uniprot else 0.0,
            "internal_gaps": gap_openings, "internal_gap_residues": gap_residues,
            "trimmed_terminal_pairs": alignment.trimmed, "score": round(alignment.score, 2)}


def resolve_uniprot(accession: str, entity: Entity, cache_dir: Optional[Path],
                    log: logging.Logger) -> Tuple[UniProtEntry, Optional[str]]:
    """The UniProt entry to map to, and a note if the accession had to be replaced.

    An inactive accession that was demerged into several entries (typically one per strain) is replaced by the
    one whose sequence agrees best with the SEQRES; ties go to the entry of the structure's own taxon, then to a
    reviewed entry, then to the first one UniProt lists.
    """
    try:
        return fetch_uniprot(accession, cache_dir, log), None
    except InactiveAccession as inactive:
        if not inactive.replacements:
            raise
        options: List[Tuple[Tuple[Any, ...], UniProtEntry, float]] = []
        for order, replacement in enumerate(inactive.replacements):
            try:
                entry = fetch_uniprot(replacement, cache_dir, log)
            except UniProtError as err:
                log.warning(str(err))
                continue
            alignment = align(entity.sequence, entry.sequence, entity.tag_indices(accession))
            stats = alignment_statistics(alignment, entity.sequence, entry.sequence)
            same_taxon = entry.taxon_id is not None and entry.taxon_id == entity.source_organism.get("taxon_id")
            key = (stats["identity"], stats["aligned_columns"], same_taxon, entry.reviewed, -order)
            options.append((key, entry, stats["identity"]))
        if not options:
            raise
        options.sort(key=lambda item: item[0], reverse=True)
        _key, best, identity = options[0]
        note = (f"{inactive}; {best.accession} ({best.entry_name}, {best.organism}) chosen, as the replacement "
                f"whose sequence agrees best with the SEQRES (identity {100.0 * identity:.2f}%)")
        log.warning(note)
        return best, note


# ---------------------------------------------------------------------------------------------------------------
# Conflicts
# ---------------------------------------------------------------------------------------------------------------

def classify_details(details: str) -> str:
    """Conflict class of a `_struct_ref_seq_dif.details` text."""
    lowered = details.lower()
    for keyword, kind in DETAILS_CLASSES:
        if keyword in lowered:
            return kind
    return OTHER


def _runs(indices: Sequence[int]) -> List[List[int]]:
    """Consecutive runs in a sorted list of integers."""
    runs: List[List[int]] = []
    for index in indices:
        if runs and index == runs[-1][-1] + 1:
            runs[-1].append(index)
        else:
            runs.append([index])
    return runs


def _range(values: Sequence[Any]) -> Optional[List[Any]]:
    return [values[0], values[-1]] if values else None


def _span(values: Optional[List[Any]]) -> str:
    if values is None:
        return "-"
    return f"{values[0]}" if values[0] == values[1] else f"{values[0]}-{values[1]}"


def _conflict(kind: str, position: str, residues: Sequence[SeqresResidue], uniprot_positions: Sequence[int],
              uniprot: str, details: Optional[str], description: str) -> Dict[str, Any]:
    return {"class": kind, "position": position, "annotated": bool(details), "details": details or None,
            "label_seq_id": _range([residue.label_seq_id for residue in residues]),
            "author": _range([residue.author for residue in residues]),
            "uniprot": _range(list(uniprot_positions)),
            "structure_residues": "".join(residue.letter for residue in residues) or None,
            "uniprot_residues": "".join(uniprot[position - 1] for position in uniprot_positions) or None,
            "description": description}


def find_conflicts(entity: Entity, uniprot: UniProtEntry, alignment: Alignment) -> List[Dict[str, Any]]:
    """Every difference between the deposited construct and the UniProt sequence, classified.

    Differences are tags and other residues the UniProt sequence does not have, UniProt residues the construct
    leaves out, substitutions, and SEQRES residues that have no coordinates. A substitution or an extra residue
    takes its class from `_struct_ref_seq_dif` where the depositors annotated it.
    """
    residues = entity.residues
    sequence = uniprot.sequence
    dif_by_label = {dif.label_seq_id: dif for dif in entity.seq_dif if dif.label_seq_id is not None}
    paired = [index for index, (a, b) in enumerate(alignment.columns) if a is not None and b is not None]
    first, last = (paired[0], paired[-1]) if paired else (len(alignment.columns), -1)

    def where(column_index: int) -> str:
        return N_TERMINAL if column_index < first else C_TERMINAL if column_index > last else INTERNAL

    conflicts: List[Tuple[Tuple[int, int], Dict[str, Any]]] = []
    # Residues of one sequence that have no partner in the other, as runs within one region.
    extra: Dict[str, List[int]] = {}
    missing: Dict[str, List[int]] = {}
    for column_index, (a, b) in enumerate(alignment.columns):
        if a is not None and b is None:
            extra.setdefault(where(column_index), []).append(a)
        elif a is None and b is not None:
            missing.setdefault(where(column_index), []).append(b)
        elif a is not None and b is not None and residues[a].letter == sequence[b]:
            residue = residues[a]
            if is_standard(residue.mon_id):
                continue
            dif = dif_by_label.get(residue.label_seq_id)
            details = dif.details if dif is not None and dif.details else None
            text = (f"modified residue: {residue.mon_id} at author {residue.author} (label_seq_id "
                    f"{residue.label_seq_id}) stands for UniProt {aa.label(sequence[b], b + 1)}")
            conflicts.append(((residue.label_seq_id, 0), _conflict(MODIFIED, INTERNAL, [residue], [b + 1], sequence,
                                                                   details, text)))
        elif a is not None and b is not None:
            residue = residues[a]
            dif = dif_by_label.get(residue.label_seq_id)
            details = dif.details if dif is not None else None
            kind = classify_details(details) if details else UNEXPLAINED
            text = (f"{kind.replace('_', ' ')}: UniProt {aa.label(sequence[b], b + 1)} is "
                    f"{aa.label(residue.mon_id, residue.auth_seq_id, residue.auth_ins_code)} in the structure "
                    f"(author numbering, label_seq_id {residue.label_seq_id})")
            conflicts.append(((residue.label_seq_id, 0), _conflict(kind, INTERNAL, [residue], [b + 1], sequence,
                                                                   details, text)))

    for position, indices in extra.items():
        for run in _runs(sorted(indices)):
            members = [residues[index] for index in run]
            details_found = [dif_by_label[member.label_seq_id].details for member in members
                             if member.label_seq_id in dif_by_label and dif_by_label[member.label_seq_id].details]
            details = Counter(details_found).most_common(1)[0][0] if details_found else None
            if details:
                kind = classify_details(details)
            else:
                kind = INSERTION if position == INTERNAL else TAG
            text = (f"{position} {kind.replace('_', ' ')}: SEQRES {''.join(member.letter for member in members)} "
                    f"(label_seq_id {_span(_range([m.label_seq_id for m in members]))}, author "
                    f"{_span(_range([m.author for m in members]))}) is not in UniProt {uniprot.accession}")
            if not details:
                text += "; not annotated in _struct_ref_seq_dif"
            conflicts.append(((members[0].label_seq_id, 1), _conflict(kind, position, members, [], sequence, details,
                                                                      text)))

    seqres_to_uniprot = alignment.seqres_to_uniprot()
    for position, indices in missing.items():
        for run in _runs(sorted(indices)):
            positions = [index + 1 for index in run]
            kind = DELETION if position == INTERNAL else NOT_IN_CONSTRUCT
            text = (f"{position} {kind.replace('_', ' ')}: UniProt {_span(_range(positions))} "
                    f"({len(positions)} residues) is not part of the deposited construct")
            # Sort next to the SEQRES residue it follows.
            before = [seqres for seqres, mapped in seqres_to_uniprot.items() if mapped < positions[0]]
            anchor = residues[max(before)].label_seq_id if before else 0
            conflicts.append(((anchor, 2), _conflict(kind, position, [], positions, sequence, None, text)))

    observed = [index for index, residue in enumerate(residues) if residue.observed]
    for run in _runs([index for index, residue in enumerate(residues) if not residue.observed]):
        members = [residues[index] for index in run]
        position = (N_TERMINAL if not observed or run[-1] < observed[0] else
                    C_TERMINAL if run[0] > observed[-1] else INTERNAL)
        positions = [seqres_to_uniprot[index] for index in run if index in seqres_to_uniprot]
        region = "loop" if position == INTERNAL else "residues"
        text = (f"unresolved {position} {region}: label_seq_id {_span(_range([m.label_seq_id for m in members]))}, "
                f"author {_span(_range([m.author for m in members]))}, UniProt {_span(_range(positions))} "
                f"({len(members)} residues) have no coordinates")
        conflicts.append(((members[0].label_seq_id, 3), _conflict(UNRESOLVED, position, members, positions, sequence,
                                                                  None, text)))
    conflicts.sort(key=lambda item: item[0])
    return [conflict for _key, conflict in conflicts]


def crosscheck(entity: Entity, accession: str, alignment: Alignment, by_label_index: Mapping[int, int],
               log: logging.Logger) -> List[str]:
    """Where the alignment disagrees with the depositors' `_struct_ref_seq` and `_struct_ref_seq_dif` records.

    The disagreements are reported, not acted upon: the alignment is the authority for SEQRES <-> UniProt.
    """
    mapping = alignment.seqres_to_uniprot()
    notes: List[str] = []
    for segment in entity.segments.get(accession, []):
        for label, db in ((segment.label_begin, segment.db_begin), (segment.label_end, segment.db_end)):
            found = mapping.get(by_label_index.get(label, -1))
            if found != db:
                notes.append(f"_struct_ref_seq puts label_seq_id {label} at UniProt {db}; the alignment puts it at "
                             f"{found if found is not None else 'no UniProt position'}")
    for dif in entity.seq_dif:
        if dif.label_seq_id is None or dif.db_seq_num is None:
            continue
        found = mapping.get(by_label_index.get(dif.label_seq_id, -1))
        if found != dif.db_seq_num:
            notes.append(f"_struct_ref_seq_dif ({dif.details}) puts label_seq_id {dif.label_seq_id} at UniProt "
                         f"{dif.db_seq_num}; the alignment puts it at "
                         f"{found if found is not None else 'no UniProt position'}")
    for note in notes:
        log.warning(note)
    return notes


# ---------------------------------------------------------------------------------------------------------------
# The mapping table and the candidates
# ---------------------------------------------------------------------------------------------------------------

def mapping_segments(entity: Entity, alignment: Alignment) -> List[Dict[str, Any]]:
    """The author -> SEQRES -> UniProt mapping as maximal runs in which all three numberings advance by one.

    A run ends at an insertion code, a jump in author numbering, a gap on either side of the alignment, or where
    the residues stop (or start) having a UniProt position.
    """
    mapping = alignment.seqres_to_uniprot()
    segments: List[Dict[str, Any]] = []
    previous: Optional[Tuple[SeqresResidue, Optional[int]]] = None
    for index, residue in enumerate(entity.residues):
        uniprot = mapping.get(index)
        continues = False
        if previous is not None:
            last, last_uniprot = previous
            same_kind = (uniprot is None) == (last_uniprot is None)
            consecutive_author = (not residue.auth_ins_code and not last.auth_ins_code
                                  and residue.auth_seq_id == last.auth_seq_id + 1)
            consecutive_uniprot = uniprot is None or (last_uniprot is not None and uniprot == last_uniprot + 1)
            continues = same_kind and consecutive_author and consecutive_uniprot
        if continues:
            segment = segments[-1]
            segment["label_seq_id"][1] = residue.label_seq_id
            segment["author"][1] = residue.author
            if uniprot is not None:
                segment["uniprot"][1] = uniprot
        else:
            segments.append({"label_seq_id": [residue.label_seq_id, residue.label_seq_id],
                             "author": [residue.author, residue.author],
                             "uniprot": None if uniprot is None else [uniprot, uniprot]})
        previous = (residue, uniprot)
    return segments


def _find_residue(entity: Entity, record: Mapping[str, Any]) -> SeqresResidue:
    """The SEQRES residue a `mutation` block record names; author and label numbering must agree on it."""
    auth = int(record["auth_seq_id"])
    icode = record.get("auth_ins_code") or None
    by_author = [residue for residue in entity.residues
                 if residue.auth_seq_id == auth and (residue.auth_ins_code or None) == icode]
    named = aa.label(str(record.get("name") or "?"), auth, icode)
    if not by_author:
        msg = f"candidate {named}: author residue {auth}{icode or ''} is not in the SEQRES of chain {entity.chain}"
        raise MappingError(msg)
    residue = by_author[0]
    label = record.get("label_seq_id")
    if label is not None and int(label) != residue.label_seq_id:
        msg = (f"candidate {named}: the mutation block gives label_seq_id {label}, but _pdbx_poly_seq_scheme puts "
               f"author {residue.author} at label_seq_id {residue.label_seq_id}")
        raise MappingError(msg)
    name = str(record.get("name") or "").upper()
    if name and name != residue.mon_id.upper() and aa.one_letter(name) != residue.letter:
        msg = (f"candidate {named}: the mutation block names {name}, but the SEQRES has {residue.mon_id} at author "
               f"{residue.author} (label_seq_id {residue.label_seq_id})")
        raise MappingError(msg)
    return residue


def map_candidates(mutation_block: Mapping[str, Any], entity: Entity, uniprot: UniProtEntry, alignment: Alignment,
                   conflicts: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """Every ranked candidate of the `mutation` block in author, SEQRES and UniProt numbering, with its `p.`
    notation; raise `MappingError` if one does not land on a UniProt residue of the type the structure has.

    The one accepted difference is a residue the depositors annotated as an engineered mutation, when the
    candidate's wild type is the UniProt residue: the entry is then the published mutant, and the CDS will carry
    the UniProt residue.
    """
    mapping = alignment.seqres_to_uniprot()
    index_of = {residue.label_seq_id: index for index, residue in enumerate(entity.residues)}
    engineered = {conflict["label_seq_id"][0] for conflict in conflicts
                  if conflict["class"] == ENGINEERED and conflict["label_seq_id"] is not None}
    candidates: List[Dict[str, Any]] = []
    for rank, record in enumerate(mutation_block.get("ranked") or [], start=1):
        residue = _find_residue(entity, record["residue"])
        replacement = record.get("replacement") or {}
        wild = str(replacement.get("from_letter") or residue.letter)
        to_letter = str(replacement.get("letter") or "")
        structure_name = aa.label(residue.mon_id, residue.auth_seq_id, residue.auth_ins_code)
        position = mapping.get(index_of[residue.label_seq_id])
        if position is None:
            msg = (f"candidate {structure_name} (author {residue.author}, label_seq_id {residue.label_seq_id}) has no "
                   f"UniProt position: it lies in a part of the construct that is not in UniProt "
                   f"{uniprot.accession}")
            raise MappingError(msg)
        uniprot_letter = uniprot.sequence[position - 1]
        uniprot_name = aa.label(uniprot_letter, position)
        note = None
        if residue.letter != uniprot_letter:
            if residue.label_seq_id in engineered and wild == uniprot_letter:
                note = (f"the structure carries the engineered {aa.full_name(residue.letter)}; the natural CDS "
                        f"encodes {aa.full_name(uniprot_letter)}")
            else:
                msg = (f"candidate {structure_name}: author {residue.author} (label_seq_id {residue.label_seq_id}) "
                       f"maps to UniProt {position} of {uniprot.accession}, but the structure has "
                       f"{aa.ONE_TO_THREE.get(residue.letter, residue.mon_id)} there and UniProt has "
                       f"{aa.ONE_TO_THREE.get(uniprot_letter, uniprot_letter)} ({uniprot_name})")
                raise MappingError(msg)
        elif wild != uniprot_letter:
            msg = (f"candidate {replacement.get('label')}: its wild type is {aa.ONE_TO_THREE.get(wild, wild)}, but "
                   f"author {residue.author} maps to UniProt {uniprot_name}, which is also what the structure has")
            raise MappingError(msg)
        if to_letter not in aa.ONE_TO_THREE or to_letter == uniprot_letter:
            msg = f"candidate {replacement.get('label')}: replacement {to_letter!r} is not a change from {uniprot_name}"
            raise MappingError(msg)
        candidates.append({"rank": rank, "label": replacement.get("label"), "auth_seq_id": residue.auth_seq_id,
                           "auth_ins_code": residue.auth_ins_code, "label_seq_id": residue.label_seq_id,
                           "uniprot_position": position, "structure_residue": residue.mon_id,
                           "uniprot_residue": aa.ONE_TO_THREE[uniprot_letter],
                           "replacement": aa.ONE_TO_THREE[to_letter],
                           "p_notation": hgvs_protein(uniprot_letter, position, to_letter), "note": note})
    return candidates


# ---------------------------------------------------------------------------------------------------------------
# Putting it together
# ---------------------------------------------------------------------------------------------------------------

@dataclass
class Result:
    """What a run produces: the block and the two sequences to write as FASTA."""
    block: Dict[str, Any]
    entity: Entity
    uniprot: UniProtEntry
    statistics: Dict[str, Any]


def structure_path(kit_dir: Path, state: Mapping[str, Any]) -> Path:
    """The mmCIF file: the one the `mutation` (or `ligand`) block names, else `work/<PDB>.cif[.gz]`."""
    for block in (MUTATION_BLOCK, LIGAND_BLOCK):
        named = (state.get(block) or {}).get("structure_file")
        if named:
            return Path(kit_dir) / str(named)
    pdb_id = state["pdb_id"]
    for name in (f"{pdb_id}.cif.gz", f"{pdb_id}.cif"):
        if (Path(kit_dir) / "work" / name).is_file():
            return Path(kit_dir) / "work" / name
    return Path(kit_dir) / "work" / f"{pdb_id}.cif.gz"


def target_chain(state: Mapping[str, Any]) -> Optional[str]:
    for block in (MUTATION_BLOCK, LIGAND_BLOCK):
        chain = (state.get(block) or {}).get("target_chain")
        if chain:
            return str(chain).split("-", 1)[0]
    return None


def choose_accession(entity: Entity, override: Optional[str], log: logging.Logger) -> Tuple[str, str]:
    """The UniProt accession to map to, and where it came from."""
    if override:
        return override, "--uniprot"
    if not entity.accessions:
        msg = (f"the structure file has no UniProt reference (_struct_ref) for entity {entity.entity_id}; pass "
               f"--uniprot ACCESSION")
        raise MappingError(msg)
    if len(entity.accessions) > 1:
        names = ", ".join(accession for accession, _code in entity.accessions)
        msg = (f"entity {entity.entity_id} refers to several UniProt entries ({names}); using the first, pass "
               f"--uniprot to choose another")
        log.warning(msg)
    return entity.accessions[0][0], "mmCIF _struct_ref"


def build(state: Mapping[str, Any], entity: Entity, uniprot: UniProtEntry, accession_source: str,
          requested: str, min_identity: float, structure_file: str, log: logging.Logger,
          accession_note: Optional[str] = None) -> Result:
    """Align, classify, check and assemble the `protein` block (offline; nothing is written)."""
    mutation_block = state[MUTATION_BLOCK]
    seqres = entity.sequence
    alignment = align(seqres, uniprot.sequence, entity.tag_indices(requested))
    statistics = alignment_statistics(alignment, seqres, uniprot.sequence)
    msg = (f"SEQRES ({len(seqres)} aa) vs UniProt {uniprot.accession} ({len(uniprot.sequence)} aa): "
           f"{statistics['identical']}/{statistics['aligned_columns']} identical, identity "
           f"{100.0 * statistics['identity']:.2f}%, {statistics['internal_gaps']} internal gaps")
    log.info(msg)
    if statistics["identity"] < min_identity:
        msg = (f"sequence identity over the aligned region is {100.0 * statistics['identity']:.2f}% "
               f"({statistics['identical']} of {statistics['aligned_columns']} aligned residues), below "
               f"--min-identity {100.0 * min_identity:.2f}%: the SEQRES of entity {entity.entity_id} and UniProt "
               f"{uniprot.accession} may not be the same protein; check the accession or pass --uniprot")
        raise MappingError(msg)
    conflicts = find_conflicts(entity, uniprot, alignment)
    index_of = {residue.label_seq_id: index for index, residue in enumerate(entity.residues)}
    notes = crosscheck(entity, requested, alignment, index_of, log)
    candidates = map_candidates(mutation_block, entity, uniprot, alignment, conflicts)
    if requested != uniprot.accession and accession_note is None:
        accession_note = f"UniProt {requested} now resolves to {uniprot.accession}"
        log.warning(accession_note)
    block = {"source": uniprot.url, "accession": uniprot.accession, "requested_accession": requested,
             "accession_source": accession_source, "accession_note": accession_note,
             "entry_name": uniprot.entry_name, "reviewed": uniprot.reviewed, "protein_name": uniprot.protein_name,
             "organism": uniprot.organism, "taxon_id": uniprot.taxon_id,
             "gene_names": uniprot.gene_names, "sequence_version": uniprot.sequence_version,
             "uniprot_sequence": uniprot.sequence, "structure_file": structure_file, "chain": entity.chain,
             "entity_id": entity.entity_id, "label_asym_id": entity.label_asym_id,
             "entity_description": entity.description, "structure_source": entity.source_organism,
             "seqres_sequence": seqres,
             "alignment": {"method": "Bio.Align.PairwiseAligner, global, BLOSUM62", "open_gap_score": OPEN_GAP,
                           "extend_gap_score": EXTEND_GAP, "end_gap_score": END_GAP, **statistics},
             "min_identity": min_identity, "crosscheck": notes, "conflicts": conflicts,
             "mapping": mapping_segments(entity, alignment), "candidates": candidates,
             "fasta": {"uniprot": UNIPROT_FASTA, "seqres": SEQRES_FASTA}}
    return Result(block=block, entity=entity, uniprot=uniprot, statistics=statistics)


def _observed_range(entity: Entity) -> str:
    observed = [residue.author for residue in entity.residues if residue.observed]
    return f"{observed[0]}-{observed[-1]}" if observed else "none"


def write_fasta(kit_dir: Path, pdb_id: str, result: Result) -> None:
    """The two teacher working files: the full UniProt sequence and the SEQRES, with informative headers."""
    uniprot, entity, block = result.uniprot, result.entity, result.block
    covered = [segment["uniprot"] for segment in block["mapping"] if segment["uniprot"] is not None]
    construct = f"UniProt {covered[0][0]}-{covered[-1][1]}" if covered else "no UniProt residue"
    genes = ",".join(uniprot.gene_names) or "?"
    identity = f"{100.0 * result.statistics['identity']:.2f}%"
    uniprot_description = (f"{uniprot.entry_name} {uniprot.protein_name} | OS={uniprot.organism} "
                           f"OX={uniprot.taxon_id} GN={genes} SV={uniprot.sequence_version} | full-length UniProt "
                           f"sequence, {len(uniprot.sequence)} aa | kit {pdb_id}: the construct covers {construct}")
    seqres_description = (f"{entity.description or ''} | SEQRES of entity {entity.entity_id}, chain {entity.chain} "
                          f"(label_asym_id {entity.label_asym_id}), {len(entity.sequence)} aa, label_seq_id "
                          f"{entity.residues[0].label_seq_id}-{entity.residues[-1].label_seq_id}, author "
                          f"{entity.residues[0].author}-{entity.residues[-1].author}, observed author "
                          f"{_observed_range(entity)} | aligned to UniProt {uniprot.accession}: {construct}, "
                          f"identity {identity}")
    records = ((UNIPROT_FASTA, SeqRecord(Seq(uniprot.sequence), id=uniprot.accession,
                                         description=uniprot_description)),
               (SEQRES_FASTA, SeqRecord(Seq(entity.sequence), id=f"{pdb_id}_{entity.chain}",
                                        description=seqres_description)))
    for relative, record in records:
        path = Path(kit_dir) / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as handle:
            SeqIO.write(record, handle, "fasta")


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Map the residues of a kit's protein across PDB author, SEQRES "
                                                 "and UniProt numbering.")
    parser.add_argument("kit_dir", type=Path, help="kit directory holding kit.json, e.g. kits/1ABC")
    parser.add_argument("--uniprot", metavar="ACCESSION",
                        help="UniProt accession to map to, instead of the one in the mmCIF _struct_ref")
    parser.add_argument("--min-identity", type=float, default=DEFAULT_MIN_IDENTITY,
                        help=f"lowest acceptable identity over the aligned region (default: {DEFAULT_MIN_IDENTITY})")
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE,
                        help="directory for cached UniProt FASTA records (default: .cache in the repository)")
    parser.add_argument("--force", action="store_true", help="replace an existing protein block")
    parser.add_argument("--verbose", action="store_true", help="log the files used and the cross-checks")
    args = parser.parse_args(argv)
    if not 0.0 <= args.min_identity <= 1.0:
        parser.error("--min-identity must be between 0 and 1")
    if args.uniprot is not None:
        args.uniprot = args.uniprot.strip().upper()
        if not _ACCESSION_RE.fullmatch(args.uniprot):
            msg = f"--uniprot {args.uniprot}: not a UniProt accession"
            parser.error(msg)
    return args


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    log = get_logger(LOGGER_NAME, args.verbose)
    kit_dir = args.kit_dir
    try:
        state = kitstate.load(kit_dir)
        kitstate.require(state, MUTATION_BLOCK, MUTATION_SCRIPT)
    except kitstate.KitStateError as err:
        log.error(str(err))
        return 2
    if BLOCK in state and not args.force:
        msg = f"{kit_dir / kitstate.STATE_FILE} already has a '{BLOCK}' block; use --force to recompute it"
        log.info(msg)
        return 0
    path = structure_path(kit_dir, state)
    if not path.is_file():
        msg = f"the structure file {path} is missing; re-run scripts/02_pick_ligand.py"
        log.error(msg)
        return 3
    try:
        entity = read_entity(path, target_chain(state))
    except StructureError as err:
        log.error(str(err))
        return 3
    try:
        requested, accession_source = choose_accession(entity, args.uniprot, log)
        uniprot, note = resolve_uniprot(requested, entity, args.cache_dir, log)
        relative = path.relative_to(kit_dir).as_posix()
        result = build(state, entity, uniprot, accession_source, requested, args.min_identity, relative, log, note)
    except UniProtError as err:
        log.error(str(err))
        return 4
    except MappingError as err:
        log.error(str(err))
        return 1
    write_fasta(kit_dir, state["pdb_id"], result)
    kitstate.record(state, BLOCK, result.block, SCRIPT, args)
    kitstate.save(kit_dir, state)
    counts = Counter(conflict["class"] for conflict in result.block["conflicts"])
    summary = ", ".join(f"{count} {kind}" for kind, count in sorted(counts.items())) or "none"
    best = result.block["candidates"][0] if result.block["candidates"] else None
    first = f"; best candidate {best['label']} = {best['p_notation']}" if best else ""
    msg = (f"{state['pdb_id']} chain {entity.chain} -> UniProt {uniprot.accession} ({uniprot.entry_name}), identity "
           f"{100.0 * result.statistics['identity']:.2f}%; conflicts: {summary}{first}")
    print(msg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
