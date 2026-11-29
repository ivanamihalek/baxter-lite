# Teacher notes — kit 5NJB

*Generated 2026-11-29T10:44:55Z by `scripts/07_teacher_notes.py` from `kit.json`. Everything below is taken from that
file; nothing here is new. These notes are for the teacher only and must not be handed to students.*

## Summary

| item                | value |
|---------------------|-------|
| kit id              | 5NJB |
| PDB entry           | [5NJB](https://www.rcsb.org/structure/5NJB) |
| organism            | *Escherichia coli (strain K12)* |
| strain (reference CDS) | K12 |
| gene                | *tldD* |
| protein             | Metalloprotease TldD (UniProt [P0AGG8](https://www.uniprot.org/uniprotkb/P0AGG8/entry), TLDD_ECOLI) |
| ligand              | BB2 — ACTINONIN |
| nucleotide change   | `c.1354G>C` |
| protein change      | `p.Gly452Arg` (UniProt numbering); `p.Gly452Arg` (PDB author numbering) |
| origin of the mutation | invented (structural heuristic) |

## How this kit was made

Each stage below names the script that took the decision and the option that changes it. Re-running a stage with
`--force` replaces its block in `kit.json`; the stages after it must then be re-run as well.

### 1. Choice of the PDB entry

The entry was found by `scripts/01_find_candidates.py`, search pass A, with a candidate
score of 8.50.

* Title: E. coli Microcin-processing metalloprotease TldD/E with actinonin bound
* Keywords: metalloprotease, microcin, CcdA, DNA gyrase, hydrolase
* Method: X-RAY DIFFRACTION, resolution 1.50 Å
* VPR themes confirmed in the entry: gyrase
* Mutation described in the entry: G401D (from pdbx_mutation)
* Other entries of the same protein: 5NJ5, 5NJC, 5NJF

Score contributions:

* `+3.00 VPR theme: gyrase`
* `+3.00 described mutation (pdbx_mutation): G401D`
* `+1.00 ligand: BB2`
* `+0.50 wwPDB ligand of interest: BB2`
* `+0.50 protein partner (2 protein entities)`
* `+0.50 resolution 1.50 A`

To use a different entry, pick another record from `candidates.json` (or tune the search with the options of
`scripts/01_find_candidates.py`) and build a new kit from it.

### 2. Ligand

`scripts/02_pick_ligand.py` read biological assembly 1 of the structure, chain
A (Metalloprotease TldD), and chose **BB2 A:502**
(ACTINONIN, C19 H35 N3 O5) with a score of 14.02: 27 heavy atoms,
17 contacting residues, 73.00% buried.

Score contributions of the chosen ligand:

* `+2.70 27 heavy atoms`
* `+2.00 deep pocket, buried 72.82%`
* `+2.00 17 contacting residues`
* `+2.82 buried area 704.12 A^2`
* `+3.00 annotated as subject of investigation`
* `+1.50 DrugBank DB04310`

Rejected ligands:

| ligand | where | name | reason for rejection |
|--------|-------|------|----------------------|
| ZN | A:501 | ZINC ION | outscored by BB2 A:502 (5.14 vs 14.02) |
| 2 | — | Metalloprotease PmbA | outscored by BB2 A:502 (5.00 vs 14.02) |
| MES | A:503 | 2-(N-MORPHOLINO)-ETHANESULFONIC ACID | outscored by BB2 A:502 (2.69 vs 14.02) |
| EDO | A:504 | 1,2-ETHANEDIOL | buffer, salt or cryoprotectant component; 4 heavy atoms; 4 copies in the structure |
| EDO | A:505 | 1,2-ETHANEDIOL | buffer, salt or cryoprotectant component; 4 heavy atoms; 4 copies in the structure |
| EDO | B:501 | 1,2-ETHANEDIOL | no contact with the target chain (A) within 4.50 A |
| EDO | B:502 | 1,2-ETHANEDIOL | no contact with the target chain (A) within 4.50 A |
| HOH | — | water | solvent (water) |

To choose a different ligand or chain: `scripts/02_pick_ligand.py <kit_dir> --list` shows every candidate,
`--ligand COMP_OR_ENTITY` and `--chain CHAIN` force the choice, `--cutoff` (here 4.50 Å)
sets the contact distance.

### 3. Interface residues

Residues of chain A within 4.50 Å of the ligand, in PDB author
numbering. The mutated residue is in bold.

| residue | closest approach (Å) | atom contacts | buried area (Å²) | hydrogen bond | salt bridge | relative solvent accessibility |
|---------|----------------------|---------------|------------------|---------------|-------------|--------------------------------|
| Arg184 | 3.12 | 6 | 17.09 | yes | no | 0.26 |
| Trp256 | 3.60 | 24 | 36.24 | no | no | 0.22 |
| Val259 | 3.88 | 3 | 6.29 | no | no | 0.04 |
| His262 | 3.40 | 22 | 13.36 | yes | no | 0.06 |
| Glu263 | 2.62 | 13 | 10.04 | yes | no | 0.05 |
| His267 | 3.01 | 8 | 6.05 | yes | no | 0.07 |
| Gly392 | 3.98 | 6 | 16.21 | no | no | 0.35 |
| Gly393 | 3.03 | 5 | 24.92 | no | no | 0.41 |
| Gly394 | 3.18 | 13 | 21.28 | yes | no | 0.34 |
| Gln395 | 4.29 | 2 | 2.52 | no | no | 0.31 |
| Val451 | 2.78 | 11 | 15.50 | yes | no | 0.22 |
| **Gly452** | 3.65 | 5 | 1.26 | no | no | 0.01 |
| Val453 | 2.88 | 30 | 55.49 | yes | no | 0.52 |
| Cys454 | 3.38 | 10 | 6.37 | no | no | 0.04 |
| Gly455 | 3.03 | 7 | 14.81 | yes | no | 0.51 |
| Val463 | 3.59 | 5 | 3.63 | no | no | 0.03 |
| Val465 | 4.33 | 2 | 6.29 | no | no | 0.04 |

### 4. Mutation candidates

`scripts/03_design_mutation.py` scored every interface residue and replacement with the weights in
`data/mutation_weights.yaml` and kept the best 10.
`scripts/06_make_snv.py` then took the first candidate that a single base change of the reference CDS can produce.
Labels are in PDB author numbering, `p.` notation in UniProt numbering.

| rank | label | `p.` | score | score components | outcome |
|------|-------|------|-------|------------------|---------|
| 1 | G452R | `p.Gly452Arg` | 7.82 | steric clash 3.28; charge change 2.39; polarity change 2.15 | **chosen** |
| 2 | G452K | `p.Gly452Lys` | 7.68 | steric clash 3.14; charge change 2.39; polarity change 2.15 | not needed (a higher-ranked candidate was reachable) |
| 3 | H267P | `p.His267Pro` | 7.52 | proline introduction 3.00; hydrogen bond loss 1.50; charge change 1.35; polarity change 1.22; cavity creation 0.45 | not needed (a higher-ranked candidate was reachable) |
| 4 | G452H | `p.Gly452His` | 6.96 | steric clash 2.69; charge change 2.39; polarity change 1.88 | not needed (a higher-ranked candidate was reachable) |
| 5 | R184P | `p.Arg184Pro` | 6.89 | proline introduction 3.00; hydrogen bond loss 1.50; polarity change 1.25; charge change 0.60; cavity creation 0.54 | not needed (a higher-ranked candidate was reachable) |
| 6 | G452E | `p.Gly452Glu` | 6.80 | charge change 2.39; steric clash 2.26; polarity change 2.15 | not needed (a higher-ranked candidate was reachable) |
| 7 | E263P | `p.Glu263Pro` | 6.79 | proline introduction 3.00; hydrogen bond loss 1.50; polarity change 1.40; charge change 0.60; cavity creation 0.29 | not needed (a higher-ranked candidate was reachable) |
| 8 | H262P | `p.His262Pro` | 6.78 | proline introduction 3.00; hydrogen bond loss 1.50; polarity change 1.22; charge change 0.60; cavity creation 0.46 | not needed (a higher-ranked candidate was reachable) |
| 9 | G393R | `p.Gly393Arg` | 6.04 | steric clash 2.41; charge change 1.91; polarity change 1.72 | not needed (a higher-ranked candidate was reachable) |
| 10 | G452D | `p.Gly452Asp` | 6.01 | charge change 2.39; polarity change 2.15; steric clash 1.47 | not needed (a higher-ranked candidate was reachable) |

* **G452R** (chosen): Gly452 of chain A touches the ligand at 3.65 A with 5 atom contacts, is almost completely buried (relative solvent accessibility 0.01) and sits in a tightly packed environment (53 heavy atoms within 6.00 A of its side chain, 96.36% of a full shell). Replacing it by arginine adds 113.30 A^3 of side-chain volume to a shell that has no room for it, so the larger side chain cannot be fitted without pushing the ligand or the surrounding main chain aside, introduces a positive charge into a buried site, where there is no counter-charge to balance it, and buries the polar side chain of arginine against an apolar part of the ligand, where there is nothing to satisfy it.

To change the choice: edit the weights file and re-run `scripts/03_design_mutation.py --force`; force a residue and
replacement with `scripts/03_design_mutation.py --residue AUTH_NUM --to AA`; or take another ranked candidate with
`scripts/06_make_snv.py --pick N --force`.

### 5. Protein sequence and residue numbering

`scripts/04_protein_sequence.py` took UniProt P0AGG8 (TLDD_ECOLI,
reviewed) as the reference protein, from mmCIF _struct_ref.
The SEQRES sequence of chain A aligns to it with 99.79% identity
over 481 columns, covering 100.00% of
UniProt.

Differences between the structure and UniProt:

* N-terminal expression tag: SEQRES MGSSHHHHHHSQDP (label_seq_id 1-14, author -13-0) is not in UniProt P0AGG8
* unresolved N-terminal residues: label_seq_id 1-15, author -13-1, UniProt 1 (15 residues) have no coordinates
* engineered mutation: UniProt Gly401 is Asp401 in the structure (author numbering, label_seq_id 415)

To use another UniProt entry: `scripts/04_protein_sequence.py --uniprot ACCESSION --force`.

### 6. Reference coding sequence

`scripts/05_fetch_cds.py` took ENA BAA07913.1 (D44451.1:662..2107,
*Escherichia coli* strain K12, 1446 nt, codon table 11) by the route
UniProt EMBL cross-reference -> ENA browser API. Its translation
matches UniProt
P0AGG8 (481 residues, start codon
ATG, stop codon TAA).
The strain is the same as that of the structure.

Other CDS records considered:

| record | organism | strain | outcome |
|--------|----------|--------|---------|
| ENA AAA58046.1 | *Escherichia coli str. K-12 substr. MG1655* | K-12 substr. MG1655 | valid |
| ENA AAC76276.1 | *Escherichia coli str. K-12 substr. MG1655* | K-12 substr. MG1655 | valid |
| ENA BAE77287.1 | *Escherichia coli str. K-12 substr. W3110* | K12 substr. W3110 | valid |

To use another record: `scripts/05_fetch_cds.py --accession ACC --force`, `--prefer-strain STRAIN`, or a hand-made
FASTA file with `--cds FILE`.

### 7. The single-nucleotide substitution

`scripts/06_make_snv.py` made candidate 1 (G452R) with
`c.1354G>C`: codon 452 GGT → CGT, a
transversion at position 1 of the codon.
No common restriction site is created or destroyed.
The mutated CDS was re-translated: 1 nucleotide and
1 residue difference(s) from the reference, no internal stop codon. The
student receives it as `student/sequence.fasta`.

Other base changes of the same codon, not used:

| change | codon | gives | type | reason |
|--------|-------|-------|------|--------|
| `c.1354G>A` | AGT | Ser | transition | gives Ser, not Arg |
| `c.1354G>T` | TGT | Cys | transversion | gives Cys, not Arg |
| `c.1355G>A` | GAT | Asp | transition | gives Asp, not Arg |
| `c.1355G>C` | GCT | Ala | transversion | gives Ala, not Arg |
| `c.1355G>T` | GTT | Val | transversion | gives Val, not Arg |
| `c.1356T>A` | GGA | Gly | transversion | synonymous (GGA still encodes Gly) |
| `c.1356T>C` | GGC | Gly | transition | synonymous (GGC still encodes Gly) |
| `c.1356T>G` | GGG | Gly | transversion | synonymous (GGG still encodes Gly) |

### 8. Script runs

| script | last run (UTC) | runs | options set |
|--------|----------------|------|-------------|
| `scripts/00_init.py` | 2026-11-29T10:44:54Z | 1 | pdb=5NJB |
| `scripts/09_make_kit.py` | 2026-11-29T10:44:54Z | 1 | from_candidates=candidates.json, top=8, lang=['all'] |
| `scripts/02_pick_ligand.py` | 2026-11-29T10:44:55Z | 1 | cutoff=4.5 |
| `scripts/03_design_mutation.py` | 2026-11-29T10:44:55Z | 1 | top=10, weights=/home/ivana/academia/teaching/baxter-lite/data/mutation_weights.yaml |
| `scripts/04_protein_sequence.py` | 2026-11-29T10:44:55Z | 1 | min_identity=0.95 |
| `scripts/05_fetch_cds.py` | 2026-11-29T10:44:55Z | 1 | table=11 |
| `scripts/06_make_snv.py` | 2026-11-29T10:44:55Z | 1 | wrap=60 |

## Answer key

The answers follow the order of the tasks on the student slides.

### Task 1 — Gene and species

The sequence is the *tldD* gene of ***Escherichia coli (strain K12)*** (strain K12),
encoding Metalloprotease TldD (UniProt P0AGG8, TLDD_ECOLI).

A nucleotide search with the full sequence should return the reference record ENA
BAA07913.1 (nucleotide record D44451.1) or an identical copy of it as the top hit,
with 99.93% identity over the full 1446 nt: the single mismatch is the
mutation. A protein search with the translation should return P0AGG8 or a close orthologue at
almost 100% identity.

Close homologues that may appear alongside:

* the same gene from other strains of *Escherichia coli (strain K12)*, for example ENA AAA58046.1 (strain K-12 substr. MG1655), ENA AAC76276.1 (strain K-12 substr. MG1655), ENA BAE77287.1 (strain K12 substr. W3110);
* orthologues from related species, typically of the genus *Escherichia*, at lower identity;
* other members of the protein family, which share the fold and often the ligand but have clearly lower identity.

Accept the species when the student cites a hit at (near-)full length and identity; accept a different strain of
the same species.

### Task 2 — Role of the gene product

The gene product is **Metalloprotease TldD** (PDB keywords: metalloprotease, microcin, CcdA, DNA gyrase, hydrolase).
The entry was selected for its link to gyrase.
The structure is described as: *E. coli Microcin-processing metalloprotease TldD/E with actinonin bound*.

`kit.json` holds no description of the protein's function. Read the *Function* section of
[UniProt P0AGG8](https://www.uniprot.org/uniprotkb/P0AGG8/entry) before grading. A good answer names the molecular activity
(what the protein binds or catalyses), places it in the bacterium (pathway, compartment) and says why it matters to
the cell.

### Task 3 — The difference and the protein change

* **Nucleotide:** position **1354** of the CDS, counting the A of the start codon as 1:
  G → C, a transversion. In HGVS notation: `c.1354G>C`.
* **Codon:** codon 452, GGT → CGT (base 1
  of the codon changed).
* **Protein:** glycine → arginine: `p.Gly452Arg` in UniProt and CDS numbering,
  `p.Gly452Arg` in the numbering of the PDB entry.

Gly452 of chain A has the same number in the structure (PDB author numbering), in UniProt P0AGG8 and as codon 452 of the CDS.

### Task 4 — Structure, image and interpretation

**Structure.** PDB entry [5NJB](https://www.rcsb.org/structure/5NJB) (X-RAY DIFFRACTION, 1.50 Å); other
entries of the same protein (5NJ5, 5NJC, 5NJF) serve equally well if they hold the same
ligand.

**Ligand.** ACTINONIN (component BB2, chain A,
residue 502), a known drug
(DrugBank DB04310).

**The contact.** Gly452 of chain A approaches the ligand to
3.65 Å with 5 atom contact(s), buries 1.26 Å² of
the interface, and has a relative solvent accessibility of 0.01.
It makes no hydrogen bond or salt bridge to the ligand: the contact is van der Waals packing.

**What the replacement destroys.** Gly452 of chain A touches the ligand at 3.65 A with 5 atom contacts, is almost completely buried (relative solvent accessibility 0.01) and sits in a tightly packed environment (53 heavy atoms within 6.00 A of its side chain, 96.36% of a full shell). Replacing it by arginine adds 113.30 A^3 of side-chain volume to a shell that has no room for it, so the larger side chain cannot be fitted without pushing the ligand or the surrounding main chain aside, introduces a positive charge into a buried site, where there is no counter-charge to balance it, and buries the polar side chain of arginine against an apolar part of the ligand, where there is nothing to satisfy it.

**The VPR argument.** The replacement changes the pocket that holds BB2.
Because the ligand is a drug, or the protein a resistance determinant, the expected line of reasoning is drug
resistance: a pocket that binds the drug less well lets the bacterium tolerate a higher concentration of it; in an
enzyme that inactivates the drug, a changed pocket can instead widen the range of drugs it turns over.
A complete answer links three things: the residue is at the interface, the replacement breaks the contact named
above, and the weakened or altered binding changes the bacterium's response to the ligand.

**Expected image.** `teacher/show_mutation.pml` (PyMOL) and `teacher/show_mutation.cxc` (ChimeraX) reproduce it: cartoon of the
protein, the ligand in sticks, Gly452Arg highlighted and labelled, polar contacts between the two drawn as dashes.

## Pitfalls and grading hints

* **Numbering.** The residue has the same number,
  452, in the PDB entry, in UniProt and as a CDS codon; numbering should not confuse anyone here.

* **Codon number and nucleotide position.** The change is at nucleotide 1354, in codon
  452. Students often report the codon number (452) as the nucleotide position,
  or the nucleotide position as the residue number. Insist on `c.1354` for the nucleotide and codon
  452 for the residue.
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
shown that p.Gly452Arg occurs in nature or changes virulence, pathogenicity or drug resistance. Say so to
the students once the exercise is over.
