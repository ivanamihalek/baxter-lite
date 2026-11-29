# Step 4 — Protein sequence and residue numbering map: `scripts/04_protein_sequence.py`

`scripts/04_protein_sequence.py` works on one kit directory that already has a
`mutation` block (step 3). It fetches the full-length UniProt sequence of the
kit's protein and aligns it with the SEQRES of the structure. It then maps every
residue across the three numbering systems and places every ranked candidate in
all three, with its `p.` notation. Every difference between the deposited
construct and UniProt is recorded and classified. The result is the `protein`
block of `kit.json` plus two FASTA files in `work/`.

The step exists because a mapping error that goes unnoticed gives a kit that
looks perfect and is wrong. The student would find the mutation at a position
that is not the interface residue the exercise is about. So the script
**refuses to continue** when the mapping cannot be established, rather than
guessing.

## Usage

```
python scripts/04_protein_sequence.py <kit_dir> [--uniprot ACCESSION] [--min-identity 0.95]
       [--cache-dir DIR] [--force] [--verbose]
```

| option           | meaning                                                                                  |
|------------------|------------------------------------------------------------------------------------------|
| `kit_dir`        | kit directory with a `kit.json` holding a `mutation` block (from `scripts/03_design_mutation.py`) |
| `--uniprot`      | UniProt accession to map to, instead of the one in the mmCIF `_struct_ref` (isoforms as `P12345-2`) |
| `--min-identity` | lowest acceptable sequence identity over the aligned region, 0–1 (default 0.95)          |
| `--cache-dir`    | where UniProt responses are cached (default `.cache` in the repository)                  |
| `--force`        | replace an existing `protein` block                                                      |
| `--verbose`      | log the cache hits and the files used                                                    |

Without `--force`, a kit that already has a `protein` block is left untouched
(the script says so and exits with 0).

Exit codes:

* `0`: success, or the block is already present.
* `1`: an abort condition (see below).
* `2`: missing or invalid `kit.json`, or no `mutation` block.
* `3`: the structure file is missing, unreadable or has no `_pdbx_poly_seq_scheme`.
* `4`: the UniProt sequence could not be obtained.

```bash
python scripts/04_protein_sequence.py kits/4EV4
# INFO: fetching https://rest.uniprot.org/uniprotkb/Q6JP75.fasta
# INFO: SEQRES (283 aa) vs UniProt Q6JP75 (309 aa): 280/283 identical, identity 98.94%, 0 internal gaps
# 4EV4 chain A -> UniProt Q6JP75 (Q6JP75_SERFO), identity 98.94%; conflicts: 1 engineered_mutation,
#   1 modified_residue, 1 not_in_construct, 2 sequence_variant, 1 unresolved; best candidate E166A = p.Glu171Ala
```

## Three numbering systems

| system | where it comes from | what it numbers | typical surprises |
|--------|---------------------|-----------------|-------------------|
| **PDB author** (`auth_seq_id` + insertion code) | chosen by the depositors | the residues in the coordinates, as papers and PyMOL/ChimeraX show them | starts after a tag or a cleaved signal peptide; follows a historical homologue (Ambler numbering of class A β-lactamases, BBL numbering of metallo-β-lactamases); skips numbers; has insertions `100A`, `100B`; negative numbers for tags |
| **SEQRES / label** (`label_seq_id`) | the PDB, 1…N along the entity sequence | every residue of the construct, observed or not | includes tags and unresolved residues; never has gaps or insertion codes |
| **UniProt** | position in the full-length UniProtKB sequence | the natural protein, from its initiator methionine | the construct rarely starts at 1 (signal peptide, domain construct); engineered mutations and strain differences |

The CDS (step 5) translates into the UniProt sequence. So the `p.` notation of
the kit, and the codon step 6 changes, are in UniProt numbering. The student
sees author numbering in a viewer and UniProt numbering in a sequence search.
The teacher notes need both.

### Which source is authoritative for which mapping

* **Author ↔ SEQRES: `_pdbx_poly_seq_scheme` of the mmCIF file.** It lists
  every SEQRES position with its author number and insertion code, and marks
  the residues that have no coordinates. Nothing is inferred here. In
  particular, author numbers are never assumed to be consecutive. A candidate
  whose author and label numbers in the `mutation` block do not agree with this
  table aborts the run.
* **SEQRES ↔ UniProt: the alignment.** `Bio.Align.PairwiseAligner`, global
  mode, BLOSUM62. Internal gaps open at −10 and extend at −0.5; end gaps are
  free, so the part of UniProt the construct leaves out costs nothing. The
  depositors' own `_struct_ref_seq` and `_struct_ref_seq_dif` records are only
  **cross-checked** against the result. Disagreements are logged and stored in
  `crosscheck`, but they do not change the mapping. This is deliberate: in 1KZN
  `_struct_ref_seq` is one residue off against the current UniProt sequence,
  while the alignment agrees with SIFTS (see the table below).
* Author ↔ UniProt is the composition of the two.

### Terminal trimming

Free end gaps are not enough on their own. A construct whose His-tag replaces a
signal peptide has two overhangs on the same side, and only one of them can be
an end gap. The aligner then pairs the tag with the signal peptide. Two rules
undo that:

1. **Score trimming.** Starting from each end of the alignment, the stretch
   whose running score (BLOSUM62 plus internal gap penalties) falls below zero
   is unpaired, exactly where a local alignment would have ended.
2. **Depositor annotation.** A terminal SEQRES residue is never paired if
   `_struct_ref_seq_dif` marks it as an expression tag or cloning artefact, or
   if it lies outside every `_struct_ref_seq` segment of the accession. Such
   residues are by definition not part of the database sequence. The rule only
   removes pairs at the ends of the alignment.

`alignment.trimmed_terminal_pairs` counts the pairs each rule removed. In the
test fixture both fire: score trimming removes 4 tag–signal pairs and the
annotation the remaining 6.

## UniProt

The accession comes from `_struct_ref` (`db_name` `UNP`, the target entity;
`pdbx_db_isoform` if set), or from `--uniprot`. If an entity refers to several
UniProt entries (a chimera), the first one is used and a warning names the
others. The record is fetched as FASTA from
`https://rest.uniprot.org/uniprotkb/<ACC>.fasta` and cached under
`.cache/uniprot/fasta/<ACC>.fasta`.

Accessions change. A **merged** accession is redirected by UniProt itself; the
block then records both the requested and the current accession. A
**demerged** accession, like P06982 (1KZN) which became P0AES6/P0AES7/P0AES8
for three *E. coli* strains, returns an empty FASTA. The script then reads the
entry's status JSON (cached under `.cache/uniprot/status/`) and aligns every
replacement. It picks the one with the highest identity to the SEQRES; ties go
to the structure's own taxon, then to a reviewed entry, then to the order
UniProt gives. The choice is recorded in `accession_note`. A deleted accession
without replacements is exit code 4; pass `--uniprot`.

The FASTA header gives the entry name, protein name, organism (`OS`), taxon
(`OX`), the primary gene name (`GN`) and the sequence version (`SV`).
Unreviewed (TrEMBL) entries often have no `GN`. Their gene name is then only
in `structure_source.gene`, which is the depositors' text.

## Conflicts

Every difference between the construct and UniProt, plus every run of residues
without coordinates, is one record in `conflicts`. The records are sorted along
the SEQRES. A substitution or an extra residue takes its class from the
`_struct_ref_seq_dif.details` text where the depositors annotated it.

| class | what it is | taken from | matters to the student? |
|-------|-----------|------------|-------------------------|
| `engineered_mutation` | a residue the depositors changed on purpose (`engineered mutation`) | `_struct_ref_seq_dif` | **yes**: the structure differs from what the CDS encodes; often the published mutation itself (4EV4 E166A, 3IOG N220G) |
| `sequence_variant` | natural variant, database conflict, `SEE REMARK 999` | `_struct_ref_seq_dif` | **yes**: the structure's strain differs from the UniProt entry at that position; the student may notice |
| `expression_tag` | an affinity tag or protease-site remnant not in UniProt (annotated, or an unannotated terminal extension) | `_struct_ref_seq_dif`, alignment | no, but explains why the structure numbering does not start at 1 |
| `cloning_artefact` | cloning artefact, linker, initiating methionine, leader | `_struct_ref_seq_dif` | no |
| `modified_residue` | a non-standard residue standing for its parent, e.g. MSE for Met, HAR for Arg | `_pdbx_poly_seq_scheme`, `_entity_poly` | rarely; selenomethionine is a crystallographer's tool |
| `insertion` | internal SEQRES residues not in UniProt, unannotated | alignment | check by hand |
| `deletion` | internal UniProt residues missing from the construct | alignment | check by hand |
| `not_in_construct` | UniProt residues before or after the construct (signal peptide, other domains) | alignment | yes, for the "where does the structure start" question |
| `unresolved` | SEQRES residues without coordinates: `N-terminal`, `C-terminal` or an `internal` loop | `_pdbx_poly_seq_scheme` | sometimes: a disordered loop next to the ligand is worth saying |
| `unexplained_mismatch` | a substitution nobody annotated | alignment | **check by hand** before using the kit |
| `other_annotated` | an annotated difference whose `details` text matched none of the above | `_struct_ref_seq_dif` | read `details` |

A conflict record: `class`, `position` (`N-terminal`, `C-terminal`,
`internal`), `annotated`, `details` (the mmCIF text, or `null`), the ranges
`label_seq_id`, `author` and `uniprot` (each `[first, last]` or `null`),
`structure_residues` and `uniprot_residues` (one-letter strings or `null`), and
a plain-language `description` the teacher notes can quote.

## Abort conditions

The run stops with exit code 1, and writes neither the block nor the FASTA
files, if:

* **Identity is too low.** Sequence identity over the aligned columns is below
  `--min-identity`. The message gives the identity and the counts as
  percentages. It usually means the wrong accession (UniProt may also have
  reassigned it — P00000, the fixture's made-up accession, now belongs to a
  mussel defensin), a chimera, or a heavily engineered construct.
* **A candidate does not match UniProt.** The candidate maps to a UniProt
  residue of a different type from the one in the structure. The message names
  the residue and its author and label numbers, the UniProt position, and both
  identities, for example: `candidate Trp50: author 50 (label_seq_id 45) maps to
  UniProt 48 of P00000, but the structure has TRP there and UniProt has PHE
  (Phe48)`. **The one accepted difference** is a residue annotated as an
  engineered mutation, *when the candidate's wild type is the UniProt residue*.
  The entry is then the published mutant (step 3 sets the wild type that way).
  The candidate gets a `note`, and the natural CDS will carry the UniProt
  residue.
* **A candidate is inconsistent in other ways.** Its wild type differs from a
  UniProt residue that does agree with the structure. Or it lies in a tag (no
  UniProt position). Or its author and label numbers disagree with
  `_pdbx_poly_seq_scheme`. Or its residue name differs from the SEQRES there.
* **There is no UniProt reference.** The structure has none and no `--uniprot`
  was given.

## The `protein` block

```json
"protein": {
  "source": "https://www.uniprot.org/uniprotkb/Q6JP75/entry",
  "accession": "Q6JP75",
  "requested_accession": "Q6JP75",
  "accession_source": "mmCIF _struct_ref",
  "accession_note": null,
  "entry_name": "Q6JP75_SERFO",
  "reviewed": false,
  "protein_name": "beta-lactamase",
  "organism": "Serratia fonticola",
  "taxon_id": 47917,
  "gene_names": [],
  "sequence_version": 1,
  "uniprot_sequence": "MSRTGRLSVFFSAIFPLLTLTNMAEAASQP...",
  "structure_file": "work/4EV4.cif.gz",
  "chain": "A",
  "entity_id": "1",
  "label_asym_id": "A",
  "entity_description": "Carbapenem-hydrolizing beta-lactamase SFC-1",
  "structure_source": {"organism": "Serratia fonticola", "taxon_id": 47917, "strain": "UTAD54",
                       "gene": "BLASFC-1, SFC-1"},
  "seqres_sequence": "ASQPPQVTVDKLKRLENDFGGRIGVYAIDT...",
  "alignment": {"method": "Bio.Align.PairwiseAligner, global, BLOSUM62", "open_gap_score": -10.0,
                "extend_gap_score": -0.5, "end_gap_score": 0.0, "aligned_columns": 283, "identical": 280,
                "identity": 0.9894, "seqres_coverage": 1.0, "uniprot_coverage": 0.9159, "internal_gaps": 0,
                "internal_gap_residues": 0,
                "trimmed_terminal_pairs": {"n_terminal": 0, "c_terminal": 0, "annotated_tag": 0},
                "score": 1446.0},
  "min_identity": 0.95,
  "crosscheck": [],
  "conflicts": [
    {"class": "engineered_mutation", "position": "internal", "annotated": true,
     "details": "engineered mutation", "label_seq_id": [145, 145], "author": ["166", "166"],
     "uniprot": [171, 171], "structure_residues": "A", "uniprot_residues": "E",
     "description": "engineered mutation: UniProt Glu171 is Ala166 in the structure (author numbering, ...)"}
  ],
  "mapping": [
    {"label_seq_id": [1, 36], "author": ["22", "57"], "uniprot": [27, 62]},
    {"label_seq_id": [37, 118], "author": ["59", "140"], "uniprot": [63, 144]},
    {"label_seq_id": [119, 119], "author": ["140A", "140A"], "uniprot": [145, 145]}
  ],
  "candidates": [
    {"rank": 1, "label": "E166A", "auth_seq_id": 166, "auth_ins_code": null, "label_seq_id": 145,
     "uniprot_position": 171, "structure_residue": "ALA", "uniprot_residue": "GLU", "replacement": "ALA",
     "p_notation": "p.Glu171Ala",
     "note": "the structure carries the engineered alanine; the natural CDS encodes glutamate"}
  ],
  "fasta": {"uniprot": "work/protein_uniprot.fasta", "seqres": "work/protein_seqres.fasta"}
}
```

(Shortened. The real block holds the full sequences, all conflicts, all
segments and all candidates.)

| key | meaning |
|-----|---------|
| `source` | the UniProtKB entry page of the accession mapped to |
| `accession`, `requested_accession`, `accession_source`, `accession_note` | the accession used; the one asked for (from the mmCIF or `--uniprot`); where that came from; why they differ, or `null` |
| `entry_name`, `reviewed`, `protein_name`, `organism`, `taxon_id`, `gene_names`, `sequence_version` | from the UniProt FASTA header (`reviewed` is Swiss-Prot) |
| `uniprot_sequence` | the full-length UniProt sequence: the target that step 5's CDS must translate into |
| `structure_file`, `chain`, `entity_id`, `label_asym_id`, `entity_description` | the structure and the chain the SEQRES was read from (`chain` is the author chain id) |
| `structure_source` | organism, taxon, strain and gene of the entity as deposited (`_entity_src_gen`, `_entity_src_nat` or `_pdbx_entity_src_syn`), for step 5 to compare strains |
| `seqres_sequence` | the SEQRES in one-letter code, modified residues as their parent, `X` if none |
| `alignment` | method and gap scores; `identity` over the aligned columns; `seqres_coverage` and `uniprot_coverage` (aligned columns over each length); internal gap openings and residues; terminal pairs removed by each trimming rule; raw score |
| `min_identity` | the threshold the run was checked against |
| `crosscheck` | disagreements between the alignment and `_struct_ref_seq` / `_struct_ref_seq_dif`, as sentences; empty if none |
| `conflicts` | see above |
| `mapping` | the mapping table, as maximal runs in which label, author and UniProt numbering all advance by one. A run ends at an insertion code, a jump in author numbering, a gap on either side, or where residues start or stop having a UniProt position. `uniprot` is `null` for a run not in UniProt (a tag). Every SEQRES residue is in exactly one run. |
| `candidates` | one per ranked entry of the `mutation` block, in the same order: author number and insertion code, label number, UniProt position, residue in the structure and in UniProt, the replacement, `p_notation`, and a `note` for the engineered-mutation case |

The mapping is stored as runs, not one row per residue, so that the block stays
readable. To get the UniProt position of author residue *n*, find the run whose
`author` range contains it and add its offset from the run's start. For a run
of length one (an insertion code) the answer is the run's single UniProt value.

`p_notation` is HGVS protein notation, `p.` + UniProt residue (three letters) +
UniProt position + replacement (three letters), for example `p.Ser130Gly`.

## The FASTA files

These are working files for the teacher, not student material, so their
headers say everything.

* `work/protein_uniprot.fasta`: `>Q6JP75 Q6JP75_SERFO beta-lactamase |
  OS=Serratia fonticola OX=47917 GN=? SV=1 | full-length UniProt sequence, 309
  aa | kit 4EV4: the construct covers UniProt 27-309`
* `work/protein_seqres.fasta`: `>4EV4_A Carbapenem-hydrolizing beta-lactamase
  SFC-1 | SEQRES of entity 1, chain A (label_asym_id A), 283 aa, label_seq_id
  1-283, author 22-305, observed author 22-292 | aligned to UniProt Q6JP75:
  UniProt 27-309, identity 98.94%`

## Tests

```bash
python -m pytest tests/test_04_protein_sequence.py              # offline
python -m pytest tests/test_04_protein_sequence.py -m network   # 4EV4 against RCSB and UniProt
```

The offline fixture is `tests/fixtures/kit_mutation/`, a kit with a
hand-written `mutation` block. Its `work/9TST.cif` is a **synthetic** entry
(CA atoms only), and `tests/fixtures/uniprot_P00000.fasta` is its synthetic
UniProt record. `tests/fixtures/make_kit_mutation.py` regenerates all three.
The construct is:

* a 20-residue His-tag, annotated and unresolved, in place of the 23-residue
  signal peptide, so the first observed residue is UniProt 24 at author 26;
* author = UniProt + 2 up to author 100, then insertions `100A` and `100B`
  (UniProt 99 and 100), then author = UniProt;
* an engineered Ser70Ala (author 72), a selenomethionine, an unresolved loop
  UniProt 120–127, unresolved C-terminal residues, and UniProt 151–160 left
  out.

The tests check:

* the uniform offset before the insertion codes and the absence of drift after
  them;
* that the loop does not shift the numbering;
* that the tag has no UniProt position, even with its `_struct_ref_seq_dif`
  rows removed;
* the classification of every conflict, and that the engineered mutation does
  not abort;
* the `p.` notation of the four candidates and a few hand-checked cases;
* both abort messages (a tampered UniProt residue under a candidate, and
  `--min-identity 1.0`), plus a `mutation` block that disagrees with the SEQRES;
* demerged-accession resolution from a cached status record;
* the block, the provenance, `--force`, and that both FASTA files parse with
  `Bio.SeqIO` and match the block.

## Verified entries (2026-11-28)

Each run was compared, segment by segment, with the PDBe SIFTS mapping
(`https://www.ebi.ac.uk/pdbe/api/mappings/uniprot/<id>`) for chain A.

| entry | protein, numbering scheme | UniProt | mapping found | SIFTS | best candidate |
|-------|---------------------------|---------|---------------|-------|----------------|
| 1KZN | *E. coli* GyrB 24-kDa domain; insertions 82A–82D, author numbering skips 97–100 | P06982 (demerged) → **P0AES6** | label 1–205 = UniProt 15–219; author 15–82 = UniProt 15–82, 82A–82D = 83–86, 83–96 = 87–100, 101–219 = 101–219 | P0AES6, label 1–205 = UniProt 15–219 ✔ | G77R = p.Gly77Arg |
| 4EV4 | SFC-1 class A carbapenemase, **Ambler numbering** (no 58, insertion 140A, no 253) | Q6JP75 | label 1–283 = UniProt 27–309; author 166 = UniProt 171 | label 1–283 = UniProt 27–309 ✔ | E166A = **p.Glu171Ala** (the engineered catalytic-glutamate mutant) |
| 3IOG | CphA metallo-β-lactamase, **BBL numbering** (author 41 = UniProt 28, many skips) | P26918 | label 1–227 = UniProt 28–254; author 120 = UniProt 99 | label 1–227 = UniProt 28–254 ✔ | D120P = p.Asp99Pro |

1KZN is the case the cross-check exists for. Its `_struct_ref_seq` puts label 1
at UniProt 14, but the alignment and SIFTS both put it at 15 (author numbering
equals UniProt numbering). Both disagreements are in the block's `crosscheck`.
4EV4 and 3IOG have non-zero author/UniProt offsets that change along the chain.
4EV4 also shows a modified residue (HAR, *N*-ω-hydroxy-arginine, at author 100)
and two `SEE REMARK 999` strain variants. 3IOG carries the known engineered
N220G.

## Known limitations

* **One UniProt entry per entity.** A chimera or fusion construct mapped to two
  entries uses only the first. The other part shows up as insertions or a tag.
* **The SEQRES is the depositors' sequence.** Where it disagrees with what was
  actually crystallised, this step cannot know.
* Microheterogeneity (two residue types at one SEQRES position) keeps the first
  component listed.
* Gene names are the FASTA `GN` field only: the primary name, no synonyms or
  locus tags.
* A demerged accession is resolved by sequence identity. When several
  replacements are identical over the construct, the choice between strains is
  a tie-break (taxon, reviewed, UniProt order) and may not be the strain that
  was crystallised. `structure_source.strain` is there for step 5 to check.
