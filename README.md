# Baxter-lite

*A teacher's helper for creating beginner exercises in bacterial bioinformatics.*

Baxter-lite is a set of Python scripts that generate **exercise kits**. Each kit
is built around a bacterial protein structure with a bound ligand (a small
molecule or a protein partner) and a coding DNA sequence (CDS) for that protein
that carries a single nucleotide substitution. The substitution changes one
residue at the ligand interface. That change can be a real, published mutation
or one invented for the exercise. Either way, the exercise presents it as
conferring increased **v**irulence, **p**athogenicity or drug **r**esistance
(VPR).

---

## The student exercise

The student gets only a nucleotide sequence and a short slide deck. The slides
deliberately avoid naming any database, tool or website. The tasks are:

1. **Identify** the gene this CDS comes from and the bacterial species it
   belongs to.
2. **Describe** the role of the gene product in the bacterium.
3. **Locate the mutation.** Find where the CDS differs from the reference
   sequence and work out the resulting change at the protein level.
4. **Visualise and interpret.** Find a structure of the protein, make an image
   that shows where the mutation sits (at the ligand interface), and propose
   how it could increase virulence, pathogenicity or drug resistance.

## What a kit contains

```
kits/<KIT_ID>/
├── kit.json                  # machine-readable record of every pipeline step
├── VALIDATION.md             # checklist of the whole-kit validation (scripts/09_make_kit.py)
├── work/                     # downloaded / intermediate files (structure, sequences, ...)
├── teacher/
│   ├── teacher_notes.md      # how the kit was made + the full answer key
│   ├── show_mutation.pml     # PyMOL script reproducing the expected visualisation
│   └── show_mutation.cxc     # ChimeraX equivalent
└── student/
    ├── sequence.fasta        # the mutated CDS (header: the exercise code only, no hints)
    └── exercise_<lang>.pptx  # instructions slide deck, one slide per task
```

`scripts/09_make_kit.py` files each kit by its validation verdict: a kit that
passes stays in `kits/<KIT_ID>/`; one whose PDB residue numbering differs from
the reference protein (UniProt) sequence is TENTATIVE and moves to
`kits/tentative/<KIT_ID>/`; a failed kit moves to `kits/failed/<KIT_ID>/`.

* **Teacher notes** (English only) cover the selected PDB entry, the organism,
  gene and protein identifiers, the ligand and the reason it was judged
  biologically relevant, the interface residues, the selected residue and
  replacement with the reasoning behind the choice, the nucleotide change in
  `c.` notation and the protein change in `p.` notation, residue numbering in
  every coordinate system (PDB author, UniProt, CDS codon), and whether the
  mutation is taken from the literature or invented.
* **Student slides** come in 5 languages, selected with `--lang`:

  | code | language                       |
  |------|--------------------------------|
  | `en` | English                        |
  | `es` | Spanish                        |
  | `zh` | Mandarin Chinese (Simplified)  |
  | `ja` | Japanese                       |
  | `hr` | Croatian (standard)            |

## How it works: working backwards from the structure

The pipeline runs in reverse order compared to the student's path:

```
 PDB search ──► ligand & interface ──► mutation ranking ──► protein sequence
 (rcsb-api)        (gemmi)              (heuristics)        & residue mapping
                                                                   │
  student slides ◄── teacher notes ◄── single-nucleotide ◄── reference CDS
   (python-pptx)       (jinja2)          substitution        (ENA / NCBI)
```

1. **Candidate search.** Targeted queries through `rcsb-api` find bacterial
   protein–ligand complexes, with a preference for entries that already
   describe a VPR-related mutation.
2. **Ligand & interface.** The script picks out the biologically relevant
   ligand (not buffer, salt or cryoprotectant) and lists the protein residues
   in contact with it.
3. **Mutation ranking.** Each interface residue/replacement pair gets a
   heuristic "damage" score: steric clash, change in polarity, change in
   charge.
4. **Sequence & mapping.** The script extracts the protein sequence and maps
   the residue across PDB, UniProt and CDS numbering.
5. **Reference CDS.** The script fetches the natural CDS and checks that it
   translates to the expected protein.
6. **SNV design.** The script picks the best-ranked mutation that a single
   nucleotide substitution can actually produce, then writes the mutated CDS.
7. **Teacher notes**, then **student slides**, then a final **validation**
   pass.

Each step is a separate, self-contained script under `scripts/`. It reads what
it needs from the kit directory and records its results in `kit.json`, so you
can inspect or re-run any step on its own. `scripts/09_make_kit.py` runs the
whole chain.

## Installation

Requires Python ≥ 3.13.

```bash
python -m venv .venv && source .venv/bin/activate   # or: uv venv
pip install -e .                                    # or: uv sync
```

Main dependencies: `rcsb-api`, `gemmi`, `biopython`, `requests`,
`requests-cache`, `python-pptx`, `jinja2`, `pyyaml`.

NCBI E-utilities are used only as a fallback and require a contact address.
Set it before running:

```bash
export NCBI_EMAIL="you@example.org"
```

## Usage (target interface)

```bash
# Search for candidates and inspect the ranked list
python scripts/01_find_candidates.py --max 50 -o candidates.json

# Build a complete kit from one PDB entry, slides in Croatian
python scripts/09_make_kit.py --pdb 1ABC --lang hr

# Build kits for the top 10 candidates, slides in every language
python scripts/09_make_kit.py --from-candidates candidates.json --top 10 --lang all

# Re-run a single step, e.g. regenerate the slides in Japanese
python scripts/08_student_slides.py kits/1ABC --lang ja
```

## Development status

Development follows [.claude/plans/MASTER_PLAN.md](.claude/plans/MASTER_PLAN.md),
whose table shows which steps are done and which are pending. Each step has its
own plan file next to it, `.claude/plans/step_NN_<slug>.md`, holding that step's
context, its test plan, and — once implemented — its record of departures from
the plan.

Each step delivers one self-standing script under `scripts/`, one documentation
page under `doc/` (indexed in `doc/index.md`), and its own tests under `tests/`,
which run on committed fixtures so that any step can be tested on its own:

```bash
python -m pytest tests/                 # offline tests only
python -m pytest tests/ -m network      # the ones that hit RCSB / UniProt / ENA
```

## Caveats

* Invented mutations come from heuristics. They make structural sense but have
  **not** been tested experimentally. The teacher notes always say whether a
  mutation is from the literature or invented.
* Network access to RCSB, PDBe, UniProt and ENA/NCBI is required. Responses are
  cached locally so that re-runs can be reproduced.
