"""The crystallisation-additive blacklist `data/additives.yaml`, shared by steps 1 and 2."""

import fnmatch
from pathlib import Path
from typing import Final, Iterable, Tuple

import yaml

ADDITIVES_FILE: Final[Path] = Path(__file__).resolve().parents[1] / "data" / "additives.yaml"


def load_additives(path: Path = ADDITIVES_FILE) -> Tuple[str, ...]:
    """Read data/additives.yaml: chemical component ids (shell wildcards allowed), upper-cased."""
    with Path(path).open(encoding="utf-8") as handle:
        raw = yaml.safe_load(handle) or {}
    return tuple(str(item).upper() for item in raw.get("additives") or ())


def is_additive(comp_id: str, additives: Iterable[str]) -> bool:
    """True if the chemical component id matches one of the additive patterns."""
    upper = comp_id.upper()
    return any(fnmatch.fnmatchcase(upper, pattern) for pattern in additives)
