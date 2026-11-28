# Baxter-lite documentation

| file                                     | covers                                                                       |
|------------------------------------------|------------------------------------------------------------------------------|
| [00_scaffolding.md](00_scaffolding.md)   | installation and resolved dependency versions, `scripts/00_init.py`, the `baxterlite/` package |
| [01_find_candidates.md](01_find_candidates.md) | `scripts/01_find_candidates.py`: PDB search passes, filters, scoring, the `candidates.json` record, tuning files `data/vpr_themes.yaml` and `data/additives.yaml` |
| [02_pick_ligand.md](02_pick_ligand.md)   | `scripts/02_pick_ligand.py`: structure download and assembly, candidate ligands, additive blacklist and metal caveat, scoring, interface mapping with geometric hydrogen bonds and salt bridges, the `ligand` block, `data/cofactors.yaml` |
| [03_design_mutation.md](03_design_mutation.md) | `scripts/03_design_mutation.py`: the damage score component by component, free space around a side chain, the ranked list and its rationales, literature versus invented mutations and the untested-heuristic caveat, the `mutation` block, tuning files `data/mutation_weights.yaml` and `data/known_vpr.yaml`, amino-acid tables `baxterlite/aminoacids.py` |
| [kit_schema.md](kit_schema.md)           | the `kit.json` state file: reserved keys, kit-id rules, step blocks, provenance |
