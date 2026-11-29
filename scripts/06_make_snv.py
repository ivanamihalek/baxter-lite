#!/usr/bin/env python3
"""Design the single-nucleotide substitution of a kit and write the student's sequence file.

Usage: python scripts/06_make_snv.py <kit_dir> [--pick N] [--wrap 60] [--plain] [--force] [--verbose]

The script reads the `mutation` block (step 3), the `protein` block (step 4) and the `cds` block (step 5). It walks
the ranked candidates in order and takes the first one that a single base change of the reference CDS can produce;
among the base changes that reach it, a transition is preferred over a transversion, and one that leaves the common
restriction sites alone over one that creates or destroys a site. The mutated CDS is re-translated and checked to
differ from the reference protein at exactly the intended residue, then written to student/sequence.fasta under a
neutral header (the exercise code only, never the kit id, which is a PDB id). The result goes to the `snv` block of
kit.json. See doc/06_make_snv.md.
"""

import argparse
import logging
import sys
from dataclasses import dataclass, field
from pathlib import Path
from string import ascii_letters
from typing import Any, Dict, Final, FrozenSet, List, Mapping, Optional, Sequence, Tuple

from Bio.Data import CodonTable

from baxterlite import aminoacids as aa
from baxterlite import kitstate
from baxterlite.dna import codons, translate
from baxterlite.log import get_logger

SCRIPT: Final[str] = "scripts/06_make_snv.py"
LOGGER_NAME: Final[str] = "06_make_snv"
BLOCK: Final[str] = "snv"
MUTATION_BLOCK: Final[str] = "mutation"
MUTATION_SCRIPT: Final[str] = "scripts/03_design_mutation.py"
PROTEIN_BLOCK: Final[str] = "protein"
PROTEIN_SCRIPT: Final[str] = "scripts/04_protein_sequence.py"
CDS_BLOCK: Final[str] = "cds"
CDS_SCRIPT: Final[str] = "scripts/05_fetch_cds.py"
STUDENT_FASTA: Final[str] = "student/sequence.fasta"
STUDENT_PLAIN: Final[str] = "student/sequence.txt"
DEFAULT_WRAP: Final[int] = 60
BASES: Final[str] = "ACGT"
PURINES: Final[FrozenSet[str]] = frozenset("AG")
PYRIMIDINES: Final[FrozenSet[str]] = frozenset("CT")
TRANSITION: Final[str] = "transition"
TRANSVERSION: Final[str] = "transversion"
STOP: Final[str] = "*"

# Recognition sites of restriction enzymes common in cloning work, all palindromic, so one strand is enough.
RESTRICTION_SITES: Final[Dict[str, str]] = {
    "EcoRI": "GAATTC", "BamHI": "GGATCC", "HindIII": "AAGCTT", "XhoI": "CTCGAG", "NdeI": "CATATG", "NcoI": "CCATGG",
    "XbaI": "TCTAGA", "SalI": "GTCGAC", "PstI": "CTGCAG", "KpnI": "GGTACC", "SacI": "GAGCTC", "SmaI": "CCCGGG",
    "EcoRV": "GATATC", "BglII": "AGATCT", "NheI": "GCTAGC", "SpeI": "ACTAGT", "ClaI": "ATCGAT", "NotI": "GCGGCCGC"}
_COMPLEMENT: Final[Dict[int, int]] = str.maketrans("ACGT", "TGCA")


class SnvError(Exception):
    """No candidate can be made with one base change, or the one asked for with --pick cannot."""


class InconsistentBlocksError(Exception):
    """The `mutation`, `protein` and `cds` blocks do not describe the same protein."""


class SnvBugError(RuntimeError):
    """The mutated CDS does not say what was designed; this is a bug in this script, not a user error."""


def _reverse_complement(sequence: str) -> str:
    return sequence.translate(_COMPLEMENT)[::-1]


for _enzyme, _site in RESTRICTION_SITES.items():
    if _reverse_complement(_site) != _site:
        _msg = f"restriction site {_enzyme} {_site} is not palindromic"
        raise RuntimeError(_msg)


# ---------------------------------------------------------------------------------------------------------------
# Base changes
# ---------------------------------------------------------------------------------------------------------------

@dataclass
class Candidate:
    """One ranked candidate, as the `mutation` and `protein` blocks describe it."""
    rank: int
    label: str
    uniprot_position: int
    wild: str
    target: str
    auth_seq_id: Optional[int] = None
    auth_ins_code: Optional[str] = None
    label_seq_id: Optional[int] = None


@dataclass
class BaseChange:
    """One single-base change of a codon and what it does."""
    cds_position: int
    codon_number: int
    codon_position: int
    ref_base: str
    alt_base: str
    codon_ref: str
    codon_alt: str
    amino_acid: str
    kind: str
    sites_created: List[str] = field(default_factory=list)
    sites_destroyed: List[str] = field(default_factory=list)

    @property
    def c_notation(self) -> str:
        return f"c.{self.cds_position}{self.ref_base}>{self.alt_base}"

    @property
    def changes_sites(self) -> bool:
        return bool(self.sites_created or self.sites_destroyed)

    def preference(self) -> Tuple[bool, bool, int]:
        """Sort key: transitions first, then changes that leave the restriction sites alone, then CDS order."""
        return self.kind != TRANSITION, self.changes_sites, self.cds_position

    def summary(self, reason: Optional[str] = None) -> Dict[str, Any]:
        entry = {"c_notation": self.c_notation, "cds_position": self.cds_position,
                 "codon_position": self.codon_position, "ref_base": self.ref_base, "alt_base": self.alt_base,
                 "codon_alt": self.codon_alt, "amino_acid": three_or_stop(self.amino_acid), "type": self.kind}
        if reason is not None:
            entry["reason"] = reason
        return entry


@dataclass
class Design:
    """The outcome of the candidate walk."""
    candidate: Candidate
    chosen: BaseChange
    discarded_alternatives: List[Dict[str, Any]]
    skipped: List[Dict[str, Any]]


def three_or_stop(letter: str) -> str:
    """Title-case three-letter code of a residue, or `Ter` for a stop."""
    if letter == STOP:
        return "Ter"
    code = aa.ONE_TO_THREE[letter]
    return code[0] + code[1:].lower()


def substitution_type(ref_base: str, alt_base: str) -> str:
    """`transition` (purine <-> purine, pyrimidine <-> pyrimidine) or `transversion`."""
    same_class = {ref_base, alt_base} <= PURINES or {ref_base, alt_base} <= PYRIMIDINES
    return TRANSITION if same_class else TRANSVERSION


def translate_codon(codon: str, code: CodonTable.CodonTable) -> str:
    """One-letter amino acid of a codon under `code`, or `*` for a stop."""
    return STOP if codon in code.stop_codons else code.forward_table[codon]


def site_positions(sequence: str, site: str, around: int) -> List[int]:
    """1-based start positions of the occurrences of `site` that cover the 0-based position `around`."""
    first = max(0, around - len(site) + 1)
    return [start + 1 for start in range(first, around + 1) if sequence[start:start + len(site)] == site]


def restriction_changes(reference: str, mutant: str, index: int) -> Tuple[List[str], List[str]]:
    """Enzymes whose site the change at 0-based `index` creates, and those whose site it destroys."""
    created: List[str] = []
    destroyed: List[str] = []
    for enzyme, site in RESTRICTION_SITES.items():
        before = site_positions(reference, site, index)
        after = site_positions(mutant, site, index)
        if after and not before:
            created.append(enzyme)
        if before and not after:
            destroyed.append(enzyme)
    return created, destroyed


def single_base_changes(sequence: str, codon_number: int, code: CodonTable.CodonTable) -> List[BaseChange]:
    """All nine single-base changes of codon `codon_number` (1-based) of `sequence`."""
    start = 3 * (codon_number - 1)
    codon_ref = sequence[start:start + 3]
    changes: List[BaseChange] = []
    for offset in range(3):
        ref_base = codon_ref[offset]
        for alt_base in BASES:
            if alt_base == ref_base:
                continue
            codon_alt = codon_ref[:offset] + alt_base + codon_ref[offset + 1:]
            index = start + offset
            mutant = sequence[:index] + alt_base + sequence[index + 1:]
            created, destroyed = restriction_changes(sequence, mutant, index)
            change = BaseChange(index + 1, codon_number, offset + 1, ref_base, alt_base, codon_ref, codon_alt,
                                translate_codon(codon_alt, code), substitution_type(ref_base, alt_base), created,
                                destroyed)
            changes.append(change)
    return changes


def nucleotide_distance(codon: str, target: str, code: CodonTable.CodonTable) -> int:
    """The fewest base changes that turn `codon` into a codon for `target`."""
    targets = [other for other, letter in code.forward_table.items() if letter == target]
    return min(sum(1 for one, two in zip(codon, other) if one != two) for other in targets)


def sites_text(change: BaseChange) -> str:
    parts = []
    if change.sites_created:
        parts.append(f"creates {', '.join(change.sites_created)}")
    if change.sites_destroyed:
        parts.append(f"destroys {', '.join(change.sites_destroyed)}")
    return " and ".join(parts)


def discard_reason(change: BaseChange, candidate: Candidate, chosen: BaseChange) -> str:
    """Why a base change of the chosen codon was not used."""
    target = three_or_stop(candidate.target)
    if change.amino_acid == STOP:
        return f"creates an internal stop codon ({change.codon_alt})"
    if change.amino_acid == candidate.wild:
        return f"synonymous ({change.codon_alt} still encodes {three_or_stop(change.amino_acid)})"
    if change.amino_acid != candidate.target:
        return f"gives {three_or_stop(change.amino_acid)}, not {target}"
    if change.kind != chosen.kind:
        return f"{change.kind}; the {chosen.kind} {chosen.c_notation} also gives {target}"
    if change.changes_sites and not chosen.changes_sites:
        return f"{sites_text(change)}; {chosen.c_notation} also gives {target} and changes no restriction site"
    return f"also gives {target}; {chosen.c_notation} is equally good and comes first in the CDS"


def evaluate(candidate: Candidate, sequence: str, offset: int, code: CodonTable.CodonTable
             ) -> Tuple[Optional[Design], Optional[str]]:
    """The design for one candidate, or the reason it cannot be made with one base change."""
    codon_number = candidate.uniprot_position + offset
    total = len(sequence) // 3
    if codon_number < 1 or codon_number >= total:
        return None, f"UniProt {candidate.uniprot_position} is not encoded by a sense codon of the CDS"
    if codon_number == 1:
        return None, "the residue is encoded by the start codon, which is not changed"
    codon_ref = codons(sequence)[codon_number - 1]
    encoded = translate_codon(codon_ref, code)
    if encoded != candidate.wild:
        msg = (f"candidate {candidate.rank} ({candidate.label}): CDS codon {codon_number} ({codon_ref}) encodes "
               f"{three_or_stop(encoded)}, but UniProt {candidate.uniprot_position} is {three_or_stop(candidate.wild)}")
        raise InconsistentBlocksError(msg)
    changes = single_base_changes(sequence, codon_number, code)
    reaching = sorted((change for change in changes if change.amino_acid == candidate.target),
                      key=BaseChange.preference)
    if not reaching:
        needed = nucleotide_distance(codon_ref, candidate.target, code)
        reason = (f"needs {needed} nucleotide changes ({codon_ref} {three_or_stop(candidate.wild)} -> "
                  f"{three_or_stop(candidate.target)})")
        return None, reason
    chosen = reaching[0]
    discarded = [change.summary(discard_reason(change, candidate, chosen))
                 for change in changes if change is not chosen]
    return Design(candidate, chosen, discarded, []), None


def design(candidates: Sequence[Candidate], sequence: str, offset: int, table: int, pick: Optional[int],
           log: logging.Logger) -> Design:
    """Walk the candidates in rank order (or take only --pick) and return the first that one base change reaches."""
    code = CodonTable.unambiguous_dna_by_id[table]
    if pick is not None:
        if not 1 <= pick <= len(candidates):
            msg = f"--pick {pick}: the mutation block ranks {len(candidates)} candidate(s), numbered from 1"
            raise SnvError(msg)
        chosen = candidates[pick - 1]
        result, reason = evaluate(chosen, sequence, offset, code)
        if result is None:
            msg = f"--pick {pick}: candidate {chosen.label} cannot be made with a single base change: {reason}"
            raise SnvError(msg)
        return result
    skipped: List[Dict[str, Any]] = []
    for candidate in candidates:
        result, reason = evaluate(candidate, sequence, offset, code)
        if result is not None:
            result.skipped = skipped
            return result
        msg = f"candidate {candidate.rank} ({candidate.label}) skipped: {reason}"
        log.info(msg)
        skipped.append({"rank": candidate.rank, "label": candidate.label, "reason": reason})
    reasons = "; ".join(f"{entry['rank']} {entry['label']}: {entry['reason']}" for entry in skipped)
    msg = (f"none of the {len(candidates)} ranked candidate(s) tried can be made with a single base change "
           f"({reasons}); re-run scripts/03_design_mutation.py with a larger --top")
    raise SnvError(msg)


# ---------------------------------------------------------------------------------------------------------------
# Consistency of the input blocks and verification of the result
# ---------------------------------------------------------------------------------------------------------------

def read_candidates(mutation: Mapping[str, Any], protein: Mapping[str, Any]) -> List[Candidate]:
    """The ranked candidates with their UniProt positions; raise if the two blocks disagree."""
    ranked = mutation.get("ranked") or []
    mapped = protein.get("candidates") or []
    if not ranked:
        raise InconsistentBlocksError("the mutation block ranks no candidates")
    if len(mapped) != len(ranked):
        msg = (f"the mutation block ranks {len(ranked)} candidate(s), the protein block maps {len(mapped)}; re-run "
               f"{PROTEIN_SCRIPT} --force")
        raise InconsistentBlocksError(msg)
    uniprot = str(protein["uniprot_sequence"])
    candidates: List[Candidate] = []
    for rank, (record, entry) in enumerate(zip(ranked, mapped), start=1):
        label = str(record["replacement"]["label"])
        if entry.get("rank") != rank or entry.get("label") != label:
            msg = (f"candidate {rank}: the mutation block has {label}, the protein block {entry.get('label')}; "
                   f"re-run {PROTEIN_SCRIPT} --force")
            raise InconsistentBlocksError(msg)
        position = int(entry["uniprot_position"])
        wild = aa.one_letter(str(entry["uniprot_residue"]))
        target = aa.one_letter(str(record["replacement"]["letter"]))
        if not 1 <= position <= len(uniprot) or uniprot[position - 1] != wild:
            msg = (f"candidate {rank} ({label}): the protein block puts {entry['uniprot_residue']} at UniProt "
                   f"{position}, which its own UniProt sequence does not have")
            raise InconsistentBlocksError(msg)
        if target is None or target == wild:
            msg = f"candidate {rank} ({label}): replacement {record['replacement']['letter']!r} is not a change"
            raise InconsistentBlocksError(msg)
        author = entry.get("auth_seq_id")
        label_seq = entry.get("label_seq_id")
        candidates.append(Candidate(rank, label, position, wild, target, None if author is None else int(author),
                                    entry.get("auth_ins_code") or None, None if label_seq is None else int(label_seq)))
    return candidates


def check_cds(protein: Mapping[str, Any], cds: Mapping[str, Any]) -> Tuple[str, int, int]:
    """The reference CDS, its codon table and its codon offset, once its translation is seen to match UniProt."""
    sequence = str(cds["sequence"]).upper()
    table = int(cds["codon_table"])
    offset = int(cds["translation_check"]["codon_offset"])
    uniprot = str(protein["uniprot_sequence"])
    if cds.get("uniprot_accession") != protein.get("accession"):
        msg = (f"the cds block was validated against UniProt {cds.get('uniprot_accession')}, the protein block "
               f"holds {protein.get('accession')}; re-run {CDS_SCRIPT} --force")
        raise InconsistentBlocksError(msg)
    if len(sequence) % 3 or len(sequence) < 6:
        msg = f"the reference CDS is {len(sequence)} nt long, not a whole number of codons"
        raise InconsistentBlocksError(msg)
    translation = translate(sequence, table)
    expected = {0: uniprot, 1: "M" + uniprot, -1: uniprot[1:]}.get(offset)
    if translation != expected:
        msg = (f"the reference CDS ({cds.get('source')}) does not translate under table {table} into the UniProt "
               f"{protein.get('accession')} sequence of the protein block (codon offset {offset}); re-run "
               f"{CDS_SCRIPT} --force")
        raise InconsistentBlocksError(msg)
    return sequence, table, offset


def apply_change(sequence: str, change: BaseChange) -> str:
    index = change.cds_position - 1
    if sequence[index] != change.ref_base:
        msg = f"{change.c_notation}: the reference CDS has {sequence[index]} at {change.cds_position}"
        raise SnvBugError(msg)
    return sequence[:index] + change.alt_base + sequence[index + 1:]


def verify(reference: str, mutant: str, table: int, result: Design) -> Dict[str, Any]:
    """Re-translate the mutated CDS and check it says exactly what was designed; raise `SnvBugError` otherwise."""
    change, candidate = result.chosen, result.candidate
    nt_differences = [index + 1 for index, (one, two) in enumerate(zip(reference, mutant)) if one != two]
    if len(mutant) != len(reference) or nt_differences != [change.cds_position]:
        msg = f"the mutated CDS differs from the reference at nt {nt_differences}, not at {change.cds_position} only"
        raise SnvBugError(msg)
    code = CodonTable.unambiguous_dna_by_id[table]
    internal = [number for number, codon in enumerate(codons(mutant)[:-1], start=1) if codon in code.stop_codons]
    if internal:
        msg = f"the mutated CDS has internal stop codon(s) at codon(s) {internal}"
        raise SnvBugError(msg)
    before = translate(reference, table)
    after = translate(mutant, table)
    aa_differences = [index + 1 for index, (one, two) in enumerate(zip(before, after)) if one != two]
    if len(after) != len(before) or aa_differences != [change.codon_number]:
        msg = (f"the mutated translation differs from the reference at codon(s) {aa_differences}, not at "
               f"{change.codon_number} only")
        raise SnvBugError(msg)
    index = change.codon_number - 1
    if before[index] != candidate.wild or after[index] != candidate.target:
        msg = (f"codon {change.codon_number} reads {before[index]}->{after[index]}, not the intended "
               f"{candidate.wild}->{candidate.target}")
        raise SnvBugError(msg)
    return {"nucleotide_differences": len(nt_differences), "residue_differences": len(aa_differences),
            "internal_stops": internal, "translation_length": len(after)}


# ---------------------------------------------------------------------------------------------------------------
# Numbering: PDB author numbers against UniProt and CDS positions
# ---------------------------------------------------------------------------------------------------------------

def split_author(text: str) -> Tuple[int, str]:
    """An author residue number as the step-4 mapping writes it, e.g. `140A`, split into 140 and `A`."""
    digits = text.rstrip(ascii_letters)
    return int(digits), text[len(digits):]


def author_scheme(mapping: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """How the author numbering of the chain relates to UniProt, read off the step-4 residue mapping.

    `sequential` means one constant shift and no insertion codes. `skipped_author_numbers` lists the author numbers
    jumped over where UniProt carries on without a break, which is what a family-specific scheme does; a stretch
    missing from the model leaves a break in both numberings and is not listed.
    """
    if not mapping:
        return {"author_scheme": "unknown", "author_minus_uniprot": [], "insertion_codes": [],
                "skipped_author_numbers": []}
    offsets: List[int] = []
    insertions: List[str] = []
    skipped: List[List[int]] = []
    previous: Optional[Tuple[int, int]] = None
    for segment in mapping:
        if segment.get("uniprot") is None:
            continue
        first_text, last_text = str(segment["author"][0]), str(segment["author"][1])
        (first, first_ins), (last, last_ins) = split_author(first_text), split_author(last_text)
        uniprot_first, uniprot_last = int(segment["uniprot"][0]), int(segment["uniprot"][1])
        if first_ins or last_ins:
            insertions.extend(text for text in (first_text, last_text) if text not in insertions)
        elif first - uniprot_first not in offsets:
            offsets.append(first - uniprot_first)
        if previous is not None and uniprot_first == previous[1] + 1 and first > previous[0] + 1:
            skipped.append([previous[0] + 1, first - 1])
        previous = last, uniprot_last
    scheme = "sequential" if len(offsets) == 1 and not insertions else "non-sequential"
    return {"author_scheme": scheme, "author_minus_uniprot": offsets, "insertion_codes": insertions,
            "skipped_author_numbers": skipped}


def numbering_note(candidate: Candidate, chain: str, accession: str, codon: int, scheme: Mapping[str, Any]) -> str:
    """A sentence for the teacher on which number the student and the structure each give the residue."""
    uniprot = aa.label(candidate.wild, candidate.uniprot_position)
    if candidate.auth_seq_id is None:
        return f"{uniprot} in UniProt {accession} is codon {codon} of the CDS; its author number is not known."
    number = f"{candidate.auth_seq_id}{candidate.auth_ins_code or ''}"
    author = aa.label(candidate.wild, candidate.auth_seq_id, candidate.auth_ins_code)
    if author == uniprot and codon == candidate.uniprot_position:
        note = (f"{author} of chain {chain} has the same number in the structure (PDB author numbering), in UniProt "
                f"{accession} and as codon {codon} of the CDS.")
    else:
        note = (f"{author} of chain {chain} in the structure (PDB author numbering) is {uniprot} in UniProt "
                f"{accession} and codon {codon} of the CDS. A student who translates the CDS from its start codon "
                f"counts {codon}; the structure file, and usually the literature, say {number}.")
    if scheme["author_scheme"] == "sequential" and scheme["author_minus_uniprot"] != [0]:
        note += f" The author numbering is UniProt shifted by {scheme['author_minus_uniprot'][0]:+d}."
    elif scheme["author_scheme"] == "non-sequential":
        shifts = ", ".join(f"{offset:+d}" for offset in scheme["author_minus_uniprot"])
        details = [f"author minus UniProt is {shifts}"]
        if scheme["skipped_author_numbers"]:
            details.append(f"{len(scheme['skipped_author_numbers'])} stretch(es) of author numbers skipped")
        if scheme["insertion_codes"]:
            details.append(f"insertion codes {', '.join(scheme['insertion_codes'])}")
        note += (f" The author numbering of this chain is not a plain shift of UniProt ({'; '.join(details)}): the "
                 f"mark of a family-specific reference numbering, which gives equivalent residues of related "
                 f"proteins the same number.")
    return note


def numbering_block(candidate: Candidate, protein: Mapping[str, Any], codon: int) -> Dict[str, Any]:
    """The residue in every numbering the kit meets: PDB author, PDB label_seq_id, UniProt and CDS codon."""
    chain = str(protein.get("chain"))
    accession = str(protein.get("accession"))
    scheme = author_scheme(protein.get("mapping") or [])
    author = None
    p_author = None
    if candidate.auth_seq_id is not None:
        author = f"{candidate.auth_seq_id}{candidate.auth_ins_code or ''}"
        p_author = f"p.{aa.label(candidate.wild, candidate.auth_seq_id, candidate.auth_ins_code)}"
        p_author += three_or_stop(candidate.target)
    p_uniprot = aa.hgvs_protein(candidate.wild, candidate.uniprot_position, candidate.target)
    return {"chain": chain, "author_residue": author, "label_seq_id": candidate.label_seq_id,
            "uniprot_position": candidate.uniprot_position, "cds_codon": codon, "p_notation_uniprot": p_uniprot,
            "p_notation_author": p_author, "author_equals_uniprot": author == str(candidate.uniprot_position),
            **scheme, "note": numbering_note(candidate, chain, accession, codon, scheme)}


# ---------------------------------------------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------------------------------------------

def wrap_lines(sequence: str, width: int) -> List[str]:
    if width <= 0:
        return [sequence]
    return [sequence[start:start + width] for start in range(0, len(sequence), width)]


def fasta_text(kit_id: str, sequence: str, width: int) -> str:
    """The student FASTA: a neutral header holding the kit's exercise code and nothing else, then the sequence."""
    lines = [f">{kitstate.exercise_code(kit_id)}", *wrap_lines(sequence, width)]
    return "\n".join(lines) + "\n"


def write_student_files(kit_dir: Path, kit_id: str, mutant: str, width: int, plain: bool,
                        log: logging.Logger) -> Tuple[Path, Optional[Path]]:
    fasta = Path(kit_dir) / STUDENT_FASTA
    fasta.parent.mkdir(parents=True, exist_ok=True)
    fasta.write_text(fasta_text(kit_id, mutant, width), encoding="utf-8")
    text = Path(kit_dir) / STUDENT_PLAIN
    if plain:
        text.write_text(mutant + "\n", encoding="utf-8")
        return fasta, text
    if text.exists():
        msg = f"removing {text}, left from an earlier run with --plain, so that it cannot disagree with {fasta}"
        log.info(msg)
        text.unlink()
    return fasta, None


def build_block(result: Design, protein: Mapping[str, Any], cds: Mapping[str, Any], offset: int, pick: Optional[int],
                verification: Mapping[str, Any], width: int, plain: bool) -> Dict[str, Any]:
    change, candidate = result.chosen, result.candidate
    restriction = {"enzymes_checked": sorted(RESTRICTION_SITES), "created": change.sites_created,
                   "destroyed": change.sites_destroyed}
    p_notation = aa.hgvs_protein(candidate.wild, candidate.uniprot_position, candidate.target)
    return {"source": "computed", "candidate_rank": candidate.rank, "candidate_label": candidate.label,
            "picked": pick is not None, "uniprot_accession": protein.get("accession"),
            "uniprot_position": candidate.uniprot_position, "cds_source": cds.get("source"),
            "codon_table": int(cds["codon_table"]), "codon_offset": offset, "codon_number": change.codon_number,
            "codon_position": change.codon_position, "cds_position": change.cds_position,
            "ref_base": change.ref_base, "alt_base": change.alt_base, "codon_ref": change.codon_ref,
            "codon_alt": change.codon_alt, "c_notation": change.c_notation, "p_notation": p_notation,
            "p_numbering": f"UniProt {protein.get('accession')}",
            "numbering": numbering_block(candidate, protein, change.codon_number), "substitution_type": change.kind,
            "restriction_sites": restriction, "skipped_candidates": result.skipped,
            "discarded_alternatives": result.discarded_alternatives, "verification": dict(verification),
            "student_fasta": STUDENT_FASTA, "student_plain": STUDENT_PLAIN if plain else None, "wrap": width}


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Design the single-nucleotide substitution of a kit and write the "
                                                 "student's sequence file.")
    parser.add_argument("kit_dir", type=Path, help="kit directory holding kit.json, e.g. kits/1ABC")
    parser.add_argument("--pick", type=int, metavar="N",
                        help="use ranked candidate N (1-based) and fail if one base change cannot make it")
    parser.add_argument("--wrap", type=int, default=DEFAULT_WRAP,
                        help=f"sequence line length in the FASTA file, 0 for one line (default: {DEFAULT_WRAP})")
    parser.add_argument("--plain", action="store_true", help=f"also write the bare sequence to {STUDENT_PLAIN}")
    parser.add_argument("--force", action="store_true", help="replace an existing snv block")
    parser.add_argument("--verbose", action="store_true", help="log every base change considered")
    args = parser.parse_args(argv)
    if args.wrap < 0:
        msg = f"--wrap {args.wrap}: must be 0 (no wrapping) or a positive line length"
        parser.error(msg)
    if args.pick is not None and args.pick < 1:
        msg = f"--pick {args.pick}: candidates are numbered from 1"
        parser.error(msg)
    return args


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    log = get_logger(LOGGER_NAME, args.verbose)
    kit_dir = args.kit_dir
    try:
        state = kitstate.load(kit_dir)
        mutation = kitstate.require(state, MUTATION_BLOCK, MUTATION_SCRIPT)
        protein = kitstate.require(state, PROTEIN_BLOCK, PROTEIN_SCRIPT)
        cds = kitstate.require(state, CDS_BLOCK, CDS_SCRIPT)
    except kitstate.KitStateError as err:
        log.error(str(err))
        return 2
    if BLOCK in state and not args.force:
        msg = f"{kit_dir / kitstate.STATE_FILE} already has a '{BLOCK}' block; use --force to recompute it"
        log.info(msg)
        return 0
    try:
        reference, table, offset = check_cds(protein, cds)
        candidates = read_candidates(mutation, protein)
        result = design(candidates, reference, offset, table, args.pick, log)
    except InconsistentBlocksError as err:
        log.error(str(err))
        return 3
    except SnvError as err:
        log.error(str(err))
        return 1
    for entry in result.discarded_alternatives:
        msg = f"{entry['c_notation']} ({entry['codon_alt']}, {entry['type']}) not used: {entry['reason']}"
        log.debug(msg)
    mutant = apply_change(reference, result.chosen)
    verification = verify(reference, mutant, table, result)
    write_student_files(kit_dir, state["kit_id"], mutant, args.wrap, args.plain, log)
    block = build_block(result, protein, cds, offset, args.pick, verification, args.wrap, args.plain)
    if not block["numbering"]["author_equals_uniprot"]:
        log.info(block["numbering"]["note"])
    kitstate.record(state, BLOCK, block, SCRIPT, args)
    kitstate.save(kit_dir, state)
    sites = sites_text(result.chosen) or "no restriction site changed"
    msg = (f"{state['kit_id']}: candidate {block['candidate_rank']} {block['candidate_label']} -> "
           f"{block['c_notation']} ({block['codon_ref']}>{block['codon_alt']}, {block['substitution_type']}; "
           f"{sites}) {block['p_notation']}; {len(result.skipped)} candidate(s) skipped; wrote {STUDENT_FASTA}")
    print(msg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
