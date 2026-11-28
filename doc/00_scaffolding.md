# Step 0 — Project scaffolding and `scripts/00_init.py`

This step lays the ground floor that every later step is built on: the Python
dependencies, the shared `baxterlite/` package, the layout of a kit directory,
and the `kit.json` state file (described in [kit_schema.md](kit_schema.md)).

## Installation

```bash
uv sync --extra dev          # or: pip install -e ".[dev]"
```

Versions resolved by `uv sync` on 2026-11-28 (Python 3.13.14):

| package          | version |
|------------------|---------|
| `rcsb-api`       | 1.7.3   |
| `gemmi`          | 0.7.5   |
| `biopython`      | 1.88    |
| `requests`       | 2.34.2  |
| `requests-cache` | 1.3.3   |
| `python-pptx`    | 1.0.2   |
| `jinja2`         | 3.1.6   |
| `pyyaml`         | 6.0.4   |
| `openpyxl`       | 3.1.5   |
| `pytest` (dev)   | 9.2.0   |

The exact set, including transitive dependencies, is pinned in `uv.lock`.

## `scripts/00_init.py`

```
python scripts/00_init.py <KIT_ID> [--root kits] [--pdb PDB_ID] [--force] [--verbose]
```

| option      | meaning                                                                  |
|-------------|--------------------------------------------------------------------------|
| `KIT_ID`    | PDB id, optionally with a variant suffix `-b`, `-c`, …; case-insensitive |
| `--root`    | directory holding all kits (default `kits`, relative to the current directory) |
| `--pdb`     | PDB id of the entry, if it differs from the one in the kit id            |
| `--force`   | replace an existing `kit.json` with a fresh one                          |
| `--verbose` | list every directory created (or found already existing)                 |

The script

1. normalises and validates the kit id (`1abc-B` → `1ABC-b`) and derives the
   PDB id from it, unless `--pdb` is given;
2. creates `<root>/<KIT_ID>/` with the subdirectories `work/`, `teacher/` and
   `student/` (existing directories are kept as they are);
3. writes a minimal `kit.json` holding the five reserved keys and a single
   provenance record;
4. prints the kit directory path on stdout. Log messages go to stderr.

Exit codes: `0` success, `1` `kit.json` already exists and `--force` was not
given (the file is left untouched), `2` invalid kit id or PDB id.

With `--force`, `kit.json` is replaced by a *fresh* minimal state: the step
blocks and provenance of earlier runs are discarded. Files in `work/`,
`teacher/` and `student/` are not touched.

## The `baxterlite/` package

| module                 | contents                                                                 |
|------------------------|--------------------------------------------------------------------------|
| `baxterlite/kitstate.py` | the only code that knows the `kit.json` layout: `load`, `save`, `validate`, `require`, `record`, `append_provenance`, `new_state`, kit-id rules (`normalise_kit_id`, `normalise_pdb_id`, `pdb_id_from_kit_id`, `kit_dir_for`), and the exceptions `KitStateError`, `MissingBlockError`, `KitIdError` |
| `baxterlite/log.py`    | `get_logger(name, verbose)`: a logger writing to stderr, DEBUG when verbose, INFO otherwise |
| `baxterlite/additives.py` | `load_additives`, `is_additive`: the additive blacklist `data/additives.yaml` (moved here from step 1 when step 2 needed it) |
| `baxterlite/cache.py`  | `ResponseCache(root, namespace)`: JSON response files under `.cache/<namespace>/`; `digest(payload)` for cache keys; `DEFAULT_CACHE` (moved here from step 1) |

The version recorded in provenance records is the package version,
`baxterlite.__version__`.

## Tests

```bash
python -m pytest tests/test_00_init.py
```

The tests run offline in `tmp_path` and cover the directory layout, the
content of `kit.json`, the `--force` behaviour, kit-id normalisation and
rejection, the `save`/`load` round trip (including non-ASCII text), `require`,
`record`, and the committed fixture `tests/fixtures/kit_minimal/kit.json`.

pytest is configured in `pyproject.toml` with `testpaths = ["tests"]` and a
`network` marker; network tests are excluded by default
(`addopts = "-m 'not network'"`) and run with `-m network`.

## Known limitations

* Only the classic 4-character PDB ids are accepted; the extended
  `pdb_0000xxxx` ids are not.
* At most 25 variants per entry (`-b` … `-z`).
