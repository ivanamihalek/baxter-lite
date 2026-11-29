# Validation of kit 2A5D

Checked 2026-11-29T11:02:16Z by `scripts/09_make_kit.py` 0.1.0; exercise code BX-81BE37.

**Verdict: TENTATIVE** — 11/11 checks passed, 1 warning(s). Filed under `tentative/`.

Each line: `[x]` passed or `[ ]` failed, the check, and what was observed.

- [x] **blocks** (pass) — kit.json blocks the teacher notes and decks draw on are present and non-empty. Observed: present: ligand, mutation, protein, cds, snv
- [x] **reference_translation** (pass) — reference CDS still translates to the protein sequence (rechecked). Observed: 777 nt translate under table 11 to 258 aa; UniProt P01555 has 258 aa, codon offset 0; recorded flag True: identical
- [x] **nucleotide_change** (pass) — student sequence differs from the reference CDS at exactly the recorded position. Observed: 1 difference(s): c.326C>A; recorded c.326C>A
- [x] **protein_change** (pass) — its translation differs at exactly the intended residue, to the intended amino acid. Observed: 1 residue change(s): codon 109 A>E; intended codon 109 A>E (p.Ala109Glu, UniProt P01555)
- [x] **ligand_interface** (pass) — the mutated residue is on the recorded ligand interface (UniProt numbering). Observed: numbering: UniProt P01555; mutated residue: codon 109 (changed by the student sequence) = UniProt 109 = author 91; interface: 19 (author 1), 108 (author 90), 109 (author 91), 168 (author 150), 171 (author 153), 172 (author 154)
- [x] **fasta_leak** (pass) — student FASTA header names no organism, gene, accession, PDB id or blacklisted resource. Observed: header '>BX-81BE37': none of 14 kit terms nor the blacklist
- [x] **deck_leak** (pass) — no deck names the organism, gene, an accession, the PDB id or a blacklisted resource. Observed: clean: exercise_en.pptx (practice), exercise_es.pptx (practice), exercise_hr.pptx (practice), exercise_ja.pptx (practice), exercise_zh.pptx (practice)
- [x] **teacher_document** (pass) — teacher notes exist and are non-empty. Observed: teacher/teacher_notes.md, 23588 bytes
- [x] **visualisation_scripts** (pass) — PyMOL and ChimeraX scripts exist and are non-empty. Observed: teacher/show_mutation.pml, 1179 bytes; teacher/show_mutation.cxc, 757 bytes
- [x] **decks** (pass) — every requested deck exists and is non-empty. Observed: exercise_en.pptx (6 slides), exercise_es.pptx (6 slides), exercise_hr.pptx (6 slides), exercise_ja.pptx (6 slides), exercise_zh.pptx (6 slides)
- [x] **visualisation_residues** (pass) — residues selected by the visualisation scripts exist in the structure, as named. Observed: teacher/show_mutation.pml mutated B:91 = ALA (expected ALA); teacher/show_mutation.pml ligand B:326 = NA (expected NA); teacher/show_mutation.cxc mutated B:91 = ALA (expected ALA); teacher/show_mutation.cxc ligand B:326 = NA (expected NA)

## Warnings

A warning does not fail the kit, but makes it TENTATIVE: it needs a teacher's review before use.

- [!] **numbering** (WARNING) — expected: PDB author numbering matches the numbering of the reference protein (UniProt) sequence. Observed: chain B: the PDB author numbers differ from the positions in UniProt P01555 in 1 of 1 run(s) of the numbering map: author 1–192 = UniProt 19–210; mutated residue: author 91 = UniProt 109 = codon 109. Residue numbers taken from the structure (viewer, teacher notes, literature) and from the translated sequence will not agree; review the kit before use
