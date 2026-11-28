"""Tests for step 2: `scripts/02_pick_ligand.py`.

Everything except the test marked `network` runs offline on `tests/fixtures/structure_trimmed.cif`, a trimmed copy
of PDB entry 3IOG (CphA metallo-beta-lactamase with the inhibitor SDF; see `tests/fixtures/make_structure_trimmed.py`),
and on the fixture kit `tests/fixtures/kit_3IOG/`, whose kit.json holds only the step-0 keys.
"""

import importlib.util
import json
import shutil
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List

import pytest

from baxterlite import kitstate

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "02_pick_ligand.py"
FIXTURES = REPO / "tests" / "fixtures"
STRUCTURE = FIXTURES / "structure_trimmed.cif"
KIT = FIXTURES / "kit_3IOG"

# Residues of chain A (author numbering) with a heavy atom within 4.5 A of SDF 311, listed by a separate atom-by-atom
# scan of the full entry 3IOG and checked against the fixture's coordinates; the trimmed fixture keeps all of them.
# Within 3.0 A only His196 (2.79 A) and Lys224 (2.71 A) remain.
EXPECTED_4_5 = {67, 87, 120, 156, 157, 160, 161, 196, 221, 224, 232, 233, 263}
EXPECTED_3_0 = {196, 224}
# Author -> label numbering for a few of them (BBL numbering: author starts at 41 and has gaps).
AUTH_TO_LABEL = {67: 21, 120: 72, 196: 147, 224: 169, 263: 204}


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("pick_ligand", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


pl = load_script()


@pytest.fixture(scope="module")
def structure() -> Any:
    return pl.load_structure(STRUCTURE, "3IOG")


@pytest.fixture(scope="module")
def analysis(structure: Any) -> Any:
    return pl.analyse(structure)


@pytest.fixture(scope="module")
def block(structure: Any, analysis: Any) -> Dict[str, Any]:
    chosen = pl.choose(analysis, None)
    return pl.build_block(structure, analysis.ranked, chosen, None, pl.DEFAULT_CUTOFF, "work/3IOG.cif",
                          analysis.target_entity)


@pytest.fixture()
def kit_dir(tmp_path: Path) -> Path:
    target = tmp_path / "3IOG"
    shutil.copytree(KIT, target)
    (target / "work").mkdir(exist_ok=True)
    shutil.copy(STRUCTURE, target / "work" / "3IOG.cif")
    return target


def by_label(structure: Any, analysis: Any) -> Dict[str, Any]:
    return {pl.candidate_label(structure, candidate): candidate for candidate in analysis.ranked}


def interface_numbers(records: List[Dict[str, Any]]) -> set:
    return {record["auth_seq_id"] for record in records}


def test_real_ligand_chosen_additives_and_water_rejected(block: Dict[str, Any]) -> None:
    assert block["chosen"]["id"] == "SDF"
    assert block["chosen"]["entity_type"] == "non-polymer"
    assert block["chosen"]["auth_seq_id"] == 311
    assert block["chosen"]["forced"] is False
    assert block["target_chain"] == "A"
    assert block["assembly"] == "1"
    rejected = {record["id"]: record for record in block["rejected"]}
    for comp_id in ("GOL", "SO4", "HOH"):
        assert comp_id in rejected, comp_id
        assert rejected[comp_id]["plausible"] is False
        assert rejected[comp_id]["reason"].strip(), comp_id
    assert "buffer, salt or cryoprotectant" in rejected["GOL"]["reason"]
    assert "surface" in rejected["SO4"]["reason"]
    assert rejected["HOH"]["copies"] == 3


def test_forced_ligand_overrides_decision(kit_dir: Path) -> None:
    assert pl.main([str(kit_dir), "--ligand", "GOL", "--no-annotations"]) == 0
    block = kitstate.load(kit_dir)["ligand"]
    assert block["chosen"]["id"] == "GOL"
    assert block["chosen"]["forced"] is True
    assert block["chosen"]["plausible"] is False
    sdf = next(record for record in block["rejected"] if record["id"] == "SDF")
    assert sdf["reason"] == "overridden by --ligand GOL"
    assert block["interface"]


def test_forcing_unknown_ligand_fails(kit_dir: Path) -> None:
    assert pl.main([str(kit_dir), "--ligand", "NAD", "--no-annotations"]) == 1
    assert "ligand" not in kitstate.load(kit_dir)


def test_interface_matches_hand_checked_set(structure: Any, analysis: Any, block: Dict[str, Any]) -> None:
    assert interface_numbers(block["interface"]) == EXPECTED_4_5
    chosen = pl.choose(analysis, None)
    tight = pl.map_interface(structure, chosen, 3.0)
    assert interface_numbers(tight) == EXPECTED_3_0
    assert interface_numbers(tight) < interface_numbers(block["interface"])
    assert all(record["min_distance"] <= 3.0 for record in tight)


def test_author_and_label_numbering(block: Dict[str, Any]) -> None:
    records = {record["auth_seq_id"]: record for record in block["interface"]}
    for record in block["interface"]:
        assert isinstance(record["auth_seq_id"], int)
        assert isinstance(record["label_seq_id"], int)
        assert record["auth_seq_id"] != record["label_seq_id"]
    for auth, label in AUTH_TO_LABEL.items():
        assert records[auth]["label_seq_id"] == label
    assert records[224]["residue"] == "LYS"
    assert records[263]["residue"] == "HIS"


def test_hydrogen_bonds_and_salt_bridges(block: Dict[str, Any]) -> None:
    records = {record["auth_seq_id"]: record for record in block["interface"]}
    # Lys224 NZ is 2.7 A from a phosphonate oxygen of SDF: hydrogen bond and salt bridge.
    assert records[224]["hydrogen_bond"] is True
    assert records[224]["salt_bridge"] is True
    # Val67 touches the dichlorophenyl ring only.
    assert records[67]["hydrogen_bond"] is False
    assert records[67]["salt_bridge"] is False
    for record in block["interface"]:
        assert record["contacts"] >= 1
        assert record["buried_area"] >= 0.0
        assert record["rsa"] is None or record["rsa"] >= 0.0


def test_catalytic_zinc_kept_surface_zinc_rejected(structure: Any, analysis: Any, block: Dict[str, Any]) -> None:
    candidates = by_label(structure, analysis)
    catalytic = candidates["ZN A:1"]
    surface = candidates["ZN A:401"]
    assert catalytic.plausible
    assert len(catalytic.features["coordination"]) >= 3
    assert not any("buffer, salt or cryoprotectant" in reason for reason in catalytic.reasons)
    assert not surface.plausible
    assert len(surface.features["coordination"]) == 1
    rejected = {(record["id"], record["auth_seq_id"]): record for record in block["rejected"]}
    assert rejected[("ZN", 1)]["reason"].startswith("outscored by SDF")
    assert "buffer, salt or cryoprotectant" in rejected[("ZN", 401)]["reason"]


def test_block_keys_and_rerun_without_force(kit_dir: Path) -> None:
    assert pl.main([str(kit_dir), "--no-annotations"]) == 0
    state = kitstate.load(kit_dir)
    kitstate.validate(state)
    block = state["ligand"]
    assert tuple(block) == pl.BLOCK_KEYS
    assert set(block["chosen"]) == set(pl.CANDIDATE_KEYS) | {"forced"}
    for record in block["rejected"]:
        assert set(record) == set(pl.CANDIDATE_KEYS) | {"reason"}
    for record in block["interface"]:
        assert tuple(record) == pl.INTERFACE_KEYS
    assert block["cutoff_angstrom"] == pl.DEFAULT_CUTOFF
    assert block["structure_file"] == "work/3IOG.cif"
    assert block["source"] == "https://files.rcsb.org/download/3IOG.cif.gz"
    assert block["target_entity"]["uniprot"] == "P26918"
    assert [entry["script"] for entry in state["provenance"]] == ["scripts/00_init.py", "scripts/02_pick_ligand.py"]

    before = (kit_dir / "kit.json").read_text(encoding="utf-8")
    assert pl.main([str(kit_dir), "--no-annotations"]) == 0
    after = (kit_dir / "kit.json").read_text(encoding="utf-8")
    assert after == before
    assert list(json.loads(after)).count("ligand") == 1


def test_list_writes_nothing(kit_dir: Path, capsys: pytest.CaptureFixture) -> None:
    before = (kit_dir / "kit.json").read_text(encoding="utf-8")
    assert pl.main([str(kit_dir), "--list", "--no-annotations"]) == 0
    output = capsys.readouterr().out
    assert (kit_dir / "kit.json").read_text(encoding="utf-8") == before
    lines = [line for line in output.splitlines() if not line.startswith("#")]
    assert "SDF A:311" in lines[1]
    assert "GOL A:2" in output and "SO4 A:4" in output


def test_asu_and_assembly_agree_on_fixture(structure: Any) -> None:
    asu = pl.load_structure(STRUCTURE, "3IOG", pl.ASU)
    assert asu.assembly == pl.ASU
    assert len(asu.xyz) == len(structure.xyz)
    with pytest.raises(pl.PickError):
        pl.load_structure(STRUCTURE, "3IOG", "7")


def test_charged_groups_of_small_molecule(structure: Any, analysis: Any) -> None:
    sdf = by_label(structure, analysis)["SDF A:311"]
    roles = pl.small_molecule_roles(structure, sdf.atoms)
    charges = {structure.atom_name[atom]: role.charge for atom, role in roles.items()}
    assert charges == {"O11": -1, "O12": -1, "O13": -1}


@pytest.mark.network
def test_real_entry_cofactor(tmp_path: Path) -> None:
    kit_dir = tmp_path / "1ENY"
    kit_dir.mkdir()
    kitstate.save(kit_dir, kitstate.new_state("1ENY"))
    assert pl.main([str(kit_dir), "--cache-dir", str(tmp_path / "cache")]) == 0
    assert kitstate.load(kit_dir)["ligand"]["chosen"]["id"] == "NAD"
