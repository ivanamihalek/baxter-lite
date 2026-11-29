# Validation of kit 3ZCB

Checked 2026-11-29T11:02:17Z by `scripts/09_make_kit.py` 0.1.0; exercise code BX-10E4DD.

**Verdict: PASS** — 11/11 checks passed.

Each line: `[x]` passed or `[ ]` failed, the check, and what was observed.

- [x] **blocks** (pass) — kit.json blocks the teacher notes and decks draw on are present and non-empty. Observed: present: ligand, mutation, protein, cds, snv
- [x] **reference_translation** (pass) — reference CDS still translates to the protein sequence (rechecked). Observed: 1437 nt translate under table 11 to 478 aa; UniProt E6Z0R3 has 478 aa, codon offset 0; recorded flag True: identical
- [x] **nucleotide_change** (pass) — student sequence differs from the reference CDS at exactly the recorded position. Observed: 1 difference(s): c.440G>C; recorded c.440G>C
- [x] **protein_change** (pass) — its translation differs at exactly the intended residue, to the intended amino acid. Observed: 1 residue change(s): codon 147 R>P; intended codon 147 R>P (p.Arg147Pro, UniProt E6Z0R3)
- [x] **ligand_interface** (pass) — the mutated residue is on the recorded ligand interface (UniProt numbering). Observed: numbering: UniProt E6Z0R3; mutated residue: codon 147 (changed by the student sequence) = UniProt 147 = author 147; interface: 88 (author 88), 90 (author 90), 133 (author 133), 136 (author 136), 140 (author 140), 141 (author 141), 142 (author 142), 143 (author 143), 144 (author 144), 147 (author 147), 171 (author 171), 172 (author 172), 175 (author 175), 176 (author 176), 179 (author 179)
- [x] **fasta_leak** (pass) — student FASTA header names no organism, gene, accession, PDB id or blacklisted resource. Observed: header '>BX-10E4DD': none of 16 kit terms nor the blacklist
- [x] **deck_leak** (pass) — no deck names the organism, gene, an accession, the PDB id or a blacklisted resource. Observed: clean: exercise_en.pptx (practice), exercise_es.pptx (practice), exercise_hr.pptx (practice), exercise_ja.pptx (practice), exercise_zh.pptx (practice)
- [x] **teacher_document** (pass) — teacher notes exist and are non-empty. Observed: teacher/teacher_notes.md, 17029 bytes
- [x] **visualisation_scripts** (pass) — PyMOL and ChimeraX scripts exist and are non-empty. Observed: teacher/show_mutation.pml, 1184 bytes; teacher/show_mutation.cxc, 762 bytes
- [x] **decks** (pass) — every requested deck exists and is non-empty. Observed: exercise_en.pptx (6 slides), exercise_es.pptx (6 slides), exercise_hr.pptx (6 slides), exercise_ja.pptx (6 slides), exercise_zh.pptx (6 slides)
- [x] **visualisation_residues** (pass) — residues selected by the visualisation scripts exist in the structure, as named. Observed: teacher/show_mutation.pml mutated A:147 = ARG (expected ARG); teacher/show_mutation.pml ligand A:300 = ATP (expected ATP); teacher/show_mutation.cxc mutated A:147 = ARG (expected ARG); teacher/show_mutation.cxc ligand A:300 = ATP (expected ATP)
