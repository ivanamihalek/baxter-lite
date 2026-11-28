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

_To be filled in by the implementing session: deviations from this plan,
anything that could not be reproduced, anything that could not be implemented.
Write "none" if there were none._
