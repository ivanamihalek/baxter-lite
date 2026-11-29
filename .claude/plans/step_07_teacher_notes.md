# Step 7 — Teacher notes and visualisation scripts

**Script:** `scripts/07_teacher_notes.py`
**Doc:** `doc/07_teacher_notes.md`
**Test:** `tests/test_07_teacher_notes.py`

## Read first

@README.md
@.claude/CLAUDE.md
@doc/kit_schema.md
@baxterlite/kitstate.py

## Context

A Baxter-lite exercise kit has two halves. The student half is a coding DNA
sequence with one nucleotide changed, plus a short slide deck. The teacher half
is this step: a single English markdown document that says how the kit was
made, what the right answers are, and where students are likely to go astray —
together with ready-to-run scripts that reproduce the expected structural
image, so the teacher can see in ten seconds what the student is supposed to
arrive at after an hour.

The four tasks the student is set, and which the answer key must therefore
answer, are: identify the gene and the bacterial species from the sequence;
describe the role of the gene product in the bacterium; find where the sequence
differs from the reference and what the change does at the protein level; and
find the structure, make an image showing where the change sits relative to the
bound ligand, and propose how it could increase virulence, pathogenicity or
drug resistance (VPR).

This step writes no new facts of its own. Everything it prints comes out of
`kit.json`, which by this point holds the complete record of the kit:

* `candidate` (optional) — the PDB entry and how it was found;
* `ligand` — the chosen ligand, the competitors that were rejected and why, the
  target chain, and the interface residues;
* `mutation` — the ranked residue/replacement candidates with their individual
  score components and a plain-language rationale each, and whether the
  mutation is from the literature or invented;
* `protein` — UniProt accession and entry name, organism, gene names,
  sequences, and the residue numbering map across author, SEQRES and UniProt
  numbering;
* `cds` — the reference coding sequence, its accession, strain and codon table;
* `snv` — the nucleotide position and base change, `c.` and `p.` notation, and
  the alternatives that were discarded; its `numbering` sub-block gives the
  residue in author, UniProt and CDS codon numbering, `p.` in both, and a
  ready-made note for when they differ (see doc/06_make_snv.md);
* `provenance` — which script ran when, with which arguments.

If a block is missing, say which one and which script writes it, and stop.

## Input / output

* Input: `kit.json`; template `templates/teacher_notes.md.j2`.
* Output: `teacher/teacher_notes.md`, `teacher/show_mutation.pml`,
  `teacher/show_mutation.cxc`, and optionally `teacher/show_mutation.png`.

This step writes no `kit.json` block of its own beyond a `provenance` record.

## What to implement

### `teacher/teacher_notes.md`, rendered with `jinja2`

* **Summary table** — kit id, PDB entry, organism and strain, gene, protein
  name, ligand, the change in `c.` and `p.` notation, and literature vs
  invented.
* **How this kit was made** — one section per stage of the pipeline, with the
  decisions actually taken: the search that found the entry, the ligands that
  were rejected and on what grounds, the interface residues, the mutation
  candidates that were discarded and why (including those unreachable by a
  single base change), the sequence sources and the validation results.
  A teacher who disagrees with a choice should be able to see exactly which
  knob to turn.
* **Answer key**, in the order the students receive the tasks: the gene and
  species, with what a sequence search is expected to return and which close
  homologues may appear alongside; the role of the gene product in the
  bacterium; the position of the difference and the resulting protein change in
  both notations; and the structural interpretation — the ligand, the contact
  the residue makes, what the replacement destroys, and the VPR argument that
  follows.
* **Pitfalls and grading hints** — the author/UniProt numbering offset for this
  entry, paralogues or near-identical homologues that could mislead a search,
  any strain difference between structure and reference sequence, the fact that
  students often report the codon number as the nucleotide position, and how
  strict to be about the mechanistic proposal.
* **Caveat** — stated plainly whenever the mutation is invented: it is a
  structural heuristic, not an experimentally validated variant.

The template holds all prose; the script holds no user-facing sentences beyond
log messages. The rationale strings already in `kit.json` are reused verbatim
rather than paraphrased.

### Visualisation scripts

`teacher/show_mutation.pml` (PyMOL) and `teacher/show_mutation.cxc` (ChimeraX),
each fetching the entry, showing the ligand as sticks, highlighting and
labelling the mutated residue, drawing polar contacts between residue and
ligand, orienting the view on the site, and setting a clean background.
Residue numbers must be written in **author numbering**, because that is what
both programs use when they load a PDB entry; take them from the numbering map
rather than from any sequence position.

With `--render`, run PyMOL or ChimeraX if one is on `PATH` to produce a PNG.
Never a hard requirement: absence of the binary is a logged note, not an error.

### CLI

```
python scripts/07_teacher_notes.py <kit_dir> [--render] [--template FILE]
       [-o FILE] [--force] [--verbose]
```

## Independent test — `tests/test_07_teacher_notes.py`

No network, no PyMOL. Commit `tests/fixtures/kit_complete/kit.json` — a kit with
all blocks hand-written and mutually consistent — so this step runs without any
other script having been run.

* Rendering succeeds and the output contains the kit id, the PDB id, the
  organism, the gene, the ligand id, and both `c.` and `p.` notations.
* Every section heading required above is present.
* The answer key states the four answers in the task order.
* An invented mutation produces the caveat sentence; a literature mutation
  produces the citation/annotation sentence instead and no caveat.
* A rejected ligand from the fixture appears in the "how it was made" section
  with its reason; a discarded mutation candidate likewise.
* A strain mismatch in the fixture appears in the pitfalls section; a fixture
  without one does not mention it.
* No unrendered `{{` or `{%` survives in the output, and no `None` or `nan`
  reaches the page.
* The `.pml` and `.cxc` scripts contain the mutated residue's **author**
  number, the ligand's component id and chain, and no placeholder text.
* Removing one required block from the fixture produces an error naming that
  block and the script that writes it, not a traceback.
* `--render` without PyMOL or ChimeraX on `PATH` completes successfully and
  logs the omission.

## Definition of done

1. The notes are generated for at least two real kits and read end to end by a
   human; the structural image is actually rendered once in PyMOL or ChimeraX
   from the emitted script and shows the mutation at the ligand interface.
2. `python -m pytest tests/test_07_teacher_notes.py` passes.
3. `doc/07_teacher_notes.md` exists, documents the document structure, the
   template location and how to customise it, the author-numbering rule for
   the visualisation scripts, and the optional rendering; it is listed in
   `doc/index.md`.
4. The **Departures from the plan** section below is filled in.
5. The `Status` cell for step 7 in `.claude/plans/MASTER_PLAN.md` reads `done`.

## Departures from the plan

_To be filled in by the implementing session: deviations from this plan,
anything that could not be reproduced, anything that could not be implemented.
Write "none" if there were none._
