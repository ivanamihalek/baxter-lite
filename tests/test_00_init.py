"""Tests for step 0: `scripts/00_init.py` and `baxterlite.kitstate`. No network."""

import copy
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

import pytest

from baxterlite import kitstate

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "00_init.py"
FIXTURE_KIT = REPO / "tests" / "fixtures" / "kit_minimal"


def run_init(*args: str) -> subprocess.CompletedProcess:
    command = [sys.executable, str(SCRIPT), *args]
    return subprocess.run(command, capture_output=True, text=True, cwd=REPO)


def make_state() -> Dict[str, Any]:
    state = kitstate.new_state("1ABC")
    args = {"kit_id": "1ABC"}
    kitstate.append_provenance(state, "scripts/00_init.py", args)
    return state


def test_init_creates_layout_and_loadable_state(tmp_path: Path) -> None:
    result = run_init("1ABC", "--root", str(tmp_path))
    assert result.returncode == 0, result.stderr
    kit_dir = tmp_path / "1ABC"
    assert result.stdout.strip() == str(kit_dir)
    for sub in ("work", "teacher", "student"):
        assert (kit_dir / sub).is_dir()
    state = kitstate.load(kit_dir)
    assert state["kit_id"] == "1ABC"


def test_kit_json_content(tmp_path: Path) -> None:
    run_init("1ABC", "--root", str(tmp_path))
    raw = (tmp_path / "1ABC" / "kit.json").read_text(encoding="utf-8")
    assert raw.endswith("\n")
    state = json.loads(raw)
    assert state["schema_version"] == kitstate.SCHEMA_VERSION
    assert state["kit_id"] == "1ABC"
    assert state["pdb_id"] == "1ABC"
    assert state["created_utc"].endswith("Z")
    assert len(state["provenance"]) == 1
    assert state["provenance"][0]["script"] == "scripts/00_init.py"
    assert state["provenance"][0]["args"]["kit_id"] == "1ABC"


def test_pdb_option_overrides_derived_id(tmp_path: Path) -> None:
    run_init("1ABC-b", "--root", str(tmp_path), "--pdb", "2xyz")
    state = kitstate.load(tmp_path / "1ABC-b")
    assert state["kit_id"] == "1ABC-b"
    assert state["pdb_id"] == "2XYZ"


def test_rerun_requires_force(tmp_path: Path) -> None:
    run_init("1ABC", "--root", str(tmp_path))
    state_path = tmp_path / "1ABC" / "kit.json"
    marker = "{\"sentinel\": true}\n"
    state_path.write_text(marker, encoding="utf-8")

    result = run_init("1ABC", "--root", str(tmp_path))
    assert result.returncode != 0
    assert "--force" in result.stderr
    assert state_path.read_text(encoding="utf-8") == marker

    result = run_init("1ABC", "--root", str(tmp_path), "--force")
    assert result.returncode == 0, result.stderr
    assert len(kitstate.load(tmp_path / "1ABC")["provenance"]) == 1


@pytest.mark.parametrize("given, expected", [("1abc", "1ABC"), ("1aBc", "1ABC"), ("4hhb-c", "4HHB-c"),
                                             ("4HHB-C", "4HHB-c"), (" 9xyz ", "9XYZ")])
def test_kit_id_normalised(given: str, expected: str) -> None:
    assert kitstate.normalise_kit_id(given) == expected


def test_kit_id_normalised_by_script(tmp_path: Path) -> None:
    result = run_init("1aBc", "--root", str(tmp_path))
    assert result.returncode == 0, result.stderr
    assert kitstate.load(tmp_path / "1ABC")["kit_id"] == "1ABC"


@pytest.mark.parametrize("bad", ["", "1AB", "1ABCD", "TESTKIT", "0ABC", "1A_C", "1AB!", "1ABC-a", "1ABC-1",
                                 "1ABC-bb", "1ABC-", "1ABC-b-c"])
def test_invalid_kit_id_rejected(bad: str, tmp_path: Path) -> None:
    with pytest.raises(kitstate.KitIdError):
        kitstate.normalise_kit_id(bad)
    if bad:
        result = run_init(bad, "--root", str(tmp_path))
        assert result.returncode != 0
        assert not any(tmp_path.iterdir())


def test_kit_dir_for(tmp_path: Path) -> None:
    assert kitstate.kit_dir_for("1abc-b", tmp_path) == tmp_path / "1ABC-b"
    assert kitstate.pdb_id_from_kit_id("1abc-b") == "1ABC"


def test_save_load_round_trip(tmp_path: Path) -> None:
    state = make_state()
    state["structure"] = {"source": "https://www.rcsb.org/structure/1ABC", "title": "Žuta β-laktamaza — 酵素",
                          "chains": [{"id": "A", "residues": [1, 2, 3]}, {"id": "B", "meta": {"ü": None}}]}
    expected = copy.deepcopy(state)
    kitstate.save(tmp_path, state)
    assert kitstate.load(tmp_path) == expected
    raw = (tmp_path / "kit.json").read_text(encoding="utf-8")
    assert "Žuta β-laktamaza — 酵素" in raw
    assert list(json.loads(raw)) == sorted(state)
    assert [p.name for p in tmp_path.iterdir()] == ["kit.json"]


def test_load_rejects_wrong_schema_version(tmp_path: Path) -> None:
    state = make_state()
    state["schema_version"] = 99
    (tmp_path / "kit.json").write_text(json.dumps(state), encoding="utf-8")
    with pytest.raises(kitstate.KitStateError, match="schema_version"):
        kitstate.load(tmp_path)


def test_require_missing_block() -> None:
    state = make_state()
    with pytest.raises(kitstate.MissingBlockError) as excinfo:
        kitstate.require(state, "ligand", "scripts/02_pick_ligand.py")
    message = str(excinfo.value)
    assert "ligand" in message
    assert "scripts/02_pick_ligand.py" in message


def test_require_present_block() -> None:
    state = make_state()
    state["ligand"] = {"source": "computed", "code": "ATP"}
    assert kitstate.require(state, "ligand", "scripts/02_pick_ligand.py")["code"] == "ATP"


def test_record_appends_provenance_and_keeps_other_blocks() -> None:
    state = make_state()
    other = {"source": "https://www.rcsb.org/structure/1ABC", "resolution": 1.8}
    state["structure"] = copy.deepcopy(other)
    first_record = copy.deepcopy(state["provenance"][0])

    payload = {"source": "computed", "code": "ATP"}
    args = {"kit_dir": Path("kits/1ABC"), "force": False}
    kitstate.record(state, "ligand", payload, "scripts/02_pick_ligand.py", args)
    replacement = {"source": "computed", "code": "GTP"}
    kitstate.record(state, "ligand", replacement, "scripts/02_pick_ligand.py", args)

    provenance: List[Dict[str, Any]] = state["provenance"]
    assert len(provenance) == 3
    assert provenance[0] == first_record
    assert [p["script"] for p in provenance[1:]] == ["scripts/02_pick_ligand.py"] * 2
    assert provenance[1]["args"] == {"kit_dir": "kits/1ABC", "force": False}
    assert state["ligand"] == replacement
    assert state["structure"] == other
    kitstate.validate(state)


def test_record_rejects_block_without_source_or_reserved_name() -> None:
    state = make_state()
    no_source = {"code": "ATP"}
    with pytest.raises(kitstate.KitStateError, match="source"):
        kitstate.record(state, "ligand", no_source, "scripts/02_pick_ligand.py", None)
    computed = {"source": "computed"}
    with pytest.raises(kitstate.KitStateError, match="reserved"):
        kitstate.record(state, "provenance", computed, "scripts/02_pick_ligand.py", None)
    assert len(state["provenance"]) == 1


def test_fixture_validates() -> None:
    state = kitstate.load(FIXTURE_KIT)
    kitstate.validate(state)
    assert state["kit_id"] == "1ABC"
    assert len(state["provenance"]) == 1
