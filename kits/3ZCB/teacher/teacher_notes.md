# Teacher notes — kit 3ZCB

*Generated 2026-11-29T10:44:58Z by `scripts/07_teacher_notes.py` from `kit.json`. Everything below is taken from that
file; nothing here is new. These notes are for the teacher only and must not be handed to students.*

## Summary

| item                | value |
|---------------------|-------|
| kit id              | 3ZCB |
| PDB entry           | [3ZCB](https://www.rcsb.org/structure/3ZCB) |
| organism            | *Bartonella schoenbuchensis (strain DSM 13525 / NCTC 13165 / R1)* |
| strain (reference CDS) | R1 |
| gene                | *vbhT* |
| protein             | Protein adenylyltransferase VbhT (UniProt [E6Z0R3](https://www.uniprot.org/uniprotkb/E6Z0R3/entry), VBHT_BARSR) |
| ligand              | ATP — ADENOSINE-5'-TRIPHOSPHATE |
| nucleotide change   | `c.440G>C` |
| protein change      | `p.Arg147Pro` (UniProt numbering); `p.Arg147Pro` (PDB author numbering) |
| origin of the mutation | invented (structural heuristic) |

## How this kit was made

Each stage below names the script that took the decision and the option that changes it. Re-running a stage with
`--force` replaces its block in `kit.json`; the stages after it must then be re-run as well.

### 1. Choice of the PDB entry

The entry was found by `scripts/01_find_candidates.py`, search pass A, with a candidate
score of 8.50.

* Title: VbhT Fic protein from Bartonella schoenbuchensis in complex with VbhA antitoxin mutant E24G and ATP
* Keywords: TRANSFERASE-ANTITOXIN COMPLEX, AMPYLATION, ADENYLYLATION, TOXIN-ANTITOXIN COMPLEX
* Method: X-RAY DIFFRACTION, resolution 1.94 Å
* VPR themes confirmed in the entry: toxin
* Mutation described in the entry: E24G (from title)
* Other entries of the same protein: 3ZC7

Score contributions:

* `+3.00 VPR theme: toxin`
* `+3.00 described mutation (title): E24G`
* `+1.00 ligand: ATP`
* `+0.50 wwPDB ligand of interest: ATP`
* `+0.50 protein partner (2 protein entities)`
* `+0.50 resolution 1.94 A`

To use a different entry, pick another record from `candidates.json` (or tune the search with the options of
`scripts/01_find_candidates.py`) and build a new kit from it.

### 2. Ligand

`scripts/02_pick_ligand.py` read biological assembly 1 of the structure, chain
A (ADENOSINE MONOPHOSPHATE-PROTEIN TRANSFERASE VBHT), and chose **ATP A:300**
(ADENOSINE-5'-TRIPHOSPHATE, C10 H16 N5 O13 P3) with a score of 18.50: 31 heavy atoms,
15 contacting residues, 82.00% buried.

Score contributions of the chosen ligand:

* `+3.00 31 heavy atoms`
* `+2.00 deep pocket, buried 81.59%`
* `+2.00 15 contacting residues`
* `+3.00 buried area 749.34 A^2`
* `+3.00 annotated as subject of investigation`
* `+2.00 known cofactor (data/cofactors.yaml)`
* `+1.50 DrugBank DB00171`
* `+2.00 contacts UniProt binding site residues (label_seq_id 88, 133, 136, 140, 141, 142, 143, 144, 147, 175)`

Rejected ligands:

| ligand | where | name | reason for rejection |
|--------|-------|------|----------------------|
| 2 | — | ANTITOXIN VBHA | outscored by ATP A:300 (7.00 vs 18.50) |
| GOL | A:1199 | GLYCEROL | buffer, salt or cryoprotectant component; 6 heavy atoms; mean B 38.33 A^2 vs structure mean 24.97 A^2 |
| MG | A:301 | MAGNESIUM ION | buffer, salt or cryoprotectant component; 1 protein coordination partner |
| HOH | — | water | solvent (water) |

To choose a different ligand or chain: `scripts/02_pick_ligand.py <kit_dir> --list` shows every candidate,
`--ligand COMP_OR_ENTITY` and `--chain CHAIN` force the choice, `--cutoff` (here 4.50 Å)
sets the contact distance.

### 3. Interface residues

Residues of chain A within 4.50 Å of the ligand, in PDB author
numbering. The mutated residue is in bold.

| residue | closest approach (Å) | atom contacts | buried area (Å²) | hydrogen bond | salt bridge | relative solvent accessibility |
|---------|----------------------|---------------|------------------|---------------|-------------|--------------------------------|
| Ser88 | 2.20 | 12 | 27.30 | yes | no | 0.64 |
| Phe90 | 3.66 | 6 | 12.58 | no | no | 0.22 |
| Asn133 | 2.99 | 18 | 17.95 | yes | no | 0.10 |
| His136 | 2.89 | 15 | 27.51 | yes | yes | 0.14 |
| Glu140 | 2.93 | 12 | 28.47 | yes | no | 0.36 |
| Gly141 | 3.30 | 17 | 3.66 | yes | no | 0.04 |
| Asn142 | 2.90 | 18 | 7.97 | yes | no | 0.10 |
| Gly143 | 2.75 | 21 | 21.93 | yes | no | 0.23 |
| Arg144 | 2.75 | 20 | 19.60 | yes | yes | 0.06 |
| **Arg147** | 2.48 | 12 | 26.20 | yes | yes | 0.05 |
| Met171 | 3.83 | 4 | 8.97 | no | no | 0.05 |
| Thr172 | 4.20 | 1 | 25.31 | no | no | 0.40 |
| Ser175 | 2.40 | 15 | 28.49 | yes | no | 0.18 |
| Ile176 | 3.43 | 10 | 20.13 | no | no | 0.41 |
| Tyr179 | 4.44 | 1 | 2.52 | no | no | 0.32 |

### 4. Mutation candidates

`scripts/03_design_mutation.py` scored every interface residue and replacement with the weights in
`data/mutation_weights.yaml` and kept the best 10.
`scripts/06_make_snv.py` then took the first candidate that a single base change of the reference CDS can produce.
Labels are in PDB author numbering, `p.` notation in UniProt numbering.

| rank | label | `p.` | score | score components | outcome |
|------|-------|------|-------|------------------|---------|
| 1 | R147P | `p.Arg147Pro` | 7.19 | proline introduction 3.00; polarity change 1.40; charge change 1.35; hydrogen bond loss 0.75; cavity creation 0.69 | **chosen** |
| 2 | R144P | `p.Arg144Pro` | 7.18 | proline introduction 3.00; polarity change 1.40; charge change 1.35; hydrogen bond loss 0.75; cavity creation 0.68 | not needed (a higher-ranked candidate was reachable) |
| 3 | G141R | `p.Gly141Arg` | 7.04 | steric clash 3.28; charge change 2.35; polarity change 1.41 | not needed (a higher-ranked candidate was reachable) |
| 4 | G141K | `p.Gly141Lys` | 6.90 | steric clash 3.14; charge change 2.35; polarity change 1.41 | not needed (a higher-ranked candidate was reachable) |
| 5 | G143R | `p.Gly143Arg` | 6.79 | steric clash 3.40; charge change 2.12; polarity change 1.27 | not needed (a higher-ranked candidate was reachable) |
| 6 | G143K | `p.Gly143Lys` | 6.64 | steric clash 3.25; charge change 2.12; polarity change 1.27 | not needed (a higher-ranked candidate was reachable) |
| 7 | E140P | `p.Glu140Pro` | 6.48 | proline introduction 3.00; hydrogen bond loss 1.50; polarity change 1.18; charge change 0.60; cavity creation 0.20 | not needed (a higher-ranked candidate was reachable) |
| 8 | G141H | `p.Gly141His` | 6.27 | steric clash 2.69; charge change 2.35; polarity change 1.23 | not needed (a higher-ranked candidate was reachable) |
| 9 | G143H | `p.Gly143His` | 6.03 | steric clash 2.79; charge change 2.12; polarity change 1.12 | not needed (a higher-ranked candidate was reachable) |
| 10 | G141E | `p.Gly141Glu` | 6.02 | charge change 2.35; steric clash 2.26; polarity change 1.41 | not needed (a higher-ranked candidate was reachable) |

* **R147P** (chosen): Arg147 of chain A touches the ligand at 2.48 A with 12 atom contacts, is almost completely buried (relative solvent accessibility 0.05) and sits in a tightly packed environment (39 heavy atoms within 6.00 A of its side chain, 70.91% of a full shell). Replacing it by proline introduces a proline in the middle of a helix, which strains the backbone and distorts the whole contact, replaces a polar side chain by the apolar one of proline, which cannot take over its part of the interface, and removes the charge that holds the salt bridge to the ligand.

To change the choice: edit the weights file and re-run `scripts/03_design_mutation.py --force`; force a residue and
replacement with `scripts/03_design_mutation.py --residue AUTH_NUM --to AA`; or take another ranked candidate with
`scripts/06_make_snv.py --pick N --force`.

### 5. Protein sequence and residue numbering

`scripts/04_protein_sequence.py` took UniProt E6Z0R3 (VBHT_BARSR,
reviewed) as the reference protein, from mmCIF _struct_ref.
The SEQRES sequence of chain A aligns to it with 99.49% identity
over 198 columns, covering 41.42% of
UniProt.

Differences between the structure and UniProt:

* engineered mutation: UniProt Met1 is Val1 in the structure (author numbering, label_seq_id 1)
* unresolved N-terminal residues: label_seq_id 1-8, author 1-8, UniProt 1-8 (8 residues) have no coordinates
* unresolved internal loop: label_seq_id 84-87, author 84-87, UniProt 84-87 (4 residues) have no coordinates
* C-terminal not in construct: UniProt 199-478 (280 residues) is not part of the deposited construct
* unresolved C-terminal residues: label_seq_id 198, author 198, UniProt 198 (1 residues) have no coordinates

To use another UniProt entry: `scripts/04_protein_sequence.py --uniprot ACCESSION --force`.

### 6. Reference coding sequence

`scripts/05_fetch_cds.py` took ENA CBI82701.1 (complement(FN645515.1:19437..20873),
*Bartonella schoenbuchensis R1* strain R1, 1437 nt, codon table 11) by the route
UniProt EMBL cross-reference -> ENA browser API. Its translation
matches UniProt
E6Z0R3 (478 residues, start codon
GTG, stop codon TAA).
Tolerated differences: start codon GTG (a start codon of table 11), read as Met.
The strain is the same as that of the structure.

* start codon GTG (a start codon of table 11), read as Met

To use another record: `scripts/05_fetch_cds.py --accession ACC --force`, `--prefer-strain STRAIN`, or a hand-made
FASTA file with `--cds FILE`.

### 7. The single-nucleotide substitution

`scripts/06_make_snv.py` made candidate 1 (R147P) with
`c.440G>C`: codon 147 CGT → CCT, a
transversion at position 2 of the codon.
No common restriction site is created or destroyed.
The mutated CDS was re-translated: 1 nucleotide and
1 residue difference(s) from the reference, no internal stop codon. The
student receives it as `student/sequence.fasta`.

Other base changes of the same codon, not used:

| change | codon | gives | type | reason |
|--------|-------|-------|------|--------|
| `c.439C>A` | AGT | Ser | transversion | gives Ser, not Pro |
| `c.439C>G` | GGT | Gly | transversion | gives Gly, not Pro |
| `c.439C>T` | TGT | Cys | transition | gives Cys, not Pro |
| `c.440G>A` | CAT | His | transition | gives His, not Pro |
| `c.440G>T` | CTT | Leu | transversion | gives Leu, not Pro |
| `c.441T>A` | CGA | Arg | transversion | synonymous (CGA still encodes Arg) |
| `c.441T>C` | CGC | Arg | transition | synonymous (CGC still encodes Arg) |
| `c.441T>G` | CGG | Arg | transversion | synonymous (CGG still encodes Arg) |

### 8. Script runs

| script | last run (UTC) | runs | options set |
|--------|----------------|------|-------------|
| `scripts/00_init.py` | 2026-11-29T10:44:57Z | 1 | pdb=3ZCB |
| `scripts/09_make_kit.py` | 2026-11-29T10:44:57Z | 1 | from_candidates=candidates.json, top=8, lang=['all'] |
| `scripts/02_pick_ligand.py` | 2026-11-29T10:44:58Z | 1 | cutoff=4.5 |
| `scripts/03_design_mutation.py` | 2026-11-29T10:44:58Z | 1 | top=10, weights=/home/ivana/academia/teaching/baxter-lite/data/mutation_weights.yaml |
| `scripts/04_protein_sequence.py` | 2026-11-29T10:44:58Z | 1 | min_identity=0.95 |
| `scripts/05_fetch_cds.py` | 2026-11-29T10:44:58Z | 1 | table=11 |
| `scripts/06_make_snv.py` | 2026-11-29T10:44:58Z | 1 | wrap=60 |

## Answer key

The answers follow the order of the tasks on the student slides.

### Task 1 — Gene and species

The sequence is the *vbhT* gene of ***Bartonella schoenbuchensis (strain DSM 13525 / NCTC 13165 / R1)*** (strain R1),
encoding Protein adenylyltransferase VbhT (UniProt E6Z0R3, VBHT_BARSR).

A nucleotide search with the full sequence should return the reference record ENA
CBI82701.1 (nucleotide record FN645515.1) or an identical copy of it as the top hit,
with 99.93% identity over the full 1437 nt: the single mismatch is the
mutation. A protein search with the translation should return E6Z0R3 or a close orthologue at
almost 100% identity.

Close homologues that may appear alongside:

* the same gene from other strains of *Bartonella schoenbuchensis (strain DSM 13525 / NCTC 13165 / R1)*;
* orthologues from related species, typically of the genus *Bartonella*, at lower identity;
* other members of the protein family, which share the fold and often the ligand but have clearly lower identity.

Accept the species when the student cites a hit at (near-)full length and identity; accept a different strain of
the same species.

### Task 2 — Role of the gene product

The gene product is **Protein adenylyltransferase VbhT** (PDB keywords: TRANSFERASE-ANTITOXIN COMPLEX, AMPYLATION, ADENYLYLATION, TOXIN-ANTITOXIN COMPLEX).
The entry was selected for its link to toxin.
The structure is described as: *VbhT Fic protein from Bartonella schoenbuchensis in complex with VbhA antitoxin mutant E24G and ATP*.

`kit.json` holds no description of the protein's function. Read the *Function* section of
[UniProt E6Z0R3](https://www.uniprot.org/uniprotkb/E6Z0R3/entry) before grading. A good answer names the molecular activity
(what the protein binds or catalyses), places it in the bacterium (pathway, compartment) and says why it matters to
the cell.

### Task 3 — The difference and the protein change

* **Nucleotide:** position **440** of the CDS, counting the A of the start codon as 1:
  G → C, a transversion. In HGVS notation: `c.440G>C`.
* **Codon:** codon 147, CGT → CCT (base 2
  of the codon changed).
* **Protein:** arginine → proline: `p.Arg147Pro` in UniProt and CDS numbering,
  `p.Arg147Pro` in the numbering of the PDB entry.

Arg147 of chain A has the same number in the structure (PDB author numbering), in UniProt E6Z0R3 and as codon 147 of the CDS.

### Task 4 — Structure, image and interpretation

**Structure.** PDB entry [3ZCB](https://www.rcsb.org/structure/3ZCB) (X-RAY DIFFRACTION, 1.94 Å); other
entries of the same protein (3ZC7) serve equally well if they hold the same
ligand.

**Ligand.** ADENOSINE-5'-TRIPHOSPHATE (component ATP, chain A,
residue 300), a known drug
(DrugBank DB00171).

**The contact.** Arg147 of chain A approaches the ligand to
2.48 Å with 12 atom contact(s), buries 26.20 Å² of
the interface, and has a relative solvent accessibility of 0.05.
It makes a hydrogen bond and a salt bridge to the ligand.

**What the replacement destroys.** Arg147 of chain A touches the ligand at 2.48 A with 12 atom contacts, is almost completely buried (relative solvent accessibility 0.05) and sits in a tightly packed environment (39 heavy atoms within 6.00 A of its side chain, 70.91% of a full shell). Replacing it by proline introduces a proline in the middle of a helix, which strains the backbone and distorts the whole contact, replaces a polar side chain by the apolar one of proline, which cannot take over its part of the interface, and removes the charge that holds the salt bridge to the ligand.

**The VPR argument.** The replacement changes the pocket that holds ATP.
Because the ligand is a drug, or the protein a resistance determinant, the expected line of reasoning is drug
resistance: a pocket that binds the drug less well lets the bacterium tolerate a higher concentration of it; in an
enzyme that inactivates the drug, a changed pocket can instead widen the range of drugs it turns over.
A complete answer links three things: the residue is at the interface, the replacement breaks the contact named
above, and the weakened or altered binding changes the bacterium's response to the ligand.

**Expected image.** `teacher/show_mutation.pml` (PyMOL) and `teacher/show_mutation.cxc` (ChimeraX) reproduce it: cartoon of the
protein, the ligand in sticks, Arg147Pro highlighted and labelled, polar contacts between the two drawn as dashes.

## Pitfalls and grading hints

* **Numbering.** The residue has the same number,
  147, in the PDB entry, in UniProt and as a CDS codon; numbering should not confuse anyone here.

* **Codon number and nucleotide position.** The change is at nucleotide 440, in codon
  147. Students often report the codon number (147) as the nucleotide position,
  or the nucleotide position as the residue number. Insist on `c.440` for the nucleotide and codon
  147 for the residue.
* **Homologues.** A search may list near-identical sequences from other strains or species; the student should
  choose the hit with full-length coverage and the highest identity, and should notice that every top hit differs
  from the student's sequence at the same single position.
* **Mechanistic proposal.** Grade the reasoning, not the conclusion. Full marks for a proposal that connects the
  residue's contact with the ligand to a plausible change in binding and from there to virulence, pathogenicity or
  drug resistance. Do not require the exact mechanism given above; for an invented mutation there is no
  single right answer.

## Caveat

**This mutation is invented.** It is a structural heuristic, not an experimentally validated variant: the residue
and replacement were chosen because they are predicted to disrupt the contact with the ligand, and no study has
shown that p.Arg147Pro occurs in nature or changes virulence, pathogenicity or drug resistance. Say so to
the students once the exercise is over.
