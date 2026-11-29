# Step 6 — Design the single-nucleotide substitution: `scripts/06_make_snv.py`

`scripts/06_make_snv.py` works on one kit directory that already has a
`mutation` block (step 3), a `protein` block (step 4) and a `cds` block
(step 5). It chooses the one base change of the reference CDS that produces the
best-ranked amino acid change it can, applies it, checks the result, and writes
the file the student receives: `student/sequence.fasta`. The design is
recorded in the `snv` block of `kit.json`.

Everything upstream is analysis; this file is the exercise. The student starts
from it with nothing else: they must identify the gene and species, find the
one difference from the reference, translate it, and interpret it on the
structure.

## Usage

```
python scripts/06_make_snv.py <kit_dir> [--pick N] [--wrap 60] [--plain] [--force] [--verbose]
```

| option      | meaning                                                                                   |
|-------------|-------------------------------------------------------------------------------------------|
| `kit_dir`   | kit directory with a `kit.json` holding the `mutation`, `protein` and `cds` blocks         |
| `--pick N`  | use ranked candidate N (1-based, the rank in the `mutation` block) and fail if one base change cannot make it |
| `--wrap N`  | sequence line length in the FASTA file (default 60); `0` writes the sequence on one line   |
| `--plain`   | also write `student/sequence.txt`, the bare sequence on one line, for pasting into a search box |
| `--force`   | replace an existing `snv` block                                                            |
| `--verbose` | log every base change of the chosen codon and why it was not used                          |

Without `--force`, a kit that already has an `snv` block is left untouched (the
script says so and exits with 0). A re-run without `--plain` removes a
`sequence.txt` left by an earlier run, so the two student files cannot
disagree.

Exit codes:

* `0`: success, or the block is already present.
* `1`: no ranked candidate can be made with one base change, or the `--pick`
  candidate cannot (or does not exist).
* `2`: missing or invalid `kit.json`, or a missing `mutation`, `protein` or `cds`
  block (the message names the script that writes it).
* `3`: the blocks do not describe the same protein, e.g. the CDS does not
  translate into the UniProt sequence of the `protein` block, or the
  `protein` block maps a different candidate list than the `mutation` block
  ranks. Nothing is written.

A failure of the final verification (see below) is a bug in the script, not a
user error, and is raised as `SnvBugError` with a traceback.

```bash
python scripts/06_make_snv.py kits/3IOG
# INFO: candidate 1 (D120P) skipped: needs 2 nucleotide changes (GAC Asp -> Pro)
# INFO: candidate 2 (K224P) skipped: needs 2 nucleotide changes (AAG Lys -> Pro)
# 3IOG: candidate 3 H196P -> c.521A>C (CAT>CCT, transversion; no restriction site changed) p.His174Pro;
#   2 candidate(s) skipped; wrote student/sequence.fasta
```

## Why a ranked list: the candidate walk

Step 3 ranks residue/replacement pairs by structural damage alone, without
looking at the DNA. A single base change cannot produce every amino acid
change. Each codon has nine single-base neighbours, and under the genetic code
these reach only a handful of amino acids: from GAC (Asp) no single change
gives Pro (CCN), and from TGG (Trp) none gives Lys (AAR). The top-ranked pair
may therefore be impossible, so the step takes the whole ranked list and walks
it in order:

1. The candidate's UniProt position (from the `protein` block) becomes a CDS
   codon number: `codon = UniProt position + codon_offset`. The offset comes
   from the `cds` block. It is 0 unless step 5 accepted the leading-Met
   tolerance (+1 when the CDS has an extra leading Met, −1 when it lacks the
   UniProt Met1).
2. The codon must translate to the residue the candidate names. Step 5 has
   already checked the whole translation, so a mismatch here means the blocks
   are inconsistent; that is exit 3.
3. All nine single-base changes of the codon are enumerated and translated
   under the `cds` block's codon table. Those that give the target amino acid
   are kept.
4. If none is kept, the candidate is skipped. The recorded reason gives the
   smallest number of base changes that would be needed, e.g. `needs 2
   nucleotide changes (GAC Asp -> Pro)`. A residue encoded by the start codon
   is skipped too, since changing the start codon would change translation
   initiation rather than one residue.
5. The first candidate with at least one kept change is used. If there is
   none, the script fails and says how many candidates it tried; the remedy
   is to re-run step 3 with a larger `--top`.

`--pick N` skips the walk and uses candidate N. It fails loudly, with the same
reason, if one base change cannot make it.

## Choosing among base changes

Several base changes can give the same amino acid (GGA Gly → AGA or CGA, both
Arg). They are ordered by:

1. **Transition before transversion.** Transitions (A↔G, C↔T) are about twice as
   frequent as transversions in bacterial genomes, even though there are twice
   as many possible transversions. The exercise should look like a mutation
   that could have arisen naturally.
2. **No restriction site change before one that creates or destroys a
   site.** This is a secondary concern. A changed site does not give the answer
   away, but an exercise that stays clear of the common cloning sites is
   tidier and leaves room for a wet-lab follow-up.
3. **Position in the CDS**, as a deterministic tie-break.

Every other base change of the chosen codon is recorded in
`discarded_alternatives` with its reason: a stop codon, synonymous, a
different amino acid, or a less preferred way to reach the target.

### Stop codons

A base change that gives a stop codon is rejected with the reason `creates an
internal stop codon (TAG)`. The target is always an amino acid, so a stop never
competes with the target directly. The rejection is still recorded so that
the teacher can see the codon's full neighbourhood. The final verification
also checks that the whole mutated CDS has no internal stop.

### Restriction sites

The check covers 18 enzymes common in cloning: EcoRI, BamHI, HindIII, XhoI,
NdeI, NcoI, XbaI, SalI, PstI, KpnI, SacI, SmaI, EcoRV, BglII, NheI, SpeI, ClaI
and NotI. Their sites are all palindromic, so scanning one strand covers both
(the script asserts this on import). For each base change, the script compares
the occurrences of each site that overlap the changed base before and after
the change. A site present only after the change is *created*; a site present
only before is *destroyed*. The result for the chosen change is always
recorded, even when the change is the only way to reach the target and is used
anyway.

## Verification

After the change is applied, the script checks:

* the mutated CDS has the same length as the reference and differs from it at
  exactly the recorded nucleotide;
* it has no internal stop under the recorded codon table;
* its translation differs from the translation of the reference at exactly the
  recorded codon, from the intended wild-type residue to the intended
  replacement.

Any failure here means the script has done something other than what it
designed, so it raises `SnvBugError` rather than returning an exit code.

Before any of that, `check_cds` checks that the reference CDS translates into
the `protein` block's UniProt sequence, under the recorded codon table and
codon offset, and that both blocks name the same UniProt accession. A kit whose
`protein` block was recomputed after step 5 is caught this way, before
anything is written.

## The neutral header

```
>BX-B4AF87
ATGATGAAAGGTTGGATGAAGTGTGGATTGGCCGGCGCCGTGGTGCTGATGGCGAGTTTCTGGGGTGGCAGCGTG
…
```

The header is the kit's exercise code and nothing else: `BX-` followed by the
first six hex digits of `sha256("baxter-lite:<kit_id>")`
(`kitstate.exercise_code`), the same code the student slides show on their
title slide (step 8). It names no organism, gene, protein, accession or strain,
and does not say "mutant", "variant" or "mutation". Tasks 1 and 2 of the
exercise are to find the gene and the species from the sequence alone. A header
naming either, or giving an accession, hands both over for free. A word like
"mutant" tells the student what to look for before they have compared the
sequence with anything.

The header is not the kit id, because the kit id is a PDB id: `>1KZN` typed
into a structure database leads straight to the protein and the organism.
(Kits built before this rule had the kit id in the header; re-run this script
with `--force`, or `scripts/09_make_kit.py --force`, to rewrite it. The
step-9 validation pass refuses a header that contains the PDB id.)

The tests check the header against the strict pattern `>BX-` + six hex digits,
check that it is the code of the kit, and check that it contains neither the
kit id nor any of the names and accessions present in the fixture's blocks.

## The `snv` block

```json
"snv": {
  "source": "computed",
  "candidate_rank": 3,
  "candidate_label": "H196P",
  "picked": false,
  "uniprot_accession": "P26918",
  "uniprot_position": 174,
  "cds_source": "https://www.ebi.ac.uk/ena/browser/view/CAA40386.1",
  "codon_table": 11,
  "codon_offset": 0,
  "codon_number": 174,
  "codon_position": 2,
  "cds_position": 521,
  "ref_base": "A",
  "alt_base": "C",
  "codon_ref": "CAT",
  "codon_alt": "CCT",
  "c_notation": "c.521A>C",
  "p_notation": "p.His174Pro",
  "p_numbering": "UniProt P26918",
  "numbering": {
    "chain": "A", "author_residue": "196", "label_seq_id": 147, "uniprot_position": 174, "cds_codon": 174,
    "p_notation_uniprot": "p.His174Pro", "p_notation_author": "p.His196Pro", "author_equals_uniprot": false,
    "author_scheme": "non-sequential", "author_minus_uniprot": [13, 19, 20, 21, 22, 25, 28, 32, 53],
    "insertion_codes": [], "skipped_author_numbers": [[61, 66], [101, 101], "…", [268, 288]],
    "note": "His196 of chain A in the structure (PDB author numbering) is His174 in UniProt P26918 and codon 174 of the CDS. A student who translates the CDS from its start codon counts 174; the structure file, and usually the literature, say 196. …"
  },
  "substitution_type": "transversion",
  "restriction_sites": {"enzymes_checked": ["BamHI", "BglII", "ClaI", "…"], "created": [], "destroyed": []},
  "skipped_candidates": [
    {"rank": 1, "label": "D120P", "reason": "needs 2 nucleotide changes (GAC Asp -> Pro)"},
    {"rank": 2, "label": "K224P", "reason": "needs 2 nucleotide changes (AAG Lys -> Pro)"}
  ],
  "discarded_alternatives": [
    {"c_notation": "c.520C>A", "cds_position": 520, "codon_position": 1, "ref_base": "C", "alt_base": "A",
     "codon_alt": "AAT", "amino_acid": "Asn", "type": "transversion", "reason": "gives Asn, not Pro"},
    "… 7 more …"
  ],
  "verification": {"nucleotide_differences": 1, "residue_differences": 1, "internal_stops": [],
                   "translation_length": 254},
  "student_fasta": "student/sequence.fasta",
  "student_plain": null,
  "wrap": 60
}
```

| field | meaning |
|-------|---------|
| `candidate_rank`, `candidate_label` | the ranked candidate used: its 1-based rank in the `mutation` block and its label in PDB author numbering |
| `picked` | `true` if it was forced with `--pick` |
| `uniprot_accession`, `uniprot_position` | the residue in UniProt numbering |
| `cds_source`, `codon_table`, `codon_offset` | copied from the `cds` block, so the design can be read without it |
| `codon_number` | 1-based codon of the CDS (CDS codon numbering) |
| `codon_position` | 1, 2 or 3 within the codon |
| `cds_position` | 1-based nucleotide position in the CDS, counted from the A of the start codon |
| `ref_base`, `alt_base`, `codon_ref`, `codon_alt` | the base and the codon before and after |
| `c_notation` | HGVS coding-DNA notation, CDS numbering, e.g. `c.521A>C` |
| `p_notation`, `p_numbering` | HGVS protein notation, e.g. `p.His174Pro`, and the numbering it uses (always UniProt) |
| `numbering` | the residue in every numbering the kit meets, and how the structure's numbering relates to UniProt; see below |
| `substitution_type` | `transition` or `transversion` |
| `restriction_sites` | the enzymes checked, and those whose site the chosen change creates or destroys |
| `skipped_candidates` | each candidate ranked above the one used, with the reason it was skipped (empty with `--pick`) |
| `discarded_alternatives` | the other eight base changes of the chosen codon: notation, codon, amino acid (`Ter` for a stop), type and the reason it was not used |
| `verification` | what the final check counted |
| `student_fasta`, `student_plain`, `wrap` | the files written (`student_plain` is `null` without `--plain`) and the line length |

The mutated sequence itself is not stored, as it is the `cds` sequence with
one base replaced.

## Three numberings of one residue

One residue can carry three different numbers in a kit, and they need not
agree:

* **PDB author numbering** (`auth_seq_id`, plus an optional insertion code
  such as `140A`). This is the number the depositors chose. It is what the
  structure file, molecular viewers and the papers on the protein use, and
  what the candidate labels (`H196P`) use, as step 3 reads them from the
  structure.
* **UniProt numbering**: position in the full-length UniProt sequence,
  counting the initiator Met as 1. HGVS `p.` notation uses it.
* **CDS codon numbering**: codon number in the reference CDS, which the
  student translates. It equals the UniProt position unless step 5 accepted
  a leading-Met difference (`codon_offset`). `c.` notation counts nucleotides
  in the same CDS.

(The PDB `label_seq_id`, the index into the modelled SEQRES, is a fourth
number. It is recorded but nobody outside mmCIF uses it.)

Author numbering often differs from UniProt by a constant shift: a construct
without its signal peptide, or a numbering that starts at the mature protein.
For some protein families it follows a **family-specific reference
numbering**. That scheme gives the equivalent residue in every member of the
family the same number, so it skips numbers where a member has a deletion
relative to the reference, and it uses insertion codes where a member has an
insertion. Two of the verified kits are of this kind:

| kit  | protein | scheme | candidate | author | UniProt / CDS codon | how the scheme shows in the mapping |
|------|---------|--------|-----------|--------|---------------------|-------------------------------------|
| 3IOG | CphA, a class B (metallo-) β-lactamase, P26918 | standard class B (BBL) numbering | H196P | His196 | His174 | 8 stretches of author numbers skipped (61–66, 101, 107, 132, 206–208, 212–214, 227–230, 268–288); author − UniProt goes from +13 to +53 |
| 4EV4 | SFC-1, a class A β-lactamase, Q6JP75 | Ambler numbering | E166A | Glu166 | Glu171 | 58 and 253 skipped, insertion 140A; author − UniProt is −5, then −4 |
| 1KZN | DNA gyrase subunit B, P0AES6 | author numbering with insertions | G77R | Gly77 | Gly77 | insertions 82A–82D, 97–100 skipped; the two numberings agree up to 82 |

Glu166 is the catalytic glutamate of the class A β-lactamases and is called
Glu166 in every one of them, whatever its sequence position. A student who
translates the CDS from its start codon counts His174 and Glu171, while the
structure file and the literature say His196 and Glu166. Both are correct.
The teacher should know this in advance. It is also worth teaching: a
student who maps "position 171" onto the structure without converting picks
the wrong residue.

The `numbering` sub-block records all of this, so that later steps (the
teacher notes in particular) can state both numbers without redoing the
mapping:

| field | meaning |
|-------|---------|
| `chain` | the chain of the structure the mapping is for |
| `author_residue` | author number with insertion code, as a string (`"196"`, `"140A"`); `null` if the `protein` block has none |
| `label_seq_id` | the PDB `label_seq_id` |
| `uniprot_position`, `cds_codon` | UniProt position and CDS codon number |
| `p_notation_uniprot` | HGVS `p.` in UniProt numbering, the same as `p_notation` |
| `p_notation_author` | the same change in author numbering, e.g. `p.His196Pro`. This is not HGVS, which numbers from the reference sequence, but it is how the change is named in the literature |
| `author_equals_uniprot` | `true` if the two numbers are the same for this residue |
| `author_scheme` | `sequential` (one constant shift, no insertion codes), `non-sequential`, or `unknown` (the `protein` block has no `mapping`) |
| `author_minus_uniprot` | the shifts author − UniProt seen across the segments of the step-4 mapping, in chain order (segments with insertion codes left out) |
| `insertion_codes` | author numbers with insertion codes in the chain |
| `skipped_author_numbers` | `[first, last]` ranges of author numbers jumped over where UniProt runs on without a break. A stretch missing from the model breaks both numberings and is not listed |
| `note` | one or two plain-language sentences for the teacher, e.g. "His196 of chain A in the structure (PDB author numbering) is His174 in UniProt P26918 and codon 174 of the CDS. A student who translates the CDS from its start codon counts 174; the structure file, and usually the literature, say 196. …" |

The script cannot tell *which* family scheme is in use (Ambler, BBL, Kabat for
antibodies, …), since nothing in the structure names it. It only reports that
the numbering is not a plain shift, and how it departs. When the two numbers
differ, the note is also logged at INFO level.

## Tests

`tests/test_06_make_snv.py` runs offline on `tests/fixtures/kit_ready/`. This
is a synthetic entry 9TST with hand-written `mutation`, `protein` and `cds`
blocks for an invented 19-residue protein and its 60-nt CDS. Author numbering
is UniProt + 10. The candidates are:

| rank | label | codon         | outcome                                                       |
|------|-------|---------------|---------------------------------------------------------------|
| 1    | W13K  | 3 TGG         | needs 2 changes; skipped                                      |
| 2    | G14R  | 4 GGA         | used by default: `c.10G>A` (transition) `p.Gly4Arg`; `c.10G>C` (transversion) discarded |
| 3    | E17K  | 7 GAA         | `c.19G>A` `p.Glu7Lys`, destroys the EcoRI site at nt 19       |
| 4    | H19W  | 9 CAT         | needs 3 changes                                               |
| 5    | D20V  | 10 GAT        | `c.29A>T` (transversion) `p.Asp10Val`                         |

The tests cover:

* the skipped top candidate and its reason;
* exactly one nucleotide and one residue difference, at the recorded
  positions;
* hand-checked `c.`/`p.` notation for three candidates;
* the transition preference;
* the stop-codon rejection (TGG → TAG/TGA);
* the restriction-site record and preference;
* the leading-Met codon offset;
* the `numbering` sub-block: author, UniProt and codon numbers and the
  sequential +10 shift of the fixture, an Ambler-like mapping with skipped
  numbers, an insertion code and a disordered stretch, and a `protein` block
  with no mapping;
* the neutral header;
* `--wrap` and `--plain`;
* `--pick` on unreachable and out-of-range candidates;
* a list with no reachable candidate;
* a CDS that does not translate into the protein (nothing written);
* a missing block;
* the `--force` rule.

```bash
python -m pytest tests/test_06_make_snv.py
```

## Verified kits (2026-11-29)

Each student file was compared with the reference CDS by an independent global
alignment (`Bio.Align.PairwiseAligner`, match 1, mismatch −1, gap open −5,
extend −1), of both the nucleotide sequences and their translations. In every
case the alignment has no gaps and exactly one mismatch, at the position the
block records.

| kit  | candidate used | skipped        | change                     | type         | alignment, nt         | alignment, aa       |
|------|----------------|----------------|----------------------------|--------------|-----------------------|---------------------|
| 1KZN | 1 G77R         | none           | `c.229G>C` `p.Gly77Arg`    | transversion | 2415/2415, 1 mismatch at 229 G→C | 804/804, 1 mismatch at 77 G→R |
| 3IOG | 3 H196P        | D120P, K224P (2 changes each) | `c.521A>C` `p.His174Pro` | transversion | 765/765, 1 mismatch at 521 A→C | 254/254, 1 mismatch at 174 H→P |
| 4EV4 | 1 E166A        | none           | `c.512A>C` `p.Glu171Ala`   | transversion | 930/930, 1 mismatch at 512 A→C | 309/309, 1 mismatch at 171 E→A |

In all three kits the only base change that reaches the target is a
transversion, so the transition preference did not come into play. No
restriction site was created or destroyed.

## Known limitations

* The restriction-site list is fixed in the script. It covers common 6- and
  8-cutters, not 4-cutters, which occur too often to avoid.
* The transition preference is a plausibility heuristic. It does not model
  the mutational spectrum of a particular species or the codon usage of the
  gene.
* Only single-base substitutions are designed. A candidate two changes away is
  skipped, never built from two substitutions.
