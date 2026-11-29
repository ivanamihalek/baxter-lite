# Step 4 — Protein sequence and residue numbering map

**Script:** `scripts/04_protein_sequence.py`
**Doc:** `doc/04_protein_sequence.md`
**Test:** `tests/test_04_protein_sequence.py`

## Read first

@README.md
@.claude/CLAUDE.md
@doc/kit_schema.md
@baxterlite/kitstate.py

## Context

A Baxter-lite exercise kit asks the student to find a single nucleotide
difference in a bacterial coding sequence, translate it into an amino acid
change, and locate that change on the protein structure at the interface with a
bound ligand. Three coordinate systems therefore have to agree: the residue
numbering used in the structure's coordinates (PDB author numbering), the
position in the SEQRES sequence of the same entity, and the position in the
full-length UniProt sequence that a coding sequence will translate into.

They routinely disagree. Structures start after a cleaved tag or an unresolved
N-terminus, carry expression artefacts and engineered mutations, have
insertions numbered 100A/100B, and sometimes renumber according to a
historically significant homologue. A one-off error here produces a kit that
looks perfect and is wrong — the student would find a mutation at a position
that is not the interface residue the exercise is about.

This step exists to make that mapping explicit, checked, and recorded, and to
refuse to continue when it cannot be established.

## Input / output

* Input: `kit.json`, which holds `pdb_id` and a `mutation` block whose
  `ranked` list gives candidate (residue, replacement) pairs with the residue
  identified in both PDB author and label/SEQRES numbering; the mmCIF in
  `work/`.
* Output: `work/protein_uniprot.fasta`, `work/protein_seqres.fasta`, and the
  `protein` block in `kit.json`.

The `protein` block contains: UniProt accession and entry name, organism name
and taxon id, gene name(s), the full-length UniProt sequence, the SEQRES
sequence, alignment statistics (identity, coverage, gap count), the list of
conflicts found, the mapping table, and for every candidate from the
`mutation` block its position in author, SEQRES and UniProt numbering plus the
`p.` notation (for example `p.Ser130Gly`).

## What to implement

* Read the SEQRES one-letter sequence of the target entity from the mmCIF, and
  fetch the full UniProt sequence for the accession (from the mmCIF database
  cross-reference, or `--uniprot` to override). Cache the UniProt response
  under `.cache/`.
* Align them with `Bio.Align.PairwiseAligner`, global mode, BLOSUM62, gap
  penalties chosen so that terminal truncations are cheap and internal gaps are
  not. Derive the author → SEQRES → UniProt mapping from the alignment plus the
  mmCIF `pdbx_poly_seq_scheme` correspondence between author and label
  numbering, which is authoritative and must take precedence over anything
  inferred.
* Record every conflict: engineered mutation, affinity tag, unresolved region,
  mismatch of unknown origin. Classify each one, as the teacher documentation
  has to mention them and some of them are legitimately interesting to the
  student.
* Verify that each candidate residue maps to a UniProt position whose amino
  acid identity **matches** the residue name in the structure. Abort with a
  message naming the residue, both numbers and both identities if it does not.
  Fail, too, if sequence identity over the aligned region falls below
  `--min-identity` (default 0.95).
* Write both FASTA files with informative headers — these are working files for
  the teacher, not student material.

### CLI

```
python scripts/04_protein_sequence.py <kit_dir> [--uniprot ACCESSION]
       [--min-identity 0.95] [--force] [--verbose]
```

## Independent test — `tests/test_04_protein_sequence.py`

Commit `tests/fixtures/kit_mutation/kit.json` — a kit with a hand-written
`mutation` block — the trimmed mmCIF it refers to, and a stored UniProt FASTA
at `tests/fixtures/uniprot_P00000.fasta`, so this step runs offline and without
any other script having been run. Make the fixture interesting: the structure
should begin at UniProt residue 24, contain one engineered mutation and one
unresolved loop.

Offline:

* The mapping places the fixture's first observed residue at the expected
  UniProt position, and the offset is uniform where no gaps intervene.
* A residue after the unresolved loop maps correctly, i.e. the loop does not
  shift the numbering.
* The engineered mutation appears in the conflict list, classified, and does
  not abort the run.
* A candidate residue whose structure identity disagrees with the mapped
  UniProt residue aborts, and the message names both positions and both
  identities.
* Identity below `--min-identity` aborts with its own message.
* `p.` notation is built with correct three-letter codes and the UniProt
  position, for a handful of hand-checked cases.
* Insertion codes (100A, 100B) in the fixture are handled without the mapping
  drifting.
* Both FASTA files are written, parse with `Bio.SeqIO`, and their sequences
  match the block.

Marked `@pytest.mark.network`:

* One real entry with a known UniProt offset maps to the documented numbering.

## Definition of done

1. The script runs on at least three real entries, one of which is known to
   have a non-zero author/UniProt offset, and the mapping is verified by hand
   against the entry's SIFTS or UniProt page; record them in the doc.
2. `python -m pytest tests/test_04_protein_sequence.py` passes offline.
3. `doc/04_protein_sequence.md` exists, explains the three numbering systems
   and which source is authoritative for each mapping, documents the `protein`
   block, the conflict classes and the abort conditions, and is listed in
   `doc/index.md`.
4. The **Departures from the plan** section below is filled in.
5. The `Status` cell for step 4 in `.claude/plans/MASTER_PLAN.md` reads `done`.

## Departures from the plan

* **Global alignment plus terminal trimming.** A plain global alignment with
  free end gaps pairs a His-tag with the signal peptide it replaces, because
  only one of the two overhangs can be an end gap. Two rules were added after
  the alignment: score trimming (a terminal stretch with a negative running
  score is unpaired, as a local alignment would end there), and never pairing
  terminal SEQRES residues that `_struct_ref_seq_dif` marks as tag or cloning
  artefact, or that lie outside the `_struct_ref_seq` label range. The fixture
  needs both rules. See "Terminal trimming" in `doc/04_protein_sequence.md`.
* **Engineered mutations at a candidate do not abort.** The plan says a
  candidate must match the UniProt residue type exactly. A residue annotated as
  an engineered mutation is accepted when the candidate's wild type is the
  UniProt residue: the entry is then the published mutant, as step 3 records it
  (4EV4 E166A). Without this exception the published mutation of a real kit
  would abort the run. Every other mismatch still aborts.
* **Inactive UniProt accessions.** These are not in the plan, but the 1KZN kit
  needs this. P06982 was demerged into P0AES6/P0AES7/P0AES8, and the FASTA
  endpoint returns an empty body. The script reads the status record and
  chooses the replacement with the highest identity to the SEQRES, recording
  the choice in `accession_note`.
* **Extra CLI option `--cache-dir`**, as in step 2. The offline tests put the
  stored UniProt FASTA into a temporary cache through it. The cache holds plain
  FASTA files (`.cache/uniprot/fasta/<ACC>.fasta`) rather than JSON, so that
  the cached record is the same format as the committed fixture.
* **The mapping table is stored as runs** (maximal stretches where label,
  author and UniProt numbering advance together), not one row per residue, to
  keep `kit.json` readable. Every residue is in exactly one run.
* **The fixture mmCIF is synthetic, not trimmed from a real entry**, with CA
  atoms only. No real entry is small and has a signal peptide replaced by a
  tag, insertion codes, an engineered mutation and an unresolved loop all at
  once. `tests/fixtures/make_kit_mutation.py` regenerates it.
* **P00000 is a real accession now.** The plan's placeholder accession belongs
  to a mussel defensin (DEFGA_MYTGA) in UniProt release 2026_04. The fixture
  keeps the accession and works offline from its stored FASTA; a run with
  network access but no cached record would fetch the defensin and abort on
  identity (50%). This is noted in the doc.
* **Third real entry**: 3IOG, whose kit was built for this purpose with steps
  0, 2 and 3 (`kits/3IOG/`). All three entries (1KZN, 4EV4, 3IOG) were checked
  against the PDBe SIFTS segment mapping, not the UniProt web page.
* Gene names are only the FASTA `GN` field (the primary name). The UniProt JSON
  with synonyms and locus tags is not fetched.
