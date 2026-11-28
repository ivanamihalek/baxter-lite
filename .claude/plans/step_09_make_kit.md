# Step 9 — Build a whole kit and validate it

**Script:** `scripts/09_make_kit.py`
**Doc:** `doc/09_make_kit.md`
**Test:** `tests/test_09_make_kit.py`

## Read first

@README.md
@.claude/CLAUDE.md
@doc/kit_schema.md
@doc/index.md
@baxterlite/kitstate.py

## Context

Baxter-lite builds exercise kits for beginner bacterial bioinformatics. A
finished kit holds a teacher document with the answer key, visualisation
scripts, and — for the student — one bacterial coding DNA sequence with a
single nucleotide changed plus a localised slide deck. The change sits at a
residue on the protein's interface with a bound ligand, and the exercise asks
the student to end by proposing how it increases virulence, pathogenicity or
drug resistance.

Each stage of that construction is a separate script under `scripts/`, numbered
in execution order, each reading what it needs from `kits/<KIT_ID>/kit.json`,
writing one block back, and appending a provenance record. Running them by hand
is right while developing one kit and wrong when building twenty.

This step is the driver and, more importantly, the gate. The individual scripts
each check their own work; nothing yet checks that the *kit as a whole* is
coherent — that the sequence the student receives really differs from the
reference at one position, that this position really corresponds to the residue
the teacher document discusses, that this residue really is at the ligand
interface, and that nothing in the student material gives the answer away. A
kit that fails any of these looks completely normal and wastes a classroom
hour. The validation pass is therefore the part of this step worth getting
right.

## Input / output

* Input: a PDB id, or a `candidates.json` produced by the search stage (a
  ranked list of records, each with at least a `pdb_id`); the scripts under
  `scripts/`; the blocks each of them writes, as documented in
  `doc/kit_schema.md` and the per-stage pages listed in `doc/index.md`.
* Output: a complete `kits/<KIT_ID>/` tree, `kits/<KIT_ID>/VALIDATION.md`,
  a one-line verdict per kit on stdout, and `kits/index.md` tabulating every
  kit built so far.

## What to implement

### Orchestration

* Discover the stage scripts in `scripts/` by their numeric prefix and run them
  in order, in-process where they expose a `main(argv)` and as subprocesses
  otherwise; prefer in-process so that tracebacks stay useful.
* Skip a stage whose block is already present in `kit.json` unless `--force`.
* On failure, report which script failed, with its message, and in batch mode
  move on to the next candidate rather than stopping. `--keep-going` controls
  this for the single-kit case too.
* `--validate-only` runs nothing and validates an existing kit.
* Pass `--lang` through to the deck stage.

### Validation pass — every check must fail the kit

* The student sequence differs from the reference coding sequence at **exactly
  one** position, and it is the position recorded in `kit.json`.
* Its translation differs from the reference protein at exactly one residue,
  that residue is the intended one, and the new amino acid is the intended one.
* The mutated residue appears in the recorded ligand interface list — compare
  in a single, explicitly named numbering system, converting through the
  recorded numbering map rather than assuming the systems agree.
* The student sequence file's header and every slide in every produced deck
  contain none of: the organism name, the gene name, any accession, the PDB id,
  or any term from the forbidden-resource blacklist.
* Every `kit.json` block that the teacher document and the decks draw on is
  present and non-empty.
* The teacher document, the visualisation scripts and all requested decks exist
  and are non-empty.
* The residue numbers written into the visualisation scripts exist in the
  structure, with the expected residue names, in the numbering those programs
  use.
* The reference sequence's translation still matches the protein sequence —
  recheck rather than trust the recorded flag.

Write the result to `VALIDATION.md` as a checklist with one line per check,
pass or fail with the observed value, so a teacher can see *what* is wrong
rather than only that something is.

### CLI

```
python scripts/09_make_kit.py [--pdb ID | --from-candidates FILE [--top N]]
       [--lang en|es|zh|ja|hr|all ...] [--root kits] [--force] [--keep-going]
       [--validate-only] [--verbose]
```

## Independent test — `tests/test_09_make_kit.py`

No network. Commit `tests/fixtures/kit_valid/` — a complete, internally
consistent kit: `kit.json` with every block, a short reference sequence, a
student sequence differing from it at one position inside the codon of an
interface residue, a teacher document, visualisation scripts, and two decks.
Derive the broken fixtures from it inside the test by copying and editing, so
that each broken case differs from the good one in exactly one way.

* The good fixture passes every check, and `VALIDATION.md` lists them all as
  passed.
* Two nucleotide differences fail, and the message names both positions.
* Zero differences fail.
* One difference that is synonymous fails the protein-change check.
* A difference placed in a non-interface residue's codon fails the interface
  check.
* A student FASTA header carrying the organism name fails the leak check; so
  does a deck with the gene name in it, and one with a blacklisted tool name.
* A missing teacher document, a missing deck and an empty deck each fail.
* A visualisation script naming a residue number absent from the structure
  fails.
* An interface comparison where author and UniProt numbering differ by an
  offset still succeeds through the numbering map, and fails if the offset is
  ignored — this is the check most likely to be silently wrong.
* Orchestration: with every block already present, no stage script is invoked
  (monkeypatch the runner and assert on calls); with `--force`, all are.
* A stage raising an error in batch mode leaves a recorded failure for that kit
  and proceeds to the next candidate.
* `kits/index.md` gains one row per kit and does not duplicate rows on re-run.

## Definition of done

1. At least three kits are built end to end from a candidate list in one
   command, all pass validation, and one deliberately broken kit is shown to
   fail with a clear `VALIDATION.md`.
2. `python -m pytest tests/test_09_make_kit.py` passes.
3. `doc/09_make_kit.md` exists, documents the orchestration, every validation
   check and what failing it means for the kit, the `VALIDATION.md` format and
   `kits/index.md`; it is listed in `doc/index.md`.
4. The **Departures from the plan** section below is filled in.
5. The `Status` cell for step 9 in `.claude/plans/MASTER_PLAN.md` reads `done`.

## Departures from the plan

_To be filled in by the implementing session: deviations from this plan,
anything that could not be reproduced, anything that could not be implemented.
Write "none" if there were none._
