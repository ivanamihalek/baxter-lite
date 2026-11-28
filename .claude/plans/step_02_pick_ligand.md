# Step 2 — Pick the relevant ligand and map its interface

**Script:** `scripts/02_pick_ligand.py`
**Doc:** `doc/02_pick_ligand.md`
**Test:** `tests/test_02_pick_ligand.py`

## Read first

@README.md
@.claude/CLAUDE.md
@doc/kit_schema.md
@baxterlite/kitstate.py

## Context

Baxter-lite builds exercise kits in which a student must find a mutation in a
bacterial coding sequence and then show, on the protein structure, that the
mutated residue sits **at the interface with a bound ligand**. The whole
exercise therefore hinges on correctly identifying which bound entity the
structure is really about.

PDB entries are full of things that are bound but meaningless: glycerol and
ethylene glycol from cryoprotection, sulfate and phosphate from the buffer,
chloride and sodium from the salt, PEG fragments, DMSO. An exercise built on a
glycerol molecule would be nonsense. The relevant ligand is the substrate,
substrate analogue, inhibitor, drug, cofactor — or a protein partner, which is
equally acceptable here.

This step works on one kit directory. It needs only the PDB id from
`kit.json`; everything else it derives from the structure itself. `gemmi` does
the parsing and the neighbour search.

## Input / output

* Input: `kits/<KIT_ID>/kit.json`, which contains at least `kit_id` and
  `pdb_id`. If a `candidate` block is present it may be used for hints
  (annotated ligands, UniProt accession), but the step must work without it.
* Output: the mmCIF file under `kits/<KIT_ID>/work/`, and the `ligand` block in
  `kit.json`.

The `ligand` block contains:

* `source`: the structure URL the coordinates came from.
* `chosen`: component id (or polymer entity id for a protein partner), entity
  type, chain, residue number, formula and name, copy number in the entry, the
  score and the reasons for it.
* `rejected`: every other candidate with its score and the reason it lost
  ("buffer component", "4 atoms", "mean B 78 Å² vs structure mean 32 Å²",
  "surface, 2 contacts").
* `target_chain`: the protein chain the exercise is about.
* `interface`: one record per contacting residue of the target chain —
  author numbering, label (SEQRES) numbering, three-letter name, minimum heavy
  atom distance, contact count, buried area estimate, booleans for hydrogen
  bond and salt bridge to the ligand, and relative solvent accessibility.
* `cutoff_angstrom` and `assembly` actually used.

## What to implement

### Structure retrieval

Download the mmCIF once into `work/` (`.cif.gz` is fine; `gemmi` reads it) and
reuse it on re-runs unless `--force`. Prefer the biological assembly over the
asymmetric unit, since interfaces are often between symmetry mates; record
which one was used.

### Candidate enumeration

Non-polymer entities excluding water, plus polymer entities other than the
target chain. Choose the target chain as the longest protein chain with a
UniProt reference unless `--chain` says otherwise.

### Rejecting additives

A blacklist of common buffer, cryoprotectant and salt components (GOL, EDO,
PEG and PG\*, SO4, PO4, CL, NA, K, MG, CA, ZN, ACT, ACY, TRS, MES, EPE, IMD,
DMS, FMT, NO3, MPD, CIT, TLA, …) in `data/additives.yaml`, combined with
heuristics that catch the rest: very low heavy-atom count, mean B-factor well
above the structure mean, occupancy below 1, placement at the surface with few
contacts, and many scattered copies of the same component.

Metals need care: a blacklisted metal that sits in the active site with
multiple protein coordination partners is catalytic and must *not* be
rejected on name alone. Treat coordination number and burial as the deciding
evidence.

### Promoting real ligands

Large buried surface area; deep pocket, i.e. many contacts and low solvent
accessibility; coincidence with an annotated binding or active site; an
annotation marking the component as a cofactor, drug or biologically relevant
ligand; or, for a protein partner, a substantial interface area rather than a
crystal contact. Score, rank, pick the top one, overridable with `--ligand`.

### Interface mapping

Residues of the target chain with any heavy atom within `--cutoff` (default
4.5 Å) of any ligand heavy atom, found with `gemmi.NeighborSearch`. Hydrogen
bonds are inferred geometrically from donor/acceptor atom types and distance
(≤ 3.5 Å), salt bridges from charged-group distance (≤ 4.0 Å); state in the
documentation that both are geometric approximations without hydrogens.

Record both author and label numbering for every residue: these differ in most
entries, and a residue identified in the wrong numbering system would silently
break the exercise.

### CLI

```
python scripts/02_pick_ligand.py <kit_dir> [--ligand COMP_OR_ENTITY]
       [--chain CHAIN] [--cutoff 4.5] [--assembly N|asu] [--list]
       [--force] [--verbose]
```

`--list` prints the ranked candidates with their scores and reasons, then exits
without writing anything.

## Independent test — `tests/test_02_pick_ligand.py`

Commit a trimmed mmCIF fixture at `tests/fixtures/structure_trimmed.cif` — one
protein chain, one real ligand in a pocket, one glycerol and one sulfate at the
surface, waters — and a fixture kit directory whose `kit.json` has only the
step-0 keys. Keep it small enough to read by eye.

Offline:

* The real ligand is chosen; glycerol, sulfate and water are rejected, each
  with a non-empty reason.
* Forcing `--ligand` to a rejected component overrides the decision and the
  block records that it was forced.
* The interface list for the fixture matches a hand-checked expected set of
  residues at 4.5 Å; a 3.0 Å cutoff yields a strict subset.
* Author and label numbering are both present and differ where the fixture
  makes them differ.
* A residue known to hydrogen-bond the ligand in the fixture has
  `hydrogen_bond: true`; a purely hydrophobic contact has it false.
* A catalytic zinc with several protein coordination partners is *not*
  rejected, while a surface zinc with one contact is.
* The written `ligand` block validates against the documented keys, and
  re-running without `--force` does not duplicate it.

Marked `@pytest.mark.network`:

* One real entry with a well-known drug or cofactor ligand downloads, parses,
  and selects the expected component; assert on the component id only.

## Definition of done

1. The script runs on at least three real entries of different kinds — a
   drug-bound enzyme, a cofactor-bound enzyme, and a protein–protein complex —
   and picks the right ligand in each; record the three in the doc.
2. `python -m pytest tests/test_02_pick_ligand.py` passes offline.
3. `doc/02_pick_ligand.md` exists, documents the `ligand` block, the additive
   blacklist and heuristics, the metal caveat, the geometric definition of
   hydrogen bonds and salt bridges, and is listed in `doc/index.md`.
4. The **Departures from the plan** section below is filled in.
5. The `Status` cell for step 2 in `.claude/plans/MASTER_PLAN.md` reads `done`.

## Departures from the plan

_To be filled in by the implementing session: deviations from this plan,
anything that could not be reproduced, anything that could not be implemented.
Write "none" if there were none._
