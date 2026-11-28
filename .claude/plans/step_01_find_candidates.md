# Step 1 — Find candidate structures

**Script:** `scripts/01_find_candidates.py`
**Doc:** `doc/01_find_candidates.md`
**Test:** `tests/test_01_find_candidates.py`

## Read first

@README.md
@.claude/CLAUDE.md
@baxterlite/kitstate.py

## Context

Baxter-lite builds exercise kits for beginner bacterial bioinformatics: a
bacterial protein–ligand structure plus a coding DNA sequence carrying a single
nucleotide substitution at a ligand-interface residue, which the exercise
presents as conferring increased virulence, pathogenicity or drug resistance
(VPR). The whole toolchain works backwards from a PDB entry, so everything
depends on choosing a good entry.

A good entry for teaching is: a bacterial protein, one clear polymer chain of
teachable size, a genuinely bound ligand (small molecule, cofactor, drug, or a
protein partner) rather than only buffer and cryoprotectant, decent resolution,
and a single unambiguous UniProt reference so that the protein can later be
tied to one coding sequence. An entry that *already* describes a published
VPR-related mutation is better still, because the exercise can then rest on
real literature instead of an invented change.

`rcsb-api` (1.7.3) is installed and is the only search tool used here:
`rcsbapi.search` for the queries, `rcsbapi.data` for batched metadata. Study
the package's query-building API before writing the queries; the attribute
names below are the intent, not verified strings.

## Input / output

* Input: command-line options only. No kit directory is needed — this step runs
  before any kit exists.
* Output: `candidates.json`, a list of candidate records, plus a readable table
  on stdout.

A candidate record holds at least: PDB id, title, resolution and experimental
method, organism name and taxon id, gene name, UniProt accession, polymer
entity ids with lengths, non-polymer component ids, assembly composition,
`known_mutation` flag with the mutation text if any, the search pass that found
it, the score, and a list of human-readable reasons behind the score.

The record is the unit that a later kit build consumes, so keep it flat,
JSON-serialisable and documented in `doc/01_find_candidates.md`.

## What to implement

### Structural filters, common to both passes

* Source organism within Bacteria — taxonomy lineage id `2`.
* At least one non-polymer entity, **or** a second protein polymer entity (a
  protein partner is an acceptable ligand for this exercise).
* The target polymer entity is a protein, length in a teachable range,
  default ≈100–600 aa.
* X-ray or cryo-EM, resolution ≤ 2.8 Å by default.
* Exactly one preferred UniProt reference on the target polymer entity.

### Pass A — VPR first

Run the structural filters together with full-text and annotation queries for
the VPR themes: `antibiotic resistance`, `beta-lactamase`, `efflux pump`,
`virulence factor`, `toxin`, `adhesin`, `gyrase`, `rifampicin`,
`resistance mutation`, and similar. Keep the theme list in
`data/vpr_themes.yaml` so it can be extended without editing code.

Flag `known_mutation: true` when a mutation is already described in the entry —
visible through `rcsb_polymer_entity.pdbx_mutation`, or the structure title or
keywords. Record the mutation string verbatim.

### Pass B — fallback

The same structural filters without the VPR text terms, for kits whose mutation
will have to be invented. Run it when pass A yields fewer than `--max` hits, or
when `--no-vpr` is given.

### Metadata and ranking

* Fetch summary metadata through `rcsbapi.data` in batches rather than one
  request per entry; cache responses under `.cache/`.
* Score: entry with a described VPR mutation > VPR-themed entry > plain entry.
  Penalise entries whose only non-polymer components are common
  crystallisation additives (GOL, EDO, PEG and PG\*, SO4, PO4, CL, NA, K, MG,
  CA, ZN, ACT, ACY, TRS, MES, EPE, IMD, DMS, FMT, NO3, MPD, CIT, TLA — keep
  this list in `data/additives.yaml`), entries with many chains, and entries
  with very long entities. Every contribution is appended to the record's
  `reasons` list as a short phrase, so the stdout table explains itself.
* Deduplicate by UniProt accession, keeping the best-scoring entry, so the
  ranked list is not twelve structures of the same enzyme.

### CLI

```
python scripts/01_find_candidates.py [-o candidates.json] [--max N]
       [--theme THEME ...] [--organism NAME_OR_TAXID] [--resolution MAX_A]
       [--length MIN:MAX] [--no-vpr] [--verbose]
```

## Independent test — `tests/test_01_find_candidates.py`

Separate query construction from result handling so that result handling can be
tested without the network. Commit a fixture of raw search + data responses for
a handful of entries at `tests/fixtures/rcsb_search_response.json`.

Offline:

* Scoring: an entry with a described resistance mutation outranks a VPR-themed
  entry, which outranks a plain entry, on otherwise equal records.
* An entry whose only ligands are GOL and SO4 is penalised and lands below an
  entry with a drug-like ligand.
* Deduplication by UniProt accession keeps the highest-scoring entry only.
* Every scored record carries a non-empty `reasons` list.
* `known_mutation` is set from a `pdbx_mutation` value, from a mutation phrase
  in the title, and left false when neither mentions one.
* Length and resolution options are honoured in the constructed query objects
  (assert on the query structure, not on a live result).
* `candidates.json` round-trips through `json.load` and every record has the
  documented keys.

Marked `@pytest.mark.network`:

* A small live search returns at least one hit, and the hit validates against
  the record schema.

## Definition of done

1. `python scripts/01_find_candidates.py --max 20 -o candidates.json` produces
   a plausible ranked list, and the top entries are manually sanity-checked
   against the PDB web pages; note the checked entries in the doc.
2. `python -m pytest tests/test_01_find_candidates.py` passes offline, and also
   passes with `-m network` when a connection is available.
3. `doc/01_find_candidates.md` exists, documents the record schema, the query
   filters, the scoring and its tuning files, and is listed in `doc/index.md`.
4. The **Departures from the plan** section below is filled in.
5. The `Status` cell for step 1 in `.claude/plans/MASTER_PLAN.md` reads `done`.

## Departures from the plan

Implemented 2026-11-28. Details are in `doc/01_find_candidates.md`.

**Could not be implemented as written**

* `rcsb_polymer_entity.pdbx_mutation` is not searchable: the search API
  answers 400, "search is not enabled on [rcsb_polymer_entity.pdbx_mutation]".
  `known_mutation` is therefore set only from the fetched Data API metadata.
  To pull mutants into the pool anyway, pass A runs two searches per theme:
  one that also requires a mutation word (`mutation_words` in
  `data/vpr_themes.yaml`) in the title or keywords, and one without it.
* `rcsb-api` talks to RCSB through `httpx`, so `requests-cache` cannot
  cache its responses. The script writes its own JSON file cache under
  `.cache/rcsb/`: one file per search, and one per entity or entry for the
  Data API.
* rcsb-api 1.7.3 downloads the search schema on import and ships no local
  fallback, so `import rcsbapi.search` fails offline. `import_rcsb_search()`
  then re-imports it with an empty schema. Query objects stay buildable
  because every attribute query names its service. Without this, the offline
  query-structure tests would be impossible.
* "Exactly one UniProt reference" cannot be expressed in a search. The search
  requires a UniProt reference; the count is checked on the metadata.

**Additions beyond the plan**

* CLI option `--cache-dir` (default `.cache/` in the repository), used by the
  tests. Exit code `3` when an RCSB request fails.
* At the user's request, the ranked table goes to a spreadsheet,
  `candidates.xlsx` (`--table PATH`), instead of stdout, with the score
  reasons in their own column. This adds `openpyxl` as a dependency.
* Scoring adds theme *confirmation*. A theme found only through full text or
  annotations gets +1.50 instead of +3.00, and a mutation counts as a
  "described VPR mutation" (+3.00 rather than +1.00) only with a confirmed
  theme. Without this, entries whose abstract merely mentions "multidrug
  resistance" (cobA, glnB) tied with KPC-2 and TEM variants. Pass B records
  are checked against the theme list in the same way.
* Further score contributions: wwPDB ligand of interest (+0.50), protein
  partner (+0.50), resolution ≤ 2.00 Å (+0.50).
* Mutation detection ignores `pdbx_mutation` values that only list modified
  residues (`K53KCX`). For a bare `YES`, it takes the point mutation from the
  title when there is one.
* Deduplication keeps one record per PDB entry as well as per UniProt
  accession, because kit ids are PDB ids. Dropped entries of the same
  accession are listed in `other_entries`.
* The record carries more keys than the minimum: `entity_id`, `url`,
  `keywords`, `protein_name`, `target_length`, `protein_entity_count`,
  `chain_count`, `ligand_ids`, `ligands_of_interest`, `mutation_source`,
  `vpr_themes`, `vpr_themes_confirmed`, `other_entries`.
* `data/additives.yaml` adds PEG fragments (1PE, 2PE, P6G, 12P, 15P) and
  ions (BR, IOD, NI, CD, NH4, SCN) to the plan's list.
  `data/vpr_themes.yaml` adds themes in the same spirit: carbapenemase,
  penicillin-binding protein, multidrug resistance, aminoglycoside,
  chloramphenicol acetyltransferase, vancomycin, topoisomerase IV,
  fluoroquinolone, trimethoprim, isoniazid, drug resistance.

**Not reproduced exactly**

* The manual sanity check of the top five entries compared them with the
  RCSB REST records (`data.rcsb.org/rest/v1/core/...`), the data behind the
  PDB web pages, not with the rendered pages themselves.
