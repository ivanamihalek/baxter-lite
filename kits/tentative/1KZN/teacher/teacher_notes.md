# Teacher notes — kit 1KZN

*Generated 2026-11-29T09:12:27Z by `scripts/07_teacher_notes.py` from `kit.json`. Everything below is taken from that
file; nothing here is new. These notes are for the teacher only and must not be handed to students.*

## Summary

| item                | value |
|---------------------|-------|
| kit id              | 1KZN |
| PDB entry           | [1KZN](https://www.rcsb.org/structure/1KZN) |
| organism            | *Escherichia coli (strain K12)* |
| strain (reference CDS) | K12 |
| gene                | *gyrB* |
| protein             | DNA gyrase subunit B (UniProt [P0AES6](https://www.uniprot.org/uniprotkb/P0AES6/entry), GYRB_ECOLI) |
| ligand              | CBN — CLOROBIOCIN |
| nucleotide change   | `c.229G>C` |
| protein change      | `p.Gly77Arg` (UniProt numbering); `p.Gly77Arg` (PDB author numbering) |
| origin of the mutation | invented (structural heuristic) |

## How this kit was made

Each stage below names the script that took the decision and the option that changes it. Re-running a stage with
`--force` replaces its block in `kit.json`; the stages after it must then be re-run as well.

### 1. Choice of the PDB entry

`kit.json` has no `candidate` block: the entry 1KZN was given by hand to `scripts/00_init.py`, not found by
`scripts/01_find_candidates.py`. There is no search record to report.

### 2. Ligand

`scripts/02_pick_ligand.py` read biological assembly 1 of the structure, chain
A (DNA GYRASE SUBUNIT B), and chose **CBN A:1**
(CLOROBIOCIN, C35 H37 Cl N2 O11) with a score of 12.50: 49 heavy atoms,
20 contacting residues, 64.00% buried.

Score contributions of the chosen ligand:

* `+3.00 49 heavy atoms`
* `+1.00 half buried, 63.65%`
* `+2.00 20 contacting residues`
* `+3.00 buried area 983.79 A^2`
* `+1.50 DrugBank DB03966`
* `+2.00 contacts UniProt active site, binding site residues (label_seq_id 29, 33, 81, 106)`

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
| Val43 | 3.78 | 4 | 9.78 | no | no | 0.06 |
| Asn46 | 2.76 | 31 | 52.60 | yes | no | 0.36 |
| Ala47 | 3.88 | 9 | 8.69 | no | no | 0.07 |
| Asp49 | 3.83 | 2 | 13.13 | no | no | 0.49 |
| Glu50 | 3.33 | 19 | 32.26 | yes | no | 0.16 |
| Val71 | 3.12 | 5 | 5.86 | no | no | 0.04 |
| Gln72 | 4.00 | 3 | 0.00 | no | no | 0.33 |
| Asp73 | 2.81 | 13 | 8.93 | yes | no | 0.15 |
| Arg76 | 3.44 | 37 | 49.03 | no | no | 0.40 |
| **Gly77** | 3.20 | 4 | 5.75 | no | no | 0.06 |
| Ile78 | 3.60 | 14 | 33.96 | no | no | 0.17 |
| Pro79 | 3.69 | 30 | 62.90 | no | no | 0.40 |
| Ala86 | 4.01 | 2 | 22.50 | no | no | 0.36 |
| Ile90 | 3.59 | 7 | 47.80 | no | no | 0.38 |
| Met91 | 4.19 | 1 | 2.52 | no | no | 0.01 |
| Val120 | 4.00 | 2 | 9.94 | no | no | 0.08 |
| Arg136 | 2.96 | 11 | 26.20 | yes | no | 0.23 |
| Thr165 | 3.08 | 15 | 22.77 | no | no | 0.15 |
| Met166 | 4.37 | 2 | 0.00 | no | no | 0.15 |
| Val167 | 4.19 | 1 | 7.55 | no | no | 0.05 |

### 4. Mutation candidates

`scripts/03_design_mutation.py` scored every interface residue and replacement with the weights in
`data/mutation_weights.yaml` and kept the best 3.
`scripts/06_make_snv.py` then took the first candidate that a single base change of the reference CDS can produce.
Labels are in PDB author numbering, `p.` notation in UniProt numbering.

| rank | label | `p.` | score | score components | outcome |
|------|-------|------|-------|------------------|---------|
| 1 | G77R | `p.Gly77Arg` | 7.64 | steric clash 3.21; charge change 2.33; polarity change 2.10 | **chosen** |
| 2 | G77K | `p.Gly77Lys` | 7.51 | steric clash 3.08; charge change 2.33; polarity change 2.10 | not needed (a higher-ranked candidate was reachable) |
| 3 | E50P | `p.Glu50Pro` | 7.43 | proline introduction 3.00; hydrogen bond loss 1.50; charge change 1.35; polarity change 1.32; cavity creation 0.26 | not needed (a higher-ranked candidate was reachable) |

* **G77R** (chosen): Gly77 of chain A touches the ligand at 3.20 A with 4 atom contacts, is almost completely buried (relative solvent accessibility 0.06) and sits in a tightly packed environment (52 heavy atoms within 6.00 A of its side chain, 94.55% of a full shell). Replacing it by arginine adds 113.30 A^3 of side-chain volume to a shell that has no room for it, so the larger side chain cannot be fitted without pushing the ligand or the surrounding main chain aside, introduces a positive charge into a buried site, where there is no counter-charge to balance it, and buries the polar side chain of arginine against an apolar part of the ligand, where there is nothing to satisfy it.

To change the choice: edit the weights file and re-run `scripts/03_design_mutation.py --force`; force a residue and
replacement with `scripts/03_design_mutation.py --residue AUTH_NUM --to AA`; or take another ranked candidate with
`scripts/06_make_snv.py --pick N --force`.

### 5. Protein sequence and residue numbering

`scripts/04_protein_sequence.py` took UniProt P0AES6 (GYRB_ECOLI,
reviewed) as the reference protein, from mmCIF _struct_ref.
UniProt P06982 is inactive (demerged; replaced by P0AES6, P0AES7, P0AES8); P0AES6 (GYRB_ECOLI, Escherichia coli (strain K12)) chosen, as the replacement whose sequence agrees best with the SEQRES (identity 100.00%).
The SEQRES sequence of chain A aligns to it with 100.00% identity
over 205 columns, covering 25.50% of
UniProt.

Differences between the structure and UniProt:

* N-terminal not in construct: UniProt 1-14 (14 residues) is not part of the deposited construct
* unresolved internal loop: label_seq_id 69-72, author 82A-82D, UniProt 83-86 (4 residues) have no coordinates
* unresolved internal loop: label_seq_id 87-101, author 101-115, UniProt 101-115 (15 residues) have no coordinates
* C-terminal not in construct: UniProt 220-804 (585 residues) is not part of the deposited construct

Cross-checks that disagreed with the alignment (the alignment was used):

* _struct_ref_seq puts label_seq_id 1 at UniProt 14; the alignment puts it at 15
* _struct_ref_seq puts label_seq_id 205 at UniProt 218; the alignment puts it at 219

To use another UniProt entry: `scripts/04_protein_sequence.py --uniprot ACCESSION --force`.

### 6. Reference coding sequence

`scripts/05_fetch_cds.py` took ENA CAA27871.1 (X04341.1:1180..3594,
*Escherichia coli* strain K12, 2415 nt, codon table 11) by the route
UniProt EMBL cross-reference -> ENA browser API. Its translation
matches UniProt
P0AES6 (804 residues, start codon
ATG, stop codon TAA).
The strain is the same as that of the structure.

Other CDS records considered:

| record | organism | strain | outcome |
|--------|----------|--------|---------|
| ENA BAA20341.1 | *Escherichia coli* | K-12 | rejected: the translation differs from UniProt P0AES6 at 3 of the compared positions: 436 R->G (codon GGT), 759 S->R (codon CGT), 760 R->C (codon TGT) [UniProt numbering, UniProt->translation] |
| ENA AAA62050.1 | *Escherichia coli* | — | rejected: the CDS contains characters other than A, C, G, T: S |
| ENA AAT48201.1 | *Escherichia coli str. K-12 substr. MG1655* | K-12 substr. MG1655 | valid |
| ENA BAE77595.1 | *Escherichia coli str. K-12 substr. W3110* | K12 substr. W3110 | valid |
| ENA AAA23949.1 | *Escherichia coli* | — | rejected: the record marks the CDS M15548.1:111..179 as partial |

To use another record: `scripts/05_fetch_cds.py --accession ACC --force`, `--prefer-strain STRAIN`, or a hand-made
FASTA file with `--cds FILE`.

### 7. The single-nucleotide substitution

`scripts/06_make_snv.py` made candidate 1 (G77R) with
`c.229G>C`: codon 77 GGC → CGC, a
transversion at position 1 of the codon.
No common restriction site is created or destroyed.
The mutated CDS was re-translated: 1 nucleotide and
1 residue difference(s) from the reference, no internal stop codon. The
student receives it as `student/sequence.fasta`.

Other base changes of the same codon, not used:

| change | codon | gives | type | reason |
|--------|-------|-------|------|--------|
| `c.229G>A` | AGC | Ser | transition | gives Ser, not Arg |
| `c.229G>T` | TGC | Cys | transversion | gives Cys, not Arg |
| `c.230G>A` | GAC | Asp | transition | gives Asp, not Arg |
| `c.230G>C` | GCC | Ala | transversion | gives Ala, not Arg |
| `c.230G>T` | GTC | Val | transversion | gives Val, not Arg |
| `c.231C>A` | GGA | Gly | transversion | synonymous (GGA still encodes Gly) |
| `c.231C>G` | GGG | Gly | transversion | synonymous (GGG still encodes Gly) |
| `c.231C>T` | GGT | Gly | transition | synonymous (GGT still encodes Gly) |

### 8. Script runs

| script | last run (UTC) | runs | options set |
|--------|----------------|------|-------------|
| `scripts/00_init.py` | 2026-11-28T21:29:01Z | 1 | pdb=1KZN |
| `scripts/02_pick_ligand.py` | 2026-11-28T21:29:01Z | 1 | cutoff=4.5 |
| `scripts/03_design_mutation.py` | 2026-11-28T21:46:33Z | 6 | top=3, weights=/home/ivana/academia/teaching/baxter-lite/data/mutation_weights.yaml, force=True |
| `scripts/04_protein_sequence.py` | 2026-11-28T22:23:16Z | 3 | min_identity=0.95, force=True |
| `scripts/05_fetch_cds.py` | 2026-11-28T23:37:44Z | 3 | table=11, force=True |
| `scripts/06_make_snv.py` | 2026-11-29T00:20:05Z | 4 | wrap=60, force=True |
| `scripts/07_teacher_notes.py` | 2026-11-29T09:10:10Z | 2 | render=True, template=/home/ivana/academia/teaching/baxter-lite/templates/teacher_notes.md.j2, force=True |

## Answer key

The answers follow the order of the tasks on the student slides.

### Task 1 — Gene and species

The sequence is the *gyrB* gene of ***Escherichia coli (strain K12)*** (strain K12),
encoding DNA gyrase subunit B (UniProt P0AES6, GYRB_ECOLI).

A nucleotide search with the full sequence should return the reference record ENA
CAA27871.1 (nucleotide record X04341.1) or an identical copy of it as the top hit,
with 99.96% identity over the full 2415 nt: the single mismatch is the
mutation. A protein search with the translation should return P0AES6 or a close orthologue at
almost 100% identity.

Close homologues that may appear alongside:

* the same gene from other strains of *Escherichia coli (strain K12)*, for example ENA BAA20341.1 (strain K-12), ENA AAA62050.1 (strain —), ENA AAT48201.1 (strain K-12 substr. MG1655), ENA BAE77595.1 (strain K12 substr. W3110), ENA AAA23949.1 (strain —);
* orthologues from related species, typically of the genus *Escherichia*, at lower identity;
* other members of the protein family, which share the fold and often the ligand but have clearly lower identity.

Accept the species when the student cites a hit at (near-)full length and identity; accept a different strain of
the same species.

### Task 2 — Role of the gene product

The gene product is **DNA gyrase subunit B**.

`kit.json` holds no description of the protein's function. Read the *Function* section of
[UniProt P0AES6](https://www.uniprot.org/uniprotkb/P0AES6/entry) before grading. A good answer names the molecular activity
(what the protein binds or catalyses), places it in the bacterium (pathway, compartment) and says why it matters to
the cell.

### Task 3 — The difference and the protein change

* **Nucleotide:** position **229** of the CDS, counting the A of the start codon as 1:
  G → C, a transversion. In HGVS notation: `c.229G>C`.
* **Codon:** codon 77, GGC → CGC (base 1
  of the codon changed).
* **Protein:** glycine → arginine: `p.Gly77Arg` in UniProt and CDS numbering,
  `p.Gly77Arg` in the numbering of the PDB entry.

Gly77 of chain A has the same number in the structure (PDB author numbering), in UniProt P0AES6 and as codon 77 of the CDS. The author numbering of this chain is not a plain shift of UniProt (author minus UniProt is +0, -4; 1 stretch(es) of author numbers skipped; insertion codes 82A, 82B, 82C, 82D): the mark of a family-specific reference numbering, which gives equivalent residues of related proteins the same number.

### Task 4 — Structure, image and interpretation

**Structure.** PDB entry [1KZN](https://www.rcsb.org/structure/1KZN).

**Ligand.** CLOROBIOCIN (component CBN, chain A,
residue 1), a known drug
(DrugBank DB03966).

**The contact.** Gly77 of chain A approaches the ligand to
3.20 Å with 4 atom contact(s), buries 5.75 Å² of
the interface, and has a relative solvent accessibility of 0.06.
It makes no hydrogen bond or salt bridge to the ligand: the contact is van der Waals packing.

**What the replacement destroys.** Gly77 of chain A touches the ligand at 3.20 A with 4 atom contacts, is almost completely buried (relative solvent accessibility 0.06) and sits in a tightly packed environment (52 heavy atoms within 6.00 A of its side chain, 94.55% of a full shell). Replacing it by arginine adds 113.30 A^3 of side-chain volume to a shell that has no room for it, so the larger side chain cannot be fitted without pushing the ligand or the surrounding main chain aside, introduces a positive charge into a buried site, where there is no counter-charge to balance it, and buries the polar side chain of arginine against an apolar part of the ligand, where there is nothing to satisfy it.

**The VPR argument.** The replacement changes the pocket that holds CBN.
Because the ligand is a drug, or the protein a resistance determinant, the expected line of reasoning is drug
resistance: a pocket that binds the drug less well lets the bacterium tolerate a higher concentration of it; in an
enzyme that inactivates the drug, a changed pocket can instead widen the range of drugs it turns over.
A complete answer links three things: the residue is at the interface, the replacement breaks the contact named
above, and the weakened or altered binding changes the bacterium's response to the ligand.

**Expected image.** `teacher/show_mutation.pml` (PyMOL) and `teacher/show_mutation.cxc` (ChimeraX) reproduce it: cartoon of the
protein, the ligand in sticks, Gly77Arg highlighted and labelled, polar contacts between the two drawn as dashes.

## Pitfalls and grading hints

* **Numbering.** The residue has the same number,
  77, in the PDB entry, in UniProt and as a CDS codon; numbering should not confuse anyone here.

* **Codon number and nucleotide position.** The change is at nucleotide 229, in codon
  77. Students often report the codon number (77) as the nucleotide position,
  or the nucleotide position as the residue number. Insist on `c.229` for the nucleotide and codon
  77 for the residue.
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
shown that p.Gly77Arg occurs in nature or changes virulence, pathogenicity or drug resistance. Say so to
the students once the exercise is over.
