# Validation of kit 4EV4

Checked 2026-11-29T11:02:17Z by `scripts/09_make_kit.py` 0.1.0; exercise code BX-12AEC1.

**Verdict: TENTATIVE** — 11/11 checks passed, 1 warning(s). Filed under `tentative/`.

Each line: `[x]` passed or `[ ]` failed, the check, and what was observed.

- [x] **blocks** (pass) — kit.json blocks the teacher notes and decks draw on are present and non-empty. Observed: present: ligand, mutation, protein, cds, snv
- [x] **reference_translation** (pass) — reference CDS still translates to the protein sequence (rechecked). Observed: 930 nt translate under table 11 to 309 aa; UniProt Q6JP75 has 309 aa, codon offset 0; recorded flag True: identical
- [x] **nucleotide_change** (pass) — student sequence differs from the reference CDS at exactly the recorded position. Observed: 1 difference(s): c.512A>C; recorded c.512A>C
- [x] **protein_change** (pass) — its translation differs at exactly the intended residue, to the intended amino acid. Observed: 1 residue change(s): codon 171 E>A; intended codon 171 E>A (p.Glu171Ala, UniProt Q6JP75)
- [x] **ligand_interface** (pass) — the mutated residue is on the recorded ligand interface (UniProt numbering). Observed: numbering: UniProt Q6JP75; mutated residue: codon 171 (changed by the student sequence) = UniProt 171 = author 166; interface: 73 (author 69), 74 (author 70), 77 (author 73), 109 (author 105), 134 (author 130), 136 (author 132), 171 (author 166), 175 (author 170), 221 (author 216), 225 (author 220), 239 (author 234), 240 (author 235), 241 (author 236), 242 (author 237), 243 (author 238)
- [x] **fasta_leak** (pass) — student FASTA header names no organism, gene, accession, PDB id or blacklisted resource. Observed: header '>BX-12AEC1': none of 12 kit terms nor the blacklist
- [x] **deck_leak** (pass) — no deck names the organism, gene, an accession, the PDB id or a blacklisted resource. Observed: clean: exercise_en.pptx (practice), exercise_es.pptx (practice), exercise_hr.pptx (practice), exercise_ja.pptx (practice), exercise_zh.pptx (practice)
- [x] **teacher_document** (pass) — teacher notes exist and are non-empty. Observed: teacher/teacher_notes.md, 17677 bytes
- [x] **visualisation_scripts** (pass) — PyMOL and ChimeraX scripts exist and are non-empty. Observed: teacher/show_mutation.pml, 1184 bytes; teacher/show_mutation.cxc, 762 bytes
- [x] **decks** (pass) — every requested deck exists and is non-empty. Observed: exercise_en.pptx (6 slides), exercise_es.pptx (6 slides), exercise_hr.pptx (6 slides), exercise_ja.pptx (6 slides), exercise_zh.pptx (6 slides)
- [x] **visualisation_residues** (pass) — residues selected by the visualisation scripts exist in the structure, as named. Observed: teacher/show_mutation.pml mutated A:166 = ALA (expected ALA); teacher/show_mutation.pml ligand A:401 = MER (expected MER); teacher/show_mutation.cxc mutated A:166 = ALA (expected ALA); teacher/show_mutation.cxc ligand A:401 = MER (expected MER)

## Warnings

A warning does not fail the kit, but makes it TENTATIVE: it needs a teacher's review before use.

- [!] **numbering** (WARNING) — expected: PDB author numbering matches the numbering of the reference protein (UniProt) sequence. Observed: chain A: the PDB author numbers differ from the positions in UniProt Q6JP75 in 5 of 5 run(s) of the numbering map: author 22–57 = UniProt 27–62, author 59–140 = UniProt 63–144, author 140A = UniProt 145, author 141–252 = UniProt 146–257, author 254–305 = UniProt 258–309; mutated residue: author 166 = UniProt 171 = codon 171. Residue numbers taken from the structure (viewer, teacher notes, literature) and from the translated sequence will not agree; review the kit before use
