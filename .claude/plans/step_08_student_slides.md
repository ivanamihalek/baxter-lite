# Step 8 — Localised student slide deck

**Script:** `scripts/08_student_slides.py`
**Doc:** `doc/08_student_slides.md`
**Test:** `tests/test_08_student_slides.py`

## Read first

@README.md
@.claude/CLAUDE.md
@doc/kit_schema.md
@baxterlite/kitstate.py

## Context

A Baxter-lite exercise kit gives the student two things and nothing more: a
file holding a bacterial coding DNA sequence in which one nucleotide has been
changed, and a short slide deck telling them what to do with it. This step
makes the deck.

The four tasks, in order, are:

1. Identify the gene this sequence comes from and the bacterial species it
   belongs to.
2. Describe the role of the gene product in the bacterium.
3. Find where the sequence differs from the reference sequence and work out the
   resulting change at the protein level.
4. Find a structure of the protein, make an image showing where the change sits
   relative to the bound partner, and propose how it could increase virulence,
   pathogenicity or drug resistance.

The hard constraint: **no database, tool or website may be named anywhere in
the deck, in any language.** Finding out *which* resources to use is a large
part of what the exercise teaches; a deck that says "BLAST the sequence against
GenBank" has given away the lesson. This is not a matter of care at writing
time — it is enforced by a test with a name blacklist, run across every
localisation.

Decks are produced in five languages: English (`en`), Spanish (`es`), Mandarin
Chinese, simplified (`zh`), Japanese (`ja`), and standard Croatian (`hr`).

This step works on one kit directory. From `kit.json` it needs only `kit_id`
and the name of the student sequence file — deliberately nothing else, since
any further detail risks leaking into the deck.

## Input / output

* Input: `kit.json` (`kit_id`); the student sequence file under `student/`;
  localisation strings in `i18n/<lang>.yaml`.
* Output: `student/exercise_<lang>.pptx` per requested language.

This step writes no `kit.json` block of its own beyond a `provenance` record.

## What to implement

### Slides, built with `python-pptx`

1. **Title** — exercise name, kit id, and a line stating that the student
   receives one nucleotide sequence.
2. **Task 1** — identify the gene and the species.
3. **Task 2** — explain the role of the gene product in the bacterium.
4. **Task 3** — find the difference from the reference sequence and give the
   consequence at the protein level.
5. **Task 4** — find the structure, make an image showing where the change
   sits relative to the bound partner, and propose its effect on virulence,
   pathogenicity or drug resistance.
6. **What to hand in** — short written answers, the image, the position of the
   change, in the expected form.

Each task slide carries the task statement and two or three short bullets of
guidance phrased as questions to answer, never as instructions naming a
resource.

### Localisation

* One file per language, `i18n/<lang>.yaml`, with identical key sets; `en` is
  the reference. The loader fails if a language file is missing a key or has an
  extra one — a silently half-translated deck is worse than a crash.
* Keys are semantic (`task3.title`, `task3.bullet1`), not positional.
* Set the paragraph language id per locale and choose a font that covers the
  script: Noto Sans CJK as the fallback for `zh` and `ja`, a font with full
  Latin Extended-A coverage for Croatian diacritics (č, ć, ž, š, đ). `--font`
  overrides. Write the language into the deck's core properties too.
* The translations should read as a teacher would write them in that language,
  not as transliterated English; keep sentences short, since they are projected.

### Leak prevention

A blacklist in `data/forbidden_terms.yaml` — BLAST, NCBI, GenBank, EMBL, ENA,
UniProt, PDB, RCSB, PDBe, AlphaFold, PyMOL, ChimeraX, Jmol, ExPASy, Clustal,
MUSCLE, InterPro, KEGG, STRING, and the bare domain names — checked
case-insensitively against all text extracted from the generated deck, in every
language. The check belongs to the test suite and is also worth exposing as a
`--check` option that validates an existing deck.

### CLI

```
python scripts/08_student_slides.py <kit_dir> [--lang en|es|zh|ja|hr|all ...]
       [--template FILE] [--font NAME] [-o DIR] [--check] [--force] [--verbose]
```

`--lang` is repeatable; `all` writes all five.

## Independent test — `tests/test_08_student_slides.py`

No network. Commit `tests/fixtures/kit_minimal_student/` — a kit directory with
a step-0 `kit.json` and a student sequence file — so this step runs without any
other script having been run.

* A deck is produced for each of the five languages and opens with
  `pptx.Presentation`.
* Each deck has the six slides in the specified order, and every slide has
  non-empty text.
* The forbidden-term check passes for all five decks, and the test proves
  itself by also asserting that a deliberately seeded deck containing "BLAST"
  fails the same check.
* No deck contains the organism name, the gene name or any accession — assert
  against a fixture `kit.json` that does contain such fields in blocks the step
  is not supposed to read.
* The five `i18n` files have identical key sets; a copy with a key removed and
  a copy with a key added both raise.
* No string in any `i18n` file is left as its English source text in a
  non-English file (except intentional cases listed explicitly in the test).
* The `zh`, `ja` and `hr` decks carry the expected font and language id, and
  the `hr` deck round-trips `č ć ž š đ` unchanged.
* The deck's core properties record the language.
* `--lang all` writes exactly five files, and `--lang ja --lang hr` writes
  exactly two.
* An unknown language code fails with a message listing the supported codes.

## Definition of done

1. All five decks are produced for a real kit and opened in a presentation
   program; CJK and Croatian text render correctly, and a native-level check of
   the Spanish and Croatian wording is noted in the doc (flag the Chinese and
   Japanese text as needing review if none was available).
2. `python -m pytest tests/test_08_student_slides.py` passes.
3. `doc/08_student_slides.md` exists, documents the slide structure, the
   `i18n` file contract, how to add a language, the font handling, and the
   forbidden-term rule with the blacklist location; it is listed in
   `doc/index.md`.
4. The **Departures from the plan** section below is filled in.
5. The `Status` cell for step 8 in `.claude/plans/MASTER_PLAN.md` reads `done`.

## Departures from the plan

* **The title slide shows an exercise code, not the kit id.** The kit id is a
  PDB id. Printing it would give away the structure, and with it tasks 1, 2
  and 4. That conflicts with the leak rule ("no accession in any deck"). The
  slide shows `BX-` + six hex digits of `sha256("baxter-lite:<kit_id>")`
  instead. The code is stable, is printed on stdout next to the kit id, and the
  doc shows how to recompute it. The kit id and the PDB id are also added to the
  blacklist for each kit.
* **The FASTA header still leaks the kit id.** This is outside this step. Step 6
  writes `>1KZN` as the student file's header, and its doc already lists this
  as a known limitation. Fixing it belongs in step 6: the header could carry
  the exercise code instead.
* **`snv.student_fasta` is the one field read outside the reserved keys.** It
  defaults to `student/sequence.fasta` when there is no `snv` block (the step-0
  fixture). The file must lie under `student/`, and its name must not contain
  the PDB id.
* **The blacklist is wider than listed in the plan.** It also covers RefSeq,
  DDBJ, Swiss-Prot/TrEMBL, Pfam, DrugBank, PubMed, Chimera, Mol*, MAFFT,
  Jalview, EMBOSS, spelled-out names, transliterations (ブラスト, 蛋白质数据银行,
  …), and URL-shaped text via regular expressions (`patterns`). Terms match on
  Latin-letter boundaries, so `ENA` does not fire inside `žena` but does inside
  `用ENA`.
* **The check also runs while building.** Each deck is saved to memory,
  reopened, and checked before it is written. A failing deck is never written,
  and the exit code is 1.
* **The default deck is 16:9**, built on the python-pptx default layouts with
  the placeholders moved to fit. A `--template` keeps its own geometry. Its
  existing slides are dropped, and its layouts are picked by placeholder type,
  not by index.
* **`--lang` defaults to `en`** when building. With `--check` it defaults to
  every deck present.
* **`--force` guards the deck files**, since the step writes no block (as in
  step 7). Provenance is appended only when a deck was written.
* **Definition of done, item 1: not fully met.**
  * There is no LibreOffice or PowerPoint on the development server, so the
    decks have not been opened in a presentation program. As a substitute, all
    15 decks (1KZN, 3IOG, 4EV4 × five languages) open with python-pptx and pass
    `--check`. Every placeholder's text was measured against the Noto Sans /
    Noto Sans CJK metrics: nothing overflows. After the revision below, the
    fullest box (the Spanish and Japanese instructions) is at about 90%.
  * No native-speaker check was available for any language. The `es` and `hr`
    texts were written with care for idiom (tú form for Spanish, formal *vi*
    for Croatian). `zh` and `ja` are flagged as needing review. The status
    table is in the doc.
* **Additions:**
  * a placeholder-consistency check in the loader (`{code}`/`{file}` must sit
    in the same keys as in `en.yaml`);
  * tests for term boundaries, `--check` on a deck seeded in its speaker notes,
    `--font`, `--template`, `--force`, a sequence file named after the entry,
    and provenance being the only change to `kit.json`.
* **Revision of 2026-11-29, at the teacher's request** (replaces the slide list
  under "What to implement"):
  * The slide order is title, **Instructions**, Tasks 1–4. "What to hand in" is
    gone. The students hand in nothing separately: they answer in the deck
    itself, adding their own slides after each task slide.
  * The instructions slide shows the CDS itself, below the instructions, in a
    monospaced box sized to fit (14 pt down to 6 pt). The FASTA header is not
    shown.
  * The instructions discourage bullet points and ask for annotated
    screenshots, and for every answer to show where and how it was found.
  * AI use: search engines and AI assistants may be used to find resources and
    learn to use them, but an AI assistant may not be cited as the source of an
    answer.
  * Task-specific requirements moved to the task slides, as a new `taskN.answer`
    line ("On your slides: …"): the `c.`/`p.` notation for Task 3, the marked
    structure image for Task 4.
  * **`--mode practice|exam`, default `practice`.** In practice mode Task 4
    reads "Consider a structure with the PDB identifier <id>. …"
    (`task4.statement_practice`). This contradicts the original rule that no
    deck names a database: in practice mode that one statement is exempt from
    the blacklist and nothing else is. The mode is recorded in the core property
    `category`; `--check` reads it from there, and rebuilding a deck in the
    other mode needs `--force`.
  * `kit.json` reads gain nothing new; `pdb_id` was already read, for the
    blacklist.
