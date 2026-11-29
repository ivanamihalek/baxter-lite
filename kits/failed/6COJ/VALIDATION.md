# Validation of kit 6COJ

Checked 2026-11-29T11:02:18Z by `scripts/09_make_kit.py` 0.1.0; exercise code BX-00043C.

**Verdict: FAIL** — 0/11 checks passed. Filed under `failed/`.

Each line: `[x]` passed or `[ ]` failed, the check, and what was observed.

- [ ] **blocks** (FAIL) — kit.json blocks the teacher notes and decks draw on are present and non-empty. Observed: 'protein' missing (run scripts/04_protein_sequence.py); 'cds' missing (run scripts/05_fetch_cds.py); 'snv' missing (run scripts/06_make_snv.py)
- [ ] **reference_translation** (FAIL) — reference CDS still translates to the protein sequence (rechecked). Observed: kit.json has no 'cds' block (written by scripts/05_fetch_cds.py)
- [ ] **nucleotide_change** (FAIL) — student sequence differs from the reference CDS at exactly the recorded position. Observed: kit.json has no 'snv' block (written by scripts/06_make_snv.py)
- [ ] **protein_change** (FAIL) — its translation differs at exactly the intended residue, to the intended amino acid. Observed: kit.json has no 'snv' block (written by scripts/06_make_snv.py)
- [ ] **ligand_interface** (FAIL) — the mutated residue is on the recorded ligand interface (UniProt numbering). Observed: kit.json has no 'protein' block (written by scripts/04_protein_sequence.py)
- [ ] **fasta_leak** (FAIL) — student FASTA header names no organism, gene, accession, PDB id or blacklisted resource. Observed: no file kits/6COJ/student/sequence.fasta
- [ ] **deck_leak** (FAIL) — no deck names the organism, gene, an accession, the PDB id or a blacklisted resource. Observed: no exercise_<lang>.pptx deck in kits/6COJ/student
- [ ] **teacher_document** (FAIL) — teacher notes exist and are non-empty. Observed: teacher/teacher_notes.md is missing (run scripts/07_teacher_notes.py)
- [ ] **visualisation_scripts** (FAIL) — PyMOL and ChimeraX scripts exist and are non-empty. Observed: teacher/show_mutation.pml is missing; teacher/show_mutation.cxc is missing (run scripts/07_teacher_notes.py)
- [ ] **decks** (FAIL) — every requested deck exists and is non-empty. Observed: no exercise_<lang>.pptx deck in kits/6COJ/student (run scripts/08_student_slides.py)
- [ ] **visualisation_residues** (FAIL) — residues selected by the visualisation scripts exist in the structure, as named. Observed: kit.json has no 'snv' block (written by scripts/06_make_snv.py)
