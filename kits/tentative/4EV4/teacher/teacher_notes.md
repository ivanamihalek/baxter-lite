# Teacher notes — kit 4EV4

*Generated 2026-11-29T09:12:27Z by `scripts/07_teacher_notes.py` from `kit.json`. Everything below is taken from that
file; nothing here is new. These notes are for the teacher only and must not be handed to students.*

## Summary

| item                | value |
|---------------------|-------|
| kit id              | 4EV4 |
| PDB entry           | [4EV4](https://www.rcsb.org/structure/4EV4) |
| organism            | *Serratia fonticola* |
| strain (reference CDS) | UTAD54 |
| gene                | *BLASFC-1* |
| protein             | beta-lactamase (UniProt [Q6JP75](https://www.uniprot.org/uniprotkb/Q6JP75/entry), Q6JP75_SERFO) |
| ligand              | MER — (4R,5S)-3-{[(3S,5S)-5-(dimethylcarbamoyl)pyrrolidin-3-yl]sulfanyl}-5-[(2S,3R)-3-hydroxy-1-oxobutan-2-yl]-4-methyl-4,5-d ihydro-1H-pyrrole-2-carboxylic acid |
| nucleotide change   | `c.512A>C` |
| protein change      | `p.Glu171Ala` (UniProt numbering); `p.Glu166Ala` (PDB author numbering) |
| origin of the mutation | literature |

## How this kit was made

Each stage below names the script that took the decision and the option that changes it. Re-running a stage with
`--force` replaces its block in `kit.json`; the stages after it must then be re-run as well.

### 1. Choice of the PDB entry

The entry was found by `scripts/01_find_candidates.py`, search pass A, with a candidate
score of 8.50.

* Title: Crystal structure of serratia fonticola carbapenemase SFC-1 E166A mutant with the acylenzyme intermediate of meropenem
* Keywords: CARBAPENEMASE, HYDROLASE, ANTIBIOTIC RESISTANCE, BETA-LACTAMASE COMPLEX, HYDROLASE-Antibiotic complex
* Method: X-RAY DIFFRACTION, resolution 1.30 Å
* VPR themes confirmed in the entry: antibiotic resistance, beta-lactamase, carbapenemase
* Mutation described in the entry: E166A (from pdbx_mutation)
* Other entries of the same protein: 4EUZ, 6DMH, 4EQI

Score contributions:

* `+3.50 VPR theme: antibiotic resistance, beta-lactamase, carbapenemase`
* `+3.00 described mutation (pdbx_mutation): E166A`
* `+1.00 ligand: MER`
* `+0.50 wwPDB ligand of interest: MER`
* `+0.50 resolution 1.30 A`

To use a different entry, pick another record from `candidates.json` (or tune the search with the options of
`scripts/01_find_candidates.py`) and build a new kit from it.

### 2. Ligand

`scripts/02_pick_ligand.py` read biological assembly 1 of the structure, chain
A (Carbapenem-hydrolizing beta-lactamase SFC-1), and chose **MER A:401**
((4R,5S)-3-{[(3S,5S)-5-(dimethylcarbamoyl)pyrrolidin-3-yl]sulfanyl}-5-[(2S,3R)-3-hydroxy-1-oxobutan-2-yl]-4-methyl-4,5-d ihydro-1H-pyrrole-2-carboxylic acid, C17 H27 N3 O5 S) with a score of 7.89: 26 heavy atoms,
15 contacting residues, 62.00% buried.

Score contributions of the chosen ligand:

* `+2.60 26 heavy atoms`
* `+1.00 half buried, 61.57%`
* `+2.00 15 contacting residues`
* `+2.29 buried area 571.80 A^2`

Rejected ligands:

| ligand | where | name | reason for rejection |
|--------|-------|------|----------------------|
| EDO | A:403 | 1,2-ETHANEDIOL | buffer, salt or cryoprotectant component; 4 heavy atoms; 4 copies in the structure |
| EDO | A:402 | 1,2-ETHANEDIOL | buffer, salt or cryoprotectant component; 4 heavy atoms; mean B 16.96 A^2 vs structure mean 10.21 A^2; 4 copies in the structure |
| EDO | A:405 | 1,2-ETHANEDIOL | buffer, salt or cryoprotectant component; 4 heavy atoms; 4 copies in the structure |
| EDO | A:404 | 1,2-ETHANEDIOL | buffer, salt or cryoprotectant component; 4 heavy atoms; mean B 20.50 A^2 vs structure mean 10.21 A^2; 4 copies in the structure |
| HOH | — | water | solvent (water) |

To choose a different ligand or chain: `scripts/02_pick_ligand.py <kit_dir> --list` shows every candidate,
`--ligand COMP_OR_ENTITY` and `--chain CHAIN` force the choice, `--cutoff` (here 4.50 Å)
sets the contact distance.

### 3. Interface residues

Residues of chain A within 4.50 Å of the ligand, in PDB author
numbering. The mutated residue is in bold.

| residue | closest approach (Å) | atom contacts | buried area (Å²) | hydrogen bond | salt bridge | relative solvent accessibility |
|---------|----------------------|---------------|------------------|---------------|-------------|--------------------------------|
| Cys69 | 3.61 | 4 | 0.00 | no | no | 0.00 |
| Ser70 | 1.35 | 23 | 16.88 | yes | no | 0.12 |
| Lys73 | 4.46 | 3 | 0.00 | no | no | 0.00 |
| His105 | 3.72 | 19 | 45.78 | no | no | 0.50 |
| Ser130 | 2.86 | 12 | 11.87 | yes | no | 0.08 |
| Asn132 | 2.87 | 8 | 14.79 | yes | no | 0.08 |
| **Ala166** | 4.42 | 1 | 0.00 | no | no | 0.00 |
| Asn170 | 2.98 | 7 | 14.24 | no | no | 0.14 |
| Thr216 | 3.87 | 7 | 38.55 | no | no | 0.32 |
| Arg220 | 3.85 | 3 | 3.54 | no | yes | 0.03 |
| Lys234 | 3.09 | 2 | 0.00 | yes | yes | 0.00 |
| Thr235 | 2.53 | 15 | 9.07 | yes | no | 0.05 |
| Gly236 | 3.60 | 11 | 1.26 | no | no | 0.01 |
| Thr237 | 2.66 | 27 | 49.88 | yes | no | 0.34 |
| Cys238 | 4.22 | 1 | 1.12 | no | no | 0.10 |

### 4. Mutation candidates

`scripts/03_design_mutation.py` scored every interface residue and replacement with the weights in
`data/mutation_weights.yaml` and kept the best 2.
`scripts/06_make_snv.py` then took the first candidate that a single base change of the reference CDS can produce.
Labels are in PDB author numbering, `p.` notation in UniProt numbering.

| rank | label | `p.` | score | score components | outcome |
|------|-------|------|-------|------------------|---------|
| 1 | E166A | `p.Glu171Ala` | 4.47 | known vpr 2.50; polarity change 1.80; weak contact -1.03; cavity creation 0.60; charge change 0.60 | **chosen** |
| 2 | C69R | `p.Cys73Arg` | 7.50 | charge change 2.40; disulfide broken 2.00; steric clash 1.84; polarity change 1.26 | not needed (a higher-ranked candidate was reachable) |

* **E166A** (chosen): Glu166 of chain A touches the ligand at 4.42 A with 1 atom contact, is almost completely buried (relative solvent accessibility 0.00) and sits in a tightly packed environment (42 heavy atoms within 6.00 A of its side chain, 76.36% of a full shell). The entry itself carries the alanine of the published mutant at this position, so the environment described here is the mutant's. Replacing it by alanine replaces a polar side chain by the apolar one of alanine, which cannot take over its part of the interface, removes the charge of the glutamate side chain, and takes 49.80 A^3 of side-chain volume out of a buried site, leaving a cavity and losing the contact surface the glutamate makes with the ligand. The score is reduced because the residue barely touches the ligand (1 atom contact, closest approach 4.42 A). This substitution is on record rather than invented: candidate block (pdbx_mutation): E166A.

To change the choice: edit the weights file and re-run `scripts/03_design_mutation.py --force`; force a residue and
replacement with `scripts/03_design_mutation.py --residue AUTH_NUM --to AA`; or take another ranked candidate with
`scripts/06_make_snv.py --pick N --force`.

### 5. Protein sequence and residue numbering

`scripts/04_protein_sequence.py` took UniProt Q6JP75 (Q6JP75_SERFO,
unreviewed) as the reference protein, from mmCIF _struct_ref.
The SEQRES sequence of chain A aligns to it with 98.94% identity
over 283 columns, covering 91.59% of
UniProt.

Differences between the structure and UniProt:

* N-terminal not in construct: UniProt 1-26 (26 residues) is not part of the deposited construct
* modified residue: HAR at author 100 (label_seq_id 78) stands for UniProt Arg104
* engineered mutation: UniProt Glu171 is Ala166 in the structure (author numbering, label_seq_id 145)
* sequence variant: UniProt Gly259 is Ala255 in the structure (author numbering, label_seq_id 233)
* sequence variant: UniProt Lys274 is Arg270 in the structure (author numbering, label_seq_id 248)
* unresolved C-terminal residues: label_seq_id 271-283, author 293-305, UniProt 297-309 (13 residues) have no coordinates

To use another UniProt entry: `scripts/04_protein_sequence.py --uniprot ACCESSION --force`.

### 6. Reference coding sequence

`scripts/05_fetch_cds.py` took ENA AAR06587.1 (AY354402.1:82..1011,
*Serratia fonticola* strain UTAD54, 930 nt, codon table 11) by the route
UniProt EMBL cross-reference -> ENA browser API. Its translation
matches UniProt
Q6JP75 (309 residues, start codon
ATG, stop codon TAA).
The strain is the same as that of the structure.

To use another record: `scripts/05_fetch_cds.py --accession ACC --force`, `--prefer-strain STRAIN`, or a hand-made
FASTA file with `--cds FILE`.

### 7. The single-nucleotide substitution

`scripts/06_make_snv.py` made candidate 1 (E166A) with
`c.512A>C`: codon 171 GAA → GCA, a
transversion at position 2 of the codon.
No common restriction site is created or destroyed.
The mutated CDS was re-translated: 1 nucleotide and
1 residue difference(s) from the reference, no internal stop codon. The
student receives it as `student/sequence.fasta`.

Other base changes of the same codon, not used:

| change | codon | gives | type | reason |
|--------|-------|-------|------|--------|
| `c.511G>A` | AAA | Lys | transition | gives Lys, not Ala |
| `c.511G>C` | CAA | Gln | transversion | gives Gln, not Ala |
| `c.511G>T` | TAA | Ter | transversion | creates an internal stop codon (TAA) |
| `c.512A>G` | GGA | Gly | transition | gives Gly, not Ala |
| `c.512A>T` | GTA | Val | transversion | gives Val, not Ala |
| `c.513A>C` | GAC | Asp | transversion | gives Asp, not Ala |
| `c.513A>G` | GAG | Glu | transition | synonymous (GAG still encodes Glu) |
| `c.513A>T` | GAT | Asp | transversion | gives Asp, not Ala |

### 8. Script runs

| script | last run (UTC) | runs | options set |
|--------|----------------|------|-------------|
| `scripts/00_init.py` | 2026-11-28T21:29:01Z | 1 | pdb=4EV4 |
| `scripts/02_pick_ligand.py` | 2026-11-28T21:29:02Z | 1 | cutoff=4.5 |
| `scripts/03_design_mutation.py` | 2026-11-28T21:47:34Z | 7 | top=2, weights=/home/ivana/academia/teaching/baxter-lite/data/mutation_weights.yaml, explain=True, force=True |
| `scripts/04_protein_sequence.py` | 2026-11-28T22:22:59Z | 3 | min_identity=0.95, force=True |
| `scripts/05_fetch_cds.py` | 2026-11-28T23:37:54Z | 4 | table=11, force=True |
| `scripts/06_make_snv.py` | 2026-11-29T00:20:05Z | 4 | wrap=60, force=True |
| `scripts/07_teacher_notes.py` | 2026-11-29T09:10:35Z | 4 | template=/home/ivana/academia/teaching/baxter-lite/templates/teacher_notes.md.j2, force=True |

## Answer key

The answers follow the order of the tasks on the student slides.

### Task 1 — Gene and species

The sequence is the *BLASFC-1* gene of ***Serratia fonticola*** (strain UTAD54),
encoding beta-lactamase (UniProt Q6JP75, Q6JP75_SERFO).

A nucleotide search with the full sequence should return the reference record ENA
AAR06587.1 (nucleotide record AY354402.1) or an identical copy of it as the top hit,
with 99.89% identity over the full 930 nt: the single mismatch is the
mutation. A protein search with the translation should return Q6JP75 or a close orthologue at
almost 100% identity.

Close homologues that may appear alongside:

* the same gene from other strains of *Serratia fonticola*;
* orthologues from related species, typically of the genus *Serratia*, at lower identity;
* other members of the protein family, which share the fold and often the ligand but have clearly lower identity.

Accept the species when the student cites a hit at (near-)full length and identity; accept a different strain of
the same species.

### Task 2 — Role of the gene product

The gene product is **beta-lactamase** (PDB keywords: CARBAPENEMASE, HYDROLASE, ANTIBIOTIC RESISTANCE, BETA-LACTAMASE COMPLEX, HYDROLASE-Antibiotic complex).
The entry was selected for its link to antibiotic resistance, beta-lactamase, carbapenemase.
The structure is described as: *Crystal structure of serratia fonticola carbapenemase SFC-1 E166A mutant with the acylenzyme intermediate of meropenem*.

`kit.json` holds no description of the protein's function. Read the *Function* section of
[UniProt Q6JP75](https://www.uniprot.org/uniprotkb/Q6JP75/entry) before grading. A good answer names the molecular activity
(what the protein binds or catalyses), places it in the bacterium (pathway, compartment) and says why it matters to
the cell.

### Task 3 — The difference and the protein change

* **Nucleotide:** position **512** of the CDS, counting the A of the start codon as 1:
  A → C, a transversion. In HGVS notation: `c.512A>C`.
* **Codon:** codon 171, GAA → GCA (base 2
  of the codon changed).
* **Protein:** glutamate → alanine: `p.Glu171Ala` in UniProt and CDS numbering,
  `p.Glu166Ala` in the numbering of the PDB entry.

Glu166 of chain A in the structure (PDB author numbering) is Glu171 in UniProt Q6JP75 and codon 171 of the CDS. A student who translates the CDS from its start codon counts 171; the structure file, and usually the literature, say 166. The author numbering of this chain is not a plain shift of UniProt (author minus UniProt is -5, -4; 2 stretch(es) of author numbers skipped; insertion codes 140A): the mark of a family-specific reference numbering, which gives equivalent residues of related proteins the same number.

### Task 4 — Structure, image and interpretation

**Structure.** PDB entry [4EV4](https://www.rcsb.org/structure/4EV4) (X-RAY DIFFRACTION, 1.30 Å); other
entries of the same protein (4EUZ, 6DMH, 4EQI) serve equally well if they hold the same
ligand.

**Ligand.** (4R,5S)-3-{[(3S,5S)-5-(dimethylcarbamoyl)pyrrolidin-3-yl]sulfanyl}-5-[(2S,3R)-3-hydroxy-1-oxobutan-2-yl]-4-methyl-4,5-d ihydro-1H-pyrrole-2-carboxylic acid (component MER, chain A,
residue 401).

**The contact.** Glu166 of chain A approaches the ligand to
4.42 Å with 1 atom contact(s), buries 0.00 Å² of
the interface, and has a relative solvent accessibility of 0.00.
It makes no hydrogen bond or salt bridge to the ligand: the contact is van der Waals packing.

**What the replacement destroys.** Glu166 of chain A touches the ligand at 4.42 A with 1 atom contact, is almost completely buried (relative solvent accessibility 0.00) and sits in a tightly packed environment (42 heavy atoms within 6.00 A of its side chain, 76.36% of a full shell). The entry itself carries the alanine of the published mutant at this position, so the environment described here is the mutant's. Replacing it by alanine replaces a polar side chain by the apolar one of alanine, which cannot take over its part of the interface, removes the charge of the glutamate side chain, and takes 49.80 A^3 of side-chain volume out of a buried site, leaving a cavity and losing the contact surface the glutamate makes with the ligand. The score is reduced because the residue barely touches the ligand (1 atom contact, closest approach 4.42 A). This substitution is on record rather than invented: candidate block (pdbx_mutation): E166A.

**The VPR argument.** The replacement changes the pocket that holds MER.
Because the ligand is a drug, or the protein a resistance determinant, the expected line of reasoning is drug
resistance: a pocket that binds the drug less well lets the bacterium tolerate a higher concentration of it; in an
enzyme that inactivates the drug, a changed pocket can instead widen the range of drugs it turns over.
A complete answer links three things: the residue is at the interface, the replacement breaks the contact named
above, and the weakened or altered binding changes the bacterium's response to the ligand.

**Expected image.** `teacher/show_mutation.pml` (PyMOL) and `teacher/show_mutation.cxc` (ChimeraX) reproduce it: cartoon of the
protein, the ligand in sticks, Glu166Ala highlighted and labelled, polar contacts between the two drawn as dashes.

## Pitfalls and grading hints

* **Numbering.** The residue is Glu166 in the PDB entry, Glu171 in UniProt and
  codon 171 of the CDS. A student who reports 166 has found it in the structure; a student who
  reports 171 has counted along the sequence. Both are right as long as the student says which
  numbering is used; a student who can relate the two has understood the problem.
* **Codon number and nucleotide position.** The change is at nucleotide 512, in codon
  171. Students often report the codon number (171) as the nucleotide position,
  or the nucleotide position as the residue number. Insist on `c.512` for the nucleotide and codon
  171 for the residue.
* **Homologues.** A search may list near-identical sequences from other strains or species; the student should
  choose the hit with full-length coverage and the highest identity, and should notice that every top hit differs
  from the student's sequence at the same single position.
* **The deposited entry is the mutant.** Entry 4EV4 already carries Ala at position
  166, the residue the student's sequence encodes. The student's image will show the replacement rather
  than the wild-type Glu; other entries of the same
  protein (4EUZ, 6DMH, 4EQI) may hold the wild-type residue and show the original contact.
Accept either.
* **Structure and UniProt differ at the site.** engineered mutation: UniProt Glu171 is Ala166 in the structure (author numbering, label_seq_id 145).
* **Mechanistic proposal.** Grade the reasoning, not the conclusion. Full marks for a proposal that connects the
  residue's contact with the ligand to a plausible change in binding and from there to virulence, pathogenicity or
  drug resistance. Do not require the exact mechanism given above; the
  literature mechanism is one valid answer among several.

## Literature record

This substitution is on record rather than invented: candidate block (pdbx_mutation): E166A (https://www.rcsb.org/structure/4EV4).
