#!/usr/bin/env python3
"""Regenerate tests/fixtures/kit_valid/, the complete and internally consistent kit of tests/test_09_make_kit.py.

The kit is 9TST of tests/fixtures/kit_complete (the synthetic fixturin of Fixturella testensis, gene fixA, UniProt
Q9FIX0, ligand FXL fixturol), whose PDB author numbering is UniProt shifted by +10: the mutated Gly14 of the structure
is Gly4 in UniProt and codon 4 of the 60-nt reference CDS. This script

* copies kit_complete/kit.json, pointing the three `structure_file` fields at work/9TST.cif;
* writes work/9TST.cif, a synthetic structure with one CA atom per residue of chain A (author numbers 11-29, the
  UniProt sequence MKWGLSEFHDPTIAYRVNQ) and one atom of the ligand FXL 101, enough for the residue look-up of the
  step-9 validation;
* writes work/reference_cds.fasta from the `cds` block;
* runs the real steps 6, 7 and 8 on the copy: student/sequence.fasta (c.10G>A, p.Gly4Arg), the teacher notes and
  visualisation scripts, and the English and Spanish practice decks.

Usage: python tests/fixtures/make_kit_valid.py
"""

import importlib.util
import json
import os
import shutil
import sys
from pathlib import Path
from types import ModuleType
from typing import Final, List

import gemmi

HERE: Final[Path] = Path(__file__).resolve().parent
REPO: Final[Path] = HERE.parents[1]
SOURCE: Final[Path] = HERE / "kit_complete" / "kit.json"
OUTPUT: Final[Path] = HERE / "kit_valid"
STRUCTURE: Final[str] = "work/9TST.cif"
FIRST_AUTHOR: Final[int] = 11
LIGAND: Final[str] = "FXL"
HEADER: Final[str] = ("# Synthetic structure for tests/test_09_make_kit.py, written by\n"
                      "# tests/fixtures/make_kit_valid.py: one CA atom per residue of chain A (author numbers\n"
                      "# 11-29) and one atom of the ligand FXL 101.\n")

sys.path.insert(0, str(REPO))
from baxterlite import aminoacids as aa  # noqa: E402


def load_script(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name.replace(".py", ""), REPO / "scripts" / name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def residue(name: str, number: int, x: float, atom_name: str, element: str, polymer: bool) -> gemmi.Residue:
    res = gemmi.Residue()
    res.name = name
    res.seqid = gemmi.SeqId(number, " ")
    res.entity_type = gemmi.EntityType.Polymer if polymer else gemmi.EntityType.NonPolymer
    res.het_flag = "A" if polymer else "H"
    atom = gemmi.Atom()
    atom.name = atom_name
    atom.element = gemmi.Element(element)
    atom.pos = gemmi.Position(x, 0.0, 0.0)
    atom.occ = 1.0
    atom.b_iso = 20.0
    res.add_atom(atom)
    return res


def structure_text(sequence: str, ligand_number: int) -> str:
    chain = gemmi.Chain("A")
    for index, letter in enumerate(sequence):
        chain.add_residue(residue(aa.three_letter(letter), FIRST_AUTHOR + index, 3.8 * index, "CA", "C", True))
    chain.add_residue(residue(LIGAND, ligand_number, 3.8 * 4, "C1", "C", False))
    model = gemmi.Model(1)
    model.add_chain(chain)
    structure = gemmi.Structure()
    structure.name = "9TST"
    structure.add_model(model)
    structure.setup_entities()
    return HEADER + structure.make_mmcif_document().as_string()


def main() -> int:
    if OUTPUT.exists():
        shutil.rmtree(OUTPUT)
    for sub in ("work", "teacher", "student"):
        (OUTPUT / sub).mkdir(parents=True)
    state = json.loads(SOURCE.read_text(encoding="utf-8"))
    for block in ("ligand", "protein", "mutation"):
        state[block]["structure_file"] = STRUCTURE
    (OUTPUT / "kit.json").write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    ligand_number = int(state["ligand"]["chosen"]["auth_seq_id"])
    (OUTPUT / STRUCTURE).write_text(structure_text(state["protein"]["uniprot_sequence"], ligand_number),
                                    encoding="utf-8")
    cds = state["cds"]
    (OUTPUT / cds["fasta"]).write_text(f">{cds['protein_id']}\n{cds['sequence']}\n", encoding="utf-8")
    # Run from the repository with a relative kit path, so that kit.json records no absolute path.
    os.chdir(REPO)
    kit = str(OUTPUT.relative_to(REPO))
    runs: List[List[str]] = [["06_make_snv.py", kit, "--force"],
                             ["07_teacher_notes.py", kit, "--template", "templates/teacher_notes.md.j2"],
                             ["08_student_slides.py", kit, "--lang", "en", "--lang", "es"]]
    for script, *argv in runs:
        status = load_script(script).main(argv)
        if status:
            msg = f"{script} exited with {status}"
            print(msg, file=sys.stderr)
            return status
    print(OUTPUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
