"""Load, validate and save the kit state file `kits/<KIT_ID>/kit.json`.

This module is the only code that knows the layout of `kit.json`; see `doc/kit_schema.md`.
"""

import argparse
import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Final, FrozenSet, Mapping, Optional, Union

from baxterlite import __version__

SCHEMA_VERSION: Final[int] = 1
STATE_FILE: Final[str] = "kit.json"
KIT_SUBDIRS: Final[tuple[str, ...]] = ("work", "teacher", "student")
RESERVED_KEYS: Final[FrozenSet[str]] = frozenset({"schema_version", "kit_id", "pdb_id", "created_utc", "provenance"})
PROVENANCE_KEYS: Final[FrozenSet[str]] = frozenset({"script", "version", "timestamp_utc", "args"})

# A classic 4-character PDB ID: a digit 1-9 followed by three alphanumerics.
_PDB_ID_RE: Final[re.Pattern[str]] = re.compile(r"[1-9][A-Z0-9]{3}")
# Kit variants built from the same entry: -b, -c, ... -z (the unsuffixed kit is the first variant).
_KIT_ID_RE: Final[re.Pattern[str]] = re.compile(r"(?P<pdb>[1-9][A-Z0-9]{3})(?:-(?P<variant>[b-z]))?")
_TIMESTAMP_RE: Final[re.Pattern[str]] = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")

ArgsLike = Union[argparse.Namespace, Mapping[str, Any], None]


class KitStateError(Exception):
    """`kit.json` is missing, unreadable, or does not follow the schema."""


class MissingBlockError(KitStateError):
    """A step block required by the current script is absent from `kit.json`."""


class KitIdError(ValueError):
    """A kit id or PDB id does not follow the naming rules."""


def utc_now() -> str:
    """Current UTC time as ISO 8601 with a `Z` suffix, to the second."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def normalise_pdb_id(pdb_id: str) -> str:
    """Return the PDB id in upper case, or raise `KitIdError` if it is not a 4-character PDB id."""
    candidate = pdb_id.strip().upper()
    if not _PDB_ID_RE.fullmatch(candidate):
        msg = f"invalid PDB id {pdb_id!r}: expected a digit 1-9 followed by three letters or digits, e.g. 1ABC"
        raise KitIdError(msg)
    return candidate


def normalise_kit_id(kit_id: str) -> str:
    """Return the canonical kit id (upper-case PDB id, lower-case variant suffix) or raise `KitIdError`."""
    stripped = kit_id.strip()
    pdb_part, sep, variant = stripped.partition("-")
    candidate = pdb_part.upper() + sep + variant.lower()
    if not _KIT_ID_RE.fullmatch(candidate):
        msg = f"invalid kit id {kit_id!r}: expected a PDB id, optionally followed by a variant suffix -b ... -z"
        raise KitIdError(msg)
    return candidate


def pdb_id_from_kit_id(kit_id: str) -> str:
    """Return the PDB id a kit id is built from."""
    match = _KIT_ID_RE.fullmatch(normalise_kit_id(kit_id))
    return match.group("pdb")


def exercise_code(kit_id: str) -> str:
    """An opaque, stable code standing in for the kit id wherever a student sees it; the kit id is a PDB id."""
    digest = hashlib.sha256(f"baxter-lite:{kit_id}".encode("utf-8")).hexdigest()
    return f"BX-{digest[:6].upper()}"


def kit_dir_for(kit_id: str, root: Path) -> Path:
    """Return the kit directory `<root>/<KIT_ID>` for a (not yet normalised) kit id."""
    return Path(root) / normalise_kit_id(kit_id)


def new_state(kit_id: str, pdb_id: Optional[str] = None) -> Dict[str, Any]:
    """Return a minimal state with an empty provenance list; the PDB id defaults to the one in the kit id."""
    canonical = normalise_kit_id(kit_id)
    pdb = normalise_pdb_id(pdb_id) if pdb_id else pdb_id_from_kit_id(canonical)
    return {"schema_version": SCHEMA_VERSION, "kit_id": canonical, "pdb_id": pdb, "created_utc": utc_now(),
            "provenance": []}


def validate(state: Mapping[str, Any]) -> None:
    """Raise `KitStateError` if `state` does not follow the `kit.json` schema."""
    if not isinstance(state, Mapping):
        raise KitStateError("kit state must be a JSON object")
    missing = sorted(RESERVED_KEYS - state.keys())
    if missing:
        msg = f"kit.json lacks required keys: {', '.join(missing)}"
        raise KitStateError(msg)
    version = state["schema_version"]
    if version != SCHEMA_VERSION:
        msg = f"kit.json has schema_version {version!r}; this code understands version {SCHEMA_VERSION}"
        raise KitStateError(msg)
    try:
        if normalise_kit_id(state["kit_id"]) != state["kit_id"]:
            msg = f"kit_id {state['kit_id']!r} is not in canonical form"
            raise KitStateError(msg)
        if normalise_pdb_id(state["pdb_id"]) != state["pdb_id"]:
            msg = f"pdb_id {state['pdb_id']!r} is not in canonical form"
            raise KitStateError(msg)
    except (KitIdError, AttributeError) as err:
        raise KitStateError(str(err)) from err
    _check_timestamp(state["created_utc"], "created_utc")
    _validate_provenance(state["provenance"])
    for block, payload in state.items():
        if block in RESERVED_KEYS:
            continue
        if not isinstance(payload, Mapping) or "source" not in payload:
            msg = f"step block {block!r} must be a JSON object with a 'source' field"
            raise KitStateError(msg)


def load(kit_dir: Path) -> Dict[str, Any]:
    """Read `<kit_dir>/kit.json`, check its schema version and structure, and return it."""
    path = Path(kit_dir) / STATE_FILE
    try:
        with path.open(encoding="utf-8") as handle:
            state = json.load(handle)
    except FileNotFoundError as err:
        msg = f"no {STATE_FILE} in {kit_dir}; run scripts/00_init.py first"
        raise KitStateError(msg) from err
    except json.JSONDecodeError as err:
        msg = f"{path} is not valid JSON: {err}"
        raise KitStateError(msg) from err
    validate(state)
    return state


def save(kit_dir: Path, state: Dict[str, Any]) -> None:
    """Validate `state` and write it atomically to `<kit_dir>/kit.json`."""
    validate(state)
    kit_dir = Path(kit_dir)
    top_sorted = {key: state[key] for key in sorted(state)}
    text = json.dumps(top_sorted, indent=2, ensure_ascii=False) + "\n"
    fd, tmp_name = tempfile.mkstemp(dir=kit_dir, prefix=f".{STATE_FILE}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, kit_dir / STATE_FILE)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def require(state: Mapping[str, Any], block: str, written_by: str) -> Dict[str, Any]:
    """Return the step block `block`, or raise `MissingBlockError` naming the script that writes it."""
    if block not in state:
        msg = f"kit.json has no '{block}' block; run {written_by} first"
        raise MissingBlockError(msg)
    return state[block]


def append_provenance(state: Dict[str, Any], script: str, args: ArgsLike) -> None:
    """Append one provenance record for a run of `script` with the parsed command-line `args`."""
    record_entry = {"script": script, "version": __version__, "timestamp_utc": utc_now(), "args": _args_to_json(args)}
    state["provenance"].append(record_entry)


def record(state: Dict[str, Any], block: str, payload: Mapping[str, Any], script: str, args: ArgsLike) -> None:
    """Set (or replace) step block `block` and append a provenance record; other blocks are left untouched."""
    if block in RESERVED_KEYS:
        msg = f"'{block}' is a reserved top-level key, not a step block"
        raise KitStateError(msg)
    if "source" not in payload:
        msg = f"step block '{block}' must carry a 'source' field (an accession/URL or 'computed')"
        raise KitStateError(msg)
    state[block] = dict(payload)
    append_provenance(state, script, args)


def _args_to_json(args: ArgsLike) -> Dict[str, Any]:
    if args is None:
        return {}
    raw = vars(args) if isinstance(args, argparse.Namespace) else dict(args)
    return {key: _jsonable(value) for key, value in raw.items()}


def _jsonable(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value


def _check_timestamp(value: Any, where: str) -> None:
    if not isinstance(value, str) or not _TIMESTAMP_RE.fullmatch(value):
        msg = f"{where} must be a UTC timestamp like 2026-01-31T12:00:00Z, got {value!r}"
        raise KitStateError(msg)


def _validate_provenance(provenance: Any) -> None:
    if not isinstance(provenance, list):
        raise KitStateError("provenance must be a list")
    for index, entry in enumerate(provenance):
        if not isinstance(entry, Mapping) or PROVENANCE_KEYS - entry.keys():
            msg = f"provenance[{index}] must have the keys {', '.join(sorted(PROVENANCE_KEYS))}"
            raise KitStateError(msg)
        _check_timestamp(entry["timestamp_utc"], f"provenance[{index}].timestamp_utc")
