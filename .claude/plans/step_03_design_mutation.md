# Step 3 — Choose the residue and its replacement

**Script:** `scripts/03_design_mutation.py`
**Doc:** `doc/03_design_mutation.md`
**Test:** `tests/test_03_design_mutation.py`

## Read first

@README.md
@.claude/CLAUDE.md
@doc/kit_schema.md
@doc/02_pick_ligand.md
@baxterlite/kitstate.py

## Context

In a Baxter-lite exercise kit the student receives a bacterial coding sequence
with one nucleotide changed, and must end by arguing that the resulting amino
acid change, which sits at the protein's interface with a bound ligand, could
increase virulence, pathogenicity or drug resistance (VPR). For that argument
to be possible, the change has to be structurally consequential and the reason
has to be visible in a picture: a side chain that no longer fits, a charge
where none belongs, a lost hydrogen bond.

This step makes that choice. It works on one kit directory in which the ligand
and its interface have already been determined and recorded in `kit.json` as
the `ligand` block (chosen ligand, target chain, and one record per contacting
residue with author and label numbering, minimum distance, contact count,
buried area, hydrogen-bond and salt-bridge flags, relative solvent
accessibility). The structure itself is in `work/` as mmCIF, for the geometry
this step needs beyond those summaries.

Two properties matter as much as the ranking itself. First, the reasoning must
be **transparent**: every component of the score is reported separately,
because the teacher documentation has to explain to a human why this residue
and this replacement. Second, the output must be a **ranked list, not a single
choice**, because the change must eventually be producible by a *single*
nucleotide substitution, and the most damaging amino acid change is often two
nucleotide changes away from the original codon.

## Input / output

* Input: `kit.json` with the `ligand` block; the mmCIF in `work/`; weights
  from `data/mutation_weights.yaml`.
* Output: the `mutation` block in `kit.json`.

The `mutation` block contains `source` (`literature` or `invented`),
`weights_file` and its checksum, and `ranked`: a list of candidates, each with
the residue (author and label numbering, three-letter name), the replacement
amino acid, the total score, a dictionary of the individual score components,
and a one-paragraph plain-language rationale written for a human reader and
reused verbatim in the teacher documentation.

## What to implement

Score every (interface residue → each of the other 19 amino acids) pair.
Components, each reported individually:

* **Steric clash** — side-chain volume increase against the free space
  available around the residue, where free space is estimated from neighbour
  atom counts in a shell around the side-chain centroid. A large positive ΔV in
  a tight pocket is the strongest signal available.
* **Cavity creation** — the opposite case, a large residue replaced by a small
  one, losing contact surface. Real but weaker than a clash.
* **Polarity change** — hydrophobic ↔ polar swap, worst when a polar side chain
  is buried against an apolar part of the ligand.
* **Charge change** — charge reversal facing a charged ligand group or an
  existing salt-bridge partner is the worst case; charge introduced into a
  buried site next; charge removed from an existing salt bridge next.
* **Hydrogen-bond loss** — the residue donates or accepts a hydrogen bond to
  the ligand and the replacement cannot.
* **Special cases** — proline introduction (backbone strain; extra weight in a
  helix or strand, so secondary structure must be read from the structure),
  glycine introduction (flexibility, lost side chain), cysteine introduction
  (reactive, unpaired), and any replacement that would break an existing
  disulfide.
* **Penalties** — replacement chemically too similar to the original (Leu→Ile,
  Asp→Glu, Ser→Thr and the like); residue barely in contact (few contacts,
  large minimum distance); residue poorly ordered (high B-factor, low
  occupancy, partial side chain).
* **Plausibility bonus**, optional — the substitution matches a known
  resistance or virulence mutation in the same family, taken from the entry
  annotation or a curated `data/known_vpr.yaml` (which may legitimately be
  empty at first).

Weights live in `data/mutation_weights.yaml`, with amino acid volumes,
hydropathy and charge in `baxterlite/aminoacids.py`, so that tuning the
heuristics never means editing scoring code.

Keep the top `--top` candidates (default 10) in ranked order.

**Known-mutation path.** If the entry itself describes a mutation — from a
`candidate` block if present, or from the mmCIF metadata — and that mutation's
position lies in the interface list, rank it first and set
`source: literature`. Otherwise set `source: invented`. The documentation must
be explicit that invented mutations are heuristic and experimentally untested.

### CLI

```
python scripts/03_design_mutation.py <kit_dir> [--residue AUTH_NUM]
       [--to AA] [--top 10] [--weights data/mutation_weights.yaml]
       [--explain] [--force] [--verbose]
```

`--residue` and `--to` force a choice, which is then still scored and explained
so the teacher documentation reads the same way. `--explain` prints the
component breakdown for the ranked candidates as a table on stdout.

## Independent test — `tests/test_03_design_mutation.py`

No network. Commit `tests/fixtures/kit_interface/kit.json` — a kit with a
hand-written `ligand` block — together with the trimmed mmCIF it refers to, so
that this step is testable without running any other script.

* A small buried residue in a tight pocket replaced by tryptophan scores high
  on steric clash; the same replacement at an exposed, barely contacting
  residue does not.
* A buried leucine → aspartate scores high on polarity change; leucine →
  isoleucine is penalised as too similar and does not reach the top of the
  list.
* An arginine salt-bridging the ligand → glutamate scores higher than
  arginine → alanine, and the charge-reversal component is what makes the
  difference.
* A residue hydrogen-bonding the ligand → phenylalanine records
  hydrogen-bond loss; → tyrosine records less of it.
* Breaking a disulfide is detected and scored.
* Doubling one weight in a copy of the weights file changes the ranking in the
  expected direction and nothing else.
* `--residue`/`--to` force exactly that pair into first place, with the
  components still populated.
* `ranked` has at most `--top` entries, is sorted by descending score, contains
  no duplicate (residue, replacement) pair, and every entry has a non-empty
  rationale string.
* A `ligand` block whose interface list is empty produces a clear error naming
  the cause, not a traceback.
* A hand-written known mutation at an interface position sets
  `source: literature` and ranks first; one at a non-interface position does
  not, and `source` stays `invented`.

## Definition of done

1. The script runs on at least two real kits and the top three suggestions in
   each are inspected by eye for structural sense; record the verdict in the
   doc.
2. `python -m pytest tests/test_03_design_mutation.py` passes.
3. `doc/03_design_mutation.md` exists, documents every score component with its
   default weight and the reasoning behind it, the ranked-list output, the
   literature-vs-invented distinction and the untested-heuristic caveat, and is
   listed in `doc/index.md`.
4. The **Departures from the plan** section below is filled in.
5. The `Status` cell for step 3 in `.claude/plans/MASTER_PLAN.md` reads `done`.

## Departures from the plan

Implemented 2026-11-28.

* **`source` of the block.** The plan asks for `source: literature |
  invented`. That would be a second nomenclature for the field every other
  block fills with an accession, a URL or `computed` (doc/kit_schema.md), so
  the schema won: `source` is the accession or URL the mutation is published
  under (the RCSB entry for a mutation the entry describes, the record's DOI or
  URL for one from `data/known_vpr.yaml`, that file itself if the record gives
  no reference), and `computed` for an invented one — which
  doc/03_design_mutation.md spells out as meaning "invented here". The
  distinction the plan wants is therefore `source == "computed"` or not, and the
  details are in `known_mutation` and in each ranked entry's `literature`
  (which carries the same `accession`). The words `literature` and `invented`
  survive only in the log and the summary line.
* **Polarity, not hydropathy.** The polarity component uses a polarity class
  (0 apolar … 1 polar) rather than a hydropathy scale, because a hydropathy
  difference counts the loss of a charge a second time (Arg→Ala would then
  score under both `polarity_change` and `charge_change`) and the arginine test
  of this plan could not hold without double-counting being removed.
* **Hydrogen-bond loss at a salt bridge** is halved, for the same reason: its
  ionic part is already in `charge_change`.
* **Proline weight is split** into `proline_introduction` and
  `proline_in_secondary_structure`, as the plan's "extra weight in a helix or
  strand" requires two numbers.
* **Geometry, and no biological assembly.** The step reads the coordinate file
  as deposited and sets up the crystal symmetry, so the neighbour search sees
  symmetry mates; step 2's assembly building was deliberately not reused. The
  consequence is that a ligand which step 2 found only in the assembly (a chain
  name with an operator suffix) may not be located here; the polarity of the
  contact is then left unknown and the script warns.
* **No shared structure module.** Step 2's `Structure`/`load_structure`
  machinery was not moved into `baxterlite/`: this step needs much less (no
  SASA, no assembly) and moving it would have meant editing a finished step and
  its tests. What is shared is the new `baxterlite/aminoacids.py` (tables and
  the mutation-text parser). Step 1's own `pdbx_mutation` regex was left
  untouched.
* **Secondary structure** is assigned from each residue's own φ/ψ, with
  generous windows, and is `unknown` where a neighbour is missing from the
  model. No hydrogen-bond pattern is examined; it only feeds the proline
  weight.
* **`--residue` / `--to`.** Either one alone restricts the list. Together they
  pin that pair at rank 1 while the rest of the ranking is still computed, so
  the teacher can see what was overridden. Consequently `ranked` is sorted by
  descending score *except* for a pinned first entry — which is also how a
  published mutation that scores modestly (4EV4's E166A, 4.47 against 7.50 for
  the best invented one) can still be rank 1.
* **The fixture needed a disulfide.** The trimmed 3IOG of step 2 has a single
  cysteine, so `tests/fixtures/make_kit_interface.py` derives
  `tests/fixtures/kit_interface/work/3IOG.cif` from
  `tests/fixtures/structure_trimmed.cif` by turning Leu161 and Tyr164 into a
  disulfide-bonded pair of cysteines (SG–SG 2.05 Å, CB–SG 1.81 Å, no clash with
  the rest of the model). The generator needs no network. The `ligand` block of
  that kit is hand-written, with an interface list chosen so that one residue
  exercises each component; because the model is trimmed to the pocket, the
  shells around its side chains hold fewer atoms than in the full entry, so the
  tests compare components with each other rather than with absolute values.
* **A gemmi pitfall worth recording.** `NeighborSearch.Mark.pos` is the
  position wrapped into the unit cell, and deposited coordinates need not lie
  inside the cell, so distances must be measured either from
  `mark.to_cra(model).atom.pos` (image 0) or through
  `UnitCell.find_nearest_pbc_image`. Using `mark.pos` silently gave zero
  neighbours for whole entries.
* **Known-mutation safeguard, beyond the plan.** A described mutation is
  accepted only if the structure's residue at that position is the published
  wild type or the published replacement; otherwise the numbering disagrees
  with the file and the record is ignored with a warning. Entries that *are*
  the mutant (4EV4) are recorded as `entry_is_mutant: true`, and the ranked
  entry keeps the published direction (wild type → mutant), which is what step
  6 needs.
* **Weights file checksum.** Recorded as `weights_sha256`, and `weights_file`
  is stored relative to the repository when it lies inside it.
* Everything the plan asked for was implemented; nothing could not be
  reproduced.
