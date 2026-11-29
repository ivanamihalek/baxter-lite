# Step 7 — Teacher notes and visualisation scripts: `scripts/07_teacher_notes.py`

`scripts/07_teacher_notes.py` writes the teacher half of a kit: one English
markdown document that says how the kit was made and what the right answers
are, and two ready-to-run scripts that reproduce the structural image the
student is expected to arrive at.

The script invents nothing. Everything it prints comes out of `kit.json`, and
all the prose lives in the jinja2 templates under `templates/`. The rationale
strings written by steps 2, 3, 5 and 6 are reused verbatim rather than
paraphrased, so the notes and the state file can never disagree.

Apart from one `provenance` record, this step writes no block of its own.

## Usage

```
python scripts/07_teacher_notes.py <kit_dir> [--render] [--template FILE] [-o FILE] [--force] [--verbose]
```

| option          | meaning                                                                                 |
|-----------------|------------------------------------------------------------------------------------------|
| `kit_dir`       | kit directory with a `kit.json` holding the `ligand`, `mutation`, `protein`, `cds` and `snv` blocks |
| `--render`      | also render `teacher/show_mutation.png` with PyMOL or ChimeraX, whichever is on `PATH`   |
| `--template`    | jinja2 template of the notes (default `templates/teacher_notes.md.j2`)                    |
| `-o`, `--output`| where to write the notes (default `<kit_dir>/teacher/teacher_notes.md`)                   |
| `--force`       | rewrite notes and scripts that already exist                                              |
| `--verbose`     | log every file written                                                                    |

Without `--force` a kit whose notes already exist is left untouched (the script
says so and exits with 0), so hand edits to a reviewed document survive a
re-run of the pipeline.

Outputs:

* `teacher/teacher_notes.md` — the document described below;
* `teacher/show_mutation.pml` — PyMOL script;
* `teacher/show_mutation.cxc` — ChimeraX script;
* `teacher/show_mutation.png` — only with `--render`, and only if one of the
  two programs is on `PATH`.

Exit codes:

* `0`: success, or the notes are already there.
* `1`: a template could not be rendered (missing file, syntax error, a value
  the context does not hold).
* `2`: missing or invalid `kit.json`, or a missing required block.
* `3`: the blocks of `kit.json` disagree with one another — see
  *Consistency checks* below.

```bash
python scripts/07_teacher_notes.py kits/4EV4 --render
# INFO: rendering kits/4EV4/teacher/show_mutation.png with pymol; the entry is fetched from the PDB
# 4EV4: c.512A>C p.Glu171Ala (Glu166Ala in author numbering, literature); wrote
#   kits/4EV4/teacher/teacher_notes.md, teacher/show_mutation.pml, teacher/show_mutation.cxc;
#   rendered teacher/show_mutation.png with pymol
```

## What the document contains

The notes are for the teacher only and say so in their first paragraph. They
have four parts.

**Summary** — a table of kit id, PDB entry, organism and strain, gene, protein
name and UniProt accession, ligand, the change in `c.` and `p.` notation (both
numberings), and literature versus invented.

**How this kit was made** — one section per pipeline stage, with the decisions
actually taken and, at the end of each, the option that changes them:

1. *Choice of the PDB entry* — the search pass, the score and its contributions,
   the title and keywords, any mutation the entry itself describes. A kit built
   by hand (`scripts/00_init.py --pdb`) has no `candidate` block; the section
   then says so instead of inventing a search record.
2. *Ligand* — the chosen ligand with its score contributions, and a table of
   every rejected ligand with the reason step 2 recorded.
3. *Interface residues* — the full contact table, with the mutated residue in
   bold.
4. *Mutation candidates* — the ranked list with score components, what step 6
   did with each (chosen, discarded as unreachable by one base change, or not
   needed), and the step-3 rationale of every candidate that was actually
   weighed.
5. *Protein sequence and residue numbering* — the UniProt entry, the alignment
   statistics and every conflict between structure and UniProt.
6. *Reference coding sequence* — the record, the route it was found by, the
   translation check, the strain comparison, and the other records considered.
7. *The single-nucleotide substitution* — the change, the restriction-site
   check, the verification, the skipped candidates and the discarded base
   changes of the same codon.
8. *Script runs* — the last run of each script, how many times it ran, and the
   options that were set, read off `provenance`.

**Answer key** — in the order the students receive the tasks: gene and species
(with what a sequence search should return and which homologues may appear
alongside); the role of the gene product; the position of the difference and
the protein change in both notations; and the structural interpretation — the
ligand, the contact the residue makes, what the replacement destroys, and the
VPR argument that follows.

**Pitfalls and grading hints** — the author/UniProt numbering offset for this
entry, the codon-number-for-nucleotide-position confusion, misleading
homologues, a strain difference between structure and reference sequence (only
when there is one), an entry that is itself the mutant, a structure/UniProt
conflict at the mutated site, and how strict to be about the mechanism.

The document closes with a **Caveat** whenever the mutation is invented, saying
plainly that it is a structural heuristic and not an experimentally validated
variant; a mutation taken from the literature gets a **Literature record**
section with the origin and reference instead, and no caveat.

### What the notes cannot say

`kit.json` holds no prose description of the protein's function and no list of
real homologues. Task 2 of the answer key therefore gives what the kit does
know — protein name, PDB keywords, the VPR themes the entry was selected for,
the title of the structure — and points the teacher at the *Function* section
of the UniProt entry, with the criteria a good answer should meet. Task 1
names the homologue *classes* to expect (other strains, related species, other
family members) and the other CDS records step 5 actually saw, not named
BLAST hits.

## Visualisation scripts

`teacher/show_mutation.pml` and `teacher/show_mutation.cxc` are stand-alone:
each fetches the entry itself, so neither needs anything from the kit
directory.

```bash
pymol kits/4EV4/teacher/show_mutation.pml
chimerax kits/4EV4/teacher/show_mutation.cxc
```

Both do the same six things: fetch the entry and drop the waters, show the
protein as a pale transparent cartoon, show the ligand as green sticks, show
the mutated residue as magenta sticks with a sphere on its Cα and a label
giving the substitution, draw the polar contacts between residue and ligand,
and orient the view on the two.

### The author-numbering rule

Residue and ligand numbers in both scripts are **PDB author numbers**, because
that is the numbering PyMOL and ChimeraX use when they load an entry. They are
read off the `mapping` of the `protein` block (step 4) — never off a sequence
position, and never off the `p.` notation, which is in UniProt numbering.

For 4EV4 the label is `Glu166Ala` and the selection is `resi 166`, while the
same change is `p.Glu171Ala` in the answer key: Ambler numbering makes the two
differ by five. A script written from the UniProt position would silently
colour the wrong residue. The script therefore cross-checks the number it
derives from the map against `snv.numbering.author_residue` and refuses to
write anything if the two disagree.

## Optional rendering

`--render` tries PyMOL first, then ChimeraX, taking the first one on `PATH`,
and gives it five minutes. Rendering is never a hard requirement: a missing
binary, a crash or a timeout is a logged note, the two scripts are written
regardless, and the exit code stays 0.

A system-wide PyMOL is a wrapper around the system Python, which cannot import
its `pymol` module when the virtual environment of this project is active. The
script therefore runs the renderer with the venv's `bin` directory removed from
`PATH` and `VIRTUAL_ENV`, `PYTHONHOME` and `PYTHONPATH` cleared.

Rendering fetches the entry from the PDB, so it needs network access even
though everything else in this step is offline.

## Customising the templates

All three templates live in `templates/`:

| file                       | renders                      |
|----------------------------|------------------------------|
| `teacher_notes.md.j2`      | `teacher/teacher_notes.md`   |
| `show_mutation.pml.j2`     | `teacher/show_mutation.pml`  |
| `show_mutation.cxc.j2`     | `teacher/show_mutation.cxc`  |

They are rendered with `trim_blocks`, `lstrip_blocks` and `StrictUndefined`, so
a misspelt variable is an error rather than a blank. Every value passes through
a `finalize` hook: `None` and `nan` print as an em dash, floats print with two
decimal places. A `percent` filter turns a fraction into `99.56%`.

An alternative notes template can be passed with `--template`; the two
visualisation templates are not configurable, since their output has to be
valid PyMOL and ChimeraX input.

The context the templates get is built by `build_context` in the script. The
top-level names are:

| name | holds |
|------|-------|
| `kit_id`, `pdb_id`, `generated_utc` | kit identity and the time of rendering |
| `organism`, `genus`, `gene`, `gene_names` | the species and gene, preferring the `protein` block over the `cds` block |
| `candidate` | the `candidate` block, or `None` for a hand-built kit |
| `ligand`, `chosen_ligand`, `ligand_site`, `rejected_ligands`, `drugbank`, `interface` | the `ligand` block, the chosen ligand as the viewers select it, and the contact table with `is_site` marking the mutated residue |
| `mutation`, `ranked`, `chosen`, `mapped` | the `mutation` block, one row per candidate with its status (`chosen`, `skipped`, `not_needed`), and the chosen entry |
| `is_literature`, `literature`, `entry_is_mutant` | where the mutation comes from, and whether the deposited entry already carries it |
| `protein`, `cds`, `other_cds`, `strain` | the sequence blocks, the CDS records not used, and the strain comparison |
| `snv`, `numbering`, `site`, `site_conflicts` | the substitution, its three numberings, and the mutated residue in every form the prose needs |
| `identity_to_reference`, `provenance`, `files` | the identity a student's search should report, the last run of each script, the output paths |

`site` is the one worth knowing: `site.author` (PDB author number, what the
viewers need), `site.uniprot`, `site.codon`, `site.wild` / `site.target`
(`Gly`, `Arg`), `site.wild_full` / `site.target_full` (`glycine`, `arginine`),
`site.label` (`Gly14Arg`) and `site.contact` (the interface row, or `None`).

Fields that a hand-written or older block may lack are read with
`block.get("field")` in the templates, so `StrictUndefined` keeps catching real
typos without the optional fields becoming required.

## Consistency checks

The script refuses to write anything (exit 3) when:

* the `snv` block names a candidate rank that the `mutation` block does not
  rank there, or the `protein` block does not map;
* the UniProt position of the substitution is outside the numbering map;
* the author number derived from the map differs from the one in the `snv`
  block;
* a numbering-map segment is not a plain run of author numbers, so a position
  inside it cannot be resolved.

Each message names the script to re-run with `--force`.

## Tests

```
python -m pytest tests/test_07_teacher_notes.py
```

All offline, no PyMOL. They run on the committed fixture
`tests/fixtures/kit_complete/` — a synthetic entry 9TST with all blocks
hand-written and mutually consistent, so this step can be tested without any
other script having been run. The fixture deliberately has a discarded top
candidate, a rejected ligand, a literature-free mutation and a strain mismatch.

The tests check that the notes carry the key facts and all required headings;
that the answer key states the four answers in task order; that an invented
mutation produces the caveat and a literature one the citation instead; that a
rejected ligand and a discarded candidate appear with their reasons; that a
strain mismatch shows up in the pitfalls and its absence does not; that no
template syntax, `None` or `nan` reaches any output file; that the `.pml` and
`.cxc` scripts use author numbering and the ligand's component id and chain;
that removing any required block gives an error naming the block and its
script; and that `--render` with an empty `PATH` still succeeds and logs the
omission.

## Verified kits (2026-11-29)

| kit  | change | numbering | origin | image |
|------|--------|-----------|--------|-------|
| 1KZN | `c.229G>C` `p.Gly77Arg` | author 77 = UniProt 77 | invented | rendered, Gly77 at the clorobiocin pocket |
| 3IOG | `c.521A>C` `p.His174Pro` | author 196, UniProt 174 (BBL) | invented | rendered, His196 hydrogen-bonded to the ligand |
| 4EV4 | `c.512A>C` `p.Glu171Ala` | author 166, UniProt 171 (Ambler) | literature | rendered, Ala166 at the meropenem site |

All three were rendered with PyMOL 3.1 from the emitted `.pml` script and read
end to end.

## Known limitations

* **No function text.** See *What the notes cannot say* above. Until a step
  fetches the UniProt *Function* annotation into `kit.json`, task 2 of the
  answer key is a checklist for the teacher rather than a model answer.
* **No real homologue list.** The notes name the classes of homologue to
  expect, not actual hits; a teacher who wants the real list has to run the
  search once.
* **The VPR argument is generic.** Two variants exist, one for a drug-like
  ligand and one for everything else, chosen by the DrugBank annotation and the
  entry's VPR themes. It frames the reasoning rather than asserting a
  mechanism — which is what the invented mutations can honestly support.
* **ChimeraX is untested.** The `.cxc` script was written against the
  documented command syntax but never run; no ChimeraX is installed on the
  development server. The PyMOL path is verified.
* **The rendered image is a default view.** `orient` and `zoom` on the site
  give a usable picture in all three verified kits, but no attempt is made to
  avoid an occluded site; a teacher who wants a publication-quality image
  should open the script and turn the view by hand.
