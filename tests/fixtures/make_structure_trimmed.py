#!/usr/bin/env python3
"""Regenerate tests/fixtures/structure_trimmed.cif from the PDB entry 3IOG.

Usage: python tests/fixtures/make_structure_trimmed.py path/to/3IOG.cif.gz

3IOG is the metallo-beta-lactamase CphA from Aeromonas hydrophila with the inhibitor SDF bound next to a zinc ion
coordinated by Asp120, Cys221 and His263. The fixture keeps the residues of chain A within 8 A of SDF or of that
zinc, the residues within 4.5 A of one glycerol (GOL 2), one sulfate (SO4 4) and one water (HOH 448), the waters
within 3.2 A of SDF or the zinc, and turns HOH 448, bound to Glu247 only, into a second, surface zinc (ZN 401).
Author numbering starts at 41 and has gaps (BBL numbering), so it differs from the label numbering throughout.
"""

import sys
from pathlib import Path
from typing import Final, List, Set, Tuple

import gemmi

OUTPUT: Final[Path] = Path(__file__).resolve().parent / "structure_trimmed.cif"
POCKET_RADIUS: Final[float] = 8.0
CONTACT_RADIUS: Final[float] = 4.5
WATER_RADIUS: Final[float] = 3.2
SURFACE_WATER: Final[int] = 448
SURFACE_ZINC: Final[int] = 401
KEEP_CATEGORIES: Final[Tuple[str, ...]] = ("_entry.", "_cell.", "_symmetry.", "_entity.", "_entity_poly.",
                                           "_struct_ref.", "_struct_ref_seq.", "_chem_comp.", "_struct_asym.",
                                           "_pdbx_struct_assembly.", "_pdbx_struct_assembly_gen.",
                                           "_pdbx_struct_oper_list.", "_entity_poly_seq.", "_atom_site.")
HEADER: Final[str] = ("# Trimmed from PDB entry 3IOG for tests/test_02_pick_ligand.py by\n"
                      "# tests/fixtures/make_structure_trimmed.py: pocket residues around the inhibitor SDF and the\n"
                      "# catalytic zinc ZN 1, one surface glycerol (GOL 2), one surface sulfate (SO4 4), a few\n"
                      "# waters, and a surface zinc ZN 401 made from water HOH 448 (one partner, Glu247 OE1).\n")


def near(residue: gemmi.Residue, others: List[gemmi.Residue], radius: float) -> bool:
    return any(atom.pos.dist(other.pos) <= radius for atom in residue for res in others for other in res)


def main(source: Path) -> None:
    st = gemmi.read_structure(str(source))
    st.setup_entities()
    st.remove_hydrogens()
    st.remove_alternative_conformations()
    chain = st[0]["A"]
    by_key = {(res.name, res.seqid.num): res for res in chain}
    pocket = [by_key[("SDF", 311)], by_key[("ZN", 1)]]
    surface = [by_key[("GOL", 2)], by_key[("SO4", 4)], by_key[("HOH", SURFACE_WATER)]]
    zinc_entity_id = by_key[("ZN", 1)].entity_id
    keep: Set[Tuple[str, int]] = {(res.name, res.seqid.num) for res in pocket + surface}
    for res in chain:
        if res.entity_type == gemmi.EntityType.Polymer:
            if near(res, pocket, POCKET_RADIUS) or near(res, surface, CONTACT_RADIUS):
                keep.add((res.name, res.seqid.num))
        elif res.is_water() and near(res, pocket, WATER_RADIUS):
            keep.add((res.name, res.seqid.num))
    for index in range(len(chain) - 1, -1, -1):
        if (chain[index].name, chain[index].seqid.num) not in keep:
            del chain[index]

    zinc_entity = next(ent for ent in st.entities if ent.name == zinc_entity_id)
    water_index = next(i for i, res in enumerate(chain) if res.seqid.num == SURFACE_WATER and res.is_water())
    zinc = chain[water_index].clone()
    del chain[water_index]
    zinc.name = "ZN"
    zinc.seqid = gemmi.SeqId(SURFACE_ZINC, " ")
    zinc.entity_id = zinc_entity.name
    zinc.entity_type = gemmi.EntityType.NonPolymer
    zinc.subchain = "L"
    zinc[0].name = "ZN"
    zinc[0].element = gemmi.Element("Zn")
    first_water = next(i for i, res in enumerate(chain) if res.is_water())
    chain.add_residue(zinc, first_water)
    zinc_entity.subchains = list(zinc_entity.subchains) + ["L"]
    generator = st.assemblies[0].generators[0]
    generator.subchains = list(generator.subchains) + ["L"]

    doc = st.make_mmcif_document()
    block = doc.sole_block()
    for name in block.get_mmcif_category_names():
        if name not in KEEP_CATEGORIES:
            block.find_mmcif_category(name).erase()
    text = HEADER + doc.as_string()
    OUTPUT.write_text(text, encoding="utf-8")
    print(OUTPUT)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
