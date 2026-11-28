"""A file cache for JSON network responses under `.cache/<namespace>/`, shared by the scripts that go online."""

import hashlib
import json
from pathlib import Path
from typing import Any, Final, Optional

DEFAULT_CACHE: Final[Path] = Path(__file__).resolve().parents[1] / ".cache"


def digest(payload: Any) -> str:
    """A stable SHA-256 hex digest of a JSON-serialisable payload, for use as a cache key."""
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


class ResponseCache:
    """JSON files under `<root>/<namespace>/<kind>/<key>.json`; a `None` root disables caching."""

    def __init__(self, root: Optional[Path], namespace: str = "rcsb") -> None:
        self.root = Path(root) / namespace if root else None

    def _path(self, kind: str, key: str) -> Path:
        return self.root / kind / f"{key}.json"

    def get(self, kind: str, key: str) -> Optional[Any]:
        if self.root is None:
            return None
        path = self._path(kind, key)
        if not path.is_file():
            return None
        with path.open(encoding="utf-8") as handle:
            return json.load(handle)

    def put(self, kind: str, key: str, value: Any) -> None:
        if self.root is None:
            return
        path = self._path(kind, key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value, indent=1) + "\n", encoding="utf-8")
