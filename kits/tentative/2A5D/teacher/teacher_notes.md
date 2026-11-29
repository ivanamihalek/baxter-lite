# Teacher notes — kit 2A5D

*Generated 2026-11-29T10:44:57Z by `scripts/07_teacher_notes.py` from `kit.json`. Everything below is taken from that
file; nothing here is new. These notes are for the teacher only and must not be handed to students.*

## Summary

| item                | value |
|---------------------|-------|
| kit id              | 2A5D |
| PDB entry           | [2A5D](https://www.rcsb.org/structure/2A5D) |
| organism            | *Vibrio cholerae serotype O1 (strain ATCC 39315 / El Tor Inaba N16961)* |
| strain (reference CDS) | classical strain 569B |
| gene                | *ctxA* |
| protein             | Cholera enterotoxin subunit A (UniProt [P01555](https://www.uniprot.org/uniprotkb/P01555/entry), CHTA_VIBCH) |
| ligand              | NA — SODIUM ION |
| nucleotide change   | `c.326C>A` |
| protein change      | `p.Ala109Glu` (UniProt numbering); `p.Ala91Glu` (PDB author numbering) |
| origin of the mutation | invented (structural heuristic) |

## How this kit was made

Each stage below names the script that took the decision and the option that changes it. Re-running a stage with
`--force` replaces its block in `kit.json`; the stages after it must then be re-run as well.

### 1. Choice of the PDB entry

The entry was found by `scripts/01_find_candidates.py`, search pass A, with a candidate
score of 8.50.

* Title: Structural basis for the activation of cholera toxin by human ARF6-GTP
* Keywords: PROTEIN TRANSPORT/TRANSFERASE, PROTEIN TRANSPORT-TRANSFERASE complex
* Method: X-RAY DIFFRACTION, resolution 1.80 Å
* VPR themes confirmed in the entry: toxin
* Mutation described in the entry: E110D, E112D, C187S (from pdbx_mutation)
* Other entries of the same protein: 1S5D, 2A5F, 2A5G, 8OXS, 8Q6I, 1S5F, 1S5B, 1S5C, 1S5E, 8QRE, 1XTC

Score contributions:

* `+3.00 VPR theme: toxin`
* `+3.00 described mutation (pdbx_mutation): E110D, E112D, C187S`
* `+1.00 ligand: GTP`
* `+0.50 wwPDB ligand of interest: GTP`
* `+0.50 protein partner (2 protein entities)`
* `+0.50 resolution 1.80 A`

To use a different entry, pick another record from `candidates.json` (or tune the search with the options of
`scripts/01_find_candidates.py`) and build a new kit from it.

### 2. Ligand

`scripts/02_pick_ligand.py` read biological assembly 1 of the structure, chain
B (Cholera enterotoxin, A chain), and chose **NA B:326**
(SODIUM ION, Na 1) with a score of 5.30: 1 heavy atoms,
6 contacting residues, 99.00% buried.

Score contributions of the chosen ligand:

* `+2.00 metal site: 5 protein coordination partners (ASN 1 O, LEU 153 O, THR 90 O, THR 90 OG1, TYR 150 O)`
* `+0.00 on the additive list, kept because it is protein-coordinated`
* `+2.00 deep pocket, buried 98.96%`
* `+0.90 6 contacting residues`
* `+0.40 buried area 100.98 A^2`

Rejected ligands:

| ligand | where | name | reason for rejection |
|--------|-------|------|----------------------|
| 1 | — | ADP-ribosylation factor 6 | outscored by NA B:326 (4.77 vs 5.30) |
| GOL | B:1496 | GLYCEROL | buffer, salt or cryoprotectant component; 6 heavy atoms; occupancy 0.60 |
| GTP | A:1230 | GUANOSINE-5'-TRIPHOSPHATE | no contact with the target chain (B) within 4.50 A |
| HOH | — | water | solvent (water) |
| MG | A:1231 | MAGNESIUM ION | no contact with the target chain (B) within 4.50 A |

To choose a different ligand or chain: `scripts/02_pick_ligand.py <kit_dir> --list` shows every candidate,
`--ligand COMP_OR_ENTITY` and `--chain CHAIN` force the choice, `--cutoff` (here 4.50 Å)
sets the contact distance.

### 3. Interface residues

Residues of chain B within 4.50 Å of the ligand, in PDB author
numbering. The mutated residue is in bold.

| residue | closest approach (Å) | atom contacts | buried area (Å²) | hydrogen bond | salt bridge | relative solvent accessibility |
|---------|----------------------|---------------|------------------|---------------|-------------|--------------------------------|
| Asn1 | 2.43 | 3 | 2.23 | no | no | 0.48 |
| Thr90 | 2.28 | 6 | 0.00 | no | no | 0.04 |
| **Ala91** | 4.37 | 1 | 0.00 | no | no | 0.00 |
| Tyr150 | 2.51 | 4 | 0.00 | no | no | 0.00 |
| Leu153 | 2.43 | 5 | 0.00 | no | no | 0.00 |
| Asp154 | 4.28 | 2 | 0.00 | no | no | 0.36 |

### 4. Mutation candidates

`scripts/03_design_mutation.py` scored every interface residue and replacement with the weights in
`data/mutation_weights.yaml` and kept the best 10.
`scripts/06_make_snv.py` then took the first candidate that a single base change of the reference CDS can produce.
Labels are in PDB author numbering, `p.` notation in UniProt numbering.

| rank | label | `p.` | score | score components | outcome |
|------|-------|------|-------|------------------|---------|
| 1 | A91R | `p.Ala109Arg` | 6.37 | polarity change 2.70; charge change 2.40; steric clash 2.27; weak contact -1.00 | discarded: needs 2 nucleotide changes (GCA Ala -> Arg) |
| 2 | A91K | `p.Ala109Lys` | 6.24 | polarity change 2.70; charge change 2.40; steric clash 2.14; weak contact -1.00 | discarded: needs 2 nucleotide changes (GCA Ala -> Lys) |
| 3 | L153D | `p.Leu171Asp` | 5.77 | polarity change 2.70; charge change 2.40; cavity creation 0.67 | discarded: needs 3 nucleotide changes (TTA Leu -> Asp) |
| 4 | A91H | `p.Ala109His` | 5.56 | polarity change 2.43; charge change 2.40; steric clash 1.73; weak contact -1.00 | discarded: needs 3 nucleotide changes (GCA Ala -> His) |
| 5 | L153E | `p.Leu171Glu` | 5.44 | polarity change 2.70; charge change 2.40; cavity creation 0.34 | discarded: needs 2 nucleotide changes (TTA Leu -> Glu) |
| 6 | A91E | `p.Ala109Glu` | 5.43 | polarity change 2.70; charge change 2.40; steric clash 1.33; weak contact -1.00 | **chosen** |
| 7 | L153R | `p.Leu171Arg` | 5.25 | polarity change 2.70; charge change 2.40; steric clash 0.15 | not needed (a higher-ranked candidate was reachable) |
| 8 | L153K | `p.Leu171Lys` | 5.14 | polarity change 2.70; charge change 2.40; steric clash 0.04 | not needed (a higher-ranked candidate was reachable) |
| 9 | L153H | `p.Leu171His` | 4.99 | polarity change 2.43; charge change 2.40; cavity creation 0.16 | not needed (a higher-ranked candidate was reachable) |
| 10 | Y150D | `p.Tyr168Asp` | 4.74 | charge change 2.40; polarity change 1.35; cavity creation 0.99 | not needed (a higher-ranked candidate was reachable) |

* **A91R** (discarded): Ala91 of chain B touches the ligand at 4.37 A with 1 atom contact, is almost completely buried (relative solvent accessibility 0.00) and sits in a tightly packed environment (49 heavy atoms within 6.00 A of its side chain, 89.09% of a full shell). Replacing it by arginine buries the polar side chain of arginine against an apolar part of the ligand, where there is nothing to satisfy it, introduces a positive charge into a buried site, where there is no counter-charge to balance it, and adds 84.80 A^3 of side-chain volume to a shell that has no room for it, so the larger side chain cannot be fitted without pushing the ligand or the surrounding main chain aside. The score is reduced because the residue barely touches the ligand (1 atom contact, closest approach 4.37 A).
* **A91K** (discarded): Ala91 of chain B touches the ligand at 4.37 A with 1 atom contact, is almost completely buried (relative solvent accessibility 0.00) and sits in a tightly packed environment (49 heavy atoms within 6.00 A of its side chain, 89.09% of a full shell). Replacing it by lysine buries the polar side chain of lysine against an apolar part of the ligand, where there is nothing to satisfy it, introduces a positive charge into a buried site, where there is no counter-charge to balance it, and adds 80.00 A^3 of side-chain volume to a shell that has no room for it, so the larger side chain cannot be fitted without pushing the ligand or the surrounding main chain aside. The score is reduced because the residue barely touches the ligand (1 atom contact, closest approach 4.37 A).
* **L153D** (discarded): Leu153 of chain B touches the ligand at 2.43 A with 5 atom contacts, is almost completely buried (relative solvent accessibility 0.00) and sits in a tightly packed environment (42 heavy atoms within 6.00 A of its side chain, 76.36% of a full shell). Replacing it by aspartate buries the polar side chain of aspartate against an apolar part of the ligand, where there is nothing to satisfy it, introduces a negative charge into a buried site, where there is no counter-charge to balance it, and takes 55.60 A^3 of side-chain volume out of a buried site, leaving a cavity and losing the contact surface the leucine makes with the ligand.
* **A91H** (discarded): Ala91 of chain B touches the ligand at 4.37 A with 1 atom contact, is almost completely buried (relative solvent accessibility 0.00) and sits in a tightly packed environment (49 heavy atoms within 6.00 A of its side chain, 89.09% of a full shell). Replacing it by histidine buries the polar side chain of histidine against an apolar part of the ligand, where there is nothing to satisfy it, introduces a positive charge into a buried site, where there is no counter-charge to balance it, and adds 64.60 A^3 of side-chain volume to a shell that has no room for it, so the larger side chain cannot be fitted without pushing the ligand or the surrounding main chain aside. The score is reduced because the residue barely touches the ligand (1 atom contact, closest approach 4.37 A).
* **L153E** (discarded): Leu153 of chain B touches the ligand at 2.43 A with 5 atom contacts, is almost completely buried (relative solvent accessibility 0.00) and sits in a tightly packed environment (42 heavy atoms within 6.00 A of its side chain, 76.36% of a full shell). Replacing it by glutamate buries the polar side chain of glutamate against an apolar part of the ligand, where there is nothing to satisfy it, introduces a negative charge into a buried site, where there is no counter-charge to balance it, and takes 28.30 A^3 of side-chain volume out of a buried site, leaving a cavity and losing the contact surface the leucine makes with the ligand.
* **A91E** (chosen): Ala91 of chain B touches the ligand at 4.37 A with 1 atom contact, is almost completely buried (relative solvent accessibility 0.00) and sits in a tightly packed environment (49 heavy atoms within 6.00 A of its side chain, 89.09% of a full shell). Replacing it by glutamate buries the polar side chain of glutamate against an apolar part of the ligand, where there is nothing to satisfy it, introduces a negative charge into a buried site, where there is no counter-charge to balance it, and adds 49.80 A^3 of side-chain volume to a shell that has no room for it, so the larger side chain cannot be fitted without pushing the ligand or the surrounding main chain aside. The score is reduced because the residue barely touches the ligand (1 atom contact, closest approach 4.37 A).

To change the choice: edit the weights file and re-run `scripts/03_design_mutation.py --force`; force a residue and
replacement with `scripts/03_design_mutation.py --residue AUTH_NUM --to AA`; or take another ranked candidate with
`scripts/06_make_snv.py --pick N --force`.

### 5. Protein sequence and residue numbering

`scripts/04_protein_sequence.py` took UniProt P01555 (CHTA_VIBCH,
reviewed) as the reference protein, from mmCIF _struct_ref.
The SEQRES sequence of chain B aligns to it with 98.44% identity
over 192 columns, covering 74.42% of
UniProt.

Differences between the structure and UniProt:

* N-terminal not in construct: UniProt 1-18 (18 residues) is not part of the deposited construct
* N-terminal cloning artefact: SEQRES S (label_seq_id 1, author 0) is not in UniProt P01555
* unresolved N-terminal residues: label_seq_id 1, author 0, UniProt - (1 residues) have no coordinates
* engineered mutation: UniProt Glu128 is Asp110 in the structure (author numbering, label_seq_id 111)
* engineered mutation: UniProt Glu130 is Asp112 in the structure (author numbering, label_seq_id 113)
* engineered mutation: UniProt Cys205 is Ser187 in the structure (author numbering, label_seq_id 188)
* unresolved C-terminal residues: label_seq_id 189-193, author 188-192, UniProt 206-210 (5 residues) have no coordinates
* C-terminal not in construct: UniProt 211-258 (48 residues) is not part of the deposited construct

To use another UniProt entry: `scripts/04_protein_sequence.py --uniprot ACCESSION --force`.

### 6. Reference coding sequence

`scripts/05_fetch_cds.py` took ENA CAA41590.1 (X58785.1:204..980,
*Vibrio cholerae* strain classical strain 569B, 777 nt, codon table 11) by the route
UniProt EMBL cross-reference -> ENA browser API. Its translation
matches UniProt
P01555 (258 residues, start codon
ATG, stop codon TGA).
The strain differs from that of the structure (ATCC 39315 / El Tor Inaba N16961).

* strain mismatch: the CDS is from strain classical strain 569B, the structure from ATCC 39315 / El Tor Inaba N16961 (UniProt organism); strain differences may show up as further sequence differences

Other CDS records considered:

| record | organism | strain | outcome |
|--------|----------|--------|---------|
| ENA CAA24995.1 | *Vibrio cholerae* | — | rejected: the translation differs from UniProt P01555 at 1 of the compared positions: 213 M->I (codon ATC) [UniProt numbering, UniProt->translation] |
| ENA BAA06290.1 | *Vibrio cholerae O139* | 1854 | valid |
| ENA CAA41592.1 | *Vibrio cholerae* | eltor 2125 | valid |
| ENA AAA27514.1 | *Vibrio cholerae* | — | rejected: the record marks the CDS K02679.1:142..777 as partial |
| ENA AAD51359.1 | *Vibrio cholerae* | KNIH002 | valid |
| ENA AAF94614.1 | *Vibrio cholerae O1 biovar El Tor str. N16961* | N16961 | valid |
| ENA AAA27572.1 | *Vibrio cholerae* | — | rejected: the translation differs from UniProt P01555 at 44 of the compared positions (first 5 shown): 2 V->S (codon AGT), 3 K->N (codon AAT), 4 I->T (codon ACT), 5 I->C (codon TGC), 6 F->D (codon GAT) [UniProt numbering, UniProt->translation]; the translation has 46 aa, UniProt P01555 258 aa |
| ENA BAA06288.1 | *Vibrio cholerae O37* | S7 | rejected: the translation differs from UniProt P01555 at 1 of the compared positions: 46 S->N (codon AAT) [UniProt numbering, UniProt->translation] |

To use another record: `scripts/05_fetch_cds.py --accession ACC --force`, `--prefer-strain STRAIN`, or a hand-made
FASTA file with `--cds FILE`.

### 7. The single-nucleotide substitution

`scripts/06_make_snv.py` made candidate 6 (A91E) with
`c.326C>A`: codon 109 GCA → GAA, a
transversion at position 2 of the codon.
No common restriction site is created or destroyed.
The mutated CDS was re-translated: 1 nucleotide and
1 residue difference(s) from the reference, no internal stop codon. The
student receives it as `student/sequence.fasta`.

Higher-ranked candidates that a single base change cannot make:

* rank 1, A91R: needs 2 nucleotide changes (GCA Ala -> Arg)
* rank 2, A91K: needs 2 nucleotide changes (GCA Ala -> Lys)
* rank 3, L153D: needs 3 nucleotide changes (TTA Leu -> Asp)
* rank 4, A91H: needs 3 nucleotide changes (GCA Ala -> His)
* rank 5, L153E: needs 2 nucleotide changes (TTA Leu -> Glu)

Other base changes of the same codon, not used:

| change | codon | gives | type | reason |
|--------|-------|-------|------|--------|
| `c.325G>A` | ACA | Thr | transition | gives Thr, not Glu |
| `c.325G>C` | CCA | Pro | transversion | gives Pro, not Glu |
| `c.325G>T` | TCA | Ser | transversion | gives Ser, not Glu |
| `c.326C>G` | GGA | Gly | transversion | gives Gly, not Glu |
| `c.326C>T` | GTA | Val | transition | gives Val, not Glu |
| `c.327A>C` | GCC | Ala | transversion | synonymous (GCC still encodes Ala) |
| `c.327A>G` | GCG | Ala | transition | synonymous (GCG still encodes Ala) |
| `c.327A>T` | GCT | Ala | transversion | synonymous (GCT still encodes Ala) |

### 8. Script runs

| script | last run (UTC) | runs | options set |
|--------|----------------|------|-------------|
| `scripts/00_init.py` | 2026-11-29T10:44:56Z | 1 | pdb=2A5D |
| `scripts/09_make_kit.py` | 2026-11-29T10:44:56Z | 1 | from_candidates=candidates.json, top=8, lang=['all'] |
| `scripts/02_pick_ligand.py` | 2026-11-29T10:44:57Z | 1 | cutoff=4.5 |
| `scripts/03_design_mutation.py` | 2026-11-29T10:44:57Z | 1 | top=10, weights=/home/ivana/academia/teaching/baxter-lite/data/mutation_weights.yaml |
| `scripts/04_protein_sequence.py` | 2026-11-29T10:44:57Z | 1 | min_identity=0.95 |
| `scripts/05_fetch_cds.py` | 2026-11-29T10:44:57Z | 1 | table=11 |
| `scripts/06_make_snv.py` | 2026-11-29T10:44:57Z | 1 | wrap=60 |

## Answer key

The answers follow the order of the tasks on the student slides.

### Task 1 — Gene and species

The sequence is the *ctxA* gene of ***Vibrio cholerae serotype O1 (strain ATCC 39315 / El Tor Inaba N16961)*** (strain classical strain 569B),
encoding Cholera enterotoxin subunit A (UniProt P01555, CHTA_VIBCH).

A nucleotide search with the full sequence should return the reference record ENA
CAA41590.1 (nucleotide record X58785.1) or an identical copy of it as the top hit,
with 99.87% identity over the full 777 nt: the single mismatch is the
mutation. A protein search with the translation should return P01555 or a close orthologue at
almost 100% identity.

Close homologues that may appear alongside:

* the same gene from other strains of *Vibrio cholerae serotype O1 (strain ATCC 39315 / El Tor Inaba N16961)*, for example ENA CAA24995.1 (strain —), ENA BAA06290.1 (strain 1854), ENA CAA41592.1 (strain eltor 2125), ENA AAA27514.1 (strain —), ENA AAD51359.1 (strain KNIH002), ENA AAF94614.1 (strain N16961), ENA AAA27572.1 (strain —), ENA BAA06288.1 (strain S7);
* orthologues from related species, typically of the genus *Vibrio*, at lower identity;
* other members of the protein family, which share the fold and often the ligand but have clearly lower identity.

Accept the species when the student cites a hit at (near-)full length and identity; accept a different strain of
the same species.

### Task 2 — Role of the gene product

The gene product is **Cholera enterotoxin subunit A** (PDB keywords: PROTEIN TRANSPORT/TRANSFERASE, PROTEIN TRANSPORT-TRANSFERASE complex).
The entry was selected for its link to toxin.
The structure is described as: *Structural basis for the activation of cholera toxin by human ARF6-GTP*.

`kit.json` holds no description of the protein's function. Read the *Function* section of
[UniProt P01555](https://www.uniprot.org/uniprotkb/P01555/entry) before grading. A good answer names the molecular activity
(what the protein binds or catalyses), places it in the bacterium (pathway, compartment) and says why it matters to
the cell.

### Task 3 — The difference and the protein change

* **Nucleotide:** position **326** of the CDS, counting the A of the start codon as 1:
  C → A, a transversion. In HGVS notation: `c.326C>A`.
* **Codon:** codon 109, GCA → GAA (base 2
  of the codon changed).
* **Protein:** alanine → glutamate: `p.Ala109Glu` in UniProt and CDS numbering,
  `p.Ala91Glu` in the numbering of the PDB entry.

Ala91 of chain B in the structure (PDB author numbering) is Ala109 in UniProt P01555 and codon 109 of the CDS. A student who translates the CDS from its start codon counts 109; the structure file, and usually the literature, say 91. The author numbering is UniProt shifted by -18.

### Task 4 — Structure, image and interpretation

**Structure.** PDB entry [2A5D](https://www.rcsb.org/structure/2A5D) (X-RAY DIFFRACTION, 1.80 Å); other
entries of the same protein (1S5D, 2A5F, 2A5G, 8OXS, 8Q6I, 1S5F, 1S5B, 1S5C, 1S5E, 8QRE, 1XTC) serve equally well if they hold the same
ligand.

**Ligand.** SODIUM ION (component NA, chain B,
residue 326).

**The contact.** Ala91 of chain B approaches the ligand to
4.37 Å with 1 atom contact(s), buries 0.00 Å² of
the interface, and has a relative solvent accessibility of 0.00.
It makes no hydrogen bond or salt bridge to the ligand: the contact is van der Waals packing.

**What the replacement destroys.** Ala91 of chain B touches the ligand at 4.37 A with 1 atom contact, is almost completely buried (relative solvent accessibility 0.00) and sits in a tightly packed environment (49 heavy atoms within 6.00 A of its side chain, 89.09% of a full shell). Replacing it by glutamate buries the polar side chain of glutamate against an apolar part of the ligand, where there is nothing to satisfy it, introduces a negative charge into a buried site, where there is no counter-charge to balance it, and adds 49.80 A^3 of side-chain volume to a shell that has no room for it, so the larger side chain cannot be fitted without pushing the ligand or the surrounding main chain aside. The score is reduced because the residue barely touches the ligand (1 atom contact, closest approach 4.37 A).

**The VPR argument.** The replacement changes the pocket that holds NA.
The expected line of reasoning depends on what the ligand is to the bacterium: if it is an inhibitor or a drug,
weaker binding means resistance; if it is a substrate, cofactor or host molecule, the change alters activity or
specificity, which can be argued as increased virulence or pathogenicity.
A complete answer links three things: the residue is at the interface, the replacement breaks the contact named
above, and the weakened or altered binding changes the bacterium's response to the ligand.

**Expected image.** `teacher/show_mutation.pml` (PyMOL) and `teacher/show_mutation.cxc` (ChimeraX) reproduce it: cartoon of the
protein, the ligand in sticks, Ala91Glu highlighted and labelled, polar contacts between the two drawn as dashes.

## Pitfalls and grading hints

* **Numbering.** The residue is Ala91 in the PDB entry, Ala109 in UniProt and
  codon 109 of the CDS. A student who reports 91 has found it in the structure; a student who
  reports 109 has counted along the sequence. Both are right as long as the student says which
  numbering is used; a student who can relate the two has understood the problem.
* **Codon number and nucleotide position.** The change is at nucleotide 326, in codon
  109. Students often report the codon number (109) as the nucleotide position,
  or the nucleotide position as the residue number. Insist on `c.326` for the nucleotide and codon
  109 for the residue.
* **Homologues.** A search may list near-identical sequences from other strains or species; the student should
  choose the hit with full-length coverage and the highest identity, and should notice that every top hit differs
  from the student's sequence at the same single position.
* **Strain mismatch.** The reference CDS comes from strain classical strain 569B, the structure from strain
  ATCC 39315 / El Tor Inaba N16961. If the two strains' sequences differ, a student comparing against the structure's own
  sequence may find more than one difference; only the change at Ala109 (UniProt numbering)
  is the intended one.
* **Mechanistic proposal.** Grade the reasoning, not the conclusion. Full marks for a proposal that connects the
  residue's contact with the ligand to a plausible change in binding and from there to virulence, pathogenicity or
  drug resistance. Do not require the exact mechanism given above; for an invented mutation there is no
  single right answer.

## Caveat

**This mutation is invented.** It is a structural heuristic, not an experimentally validated variant: the residue
and replacement were chosen because they are predicted to disrupt the contact with the ligand, and no study has
shown that p.Ala109Glu occurs in nature or changes virulence, pathogenicity or drug resistance. Say so to
the students once the exercise is over.
