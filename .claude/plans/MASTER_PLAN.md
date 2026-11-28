# Baxter-lite — master plan

Baxter-lite generates **exercise kits** for beginner exercises in bacterial
bioinformatics. One kit = a bacterial protein structure with a bound ligand +
a coding DNA sequence (CDS) carrying a single nucleotide substitution that
changes one residue at the ligand interface, presented as conferring increased
virulence, pathogenicity or drug resistance (VPR). See @README.md for the
product description and the student's four tasks.

Development is split into independently implementable steps. Each step has its
own plan file in this directory, named `step_NN_<slug>.md`; read only the file
for the step you are implementing. Each step produces **one self-standing
script**, **one documentation page** under `doc/`, and **its own test(s)**
under `tests/`.

## Implementation steps

| #  | Goal                                        | Script                        | Status |
|----|---------------------------------------------|-------------------------------|--------|
| 0  | Project scaffolding, `kit.json` schema      | `scripts/00_init.py`          | done   |
| 1  | Find candidate PDB entries                  | `scripts/01_find_candidates.py` | done |
| 2  | Pick the relevant ligand, map the interface | `scripts/02_pick_ligand.py`   | todo   |
| 3  | Choose residue + maximally damaging replacement | `scripts/03_design_mutation.py` | todo |
| 4  | Protein sequence and residue numbering map  | `scripts/04_protein_sequence.py` | todo |
| 5  | Fetch and validate the reference CDS        | `scripts/05_fetch_cds.py`     | todo   |
| 6  | Design the single-nucleotide substitution   | `scripts/06_make_snv.py`      | todo   |
| 7  | Teacher notes and visualisation scripts     | `scripts/07_teacher_notes.py` | todo   |
| 8  | Localised student slide deck                | `scripts/08_student_slides.py` | todo  |
| 9  | Build a whole kit and validate it           | `scripts/09_make_kit.py`      | todo   |

Steps 1–8 can be implemented in any order once step 0 exists, because each one
reads its input from a committed test fixture as well as from a real kit
directory. Step 9 is most useful last, but can be written against fixtures too.

## Conventions shared by all steps

* **Kit directory.** Everything about one exercise lives in `kits/<KIT_ID>/`,
  where `KIT_ID` is the PDB ID in upper case, optionally suffixed `-b`, `-c`, …
  for kit variants built from the same entry.
* **State file.** `kits/<KIT_ID>/kit.json` is the single source of truth. A
  step reads the blocks it needs, writes exactly one top-level block of its
  own, and appends one `provenance` record. A step fails loudly, with a message
  naming the missing block and the script that writes it, if a prerequisite is
  absent.
* **CLI.** Every script runs alone: `python scripts/NN_name.py <kit_dir>
  [options]`, with `--force` to recompute an existing block, `--verbose`, and
  `--dry-run` where it makes sense. Plain `argparse`; no CLI framework.
* **Shared code.** The `baxterlite/` package holds what more than one step
  needs. Code moves there only once a second step actually needs it.
* **Caching.** Network responses are cached under `.cache/` so that a kit can
  be rebuilt offline and reproducibly.
* **Documentation.** One page per step under `doc/`, named `doc/NN_<slug>.md`,
  written for the teacher-maintainer: what the script does, its CLI, the
  `kit.json` block it writes, the heuristics and their rationale, known
  limitations. Each page adds its own one-line entry to `doc/index.md`.
* **Tests.** `pytest`, all tests under `tests/`, named `test_NN_<slug>.py`.
  Tests that touch the network are marked `@pytest.mark.network` and are
  excluded by default; everything else runs on small committed fixtures in
  `tests/fixtures/`. A step's test suite must pass without any other step
  having been run.
* **Style.** Follow @.claude/CLAUDE.md: arguments on one line where they fit in
  120 columns, hanging indent otherwise, message strings and argument
  dictionaries defined before the call, f-strings only, `typing` hints.

## Completion protocol for every step

A step is finished only when all of the following hold:

1. Its script runs standalone against the fixture kit and against at least one
   real PDB entry (where network access applies).
2. `python -m pytest tests/test_NN_<slug>.py` passes.
3. Its documentation page exists under `doc/` and is listed in `doc/index.md`.
4. Its own plan file has a filled-in **Departures from the plan** section,
   recording deviations from the plan as written, anything that could not be
   reproduced, and anything that could not be implemented — explicitly "none"
   if there were none.
5. The `Status` cell for that step in the table above has been changed from
   `todo` to `done`.

Items 4 and 5 are the last thing the implementing session does, after the tests
pass.

## Later, if it proves useful

* Distractor variants: a second kit from the same entry with a synonymous
  change, or a mutation on the surface away from the interface.
* Difficulty tiers, driven by entity length, how well known the organism is,
  and how obvious the interface is.
* A LaTeX/Markdown handout as an alternative to the PPTX.
* A curated `data/known_vpr.yaml` of published resistance and virulence
  mutations, grown by hand as kits get reviewed.
