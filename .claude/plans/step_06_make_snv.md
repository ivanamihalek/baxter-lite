# Step 6 — Design the single-nucleotide substitution

**Script:** `scripts/06_make_snv.py`
**Doc:** `doc/06_make_snv.md`
**Test:** `tests/test_06_make_snv.py`

## Read first

@README.md
@.claude/CLAUDE.md
@doc/kit_schema.md
@baxterlite/kitstate.py

## Context

The one file a Baxter-lite student actually receives is a bacterial coding DNA
sequence in which **exactly one** nucleotide differs from the reference. From
it they must identify the gene and the species, find the difference, translate
it, and then interpret the amino acid change on the protein structure. This
step produces that file, and it is the point at which the exercise becomes
real: everything upstream is analysis, this is the artefact.

Two constraints shape the work. First, a single nucleotide substitution cannot
produce every amino acid change — many pairs are two or three base changes
apart — so the step is given a *ranked list* of desired amino acid changes and
must walk it until it finds one that a single base change can reach. Second,
the file must give nothing away: a student who reads a header naming the
organism, the gene or an accession has been handed tasks 1 and 2 for free.

This step works on one kit directory in which `kit.json` already holds:

* a `mutation` block with `ranked`, a scored list of candidates, each naming
  the residue and its intended replacement amino acid, in preference order;
* a `protein` block with the full-length UniProt sequence and, for each
  candidate, its position in UniProt numbering;
* a `cds` block with the validated reference coding sequence, its codon table
  (11 for bacteria) and its accession, whose translation is known to be
  identical to the UniProt sequence.

## Input / output

* Input: `kit.json` with the `mutation`, `protein` and `cds` blocks.
* Output: `student/sequence.fasta` and the `snv` block in `kit.json`.

The `snv` block contains: the candidate index used, the codon number, the
1-based position within the CDS, the reference and alternate base, the codon
before and after, `c.` notation (for example `c.388A>G`), `p.` notation (for
example `p.Ser130Gly`), whether the change is a transition or a transversion,
the discarded candidates with the reason each was discarded, and the discarded
alternative base changes for the chosen candidate.

## What to implement

* Walk `ranked` in order. For each candidate, find the codon at the UniProt
  position (assert the codon translates to the residue the candidate claims),
  enumerate all nine single-base changes, and keep those that give the target
  amino acid. Take the first candidate that is reachable; record each skipped
  one with its reason — typically "needs 2 nucleotide changes".
* Among reachable base changes for the chosen candidate, prefer a transition
  (A↔G, C↔T) over a transversion, as transitions are the commoner mutation in
  nature and the exercise should look plausible.
* Reject a base change that creates an internal stop codon, and check whether
  it creates or destroys a common restriction site; prefer one that does
  neither, and record the check either way.
* Apply the change to the reference CDS, re-translate under the recorded codon
  table, and assert that the translation differs from the reference protein at
  exactly one position, that it is the intended position, and that the new
  residue is the intended one. Any failure here is a bug, not a user error —
  raise.
* Write `student/sequence.fasta` with a **neutral header**: the kit id and
  nothing else. No organism, no gene name, no accession, no "mutant", no
  "variant". Wrap sequence lines at `--wrap` (default 60). With `--plain`, also
  write a `.txt` holding the bare sequence, convenient for pasting into a
  search box.

### CLI

```
python scripts/06_make_snv.py <kit_dir> [--pick N] [--wrap 60] [--plain]
       [--force] [--verbose]
```

`--pick N` forces the use of ranked candidate N, failing loudly if it is not
reachable by a single base change.

## Independent test — `tests/test_06_make_snv.py`

No network. Commit `tests/fixtures/kit_ready/kit.json` — a kit whose
`mutation`, `protein` and `cds` blocks are hand-written and mutually
consistent, with a short CDS — so this step runs without any other script.
Design the fixture so that the top-ranked candidate needs two base changes and
the second is reachable: that path is the whole reason the step takes a list.

* The unreachable top candidate is skipped with the recorded reason, and the
  second candidate is used.
* The produced sequence differs from the reference at exactly one position, and
  that position is the one recorded in the block.
* Its translation differs from the reference protein at exactly one residue,
  which is the intended residue and the intended replacement.
* `c.` and `p.` notation are both correct, hand-checked, for several fixture
  cases.
* Given a choice between a transition and a transversion reaching the same
  amino acid, the transition is chosen, and the transversion appears among the
  discarded alternatives.
* A base change that would create an internal stop is rejected.
* The FASTA header contains the kit id and matches a strict pattern; a test
  asserts it contains none of the organism name, gene name or accession present
  in the fixture blocks, and none of the words "mutant", "variant", "mutation".
* Line wrapping honours `--wrap`, and `--plain` writes a sequence-only file
  whose content equals the FASTA sequence.
* `--pick` on an unreachable candidate fails with a clear message.
* A `ranked` list in which *no* candidate is reachable fails with a message
  saying so, and naming how many were tried.
* A `cds` block whose translation does not match the `protein` block is
  detected before anything is written.

## Definition of done

1. The script produces a student sequence for at least three real kits, and in
   each case the single difference is confirmed by an independent alignment of
   student against reference sequence; record this in the doc.
2. `python -m pytest tests/test_06_make_snv.py` passes.
3. `doc/06_make_snv.md` exists, documents the candidate walk and why a ranked
   list is needed, the transition preference, the stop and restriction-site
   checks, the `snv` block, and the neutral-header rule with its rationale; it
   is listed in `doc/index.md`.
4. The **Departures from the plan** section below is filled in.
5. The `Status` cell for step 6 in `.claude/plans/MASTER_PLAN.md` reads `done`.

## Departures from the plan

_To be filled in by the implementing session: deviations from this plan,
anything that could not be reproduced, anything that could not be implemented.
Write "none" if there were none._
