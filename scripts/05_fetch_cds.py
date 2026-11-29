#!/usr/bin/env python3
"""Fetch the reference coding sequence (CDS) of a kit's protein and check that it translates exactly into the
UniProt sequence.

Usage: python scripts/05_fetch_cds.py <kit_dir> [--cds FILE] [--accession ACC] [--table 11]
       [--prefer-strain STRAIN] [--cache-dir DIR] [--force] [--verbose]

The script reads the `protein` block written by scripts/04_protein_sequence.py. The CDS is resolved, in order,
(1) through the EMBL cross-references of the UniProt entry and the ENA browser API, (2) through the NCBI identical
protein group of the UniProt accession and an E-utilities `efetch` of the coding region (needs NCBI_EMAIL), or
(3) from a file given with --cds. Every candidate is validated (length, start codon, single terminal stop, exact
translation under --table); the valid candidate from the structure's strain is preferred. The result goes to the
`cds` block of kit.json and to work/reference_cds.fasta. See doc/05_fetch_cds.md.
"""

import argparse
import csv
import io
import json
import logging
import os
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Final, List, Mapping, Optional, Sequence, Tuple

import requests
from Bio import SeqIO
from Bio.Data import CodonTable
from Bio.Seq import Seq
from Bio.SeqFeature import SeqFeature
from Bio.SeqRecord import SeqRecord

from baxterlite import kitstate
from baxterlite.cache import DEFAULT_CACHE, ResponseCache, digest
from baxterlite.dna import codons, translate
from baxterlite.log import get_logger

SCRIPT: Final[str] = "scripts/05_fetch_cds.py"
LOGGER_NAME: Final[str] = "05_fetch_cds"
BLOCK: Final[str] = "cds"
PROTEIN_BLOCK: Final[str] = "protein"
PROTEIN_SCRIPT: Final[str] = "scripts/04_protein_sequence.py"
CDS_FASTA: Final[str] = "work/reference_cds.fasta"
DEFAULT_TABLE: Final[int] = 11
HTTP_TIMEOUT: Final[float] = 120.0
CACHE_NAMESPACE: Final[str] = "cds"
UNIPROT_REST: Final[str] = "https://rest.uniprot.org/uniprotkb"
ENA_API: Final[str] = "https://www.ebi.ac.uk/ena/browser/api"
ENA_VIEW: Final[str] = "https://www.ebi.ac.uk/ena/browser/view"
EUTILS: Final[str] = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
NCBI_NUCCORE: Final[str] = "https://www.ncbi.nlm.nih.gov/nuccore"
NCBI_TOOL: Final[str] = "baxter-lite"
# NCBI allows 3 requests per second without an API key and 10 with one.
NCBI_INTERVAL: Final[float] = 0.34
NCBI_INTERVAL_WITH_KEY: Final[float] = 0.1
MAX_NCBI_ROWS: Final[int] = 5
MISMATCHES_SHOWN: Final[int] = 5
# UniProt sequence cautions on an EMBL cross-reference: `-` (none) and ALT_INIT (the record starts elsewhere) are
# tried; ALT_FRAME, ALT_SEQ, ALT_TERM and the like describe a translation that cannot match.
NO_CAUTION: Final[str] = "-"
ALT_INIT: Final[str] = "ALT_INIT"
USABLE_STATUSES: Final[Tuple[str, ...]] = (NO_CAUTION, ALT_INIT)

ENA: Final[str] = "ENA"
NCBI: Final[str] = "NCBI"
MANUAL: Final[str] = "manual"
VIA_UNIPROT: Final[str] = "UniProt EMBL cross-reference -> ENA browser API"
VIA_ACCESSION_ENA: Final[str] = "--accession -> ENA browser API"
VIA_IPG: Final[str] = "NCBI identical protein group -> E-utilities efetch of the coding region"
VIA_FILE: Final[str] = "--cds file"

_UNIPROT_STRAIN_RE: Final[re.Pattern[str]] = re.compile(r"\((?:strain|isolate)\s+(?P<strain>[^()]+)\)")
_HEADER_TAG_RE: Final[re.Pattern[str]] = re.compile(r"\[(?P<key>[a-z_]+)=(?P<value>[^\]]*)\]")
_NUCLEOTIDES_RE: Final[re.Pattern[str]] = re.compile(r"[ACGT]*")


class CdsError(Exception):
    """A CDS fails validation against the UniProt sequence."""


class FetchError(Exception):
    """A database request failed or returned something unreadable."""


class ConfigurationError(Exception):
    """The environment lacks a setting a resolution path needs (NCBI_EMAIL for E-utilities)."""


# ---------------------------------------------------------------------------------------------------------------
# Candidates and their validation
# ---------------------------------------------------------------------------------------------------------------

@dataclass
class Candidate:
    """One coding sequence offered for the protein, with what its record says about it."""
    database: str
    resolution: str
    sequence: str
    protein_id: Optional[str] = None
    nucleotide_accession: Optional[str] = None
    location: Optional[str] = None
    organism: Optional[str] = None
    strain: Optional[str] = None
    taxon_id: Optional[int] = None
    gene: Optional[str] = None
    product: Optional[str] = None
    record_transl_table: Optional[int] = None
    partial: bool = False
    alt_init_documented: bool = False
    source: str = ""

    @property
    def label(self) -> str:
        return self.protein_id or self.nucleotide_accession or self.source


@dataclass
class Check:
    """The outcome of validating a candidate: the (possibly trimmed) sequence and the check results."""
    sequence: str
    translation: str
    start_codon: str
    stop_codon: str
    codon_offset: int
    translation_identical: bool
    notes: List[str] = field(default_factory=list)

    def as_dict(self, table: int, uniprot_accession: str, uniprot_length: int) -> Dict[str, Any]:
        return {"passed": True, "codon_table": table, "length_divisible_by_three": True,
                "start_codon": self.start_codon, "stop_codon": self.stop_codon, "internal_stops": [],
                "uniprot_accession": uniprot_accession, "uniprot_length": uniprot_length,
                "translation_length": len(self.translation), "translation_identical": self.translation_identical,
                "codon_offset": self.codon_offset, "tolerances": self.notes}


def codon_table(table: int) -> CodonTable.CodonTable:
    try:
        return CodonTable.unambiguous_dna_by_id[table]
    except KeyError as err:
        msg = f"unknown NCBI translation table {table}"
        raise CdsError(msg) from err


def describe_mismatches(translation: str, uniprot: str, sequence: str, accession: str) -> str:
    """A failure message naming the first few positions where the translation and UniProt differ."""
    triplets = codons(sequence)
    compared = min(len(translation), len(uniprot))
    differences = [index for index in range(compared) if translation[index] != uniprot[index]]
    shown = ", ".join(f"{index + 1} {uniprot[index]}->{translation[index]} (codon {triplets[index]})"
                      for index in differences[:MISMATCHES_SHOWN])
    more = f" (first {MISMATCHES_SHOWN} shown)" if len(differences) > MISMATCHES_SHOWN else ""
    lengths = ""
    if len(translation) != len(uniprot):
        lengths = f"; the translation has {len(translation)} aa, UniProt {accession} {len(uniprot)} aa"
    if not differences:
        return f"the translation differs from UniProt {accession} in length only{lengths}"
    return (f"the translation differs from UniProt {accession} at {len(differences)} of the compared positions"
            f"{more}: {shown} [UniProt numbering, UniProt->translation]{lengths}")


def alternative_start(sequence: str, translation: str, uniprot: str, starts: Sequence[str]) -> Optional[int]:
    """Codons upstream of the UniProt start, if the UniProt Met1 is an in-frame start codon further down the CDS."""
    if not uniprot.startswith("M"):
        return None
    triplets = codons(sequence)
    for offset in range(1, len(translation) - len(uniprot) + 1):
        if triplets[offset] in starts and translation[offset + 1:] == uniprot[1:]:
            return offset
    return None


def validate_cds(sequence: str, uniprot: str, table: int, accession: str, alt_init_documented: bool = False) -> Check:
    """Every hard check on a CDS; raise `CdsError` naming what failed, or return the check results.

    Tolerated, with a note: one leading Met in the translation and not in UniProt (or the reverse), and, when
    `alt_init_documented` (UniProt flags the record ALT_INIT), an alternative translation start: UniProt Met1 read
    from an in-frame start codon downstream of the start of the record, in which case the CDS is trimmed to it.
    """
    sequence = re.sub(r"\s+", "", sequence).upper()
    if not _NUCLEOTIDES_RE.fullmatch(sequence):
        others = sorted(set(sequence) - set("ACGT"))
        msg = f"the CDS contains characters other than A, C, G, T: {', '.join(others)}"
        raise CdsError(msg)
    if len(sequence) % 3:
        msg = (f"the CDS length {len(sequence)} nt is not divisible by three ({len(sequence)} = 3 x "
               f"{len(sequence) // 3} + {len(sequence) % 3})")
        raise CdsError(msg)
    if len(sequence) < 6:
        msg = f"the CDS is {len(sequence)} nt long, too short to hold a start and a stop codon"
        raise CdsError(msg)
    code = codon_table(table)
    triplets = codons(sequence)
    if triplets[0] not in code.start_codons:
        msg = (f"the CDS starts with {triplets[0]}, not a start codon of table {table} "
               f"({', '.join(code.start_codons)})")
        raise CdsError(msg)
    if triplets[-1] not in code.stop_codons:
        msg = f"the CDS ends with {triplets[-1]}, not a stop codon of table {table} ({', '.join(code.stop_codons)})"
        raise CdsError(msg)
    internal = [(number, codon) for number, codon in enumerate(triplets[:-1], start=1) if codon in code.stop_codons]
    if internal:
        shown = ", ".join(f"{codon} at codon {number} (nt {3 * number - 2}-{3 * number})"
                          for number, codon in internal[:MISMATCHES_SHOWN])
        msg = f"the CDS has {len(internal)} internal stop codon(s) under table {table}: {shown}"
        raise CdsError(msg)
    translation = translate(sequence, table)
    notes: List[str] = []
    if triplets[0] != "ATG":
        notes.append(f"start codon {triplets[0]} (a start codon of table {table}), read as Met")
    if translation == uniprot:
        return Check(sequence, translation, triplets[0], triplets[-1], 0, True, notes)
    if translation == "M" + uniprot:
        notes.append(f"the translation has a leading Met that UniProt {accession} lacks; CDS codon n encodes "
                     f"UniProt residue n-1")
        return Check(sequence, translation, triplets[0], triplets[-1], 1, False, notes)
    if uniprot == "M" + translation:
        notes.append(f"UniProt {accession} has a leading Met that the translation lacks; CDS codon n encodes "
                     f"UniProt residue n+1")
        return Check(sequence, translation, triplets[0], triplets[-1], -1, False, notes)
    offset = alternative_start(sequence, translation, uniprot, code.start_codons)
    if offset is not None and alt_init_documented:
        trimmed = sequence[3 * offset:]
        notes.append(f"alternative translation start (UniProt {ALT_INIT}): UniProt {accession} Met1 is codon "
                     f"{offset + 1} ({triplets[offset]}) of the record; the {3 * offset} nt upstream were removed")
        trimmed_translation = translate(trimmed, table)
        return Check(trimmed, trimmed_translation, triplets[offset], triplets[-1], 0, True, notes)
    if offset is not None:
        msg = (f"the translation starts {offset} codons upstream of UniProt {accession} Met1 (codon {offset + 1}, "
               f"{triplets[offset]}), an alternative start that nothing documents; trim the CDS and pass it with "
               f"--cds if that start is right")
        raise CdsError(msg)
    raise CdsError(describe_mismatches(translation, uniprot, sequence, accession))


# ---------------------------------------------------------------------------------------------------------------
# Strain
# ---------------------------------------------------------------------------------------------------------------

def _strain_key(strain: str) -> str:
    key = re.sub(r"[^a-z0-9]", "", strain.lower())
    return re.sub(r"^(?:strain|str)", "", key)


def strains_match(first: Optional[str], second: Optional[str]) -> Optional[bool]:
    """Whether two strain designations name the same strain; `None` when either is unknown.

    Designations are compared without case and punctuation (K-12 = K12), each alternative of a UniProt
    `ATCC 25618 / H37Rv` against each of the other, and a sub-strain matches its strain (K-12 substr. MG1655 = K-12).
    """
    if not first or not second:
        return None
    for one in (_strain_key(part) for part in first.split("/")):
        for other in (_strain_key(part) for part in second.split("/")):
            if one and other and (one == other or one.startswith(other) or other.startswith(one)):
                return True
    return False


def structure_strain(protein: Mapping[str, Any], prefer: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
    """The strain to prefer and where it was read: --prefer-strain, the mmCIF source, or the UniProt organism."""
    if prefer:
        return prefer, "--prefer-strain"
    from_structure = (protein.get("structure_source") or {}).get("strain")
    if from_structure:
        return str(from_structure), "mmCIF entity source"
    match = _UNIPROT_STRAIN_RE.search(protein.get("organism") or "")
    if match:
        return match.group("strain").strip(), "UniProt organism"
    return None, None


# ---------------------------------------------------------------------------------------------------------------
# Network, cached
# ---------------------------------------------------------------------------------------------------------------

def cached_text(cache: ResponseCache, kind: str, key: str, url: str, params: Optional[Mapping[str, Any]],
                log: logging.Logger, before: Optional[Any] = None) -> str:
    """The body of a GET request, from `<cache>/<kind>/<key>.json` or from the network (and then cached)."""
    stored = cache.get(kind, key)
    if stored is not None:
        msg = f"{kind} {key}: using the cached response"
        log.debug(msg)
        return stored["text"]
    if before is not None:
        before()
    public_params = {key: value for key, value in (params or {}).items() if key not in ("email", "api_key")}
    msg = f"fetching {url} {public_params}" if public_params else f"fetching {url}"
    log.info(msg)
    try:
        response = requests.get(url, params=params, timeout=HTTP_TIMEOUT)
        response.raise_for_status()
    except requests.RequestException as err:
        msg = f"request {url} {public_params} failed with {type(err).__name__}: {_status(err)}"
        raise FetchError(msg) from err
    entry = {"url": url, "params": public_params, "text": response.text}
    cache.put(kind, key, entry)
    return response.text


def _status(err: requests.RequestException) -> str:
    """The HTTP status of a failed request, or the error text; never the URL, which may carry the NCBI email."""
    response = getattr(err, "response", None)
    if response is not None:
        return f"HTTP {response.status_code}"
    return str(err).split(" for url:")[0]


@dataclass
class EmblReference:
    """An EMBL cross-reference of a UniProt entry; `status` is UniProt's sequence caution (`-` when none)."""
    nucleotide: str
    protein_id: str
    status: str

    @property
    def usable(self) -> bool:
        return self.status in USABLE_STATUSES


def uniprot_cross_references(accession: str, cache: ResponseCache, log: logging.Logger) -> List[EmblReference]:
    """The EMBL cross-references with a protein id, unflagged ones first, then those flagged ALT_INIT."""
    url = f"{UNIPROT_REST}/{accession}.json"
    params = {"fields": "xref_embl"}
    text = cached_text(cache, "uniprot_xrefs", accession, url, params, log)
    try:
        body = json.loads(text)
    except ValueError as err:
        msg = f"UniProt returned no readable record for {accession}: {err}"
        raise FetchError(msg) from err
    references: List[EmblReference] = []
    for reference in body.get("uniProtKBCrossReferences") or []:
        if reference.get("database") != "EMBL":
            continue
        properties = {item.get("key"): item.get("value") for item in reference.get("properties") or []}
        protein_id = properties.get("ProteinId")
        if protein_id and protein_id != "-":
            status = str(properties.get("Status") or "-")
            references.append(EmblReference(str(reference.get("id")), str(protein_id), status))
    return sorted(references, key=lambda item: USABLE_STATUSES.index(item.status) if item.usable else 99)


def _first(qualifiers: Mapping[str, List[str]], key: str) -> Optional[str]:
    values = qualifiers.get(key)
    return str(values[0]).strip() if values else None


def _taxon(qualifiers: Mapping[str, List[str]]) -> Optional[int]:
    for value in qualifiers.get("db_xref") or []:
        if value.startswith("taxon:") and value[6:].isdigit():
            return int(value[6:])
    return None


def _strain(qualifiers: Mapping[str, List[str]]) -> Optional[str]:
    strain = _first(qualifiers, "strain")
    sub_strain = _first(qualifiers, "sub_strain")
    if strain and sub_strain:
        return f"{strain} substr. {sub_strain}"
    return strain or sub_strain or _first(qualifiers, "isolate")


def _location_text(feature: SeqFeature) -> Tuple[str, bool]:
    """INSDC-style location (`X57102.1:148..912`, `complement(...)`) and whether it is partial."""
    location = feature.location
    partial = type(location.start).__name__ != "ExactPosition" or type(location.end).__name__ != "ExactPosition"
    reference = f"{location.ref}:" if location.ref else ""
    text = f"{reference}{int(location.start) + 1}..{int(location.end)}"
    return (f"complement({text})" if location.strand == -1 else text), partial


def parse_ena_record(text: str) -> Candidate:
    """A candidate from an ENA browser API EMBL-format CDS record (`/embl/<protein_id>`)."""
    try:
        record = SeqIO.read(io.StringIO(text), "embl")
    except ValueError as err:
        msg = f"not a single EMBL record: {err}"
        raise FetchError(msg) from err
    source = next((feature for feature in record.features if feature.type == "source"), None)
    cds = next((feature for feature in record.features if feature.type == "CDS"), None)
    if cds is None:
        msg = f"the ENA record {record.id} has no CDS feature"
        raise FetchError(msg)
    source_qualifiers = source.qualifiers if source is not None else {}
    location, partial = _location_text(cds)
    codon_start = _first(cds.qualifiers, "codon_start")
    table = _first(cds.qualifiers, "transl_table")
    nucleotide = cds.location.ref or (record.annotations.get("accessions") or [None])[0]
    protein_id = _first(cds.qualifiers, "protein_id") or record.id
    return Candidate(database=ENA, resolution=VIA_UNIPROT, sequence=str(record.seq).upper(), protein_id=protein_id,
                     nucleotide_accession=nucleotide, location=location,
                     organism=_first(source_qualifiers, "organism") or record.annotations.get("organism"),
                     strain=_strain(source_qualifiers), taxon_id=_taxon(source_qualifiers),
                     gene=_first(cds.qualifiers, "gene"), product=_first(cds.qualifiers, "product"),
                     record_transl_table=int(table) if table and table.isdigit() else None,
                     partial=partial or (codon_start not in (None, "1")), source=f"{ENA_VIEW}/{protein_id}")


def fetch_ena(protein_id: str, cache: ResponseCache, log: logging.Logger) -> Candidate:
    url = f"{ENA_API}/embl/{protein_id}"
    text = cached_text(cache, "ena", protein_id, url, None, log)
    if not text.strip():
        msg = f"ENA returned an empty record for {protein_id}"
        raise FetchError(msg)
    return parse_ena_record(text)


class Eutils:
    """NCBI E-utilities with the contact address NCBI requires and its rate limit."""

    def __init__(self, cache: ResponseCache, log: logging.Logger) -> None:
        self.cache = cache
        self.log = log
        self._email: Optional[str] = None
        self._last = 0.0

    @property
    def email(self) -> str:
        if self._email is None:
            self._email = ncbi_email()
        return self._email

    def _wait(self) -> None:
        interval = NCBI_INTERVAL_WITH_KEY if os.environ.get("NCBI_API_KEY") else NCBI_INTERVAL
        pause = self._last + interval - time.monotonic()
        if pause > 0:
            time.sleep(pause)
        self._last = time.monotonic()

    def efetch(self, kind: str, params: Mapping[str, Any]) -> str:
        key = digest(dict(params))
        if self.cache.get(kind, key) is None:
            full = {**params, "tool": NCBI_TOOL, "email": self.email}
            if os.environ.get("NCBI_API_KEY"):
                full["api_key"] = os.environ["NCBI_API_KEY"]
        else:
            full = dict(params)
        return cached_text(self.cache, kind, key, f"{EUTILS}/efetch.fcgi", full, self.log, before=self._wait)


def ncbi_email() -> str:
    """The contact address for E-utilities, from NCBI_EMAIL; raise `ConfigurationError` when it is unset."""
    email = os.environ.get("NCBI_EMAIL", "").strip()
    if not email:
        msg = ("NCBI E-utilities require a contact address: set NCBI_EMAIL (export NCBI_EMAIL=you@example.org), or "
               "supply the CDS by hand with --cds FILE")
        raise ConfigurationError(msg)
    return email


@dataclass
class IpgRow:
    """One coding region of an NCBI identical protein group report."""
    source: str
    nucleotide: str
    start: int
    stop: int
    strand: str
    protein: str
    organism: str
    strain: str


def parse_ipg_report(text: str) -> List[IpgRow]:
    """The rows of an IPG report that point at a nucleotide region."""
    rows: List[IpgRow] = []
    for row in csv.DictReader(io.StringIO(text), delimiter="\t"):
        nucleotide = (row.get("Nucleotide Accession") or "").strip()
        start, stop = (row.get("Start") or "").strip(), (row.get("Stop") or "").strip()
        if not nucleotide or nucleotide == "N/A" or not start.isdigit() or not stop.isdigit():
            continue
        rows.append(IpgRow(source=row.get("Source") or "", nucleotide=nucleotide, start=int(start), stop=int(stop),
                           strand=(row.get("Strand") or "+").strip(), protein=(row.get("Protein") or "").strip(),
                           organism=(row.get("Organism") or "").strip(), strain=(row.get("Strain") or "").strip()))
    return rows


def rank_ipg_rows(rows: Sequence[IpgRow], wanted_strain: Optional[str], species: Optional[str],
                  skip: Sequence[str]) -> List[IpgRow]:
    """Rows in the order to try them: the wanted strain first, then the same species, INSDC before RefSeq."""
    def key(item: Tuple[int, IpgRow]) -> Tuple[Any, ...]:
        order, row = item
        strain = row.strain or row.organism
        same_species = bool(species) and row.organism.lower().startswith(species.lower())
        return (strains_match(wanted_strain, strain) is not True, not same_species, row.source != "INSDC", order)
    fresh = [(order, row) for order, row in enumerate(rows) if row.protein not in skip]
    return [row for _order, row in sorted(fresh, key=key)]


def fetch_ncbi_region(eutils: Eutils, row: IpgRow) -> Candidate:
    """The coding region of an IPG row as a GenBank record from `efetch db=nuccore`."""
    strand = "2" if row.strand == "-" else "1"
    params = {"db": "nuccore", "id": row.nucleotide, "seq_start": row.start, "seq_stop": row.stop,
              "strand": strand, "rettype": "gb", "retmode": "text"}
    text = eutils.efetch("ncbi_nuccore", params)
    try:
        record = SeqIO.read(io.StringIO(text), "genbank")
    except ValueError as err:
        msg = f"NCBI returned no readable GenBank record for {row.nucleotide} {row.start}..{row.stop}: {err}"
        raise FetchError(msg) from err
    source = next((feature for feature in record.features if feature.type == "source"), None)
    qualifiers = source.qualifiers if source is not None else {}
    location = f"{row.nucleotide}:{row.start}..{row.stop}"
    url = f"{NCBI_NUCCORE}/{row.nucleotide}?from={row.start}&to={row.stop}&strand={strand}"
    return Candidate(database=NCBI, resolution=VIA_IPG, sequence=str(record.seq).upper(), protein_id=row.protein,
                     nucleotide_accession=row.nucleotide,
                     location=f"complement({location})" if strand == "2" else location,
                     organism=_first(qualifiers, "organism") or row.organism,
                     strain=_strain(qualifiers) or row.strain or None, taxon_id=_taxon(qualifiers), source=url)


def read_manual_cds(path: Path) -> Candidate:
    """A candidate from a FASTA file (or a bare sequence); `[organism=...]`, `[strain=...]`, `[protein_id=...]`
    and `[gene=...]` tags in the header are read when present."""
    text = Path(path).read_text(encoding="utf-8")
    header = ""
    if text.lstrip().startswith(">"):
        records = list(SeqIO.parse(io.StringIO(text), "fasta"))
        if len(records) != 1:
            msg = f"{path} holds {len(records)} FASTA records; --cds needs exactly one"
            raise CdsError(msg)
        header, sequence = records[0].description, str(records[0].seq)
    else:
        sequence = text
    tags = {match.group("key"): match.group("value").strip() for match in _HEADER_TAG_RE.finditer(header)}
    return Candidate(database=MANUAL, resolution=VIA_FILE, sequence=re.sub(r"\s+", "", sequence).upper(),
                     protein_id=tags.get("protein_id"), organism=tags.get("organism"), strain=tags.get("strain"),
                     gene=tags.get("gene"), product=tags.get("protein"), source=f"file:{path}")


# ---------------------------------------------------------------------------------------------------------------
# Resolution
# ---------------------------------------------------------------------------------------------------------------

@dataclass
class Evaluated:
    candidate: Candidate
    check: Optional[Check]
    error: Optional[str]
    strain_match: Optional[bool]

    @property
    def rank(self) -> Tuple[Any, ...]:
        """Lower is better: valid first, then the structure's strain (unknown before different), then fewest notes."""
        strain = {True: 0, None: 1, False: 2}[self.strain_match]
        return (self.check is None, strain, len(self.check.notes) if self.check else 0)

    def summary(self) -> Dict[str, Any]:
        outcome = "valid" if self.check is not None else "rejected"
        entry = {"database": self.candidate.database, "protein_id": self.candidate.protein_id,
                 "nucleotide_accession": self.candidate.nucleotide_accession, "location": self.candidate.location,
                 "organism": self.candidate.organism, "strain": self.candidate.strain,
                 "strain_matches_structure": self.strain_match, "outcome": outcome}
        if self.error:
            entry["reason"] = self.error
        elif self.check is not None and self.check.notes:
            entry["tolerances"] = self.check.notes
        return entry


def evaluate(candidate: Candidate, uniprot: str, accession: str, table: int, wanted_strain: Optional[str],
             log: logging.Logger) -> Evaluated:
    match = strains_match(wanted_strain, candidate.strain or _uniprot_style_strain(candidate.organism))
    if candidate.partial:
        error = f"the record marks the CDS {candidate.location} as partial"
        check = None
    else:
        try:
            check = validate_cds(candidate.sequence, uniprot, table, accession, candidate.alt_init_documented)
            error = None
        except CdsError as err:
            check, error = None, str(err)
    if error:
        msg = f"{candidate.database} {candidate.label} rejected: {error}"
        log.info(msg)
    else:
        msg = (f"{candidate.database} {candidate.label} ({candidate.organism}, strain {candidate.strain}) passes "
               f"every check")
        log.info(msg)
    return Evaluated(candidate=candidate, check=check, error=error, strain_match=match)


def _uniprot_style_strain(organism: Optional[str]) -> Optional[str]:
    match = _UNIPROT_STRAIN_RE.search(organism or "")
    return match.group("strain").strip() if match else None


def _species(organism: Optional[str]) -> Optional[str]:
    words = (organism or "").split()
    return " ".join(words[:2]) if len(words) >= 2 else None


def _good_enough(evaluated: Sequence[Evaluated], wanted_strain: Optional[str]) -> bool:
    valid = [item for item in evaluated if item.check is not None]
    if not valid:
        return False
    return wanted_strain is None or any(item.strain_match is not False for item in valid)


def resolve(protein: Mapping[str, Any], args: argparse.Namespace, cache_dir: Optional[Path],
            log: logging.Logger) -> Tuple[Evaluated, List[Evaluated]]:
    """The best valid candidate and every candidate considered, following the resolution order."""
    accession = str(protein["accession"])
    uniprot = str(protein["uniprot_sequence"])
    wanted_strain, _strain_source = structure_strain(protein, args.prefer_strain)
    cache = ResponseCache(cache_dir, namespace=CACHE_NAMESPACE)
    considered: List[Evaluated] = []

    def consider(candidate: Candidate) -> None:
        considered.append(evaluate(candidate, uniprot, accession, args.table, wanted_strain, log))

    if args.cds is not None:
        consider(read_manual_cds(args.cds))
        return _best(considered, accession), considered
    if args.accession:
        references = [EmblReference(nucleotide="", protein_id=args.accession, status=NO_CAUTION)]
        resolution = VIA_ACCESSION_ENA
    else:
        references = uniprot_cross_references(accession, cache, log)
        resolution = VIA_UNIPROT
        if not references:
            msg = f"UniProt {accession} has no EMBL cross-reference with a protein id"
            log.info(msg)
    for reference in references:
        protein_id = reference.protein_id
        error = None
        if not reference.usable:
            error = f"UniProt flags this cross-reference {reference.status}; not fetched"
        else:
            try:
                candidate = fetch_ena(protein_id, cache, log)
            except FetchError as err:
                error = str(err)
                msg = f"ENA {protein_id}: {err}"
                log.warning(msg)
        if error is not None:
            failed = Candidate(database=ENA, resolution=resolution, sequence="", protein_id=protein_id,
                               nucleotide_accession=reference.nucleotide or None)
            considered.append(Evaluated(candidate=failed, check=None, error=error, strain_match=None))
            continue
        candidate.resolution = resolution
        candidate.alt_init_documented = reference.status == ALT_INIT
        consider(candidate)
    if not _good_enough(considered, wanted_strain):
        _try_ncbi(protein, args.accession or accession, wanted_strain, considered, consider, cache, log)
    return _best(considered, accession), considered


def _try_ncbi(protein: Mapping[str, Any], query: str, wanted_strain: Optional[str], considered: List[Evaluated],
              consider: Any, cache: ResponseCache, log: logging.Logger) -> None:
    """The NCBI path: the identical protein group of `query`, then `efetch` of the best-ranked coding regions."""
    has_valid = any(item.check is not None for item in considered)
    eutils = Eutils(cache, log)
    try:
        params = {"db": "protein", "id": query, "rettype": "ipg", "retmode": "text"}
        report = eutils.efetch("ncbi_ipg", params)
    except ConfigurationError as err:
        if not has_valid:
            raise
        msg = f"no CDS from strain {wanted_strain} through ENA, and the NCBI path is unavailable: {err}"
        log.warning(msg)
        return
    except FetchError as err:
        msg = f"NCBI identical protein group of {query}: {err}"
        log.warning(msg)
        return
    tried = [item.candidate.protein_id for item in considered if item.candidate.protein_id and item.candidate.sequence]
    rows = rank_ipg_rows(parse_ipg_report(report), wanted_strain, _species(protein.get("organism")), tried)
    msg = f"NCBI identical protein group of {query}: {len(rows)} coding regions not yet tried"
    log.info(msg)
    for row in rows[:MAX_NCBI_ROWS]:
        try:
            consider(fetch_ncbi_region(eutils, row))
        except FetchError as err:
            msg = f"NCBI {row.protein} {row.nucleotide}: {err}"
            log.warning(msg)
            continue
        if _good_enough(considered, wanted_strain) and considered[-1].strain_match is not False:
            return


def _best(considered: Sequence[Evaluated], accession: str) -> Evaluated:
    if not considered:
        msg = (f"no coding sequence found for UniProt {accession}: no cross-reference resolved; supply one with "
               f"--accession or --cds FILE")
        raise CdsError(msg)
    best = min(enumerate(considered), key=lambda item: (item[1].rank, item[0]))[1]
    if best.check is None:
        reasons = "; ".join(f"{item.candidate.database} {item.candidate.label}: {item.error}" for item in considered)
        msg = f"no candidate CDS translates into UniProt {accession}: {reasons}"
        raise CdsError(msg)
    return best


# ---------------------------------------------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------------------------------------------

def build_block(protein: Mapping[str, Any], best: Evaluated, considered: Sequence[Evaluated], table: int,
                prefer_strain: Optional[str], log: logging.Logger) -> Dict[str, Any]:
    candidate, check = best.candidate, best.check
    wanted_strain, strain_source = structure_strain(protein, prefer_strain)
    accession = str(protein["accession"])
    notes = list(check.notes)
    if best.strain_match is False:
        note = (f"strain mismatch: the CDS is from strain {candidate.strain}, the structure from {wanted_strain} "
                f"({strain_source}); strain differences may show up as further sequence differences")
        notes.append(note)
        log.warning(note)
    elif best.strain_match is None:
        note = "the strain of the CDS or of the structure is unknown; no strain comparison was possible"
        notes.append(note)
    if candidate.record_transl_table is not None and candidate.record_transl_table != table:
        note = f"the record names translation table {candidate.record_transl_table}; table {table} was used"
        notes.append(note)
        log.warning(note)
    accessions = {"protein_id": candidate.protein_id, "nucleotide": candidate.nucleotide_accession,
                  "location": candidate.location}
    translation_check = check.as_dict(table, accession, len(protein["uniprot_sequence"]))
    return {"source": candidate.source, "database": candidate.database, "resolution": candidate.resolution,
            "accessions": accessions, "protein_id": candidate.protein_id, "uniprot_accession": accession,
            "organism": candidate.organism, "strain": candidate.strain, "taxon_id": candidate.taxon_id,
            "gene": candidate.gene, "product": candidate.product, "length_nt": len(check.sequence),
            "codon_table": table, "record_transl_table": candidate.record_transl_table,
            "sequence": check.sequence, "translation_check": translation_check,
            "strain_matches_structure": best.strain_match, "structure_strain": wanted_strain,
            "structure_strain_source": strain_source, "notes": notes,
            "candidates": [item.summary() for item in considered], "fasta": CDS_FASTA}


def fasta_description(block: Mapping[str, Any], protein: Mapping[str, Any], kit_id: str) -> str:
    check = block["translation_check"]
    identity = "identical" if check["translation_identical"] else f"codon offset {check['codon_offset']}"
    strain = block["strain"] or "unknown"
    match = {True: "same as structure", False: f"structure: {block['structure_strain']}",
             None: "structure strain unknown"}[block["strain_matches_structure"]]
    where = block["accessions"]["location"] or block["source"]
    gene = block["gene"] or next(iter(protein.get("gene_names") or []), "")
    name = " ".join(part for part in (gene, block["product"] or protein.get("protein_name") or "") if part)
    return (f"{name or 'CDS'} | {block['organism']} "
            f"strain {strain} ({match}) | {block['database']} {where} | {block['length_nt']} nt, table "
            f"{block['codon_table']}, {check['start_codon']}...{check['stop_codon']} | translates to UniProt "
            f"{block['uniprot_accession']} ({protein.get('entry_name')}) {check['uniprot_length']} aa, {identity} "
            f"| kit {kit_id} reference CDS")


def write_fasta(kit_dir: Path, kit_id: str, block: Mapping[str, Any], protein: Mapping[str, Any]) -> Path:
    record_id = block["protein_id"] or f"{kit_id}_reference_cds"
    record = SeqRecord(Seq(block["sequence"]), id=record_id, description=fasta_description(block, protein, kit_id))
    path = Path(kit_dir) / CDS_FASTA
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        SeqIO.write(record, handle, "fasta")
    return path


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fetch the reference CDS of a kit's protein and check that it "
                                                 "translates exactly into the UniProt sequence.")
    parser.add_argument("kit_dir", type=Path, help="kit directory holding kit.json, e.g. kits/1ABC")
    parser.add_argument("--cds", type=Path, metavar="FILE",
                        help="use the CDS in this FASTA (or plain sequence) file instead of resolving one")
    parser.add_argument("--accession", metavar="ACC",
                        help="INSDC protein id of the CDS to use (e.g. CAA40386.1), instead of the UniProt "
                             "cross-references")
    parser.add_argument("--table", type=int, default=DEFAULT_TABLE,
                        help=f"NCBI translation table (default: {DEFAULT_TABLE}, bacterial)")
    parser.add_argument("--prefer-strain", metavar="STRAIN",
                        help="strain to prefer, instead of the strain of the structure")
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE,
                        help="directory for cached responses (default: .cache in the repository)")
    parser.add_argument("--force", action="store_true", help="replace an existing cds block")
    parser.add_argument("--verbose", action="store_true", help="log cache use and every candidate")
    args = parser.parse_args(argv)
    if args.table not in CodonTable.unambiguous_dna_by_id:
        msg = f"--table {args.table}: not an NCBI translation table"
        parser.error(msg)
    if args.cds is not None and args.accession:
        parser.error("--cds and --accession exclude each other")
    if args.cds is not None and not args.cds.is_file():
        msg = f"--cds {args.cds}: no such file"
        parser.error(msg)
    if args.accession:
        args.accession = args.accession.strip()
    return args


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    log = get_logger(LOGGER_NAME, args.verbose)
    kit_dir = args.kit_dir
    try:
        state = kitstate.load(kit_dir)
        protein = kitstate.require(state, PROTEIN_BLOCK, PROTEIN_SCRIPT)
    except kitstate.KitStateError as err:
        log.error(str(err))
        return 2
    if BLOCK in state and not args.force:
        msg = f"{kit_dir / kitstate.STATE_FILE} already has a '{BLOCK}' block; use --force to recompute it"
        log.info(msg)
        return 0
    try:
        best, considered = resolve(protein, args, args.cache_dir, log)
    except ConfigurationError as err:
        log.error(str(err))
        return 5
    except FetchError as err:
        log.error(str(err))
        return 4
    except CdsError as err:
        log.error(str(err))
        return 1
    block = build_block(protein, best, considered, args.table, args.prefer_strain, log)
    write_fasta(kit_dir, state["kit_id"], block, protein)
    kitstate.record(state, BLOCK, block, SCRIPT, args)
    kitstate.save(kit_dir, state)
    strain = {True: "same strain as the structure", False: "DIFFERENT strain from the structure",
              None: "strain comparison not possible"}[block["strain_matches_structure"]]
    identity = "identical" if block["translation_check"]["translation_identical"] else "tolerated difference"
    msg = (f"{state['kit_id']}: {block['database']} {block['protein_id'] or block['source']} "
           f"({block['organism']}, strain {block['strain']}), {block['length_nt']} nt -> UniProt "
           f"{block['uniprot_accession']}, {identity}; {strain}; via {block['resolution']}")
    print(msg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
