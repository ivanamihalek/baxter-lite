# Step 1 — Find candidate structures: `scripts/01_find_candidates.py`

Everything in a kit is derived backwards from one PDB entry, so the first step
is to find good entries. A good entry for teaching is a bacterial protein of
teachable size with a genuinely bound ligand (small molecule, cofactor, drug,
or a protein partner), at decent resolution, mapped to exactly one UniProt
accession. An entry that already describes a published mutation related to
virulence, pathogenicity or drug resistance (VPR) is better still, because the
exercise can then rest on real literature.

This step runs before any kit exists: it takes no kit directory and does not
touch `kit.json`. Its output, `candidates.json`, is what a later kit build
(`scripts/09_make_kit.py --from-candidates`) consumes. A ranked summary table
is written as a spreadsheet, `candidates.xlsx`, for reading and sorting by
hand.

## Usage

```
python scripts/01_find_candidates.py [-o candidates.json] [--table PATH] [--max N]
       [--theme THEME ...] [--organism NAME_OR_TAXID] [--resolution MAX_A]
       [--length MIN:MAX] [--no-vpr] [--cache-dir DIR] [--verbose]
```

| option          | meaning                                                                                  |
|-----------------|------------------------------------------------------------------------------------------|
| `-o`, `--output` | where to write the candidate records as JSON (default `candidates.json`); must not end in `.xlsx` |
| `--table PATH`  | where to write the ranked table spreadsheet (default: the `-o` path with suffix `.xlsx`) |
| `--max N`       | number of candidates to report (default 20); pass B runs if pass A yields fewer          |
| `--theme ...`   | VPR theme phrase(s) for pass A, replacing the list in `data/vpr_themes.yaml`; repeatable |
| `--organism`    | restrict to a taxon: an NCBI taxonomy id (`1280`, `1773`), matched anywhere in the lineage, or an exact lineage name (`Staphylococcus aureus`, `Pseudomonas`) |
| `--resolution`  | maximum resolution in Å (default 2.80)                                                   |
| `--length`      | target entity length range, `MIN:MAX`; either side may be empty (default `100:600`)      |
| `--no-vpr`      | skip pass A and run the structural filters only                                          |
| `--cache-dir`   | where RCSB responses are cached (default `.cache/` in the repository)                    |
| `--verbose`     | log every search, cache use and rejected hit                                             |

The ranked table goes to a spreadsheet, `candidates.xlsx` by default, one row
per candidate. The last column lists the score contributions, so the ranking
explains itself:

| #  | PDB  | ent | score | res  | organism               | gene     | UniProt | ligands | mutation | reasons |
|----|------|-----|-------|------|------------------------|----------|---------|---------|----------|---------|
| 1  | 5F83 | 1   | 8.50  | 1.38 | Pseudomonas aeruginosa | blaGES-5 | Q0Z8S4  | IM2     | C69G     | +3.50 VPR theme: antibiotic resistance, beta-lactamase, carbapenemase; +3.00 described mutation (pdbx_mutation): C69G; +1.00 ligand: IM2; +0.50 wwPDB ligand of interest: IM2; +0.50 resolution 1.38 A |

`ligands` is `partner` when the only ligand is a second protein entity; empty
cells mean none. `score` and `res` are shown to two decimals; the header row is
frozen and every column has a filter. The spreadsheet is for reading only:
later steps read `candidates.json`. Nothing is printed to stdout.

Log messages go to stderr. Exit codes: `0` success, `1` no candidate passed
the filters, `3` an RCSB request failed (and the response was not cached).

A full run (`--max 20`, all 20 themes, 40 searches, about 1,100 polymer
entities fetched in batches) takes under a minute from scratch, and about two
seconds once the responses are cached.

## How it works

1. **Queries** are built with `rcsbapi.search` (rcsb-api 1.7.3). They return
   *polymer entities* (`4WMC_1`), not entries, so every filter on the target
   protein applies to one and the same entity.
2. **Pass A — VPR first.** For each theme, two searches are run, each taking
   the first `max(2 × --max, 25)` hits by relevance:
   * structural filters AND theme AND a mutation word in the title or keywords
     (biases the pool towards entries describing a mutant);
   * structural filters AND theme.

   A theme matches either as a full-text phrase or as a phrase in a GO,
   InterPro or Pfam annotation name of the entity.
3. **Pass B — fallback.** The structural filters alone, the first
   `max(5 × --max, 100)` hits sorted by release date (newest first). This pass
   runs only when pass A yields fewer than `--max` candidates, or with
   `--no-vpr`.
4. **Metadata** for all hits is fetched with `rcsbapi.data` in batches of 200
   ids: one query for the polymer entities, one for their entries.
5. **Filters are re-checked** on the metadata (see below); hits that fail are
   dropped, with the reason logged under `--verbose`.
6. **Scoring, deduplication, ranking**; the top `--max` records are written.

### Structural filters (both passes)

| filter                        | search attribute                                                                        |
|-------------------------------|-----------------------------------------------------------------------------------------|
| bacterial source organism     | `rcsb_entity_source_organism.taxonomy_lineage.id` = `2`                                 |
| protein target                | `entity_poly.rcsb_entity_polymer_type` = `Protein`                                      |
| teachable length              | `entity_poly.rcsb_sample_sequence_length` in `--length`                                 |
| resolution                    | `rcsb_entry_info.resolution_combined` ≤ `--resolution`                                  |
| method                        | `exptl.method` in X-RAY DIFFRACTION, ELECTRON MICROSCOPY                                |
| UniProt-mapped                | `rcsb_polymer_entity_container_identifiers.reference_sequence_identifiers.database_name` = `UniProt` |
| ligand **or** protein partner | `rcsb_entry_info.nonpolymer_entity_count` ≥ 1 OR `rcsb_entry_info.polymer_entity_count_protein` ≥ 2 |
| `--organism` (optional)       | `…taxonomy_lineage.id` (taxid) or `…taxonomy_lineage.name` (name), exact match          |

The search API cannot count UniProt references, so "exactly one UniProt
accession on the target entity" is checked on the metadata
(`rcsb_polymer_entity_container_identifiers.uniprot_ids`). Length, polymer
type, resolution, method and the ligand-or-partner condition are re-checked
there too.

### Known mutation

`rcsb_polymer_entity.pdbx_mutation` is **not searchable** (the search API
rejects it), so mutations are detected on the fetched metadata, in this order:

1. `pdbx_mutation` of the target entity, recorded verbatim (`C69G`,
   `F110A/M221A`, `RLT deletion`). Values meaning "none" (`no`, `none`, `?`, …)
   are ignored, and so are values listing only modified residues (`K53KCX`,
   a carbamylated lysine, is a modification, not a substitution).
2. Point mutations in the structure title, then in the keywords: one-letter
   (`G89D`) or three-letter (`Asp179Asn`) notation, residue numbers of two to
   four digits; all matches are recorded, joined by `, `.
3. Failing those, a phrase ending in "mutant" or "mutation" (`triple mutant`).

A bare `pdbx_mutation` of `YES` sets the flag, but a point mutation found in
the title or keywords is preferred as the recorded text.

### Theme confirmation

Full-text search matches a theme phrase anywhere in the indexed text,
citation abstracts included, so a cobalamin adenosyltransferase can turn up
under "multidrug resistance". A theme therefore counts in full only when it is
**confirmed**: its phrase occurs in the title, keywords, UniProt protein name
or entity description (case-insensitive; hyphens count as spaces and `β` as
`beta`). Pass B hits carry no themes from the search, so the whole theme list
is checked against their texts in the same way.

## Scoring

Every contribution is appended to the record's `reasons` as
`<signed value> <phrase>`, and the score is their sum. The weights are
constants at the top of the script (`W_*`).

| contribution                                                   | value          |
|----------------------------------------------------------------|----------------|
| confirmed VPR theme                                            | +3.00, +0.25 per further confirmed theme, at most +0.75 extra |
| VPR theme only through full text or annotations                | +1.50          |
| no theme                                                       | +0.00 (recorded so that the list is never empty) |
| described mutation, with a confirmed VPR theme                 | +3.00          |
| described mutation, theme unconfirmed or absent                | +1.00          |
| at least one non-additive ligand                               | +1.00          |
| only additive non-polymers (see `data/additives.yaml`)         | −2.00          |
| a non-additive ligand that wwPDB flags as ligand of interest   | +0.50          |
| protein partner (≥ 2 protein entities)                         | +0.50          |
| resolution ≤ 2.00 Å                                            | +0.50          |
| more than 4 deposited chains                                   | −0.25 per extra chain, at most −2.00 |
| any polymer entity longer than the `--length` maximum          | −1.00          |

This gives the intended order on otherwise equal records: described VPR
mutation (≥ 6) > VPR-themed entry (≥ 3) > plain entry (0). The "ligand of
interest" flag is wwPDB's `is_subject_of_investigation` on the non-polymer
instance, set when the depositors marked the ligand as the subject of the
study.

Ties are broken by resolution, then PDB id.

**Deduplication.** After ranking, only the best record per UniProt accession
is kept; the PDB ids of the others are listed in its `other_entries`, which
offers alternative structures of the same protein. Only one record per PDB
entry is kept as well (the best-scoring entity), because kit ids are PDB ids.

## Tuning files

| file                    | contents                                                                         |
|-------------------------|----------------------------------------------------------------------------------|
| `data/vpr_themes.yaml`  | `themes`: the pass A phrases; `annotation_types`: annotation types searched for the phrases (GO, InterPro, Pfam); `mutation_words`: words for the mutation-biased query |
| `data/additives.yaml`   | `additives`: chemical component ids treated as buffer, salt or cryoprotectant; shell wildcards allowed (`PG*`) |

The additive list holds the plan's list (GOL, EDO, PEG, PG\*, SO4, PO4, CL,
NA, K, MG, CA, ZN, ACT, ACY, TRS, MES, EPE, IMD, DMS, FMT, NO3, MPD, CIT,
TLA), plus PEG fragments not covered by `PG*` (1PE, 2PE, P6G, 12P, 15P) and a
few more ions seen in test runs (BR, IOD, NI, CD, NH4, SCN). MG, CA and ZN are
on the list even though they are sometimes catalytic; such an entry is
penalised only if it has no other ligand. The list is shared with step 2
(`baxterlite/additives.py` reads it), which added further detergents,
alcohols, reducing agents and unknown-atom placeholders; see
[02_pick_ligand.md](02_pick_ligand.md#the-additive-blacklist).

## The candidate record

`candidates.json` is a JSON list of flat records, best first:

| key                    | type             | meaning                                                                 |
|------------------------|------------------|-------------------------------------------------------------------------|
| `pdb_id`               | str              | PDB id, upper case                                                      |
| `entity_id`            | str              | the target polymer entity (`"1"`)                                       |
| `url`                  | str              | RCSB structure page                                                     |
| `title`                | str              | `struct.title`                                                          |
| `keywords`             | str or null      | `struct_keywords.text`                                                  |
| `method`               | str              | experimental method(s), `; `-separated                                  |
| `resolution`           | float            | best `resolution_combined`, Å                                           |
| `organism`             | str              | source organism of the target entity, as deposited                      |
| `taxon_id`             | int              | its NCBI taxonomy id                                                    |
| `gene`                 | str or null      | UniProt primary gene name, else the deposited gene name                 |
| `protein_name`         | str              | UniProt recommended name, else the entity description                   |
| `uniprot`              | str              | the one UniProt accession of the target entity                          |
| `target_length`        | int              | target entity sequence length                                           |
| `polymer_entities`     | list of objects  | every polymer entity of the entry: `entity_id`, `type`, `length`, `description` |
| `protein_entity_count` | int              | number of protein entities (≥ 2 means a protein partner)                |
| `chain_count`          | int              | deposited polymer chains                                                |
| `assembly`             | str or null      | first biological assembly: stoichiometry and oligomeric state, e.g. `A2 (dimeric)` |
| `nonpolymer_ids`       | list of str      | all non-polymer component ids                                           |
| `ligand_ids`           | list of str      | those that are not additives                                            |
| `ligands_of_interest`  | list of str      | non-additive ligands flagged by wwPDB as subject of investigation       |
| `known_mutation`       | bool             | the entry describes a mutation (see above)                              |
| `mutation`             | str or null      | the mutation text, verbatim                                             |
| `mutation_source`      | str or null      | `pdbx_mutation`, `title` or `keywords`                                  |
| `vpr_themes`           | list of str      | themes whose searches returned the entity (pass B: confirmed themes)    |
| `vpr_themes_confirmed` | list of str      | the subset confirmed in title, keywords or protein name                 |
| `search_pass`          | str              | `A` (VPR searches) or `B` (fallback); `A` wins if both found it         |
| `score`                | float            | sum of the contributions                                                |
| `reasons`              | list of str      | one `+1.00 phrase` item per contribution; never empty                   |
| `other_entries`        | list of str      | other PDB ids of the same UniProt accession that were deduplicated away |

`RECORD_KEYS` in the script lists the keys; the tests check every record
against it.

## Caching and offline use

RCSB responses are cached as JSON under `<cache-dir>/rcsb/`:

* `search/<sha256>.json`: one file per search, keyed by the query, return
  type, row count and sort;
* `data/<input_type>-<fields hash>/<ID>.json`: one file per polymer entity or
  entry, so that a later run with a larger pool fetches only the new ids.

rcsb-api talks to RCSB through `httpx`, not `requests`, so `requests-cache`
does not apply; the cache is written by the script itself. A run whose
responses are all cached needs no network.

### When the cache can be deleted

`<cache-dir>/rcsb/` can be deleted at any time; nothing breaks.

* Only this script reads it. `candidates.json` and `candidates.xlsx` hold
  everything a later step needs, and do not refer back to the cache.
* The tests do not use it: they run on `tests/fixtures/` and temporary cache
  directories.
* The next run fetches everything again. That takes longer and needs the
  network.

Cached responses never expire. As long as the cache is there, a rerun with the
same options gives the same `candidates.json`, and new or revised PDB entries
(RCSB releases weekly) are not seen. So:

* **keep** the cache while you may want to reproduce or extend a candidate
  list you are working from (for example, rerun with a larger `--max`);
* **delete** it when you want current RCSB data, or once you have chosen your
  candidates and the space matters (a 20-candidate run caches about 50 MB).

The plans for later steps (4 and 5) also cache network responses under
`.cache/`. Once those steps exist, delete only `.cache/rcsb/` to refresh this
step, and leave the rest of `.cache/` in place.

rcsb-api 1.7.3 downloads the search-attribute schema on import and ships no
local copy, so offline `import rcsbapi.search` fails. `import_rcsb_search()`
catches that and imports the module with an empty schema instead. This is
enough to build query objects, because every attribute query here names its
search service explicitly. The offline tests rely on it.

## Tests

```bash
python -m pytest tests/test_01_find_candidates.py              # offline
python -m pytest tests/test_01_find_candidates.py -m network   # live search
```

The offline tests run on `tests/fixtures/rcsb_search_response.json`, which
holds raw RCSB responses captured on 2026-11-28. These are the pass A and B
searches of this script, each restricted to a handful of entries
(`rcsb_entry_container_identifiers.entry_id in [...]`), plus the batched Data
API responses for the nine hit entities:

| entity  | role in the tests                                                        |
|---------|--------------------------------------------------------------------------|
| 5F83_1  | GES-5 C69G, mutation from `pdbx_mutation`                                |
| 8RWP_1  | KPC-2 G89D, mutation from the title only                                 |
| 4MUS_1, 4MUR_1 | the same VanXYc protein (Q9JN36): deduplication                   |
| 4WZ5_1, 4WZ5_2 | OXA-10, `pdbx_mutation` `K53KCX` (modification only); two entities of one entry |
| 1XR3_1  | isoniazid-themed, no mutation                                            |
| 1PBE_1  | pass B, plain entry with FAD                                             |
| 2ZOY_1  | pass B, GOL as the only non-polymer: additive penalty                    |

They cover the scoring order, the additive penalty, deduplication, non-empty
`reasons`, mutation detection (from `pdbx_mutation`, from the title, and
none), the length, resolution and organism options in the constructed query
objects, the `candidates.json` round trip against `RECORD_KEYS`, the
ranked table spreadsheet and the `--table` default, and reuse of
the search cache. The network test runs a one-theme search into a temporary
cache and checks the hits against the schema.

## Sanity check (2026-11-28)

`python scripts/01_find_candidates.py --max 20 -o candidates.json` returned
20 VPR-related proteins, every one with a described mutation: GES-5, OXA-23,
KPC-2, SFC-1, CTX-M-14, TEM variants, FimH, Cif, APH(4), PBP1b, PBP4, DfrB,
OXA-33, GyrB, VanXYc, AAC(6')-Ib, PBP3 and others. The top five were checked
against the RCSB REST records (`data.rcsb.org/rest/v1/core/entry/<id>` and
`…/polymer_entity/<id>/1`): title, resolution, bound ligands, organism,
UniProt accession, length and `pdbx_mutation` all matched the records.

| rank | entry | protein, organism                        | ligand | mutation (source)        |
|------|-------|------------------------------------------|--------|--------------------------|
| 1    | 5F83  | GES-5 β-lactamase, *P. aeruginosa*       | IM2 (imipenem) | C69G (`pdbx_mutation`) |
| 2    | 6N6U  | OXA-23, *A. baumannii*                   | ID1 (imipenem) | F110A/M221A (`pdbx_mutation`) |
| 3    | 8RWP  | KPC-2, *K. pneumoniae*                   | NXL (avibactam) | G89D (title)        |
| 4    | 4EV4  | SFC-1 carbapenemase, *S. fonticola*      | MER (meropenem) | E166A (`pdbx_mutation`) |
| 5    | 6V7T  | CTX-M-14, *E. coli*                      | CAZ (ceftazidime) | E166A, D240G (`pdbx_mutation`) |

## Known limitations

* **A described mutation is not necessarily a VPR mutation.** Many are
  catalytic knock-outs used to trap a complex (E166A in class A β-lactamases)
  or engineering changes. D240G in CTX-M or G238S in TEM are real
  resistance-spectrum mutations, but the script cannot tell the two kinds
  apart; the teacher should check the publication.
* Deduplication is by UniProt accession. β-lactamase variants often have their
  own accessions (TEM-94 Q8KMX3, TEM-63 Q9AGJ5), so near-identical proteins
  can appear more than once.
* Theme confirmation is a substring match: "toxin" also confirms
  "antitoxin", and a theme phrased differently in the title ("resistance to
  antibiotics") stays unconfirmed.
* Every search takes only its first page of hits (by relevance in pass A, by
  release date in pass B). The candidate pool is therefore a sample, not the
  whole PDB.
* The point-mutation regex can miss unusual notations (`F42TS45C`); such
  titles fall back to the "… mutant" phrase.
* Organism names are recorded as deposited, sometimes in upper case.
