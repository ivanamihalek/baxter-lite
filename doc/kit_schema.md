# The `kit.json` schema

Every kit directory `kits/<KIT_ID>/` holds one state file, `kit.json`. It is
the single source of truth about the kit: each pipeline script reads the
blocks it needs from it and records its own results in it. Only
`baxterlite/kitstate.py` knows the layout of this file; scripts go through its
functions (`load`, `save`, `require`, `record`) and never read or write the
JSON directly.

**Current schema version: 1.**

## Minimal file (as written by `scripts/00_init.py`)

```json
{
  "created_utc": "2026-11-28T10:00:00Z",
  "kit_id": "1ABC",
  "pdb_id": "1ABC",
  "provenance": [
    {
      "script": "scripts/00_init.py",
      "version": "0.1.0",
      "timestamp_utc": "2026-11-28T10:00:00Z",
      "args": {"kit_id": "1ABC", "root": "kits", "pdb": "1ABC", "force": false, "verbose": false}
    }
  ],
  "schema_version": 1
}
```

A copy is committed at `tests/fixtures/kit_minimal/kit.json` for the tests of
later steps.

## Reserved top-level keys

| key              | type    | meaning                                                                 |
|------------------|---------|-------------------------------------------------------------------------|
| `schema_version` | integer | version of this schema; `kitstate.load` refuses any other version       |
| `kit_id`         | string  | canonical kit id, equal to the kit directory name (see below)           |
| `pdb_id`         | string  | upper-case 4-character PDB id of the entry the kit is built from        |
| `created_utc`    | string  | when the kit was initialised, UTC, ISO 8601 with `Z` suffix             |
| `provenance`     | list    | one record per script run, in run order (see below)                     |

### Kit ids

A kit id is a PDB id in upper case (a digit 1–9 followed by three letters or
digits, e.g. `1ABC`), optionally followed by a variant suffix `-b`, `-c`, …
`-z` for further kits built from the same entry. The unsuffixed id is the first
variant, so `-a` is not used. Input is normalised: `1abc-B` becomes `1ABC-b`.
Anything else (wrong length, illegal characters, unknown suffix) is rejected.

The PDB id is derived from the kit id unless given explicitly
(`scripts/00_init.py --pdb`).

## Rules

* **Step blocks.** Top-level keys other than the five above are *step blocks*,
  each named after the thing it describes (e.g. `ligand`, not
  `step_02_output`), each written by exactly one script.
* **Provenance is append-only.** One record per script run, in run order. A
  record holds the script path (`script`), the script version (`version`), the
  UTC timestamp (`timestamp_utc`) and the parsed command-line arguments
  (`args`; paths stored as strings).
* **Re-running a script** replaces its own block and appends a new provenance
  record; it never touches another script's block. (`kitstate.record` does
  both in one call.)
* **Every block has a `source` field** whose value is either a database
  accession/URL or the string `computed`, so that the teacher documentation can
  always say where a fact came from. `kitstate.record` and `kitstate.validate`
  enforce this.
* **Conventions inside blocks.** Timestamps are UTC. Residue numbering is
  always stated together with the numbering system it belongs to (PDB author,
  UniProt, CDS codon, …). No block stores a derived value that can be
  recomputed cheaply from another block.
* **Missing prerequisites fail loudly.** `kitstate.require(state, block,
  written_by)` raises `MissingBlockError` with a message naming both the
  missing block and the script that produces it.

## File format

`kitstate.save` writes UTF-8 JSON (non-ASCII text is stored as is, not
escaped), indented by 2 spaces, with keys sorted at the top level only (the
order inside blocks is kept), and a trailing newline. The write is atomic: the
file is written to a temporary file in the kit directory and then moved over
`kit.json`, so an interrupted run never leaves a half-written state file.
`save` validates the state before writing, so an invalid state is never saved.
