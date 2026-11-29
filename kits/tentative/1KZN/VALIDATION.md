# Validation of kit 1KZN

Checked 2026-11-29T11:02:15Z by `scripts/09_make_kit.py` 0.1.0; exercise code BX-B42A25.

**Verdict: TENTATIVE** — 11/11 checks passed, 1 warning(s). Filed under `tentative/`.

Each line: `[x]` passed or `[ ]` failed, the check, and what was observed.

- [x] **blocks** (pass) — kit.json blocks the teacher notes and decks draw on are present and non-empty. Observed: present: ligand, mutation, protein, cds, snv
- [x] **reference_translation** (pass) — reference CDS still translates to the protein sequence (rechecked). Observed: 2415 nt translate under table 11 to 804 aa; UniProt P0AES6 has 804 aa, codon offset 0; recorded flag True: identical
- [x] **nucleotide_change** (pass) — student sequence differs from the reference CDS at exactly the recorded position. Observed: 1 difference(s): c.229G>C; recorded c.229G>C
- [x] **protein_change** (pass) — its translation differs at exactly the intended residue, to the intended amino acid. Observed: 1 residue change(s): codon 77 G>R; intended codon 77 G>R (p.Gly77Arg, UniProt P0AES6)
- [x] **ligand_interface** (pass) — the mutated residue is on the recorded ligand interface (UniProt numbering). Observed: numbering: UniProt P0AES6; mutated residue: codon 77 (changed by the student sequence) = UniProt 77 = author 77; interface: 43 (author 43), 46 (author 46), 47 (author 47), 49 (author 49), 50 (author 50), 71 (author 71), 72 (author 72), 73 (author 73), 76 (author 76), 77 (author 77), 78 (author 78), 79 (author 79), 90 (author 86), 94 (author 90), 95 (author 91), 120 (author 120), 136 (author 136), 165 (author 165), 166 (author 166), 167 (author 167)
- [x] **fasta_leak** (pass) — student FASTA header names no organism, gene, accession, PDB id or blacklisted resource. Observed: header '>BX-B42A25': none of 14 kit terms nor the blacklist
- [x] **deck_leak** (pass) — no deck names the organism, gene, an accession, the PDB id or a blacklisted resource. Observed: clean: exercise_en.pptx (practice), exercise_es.pptx (practice), exercise_hr.pptx (practice), exercise_ja.pptx (practice), exercise_zh.pptx (practice)
- [x] **teacher_document** (pass) — teacher notes exist and are non-empty. Observed: teacher/teacher_notes.md, 16078 bytes
- [x] **visualisation_scripts** (pass) — PyMOL and ChimeraX scripts exist and are non-empty. Observed: teacher/show_mutation.pml, 1178 bytes; teacher/show_mutation.cxc, 756 bytes
- [x] **decks** (pass) — every requested deck exists and is non-empty. Observed: exercise_en.pptx (6 slides), exercise_es.pptx (6 slides), exercise_hr.pptx (6 slides), exercise_ja.pptx (6 slides), exercise_zh.pptx (6 slides)
- [x] **visualisation_residues** (pass) — residues selected by the visualisation scripts exist in the structure, as named. Observed: teacher/show_mutation.pml mutated A:77 = GLY (expected GLY); teacher/show_mutation.pml ligand A:1 = CBN (expected CBN); teacher/show_mutation.cxc mutated A:77 = GLY (expected GLY); teacher/show_mutation.cxc ligand A:1 = CBN (expected CBN)

## Warnings

A warning does not fail the kit, but makes it TENTATIVE: it needs a teacher's review before use.

- [!] **numbering** (WARNING) — expected: PDB author numbering matches the numbering of the reference protein (UniProt) sequence. Observed: chain A: the PDB author numbers differ from the positions in UniProt P0AES6 in 5 of 7 run(s) of the numbering map: author 82A = UniProt 83, author 82B = UniProt 84, author 82C = UniProt 85, author 82D = UniProt 86, author 83–96 = UniProt 87–100; mutated residue: author 77 = UniProt 77 = codon 77 (the same number in all three). Residue numbers taken from the structure (viewer, teacher notes, literature) and from the translated sequence will not agree; review the kit before use
