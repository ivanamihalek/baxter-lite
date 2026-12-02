# Step 8 — Localised student slide deck

`scripts/08_student_slides.py` writes the only document the student receives
besides the sequence: a seven-slide deck saying what to do with it, in one or more
of five languages. The students answer *in the deck*: they add their own slides
after each task slide, built from annotated screenshots rather than bullet
points. The deck must not name any database, tool or website, in any language.
This is enforced by a blacklist check on every deck the script writes. The
exceptions are the Task 4 statement and hint in practice mode, which name the
structure and a visualisation tool (see [Practice and exam mode](#practice-and-exam-mode)).

## Usage

```
python scripts/08_student_slides.py <kit_dir> [--lang en|es|zh|ja|hr|all ...]
       [--mode practice|exam] [--template FILE] [--font NAME] [-o DIR] [--check]
       [--force] [--verbose]
```

| option        | effect                                                                                     |
|---------------|--------------------------------------------------------------------------------------------|
| `--lang`      | repeatable; `all` means all five. Default `en`. An unknown code fails and lists the supported ones |
| `--mode`      | `practice` (default): Task 4 names the PDB id of the structure to use and a visualisation tool, and the task slides carry "Student:"/"Team work" subtitles; `exam`: the student finds a structure. Ignored by `--check`, which reads the mode from each deck |
| `--template`  | a `.pptx` whose theme and layouts to use; any slides it holds are dropped                  |
| `--font`      | one font for every language, instead of the per-language default (below)                  |
| `-o DIR`      | output directory, default `<kit_dir>/student`                                              |
| `--check`     | write nothing; check decks already on disk (the requested languages, or every `exercise_<lang>.pptx` present) |
| `--force`     | overwrite existing decks; without it an existing deck is left alone, so hand edits survive. An existing deck built in the other mode is an error (exit 1) |
| `--verbose`   | log every file written                                                                     |

Output: `student/exercise_<lang>.pptx` per language, in either mode under the
same name. On stdout the script prints the kit id together with its **exercise
code** (see below) and the mode.

Exit codes: `0` success; `1` a localisation file or template is broken, a deck
contains a forbidden term (when building, that deck is not written), or an
existing deck was built in the other mode and `--force` was not given; `2`
`kit.json` or the student sequence file is missing or unusable, or `--check`
found no deck.

## What the script reads

From `kit.json` it reads only `kit_id`, `pdb_id` (named in practice mode,
refused everywhere else) and `snv.student_fasta`, the path of the student
sequence file. If there is no `snv` block it uses `student/sequence.fasta`. No
other block is read, so no other block can leak into the deck. The sequence file
must exist, lie under `student/` and have a name that does not contain the PDB
id. It must hold one record of A, C, G, T or N (FASTA or plain). The deck refers
to it by its base name and shows the sequence itself on slide 2, without the
FASTA header.

The step writes no block of its own. It appends one `provenance` record, and
only when at least one deck was written. `--check` leaves `kit.json` untouched.

### The exercise code

The kit id *is* a PDB id (`1KZN`), and printing it would give away the
structure, the organism and the gene. In exam mode the title slide shows an opaque code
instead (a practice deck shows no code on its title slide; the code stays in its core properties), `BX-` followed by the first six hex digits of
`sha256("baxter-lite:<kit_id>")`, e.g. `BX-B42A25` for 1KZN (`kitstate.exercise_code`; since step 9
the student FASTA header carries the same code). It is stable, so
the teacher can always recompute it:

```bash
python -c "import hashlib; print('BX-' + hashlib.sha256(b'baxter-lite:1KZN').hexdigest()[:6].upper())"
```

## Slide structure

| # | slide        | content                                                                           |
|---|--------------|-----------------------------------------------------------------------------------|
| 1 | title        | exercise name, subtitle, exercise code (exam mode only), "you receive one nucleotide sequence, shown on the next slide …" |
| 2 | Instructions | how to answer (below), then the sequence itself                                    |
| 3 | Task 1       | identify the gene and the species                                                 |
| 4 | Task 2       | role of the gene product in the bacterium                                         |
| 5 | Task 3       | find the difference from the reference sequence and its consequence for the protein |
| 6 | Task 4       | find (exam) or use the named (practice) structure, image the change relative to the bound partner |
| 7 | Task 5       | propose how the change could affect virulence, pathogenicity or drug resistance, in either direction or not at all |

The instructions say:

* answer in this presentation, adding your own slides after each task slide;
* show rather than write: annotated screenshots (arrows, circles, short
  labels), not slides full of bullet points;
* on every answer slide, show where and how the answer was found (the resource,
  what went in, what came out);
* any search engine or AI assistant may be used to find suitable resources and
  to learn to use them, but an AI assistant is never a source: cite the resource
  in which you found the answer yourself.

Below the instructions, a text box named `Sequence` holds a label and the
sequence in unbroken monospaced lines (Noto Sans Mono, no spaces or numbers, so
that it copies cleanly). The line length is a multiple of 10, and the font is
the largest size, from 14 pt down to 6 pt, at which the whole sequence fits in
its box: 14 pt for 765 nt (3IOG), 8 pt for 2415 nt (1KZN).

Each task slide has a bold, unbulleted task statement, then two or three
bulleted guidance questions, then an unbulleted line saying what the student's
answer slides should show. Task-specific requirements live there: the `c.`/`p.`
notation of the change with an example (Task 3), and the image of the structure
with the changed residue and the bound partner marked (Task 4). The questions
ask what to find out, never which resource to use. Task 5 does not presume the
direction of the effect: the change may raise or lower virulence, pathogenicity
or resistance, or leave them unchanged.

Without `--template` the deck is 16:9, built on the python-pptx default
layouts, with the placeholders moved to fill the wider slide. Text boxes are set
to shrink text on overflow. Checked against the real font metrics, no slide in
any language needs it: the fullest boxes (the Spanish and Japanese
instructions) are at about 90%. With `--template` the template's slide size and
placeholder positions are kept, and on slide 2 the body placeholder is split:
the upper 55% for the instructions, the rest for the sequence box. The first layout with a centred title and a subtitle is used for slide 1.
The first layout with a title and a body or content placeholder is used for the
rest. A template with neither fails with exit code 1.

## Practice and exam mode

| mode                 | Task 4 statement                                             | the PDB id in the deck |
|----------------------|--------------------------------------------------------------|------------------------|
| `practice` (default) | `task4.statement_practice`: "Consider a structure with the PDB identifier 1KZN. …" | allowed, in that statement only |
| `exam`               | `task4.statement`: "Find a structure of the protein. …"      | forbidden              |

A practice deck is meant for team work, and differs in two more ways:

* each task slide has a subtitle line under its title: `practice.student`
  ("Student:") under Tasks 1-4, where the team member who does the task writes
  their name, and `practice.team` ("Team work") under Task 5, which the whole
  team works out together;
* Task 4 ends with `task4.hint_practice`, which points to Protein Imager
  (https://3dproteinimaging.com/protein-imager/) and a page of instructions for
  it.

Everything else is identical in both modes. Naming the structure also makes
Tasks 1 and 2 much easier, since the entry names the protein and the organism;
that is the point of a practice run.

The mode is written into the deck's core property `category` (`practice` or
`exam`). `--check` reads it from each deck, so it needs no `--mode`. A deck
without a recorded mode is checked as an exam deck. Since both modes write the
same file name, rebuilding a deck in the other mode needs `--force`; without it
the script stops with exit code 1, so a practice deck cannot linger where an
exam deck was asked for.

## The `i18n` file contract

* One file per language, `i18n/<lang>.yaml`. `en.yaml` is the reference.
* Keys are nested YAML, addressed in dotted form: `task3.title`,
  `task3.statement`, `task3.bullet1`, …, `task3.answer`, `instructions.bullet4`,
  `instructions.sequence_label`, `meta.language_name`. A task may also have
  `statement_practice`, used instead of `statement` in practice mode, and
  `hint_practice`, a line added at the end of the slide in practice mode; only
  `task4` has them. The `practice` section holds the subtitles of the task
  slides in practice mode (`practice.student`, `practice.team`).
  Bullets are numbered `bulletN` and shown in numeric order. Adding `bullet4` to
  a task in `en.yaml` adds a bullet to every language, and every language file
  then has to provide it.
* Every language file has exactly the reference key set. `load_strings` raises
  `I18nError` naming every missing and every extra key. A half-translated deck
  is never produced.
* Every value is a non-empty string.
* Placeholders `{code}` (the exercise code) and `{pdb}` (the PDB id, in `task4.statement_practice`) must appear in the
  same keys as in `en.yaml`. Unknown placeholders are rejected.
* No value in a non-English file may equal its English source. The test keeps an
  explicit `UNTRANSLATED` allow-list for intentional exceptions, currently
  empty.
* Sentences are short, because they are projected. The guidance is written as
  questions.

### Adding a language

1. Copy `i18n/en.yaml` to `i18n/<code>.yaml` and translate every value. Keep the
   keys and the placeholders.
2. Add a `Locale` to `LOCALES` in `scripts/08_student_slides.py`: the code, the
   language id written into the runs and core properties (e.g. `de-DE`), the
   default font, and whether the script is East Asian.
3. If the language has its own names for resources (transliterations,
   translated full names), add them to `data/forbidden_terms.yaml`.
4. Add the code to `LANGS` in `tests/test_08_student_slides.py`, then run the
   tests. The key-set, untranslated-string and blacklist tests then cover the
   new language.

## Fonts and language ids

| code | language id | default font        |
|------|-------------|---------------------|
| `en` | `en-GB`     | Noto Sans           |
| `es` | `es-ES`     | Noto Sans           |
| `zh` | `zh-CN`     | Noto Sans CJK SC    |
| `ja` | `ja-JP`     | Noto Sans CJK JP    |
| `hr` | `hr-HR`     | Noto Sans           |

Noto Sans covers Latin Extended-A in full, so Croatian č ć ž š đ (and Spanish
ñ, á, ¿) render. Every run gets the font in both the `a:latin` and the `a:ea`
slot, and its language id in `lang`. CJK runs also get `altLang="en-US"`, so
Latin fragments such as `c.100A>G` get a Latin proofing language.
`--font` replaces the font in both slots for every language, except in the
sequence box, which always uses Noto Sans Mono (its runs are marked `noProof`). The core property
`language` is set to the language id. The other core properties are
overwritten with neutral values: title = exercise name + code, subject =
subtitle, category = the mode, author = `Baxter-lite`, keywords and comments
empty. The python-pptx
template defaults never reach the deck.

If the machine that opens the deck lacks the font, the presentation program
substitutes one. For CJK that is usually fine. For Croatian, pick a substitute
that has the diacritics, e.g. `--font "DejaVu Sans"` or `--font Calibri`.

## The forbidden-term rule

The blacklist is in **`data/forbidden_terms.yaml`**. `terms` lists database,
tool and website names: BLAST and its variants, NCBI, GenBank, RefSeq, EMBL,
EBI, ENA, DDBJ, UniProt, Swiss-Prot, PDB, RCSB, PDBe, PDBj, AlphaFold, InterPro,
Pfam, KEGG, STRING, DrugBank, ExPASy, PyMOL, Chimera(X), Jmol, Mol*, Clustal,
MUSCLE, MAFFT, Jalview, EMBOSS, … It also holds their spelled-out names, the
bare domain names (`rcsb.org`, `ebi.ac.uk`, …) and known transliterations and
translations (ブラスト, 蛋白质数据银行, Banco de Datos de Proteínas, …).
`patterns` holds regular expressions for anything that looks like a web
address (`https?://`, `www.`, `name.org` / `.gov` / `.jp` / …).

* The check covers all text extracted from a deck: every text frame and table
  cell on every slide, including grouped shapes, the speaker notes, and the
  text core properties.
* Matching is case-insensitive. A term matches only where it is not attached to
  other Latin letters or digits, so `ENA` does not fire inside `žena`. CJK
  characters count as a boundary, so `用BLAST比对` is caught.
* The kit id and the PDB id are added to the blacklist for each kit.
* In a practice deck, the filled-in text of every key ending in `_practice`
  (`task4.statement_practice`, `task4.hint_practice`) is cut out before
  matching, so "PDB", the PDB id and the web addresses of the hint may stand
  there and nowhere else. If such a text is edited by hand, the exemption no
  longer applies and the check fires.
* The check runs on every deck before it is written, after a save and reload
  round trip, so it sees exactly what ends up in the file. A deck that fails is
  not written. `--check` runs the same check on decks already on disk, e.g.
  after hand edits.

Some blacklisted names are ordinary words: STRING, MUSCLE, CARD, Needle,
Chimera. The guidance text must avoid them as words too. If the check fires on
a harmless word, rephrase the text rather than shortening the list.

## Tests

`tests/test_08_student_slides.py`, offline, on the committed fixture
`tests/fixtures/kit_minimal_student/`: the step-0 `kit.json` of kit 1ABC and a
`student/sequence.fasta`. It covers:

* the seven slides in order, each with text; per task slide the statement, two or
  three bullets, the answer line and, in Task 4 of a practice deck, the hint;
* the instructions slide: the bullets, the label, and the sequence rejoining to
  the FASTA sequence, in the monospaced font, in lines of equal length; the
  font-size fit; a file that holds no nucleotide sequence;
* the blacklist on all five decks in both modes, and the practice exemption
  covering only the Task 4 statement and hint;
* the mode: the Task 4 statement and hint per mode, the "Student:"/"Team work"
  subtitles in practice decks only, the recorded mode, practice needing
  the PDB id, a deck of the other mode needing `--force`, and a deck without a
  recorded mode checked as exam;
* a seeded deck (BLAST on a slide, `rcsb.org` in the speaker notes) that has to
  fail the check;
* the term boundaries;
* no organism, genus, gene, protein, accession, strain, ligand or kit/PDB id in
  any exam deck, with the blocks of `kit_complete` merged into the fixture; in
  a practice deck, the PDB id once, in the Task 4 statement, and none of the
  rest;
* identical key sets, and a removed key, an added key or a dropped placeholder
  each raising an error;
* no untranslated strings;
* fonts and language ids for `zh`, `ja` and `hr`, and the `--font` override;
* the Croatian round trip of č ć ž š đ;
* the core-property language;
* `--lang all` writing five files and `--lang ja --lang hr` writing two;
* the unknown-code message;
* `--force`, `--template`, and provenance being the only change to `kit.json`.

## Kits built

1KZN, 3IOG and 4EV4: all five decks each, in practice mode, with `--check`
clean. Exercise codes: 1KZN `BX-B42A25`, 3IOG `BX-B4AF87`, 4EV4 `BX-12AEC1`.
For exam decks, rebuild with `--mode exam --force`.

## Translation review status

| lang | status                                                                               |
|------|--------------------------------------------------------------------------------------|
| `en` | reference text                                                                        |
| `es` | written to read as a Spanish teacher's text (tú form); **not yet checked by a native speaker** |
| `hr` | written in standard Croatian (formal plural *vi* form, ijekavian, *slijed* for sequence, *ostatak* for residue); **not yet checked by a native speaker** |
| `zh` | **needs review** by a native speaker; no check was available                        |
| `ja` | **needs review** by a native speaker; no check was available                        |

## Known limitations

* **The decks have not been opened in a presentation program.** There is no
  LibreOffice or PowerPoint on the development server. The decks open with
  python-pptx, and their text was measured against the Noto font metrics. How
  they actually look is still unchecked.
* **Long sequences get small type.** The sequence box fits 2415 nt at 8 pt; a
  CDS of about 4000 nt is down to the 6 pt floor, and beyond about 4800 nt the
  text overflows its box.
  The full sequence is still in the student file.
* The recorded mode is a plain core property. Anyone who edits it can make
  `--check` treat a deck as practice.
* The blacklist can only catch names someone has listed. A translation that
  names a resource in a new way gets through until the term is added.
