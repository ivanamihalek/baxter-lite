# Step 0 — Project scaffolding and the `kit.json` schema

**Script:** `scripts/00_init.py`
**Doc:** `doc/00_scaffolding.md`, `doc/kit_schema.md`, `doc/index.md`
**Test:** `tests/test_00_init.py`

## Read first

@README.md
@pyproject.toml
@.claude/CLAUDE.md

## Context

Baxter-lite generates exercise kits for beginner exercises in bacterial
bioinformatics: a bacterial protein–ligand structure plus a coding DNA sequence
(CDS) carrying a single nucleotide substitution at a residue of the ligand
interface. The toolchain is a series of small scripts under `scripts/`, each
run on its own against a kit directory, each recording what it did in a JSON
state file so that the next script — and the teacher — can see it.

This step creates that ground floor: dependencies, the shared package, the kit
directory layout, and the state-file schema everything else is written against.
The repository is currently almost empty: `pyproject.toml` lists no
dependencies and the virtual environment in `.venv` contains only `rcsb-api`
(1.7.3). Python is ≥ 3.13.

## What to implement

### 1. Dependencies in `pyproject.toml`

Runtime: `rcsb-api`, `gemmi`, `biopython`, `requests`, `requests-cache`,
`python-pptx`, `jinja2`, `pyyaml`. Dev extra: `pytest`.

Add pytest configuration: `testpaths = ["tests"]` and a registered marker
`network` ("test requires network access"), excluded by default through
`addopts = "-m 'not network'"`.

Install with  `uv sync` and record in the doc
which versions were resolved.

### 2. The `baxterlite/` package

Create the package with only what this step genuinely needs, plus the two
utilities every later script will import:

* `baxterlite/kitstate.py` — load, validate and save `kit.json`:
  * `load(kit_dir: Path) -> Dict[str, Any]` — read and check `schema_version`.
  * `save(kit_dir: Path, state: Dict[str, Any]) -> None` — atomic write
    (write to a temporary file in the same directory, then replace), JSON
    indented by 2, keys sorted at the top level, UTF-8, trailing newline.
  * `require(state, block: str, written_by: str) -> Dict[str, Any]` — return
    the named block or raise `MissingBlockError` whose message names both the
    block and the script that produces it.
  * `record(state, block: str, payload, script: str, args) -> None` — set the
    block and append a provenance record.
  * `kit_dir_for(kit_id: str, root: Path) -> Path` and the kit-id rules
    (upper-case PDB ID, optional `-b`, `-c`, … variant suffix).
* `baxterlite/log.py` — one `get_logger(name: str, verbose: bool)` returning a
  configured `logging.Logger`; messages to stderr so that stdout stays usable
  for tabular output.

Do **not** create empty placeholder modules for things no code uses yet.

### 3. `scripts/00_init.py`

`python scripts/00_init.py <KIT_ID> [--root kits] [--pdb PDB_ID] [--force]`

* Validate the kit id; derive the PDB id from it unless `--pdb` is given.
* Create `kits/<KIT_ID>/` with subdirectories `work/`, `teacher/`, `student/`.
* Write a minimal `kit.json` (see schema below). Refuse to overwrite an
  existing `kit.json` unless `--force`.
* Print the created path. `--verbose` lists every directory created.

### 4. `kit.json` schema

Document it in `doc/kit_schema.md` and keep `kitstate.py` the only code that
knows the file layout.

```json
{
  "schema_version": 1,
  "kit_id": "1ABC",
  "pdb_id": "1ABC",
  "created_utc": "2026-11-28T10:00:00Z",
  "provenance": [
    {"script": "scripts/00_init.py", "version": "0.1.0",
     "timestamp_utc": "2026-11-28T10:00:00Z", "args": {"kit_id": "1ABC"}}
  ]
}
```

Rules to state in the documentation:

* Top-level keys other than the five above are **step blocks**, each named
  after the thing it describes, each written by exactly one script.
* `provenance` is append-only: one record per script run, in run order, holding
  script path, script version, UTC timestamp (ISO 8601, `Z` suffix) and the
  parsed command-line arguments.
* Re-running a script replaces its own block and appends a new provenance
  record; it never touches another script's block.
* Every block carries a `source` field whose value is either a database
  accession/URL or the string `computed`, so that the teacher documentation can
  always say where a fact came from.
* Timestamps are UTC, residue numbering is always stated together with the
  numbering system it belongs to, and no block stores a derived value that can
  be recomputed cheaply from another block.

### 5. `doc/index.md`

A table with one row per documentation page: file, what it covers. Seed it with
the rows for `doc/00_scaffolding.md` and `doc/kit_schema.md`.

## Independent test — `tests/test_00_init.py`

No network. Use `tmp_path`.

* Initialising a kit creates the three subdirectories and a `kit.json` that
  `kitstate.load` accepts.
* `kit.json` is valid JSON, has `schema_version`, `kit_id`, `pdb_id`,
  `created_utc` and a one-element `provenance` list.
* Re-running without `--force` leaves the file untouched and exits non-zero;
  with `--force` it rewrites it.
* Lower-case and mixed-case kit ids are normalised to upper case; an invalid id
  (wrong length, illegal characters, unknown variant suffix) is rejected.
* `kitstate.save` then `kitstate.load` round-trips a nested structure
  unchanged, including non-ASCII text.
* `kitstate.require` raises `MissingBlockError` and the message contains both
  the block name and the producing script name.
* `kitstate.record` appends rather than replaces provenance, and leaves other
  blocks untouched.
* A fixture kit directory is committed at `tests/fixtures/kit_minimal/kit.json`
  for later steps to copy; a test asserts that it validates against the schema.

## Definition of done

1. `python scripts/00_init.py TESTKIT --root /tmp/kits` works from a clean
   checkout after `pip install -e ".[dev]"`.
2. `python -m pytest tests/test_00_init.py` passes.
3. `doc/00_scaffolding.md` and `doc/kit_schema.md` exist and are listed in
   `doc/index.md`.
4. The **Departures from the plan** section below is filled in.
5. The `Status` cell for step 0 in `.claude/plans/MASTER_PLAN.md` reads `done`.

## Departures from the plan

* **`TESTKIT` in Definition of done, item 1.** That id goes against the
  kit-id rules in this plan (upper-case PDB id plus an optional variant suffix;
  wrong length rejected), so `00_init.py` rejects it with exit code 2. Item 1
  was checked with a valid id instead
  (`python scripts/00_init.py 1ABC-b --root /tmp/kits_try --verbose`). A test
  also checks that `TESTKIT` is rejected.
* **Kit-id rules made precise.** PDB id = digit 1–9 plus three alphanumerics
  (classic 4-character ids only; extended `pdb_0000xxxx` ids are not
  supported). Variant suffixes are `-b` … `-z`, stored in lower case (`-a` is
  rejected, because the unsuffixed kit is the first variant). Input
  `1abc-B` is normalised to `1ABC-b`.
* **Additional `kitstate` functions** beyond the five in the plan:
  `validate` (used by `load`, `save` and the fixture test), `new_state`,
  `append_provenance` (`00_init.py` writes no step block, so it cannot use
  `record`), `normalise_kit_id`, `normalise_pdb_id`, `pdb_id_from_kit_id`,
  `utc_now`, and the exceptions `KitStateError` (base of
  `MissingBlockError`) and `KitIdError`.
* **`record` enforces the schema rules.** It rejects a payload without a
  `source` field and refuses to overwrite one of the five reserved keys.
* **Script version** in provenance is the package version
  (`baxterlite.__version__`), since `record` has no version argument.
* **`--force` on `00_init.py`** writes a fresh minimal `kit.json` (one
  provenance record), discarding earlier blocks; it does not append to the
  old provenance.
* **Packaging.** Added a setuptools `[build-system]` and
  `[tool.setuptools] packages = ["baxterlite"]` so that `baxterlite` can be
  installed editable; the dev extra is `[project.optional-dependencies] dev`
  (install with `uv sync --extra dev`). `uv.lock` was created.
* **Fixture** `tests/fixtures/kit_minimal/` holds only `kit.json`; git does
  not track the empty `work/`, `teacher/`, `student/` subdirectories.
