# Teacher notes — kit 9TST

*Generated 2026-11-29T10:39:09Z by `scripts/07_teacher_notes.py` from `kit.json`. Everything below is taken from that
file; nothing here is new. These notes are for the teacher only and must not be handed to students.*

## Summary

| item                | value |
|---------------------|-------|
| kit id              | 9TST |
| PDB entry           | [9TST](https://www.rcsb.org/structure/9TST) |
| organism            | *Fixturella testensis* |
| strain (reference CDS) | FX1 |
| gene                | *fixA* |
| protein             | Fixturin (UniProt [Q9FIX0](https://www.uniprot.org/uniprotkb/Q9FIX0/entry), FIXA_FIXTU) |
| ligand              | FXL — fixturol |
| nucleotide change   | `c.10G>A` |
| protein change      | `p.Gly4Arg` (UniProt numbering); `p.Gly14Arg` (PDB author numbering) |
| origin of the mutation | invented (structural heuristic) |

## How this kit was made

Each stage below names the script that took the decision and the option that changes it. Re-running a stage with
`--force` replaces its block in `kit.json`; the stages after it must then be re-run as well.

### 1. Choice of the PDB entry

The entry was found by `scripts/01_find_candidates.py`, search pass A, with a candidate
score of 6.50.

* Title: Crystal structure of fixturin from Fixturella testensis in complex with fixturol
* Keywords: HYDROLASE, ANTIBIOTIC RESISTANCE
* Method: X-RAY DIFFRACTION, resolution 1.80 Å
* VPR themes confirmed in the entry: antibiotic resistance
* Other entries of the same protein: 9TSU

Score contributions:

* `+3.50 VPR theme: antibiotic resistance`
* `+1.00 ligand: FXL`
* `+2.00 resolution 1.80 A`

To use a different entry, pick another record from `candidates.json` (or tune the search with the options of
`scripts/01_find_candidates.py`) and build a new kit from it.

### 2. Ligand

`scripts/02_pick_ligand.py` read biological assembly 1 of the structure, chain
A (Fixturin), and chose **FXL A:101**
(fixturol, C10 H12 N2 O3) with a score of 7.50: 15 heavy atoms,
5 contacting residues, 81.00% buried.

Score contributions of the chosen ligand:

* `+1.50 15 heavy atoms`
* `+2.00 deep pocket, buried 81.00%`
* `+1.50 DrugBank DB99999`

Rejected ligands:

| ligand | where | name | reason for rejection |
|--------|-------|------|----------------------|
| GOL | A:102 | GLYCEROL | buffer, salt or cryoprotectant component; 6 heavy atoms |
| HOH | — | water | solvent (water) |

To choose a different ligand or chain: `scripts/02_pick_ligand.py <kit_dir> --list` shows every candidate,
`--ligand COMP_OR_ENTITY` and `--chain CHAIN` force the choice, `--cutoff` (here 4.50 Å)
sets the contact distance.

### 3. Interface residues

Residues of chain A within 4.50 Å of the ligand, in PDB author
numbering. The mutated residue is in bold.

| residue | closest approach (Å) | atom contacts | buried area (Å²) | hydrogen bond | salt bridge | relative solvent accessibility |
|---------|----------------------|---------------|------------------|---------------|-------------|--------------------------------|
| Trp13 | 3.60 | 6 | 20.00 | no | no | 0.10 |
| **Gly14** | 3.30 | 4 | 20.00 | yes | no | 0.05 |
| Glu17 | 2.80 | 5 | 20.00 | yes | yes | 0.20 |
| His19 | 3.90 | 2 | 20.00 | no | no | 0.30 |
| Asp20 | 4.20 | 1 | 20.00 | no | no | 0.45 |

### 4. Mutation candidates

`scripts/03_design_mutation.py` scored every interface residue and replacement with the weights in
`data/mutation_weights.yaml` and kept the best 5.
`scripts/06_make_snv.py` then took the first candidate that a single base change of the reference CDS can produce.
Labels are in PDB author numbering, `p.` notation in UniProt numbering.

| rank | label | `p.` | score | score components | outcome |
|------|-------|------|-------|------------------|---------|
| 1 | W13K | `p.Trp3Lys` | 5.00 | polarity change 1.40; charge change 1.35; cavity creation 1.20 | discarded: needs 2 nucleotide changes (TGG Trp -> Lys) |
| 2 | G14R | `p.Gly4Arg` | 4.00 | steric clash 2.50; charge change 1.35 | **chosen** |
| 3 | E17K | `p.Glu7Lys` | 3.00 | charge change 2.70; hydrogen bond loss 0.30 | not needed (a higher-ranked candidate was reachable) |
| 4 | H19W | `p.His9Trp` | 2.00 | steric clash 1.50; polarity change 0.50 | not needed (a higher-ranked candidate was reachable) |
| 5 | D20V | `p.Asp10Val` | 1.00 | charge change 1.35; weak contact -0.35 | not needed (a higher-ranked candidate was reachable) |

* **W13K** (discarded): Trp13 of chain A touches the ligand at 3.60 A with 6 atom contacts and is almost completely buried (relative solvent accessibility 0.10). Replacing it by lysine introduces a positive charge into a buried site, where there is no counter-charge to balance it.
* **G14R** (chosen): Gly14 of chain A touches the ligand at 3.30 A with 4 atom contacts and is almost completely buried (relative solvent accessibility 0.05). Replacing it by arginine adds side-chain volume to a shell that has no room for it, so the larger side chain cannot be fitted without pushing the ligand aside.

To change the choice: edit the weights file and re-run `scripts/03_design_mutation.py --force`; force a residue and
replacement with `scripts/03_design_mutation.py --residue AUTH_NUM --to AA`; or take another ranked candidate with
`scripts/06_make_snv.py --pick N --force`.

### 5. Protein sequence and residue numbering

`scripts/04_protein_sequence.py` took UniProt Q9FIX0 (FIXA_FIXTU,
unreviewed) as the reference protein, from mmCIF _struct_ref.
The SEQRES sequence of chain A aligns to it with 100.00% identity
over 19 columns, covering 100.00% of
UniProt.

Differences between the structure and UniProt:

* sequence variant: UniProt Thr12 is Ser22 in the structure (author numbering, label_seq_id 12)

To use another UniProt entry: `scripts/04_protein_sequence.py --uniprot ACCESSION --force`.

### 6. Reference coding sequence

`scripts/05_fetch_cds.py` took ENA FIX00001.1 (FX000001.1:101..160,
*Fixturella testensis* strain FX1, 60 nt, codon table 11) by the route
UniProt EMBL cross-reference -> ENA browser API. Its translation
matches UniProt
Q9FIX0 (19 residues, start codon
ATG, stop codon TAA).
The strain differs from that of the structure (FX2).

* the CDS comes from strain FX1, the structure from strain FX2

Other CDS records considered:

| record | organism | strain | outcome |
|--------|----------|--------|---------|
| ENA FIX00002.1 | *Fixturella testensis* | FX3 | rejected: the record marks the CDS FX000002.1:1..60 as partial |

To use another record: `scripts/05_fetch_cds.py --accession ACC --force`, `--prefer-strain STRAIN`, or a hand-made
FASTA file with `--cds FILE`.

### 7. The single-nucleotide substitution

`scripts/06_make_snv.py` made candidate 2 (G14R) with
`c.10G>A`: codon 4 GGA → AGA, a
transition at position 1 of the codon.
No common restriction site is created or destroyed.
The mutated CDS was re-translated: 1 nucleotide and
1 residue difference(s) from the reference, no internal stop codon. The
student receives it as `student/sequence.fasta`.

Higher-ranked candidates that a single base change cannot make:

* rank 1, W13K: needs 2 nucleotide changes (TGG Trp -> Lys)

Other base changes of the same codon, not used:

| change | codon | gives | type | reason |
|--------|-------|-------|------|--------|
| `c.10G>C` | CGA | Arg | transversion | transversion; the transition c.10G>A also gives Arg |
| `c.10G>T` | TGA | Ter | transversion | creates an internal stop codon (TGA) |
| `c.11G>A` | GAA | Glu | transition | gives Glu, not Arg |
| `c.11G>C` | GCA | Ala | transversion | gives Ala, not Arg |
| `c.11G>T` | GTA | Val | transversion | gives Val, not Arg |
| `c.12A>C` | GGC | Gly | transversion | synonymous (GGC still encodes Gly) |
| `c.12A>G` | GGG | Gly | transition | synonymous (GGG still encodes Gly) |
| `c.12A>T` | GGT | Gly | transversion | synonymous (GGT still encodes Gly) |

### 8. Script runs

| script | last run (UTC) | runs | options set |
|--------|----------------|------|-------------|
| `hand-written fixture (tests/fixtures/kit_complete)` | 2026-11-29T10:00:00Z | 1 | — |
| `scripts/06_make_snv.py` | 2026-11-29T10:39:08Z | 2 | wrap=60, force=True |

## Answer key

The answers follow the order of the tasks on the student slides.

### Task 1 — Gene and species

The sequence is the *fixA* gene of ***Fixturella testensis*** (strain FX1),
encoding Fixturin (UniProt Q9FIX0, FIXA_FIXTU).

A nucleotide search with the full sequence should return the reference record ENA
FIX00001.1 (nucleotide record FX000001.1) or an identical copy of it as the top hit,
with 98.33% identity over the full 60 nt: the single mismatch is the
mutation. A protein search with the translation should return Q9FIX0 or a close orthologue at
almost 100% identity.

Close homologues that may appear alongside:

* the same gene from other strains of *Fixturella testensis*, for example ENA FIX00002.1 (strain FX3);
* orthologues from related species, typically of the genus *Fixturella*, at lower identity;
* other members of the protein family, which share the fold and often the ligand but have clearly lower identity.

Accept the species when the student cites a hit at (near-)full length and identity; accept a different strain of
the same species.

### Task 2 — Role of the gene product

The gene product is **Fixturin** (PDB keywords: HYDROLASE, ANTIBIOTIC RESISTANCE).
The entry was selected for its link to antibiotic resistance.
The structure is described as: *Crystal structure of fixturin from Fixturella testensis in complex with fixturol*.

`kit.json` holds no description of the protein's function. Read the *Function* section of
[UniProt Q9FIX0](https://www.uniprot.org/uniprotkb/Q9FIX0/entry) before grading. A good answer names the molecular activity
(what the protein binds or catalyses), places it in the bacterium (pathway, compartment) and says why it matters to
the cell.

### Task 3 — The difference and the protein change

* **Nucleotide:** position **10** of the CDS, counting the A of the start codon as 1:
  G → A, a transition. In HGVS notation: `c.10G>A`.
* **Codon:** codon 4, GGA → AGA (base 1
  of the codon changed).
* **Protein:** glycine → arginine: `p.Gly4Arg` in UniProt and CDS numbering,
  `p.Gly14Arg` in the numbering of the PDB entry.

Gly14 of chain A in the structure (PDB author numbering) is Gly4 in UniProt Q9FIX0 and codon 4 of the CDS. A student who translates the CDS from its start codon counts 4; the structure file, and usually the literature, say 14. The author numbering is UniProt shifted by +10.

### Task 4 — Structure, image and interpretation

**Structure.** PDB entry [9TST](https://www.rcsb.org/structure/9TST) (X-RAY DIFFRACTION, 1.80 Å); other
entries of the same protein (9TSU) serve equally well if they hold the same
ligand.

**Ligand.** fixturol (component FXL, chain A,
residue 101), a known drug
(DrugBank DB99999).

**The contact.** Gly14 of chain A approaches the ligand to
3.30 Å with 4 atom contact(s), buries 20.00 Å² of
the interface, and has a relative solvent accessibility of 0.05.
It makes a hydrogen bond to the ligand.

**What the replacement destroys.** Gly14 of chain A touches the ligand at 3.30 A with 4 atom contacts and is almost completely buried (relative solvent accessibility 0.05). Replacing it by arginine adds side-chain volume to a shell that has no room for it, so the larger side chain cannot be fitted without pushing the ligand aside.

**The VPR argument.** The replacement changes the pocket that holds FXL.
Because the ligand is a drug, or the protein a resistance determinant, the expected line of reasoning is drug
resistance: a pocket that binds the drug less well lets the bacterium tolerate a higher concentration of it; in an
enzyme that inactivates the drug, a changed pocket can instead widen the range of drugs it turns over.
A complete answer links three things: the residue is at the interface, the replacement breaks the contact named
above, and the weakened or altered binding changes the bacterium's response to the ligand.

**Expected image.** `teacher/show_mutation.pml` (PyMOL) and `teacher/show_mutation.cxc` (ChimeraX) reproduce it: cartoon of the
protein, the ligand in sticks, Gly14Arg highlighted and labelled, polar contacts between the two drawn as dashes.

## Pitfalls and grading hints

* **Numbering.** The residue is Gly14 in the PDB entry, Gly4 in UniProt and
  codon 4 of the CDS. A student who reports 14 has found it in the structure; a student who
  reports 4 has counted along the sequence. Both are right as long as the student says which
  numbering is used; a student who can relate the two has understood the problem.
* **Codon number and nucleotide position.** The change is at nucleotide 10, in codon
  4. Students often report the codon number (4) as the nucleotide position,
  or the nucleotide position as the residue number. Insist on `c.10` for the nucleotide and codon
  4 for the residue.
* **Homologues.** A search may list near-identical sequences from other strains or species; the student should
  choose the hit with full-length coverage and the highest identity, and should notice that every top hit differs
  from the student's sequence at the same single position.
* **Strain mismatch.** The reference CDS comes from strain FX1, the structure from strain
  FX2. If the two strains' sequences differ, a student comparing against the structure's own
  sequence may find more than one difference; only the change at Gly4 (UniProt numbering)
  is the intended one.
* **Mechanistic proposal.** Grade the reasoning, not the conclusion. Full marks for a proposal that connects the
  residue's contact with the ligand to a plausible change in binding and from there to virulence, pathogenicity or
  drug resistance. Do not require the exact mechanism given above; for an invented mutation there is no
  single right answer.

## Caveat

**This mutation is invented.** It is a structural heuristic, not an experimentally validated variant: the residue
and replacement were chosen because they are predicted to disrupt the contact with the ligand, and no study has
shown that p.Gly4Arg occurs in nature or changes virulence, pathogenicity or drug resistance. Say so to
the students once the exercise is over.
