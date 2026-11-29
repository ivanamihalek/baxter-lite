#!/usr/bin/env python3
"""Regenerate the step-4 fixtures: tests/fixtures/kit_mutation/ and tests/fixtures/uniprot_P00000.fasta.

No real entry is small enough to commit and still has every numbering trap the mapping must survive, so the
fixture is a synthetic entry, 9TST, of a synthetic UniProt entry, P00000 (TEST_ECOLI, 160 residues):

* UniProt 1-23 is a signal peptide; the construct replaces it by a 20-residue His-tag (label 1-20, author 6-25,
  annotated `expression tag`, all unresolved), so the first observed residue is UniProt 24.
* The construct is UniProt 24-150 (label 21-147); UniProt 151-160 is left out.
* Author numbering is UniProt + 2 up to author 100 (UniProt 98); UniProt 99 and 100 are the insertions 100A and
  100B; from author 101 on, author numbering equals UniProt numbering.
* UniProt Ser70 (author 72, label 67) is an engineered Ala; UniProt Met60 (author 62) is a selenomethionine.
* UniProt 120-127 (author 120-127, label 117-124) is an unresolved loop; UniProt 148-150 is unresolved too.

The coordinate file has one CA atom per observed residue, on an ideal helix: the mapping needs only the mmCIF
metadata, and a CA trace keeps the file readable by any viewer. The `mutation` block of kit.json is hand-written,
with one candidate in each numbering region.

Usage: python tests/fixtures/make_kit_mutation.py
"""

import math
import random
import sys
from pathlib import Path
from typing import Any, Dict, Final, List, Optional, Tuple

REPO: Final[Path] = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from baxterlite import aminoacids as aa  # noqa: E402
from baxterlite import kitstate  # noqa: E402

HERE: Final[Path] = Path(__file__).resolve().parent
KIT: Final[Path] = HERE / "kit_mutation"
PDB_ID: Final[str] = "9TST"
ACCESSION: Final[str] = "P00000"
STRUCTURE: Final[Path] = KIT / "work" / f"{PDB_ID}.cif"
FASTA: Final[Path] = HERE / f"uniprot_{ACCESSION}.fasta"
TIMESTAMP: Final[str] = "2026-11-28T10:00:00Z"

UNIPROT_LENGTH: Final[int] = 160
SIGNAL: Final[str] = "MKKLLTALAVSLSLGLSAPAFAQ"
TAG: Final[str] = "MGSSHHHHHHSSGLVPRGSH"
TAG_AUTHOR_START: Final[int] = 6
CONSTRUCT: Final[Tuple[int, int]] = (24, 150)
# UniProt position -> residue, where the tests need to know it.
FIXED: Final[Dict[int, str]] = {48: "W", 60: "M", 70: "S", 99: "H", 100: "N", 101: "K", 128: "D", 130: "Y"}
ENGINEERED: Final[Tuple[int, str]] = (70, "A")
SELENOMET: Final[int] = 60
UNRESOLVED: Final[Tuple[Tuple[int, int], ...]] = ((120, 127), (148, 150))
INSERTIONS: Final[Dict[int, Tuple[int, str]]] = {99: (100, "A"), 100: (100, "B")}
# (UniProt position, replacement) of the hand-written candidates, in rank order.
CANDIDATES: Final[Tuple[Tuple[int, str], ...]] = ((48, "R"), (99, "D"), (130, "C"), (70, "A"))


def uniprot_sequence() -> str:
    rng = random.Random(20261128)
    mature = [rng.choice("ACDEFGHIKLMNPQRSTVWY") for _ in range(UNIPROT_LENGTH - len(SIGNAL))]
    sequence = list(SIGNAL) + mature
    for position, letter in FIXED.items():
        sequence[position - 1] = letter
    return "".join(sequence)


def author_number(uniprot_position: int) -> Tuple[int, Optional[str]]:
    if uniprot_position in INSERTIONS:
        return INSERTIONS[uniprot_position]
    return (uniprot_position + 2, None) if uniprot_position <= 98 else (uniprot_position, None)


def is_unresolved(uniprot_position: int) -> bool:
    return any(start <= uniprot_position <= end for start, end in UNRESOLVED)


def seqres(uniprot: str) -> List[Dict[str, Any]]:
    """One record per SEQRES residue: label, component, author number and insertion code, UniProt position."""
    residues: List[Dict[str, Any]] = []
    for index, letter in enumerate(TAG):
        residues.append({"label": index + 1, "mon": aa.ONE_TO_THREE[letter], "auth": TAG_AUTHOR_START + index,
                         "icode": None, "uniprot": None, "observed": False})
    for position in range(CONSTRUCT[0], CONSTRUCT[1] + 1):
        letter = ENGINEERED[1] if position == ENGINEERED[0] else uniprot[position - 1]
        mon = "MSE" if position == SELENOMET else aa.ONE_TO_THREE[letter]
        auth, icode = author_number(position)
        residues.append({"label": len(residues) + 1, "mon": mon, "auth": auth, "icode": icode, "uniprot": position,
                         "observed": not is_unresolved(position)})
    return residues


def quoted(text: str) -> str:
    return f"'{text}'" if " " in text else text


def loop(prefix: str, columns: List[str], rows: List[List[Any]]) -> str:
    lines = ["loop_"] + [f"{prefix}.{column}" for column in columns]
    for row in rows:
        lines.append(" ".join("?" if value is None else quoted(str(value)) for value in row))
    return "\n".join(lines) + "\n#\n"


def pairs(prefix: str, items: List[Tuple[str, Any]]) -> str:
    width = max(len(f"{prefix}.{key}") for key, _value in items) + 1
    lines = [f"{prefix}.{key}".ljust(width) + ("?" if value is None else str(value)) for key, value in items]
    return "\n".join(lines) + "\n#\n"


def one_letter_code(residues: List[Dict[str, Any]], canonical: bool) -> str:
    letters = []
    for residue in residues:
        standard = aa.THREE_TO_ONE.get(residue["mon"])
        letters.append(standard or (aa.one_letter(residue["mon"]) if canonical else f"({residue['mon']})"))
    text = "".join(letters)
    return ";" + "\n".join(text[start:start + 80] for start in range(0, len(text), 80)) + "\n;"


def mmcif(residues: List[Dict[str, Any]]) -> str:
    header = ("# Synthetic entry for tests/test_04_protein_sequence.py,\n"
              "# written by tests/fixtures/make_kit_mutation.py:\n"
              "# a His-tagged construct of UniProt P00000 24-150 with insertion codes, an engineered mutation and an\n"
              "# unresolved loop. CA atoms only.\n")
    parts = [header, f"data_{PDB_ID}\n#\n", pairs("_entry", [("id", PDB_ID)])]
    parts.append(pairs("_cell", [("entry_id", PDB_ID), ("length_a", "100.000"), ("length_b", "100.000"),
                                 ("length_c", "100.000"), ("angle_alpha", "90.00"), ("angle_beta", "90.00"),
                                 ("angle_gamma", "90.00")]))
    parts.append(pairs("_symmetry", [("entry_id", PDB_ID), ("space_group_name_H-M", "'P 1'")]))
    parts.append(pairs("_entity", [("id", 1), ("type", "polymer"), ("pdbx_description", "'Synthetic test protein'"),
                                   ("pdbx_mutation", "S72A")]))
    parts.append("_entity_poly.entity_id 1\n_entity_poly.type 'polypeptide(L)'\n"
                 f"_entity_poly.pdbx_seq_one_letter_code\n{one_letter_code(residues, False)}\n"
                 f"_entity_poly.pdbx_seq_one_letter_code_can\n{one_letter_code(residues, True)}\n"
                 "_entity_poly.pdbx_strand_id A\n#\n")
    parts.append(loop("_entity_poly_seq", ["entity_id", "num", "mon_id", "hetero"],
                      [[1, residue["label"], residue["mon"], "n"] for residue in residues]))
    parts.append(pairs("_entity_src_gen", [("entity_id", 1), ("pdbx_gene_src_gene", "tstA"),
                                           ("gene_src_strain", "K-12"),
                                           ("pdbx_gene_src_scientific_name", "'Escherichia coli'"),
                                           ("pdbx_gene_src_ncbi_taxonomy_id", 562),
                                           ("pdbx_host_org_scientific_name", "'Escherichia coli'")]))
    parts.append(pairs("_struct_ref", [("id", 1), ("db_name", "UNP"), ("db_code", "TEST_ECOLI"),
                                       ("pdbx_db_accession", ACCESSION), ("entity_id", 1),
                                       ("pdbx_align_begin", CONSTRUCT[0]), ("pdbx_db_isoform", None)]))
    first = next(residue for residue in residues if residue["uniprot"] is not None)
    last = residues[-1]
    parts.append(pairs("_struct_ref_seq", [("align_id", 1), ("ref_id", 1), ("pdbx_PDB_id_code", PDB_ID),
                                           ("pdbx_strand_id", "A"), ("seq_align_beg", first["label"]),
                                           ("seq_align_end", last["label"]), ("pdbx_db_accession", ACCESSION),
                                           ("db_align_beg", first["uniprot"]), ("db_align_end", last["uniprot"]),
                                           ("pdbx_auth_seq_align_beg", first["auth"]),
                                           ("pdbx_auth_seq_align_end", last["auth"])]))
    dif_rows: List[List[Any]] = []
    for residue in residues:
        if residue["uniprot"] is None:
            dif_rows.append([1, PDB_ID, residue["mon"], "A", residue["label"], None, "UNP", ACCESSION, None, None,
                             "expression tag", residue["auth"], len(dif_rows) + 1])
        elif residue["uniprot"] == ENGINEERED[0]:
            dif_rows.append([1, PDB_ID, residue["mon"], "A", residue["label"], None, "UNP", ACCESSION, "SER",
                             ENGINEERED[0], "engineered mutation", residue["auth"], len(dif_rows) + 1])
    parts.append(loop("_struct_ref_seq_dif", ["align_id", "pdbx_pdb_id_code", "mon_id", "pdbx_pdb_strand_id",
                                              "seq_num", "pdbx_pdb_ins_code", "pdbx_seq_db_name",
                                              "pdbx_seq_db_accession_code", "db_mon_id", "pdbx_seq_db_seq_num",
                                              "details", "pdbx_auth_seq_num", "pdbx_ordinal"], dif_rows))
    parts.append(loop("_struct_asym", ["id", "pdbx_blank_PDB_chainid_flag", "pdbx_modified", "entity_id",
                                       "details"], [["A", "N", "N", 1, None]]))
    scheme_rows: List[List[Any]] = []
    for residue in residues:
        observed = residue["observed"]
        scheme_rows.append(["A", 1, residue["label"], residue["mon"], residue["label"], residue["auth"],
                            residue["auth"] if observed else None, residue["mon"] if observed else None,
                            residue["mon"] if observed else None, "A", residue["icode"] or ".", "n"])
    parts.append(loop("_pdbx_poly_seq_scheme", ["asym_id", "entity_id", "seq_id", "mon_id", "ndb_seq_num",
                                                "pdb_seq_num", "auth_seq_num", "pdb_mon_id", "auth_mon_id",
                                                "pdb_strand_id", "pdb_ins_code", "hetero"], scheme_rows))
    atom_rows: List[List[Any]] = []
    for residue in residues:
        if not residue["observed"]:
            continue
        angle = math.radians(100.0 * residue["label"])
        x, y, z = 2.3 * math.cos(angle), 2.3 * math.sin(angle), 1.5 * residue["label"]
        group = "ATOM" if residue["mon"] in aa.THREE_TO_ONE else "HETATM"
        atom_rows.append([group, len(atom_rows) + 1, "C", "CA", ".", residue["mon"], "A", 1, residue["label"],
                          residue["icode"] or "?", f"{x:.3f}", f"{y:.3f}", f"{z:.3f}", "1.00", "20.00",
                          residue["auth"], residue["mon"], "A", "CA", 1])
    parts.append(loop("_atom_site", ["group_PDB", "id", "type_symbol", "label_atom_id", "label_alt_id",
                                     "label_comp_id", "label_asym_id", "label_entity_id", "label_seq_id",
                                     "pdbx_PDB_ins_code", "Cartn_x", "Cartn_y", "Cartn_z", "occupancy",
                                     "B_iso_or_equiv", "auth_seq_id", "auth_comp_id", "auth_asym_id",
                                     "auth_atom_id", "pdbx_PDB_model_num"], atom_rows))
    return "".join(parts)


def fasta(uniprot: str) -> str:
    header = (f">sp|{ACCESSION}|TEST_ECOLI Synthetic test protein OS=Escherichia coli (strain K12) OX=83333 "
              f"GN=tstA PE=5 SV=1")
    return header + "\n" + "\n".join(uniprot[start:start + 60] for start in range(0, len(uniprot), 60)) + "\n"


def mutation_block(residues: List[Dict[str, Any]], uniprot: str) -> Dict[str, Any]:
    by_uniprot = {residue["uniprot"]: residue for residue in residues if residue["uniprot"] is not None}
    ranked: List[Dict[str, Any]] = []
    for position, to_letter in CANDIDATES:
        residue = by_uniprot[position]
        wild = uniprot[position - 1]
        label = f"{wild}{residue['auth']}{residue['icode'] or ''}{to_letter}"
        record = {"auth_seq_id": residue["auth"], "auth_ins_code": residue["icode"],
                  "label_seq_id": residue["label"], "name": residue["mon"]}
        replacement = {"letter": to_letter, "name": aa.ONE_TO_THREE[to_letter], "from_letter": wild,
                       "from_name": aa.ONE_TO_THREE[wild], "label": label}
        ranked.append({"residue": record, "replacement": replacement, "score": 1.0, "components": {},
                       "literature": None, "rationale": "hand-written for tests/test_04_protein_sequence.py"})
    return {"source": "computed", "weights_file": None, "weights_sha256": None,
            "structure_file": f"work/{PDB_ID}.cif", "target_chain": "A", "known_mutation": None, "forced": None,
            "top": len(ranked), "ranked": ranked}


def main() -> None:
    uniprot = uniprot_sequence()
    residues = seqres(uniprot)
    STRUCTURE.parent.mkdir(parents=True, exist_ok=True)
    STRUCTURE.write_text(mmcif(residues), encoding="utf-8")
    FASTA.write_text(fasta(uniprot), encoding="utf-8")
    state = kitstate.new_state(PDB_ID)
    state["created_utc"] = TIMESTAMP
    init_args = {"kit_id": PDB_ID, "root": "kits", "pdb": PDB_ID, "force": False, "verbose": False}
    state["provenance"].append({"script": "scripts/00_init.py", "version": "0.1.0", "timestamp_utc": TIMESTAMP,
                                "args": init_args})
    state["mutation"] = mutation_block(residues, uniprot)
    design_args = {"kit_dir": "tests/fixtures/kit_mutation", "hand_written": True}
    state["provenance"].append({"script": "scripts/03_design_mutation.py", "version": "0.1.0",
                                "timestamp_utc": TIMESTAMP, "args": design_args})
    kitstate.save(KIT, state)
    print(f"wrote {STRUCTURE.relative_to(REPO)}, {FASTA.relative_to(REPO)}, {(KIT / 'kit.json').relative_to(REPO)}")


if __name__ == "__main__":
    main()
