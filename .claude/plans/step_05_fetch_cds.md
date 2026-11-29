# Step 5 — Fetch and validate the reference CDS

**Script:** `scripts/05_fetch_cds.py`
**Doc:** `doc/05_fetch_cds.md`
**Test:** `tests/test_05_fetch_cds.py`

## Read first

@README.md
@.claude/CLAUDE.md
@doc/kit_schema.md
@baxterlite/kitstate.py

## Context

A Baxter-lite exercise kit hands the student a bacterial coding DNA sequence
with one nucleotide changed and asks them to identify the gene and the species,
find the difference against the reference sequence, and work out the protein
consequence. The sequence they receive must therefore be a *real* coding
sequence of a real bacterial gene: identifiable by a sequence search, with a
reference that a student will actually find, translating exactly into the
protein of the structure the exercise is built on.

This step obtains that reference coding sequence. It works on one kit directory
in which the protein has already been resolved and recorded in `kit.json` as
the `protein` block — UniProt accession and entry name, organism name and taxon
id, gene names, and the full-length UniProt sequence, which is the target the
translation must reproduce.

The validation here is the point of the step, not a formality. A CDS that is
nearly right — a different strain, a different start codon, a frameshifted
variant record — yields an exercise in which the student finds several
differences instead of one, and the exercise falls apart.

## Input / output

* Input: `kit.json` with the `protein` block.
* Output: `work/reference_cds.fasta` (informative header; this is a teacher
  working file) and the `cds` block in `kit.json`.

The `cds` block contains: `source` database and the accession(s) used, the
protein id the CDS was reached through, organism and strain, nucleotide length,
codon table used, the full nucleotide sequence, the translation check results,
and a `strain_matches_structure` flag with the structure's strain for
comparison.

## What to implement

### Resolution order

1. UniProt cross-references to EMBL/ENA (an `EMBL` entry with a protein id) →
   fetch the coding sequence through the ENA browser API.
2. NCBI E-utilities: `elink` from the protein accession to the nucleotide
   record, then `efetch` of the coding region. E-utilities require a contact
   address; read it from `NCBI_EMAIL` and fail with a clear message when it is
   unset. Respect the rate limit.
3. `--cds FILE` for a sequence supplied by hand, for the cases where automatic
   resolution fails. This path is normal, not exceptional — document it.

Cache all responses under `.cache/`.

### Validation — all of it hard

* Length divisible by three.
* A recognised start codon, a single terminal stop codon, no internal stop.
* Translation under `--table` (default 11, the bacterial table) **identical**
  to the UniProt sequence from the `protein` block.
* Tolerated, with a recorded note: a leading methionine present in the
  translation but absent from UniProt (or the reverse), and a documented
  alternative translation start. Everything else is a failure that names the
  first few mismatching positions.

### Strain

Prefer a CDS from the same strain as the structure, since strain differences
introduce extra sequence differences the student would also find. When only a
different strain is available, record the mismatch — this has to reach the
teacher documentation, and it can be turned into a deliberate discussion point.

### CLI

```
python scripts/05_fetch_cds.py <kit_dir> [--cds FILE] [--accession ACC]
       [--table 11] [--prefer-strain STRAIN] [--force] [--verbose]
```

## Independent test — `tests/test_05_fetch_cds.py`

Commit `tests/fixtures/kit_protein/kit.json` — a kit with a hand-written
`protein` block holding a short real protein sequence — plus
`tests/fixtures/reference_cds.fasta` which translates to it exactly, and a
stored ENA response at `tests/fixtures/ena_cds_response.txt`. This step is then
testable offline through `--cds` and through the stored response, without any
other script having been run.

Offline:

* A matching CDS passes every check and the written block records
  `translation_identical: true`.
* A CDS with a length not divisible by three fails with a message naming the
  length.
* A CDS with an internal stop codon fails and names the codon position.
* A CDS whose translation differs at three positions fails and names the first
  of them, rather than reporting a generic mismatch.
* A CDS whose translation has an extra leading methionine passes and the
  tolerance is recorded as a note.
* Translation uses table 11: a fixture codon that differs between tables 1 and
  11 is translated per table 11, and `--table 1` changes the outcome.
* Parsing the stored ENA response extracts the right accession, organism,
  strain and sequence.
* A `protein` block with a strain unlike the CDS strain sets
  `strain_matches_structure: false` and keeps both strings.
* The written FASTA parses with `Bio.SeqIO`, has an informative header, and its
  sequence matches the block.
* A missing `NCBI_EMAIL` on the E-utilities path raises a clear configuration
  error (monkeypatch the environment; do not call the network).

Marked `@pytest.mark.network`:

* One real UniProt accession with an EMBL cross-reference resolves to a CDS
  that passes validation end to end.

## Definition of done

1. The script resolves a CDS automatically for at least three real kits,
   including one that falls through to the NCBI path; record which path each
   took in the doc.
2. `python -m pytest tests/test_05_fetch_cds.py` passes offline.
3. `doc/05_fetch_cds.md` exists, documents the resolution order, every
   validation rule and the two tolerated exceptions, the strain question, the
   `NCBI_EMAIL` requirement, the `cds` block, and the manual `--cds` fallback;
   it is listed in `doc/index.md`.
4. The **Departures from the plan** section below is filled in.
5. The `Status` cell for step 5 in `.claude/plans/MASTER_PLAN.md` reads `done`.

## Departures from the plan

* **NCBI path uses the identical protein group report, not `elink`.** `elink`
  protein → nuccore returns no links for Swiss-Prot accessions (tested on
  P26918). For INSDC ids it returns only the nucleotide UID, without the
  coordinates needed to fetch the coding region. The path is
  `efetch db=protein rettype=ipg`, which lists every coding region of the
  identical protein with accession, coordinates, strand and strain. That is
  followed by `efetch db=nuccore` of the chosen region. The strain listing also
  serves the strain preference directly.
* **Definition of done, item 1: no kit fell through to NCBI by itself.** ENA
  served a valid CDS for all three existing kits (1KZN, 3IOG, 4EV4). The NCBI
  path was run live on 3IOG with `--accession WP_063844282.1`: ENA rejects that
  RefSeq id with HTTP 400, so resolution falls through to NCBI, which validated
  CAA40386.1. 3IOG was then re-run automatically and keeps the ENA result. The
  user chose this over building a fourth kit. The paths are recorded in
  `doc/05_fetch_cds.md`.
* **"Documented alternative translation start" means UniProt's `ALT_INIT`
  sequence caution** on the EMBL cross-reference. Only then is a CDS that
  starts upstream of UniProt Met1 trimmed to the in-frame start codon. Without
  the flag it is a failure that names the codon. Cross-references flagged
  `ALT_FRAME`, `ALT_SEQ`, `ALT_TERM` etc. are listed as rejected without being
  fetched.
* **Table 1 vs 11 test.** The two tables assign identical amino acids to
  every codon and differ only in start codons. The test therefore uses a GTG
  start, which is valid under 11 and rejected under 1.
* **Additions not in the plan:**
  * `--cache-dir`, as in step 4;
  * exit code 5 for the missing `NCBI_EMAIL`;
  * optional `NCBI_API_KEY` for the higher rate limit;
  * rejection of IUPAC ambiguity codes and of partial records;
  * `codon_offset` in `translation_check`, which step 6 needs under the
    leading-Met tolerance;
  * a `candidates` list in the block, recording every candidate and why it
    was rejected.
* **Tolerances and `translation_identical`.** Under the leading-Met tolerance
  the block records `translation_identical: false` together with
  `passed: true`, rather than claiming identity.
* **Fixture protein.** E. coli CsrA (P69913, 61 aa) and its CDS AAC75738.1;
  `kit_protein/kit.json` was written by hand, without a generator script.
