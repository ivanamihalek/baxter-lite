# Step 2 — Pick the relevant ligand and map its interface

`scripts/02_pick_ligand.py` works on one kit directory. From the PDB id in
`kit.json` it downloads the structure, decides which bound entity the
structure is really about (the substrate, inhibitor, drug, cofactor or protein
partner, and not the glycerol, sulfate or chloride that crystallisation left
behind), and lists the residues of the target protein chain that touch it.
The result is the `ligand` block of `kit.json`.

Parsing and neighbour search use `gemmi`; surface areas are computed with a
small Shrake–Rupley implementation in `numpy`.

## Usage

```
python scripts/02_pick_ligand.py <kit_dir> [--ligand COMP_OR_ENTITY] [--chain CHAIN] [--cutoff 4.5]
       [--assembly N|asu] [--list] [--force] [--no-annotations] [--cache-dir DIR] [--verbose]
```

| option             | meaning                                                                                  |
|--------------------|------------------------------------------------------------------------------------------|
| `kit_dir`          | kit directory with a `kit.json` (from `scripts/00_init.py`)                              |
| `--ligand`         | force the ligand: a component id (`NAD`), optionally with chain and author residue number (`NAD:B`, `NAD:B:301`), or a polymer entity id for a protein partner (`2`, `2:D`) |
| `--chain`          | target protein chain, author chain id (default: see [Target chain](#target-chain))      |
| `--cutoff`         | interface distance cutoff in Å (default 4.50)                                            |
| `--assembly`       | biological assembly id, or `asu` for the asymmetric unit (default: the first assembly)  |
| `--list`           | print the ranked candidates with scores and reasons, then exit; `kit.json` is not written |
| `--force`          | download the structure again and replace an existing `ligand` block                     |
| `--no-annotations` | skip the UniProt and RCSB annotation lookups (offline runs, tests)                      |
| `--cache-dir`      | where annotation responses are cached (default `.cache/` in the repository)              |
| `--verbose`        | log the structure file used and the annotation lookups                                   |

Without `--force`, a kit that already has a `ligand` block is left untouched
(the script says so and exits with 0). To change the decision, e.g. with
`--ligand`, add `--force`.

Exit codes: `0` success (or block already present), `1` no plausible ligand,
unknown `--ligand`/`--chain`/`--assembly`, `2` missing or invalid `kit.json`,
`3` the structure could not be downloaded.

A typical session:

```bash
python scripts/02_pick_ligand.py kits/1KZN --list      # inspect the ranking
python scripts/02_pick_ligand.py kits/1KZN             # record the top candidate
python scripts/02_pick_ligand.py kits/1KZN --force --ligand CBN:A   # or force one
```

## How it works

### Structure retrieval

The mmCIF file `https://files.rcsb.org/download/<PDB>.cif.gz` is downloaded
once into `work/<PDB>.cif.gz` and reused on later runs; `--force` downloads it
again. A plain `work/<PDB>.cif` is used as well if present (the tests rely on
this). `--list` also downloads the file if it is missing, because nothing can
be ranked without it; it only leaves `kit.json` alone.

Hydrogens are removed and only the first alternative conformation of each
atom is kept.

### Biological assembly

Interfaces are often between symmetry mates, so the biological assembly is
preferred over the asymmetric unit: by default the first assembly listed in
`_pdbx_struct_assembly` (`--assembly asu` uses the asymmetric unit as
deposited). The assembly is built from the asymmetric-unit file by applying
the operators of `_pdbx_struct_assembly_gen`; RCSB's separate assembly files
are not used. Chains placed by the identity operator keep their names; chains
placed by another operator are named `<chain>-<operator>`, e.g. `A-2`. The
target chain is always an untransformed chain, so the residue numbering and
chain names in the block are those of the deposited entry. The assembly used
is recorded in `assembly`.

### Target chain

The target entity is, in order of preference: the entity of `--chain`; the
`entity_id` of a `candidate` block in `kit.json`, if one is present (the
format of `candidates.json` from step 1); the longest protein entity with a
UniProt reference in `_struct_ref`; the longest protein entity. Every
untransformed chain of that entity is a possible target chain, and each
candidate is assigned the one it contacts most. The chain of the chosen
candidate becomes `target_chain`.

### Candidates

* every non-polymer residue, except waters; a single-atom residue whose
  element is a metal is a `metal` candidate;
* every branched (oligosaccharide) chain, as one candidate;
* every polymer chain other than the target chain, including other copies of
  the target entity (homo-oligomer partners);
* all waters together, as one record that is always rejected ("solvent").

Copies made by a symmetry operator are kept only if they contact a target
chain (a ligand sitting between two subunits); other symmetry copies are
duplicates of asymmetric-unit candidates and are dropped. A candidate in the
asymmetric unit that touches no target chain is listed as rejected with the
reason "no contact with the target chain".

### Features

For every candidate the script computes, against its target chain:

* heavy-atom count, mean B-factor, mean occupancy;
* contacting residues and atom pairs within the cutoff
  (`gemmi.NeighborSearch`, no crystal symmetry);
* buried area: the solvent-accessible area that the candidate and the target
  chain lose on complex formation, both sides together, with the two
  considered on their own;
* buried fraction (not for polymers): the fraction of the candidate's own
  accessible surface covered by all polymer chains of the model;
* for metals, the protein N, O and S atoms within 3.0 Å (coordination
  partners);
* the copy number of the component in the model.

### Scoring

The score is a sum of contributions; every contribution is listed in
`reasons` as `±weight text`, so a teacher can see why a candidate won or lost.

Small molecules, metals and glycans:

| evidence                                                             | contribution          |
|----------------------------------------------------------------------|-----------------------|
| on the additive blacklist (not for a protein-coordinated metal)      | −4.00                 |
| fewer than 7 heavy atoms (not for metals)                            | −1.50                 |
| 7 or more heavy atoms                                                | +0.10 per atom, ≤ +3.00 |
| mean B above 1.5 × the mean B of the polymer atoms                   | −1.50                 |
| mean occupancy below 0.99                                            | −1.00                 |
| surface: buried fraction < 0.5 and at most 4 contacting residues     | −2.00                 |
| half buried: buried fraction 0.5–0.7                                 | +1.00                 |
| deep pocket: buried fraction ≥ 0.7                                   | +2.00                 |
| contacting residues                                                  | +0.15 each, ≤ +2.00   |
| buried area                                                          | +1 per 250 Å², ≤ +3.00 |
| ≥ 3 copies per target-entity chain (scattered), unless annotated     | −1.50                 |
| metal with enough protein coordination partners (see below)          | +2.00                 |
| metal without them                                                   | −1.00                 |
| flagged as subject of investigation (`_pdbx_entity_instance_feature` in the mmCIF, or `ligands_of_interest` of a `candidate` block) | +3.00 |
| known cofactor (`data/cofactors.yaml`)                               | +2.00                 |
| has a DrugBank cross-reference (RCSB chemical component record)      | +1.50                 |
| contacts a UniProt active-site, binding-site or site residue          | +2.00                 |

Protein (or nucleic-acid) partners:

| evidence                                                    | contribution            |
|-------------------------------------------------------------|-------------------------|
| buried area below 400 Å²: crystal contact                   | −3.00                   |
| buried area of 400 Å² or more ("substantial" from 800 Å²)   | +1 per 400 Å², ≤ +5.00  |
| same entity as the target chain (homo-oligomer)             | −2.00                   |
| contacts a UniProt active-site, binding-site or site residue | +2.00                   |

A candidate is **plausible** if it touches the target chain and its score is
above zero. The best-ranked plausible candidate is chosen; ties go to the
asymmetric-unit copy and then to the lower chain id. If no candidate is
plausible the script stops with exit code 1 and asks for `--ligand`.

The weights were set so that, on the entries in the
[sanity check](#sanity-check-2026-11-28), additives end up clearly negative
and real ligands clearly positive. They are constants at the top of the
script (`W_*`), with the thresholds next to them.

### The additive blacklist

`data/additives.yaml` (shared with step 1) lists component ids treated as
buffer, salt or cryoprotectant; shell wildcards are allowed (`PG*`). Besides
the list in step 1's documentation, step 2 added PEG/alcohol components (MRD,
PE4, PE8, P33, 7PE, XPE, PGO, PDO, EOH, IPA, BU3, HEZ), the azide ion (AZI),
small acids and reducing agents (MLI, FLC, BME, DTT), detergents and buffers
(CXS, NHE, BOG, LDA), and the unknown atom and ligand placeholders UNX and
UNL.

The name alone is never decisive. Many additives also have few atoms, high
B-factors, partial occupancy, many copies or a surface position, and the
heuristics catch those as well as components missing from the list.

### Metals: the caveat

MG, CA, ZN, NA and K are on the blacklist because they usually come from the
crystallisation buffer, but a zinc in a metallo-β-lactamase or a magnesium in
a kinase is catalytic. A metal is therefore judged by its coordination and
burial, not by its name. It is **protein-coordinated** if it has at least 3
protein N/O/S atoms within 3.0 Å, or 2 such atoms and a buried fraction of at
least 0.75. A protein-coordinated metal gets +2.00 instead of the blacklist
penalty (its reasons say "on the additive list, kept because it is
protein-coordinated"). A metal that is not protein-coordinated gets the
blacklist penalty, if it is on the list, and −1.00.

A catalytic metal is plausible, but it usually loses to an organic ligand
bound next to it, because the size and buried-area terms favour larger
molecules. That is intended: the exercise is better built on the inhibitor
than on the zinc. Force the metal with `--ligand ZN:A:1` if it is the point
of the exercise.

### Interface mapping

For the chosen candidate, the interface is every residue of the target chain
with any heavy atom within `--cutoff` (default 4.5 Å) of any ligand heavy
atom, found with `gemmi.NeighborSearch`. For each residue the block records:

* **numbering in both systems**: author (`auth_seq_id`, `auth_ins_code`, as
  in PyMOL, ChimeraX and the PDB file) and label (`label_seq_id`, the position
  in the SEQRES / `_entity_poly_seq` sequence, starting at 1). They differ in
  most entries, and a residue looked up in the wrong system would silently
  break the exercise. Later steps map both to UniProt and CDS numbering.
* `min_distance` (Å) and `contacts`, the number of residue–ligand heavy-atom
  pairs within the cutoff;
* `buried_area`: the area (Å²) the residue loses when the ligand binds;
* `hydrogen_bond`, `salt_bridge`: see below;
* `rsa`: the residue's relative solvent accessibility in the model without the
  ligand (all polymer chains present, other ligands absent), i.e. accessible
  area divided by the theoretical maximum of Tien et al. (2013) for the
  residue type; `null` for non-standard residues without a tabulated maximum.

**Hydrogen bonds and salt bridges are geometric approximations.** The
structures have no hydrogens, so neither the hydrogen positions nor the
protonation states are known:

* *Hydrogen bond*: a donor–acceptor pair at 2.2–3.5 Å. Protein donors and
  acceptors come from the atom names (backbone N except proline is a donor;
  backbone O and OXT are acceptors; side-chain N/O of Arg, Asn, Gln, His, Lys,
  Ser, Thr, Tyr, Trp, Asp and Glu as in standard tables, with His, Ser, Thr
  and Tyr counted as both). Every N and O of a small-molecule ligand counts as
  both donor and acceptor. Pairs closer than 2.2 Å are treated as covalent
  bonds, not hydrogen bonds. Angles are not checked.
* *Salt bridge*: two oppositely charged groups within 4.0 Å. Positive in
  proteins: Arg NE/NH1/NH2, Lys NZ, His ND1/NE2 (His is assumed charged) and
  the N-terminal N; negative: Asp OD1/OD2, Glu OE1/OE2 and the C-terminal
  O/OXT. In small molecules, bonds are inferred from distances, and these
  groups are taken as charged: terminal O on P (phosphate, phosphonate), on S
  with three or more O (sulfate, sulfonate), or one of two terminal O on a
  three-connected C (carboxylate); N of amidines and guanidines, quaternary N,
  and a terminal N on a single-bonded C (C–N ≥ 1.45 Å, primary amine). Metal
  ions are not counted as salt-bridge partners.

### Surface areas

Shrake–Rupley with 96 points per atom and a 1.4 Å probe. Atom radii are the
van der Waals radii tabulated in gemmi (Bondi values for C, N, O, S),
capped at 2.0 Å, and 1.4 Å for metal ions. Only atoms within reach of the
ligand are evaluated, so a whole run takes about a second for a typical
entry.

### Annotations (network, optional)

Unless `--no-annotations` is given, the script looks up:

* UniProt (`rest.uniprot.org`) for the target entity's accession: active-site,
  binding-site and site features, mapped to `label_seq_id` through the
  `_struct_ref_seq` alignment. An obsolete (demerged) accession is followed to
  its replacements.
* RCSB chemical component records (`data.rcsb.org/rest/v1/core/chemcomp/`)
  for organic components with 7 or more heavy atoms that are not on the
  blacklist: DrugBank cross-reference.

Responses are cached under `.cache/annotations/uniprot/` and
`.cache/annotations/chemcomp/`; a failed request only logs a warning and the
evidence is then skipped. The subject-of-investigation flag needs no network:
it comes from the mmCIF file (newer entries) or from a `candidate` block.

## The `ligand` block

```json
"ligand": {
  "source": "https://files.rcsb.org/download/3IOG.cif.gz",
  "structure_file": "work/3IOG.cif.gz",
  "assembly": "1",
  "cutoff_angstrom": 4.5,
  "target_chain": "A",
  "target_entity": {"entity_id": "1", "label_asym_id": "A", "description": "Beta-lactamase", "length": 227,
                    "uniprot": "P26918"},
  "chosen": {
    "id": "SDF", "entity_type": "non-polymer", "entity_id": "5", "chain": "A", "label_asym_id": "J",
    "auth_seq_id": 311, "auth_ins_code": null,
    "name": "[(R)-(2,4-dichlorophenyl)(sulfanyl)methyl]phosphonic acid", "formula": "C7 H7 Cl2 O3 P S",
    "copies": 1, "target_chain": "A", "heavy_atoms": 14, "contact_residues": 13, "buried_fraction": 0.83,
    "buried_area": 514.76, "plausible": true, "score": 6.41,
    "reasons": ["+1.40 14 heavy atoms", "-1.00 occupancy 0.65", "+2.00 deep pocket, buried 83.02%",
                "+1.95 13 contacting residues", "+2.06 buried area 514.76 A^2"],
    "forced": false
  },
  "rejected": [
    {"id": "ZN", "entity_type": "metal", "auth_seq_id": 1, "plausible": true, "score": 5.0, "...": "...",
     "reason": "outscored by SDF A:311 (5.00 vs 6.41)"},
    {"id": "GOL", "entity_type": "non-polymer", "auth_seq_id": 2, "plausible": false, "score": -5.4, "...": "...",
     "reason": "buffer, salt or cryoprotectant component; 6 heavy atoms; mean B 26.47 A^2 vs structure mean 11.07 A^2; occupancy 0.50"},
    {"id": "HOH", "entity_type": "water", "copies": 3, "plausible": false, "score": null, "...": "...",
     "reason": "solvent (water)"}
  ],
  "interface": [
    {"auth_seq_id": 224, "auth_ins_code": null, "label_seq_id": 169, "residue": "LYS", "min_distance": 2.71,
     "contacts": 5, "buried_area": 8.21, "hydrogen_bond": true, "salt_bridge": true, "rsa": 0.22}
  ]
}
```

| key               | meaning                                                                          |
|-------------------|----------------------------------------------------------------------------------|
| `source`          | URL of the coordinate file                                                       |
| `structure_file`  | the file used, relative to the kit directory                                     |
| `assembly`        | assembly id used, or `asu`                                                       |
| `cutoff_angstrom` | interface cutoff used                                                            |
| `target_chain`    | author chain id of the protein chain the exercise is about                       |
| `target_entity`   | its entity id, label chain id, description, SEQRES length and UniProt accession (`_struct_ref`) |
| `chosen`          | the ligand, a candidate record plus `forced` (true if `--ligand` decided)        |
| `rejected`        | every other candidate, best first, each a candidate record plus `reason`, the one-phrase reason it lost |
| `interface`       | one record per contacting residue of the target chain, in sequence order         |

Candidate record (`chosen` and `rejected`):

| key                | meaning                                                                     |
|--------------------|-----------------------------------------------------------------------------|
| `id`               | chemical component id; for a polymer partner its entity id; for a glycan the joined component ids (`NAG+NAG`) |
| `entity_type`      | `non-polymer`, `metal`, `branched`, `polymer` or `water`                    |
| `entity_id`        | entity id in the entry                                                      |
| `chain`, `label_asym_id` | author chain id (with `-<operator>` for symmetry copies) and label chain id |
| `auth_seq_id`, `auth_ins_code` | author residue number (non-polymers and metals only)            |
| `name`, `formula`  | from `_chem_comp`; for polymers and glycans the entity description and `null` |
| `copies`           | how many copies of this component (or chains of this entity) the model contains |
| `target_chain`     | the target chain the candidate was assessed against (`null` if none)        |
| `heavy_atoms`, `contact_residues`, `buried_fraction`, `buried_area` | the features above (`null` where not computed) |
| `plausible`, `score`, `reasons` | the assessment; `score` is `null` for excluded candidates   |

Interface record: `auth_seq_id`, `auth_ins_code`, `label_seq_id`, `residue`
(three-letter name), `min_distance`, `contacts`, `buried_area`,
`hydrogen_bond`, `salt_bridge`, `rsa`, as described under
[Interface mapping](#interface-mapping). Distances and areas are rounded to
two decimals.

## Data files

| file                   | contents                                                                         |
|------------------------|----------------------------------------------------------------------------------|
| `data/additives.yaml`  | `additives`: buffer, salt and cryoprotectant component ids; wildcards allowed    |
| `data/cofactors.yaml`  | `cofactors`: component ids of common cofactors and coenzymes (NAD, FAD, FMN, SAM, PLP, TPP, CoA, haem, …) |

## Tests

```bash
python -m pytest tests/test_02_pick_ligand.py              # offline
python -m pytest tests/test_02_pick_ligand.py -m network   # 1ENY must pick NAD
```

The offline tests use `tests/fixtures/structure_trimmed.cif`, a trimmed copy
of 3IOG (CphA metallo-β-lactamase, *Aeromonas hydrophila*) with 52
residues: the pocket around the inhibitor SDF and the catalytic zinc (Asp120,
Cys221, His263), one surface glycerol, one surface sulfate, three waters, and
a surface zinc made from a water bound only to Glu247.
`tests/fixtures/make_structure_trimmed.py` regenerates it from the full entry.
The fixture kit `tests/fixtures/kit_3IOG/` holds a step-0 `kit.json` only.

They check that SDF is chosen and glycerol, sulfate and water are rejected
with reasons; that `--ligand` overrides the choice and is recorded as forced;
the interface against the expected set of 13 residues at 4.5 Å (2 at 3.0 Å);
author and label numbering; a hydrogen bond and salt bridge (Lys224) and a
purely hydrophobic contact (Val67); that the catalytic zinc is kept and the
surface zinc rejected; the block keys; that a re-run without `--force` leaves
`kit.json` unchanged; and that `--list` writes nothing.

## Sanity check (2026-11-28)

Run with annotations on (UniProt and RCSB reachable):

| entry | kind                  | target                               | chosen                           | score | interface |
|-------|-----------------------|--------------------------------------|----------------------------------|-------|-----------|
| 1KZN  | drug-bound enzyme     | DNA gyrase subunit B, *E. coli* (P06982) | CBN, clorobiocin (DrugBank, contacts UniProt sites) | 12.50 | 20 residues |
| 1ENY  | cofactor-bound enzyme | InhA, *M. tuberculosis* (P0A5Y6)     | NAD (cofactor, DrugBank)         | 15.50 | 26 residues |
| 1BRS  | protein–protein       | barnase, *B. amyloliquefaciens* (P00648) | entity 2, barstar, chain D (1552.73 Å², contacts the active site) | 5.88 | 19 residues, 4 salt bridges |

Also checked: 3IOG picks SDF over the catalytic zinc, two glycerols and five
sulfates; 4EV4 (SFC-1 carbapenemase) picks the meropenem acyl-enzyme MER over
four ethylene glycols; 2HHB (haemoglobin) picks HEM over phosphate and the
α-chains.

## Known limitations

* Hydrogen bonds and salt bridges are distance-only (see above); expect false
  positives for ligand N atoms that cannot donate, and for His that is
  neutral.
* Surface areas use united-atom radii without hydrogens; buried areas and
  RSA are estimates and have not been compared against a dedicated tool.
* Only the first alternative conformation is used; a ligand modelled in two
  partial conformations is assessed in the first one, with its partial
  occupancy penalised.
* Covalently bound ligands (acyl-enzymes) are treated like any other ligand;
  the covalent bond is not reported.
* Large assemblies (capsids, ribosomes) are built in full and may be slow.
* The UniProt site bonus does not check which ligand a binding-site feature
  refers to.
