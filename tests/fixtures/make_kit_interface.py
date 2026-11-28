#!/usr/bin/env python3
"""Regenerate tests/fixtures/kit_interface/work/3IOG.cif from tests/fixtures/structure_trimmed.cif.

The step-3 tests need a disulfide bridge at the ligand interface, and the trimmed 3IOG of step 2 has a single
cysteine (Cys221, a zinc ligand). This script therefore turns Leu161 and Tyr164, whose CB atoms are 3.98 A apart,
into a disulfide-bonded pair of cysteines: the side chains beyond CB are dropped, an SG is placed on each so that
SG-SG is 2.05 A and CB-SG 1.81 A, with the SG pair displaced towards the space the two old side chains occupied,
and `_entity_poly_seq` is updated to match. Everything else, including the cell and the space group the
neighbour search needs, is taken over unchanged.

Usage: python tests/fixtures/make_kit_interface.py
"""

import math
import sys
from pathlib import Path
from typing import Final, List, Tuple

import gemmi

HERE: Final[Path] = Path(__file__).resolve().parent
SOURCE: Final[Path] = HERE / "structure_trimmed.cif"
OUTPUT: Final[Path] = HERE / "kit_interface" / "work" / "3IOG.cif"
PAIR: Final[Tuple[int, int]] = (161, 164)
SG_DISTANCE: Final[float] = 2.05
CB_SG_DISTANCE: Final[float] = 1.81
CLASH_DISTANCE: Final[float] = 2.6
KEEP_CATEGORIES: Final[Tuple[str, ...]] = ("_entry.", "_cell.", "_symmetry.", "_entity.", "_entity_poly.",
                                          "_struct_ref.", "_struct_ref_seq.", "_chem_comp.", "_struct_asym.",
                                          "_pdbx_struct_assembly.", "_pdbx_struct_assembly_gen.",
                                          "_pdbx_struct_oper_list.", "_entity_poly_seq.", "_atom_site.")
HEADER: Final[str] = ("# Derived from tests/fixtures/structure_trimmed.cif (itself trimmed from PDB entry 3IOG)\n"
                      "# for tests/test_03_design_mutation.py by tests/fixtures/make_kit_interface.py:\n"
                      "# Leu161 and Tyr164 are replaced by a synthetic disulfide-bonded pair of cysteines.\n")


def unit(vector: gemmi.Vec3) -> gemmi.Vec3:
    length = math.sqrt(vector.dot(vector))
    return gemmi.Vec3(vector.x / length, vector.y / length, vector.z / length)


def perpendicular(direction: gemmi.Vec3, towards: gemmi.Vec3) -> gemmi.Vec3:
    """Unit vector perpendicular to `direction`, in the plane it spans with `towards`."""
    projected = towards - direction * direction.dot(towards)
    if math.sqrt(projected.dot(projected)) < 1e-6:
        projected = gemmi.Vec3(direction.y, -direction.x, 0.0)
    return unit(projected)


def sulfur_positions(first: gemmi.Position, second: gemmi.Position,
                     towards: gemmi.Position) -> Tuple[gemmi.Position, gemmi.Position]:
    """Where to put the two SG atoms, given the two CB atoms and a point the bridge should bulge towards."""
    separation = first.dist(second)
    cosine = (separation - SG_DISTANCE) / (2.0 * CB_SG_DISTANCE)
    if not -1.0 <= cosine <= 1.0:
        msg = f"CB-CB distance {separation:.2f} A cannot be bridged by a disulfide"
        raise SystemExit(msg)
    sine = math.sqrt(1.0 - cosine * cosine)
    along = unit(gemmi.Vec3(second.x - first.x, second.y - first.y, second.z - first.z))
    middle = gemmi.Vec3((first.x + second.x) / 2.0, (first.y + second.y) / 2.0, (first.z + second.z) / 2.0)
    outward = perpendicular(along, gemmi.Vec3(towards.x, towards.y, towards.z) - middle)
    offset = outward * (CB_SG_DISTANCE * sine)
    return (gemmi.Position(*(gemmi.Vec3(first.x, first.y, first.z) + along * (CB_SG_DISTANCE * cosine) + offset)),
            gemmi.Position(*(gemmi.Vec3(second.x, second.y, second.z) - along * (CB_SG_DISTANCE * cosine)
                             + offset)))


def to_cysteine(residue: gemmi.Residue, sulfur: gemmi.Position) -> None:
    """Keep N, CA, C, O and CB, add SG at `sulfur`, and rename the residue."""
    kept = [atom for atom in residue if atom.name in ("N", "CA", "C", "O", "CB")]
    template = next(atom for atom in kept if atom.name == "CB")
    atom = gemmi.Atom()
    atom.name = "SG"
    atom.element = gemmi.Element("S")
    atom.pos = sulfur
    atom.b_iso = template.b_iso
    atom.occ = template.occ
    for index in range(len(residue) - 1, -1, -1):
        del residue[index]
    for item in kept + [atom]:
        residue.add_atom(item)
    residue.name = "CYS"


def side_chain_centre(residues: List[gemmi.Residue]) -> gemmi.Position:
    atoms = [atom for residue in residues for atom in residue
             if atom.name not in ("N", "CA", "C", "O", "CB")]
    total = gemmi.Position(0.0, 0.0, 0.0)
    for atom in atoms:
        total += atom.pos
    return total / len(atoms)


def report_clashes(structure: gemmi.Structure, residues: List[gemmi.Residue]) -> None:
    search = gemmi.NeighborSearch(structure[0], structure.cell, CLASH_DISTANCE).populate()
    for residue in residues:
        sulfur = residue.find_atom("SG", "*")
        for mark in search.find_atoms(sulfur.pos, "\0", radius=CLASH_DISTANCE):
            cra = mark.to_cra(structure[0])
            if cra.residue.seqid.num in PAIR or cra.residue.is_water():
                continue
            distance = mark.pos.dist(sulfur.pos)
            print(f"warning: SG of {residue.name} {residue.seqid.num} is {distance:.2f} A from "
                  f"{cra.residue.name} {cra.residue.seqid.num} {cra.atom.name}")


def main() -> None:
    structure = gemmi.read_structure(str(SOURCE))
    structure.setup_entities()
    chain = structure[0]["A"]
    pair = [chain[str(number)][0] for number in PAIR]
    towards = side_chain_centre(pair)
    first, second = sulfur_positions(pair[0]["CB"][0].pos, pair[1]["CB"][0].pos, towards)
    labels = [residue.label_seq for residue in pair]
    to_cysteine(pair[0], first)
    to_cysteine(pair[1], second)
    separation = pair[0]["SG"][0].pos.dist(pair[1]["SG"][0].pos)
    print(f"SG-SG {separation:.2f} A, CB-SG {pair[0]['CB'][0].pos.dist(pair[0]['SG'][0].pos):.2f} A and "
          f"{pair[1]['CB'][0].pos.dist(pair[1]['SG'][0].pos):.2f} A")
    report_clashes(structure, pair)

    polymer = next(entity for entity in structure.entities if entity.entity_type == gemmi.EntityType.Polymer)
    sequence = list(polymer.full_sequence)
    for label in labels:
        sequence[label - 1] = "CYS"
    polymer.full_sequence = sequence

    document = structure.make_mmcif_document()
    block = document.sole_block()
    for name in block.get_mmcif_category_names():
        if name not in KEEP_CATEGORIES:
            block.find_mmcif_category(name).erase()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(HEADER + document.as_string(), encoding="utf-8")
    print(OUTPUT)


if __name__ == "__main__":
    sys.exit(main())
