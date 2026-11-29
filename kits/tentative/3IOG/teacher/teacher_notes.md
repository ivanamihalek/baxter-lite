# Teacher notes — kit 3IOG

*Generated 2026-11-29T09:12:27Z by `scripts/07_teacher_notes.py` from `kit.json`. Everything below is taken from that
file; nothing here is new. These notes are for the teacher only and must not be handed to students.*

## Summary

| item                | value |
|---------------------|-------|
| kit id              | 3IOG |
| PDB entry           | [3IOG](https://www.rcsb.org/structure/3IOG) |
| organism            | *Aeromonas hydrophila* |
| strain (reference CDS) | AE036 |
| gene                | *cphA* |
| protein             | Metallo-beta-lactamase type 2 (UniProt [P26918](https://www.uniprot.org/uniprotkb/P26918/entry), BLAB_AERHY) |
| ligand              | SDF — [(R)-(2,4-dichlorophenyl)(sulfanyl)methyl]phosphonic acid |
| nucleotide change   | `c.521A>C` |
| protein change      | `p.His174Pro` (UniProt numbering); `p.His196Pro` (PDB author numbering) |
| origin of the mutation | invented (structural heuristic) |

## How this kit was made

Each stage below names the script that took the decision and the option that changes it. Re-running a stage with
`--force` replaces its block in `kit.json`; the stages after it must then be re-run as well.

### 1. Choice of the PDB entry

`kit.json` has no `candidate` block: the entry 3IOG was given by hand to `scripts/00_init.py`, not found by
`scripts/01_find_candidates.py`. There is no search record to report.

### 2. Ligand

`scripts/02_pick_ligand.py` read biological assembly 1 of the structure, chain
A (Beta-lactamase), and chose **SDF A:311**
([(R)-(2,4-dichlorophenyl)(sulfanyl)methyl]phosphonic acid, C7 H7 Cl2 O3 P S) with a score of 8.41: 14 heavy atoms,
13 contacting residues, 83.00% buried.

Score contributions of the chosen ligand:

* `+1.40 14 heavy atoms`
* `-1.00 occupancy 0.65`
* `+2.00 deep pocket, buried 83.02%`
* `+1.95 13 contacting residues`
* `+2.06 buried area 514.76 A^2`
* `+2.00 contacts UniProt binding site residues (label_seq_id 72, 108, 147, 166, 169, 174, 204)`

Rejected ligands:

| ligand | where | name | reason for rejection |
|--------|-------|------|----------------------|
| ZN | A:1 | ZINC ION | outscored by SDF A:311 (7.00 vs 8.41) |
| GOL | A:3 | GLYCEROL | buffer, salt or cryoprotectant component; 6 heavy atoms; mean B 43.27 A^2 vs structure mean 11.02 A^2 |
| GOL | A:2 | GLYCEROL | buffer, salt or cryoprotectant component; 6 heavy atoms; mean B 26.47 A^2 vs structure mean 11.02 A^2; occupancy 0.50 |
| SO4 | A:310 | SULFATE ION | buffer, salt or cryoprotectant component; 5 heavy atoms; mean B 20.73 A^2 vs structure mean 11.02 A^2; occupancy 0.63; 5 copies in the structure |
| SO4 | A:308 | SULFATE ION | buffer, salt or cryoprotectant component; 5 heavy atoms; mean B 19.79 A^2 vs structure mean 11.02 A^2; occupancy 0.70; 5 copies in the structure |
| SO4 | A:5 | SULFATE ION | buffer, salt or cryoprotectant component; 5 heavy atoms; mean B 16.89 A^2 vs structure mean 11.02 A^2; occupancy 0.56; 5 copies in the structure |
| SO4 | A:4 | SULFATE ION | buffer, salt or cryoprotectant component; 5 heavy atoms; mean B 19.18 A^2 vs structure mean 11.02 A^2; occupancy 0.48; surface, 3 contacting residues (buried 42.32%); 5 copies in the structure |
| SO4 | A:309 | SULFATE ION | buffer, salt or cryoprotectant component; 5 heavy atoms; mean B 16.91 A^2 vs structure mean 11.02 A^2; occupancy 0.40; surface, 3 contacting residues (buried 41.38%); 5 copies in the structure |
| HOH | — | water | solvent (water) |

To choose a different ligand or chain: `scripts/02_pick_ligand.py <kit_dir> --list` shows every candidate,
`--ligand COMP_OR_ENTITY` and `--chain CHAIN` force the choice, `--cutoff` (here 4.50 Å)
sets the contact distance.

### 3. Interface residues

Residues of chain A within 4.50 Å of the ligand, in PDB author
numbering. The mutated residue is in bold.

| residue | closest approach (Å) | atom contacts | buried area (Å²) | hydrogen bond | salt bridge | relative solvent accessibility |
|---------|----------------------|---------------|------------------|---------------|-------------|--------------------------------|
| Val67 | 3.68 | 4 | 23.90 | no | no | 0.51 |
| Trp87 | 3.58 | 5 | 12.58 | no | no | 0.05 |
| Asp120 | 3.19 | 4 | 10.19 | yes | no | 0.07 |
| Phe156 | 4.02 | 2 | 22.22 | no | no | 0.39 |
| Thr157 | 4.02 | 2 | 9.64 | no | no | 0.08 |
| Gly160 | 4.38 | 1 | 10.06 | no | no | 0.57 |
| Leu161 | 4.10 | 2 | 7.55 | no | no | 0.11 |
| **His196** | 2.79 | 11 | 12.65 | yes | yes | 0.06 |
| Cys221 | 3.66 | 4 | 0.00 | no | no | 0.01 |
| Lys224 | 2.71 | 5 | 8.21 | yes | yes | 0.05 |
| Gly232 | 3.69 | 2 | 15.10 | no | no | 0.52 |
| Asn233 | 3.42 | 8 | 30.38 | no | no | 0.33 |
| His263 | 3.19 | 14 | 18.39 | yes | yes | 0.12 |

### 4. Mutation candidates

`scripts/03_design_mutation.py` scored every interface residue and replacement with the weights in
`data/mutation_weights.yaml` and kept the best 10.
`scripts/06_make_snv.py` then took the first candidate that a single base change of the reference CDS can produce.
Labels are in PDB author numbering, `p.` notation in UniProt numbering.

| rank | label | `p.` | score | score components | outcome |
|------|-------|------|-------|------------------|---------|
| 1 | D120P | `p.Asp99Pro` | 7.28 | proline introduction 3.00; hydrogen bond loss 1.50; polarity change 1.39; charge change 1.35; steric clash 0.04 | discarded: needs 2 nucleotide changes (GAC Asp -> Pro) |
| 2 | K224P | `p.Lys196Pro` | 7.07 | proline introduction 3.00; polarity change 1.40; charge change 1.35; hydrogen bond loss 0.68; cavity creation 0.64 | discarded: needs 2 nucleotide changes (AAG Lys -> Pro) |
| 3 | H196P | `p.His174Pro` | 6.78 | proline introduction 3.00; charge change 1.35; polarity change 1.22; hydrogen bond loss 0.75; cavity creation 0.46 | **chosen** |
| 4 | H263P | `p.His231Pro` | 6.71 | proline introduction 3.00; charge change 1.35; polarity change 1.18; hydrogen bond loss 0.75; cavity creation 0.43 | not needed (a higher-ranked candidate was reachable) |
| 5 | D120F | `p.Asp99Phe` | 6.40 | steric clash 1.81; polarity change 1.74; hydrogen bond loss 1.50; charge change 1.35 | not needed (a higher-ranked candidate was reachable) |
| 6 | D120K | `p.Asp99Lys` | 6.27 | charge change 4.80; steric clash 1.32; hydrogen bond loss 0.15 | not needed (a higher-ranked candidate was reachable) |
| 7 | D120R | `p.Asp99Arg` | 6.23 | charge change 4.80; steric clash 1.43 | not needed (a higher-ranked candidate was reachable) |
| 8 | D120W | `p.Asp99Trp` | 5.96 | steric clash 2.67; charge change 1.35; polarity change 1.04; hydrogen bond loss 0.90 | not needed (a higher-ranked candidate was reachable) |
| 9 | D120H | `p.Asp99His` | 5.93 | charge change 4.80; steric clash 0.96; polarity change 0.17 | not needed (a higher-ranked candidate was reachable) |
| 10 | D120I | `p.Asp99Ile` | 5.86 | polarity change 1.74; hydrogen bond loss 1.50; charge change 1.35; steric clash 1.27 | not needed (a higher-ranked candidate was reachable) |

* **D120P** (discarded): Asp120 of chain A touches the ligand at 3.19 A with 4 atom contacts, is almost completely buried (relative solvent accessibility 0.07) and sits in a tightly packed environment (42 heavy atoms within 6.00 A of its side chain, 76.36% of a full shell). Replacing it by proline introduces a proline in the middle of a helix, which strains the backbone and distorts the whole contact, loses the hydrogen bond the aspartate makes to the ligand, which proline cannot replace, and replaces a polar side chain by the apolar one of proline, which cannot take over its part of the interface.
* **K224P** (discarded): Lys224 of chain A touches the ligand at 2.71 A with 5 atom contacts, is almost completely buried (relative solvent accessibility 0.05) and sits in a tightly packed environment (45 heavy atoms within 6.00 A of its side chain, 81.82% of a full shell). Replacing it by proline introduces a proline in the middle of a strand, which strains the backbone and distorts the whole contact, replaces a polar side chain by the apolar one of proline, which cannot take over its part of the interface, and removes the charge that holds the salt bridge to the ligand.
* **H196P** (chosen): His196 of chain A touches the ligand at 2.79 A with 11 atom contacts, is almost completely buried (relative solvent accessibility 0.06) and sits in a moderately packed environment (31 heavy atoms within 6.00 A of its side chain, 56.36% of a full shell). Replacing it by proline introduces a proline in the middle of a helix, which strains the backbone and distorts the whole contact, removes the charge that holds the salt bridge to the ligand, and replaces a polar side chain by the apolar one of proline, which cannot take over its part of the interface.

To change the choice: edit the weights file and re-run `scripts/03_design_mutation.py --force`; force a residue and
replacement with `scripts/03_design_mutation.py --residue AUTH_NUM --to AA`; or take another ranked candidate with
`scripts/06_make_snv.py --pick N --force`.

### 5. Protein sequence and residue numbering

`scripts/04_protein_sequence.py` took UniProt P26918 (BLAB_AERHY,
reviewed) as the reference protein, from mmCIF _struct_ref.
The SEQRES sequence of chain A aligns to it with 99.56% identity
over 227 columns, covering 89.37% of
UniProt.

Differences between the structure and UniProt:

* N-terminal not in construct: UniProt 1-27 (27 residues) is not part of the deposited construct
* engineered mutation: UniProt Asn192 is Gly220 in the structure (author numbering, label_seq_id 165)

To use another UniProt entry: `scripts/04_protein_sequence.py --uniprot ACCESSION --force`.

### 6. Reference coding sequence

`scripts/05_fetch_cds.py` took ENA CAA40386.1 (X57102.1:148..912,
*Aeromonas hydrophila* strain AE036, 765 nt, codon table 11) by the route
UniProt EMBL cross-reference -> ENA browser API. Its translation
matches UniProt
P26918 (254 residues, start codon
ATG, stop codon TAA).
The strain of the CDS could not be compared with that of the structure.

* the strain of the CDS or of the structure is unknown; no strain comparison was possible

To use another record: `scripts/05_fetch_cds.py --accession ACC --force`, `--prefer-strain STRAIN`, or a hand-made
FASTA file with `--cds FILE`.

### 7. The single-nucleotide substitution

`scripts/06_make_snv.py` made candidate 3 (H196P) with
`c.521A>C`: codon 174 CAT → CCT, a
transversion at position 2 of the codon.
No common restriction site is created or destroyed.
The mutated CDS was re-translated: 1 nucleotide and
1 residue difference(s) from the reference, no internal stop codon. The
student receives it as `student/sequence.fasta`.

Higher-ranked candidates that a single base change cannot make:

* rank 1, D120P: needs 2 nucleotide changes (GAC Asp -> Pro)
* rank 2, K224P: needs 2 nucleotide changes (AAG Lys -> Pro)

Other base changes of the same codon, not used:

| change | codon | gives | type | reason |
|--------|-------|-------|------|--------|
| `c.520C>A` | AAT | Asn | transversion | gives Asn, not Pro |
| `c.520C>G` | GAT | Asp | transversion | gives Asp, not Pro |
| `c.520C>T` | TAT | Tyr | transition | gives Tyr, not Pro |
| `c.521A>G` | CGT | Arg | transition | gives Arg, not Pro |
| `c.521A>T` | CTT | Leu | transversion | gives Leu, not Pro |
| `c.522T>A` | CAA | Gln | transversion | gives Gln, not Pro |
| `c.522T>C` | CAC | His | transition | synonymous (CAC still encodes His) |
| `c.522T>G` | CAG | Gln | transversion | gives Gln, not Pro |

### 8. Script runs

| script | last run (UTC) | runs | options set |
|--------|----------------|------|-------------|
| `scripts/00_init.py` | 2026-11-28T22:19:51Z | 1 | pdb=3IOG |
| `scripts/02_pick_ligand.py` | 2026-11-28T22:19:53Z | 1 | cutoff=4.5 |
| `scripts/03_design_mutation.py` | 2026-11-28T22:19:53Z | 1 | top=10, weights=/home/ivana/academia/teaching/baxter-lite/data/mutation_weights.yaml |
| `scripts/04_protein_sequence.py` | 2026-11-28T22:23:00Z | 2 | min_identity=0.95, force=True |
| `scripts/05_fetch_cds.py` | 2026-11-28T23:37:43Z | 6 | table=11, force=True |
| `scripts/06_make_snv.py` | 2026-11-29T00:20:05Z | 4 | wrap=60, force=True |
| `scripts/07_teacher_notes.py` | 2026-11-29T09:10:07Z | 3 | render=True, template=/home/ivana/academia/teaching/baxter-lite/templates/teacher_notes.md.j2, force=True |

## Answer key

The answers follow the order of the tasks on the student slides.

### Task 1 — Gene and species

The sequence is the *cphA* gene of ***Aeromonas hydrophila*** (strain AE036),
encoding Metallo-beta-lactamase type 2 (UniProt P26918, BLAB_AERHY).

A nucleotide search with the full sequence should return the reference record ENA
CAA40386.1 (nucleotide record X57102.1) or an identical copy of it as the top hit,
with 99.87% identity over the full 765 nt: the single mismatch is the
mutation. A protein search with the translation should return P26918 or a close orthologue at
almost 100% identity.

Close homologues that may appear alongside:

* the same gene from other strains of *Aeromonas hydrophila*;
* orthologues from related species, typically of the genus *Aeromonas*, at lower identity;
* other members of the protein family, which share the fold and often the ligand but have clearly lower identity.

Accept the species when the student cites a hit at (near-)full length and identity; accept a different strain of
the same species.

### Task 2 — Role of the gene product

The gene product is **Metallo-beta-lactamase type 2**.

`kit.json` holds no description of the protein's function. Read the *Function* section of
[UniProt P26918](https://www.uniprot.org/uniprotkb/P26918/entry) before grading. A good answer names the molecular activity
(what the protein binds or catalyses), places it in the bacterium (pathway, compartment) and says why it matters to
the cell.

### Task 3 — The difference and the protein change

* **Nucleotide:** position **521** of the CDS, counting the A of the start codon as 1:
  A → C, a transversion. In HGVS notation: `c.521A>C`.
* **Codon:** codon 174, CAT → CCT (base 2
  of the codon changed).
* **Protein:** histidine → proline: `p.His174Pro` in UniProt and CDS numbering,
  `p.His196Pro` in the numbering of the PDB entry.

His196 of chain A in the structure (PDB author numbering) is His174 in UniProt P26918 and codon 174 of the CDS. A student who translates the CDS from its start codon counts 174; the structure file, and usually the literature, say 196. The author numbering of this chain is not a plain shift of UniProt (author minus UniProt is +13, +19, +20, +21, +22, +25, +28, +32, +53; 8 stretch(es) of author numbers skipped): the mark of a family-specific reference numbering, which gives equivalent residues of related proteins the same number.

### Task 4 — Structure, image and interpretation

**Structure.** PDB entry [3IOG](https://www.rcsb.org/structure/3IOG).

**Ligand.** [(R)-(2,4-dichlorophenyl)(sulfanyl)methyl]phosphonic acid (component SDF, chain A,
residue 311).

**The contact.** His196 of chain A approaches the ligand to
2.79 Å with 11 atom contact(s), buries 12.65 Å² of
the interface, and has a relative solvent accessibility of 0.06.
It makes a hydrogen bond and a salt bridge to the ligand.

**What the replacement destroys.** His196 of chain A touches the ligand at 2.79 A with 11 atom contacts, is almost completely buried (relative solvent accessibility 0.06) and sits in a moderately packed environment (31 heavy atoms within 6.00 A of its side chain, 56.36% of a full shell). Replacing it by proline introduces a proline in the middle of a helix, which strains the backbone and distorts the whole contact, removes the charge that holds the salt bridge to the ligand, and replaces a polar side chain by the apolar one of proline, which cannot take over its part of the interface.

**The VPR argument.** The replacement changes the pocket that holds SDF.
The expected line of reasoning depends on what the ligand is to the bacterium: if it is an inhibitor or a drug,
weaker binding means resistance; if it is a substrate, cofactor or host molecule, the change alters activity or
specificity, which can be argued as increased virulence or pathogenicity.
A complete answer links three things: the residue is at the interface, the replacement breaks the contact named
above, and the weakened or altered binding changes the bacterium's response to the ligand.

**Expected image.** `teacher/show_mutation.pml` (PyMOL) and `teacher/show_mutation.cxc` (ChimeraX) reproduce it: cartoon of the
protein, the ligand in sticks, His196Pro highlighted and labelled, polar contacts between the two drawn as dashes.

## Pitfalls and grading hints

* **Numbering.** The residue is His196 in the PDB entry, His174 in UniProt and
  codon 174 of the CDS. A student who reports 196 has found it in the structure; a student who
  reports 174 has counted along the sequence. Both are right as long as the student says which
  numbering is used; a student who can relate the two has understood the problem.
* **Codon number and nucleotide position.** The change is at nucleotide 521, in codon
  174. Students often report the codon number (174) as the nucleotide position,
  or the nucleotide position as the residue number. Insist on `c.521` for the nucleotide and codon
  174 for the residue.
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
shown that p.His174Pro occurs in nature or changes virulence, pathogenicity or drug resistance. Say so to
the students once the exercise is over.
