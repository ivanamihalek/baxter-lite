# Validation of kit 5NJB

Checked 2026-11-29T11:02:18Z by `scripts/09_make_kit.py` 0.1.0; exercise code BX-B8CF1E.

**Verdict: PASS** — 11/11 checks passed.

Each line: `[x]` passed or `[ ]` failed, the check, and what was observed.

- [x] **blocks** (pass) — kit.json blocks the teacher notes and decks draw on are present and non-empty. Observed: present: ligand, mutation, protein, cds, snv
- [x] **reference_translation** (pass) — reference CDS still translates to the protein sequence (rechecked). Observed: 1446 nt translate under table 11 to 481 aa; UniProt P0AGG8 has 481 aa, codon offset 0; recorded flag True: identical
- [x] **nucleotide_change** (pass) — student sequence differs from the reference CDS at exactly the recorded position. Observed: 1 difference(s): c.1354G>C; recorded c.1354G>C
- [x] **protein_change** (pass) — its translation differs at exactly the intended residue, to the intended amino acid. Observed: 1 residue change(s): codon 452 G>R; intended codon 452 G>R (p.Gly452Arg, UniProt P0AGG8)
- [x] **ligand_interface** (pass) — the mutated residue is on the recorded ligand interface (UniProt numbering). Observed: numbering: UniProt P0AGG8; mutated residue: codon 452 (changed by the student sequence) = UniProt 452 = author 452; interface: 184 (author 184), 256 (author 256), 259 (author 259), 262 (author 262), 263 (author 263), 267 (author 267), 392 (author 392), 393 (author 393), 394 (author 394), 395 (author 395), 451 (author 451), 452 (author 452), 453 (author 453), 454 (author 454), 455 (author 455), 463 (author 463), 465 (author 465)
- [x] **fasta_leak** (pass) — student FASTA header names no organism, gene, accession, PDB id or blacklisted resource. Observed: header '>BX-B8CF1E': none of 14 kit terms nor the blacklist
- [x] **deck_leak** (pass) — no deck names the organism, gene, an accession, the PDB id or a blacklisted resource. Observed: clean: exercise_en.pptx (practice), exercise_es.pptx (practice), exercise_hr.pptx (practice), exercise_ja.pptx (practice), exercise_zh.pptx (practice)
- [x] **teacher_document** (pass) — teacher notes exist and are non-empty. Observed: teacher/teacher_notes.md, 17519 bytes
- [x] **visualisation_scripts** (pass) — PyMOL and ChimeraX scripts exist and are non-empty. Observed: teacher/show_mutation.pml, 1184 bytes; teacher/show_mutation.cxc, 762 bytes
- [x] **decks** (pass) — every requested deck exists and is non-empty. Observed: exercise_en.pptx (6 slides), exercise_es.pptx (6 slides), exercise_hr.pptx (6 slides), exercise_ja.pptx (6 slides), exercise_zh.pptx (6 slides)
- [x] **visualisation_residues** (pass) — residues selected by the visualisation scripts exist in the structure, as named. Observed: teacher/show_mutation.pml mutated A:452 = GLY (expected GLY); teacher/show_mutation.pml ligand A:502 = BB2 (expected BB2); teacher/show_mutation.cxc mutated A:452 = GLY (expected GLY); teacher/show_mutation.cxc ligand A:502 = BB2 (expected BB2)
