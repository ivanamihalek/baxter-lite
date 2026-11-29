# Validation of kit 3IOG

Checked 2026-11-29T11:02:16Z by `scripts/09_make_kit.py` 0.1.0; exercise code BX-B4AF87.

**Verdict: TENTATIVE** — 11/11 checks passed, 1 warning(s). Filed under `tentative/`.

Each line: `[x]` passed or `[ ]` failed, the check, and what was observed.

- [x] **blocks** (pass) — kit.json blocks the teacher notes and decks draw on are present and non-empty. Observed: present: ligand, mutation, protein, cds, snv
- [x] **reference_translation** (pass) — reference CDS still translates to the protein sequence (rechecked). Observed: 765 nt translate under table 11 to 254 aa; UniProt P26918 has 254 aa, codon offset 0; recorded flag True: identical
- [x] **nucleotide_change** (pass) — student sequence differs from the reference CDS at exactly the recorded position. Observed: 1 difference(s): c.521A>C; recorded c.521A>C
- [x] **protein_change** (pass) — its translation differs at exactly the intended residue, to the intended amino acid. Observed: 1 residue change(s): codon 174 H>P; intended codon 174 H>P (p.His174Pro, UniProt P26918)
- [x] **ligand_interface** (pass) — the mutated residue is on the recorded ligand interface (UniProt numbering). Observed: numbering: UniProt P26918; mutated residue: codon 174 (changed by the student sequence) = UniProt 174 = author 196; interface: 48 (author 67), 68 (author 87), 99 (author 120), 134 (author 156), 135 (author 157), 138 (author 160), 139 (author 161), 174 (author 196), 193 (author 221), 196 (author 224), 200 (author 232), 201 (author 233), 231 (author 263)
- [x] **fasta_leak** (pass) — student FASTA header names no organism, gene, accession, PDB id or blacklisted resource. Observed: header '>BX-B4AF87': none of 12 kit terms nor the blacklist
- [x] **deck_leak** (pass) — no deck names the organism, gene, an accession, the PDB id or a blacklisted resource. Observed: clean: exercise_en.pptx (practice), exercise_es.pptx (practice), exercise_hr.pptx (practice), exercise_ja.pptx (practice), exercise_zh.pptx (practice)
- [x] **teacher_document** (pass) — teacher notes exist and are non-empty. Observed: teacher/teacher_notes.md, 18342 bytes
- [x] **visualisation_scripts** (pass) — PyMOL and ChimeraX scripts exist and are non-empty. Observed: teacher/show_mutation.pml, 1184 bytes; teacher/show_mutation.cxc, 762 bytes
- [x] **decks** (pass) — every requested deck exists and is non-empty. Observed: exercise_en.pptx (6 slides), exercise_es.pptx (6 slides), exercise_hr.pptx (6 slides), exercise_ja.pptx (6 slides), exercise_zh.pptx (6 slides)
- [x] **visualisation_residues** (pass) — residues selected by the visualisation scripts exist in the structure, as named. Observed: teacher/show_mutation.pml mutated A:196 = HIS (expected HIS); teacher/show_mutation.pml ligand A:311 = SDF (expected SDF); teacher/show_mutation.cxc mutated A:196 = HIS (expected HIS); teacher/show_mutation.cxc ligand A:311 = SDF (expected SDF)

## Warnings

A warning does not fail the kit, but makes it TENTATIVE: it needs a teacher's review before use.

- [!] **numbering** (WARNING) — expected: PDB author numbering matches the numbering of the reference protein (UniProt) sequence. Observed: chain A: the PDB author numbers differ from the positions in UniProt P26918 in 9 of 9 run(s) of the numbering map: author 41–60 = UniProt 28–47, author 67–100 = UniProt 48–81, author 102–106 = UniProt 82–86, author 108–131 = UniProt 87–110, author 133–205 = UniProt 111–183, author 209–211 = UniProt 184–186, author 215–226 = UniProt 187–198, author 231–267 = UniProt 199–235, author 289–307 = UniProt 236–254; mutated residue: author 196 = UniProt 174 = codon 174. Residue numbers taken from the structure (viewer, teacher notes, literature) and from the translated sequence will not agree; review the kit before use
