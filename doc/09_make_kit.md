# Step 9 — Build a whole kit and validate it: `scripts/09_make_kit.py`

`scripts/09_make_kit.py` does two things. It is the **driver**: it runs the
stage scripts of steps 0 and 2–8 in order, for one PDB entry or for every
entry of a candidate list. It is also the **gate**: after the build, a
validation pass checks that the kit *as a whole* is coherent, writes the
result to the kit's `VALIDATION.md`, and files the kit by its verdict:
`kits/<KIT_ID>/` (PASS), `kits/tentative/<warning>/<KIT_ID>/` (TENTATIVE) or
`kits/failed/<KIT_ID>/` (FAIL).

Each stage script checks its own work. Nothing else checks that the sequence
the student receives really differs from the reference at one base, that this
base really sits in the codon of the residue the teacher notes discuss, that
the residue really is at the ligand interface, and that nothing in the student
material gives the answer away. A kit that fails any of these looks completely
normal and wastes a classroom hour. Every check below therefore **fails the
kit**. Three warnings do not fail it but make it TENTATIVE: a PDB numbering
that differs from the reference protein sequence, a UniProt entry without a
Function annotation, and more than one copy of the target protein in the
structure (see *Warnings and filing by verdict*).

## Usage

```
python scripts/09_make_kit.py [--pdb ID | --from-candidates FILE [--top N]]
       [--lang en|es|zh|ja|hr|all ...] [--root kits] [--force] [--keep-going]
       [--validate-only] [--verbose]
```

| option              | meaning                                                                                       |
|---------------------|------------------------------------------------------------------------------------------------|
| `--pdb ID`          | build (or validate) the kit of one entry; the kit id is the PDB id (a variant id such as `1ABC-b` works too) |
| `--from-candidates FILE` | build one kit per record of a `candidates.json` from `scripts/01_find_candidates.py` (a list of records, each with at least `pdb_id`), in file order, one kit per PDB id |
| `--top N`           | with `--from-candidates`: only the first `N` records                                          |
| `--lang`            | deck language, repeatable, passed on to step 8 (`all` = all five). Default `en`. With `--validate-only` and no `--lang`, every deck present counts as requested |
| `--root`            | directory holding the kits (default `kits`)                                                    |
| `--force`           | re-run every stage with `--force` (see below)                                                  |
| `--keep-going`      | after a failed stage, still run the later stages of the same kit                               |
| `--validate-only`   | run no stage; only validate (and re-file) existing kits                                        |
| `--verbose`         | log every stage skipped and pass `--verbose` on to the stages                                  |

Examples:

```bash
# Build one kit, slides in Croatian
python scripts/09_make_kit.py --pdb 1KZN --lang hr

# Build kits for the top 8 candidates, slides in every language
python scripts/09_make_kit.py --from-candidates candidates.json --top 8 --lang all

# Re-check an existing kit after editing it by hand
python scripts/09_make_kit.py --pdb 4EV4 --validate-only
```

Outputs:

* the kit tree (see `README.md`), as written by the stages, in `kits/<KIT_ID>/`,
  `kits/tentative/<warning>/<KIT_ID>/` or `kits/failed/<KIT_ID>/` by its verdict;
* the UniProt Function and Caution texts, added to the kit's teacher notes;
* `VALIDATION.md` in the kit, one line per check and a line per warning (format below);
* one verdict line per kit on **stdout**, e.g.
  `5NJB: PASS, 12/12 checks passed`,
  `4EV4: TENTATIVE, 11/11 checks passed; warning: numbering_problem; filed under tentative/numbering_problem/` or
  `7LR9: FAIL, 0/12 checks passed; build stopped at scripts/05_fetch_cds.py (NCBI E-utilities require a contact address: …); filed under failed/`.
  Everything else (the stages' own logs and output) goes to stderr;
* `kits/index.md`, a table of every kit built or validated so far.

Exit codes: `0` when every kit passed validation (PASS or TENTATIVE), `1`
when at least one failed, `2` for a usage error (unreadable candidates file,
invalid PDB id).

## Orchestration

### Discovering the stages

The stages are the files `scripts/NN_<slug>.py`, found by their two-digit
prefix and run in numeric order. Two numbers are not stages: step 1 searches
the PDB and works on no kit (its output, `candidates.json`, is the *input* of
this script), and step 9 is this script. Today that gives 00, 02, 03, 04, 05,
06, 07, 08. A new numbered script is picked up without a code change.

A stage is run **in-process** through its `main(argv)` when it has one (all
current stages do), so a traceback points into the stage's own code. Its
stdout is redirected to stderr. A script without `main` is run as a subprocess
with the same interpreter. Any exception a stage raises (even an uncaught
`TypeError`) is caught and recorded as a failure of that stage, with its
message. With `--verbose` the full traceback is logged.

Command lines: step 0 gets `<KIT_ID> --root <root>`, every other stage the
kit directory `<root>/<KIT_ID>`; step 8 also gets one `--lang` per requested
language. `--force` and `--verbose` are passed on.

### Skipping what is done

Without `--force`, a stage whose output is already there is skipped:

| stage | counts as done when                                                      |
|-------|---------------------------------------------------------------------------|
| 00    | `kit.json` exists and loads                                               |
| 02–06 | its block (`ligand`, `mutation`, `protein`, `cds`, `snv`; read from the script's `BLOCK`) is in `kit.json` |
| 07    | `teacher/teacher_notes.md`, `show_mutation.pml` and `show_mutation.cxc` exist (step 7 writes no block) |
| 08    | a deck exists for every requested language (step 8 writes no block)       |
| other | its script has a provenance record in `kit.json`                         |

So asking for a new language on a finished kit runs step 8 and nothing else.
A rebuilt step does **not** invalidate the later ones: after re-running step 3
by hand, re-run the later steps by hand too, or use `--force`.

`--force` re-runs **every** stage with `--force`, step 0 included. Step 0 with
`--force` writes a fresh `kit.json`: the kit is rebuilt from scratch, the old
provenance records are gone, and options given to a stage by hand earlier
(e.g. `03_design_mutation.py --residue 77 --to TRP`) are not repeated. To redo
one stage only, run that stage's script with `--force` instead.

### The `candidate` block

With `--from-candidates`, the record of the entry in `candidates.json` is
stored in `kit.json` as the `candidate` block, right after step 0, with the
record's `url` as its `source`. Step 2 takes its target-entity hint from it,
step 3 the mutation the entry describes, and step 7 the account of how the
entry was found. An existing `candidate` block is kept unless `--force`. Kits
built with `--pdb` have no `candidate` block; the teacher notes then say the
entry was chosen by hand.

### Failures

When a stage fails (non-zero exit status or an exception), the kit's remaining
stages are not run, unless `--keep-going` is given. In that case they are run
anyway, and those that need the missing block fail with their own message. In
batch mode a failed kit never stops the run: the next candidate is built. The
validation pass runs for every kit, built or not. A failed build appears as the
first line of `VALIDATION.md` (`build`), in the verdict line on stdout (the
script and its message), and in the `problem` column of `kits/index.md`.

## The validation pass

The pass reads `kit.json` and the files of the kit, and computes everything
again from them rather than trusting what the blocks record: it re-translates
both sequences and looks residues up in the structure file. In the table, *the
recorded change* is `snv.cds_position`, `snv.ref_base` and `snv.alt_base`,
and *the intended residue* is the step-3 candidate named by
`snv.candidate_rank`.

| check | passes when | failing it means |
|-------|-------------|------------------|
| `build` (only when this run built the kit) | every stage that ran exited with 0 | the kit is incomplete; the line names the stage and its message |
| `blocks` | `ligand`, `mutation`, `protein`, `cds`, `snv` (the blocks steps 7 and 8 draw on) are present, and the fields the notes and decks use are not empty | the notes or decks were built from, or would now be built from, incomplete data; re-run the named script |
| `reference_translation` | the reference CDS (`cds.sequence`) translates under `cds.codon_table` to `protein.uniprot_sequence`, allowing for the recorded codon offset (one leading Met more or less), and `work/reference_cds.fasta` holds the same sequence. The recorded `translation_check.passed` flag is shown but not trusted | the reference is not the CDS of the protein: every other sequence check would compare against the wrong thing |
| `nucleotide_change` | the student sequence has the reference's length and differs from it at **exactly one** base, which is the recorded change | the student would find two changes, or none, or one the teacher notes do not describe. The observed value lists every difference in `c.` notation |
| `protein_change` | its translation differs from the reference translation at exactly one codon, the intended one (`snv.codon_number`), from the intended wild-type to the intended amino acid | the change is synonymous, hits another residue, or gives another amino acid than the notes say |
| `ligand_interface` | the mutated residue is in `ligand.interface` | the change is not where the exercise says it is: Task 4 ("show that it sits at the ligand interface") has no answer |
| `fasta_leak` | the header of the student FASTA file contains none of the kit's terms (below) or the blacklist, and the file holds one record | the header hands Tasks 1 and 2 to the student |
| `deck_leak` | no text of any deck on disk (slides, speaker notes, core properties) contains the kit's terms or the blacklist | the slides give the answer away or name a resource the student is meant to find |
| `teacher_document` | `teacher/teacher_notes.md` exists and is not empty | there is no answer key |
| `visualisation_scripts` | `teacher/show_mutation.pml` and `.cxc` exist and are not empty | the teacher cannot reproduce the expected image |
| `decks` | every requested deck `student/exercise_<lang>.pptx` exists, is not empty, opens as a slide deck and has slides | a class would get no instructions in its language |
| `visualisation_residues` | the mutated residue and the ligand that each script selects exist in the structure file (`ligand.structure_file`) at the chain and number written in the script, with the expected residue names (the structure's residue at the site from step 3, the ligand's component id) | the script highlights the wrong residue, or nothing at all |

A check that cannot even be carried out, because a block or file it needs is
missing, fails with the reason as its observed value. Checks never stop each
other: a kit missing its decks still gets its sequences checked.

### One numbering system: UniProt

The interface comparison is where a silent error is most likely. The interface
list of step 2 is in **PDB author numbering**, the change is a **CDS codon**,
and the two systems agree only by coincidence. 3IOG (BBL numbering, His196 =
UniProt His174) and 2A5D (author = UniProt − 18) are real kits where they do
not agree. The check therefore converts both sides into **UniProt numbering**
(of `protein.accession`), and never assumes the systems agree:

* the mutated codon is the one the student sequence actually changes (when it
  changes exactly one, otherwise the recorded `snv.codon_number`), converted
  to a UniProt position by subtracting the codon offset of step 5 (codon
  *n* is UniProt residue *n − offset*);
* each interface residue (author number plus insertion code) is converted to
  UniProt through the step-4 numbering map `protein.mapping`, the same map
  steps 6 and 7 use. Runs with insertion codes are single residues; runs not
  in UniProt (`"uniprot": null`, an expression tag) are skipped; an author
  number in no run is reported as unmapped.

The observed value shows both sides, e.g.
`numbering: UniProt Q9FIX0; mutated residue: codon 4 (changed by the student sequence) = UniProt 4 = author 14; interface: 3 (author 13), 4 (author 14), …`.
The visualisation check, by contrast, works in **author numbering**, because
that is what PyMOL and ChimeraX read from an mmCIF entry.

### What counts as a leak

The kit's terms, taken from its blocks:

* **organism**: `protein.organism`, `cds.organism` and the candidate's
  organism, each as written, without the parenthesised strain, as a binomial,
  abbreviated (`E. coli`), and the genus alone;
* **gene name**: `protein.gene_names`, `cds.gene`, the candidate's gene;
* **accession**: UniProt accession and entry name, the CDS protein id, the
  nucleotide accession (from `cds.accessions`, the location reduced to its
  sequence id), each with and without its version;
* the **PDB id** and the **kit id**;
* the **blacklist** of database, tool and website names
  `data/forbidden_terms.yaml` of step 8.

Matching is the step-8 rule: case-insensitive, and a term matches only where
it is not glued to other Latin letters or digits (so `fixA` is caught in
"El gen fixA", but `ENA` is not caught inside "žena").

**Practice decks** name the PDB id on purpose, in the Task 4 statement (step 8,
*Practice and exam mode*). The deck check reuses step 8's exemption: in a deck
whose core properties record practice mode, the text of that one statement is
taken out before matching. The PDB id anywhere else in the deck, or in an
exam deck, fails the kit.

The student **FASTA header** must not contain the PDB id either. Step 6
therefore writes the kit's exercise code (`>BX-B42A25`), not the kit id (see
`doc/06_make_snv.md`, *The neutral header*).

## Warnings and filing by verdict

### `numbering_problem`

After the checks, the pass compares the **PDB author numbering** of the chain
with the numbering of the **reference protein sequence** (UniProt
`protein.accession`), run by run through the step-4 numbering map
`protein.mapping`. When, in any run that is in UniProt, the author numbers are
not the UniProt positions (a shift, an insertion code such as `140A`, a family
numbering such as Ambler or BBL), the kit gets the warning `numbering_problem`. Runs
not in UniProt (expression tags, `"uniprot": null`) have no reference number
and are left out. The observed value lists the differing runs and, from
`snv.numbering`, the mutated residue in all three systems, e.g.
`… author 141–252 = UniProt 146–257, …; mutated residue: author 166 = UniProt 171 = codon 171`.

Such a kit can be perfectly consistent (the validation pass compares in one
numbering system), but the numbers a student reads in a viewer, in the
teacher notes or in the literature differ from the ones they count in the
translated sequence. The warning flags the kit even when the mutated residue
itself has the same number in both (1KZN: author 77 = UniProt 77, but
insertions 82A–82D further on), since the notes discuss other residues too.
A teacher should review it before use.

### `missing_function`

The pass looks up the comments of the UniProt entry `protein.accession`
(`https://rest.uniprot.org/uniprotkb/<ACC>.json?fields=cc_function,cc_caution`,
cached under `.cache/uniprot/function/<ACC>.json`). Its *Function* and
*Caution* texts, the ones the UniProt page shows in its Function section, are
written into `teacher/teacher_notes.md` as the section *UniProt function
annotation*, before *Answer key*, between the markers
`<!-- uniprot-function: … -->` and `<!-- /uniprot-function -->`; a re-run
replaces the section, and a re-run of step 7 drops it until this script runs
again. When the entry has no Function text, the kit gets the warning
`missing_function`: a student asked for the role of the gene product (Task 2)
finds no coherent description there. 1KLL is an example: its Function section
holds only the automatic caution *Lacks conserved residue(s) required for the
propagation of feature annotation*. A kit without a UniProt accession gets the
warning too. When UniProt cannot be reached, the warning is not given and the
log says so.

### `multiple_chains`

The pass reads the structure file and counts, in the first model, the chains
holding a copy of the target entity (the entity of
`ligand.target_entity.label_asym_id`). With more than one copy, the kit gets
the warning `multiple_chains`; the observed value also lists the copies that
the chosen ligand (any residue with its id) contacts within
`ligand.cutoff_angstrom`, e.g. for 4MUS `the structure holds 2 copies of the
target protein (chains A, B); ligand LY0 is bound to chain(s) A, B; the kit
uses chain A`. A newcomer opening the entry may not know which copy and which
ligand to look at. Only the deposited model counts, not the copies a
biological assembly or symmetry mates would add.

### Filing

The verdict is then:

| verdict | when | the kit is moved to |
|---------|------|---------------------|
| PASS | every check passed, no warning | stays in `kits/<KIT_ID>/` |
| TENTATIVE | every check passed, with a warning | `kits/tentative/<warning>/<KIT_ID>/`, `<warning>` the first of `numbering_problem`, `missing_function`, `multiple_chains` the kit has |
| FAIL | at least one check (or the build) failed | `kits/failed/<KIT_ID>/` |

The stage scripts always work on `kits/<KIT_ID>/`. Before it builds or
validates a kit, this script therefore moves a kit filed under `tentative/<warning>/`,
`failed/` (or, from earlier runs, directly under `tentative/`) back to `kits/<KIT_ID>/`, and files it again after the pass: fixing
a failed kit and re-running moves it out of `failed/`. Nothing is ever
deleted. If `kits/<KIT_ID>/` exists and an older copy is also filed, the older
copy is left where it is with a warning in the log; if the directory a kit
should go to already holds a copy, the kit stays in `kits/<KIT_ID>/` and the
error is logged. The paths inside a kit are relative to the kit directory, so
a moved kit stays usable. To run a single stage by hand on a filed kit, give
it the filed directory, or let this script move the kit back first.

## `VALIDATION.md`

```markdown
# Validation of kit 4EV4

Checked 2026-11-29T10:45:20Z by `scripts/09_make_kit.py` 0.1.0; exercise code BX-12AEC1.

**Verdict: FAIL** — 9/11 checks passed.

Each line: `[x]` passed or `[ ]` failed, the check, and what was observed.

- [x] **blocks** (pass) — kit.json blocks the teacher notes and decks draw on are present and non-empty. Observed: present: ligand, mutation, protein, cds, snv
- [x] **reference_translation** (pass) — … Observed: 930 nt translate under table 11 to 309 aa; …
- [ ] **nucleotide_change** (FAIL) — student sequence differs from the reference CDS at exactly the recorded position. Observed: 2 difference(s): c.100A>G, c.512A>C; recorded c.512A>C
- [ ] **protein_change** (FAIL) — its translation differs at exactly the intended residue, to the intended amino acid. Observed: 2 residue change(s): codon 34 T>A, codon 171 E>A; intended codon 171 E>A (p.Glu171Ala, UniProt Q6JP75)
- …
```

(This is the deliberately broken copy of 4EV4 described under *Kits built*.)
A TENTATIVE kit has, after the checklist, a warnings section:

```markdown
**Verdict: TENTATIVE** — 11/11 checks passed, 1 warning(s). Filed under `tentative/numbering_problem/`.
…
## Warnings

A warning does not fail the kit, but makes it TENTATIVE: it needs a teacher's review before use.

- [!] **numbering_problem** (WARNING) — expected: PDB author numbering matches the numbering of the reference protein (UniProt) sequence. Observed: chain A: the PDB author numbers differ from the positions in UniProt Q6JP75 in 5 of 5 run(s) of the numbering map: author 22–57 = UniProt 27–62, …; mutated residue: author 166 = UniProt 171 = codon 171. …
```

One line per check in the order of the table above, `[x]`/`[ ]` so that the
file renders as a checklist, the check's id, `pass` or `FAIL`, what was
checked, and the observed value: what the teacher needs to see *what* is
wrong. The `build` line comes first when the run built the kit, so a kit has
12 checks after a build and 11 after `--validate-only`. The file is rewritten
on every run.

## `kits/index.md`

```markdown
| kit | verdict | checks | change | ligand | organism | gene | decks | problem | validated (UTC) |
|---|---|---|---|---|---|---|---|---|---|
| [3ZCB](3ZCB/VALIDATION.md) | PASS | 11/11 | p.Arg147Pro | ATP | Bartonella schoenbuchensis (…) | vbhT | en es hr ja zh | — | 2026-11-29T11:02:17Z |
| [4EV4](tentative/numbering_problem/4EV4/VALIDATION.md) | TENTATIVE | 11/11 | p.Glu171Ala | MER | Serratia fonticola | BLASFC-1 | en es hr ja zh | warning numbering_problem: chain A: the PDB author numbers … | 2026-11-29T11:02:17Z |
| [7LR9](failed/7LR9/VALIDATION.md) | FAIL | 0/12 | — | 8YF | Klebsiella pneumoniae | KPC-2 | — | build: scripts/05_fetch_cds.py: NCBI E-utilities require … | 2026-11-29T10:44:58Z |
```

One row per kit, sorted by kit id, linking to the kit's `VALIDATION.md` where
the kit is filed. The `change` column is the protein change in UniProt
numbering, `decks` the languages on disk, `problem` the first failed check
with its observed value, or for a TENTATIVE kit the warning (shortened to 120
characters). A run replaces the rows of the kits it built or
validated and keeps all other rows, so re-running never duplicates a row. The
file is for the teacher: it names organisms and genes and must not be handed
out.

## Tests

`tests/test_09_make_kit.py`, offline, on the fixture `tests/fixtures/kit_valid/`.
The fixture is regenerated by `tests/fixtures/make_kit_valid.py`, which takes
the synthetic kit 9TST of `kit_complete` (fixturin of *Fixturella testensis*,
gene fixA; author numbering = UniProt + 10), adds a synthetic structure
`work/9TST.cif` (one CA per residue of chain A 11–29, ligand FXL 101) and
`work/reference_cds.fasta`, and runs the real steps 6, 7 and 8 on it (English
and Spanish decks). The student sequence carries `c.10G>A`, `p.Gly4Arg`
(Gly14Arg in author numbering) at the interface residue Gly14.

Every broken case is a copy with one edit, made inside the test: two
differences (both positions named), none, a synonymous one, one in the codon
of the non-interface Ser16, a reference CDS that no longer translates (with
the recorded flag left at `true`), a FASTA header carrying the organism or the
PDB id, a deck carrying the gene name, a blacklisted tool, or the PDB id
outside Task 4, a missing teacher document, a missing and an empty deck, a
missing block, a visualisation script selecting an absent residue or one with
the wrong name. The numbering tests check that the good kit passes through the
+10 map and that a map claiming author = UniProt makes the same kit fail,
plus insertion codes and runs not in UniProt. The orchestration tests replace
the stage runner (`invoke`) and check: nothing runs when every block is there,
everything runs with `--force`, only step 8 runs for a missing language, a
stage raising in batch mode is recorded and the next candidate is still built,
`--keep-going`, the `candidate` block, `--top` with duplicates, and that
`kits/index.md` gains one row per kit and never duplicates one. Because of its
+10 offset the good kit is TENTATIVE: the filing tests check the warning and
its section in `VALIDATION.md`, no warning for a matching map with a tag run, a
warning for an insertion code, that a failed kit goes to `failed/`, comes back
and moves to `tentative/` once fixed, that a PASS kit stays put, and that an
older filed copy is never overwritten. The UniProt lookup is replaced by a
stub: the tests check the `missing_function` warning and its directory, that
`numbering_problem` takes precedence, that the function section enters the
teacher notes once however often the pass runs, that an unreachable UniProt
gives no warning, that a second copy of the chain with its ligand gives the
`multiple_chains` warning, and that kits filed under a warning directory or
the old `tentative/` are moved back.

```bash
python -m pytest tests/test_09_make_kit.py
```

## Kits built (2026-11-29)

One command, `python scripts/09_make_kit.py --from-candidates candidates.json --top 8 --lang all`:

| kit | result |
|-----|--------|
| 4EV4 | already built, every stage skipped; PASS |
| 5NJB | built end to end, PASS: metalloprotease TldD of *E. coli*, `p.Gly452Arg` next to actinonin (BB2) |
| 6N6U | built end to end, PASS: β-lactamase OXA-23 of *A. baumannii*, `p.Gly218Arg` next to imipenem (ID1) |
| 2A5D | built end to end, PASS: cholera enterotoxin subunit A of *V. cholerae*, `p.Ala109Glu` (author Ala91) next to a protein-coordinated sodium ion (NA). Step 2 kept the ion under its metal rule and it outscored the protein partner (entity 1); the kit is consistent, but review the ligand choice before using it |
| 3ZCB | built end to end, PASS: adenylyltransferase VbhT of *B. schoenbuchensis*, `p.Arg147Pro` next to ATP |
| 5F83, 6COJ | step 4 refused: the structure carries an engineered substitution at the step-3 candidate (the entries are mutants) |
| 7LR9 | step 5 stopped: the CDS is only reachable through NCBI, and `NCBI_EMAIL` was not set |

The kits 1KZN, 3IOG and 4EV4 of the earlier steps pass with `--validate-only`,
after their student FASTA headers were rewritten with the exercise code (step 6
re-run with `--force`).

Re-validated with `--validate-only` after the numbering warning was added,
the kits are filed as: **PASS** 3ZCB, 5NJB, 6N6U (author = UniProt; the tags of
5NJB and 6N6U are not in UniProt); **TENTATIVE** 1KZN (insertions 82A–82D),
2A5D (author = UniProt − 18), 3IOG (BBL numbering), 4EV4 (Ambler numbering);
**FAILED** 5F83, 6COJ, 7LR9.

A deliberately broken copy of 4EV4 (`/tmp/broken/4EV4`, nt 100 of the student
sequence changed as well) fails `nucleotide_change` and `protein_change`, with
the `VALIDATION.md` shown above.

## Known limitations

* A stage re-run by hand does not mark the later stages stale; skipping is by
  presence, not by date. Use `--force`, or re-run the later stages.
* `--force` rebuilds from a fresh `kit.json` and forgets earlier hand-given
  stage options.
* Stage options other than `--lang`, `--force` and `--verbose` cannot be given
  through this script (e.g. step 5's `--cds`, step 3's `--residue`). Run that
  stage by hand first; the driver then skips it.
* The validation pass checks that the kit is consistent, not that its
  choices are good: it does not judge whether the ligand of step 2 is
  biologically relevant (2A5D passes with a sodium ion), or whether the
  mutation is plausible.
* The leak check knows the names in the blocks. A synonym the blocks do not
  hold (another gene symbol, a common name of the organism) is not caught.
* The numbering warning compares author numbers with UniProt positions only.
  A codon offset of step 5 (codon *n* = UniProt *n* − offset) is not warned
  about.
* `--validate-only` on a kit whose build failed rewrites `VALIDATION.md`
  without the `build` line, so the stage's message is replaced by the
  missing-block failures it caused.
* The command examples of the earlier steps' docs use `kits/<KIT_ID>`; for a
  filed kit the directory is `kits/tentative/<warning>/<KIT_ID>` or
  `kits/failed/<KIT_ID>`.
* Kit variants (`1ABC-b`) can be validated and built with `--pdb`, but
  `--from-candidates` always builds the unsuffixed kit of each entry.
