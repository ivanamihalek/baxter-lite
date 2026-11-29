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

* **The student FASTA header changed in step 6.** Step 6 wrote the kit id
  (`>1KZN`), which is the PDB id, so the header check of this plan failed every
  existing kit. On the user's decision, `exercise_code` moved from step 8 into
  `baxterlite/kitstate.py`, and step 6 now writes the exercise code
  (`>BX-B42A25`), the same code the slides show. The step 6 test, the step 6
  and 8 docs and the student files of 1KZN, 3IOG and 4EV4 (step 6 re-run with
  `--force`; only the header line changed) were updated.
* **Steps 6 and 7 fixed for numbering-map runs not in UniProt.** Step 4 writes
  `"uniprot": null` for an expression tag. Step 6 (`author_scheme`) and step 7
  (`author_number`) assumed every run had UniProt numbers and crashed with a
  `TypeError` on 5NJB, 6N6U and 2A5D. Both now skip such runs, with a
  regression test each.
* **Practice decks may name the PDB id in Task 4.** The plan says no deck may
  contain the PDB id, but step 8's practice mode names it by design in the
  Task 4 statement. The deck check reuses step 8's exemption for that one
  statement in decks recorded as practice decks. Anywhere else, or in an
  exam deck, the PDB id fails the kit.
* **"Block present" for steps 7 and 8** means their files exist, because those
  steps write no block. Step 0 counts as done when `kit.json` loads; an unknown
  future stage without `BLOCK` counts as done when it has a provenance record.
* **`--force` includes step 0**, so a forced build starts from a fresh
  `kit.json`: earlier provenance and hand-given stage options are dropped.
* **`--keep-going`** is read as "after a failed stage, still run the later
  stages of the same kit". In batch mode the next candidate is always built,
  with or without it.
* **The `candidate` block is written by this script.** With
  `--from-candidates`, the step-1 record is stored as the `candidate` block
  that steps 2, 3 and 7 already read and that no script wrote so far.
* **A `build` check** heads `VALIDATION.md` when the run built the kit (12
  lines after a build, 11 with `--validate-only`). It records a failed stage
  in the same checklist.
* **Fixture.** `tests/fixtures/kit_valid/` is generated by
  `tests/fixtures/make_kit_valid.py` from `kit_complete` with a synthetic
  structure, running the real steps 6–8, rather than written by hand.
* **Not reproduced / not built:** of the top 8 candidates, 5F83 and 6COJ are
  refused by step 4 (the entries are mutants at the step-3 candidate), and
  7LR9 needs `NCBI_EMAIL`, which was not set in this session. 2A5D passes
  validation, but step 2 chose a protein-coordinated sodium ion as its ligand.
  The validation pass checks consistency, not whether the ligand is relevant,
  so this kit needs a teacher's review.
* **Added after the step was done: a numbering warning and filing by
  verdict.** On the user's request, a kit whose PDB author numbering differs
  from the UniProt numbering in any run of the step-4 numbering map (tag runs
  not in UniProt left out) gets a `numbering` warning in `VALIDATION.md` and
  the verdict TENTATIVE, which still counts as passed (exit 0). Kits are filed
  by verdict: PASS in `kits/<KIT_ID>/`, TENTATIVE in `kits/tentative/`, FAIL
  in `kits/failed/`; a filed kit is moved back to `kits/<KIT_ID>/` before it
  is built or validated again, and nothing is overwritten. The fixture 9TST
  (author = UniProt + 10) is therefore TENTATIVE. Re-validated: 3ZCB, 5NJB,
  6N6U stay; 1KZN, 2A5D, 3IOG, 4EV4 are tentative; 5F83, 6COJ, 7LR9 failed.
