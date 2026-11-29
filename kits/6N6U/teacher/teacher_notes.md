# Teacher notes — kit 6N6U

*Generated 2026-11-29T10:44:56Z by `scripts/07_teacher_notes.py` from `kit.json`. Everything below is taken from that
file; nothing here is new. These notes are for the teacher only and must not be handed to students.*

## Summary

| item                | value |
|---------------------|-------|
| kit id              | 6N6U |
| PDB entry           | [6N6U](https://www.rcsb.org/structure/6N6U) |
| organism            | *Acinetobacter baumannii* |
| strain (reference CDS) | DR25547/96 |
| gene                | *OXA-23* |
| protein             | Beta-lactamase OXA-23 (UniProt [Q9L4P2](https://www.uniprot.org/uniprotkb/Q9L4P2/entry), BLO23_ACIBA) |
| ligand              | ID1 — Imipenem |
| nucleotide change   | `c.652G>C` |
| protein change      | `p.Gly218Arg` (UniProt numbering); `p.Gly218Arg` (PDB author numbering) |
| origin of the mutation | invented (structural heuristic) |

## How this kit was made

Each stage below names the script that took the decision and the option that changes it. Re-running a stage with
`--force` replaces its block in `kit.json`; the stages after it must then be re-run as well.

### 1. Choice of the PDB entry

The entry was found by `scripts/01_find_candidates.py`, search pass A, with a candidate
score of 8.50.

* Title: OXA-23 mutant F110A/M221A low pH form imipenem complex
* Keywords: carbapenemase, antibiotic resistance, mutant, HYDROLASE
* Method: X-RAY DIFFRACTION, resolution 1.55 Å
* VPR themes confirmed in the entry: antibiotic resistance, beta-lactamase, carbapenemase
* Mutation described in the entry: F110A/M221A (from pdbx_mutation)
* Other entries of the same protein: 6N6V, 6N6T, 4K0X, 9ZOU, 9ZOV, 9NSX, 9NT0, 9ZOS, 9ZOR, 9NSY, 9ZOW, 9ZOT, 9NSZ, 4JF5, 4JF4, 7T7F, 7T7E, 7T7G, 7T7D, 9NSW, 9ZOQ, 9ZOP, 4JF6

Score contributions:

* `+3.50 VPR theme: antibiotic resistance, beta-lactamase, carbapenemase`
* `+3.00 described mutation (pdbx_mutation): F110A/M221A`
* `+1.00 ligand: ID1`
* `+0.50 wwPDB ligand of interest: ID1`
* `+0.50 resolution 1.55 A`

To use a different entry, pick another record from `candidates.json` (or tune the search with the options of
`scripts/01_find_candidates.py`) and build a new kit from it.

### 2. Ligand

`scripts/02_pick_ligand.py` read biological assembly 1 of the structure, chain
A (Beta-lactamase), and chose **ID1 A:301**
(Imipenem, C12 H19 N3 O4 S) with a score of 11.75: 20 heavy atoms,
11 contacting residues, 65.00% buried.

Score contributions of the chosen ligand:

* `+2.00 20 heavy atoms`
* `+1.00 half buried, 65.26%`
* `+1.65 11 contacting residues`
* `+2.10 buried area 526.22 A^2`
* `+3.00 annotated as subject of investigation`
* `+2.00 contacts UniProt active site, binding site residues (label_seq_id 49, 52, 96, 187, 189, 229)`

Rejected ligands:

| ligand | where | name | reason for rejection |
|--------|-------|------|----------------------|
| HOH | — | water | solvent (water) |

To choose a different ligand or chain: `scripts/02_pick_ligand.py <kit_dir> --list` shows every candidate,
`--ligand COMP_OR_ENTITY` and `--chain CHAIN` force the choice, `--cutoff` (here 4.50 Å)
sets the contact distance.

### 3. Interface residues

Residues of chain A within 4.50 Å of the ligand, in PDB author
numbering. The mutated residue is in bold.

| residue | closest approach (Å) | atom contacts | buried area (Å²) | hydrogen bond | salt bridge | relative solvent accessibility |
|---------|----------------------|---------------|------------------|---------------|-------------|--------------------------------|
| Ala78 | 3.46 | 5 | 0.00 | no | no | 0.00 |
| Ser79 | 1.42 | 20 | 39.06 | yes | no | 0.26 |
| Lys82 | 4.40 | 1 | 10.97 | no | no | 0.12 |
| Ser126 | 3.58 | 4 | 34.09 | no | no | 0.66 |
| Leu166 | 3.65 | 3 | 18.87 | no | no | 0.31 |
| Thr217 | 3.05 | 8 | 11.16 | yes | no | 0.33 |
| **Gly218** | 3.30 | 9 | 1.26 | yes | no | 0.01 |
| Trp219 | 2.93 | 38 | 57.06 | yes | no | 0.23 |
| Ala221 | 3.45 | 1 | 16.35 | no | no | 0.40 |
| Ala256 | 4.30 | 1 | 6.29 | no | no | 0.42 |
| Arg259 | 2.70 | 9 | 11.39 | yes | yes | 0.06 |

### 4. Mutation candidates

`scripts/03_design_mutation.py` scored every interface residue and replacement with the weights in
`data/mutation_weights.yaml` and kept the best 10.
`scripts/06_make_snv.py` then took the first candidate that a single base change of the reference CDS can produce.
Labels are in PDB author numbering, `p.` notation in UniProt numbering.

| rank | label | `p.` | score | score components | outcome |
|------|-------|------|-------|------------------|---------|
| 1 | M221A | `p.Met221Ala` | 2.32 | known vpr 2.50; weak contact -1.00; cavity creation 0.53; polarity change 0.29 | discarded: needs 2 nucleotide changes (ATG Met -> Ala) |
| 2 | G218R | `p.Gly218Arg` | 7.22 | steric clash 3.40; charge change 2.39; polarity change 1.43 | **chosen** |
| 3 | R259P | `p.Arg259Pro` | 7.18 | proline introduction 3.00; polarity change 1.40; charge change 1.35; hydrogen bond loss 0.75; cavity creation 0.68 | not needed (a higher-ranked candidate was reachable) |
| 4 | G218K | `p.Gly218Lys` | 7.07 | steric clash 3.25; charge change 2.39; polarity change 1.43 | not needed (a higher-ranked candidate was reachable) |
| 5 | A78R | `p.Ala78Arg` | 6.47 | charge change 2.40; steric clash 2.27; polarity change 1.80 | not needed (a higher-ranked candidate was reachable) |
| 6 | G218H | `p.Gly218His` | 6.43 | steric clash 2.79; charge change 2.39; polarity change 1.25 | not needed (a higher-ranked candidate was reachable) |
| 7 | A78K | `p.Ala78Lys` | 6.34 | charge change 2.40; steric clash 2.14; polarity change 1.80 | not needed (a higher-ranked candidate was reachable) |
| 8 | G218E | `p.Gly218Glu` | 6.17 | charge change 2.39; steric clash 2.35; polarity change 1.43 | not needed (a higher-ranked candidate was reachable) |
| 9 | S79P | `p.Ser79Pro` | 5.79 | proline introduction 3.00; hydrogen bond loss 1.35; polarity change 0.94; steric clash 0.50 | not needed (a higher-ranked candidate was reachable) |
| 10 | A78H | `p.Ala78His` | 5.75 | charge change 2.40; steric clash 1.73; polarity change 1.62 | not needed (a higher-ranked candidate was reachable) |

* **M221A** (discarded): Met221 of chain A touches the ligand at 3.45 A with 1 atom contact, is solvent-exposed (relative solvent accessibility 0.40) and sits in a moderately packed environment (31 heavy atoms within 6.00 A of its side chain, 56.36% of a full shell). The entry itself carries the alanine of the published mutant at this position, so the environment described here is the mutant's. Replacing it by alanine takes 74.30 A^3 of side-chain volume out of a buried site, leaving a cavity and losing the contact surface the methionine makes with the ligand, and replaces a polar side chain by the apolar one of alanine, which cannot take over its part of the interface. The score is reduced because the residue barely touches the ligand (1 atom contact, closest approach 3.45 A). This substitution is on record rather than invented: candidate block (pdbx_mutation): F110A/M221A.
* **G218R** (chosen): Gly218 of chain A touches the ligand at 3.30 A with 9 atom contacts, is almost completely buried (relative solvent accessibility 0.01) and sits in a tightly packed environment (60 heavy atoms within 6.00 A of its side chain, 100.00% of a full shell). Replacing it by arginine adds 113.30 A^3 of side-chain volume to a shell that has no room for it, so the larger side chain cannot be fitted without pushing the ligand or the surrounding main chain aside, introduces a positive charge into a buried site, where there is no counter-charge to balance it, and buries the polar side chain of arginine at the interface, where there is nothing to satisfy it.

To change the choice: edit the weights file and re-run `scripts/03_design_mutation.py --force`; force a residue and
replacement with `scripts/03_design_mutation.py --residue AUTH_NUM --to AA`; or take another ranked candidate with
`scripts/06_make_snv.py --pick N --force`.

### 5. Protein sequence and residue numbering

`scripts/04_protein_sequence.py` took UniProt Q9L4P2 (BLO23_ACIBA,
reviewed) as the reference protein, from mmCIF _struct_ref.
The SEQRES sequence of chain A aligns to it with 99.17% identity
over 242 columns, covering 88.64% of
UniProt.

Differences between the structure and UniProt:

* N-terminal not in construct: UniProt 1-31 (31 residues) is not part of the deposited construct
* N-terminal expression tag: SEQRES A (label_seq_id 1, author 31) is not in UniProt Q9L4P2
* unresolved internal loop: label_seq_id 73-84, author 103-114, UniProt 103-114 (12 residues) have no coordinates
* engineered mutation: UniProt Phe110 is Ala110 in the structure (author numbering, label_seq_id 80)
* engineered mutation: UniProt Met221 is Ala221 in the structure (author numbering, label_seq_id 191)

To use another UniProt entry: `scripts/04_protein_sequence.py --uniprot ACCESSION --force`.

### 6. Reference coding sequence

`scripts/05_fetch_cds.py` took ENA AAV65289.1 (AY795964.1:86..907,
*Acinetobacter baumannii* strain DR25547/96, 822 nt, codon table 11) by the route
UniProt EMBL cross-reference -> ENA browser API. Its translation
matches UniProt
Q9L4P2 (273 residues, start codon
ATG, stop codon TAA).
The strain of the CDS could not be compared with that of the structure.

* the strain of the CDS or of the structure is unknown; no strain comparison was possible

Other CDS records considered:

| record | organism | strain | outcome |
|--------|----------|--------|---------|
| ENA ABK34775.1 | *Acinetobacter baumannii* | 17368 | valid |
| ENA ABL67479.1 | *Acinetobacter baumannii* | AcKOU1 | valid |
| ENA ABN41471.1 | *Acinetobacter baumannii* | — | valid |
| ENA ABO42039.1 | *Acinetobacter baumannii* | WM99c (99-153-2357) | valid |
| ENA ABP87782.1 | *Acinetobacter baumannii* | — | valid |
| ENA ABU24822.1 | *Acinetobacter baumannii* | 11 | valid |
| ENA ACC97561.1 | *Acinetobacter baumannii* | AB017 | valid |
| ENA ACF35045.1 | *Acinetobacter baumannii* | U437 | valid |
| ENA ACH73006.1 | *Acinetobacter baumannii* | AC0045 | valid |
| ENA ACR84315.1 | *Acinetobacter baumannii* | SC0701 | valid |
| ENA ACS14785.1 | *Acinetobacter baumannii* | 60 | valid |
| ENA ACV74404.1 | *Acinetobacter baumannii* | Ab08-ColR | valid |
| ENA ACW65151.1 | *Acinetobacter baumannii* | 6AB15 | valid |
| ENA ACZ71261.1 | *Acinetobacter baumannii* | HKU1 | valid |
| ENA ADA70728.1 | *Acinetobacter baumannii* | 614 | valid |
| ENA ADI24453.1 | *Acinetobacter baumannii* | HKU 1E6 | valid |
| ENA ADT82731.1 | *Acinetobacter baumannii* | OXA-23 clone 1 | valid |
| ENA AEO37447.1 | *Acinetobacter baumannii* | D36 | valid |
| ENA AER61540.1 | *Acinetobacter baumannii* | NB09A4 | valid |
| ENA AFV47996.1 | *Acinetobacter baumannii* | K51-74 | valid |
| ENA AHM95286.1 | *Acinetobacter baumannii* | A85 | valid |
| ENA AIZ49290.1 | *Acinetobacter baumannii* | D46 | valid |
| ENA AJF79934.1 | *Acinetobacter baumannii* | A221 | valid |
| ENA AJG42107.1 | *Acinetobacter baumannii* | ST765 | valid |
| ENA AKA30333.1 | *Acinetobacter baumannii* | AB5075-UW | valid |
| ENA AKH45594.1 | *Acinetobacter baumannii* | 08325850 | valid |
| ENA AWK92615.2 | *Acinetobacter baumannii* | 15-0581 | valid |
| ENA AWK92628.2 | *Acinetobacter baumannii* | 15-1064 | valid |
| ENA CAB69042.1 | *Acinetobacter baumannii* | 6B92 | valid |
| ENA CDL67228.1 | *Acinetobacter baumannii* | FMV6475/09 | valid |
| ENA EGY2379345.1 | *Acinetobacter baumannii* | 2018HL-00813 | valid |
| ENA EGY2379426.1 | *Acinetobacter baumannii* | 2018HL-00813 | valid |
| ENA KAA9216646.1 | *Acinetobacter baumannii* | FDA-CDC-AR_0275 | valid |
| ENA KZA16122.1 | *Acinetobacter baumannii* | AB2828 | valid |
| ENA MBD0221924.1 | *Acinetobacter baumannii* | A86 | valid |
| ENA MQR51776.1 | *Acinetobacter baumannii* | ABS103 | valid |
| ENA MVM93964.1 | *Acinetobacter baumannii* | Ac576 | valid |
| ENA NDW43288.1 | *Acinetobacter baumannii* | SP816 | valid |
| ENA OIG71373.1 | *Acinetobacter baumannii* | XH647 | valid |
| ENA OWK64749.1 | *Acinetobacter baumannii* | AB360 | valid |
| ENA PQL85941.1 | *Acinetobacter baumannii* | ZQ9 | valid |
| ENA PRN27734.1 | *Acinetobacter baumannii* | KUFAR57 | valid |
| ENA QTK43295.1 | *Acinetobacter baumannii* | KSK6 | valid |
| ENA RSR60918.1 | *Acinetobacter baumannii* | TG28175 | valid |
| ENA SSI73996.1 | *Acinetobacter baumannii* | 4300STDY6542375 | valid |
| ENA SST34561.1 | *Acinetobacter baumannii* | 4300STDY7045823 | valid |
| ENA TPU72411.1 | *Acinetobacter baumannii* | MRSN14427 | valid |
| ENA UZG61382.1 | *Acinetobacter baumannii* | RBH2 | valid |
| ENA UZG62174.1 | *Acinetobacter baumannii* | RBH2 | valid |
| ENA UZG64349.1 | *Acinetobacter baumannii* | RBH2 | valid |
| ENA UZG64571.1 | *Acinetobacter baumannii* | RBH2 | valid |
| ENA RTQ67601.1 | *Acinetobacter baumannii* | AB3 | valid |

To use another record: `scripts/05_fetch_cds.py --accession ACC --force`, `--prefer-strain STRAIN`, or a hand-made
FASTA file with `--cds FILE`.

### 7. The single-nucleotide substitution

`scripts/06_make_snv.py` made candidate 2 (G218R) with
`c.652G>C`: codon 218 GGT → CGT, a
transversion at position 1 of the codon.
No common restriction site is created or destroyed.
The mutated CDS was re-translated: 1 nucleotide and
1 residue difference(s) from the reference, no internal stop codon. The
student receives it as `student/sequence.fasta`.

Higher-ranked candidates that a single base change cannot make:

* rank 1, M221A: needs 2 nucleotide changes (ATG Met -> Ala)

Other base changes of the same codon, not used:

| change | codon | gives | type | reason |
|--------|-------|-------|------|--------|
| `c.652G>A` | AGT | Ser | transition | gives Ser, not Arg |
| `c.652G>T` | TGT | Cys | transversion | gives Cys, not Arg |
| `c.653G>A` | GAT | Asp | transition | gives Asp, not Arg |
| `c.653G>C` | GCT | Ala | transversion | gives Ala, not Arg |
| `c.653G>T` | GTT | Val | transversion | gives Val, not Arg |
| `c.654T>A` | GGA | Gly | transversion | synonymous (GGA still encodes Gly) |
| `c.654T>C` | GGC | Gly | transition | synonymous (GGC still encodes Gly) |
| `c.654T>G` | GGG | Gly | transversion | synonymous (GGG still encodes Gly) |

### 8. Script runs

| script | last run (UTC) | runs | options set |
|--------|----------------|------|-------------|
| `scripts/00_init.py` | 2026-11-29T10:44:56Z | 1 | pdb=6N6U |
| `scripts/09_make_kit.py` | 2026-11-29T10:44:56Z | 1 | from_candidates=candidates.json, top=8, lang=['all'] |
| `scripts/02_pick_ligand.py` | 2026-11-29T10:44:56Z | 1 | cutoff=4.5 |
| `scripts/03_design_mutation.py` | 2026-11-29T10:44:56Z | 1 | top=10, weights=/home/ivana/academia/teaching/baxter-lite/data/mutation_weights.yaml |
| `scripts/04_protein_sequence.py` | 2026-11-29T10:44:56Z | 1 | min_identity=0.95 |
| `scripts/05_fetch_cds.py` | 2026-11-29T10:44:56Z | 1 | table=11 |
| `scripts/06_make_snv.py` | 2026-11-29T10:44:56Z | 1 | wrap=60 |

## Answer key

The answers follow the order of the tasks on the student slides.

### Task 1 — Gene and species

The sequence is the *OXA-23* gene of ***Acinetobacter baumannii*** (strain DR25547/96),
encoding Beta-lactamase OXA-23 (UniProt Q9L4P2, BLO23_ACIBA).

A nucleotide search with the full sequence should return the reference record ENA
AAV65289.1 (nucleotide record AY795964.1) or an identical copy of it as the top hit,
with 99.88% identity over the full 822 nt: the single mismatch is the
mutation. A protein search with the translation should return Q9L4P2 or a close orthologue at
almost 100% identity.

Close homologues that may appear alongside:

* the same gene from other strains of *Acinetobacter baumannii*, for example ENA ABK34775.1 (strain 17368), ENA ABL67479.1 (strain AcKOU1), ENA ABN41471.1 (strain —), ENA ABO42039.1 (strain WM99c (99-153-2357)), ENA ABP87782.1 (strain —), ENA ABU24822.1 (strain 11), ENA ACC97561.1 (strain AB017), ENA ACF35045.1 (strain U437), ENA ACH73006.1 (strain AC0045), ENA ACR84315.1 (strain SC0701), ENA ACS14785.1 (strain 60), ENA ACV74404.1 (strain Ab08-ColR), ENA ACW65151.1 (strain 6AB15), ENA ACZ71261.1 (strain HKU1), ENA ADA70728.1 (strain 614), ENA ADI24453.1 (strain HKU 1E6), ENA ADT82731.1 (strain OXA-23 clone 1), ENA AEO37447.1 (strain D36), ENA AER61540.1 (strain NB09A4), ENA AFV47996.1 (strain K51-74), ENA AHM95286.1 (strain A85), ENA AIZ49290.1 (strain D46), ENA AJF79934.1 (strain A221), ENA AJG42107.1 (strain ST765), ENA AKA30333.1 (strain AB5075-UW), ENA AKH45594.1 (strain 08325850), ENA AWK92615.2 (strain 15-0581), ENA AWK92628.2 (strain 15-1064), ENA CAB69042.1 (strain 6B92), ENA CDL67228.1 (strain FMV6475/09), ENA EGY2379345.1 (strain 2018HL-00813), ENA EGY2379426.1 (strain 2018HL-00813), ENA KAA9216646.1 (strain FDA-CDC-AR_0275), ENA KZA16122.1 (strain AB2828), ENA MBD0221924.1 (strain A86), ENA MQR51776.1 (strain ABS103), ENA MVM93964.1 (strain Ac576), ENA NDW43288.1 (strain SP816), ENA OIG71373.1 (strain XH647), ENA OWK64749.1 (strain AB360), ENA PQL85941.1 (strain ZQ9), ENA PRN27734.1 (strain KUFAR57), ENA QTK43295.1 (strain KSK6), ENA RSR60918.1 (strain TG28175), ENA SSI73996.1 (strain 4300STDY6542375), ENA SST34561.1 (strain 4300STDY7045823), ENA TPU72411.1 (strain MRSN14427), ENA UZG61382.1 (strain RBH2), ENA UZG62174.1 (strain RBH2), ENA UZG64349.1 (strain RBH2), ENA UZG64571.1 (strain RBH2), ENA RTQ67601.1 (strain AB3);
* orthologues from related species, typically of the genus *Acinetobacter*, at lower identity;
* other members of the protein family, which share the fold and often the ligand but have clearly lower identity.

Accept the species when the student cites a hit at (near-)full length and identity; accept a different strain of
the same species.

### Task 2 — Role of the gene product

The gene product is **Beta-lactamase OXA-23** (PDB keywords: carbapenemase, antibiotic resistance, mutant, HYDROLASE).
The entry was selected for its link to antibiotic resistance, beta-lactamase, carbapenemase.
The structure is described as: *OXA-23 mutant F110A/M221A low pH form imipenem complex*.

`kit.json` holds no description of the protein's function. Read the *Function* section of
[UniProt Q9L4P2](https://www.uniprot.org/uniprotkb/Q9L4P2/entry) before grading. A good answer names the molecular activity
(what the protein binds or catalyses), places it in the bacterium (pathway, compartment) and says why it matters to
the cell.

### Task 3 — The difference and the protein change

* **Nucleotide:** position **652** of the CDS, counting the A of the start codon as 1:
  G → C, a transversion. In HGVS notation: `c.652G>C`.
* **Codon:** codon 218, GGT → CGT (base 1
  of the codon changed).
* **Protein:** glycine → arginine: `p.Gly218Arg` in UniProt and CDS numbering,
  `p.Gly218Arg` in the numbering of the PDB entry.

Gly218 of chain A has the same number in the structure (PDB author numbering), in UniProt Q9L4P2 and as codon 218 of the CDS.

### Task 4 — Structure, image and interpretation

**Structure.** PDB entry [6N6U](https://www.rcsb.org/structure/6N6U) (X-RAY DIFFRACTION, 1.55 Å); other
entries of the same protein (6N6V, 6N6T, 4K0X, 9ZOU, 9ZOV, 9NSX, 9NT0, 9ZOS, 9ZOR, 9NSY, 9ZOW, 9ZOT, 9NSZ, 4JF5, 4JF4, 7T7F, 7T7E, 7T7G, 7T7D, 9NSW, 9ZOQ, 9ZOP, 4JF6) serve equally well if they hold the same
ligand.

**Ligand.** Imipenem (component ID1, chain A,
residue 301).

**The contact.** Gly218 of chain A approaches the ligand to
3.30 Å with 9 atom contact(s), buries 1.26 Å² of
the interface, and has a relative solvent accessibility of 0.01.
It makes a hydrogen bond to the ligand.

**What the replacement destroys.** Gly218 of chain A touches the ligand at 3.30 A with 9 atom contacts, is almost completely buried (relative solvent accessibility 0.01) and sits in a tightly packed environment (60 heavy atoms within 6.00 A of its side chain, 100.00% of a full shell). Replacing it by arginine adds 113.30 A^3 of side-chain volume to a shell that has no room for it, so the larger side chain cannot be fitted without pushing the ligand or the surrounding main chain aside, introduces a positive charge into a buried site, where there is no counter-charge to balance it, and buries the polar side chain of arginine at the interface, where there is nothing to satisfy it.

**The VPR argument.** The replacement changes the pocket that holds ID1.
Because the ligand is a drug, or the protein a resistance determinant, the expected line of reasoning is drug
resistance: a pocket that binds the drug less well lets the bacterium tolerate a higher concentration of it; in an
enzyme that inactivates the drug, a changed pocket can instead widen the range of drugs it turns over.
A complete answer links three things: the residue is at the interface, the replacement breaks the contact named
above, and the weakened or altered binding changes the bacterium's response to the ligand.

**Expected image.** `teacher/show_mutation.pml` (PyMOL) and `teacher/show_mutation.cxc` (ChimeraX) reproduce it: cartoon of the
protein, the ligand in sticks, Gly218Arg highlighted and labelled, polar contacts between the two drawn as dashes.

## Pitfalls and grading hints

* **Numbering.** The residue has the same number,
  218, in the PDB entry, in UniProt and as a CDS codon; numbering should not confuse anyone here.

* **Codon number and nucleotide position.** The change is at nucleotide 652, in codon
  218. Students often report the codon number (218) as the nucleotide position,
  or the nucleotide position as the residue number. Insist on `c.652` for the nucleotide and codon
  218 for the residue.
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
shown that p.Gly218Arg occurs in nature or changes virulence, pathogenicity or drug resistance. Say so to
the students once the exercise is over.
