# Step 5 — Fetch and validate the reference CDS: `scripts/05_fetch_cds.py`

`scripts/05_fetch_cds.py` works on one kit directory that already has a
`protein` block (step 4). It finds a real coding sequence (CDS) for the kit's
protein and checks that it translates **exactly** into the full-length UniProt
sequence held in that block. It also records whether the CDS comes from the
same strain as the structure. The result is the `cds` block of `kit.json` and
the teacher working file `work/reference_cds.fasta`.

Step 6 introduces the single substitution into this sequence, so this is what
the student will search with. The validation is therefore the point of the
step. A CDS that is nearly right yields an exercise in which the student finds
several differences instead of one. Typical near-misses are a different strain,
a different start codon, a frameshifted variant record, or a sequencing
ambiguity. Every check below is hard: a candidate that fails one is rejected,
never repaired, except for the two tolerated cases.

## Usage

```
python scripts/05_fetch_cds.py <kit_dir> [--cds FILE] [--accession ACC] [--table 11]
       [--prefer-strain STRAIN] [--cache-dir DIR] [--force] [--verbose]
```

| option            | meaning                                                                                   |
|-------------------|-------------------------------------------------------------------------------------------|
| `kit_dir`         | kit directory with a `kit.json` holding a `protein` block (from `scripts/04_protein_sequence.py`) |
| `--cds FILE`      | use the CDS in this file (FASTA with one record, or a bare sequence) instead of resolving one |
| `--accession ACC` | INSDC protein id of the CDS to use (e.g. `CAA40386.1`), instead of the UniProt cross-references; an id ENA does not serve (e.g. a RefSeq `WP_…`) goes to the NCBI path |
| `--table N`       | NCBI translation table (default 11, bacteria, archaea and plastids)                       |
| `--prefer-strain` | strain to prefer among the candidates, instead of the structure's strain                  |
| `--cache-dir`     | where responses are cached (default `.cache` in the repository)                           |
| `--force`         | replace an existing `cds` block                                                           |
| `--verbose`       | log cache hits                                                                            |

Without `--force`, a kit that already has a `cds` block is left untouched (the
script says so and exits with 0). `--cds` and `--accession` exclude each other.

Exit codes:

* `0`: success, or the block is already present.
* `1`: no candidate passes validation (the message lists each candidate and why it was rejected).
* `2`: missing or invalid `kit.json`, or no `protein` block.
* `4`: a request failed (UniProt cross-references unavailable).
* `5`: the NCBI path is needed and `NCBI_EMAIL` is unset.

```bash
python scripts/05_fetch_cds.py kits/1KZN
# INFO: fetching https://rest.uniprot.org/uniprotkb/P0AES6.json {'fields': 'xref_embl'}
# INFO: fetching https://www.ebi.ac.uk/ena/browser/api/embl/CAA27871.1
# INFO: ENA CAA27871.1 (Escherichia coli, strain K12) passes every check
# INFO: ENA BAA20341.1 rejected: the translation differs from UniProt P0AES6 at 3 of the compared positions:
#   436 R->G (codon GGT), 759 S->R (codon CGT), 760 R->C (codon TGT) [UniProt numbering, UniProt->translation]
# INFO: ENA AAA62050.1 rejected: the CDS contains characters other than A, C, G, T: S
# ...
# INFO: ENA AAA23949.1 rejected: the record marks the CDS M15548.1:111..179 as partial
# 1KZN: ENA CAA27871.1 (Escherichia coli, strain K12), 2415 nt -> UniProt P0AES6, identical; same strain as
#   the structure; via UniProt EMBL cross-reference -> ENA browser API
```

## Resolution order

1. **UniProt → ENA.** The UniProt entry's EMBL cross-references
   (`https://rest.uniprot.org/uniprotkb/<ACC>.json?fields=xref_embl`) list the
   INSDC protein ids of every CDS that UniProt has merged into the entry. Each
   one is fetched as an EMBL flat file from the ENA browser API
   (`https://www.ebi.ac.uk/ena/browser/api/embl/<protein_id>`). That record holds
   the CDS nucleotides, its location on the parent record, the `/organism`,
   `/strain` (and `/sub_strain`), the taxon and the `/transl_table`.
   UniProt attaches a sequence caution (`Status`) to some cross-references.
   Unflagged ones are tried first, then those flagged `ALT_INIT` (the record
   starts the protein at another codon). Those flagged `ALT_FRAME`, `ALT_SEQ`,
   `ALT_TERM` and the like describe a translation that cannot match, so they
   are listed as rejected without being fetched. With `--accession`, only that
   protein id is tried on ENA.
2. **NCBI E-utilities.** If ENA gives no valid candidate, the script asks NCBI.
   It also asks when every valid ENA candidate comes from a strain other than
   the structure's. The *identical protein group* report of the UniProt
   accession (or of `--accession`) is fetched with
   `efetch db=protein rettype=ipg`. It lists every coding region NCBI knows for
   exactly this protein sequence, with nucleotide accession, coordinates,
   strand, organism and strain. The rows are ranked: the structure's strain
   first, then the same species, then INSDC before RefSeq. Up to 5 of them are
   fetched as GenBank records of just the coding region (`efetch db=nuccore
   seq_start=… seq_stop=… strand=… rettype=gb`). The search stops at the first
   one that validates and is not from a different strain.
3. **`--cds FILE`** — a sequence supplied by hand. This is a **normal** path,
   not a last resort. Use it when neither database offers a CDS that
   translates exactly. Typical cases: the protein is known only from a
   genome assembly UniProt has not cross-referenced; every record is a
   different strain and you have the right one from elsewhere; or you trimmed
   an undocumented alternative start by hand. The file goes through exactly the
   same validation. FASTA header tags in NCBI style are picked up when present:
   `[organism=…]`, `[strain=…]`, `[protein_id=…]`, `[gene=…]`, `[protein=…]`.
   The `source` of the block is then `file:<path>`.

When several candidates pass, the script keeps the one from the structure's
strain. Next come those whose strain cannot be compared, then those from a
different strain. Among equals it prefers the candidate with fewest
tolerances, and then the earlier one in resolution order. All candidates
considered, with the reason for each rejection, are listed in the block.

### `NCBI_EMAIL`

NCBI requires every E-utilities request to carry a contact address. The script
reads it from the environment variable `NCBI_EMAIL`. If the NCBI path is
needed and the variable is unset, it fails with exit code 5 and a message
saying so:

```bash
export NCBI_EMAIL="you@example.org"
export NCBI_API_KEY="..."      # optional; raises the rate limit from 3 to 10 requests per second
```

The script keeps to the rate limit: at least 0.34 s between requests, or 0.1 s
with an API key. The address and the key are sent to NCBI only. They are
neither logged, nor cached, nor written to `kit.json`. If ENA already gave a
valid candidate from another strain and `NCBI_EMAIL` is unset, the strain
search on NCBI is skipped with a warning and the ENA candidate is used.

### Caching

Every response is cached under `.cache/cds/`:

| kind            | key                         | content                               |
|-----------------|-----------------------------|---------------------------------------|
| `uniprot_xrefs` | UniProt accession           | the UniProtKB JSON cross-references   |
| `ena`           | INSDC protein id            | the ENA EMBL flat file                |
| `ncbi_ipg`      | digest of the query         | the identical protein group report    |
| `ncbi_nuccore`  | digest of the query         | the GenBank record of the coding region |

Failed requests are not cached, so they are retried on the next run.

## Validation

Each candidate is checked in this order. The first failure rejects it with a
message saying what failed and where.

1. **Alphabet.** Only `A`, `C`, `G`, `T`. IUPAC ambiguity codes (`N`, `S`, `R`, …)
   reject the candidate, because they cannot be given to a student.
2. **Not partial.** A record whose CDS location has fuzzy ends (`<1..>500`)
   or a `/codon_start` other than 1 is rejected.
3. **Length divisible by three.** The message names the length.
4. **Recognised start codon** — one of the start codons of `--table`. Under
   table 11 these are ATG, GTG, TTG, CTG, ATT, ATC, ATA; under table 1 only
   ATG, TTG, CTG. A non-ATG start is accepted with a note and read as Met,
   as the ribosome reads it.
5. **A single terminal stop codon.** The last codon must be a stop, and no
   other codon may be one. An internal stop is reported by codon number and
   nucleotide range (e.g. `TAA at codon 10 (nt 28-30)`).
6. **Translation identical to UniProt.** The CDS without its stop codon is
   translated under `--table`, with the start codon as Met. The result must
   equal `protein.uniprot_sequence`. Otherwise the message names the number of
   differing positions and the first five, as
   `UniProt position, UniProt residue -> translated residue, codon`, plus any
   length difference.

Tables 1 and 11 assign the same amino acid to every codon. They differ only in
which codons may start a protein, so `--table` matters through the start codon
check. A GTG-initiated CDS passes under 11 and fails under 1.

### The two tolerated exceptions

* **One leading methionine.** The translation is `M` + UniProt (UniProt lacks
  the initiator Met), or UniProt is `M` + translation. The candidate passes
  with `translation_identical: false`. It gets a note in
  `translation_check.tolerances` and a `codon_offset` of +1 or −1
  (CDS codon *n* encodes UniProt residue *n* − `codon_offset`). Step 6 must use
  this offset when it converts between UniProt and CDS numbering.
* **A documented alternative translation start.** UniProt flags the
  cross-reference `ALT_INIT`, and the record starts upstream of the protein
  UniProt describes. UniProt Met1 then sits at an in-frame start codon further
  down, and from there on the translation matches exactly. The CDS is trimmed
  to that codon and passes with `translation_identical: true` and a note that
  says how many nucleotides were removed. Without the `ALT_INIT` flag, the same
  situation is a failure, with a message naming the codon. Check the start
  yourself, then pass the trimmed sequence with `--cds`.

Everything else is a failure. This includes a record whose CDS starts
*downstream* of UniProt Met1, because nucleotides that are not in the record
cannot be added.

## Strain

Strain differences add sequence differences that the student would also find.
So the script compares the strain of the CDS with the strain of the structure.
The structure's strain is taken from the first of these that is available:

1. `--prefer-strain`;
2. `protein.structure_source.strain` (the mmCIF `_entity_src_gen` /
   `_entity_src_nat` record, via step 4);
3. the `(strain …)` part of the UniProt organism name, e.g. `Escherichia coli
   (strain K12)` → `K12`.

The CDS strain is `/strain` from the record's source feature, with
`/sub_strain` appended (`K-12 substr. MG1655`). Without either, the script
falls back to `/isolate`. Two designations match if they agree once case and
punctuation are ignored (`K-12` = `K12`), or if one extends the other (a
sub-strain matches its strain). For UniProt names such as `ATCC 25618 / H37Rv`,
every alternative is compared.

`strain_matches_structure` is `true`, `false`, or `null` when either strain is
unknown. Both strings are always kept (`strain`, `structure_strain`). A
mismatch adds a note to `notes`. The teacher notes (step 7) must carry it: it
can be turned into a deliberate discussion point ("why might you find more
than one difference?").

## The `cds` block

```json
"cds": {
  "source": "https://www.ebi.ac.uk/ena/browser/view/CAA27871.1",
  "database": "ENA",
  "resolution": "UniProt EMBL cross-reference -> ENA browser API",
  "accessions": {"protein_id": "CAA27871.1", "nucleotide": "X04341.1", "location": "X04341.1:1180..3594"},
  "protein_id": "CAA27871.1",
  "uniprot_accession": "P0AES6",
  "organism": "Escherichia coli",
  "strain": "K12",
  "taxon_id": 562,
  "gene": null,
  "product": null,
  "length_nt": 2415,
  "codon_table": 11,
  "record_transl_table": 11,
  "sequence": "ATGTCGAATTCTTATGAC…TAA",
  "translation_check": {
    "passed": true, "codon_table": 11, "length_divisible_by_three": true,
    "start_codon": "ATG", "stop_codon": "TAA", "internal_stops": [],
    "uniprot_accession": "P0AES6", "uniprot_length": 804, "translation_length": 804,
    "translation_identical": true, "codon_offset": 0, "tolerances": []
  },
  "strain_matches_structure": true,
  "structure_strain": "K12",
  "structure_strain_source": "UniProt organism",
  "notes": [],
  "candidates": [{"database": "ENA", "protein_id": "CAA27871.1", "outcome": "valid", "...": "..."},
                 {"database": "ENA", "protein_id": "BAA20341.1", "outcome": "rejected",
                  "reason": "the translation differs from UniProt P0AES6 at 3 of the compared positions: …"}],
  "fasta": "work/reference_cds.fasta"
}
```

| field | meaning |
|-------|---------|
| `source` | ENA view URL, NCBI nuccore URL of the region, or `file:<path>` for `--cds` |
| `database` | `ENA`, `NCBI` or `manual` |
| `resolution` | the path that produced the CDS, in words |
| `accessions` | INSDC protein id, parent nucleotide record and the INSDC location of the CDS on it |
| `protein_id` | the protein id the CDS was reached through |
| `organism`, `strain`, `taxon_id`, `gene`, `product` | as the nucleotide record states them (`gene` and `product` may be absent from old records; the FASTA header then uses the UniProt gene and protein names) |
| `length_nt` | length of `sequence`, stop codon included |
| `codon_table` | the table used (`--table`); `record_transl_table` is what the record declares, and a disagreement adds a note |
| `sequence` | the validated CDS, upper case, start to stop, trimmed when an `ALT_INIT` start was applied |
| `translation_check` | the check results; `codon_offset` and `tolerances` as described above |
| `strain_matches_structure`, `structure_strain`, `structure_strain_source` | the strain comparison |
| `notes` | tolerances, strain mismatch, table disagreement — everything the teacher notes should mention |
| `candidates` | every candidate considered, valid or rejected, with the reason for each rejection |

## The FASTA file

`work/reference_cds.fasta` is a teacher working file. Its header is meant to
be informative, not neutral (the student copy is written by step 6):

```
>CAA27871.1 gyrB DNA gyrase subunit B | Escherichia coli strain K12 (same as structure) | ENA X04341.1:1180..3594 | 2415 nt, table 11, ATG...TAA | translates to UniProt P0AES6 (GYRB_ECOLI) 804 aa, identical | kit 1KZN reference CDS
```

## Tests

`python -m pytest tests/test_05_fetch_cds.py` runs offline. It needs only
these committed fixtures:

* `tests/fixtures/kit_protein/kit.json` — synthetic entry 9TST with a
  hand-written `protein` block for *E. coli* CsrA (UniProt P69913, 61 aa,
  structure strain K-12);
* `tests/fixtures/reference_cds.fasta` — its 186-nt CDS, which translates into
  it exactly;
* `tests/fixtures/ena_cds_response.txt` — the ENA browser API EMBL record of
  that CDS, AAC75738.1 (U00096.3, strain K-12 substr. MG1655), as downloaded
  on 2026-11-29.

The tests cover:

* the matching CDS (`translation_identical: true`);
* a length not divisible by three, an internal stop codon, and three
  mismatches (the first is named);
* the leading-Met tolerance (both directions);
* the documented and the undocumented alternative start;
* table 11 against table 1 on a GTG start;
* parsing of the stored ENA record;
* the full ENA path from a temporary cache;
* the skipping of flagged cross-references;
* the strain comparison and a recorded strain mismatch;
* the written FASTA;
* the ranking of NCBI identical-protein-group rows;
* the missing `NCBI_EMAIL` error;
* `--force`.

The HTTP layer is replaced by one that refuses every request, so none of these
tests can reach the network. `python -m pytest tests/test_05_fetch_cds.py -m
network` resolves CsrA for real through UniProt and ENA.

## Verified kits (2026-11-29)

| kit  | UniProt | path taken | CDS | strain | notes |
|------|---------|------------|-----|--------|-------|
| 1KZN | P0AES6 (GYRB_ECOLI) | UniProt → ENA | CAA27871.1, X04341.1:1180..3594, 2415 nt | K12 = structure (UniProt organism) | 6 cross-references: 3 valid, 1 with 3 residue differences, 1 with an ambiguity code, 1 partial |
| 3IOG | P26918 (BLAB_AERHY) | UniProt → ENA | CAA40386.1, X57102.1:148..912, 765 nt | AE036; structure strain unknown | single cross-reference |
| 4EV4 | Q6JP75 (Q6JP75_SERFO) | UniProt → ENA | AAR06587.1, AY354402.1:82..1011, 930 nt | UTAD54 = structure (mmCIF) | |
| 3IOG | P26918 | `--accession WP_063844282.1` → ENA (HTTP 400) → NCBI IPG → efetch | CAA40386.1, X57102.1:148..912 | AE036 | same CDS as through ENA; INSDC row preferred over the RefSeq row NG_047667.1 |

All three kits resolve automatically through ENA. None falls through to NCBI
by itself. The NCBI path was exercised on 3IOG by passing a RefSeq protein id,
which ENA does not serve. 3IOG was then re-run automatically, so its `cds`
block holds the ENA result.

## Known limitations

* Only the first CDS feature of an ENA record is used. The ENA `/embl/<protein_id>`
  endpoint returns one CDS per record, so this has not mattered.
* The NCBI path tries at most 5 coding regions of the identical protein group.
  For proteins found in thousands of genomes (gyrB), the ranking decides which
  5. Pass `--prefer-strain` to steer it.
* Strain matching is textual. It cannot know that two culture-collection
  numbers name the same strain unless UniProt lists both (`ATCC 25618 /
  H37Rv`).
* A CDS that starts downstream of UniProt Met1, or an alternative start that
  UniProt does not flag, has to be fixed by hand and passed with `--cds`.
