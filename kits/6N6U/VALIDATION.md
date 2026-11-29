# Validation of kit 6N6U

Checked 2026-11-29T11:02:18Z by `scripts/09_make_kit.py` 0.1.0; exercise code BX-1CE77E.

**Verdict: PASS** — 11/11 checks passed.

Each line: `[x]` passed or `[ ]` failed, the check, and what was observed.

- [x] **blocks** (pass) — kit.json blocks the teacher notes and decks draw on are present and non-empty. Observed: present: ligand, mutation, protein, cds, snv
- [x] **reference_translation** (pass) — reference CDS still translates to the protein sequence (rechecked). Observed: 822 nt translate under table 11 to 273 aa; UniProt Q9L4P2 has 273 aa, codon offset 0; recorded flag True: identical
- [x] **nucleotide_change** (pass) — student sequence differs from the reference CDS at exactly the recorded position. Observed: 1 difference(s): c.652G>C; recorded c.652G>C
- [x] **protein_change** (pass) — its translation differs at exactly the intended residue, to the intended amino acid. Observed: 1 residue change(s): codon 218 G>R; intended codon 218 G>R (p.Gly218Arg, UniProt Q9L4P2)
- [x] **ligand_interface** (pass) — the mutated residue is on the recorded ligand interface (UniProt numbering). Observed: numbering: UniProt Q9L4P2; mutated residue: codon 218 (changed by the student sequence) = UniProt 218 = author 218; interface: 78 (author 78), 79 (author 79), 82 (author 82), 126 (author 126), 166 (author 166), 217 (author 217), 218 (author 218), 219 (author 219), 221 (author 221), 256 (author 256), 259 (author 259)
- [x] **fasta_leak** (pass) — student FASTA header names no organism, gene, accession, PDB id or blacklisted resource. Observed: header '>BX-1CE77E': none of 13 kit terms nor the blacklist
- [x] **deck_leak** (pass) — no deck names the organism, gene, an accession, the PDB id or a blacklisted resource. Observed: clean: exercise_en.pptx (practice), exercise_es.pptx (practice), exercise_hr.pptx (practice), exercise_ja.pptx (practice), exercise_zh.pptx (practice)
- [x] **teacher_document** (pass) — teacher notes exist and are non-empty. Observed: teacher/teacher_notes.md, 22661 bytes
- [x] **visualisation_scripts** (pass) — PyMOL and ChimeraX scripts exist and are non-empty. Observed: teacher/show_mutation.pml, 1184 bytes; teacher/show_mutation.cxc, 762 bytes
- [x] **decks** (pass) — every requested deck exists and is non-empty. Observed: exercise_en.pptx (6 slides), exercise_es.pptx (6 slides), exercise_hr.pptx (6 slides), exercise_ja.pptx (6 slides), exercise_zh.pptx (6 slides)
- [x] **visualisation_residues** (pass) — residues selected by the visualisation scripts exist in the structure, as named. Observed: teacher/show_mutation.pml mutated A:218 = GLY (expected GLY); teacher/show_mutation.pml ligand A:301 = ID1 (expected ID1); teacher/show_mutation.cxc mutated A:218 = GLY (expected GLY); teacher/show_mutation.cxc ligand A:301 = ID1 (expected ID1)
