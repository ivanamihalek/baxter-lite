"""Tests for step 3: `scripts/03_design_mutation.py`.

Everything runs offline on the fixture kit `tests/fixtures/kit_interface/`, whose `kit.json` holds a hand-written
`ligand` block and whose `work/3IOG.cif` is the trimmed 3IOG of step 2 with Leu161 and Tyr164 turned into a
disulfide-bonded pair of cysteines (`tests/fixtures/make_kit_interface.py`). The interface list of that block is
written by hand, so that one residue exercises each score component: a small buried residue in a tight pocket
(Thr157), an exposed residue barely in contact (Leu223), a buried leucine (Leu182), an arginine salt-bridging the
ligand (Arg121), a residue hydrogen-bonding it (Asp120), a cysteine in the synthetic disulfide (Cys161) and one
without a partner (Cys221).

Because the structure is trimmed to the pocket, the shell around a side chain holds fewer atoms than in the full
entry; the tests therefore compare components with each other rather than against absolute values taken from a
real structure.
"""

import importlib.util
import json
import shutil
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List, Optional, Tuple

import pytest

from baxterlite import kitstate
from baxterlite.log import get_logger

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "03_design_mutation.py"
KIT = REPO / "tests" / "fixtures" / "kit_interface"

TIGHT_POCKET = 157      # THR, almost fully buried, 39 heavy atoms in its shell
EXPOSED = 223           # LEU, one contact at 4.40 A, relative accessibility 0.60
BURIED_LEUCINE = 182
SALT_BRIDGE = 121       # ARG, hydrogen bond and salt bridge to the ligand
HYDROGEN_BOND = 120     # ASP, hydrogen bond, no salt bridge
DISULFIDE = 161         # CYS, bridged to Cys164
FREE_CYSTEINE = 221     # CYS, no partner


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("design_mutation", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


dm = load_script()
log = get_logger("test_03_design_mutation", False)


@pytest.fixture()
def kit_dir(tmp_path: Path) -> Path:
    target = tmp_path / "3IOG"
    shutil.copytree(KIT, target)
    return target


@pytest.fixture(scope="module")
def weights() -> Any:
    return dm.load_weights()


@pytest.fixture(scope="module")
def coordinates() -> Any:
    return dm.read_coordinates(KIT / "work" / "3IOG.cif")


@pytest.fixture(scope="module")
def state() -> Dict[str, Any]:
    return kitstate.load(KIT)


@pytest.fixture(scope="module")
def sites(state: Dict[str, Any], coordinates: Any, weights: Any) -> Dict[int, Any]:
    found = dm.build_sites(state["ligand"], coordinates.structure, weights, log)
    return {site.auth_seq_id: site for site in found}


@pytest.fixture(scope="module")
def result(state: Dict[str, Any], coordinates: Any, weights: Any) -> Any:
    return dm.design(state, coordinates, weights, log)


def components(sites: Dict[int, Any], weights: Any, number: int, to_letter: str) -> Dict[str, float]:
    site = sites[number]
    return dm.score_pair(site, site.letter, to_letter, weights)


def write_candidate_block(kit_dir: Path, mutation: str) -> None:
    """Give the kit a `candidate` block, as step 1 records it, describing one point mutation."""
    record = {"source": "hand-written for the test", "pdb_id": "3IOG", "entity_id": "1", "known_mutation": True,
              "mutation": mutation, "mutation_source": "pdbx_mutation"}
    state = kitstate.load(kit_dir)
    state["candidate"] = record
    kitstate.save(kit_dir, state)


def pairs_of(block: Dict[str, Any]) -> List[Tuple[int, str]]:
    return [(entry["residue"]["auth_seq_id"], entry["replacement"]["letter"]) for entry in block["ranked"]]


def rank_of(block: Dict[str, Any], number: int, to_letter: str) -> Optional[int]:
    found = pairs_of(block)
    pair = (number, to_letter)
    return found.index(pair) if pair in found else None


# ---------------------------------------------------------------------------------------------------------------
# The score components
# ---------------------------------------------------------------------------------------------------------------

def test_steric_clash_needs_a_tight_pocket(sites: Dict[int, Any], weights: Any) -> None:
    tight = components(sites, weights, TIGHT_POCKET, "W")
    exposed = components(sites, weights, EXPOSED, "W")
    assert sites[TIGHT_POCKET].crowding > 3 * sites[EXPOSED].crowding
    assert tight["steric_clash"] > 2.0
    assert exposed["steric_clash"] < 0.5
    assert tight["steric_clash"] > 5 * exposed["steric_clash"]
    # The exposed residue is penalised for barely touching the ligand, the buried one is not.
    assert exposed["weak_contact"] < 0.0
    assert tight["weak_contact"] == 0.0


def test_buried_leucine_to_aspartate_is_a_polarity_change(sites: Dict[int, Any], weights: Any,
                                                          result: Any) -> None:
    aspartate = components(sites, weights, BURIED_LEUCINE, "D")
    isoleucine = components(sites, weights, BURIED_LEUCINE, "I")
    assert aspartate["polarity_change"] > 2.0
    assert aspartate["polarity_change"] == max(aspartate.values())
    assert isoleucine["polarity_change"] == 0.0
    assert isoleucine["similar_replacement"] == weights.weight("similar_replacement") < 0.0
    assert dm.total(isoleucine) < 0.0
    assert rank_of(record_block(result), BURIED_LEUCINE, "I") is None


def test_charge_reversal_beats_charge_removal(sites: Dict[int, Any], weights: Any) -> None:
    glutamate = components(sites, weights, SALT_BRIDGE, "E")
    alanine = components(sites, weights, SALT_BRIDGE, "A")
    assert dm.total(glutamate) > dm.total(alanine)
    # The charge component is what makes the difference: it is larger than the whole gap.
    difference = glutamate["charge_change"] - alanine["charge_change"]
    assert difference > 0.0
    assert difference > dm.total(glutamate) - dm.total(alanine)


def test_hydrogen_bond_loss_is_graded(sites: Dict[int, Any], weights: Any) -> None:
    phenylalanine = components(sites, weights, HYDROGEN_BOND, "F")
    tyrosine = components(sites, weights, HYDROGEN_BOND, "Y")
    assert phenylalanine["hydrogen_bond_loss"] == weights.weight("hydrogen_bond_loss")
    assert 0.0 < tyrosine["hydrogen_bond_loss"] < phenylalanine["hydrogen_bond_loss"]
    # A residue that makes no hydrogen bond to the ligand cannot lose one.
    assert components(sites, weights, EXPOSED, "F")["hydrogen_bond_loss"] == 0.0


def test_disulfide_is_detected_and_scored(sites: Dict[int, Any], weights: Any) -> None:
    assert sites[DISULFIDE].disulfide_partner is not None
    assert "164" in sites[DISULFIDE].disulfide_partner
    assert sites[FREE_CYSTEINE].disulfide_partner is None
    bridged = components(sites, weights, DISULFIDE, "A")
    free = components(sites, weights, FREE_CYSTEINE, "A")
    assert bridged["disulfide_broken"] == weights.weight("disulfide_broken") > 0.0
    assert free["disulfide_broken"] == 0.0
    # Replacing a bridged cysteine by another cysteine keeps the bridge.
    assert components(sites, weights, DISULFIDE, "S")["disulfide_broken"] > 0.0


def test_proline_costs_more_in_a_helix(sites: Dict[int, Any], weights: Any) -> None:
    in_helix = components(sites, weights, TIGHT_POCKET, "P")
    assert sites[TIGHT_POCKET].secondary_structure == "helix"
    assert in_helix["proline_introduction"] == pytest.approx(weights.weight("proline_introduction")
                                                             + weights.weight("proline_in_secondary_structure"))
    coil = next(site for site in sites.values() if site.secondary_structure == dm.COIL)
    relaxed = dm.score_pair(coil, coil.letter, "P", weights)
    assert relaxed["proline_introduction"] == pytest.approx(weights.weight("proline_introduction"))


# ---------------------------------------------------------------------------------------------------------------
# The ranked list
# ---------------------------------------------------------------------------------------------------------------

def record_block(result: Any) -> Dict[str, Any]:
    return dm.build_block(result.ranked, dm.load_weights(), {"structure_file": "work/3IOG.cif",
                                                             "target_chain": "A"},
                          result.known, result.forced, dm.DEFAULT_TOP)


def test_ranked_list_is_sorted_unique_and_explained(kit_dir: Path) -> None:
    assert dm.main([str(kit_dir), "--top", "7"]) == 0
    state = kitstate.load(kit_dir)
    kitstate.validate(state)
    block = state["mutation"]
    assert tuple(block) == dm.BLOCK_KEYS
    assert block["source"] == dm.COMPUTED
    assert block["top"] == 7
    assert len(block["ranked"]) == 7
    scores = [entry["score"] for entry in block["ranked"]]
    assert scores == sorted(scores, reverse=True)
    assert len(set(pairs_of(block))) == len(block["ranked"])
    for entry in block["ranked"]:
        assert tuple(entry) == dm.RANKED_KEYS
        assert tuple(entry["residue"]) == dm.RESIDUE_KEYS
        assert set(entry["components"]) == set(dm.COMPONENTS)
        assert entry["score"] == pytest.approx(sum(entry["components"].values()))
        assert entry["rationale"].strip()
        assert entry["replacement"]["letter"] != entry["replacement"]["from_letter"]
    assert [entry["script"] for entry in state["provenance"]][-1] == dm.SCRIPT


def test_rerun_without_force_changes_nothing(kit_dir: Path) -> None:
    assert dm.main([str(kit_dir)]) == 0
    before = (kit_dir / "kit.json").read_text(encoding="utf-8")
    assert dm.main([str(kit_dir)]) == 0
    after = (kit_dir / "kit.json").read_text(encoding="utf-8")
    assert after == before
    assert list(json.loads(after)).count("mutation") == 1
    assert dm.main([str(kit_dir), "--force"]) == 0
    state = kitstate.load(kit_dir)
    assert [entry["script"] for entry in state["provenance"]].count(dm.SCRIPT) == 2


def test_explain_prints_a_table(kit_dir: Path, capsys: pytest.CaptureFixture) -> None:
    assert dm.main([str(kit_dir), "--explain", "--top", "3"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].split() == ["#", "mutation", "residue", "score", "components"]
    assert len(lines) == 3 + 2       # the header and one line per candidate, plus the summary line
    assert [line.split()[0] for line in lines[1:4]] == ["1", "2", "3"]
    assert "steric_clash" in "".join(lines) or "polarity_change" in "".join(lines)


def test_forcing_a_pair_puts_it_first(kit_dir: Path) -> None:
    assert dm.main([str(kit_dir), "--residue", str(EXPOSED), "--to", "ILE"]) == 0
    block = kitstate.load(kit_dir)["mutation"]
    first = block["ranked"][0]
    assert (first["residue"]["auth_seq_id"], first["replacement"]["letter"]) == (EXPOSED, "I")
    assert block["forced"] == {"residue": first["residue"], "replacement": "I"}
    assert set(first["components"]) == set(dm.COMPONENTS)
    assert first["components"]["similar_replacement"] < 0.0
    assert first["rationale"].strip()
    # A forced pair is pinned, so it need not be the highest-scoring one; the rest stay in order.
    assert first["score"] < block["ranked"][1]["score"]
    rest = [entry["score"] for entry in block["ranked"][1:]]
    assert rest == sorted(rest, reverse=True)
    assert len(set(pairs_of(block))) == len(block["ranked"])


def test_residue_alone_restricts_the_list(kit_dir: Path) -> None:
    assert dm.main([str(kit_dir), "--residue", str(TIGHT_POCKET)]) == 0
    block = kitstate.load(kit_dir)["mutation"]
    assert {number for number, _letter in pairs_of(block)} == {TIGHT_POCKET}
    assert block["forced"] is None


def test_unknown_residue_or_replacement_fails_cleanly(kit_dir: Path) -> None:
    assert dm.main([str(kit_dir), "--residue", "999", "--to", "W"]) == 1
    assert dm.main([str(kit_dir), "--residue", str(EXPOSED), "--to", "ZZZ"]) == 1
    assert "mutation" not in kitstate.load(kit_dir)


# ---------------------------------------------------------------------------------------------------------------
# Weights
# ---------------------------------------------------------------------------------------------------------------

def test_doubling_a_weight_changes_only_that_component(kit_dir: Path, tmp_path: Path) -> None:
    assert dm.main([str(kit_dir)]) == 0
    before = kitstate.load(kit_dir)["mutation"]
    doubled = tmp_path / "doubled.yaml"
    raw = (REPO / "data" / "mutation_weights.yaml").read_text(encoding="utf-8")
    weight = dm.load_weights().weight("disulfide_broken")
    doubled.write_text(raw.replace(f"disulfide_broken: {weight}", f"disulfide_broken: {2.0 * weight}"),
                       encoding="utf-8")
    assert dm.main([str(kit_dir), "--force", "--weights", str(doubled)]) == 0
    after = kitstate.load(kit_dir)["mutation"]

    assert after["weights_file"] == str(doubled)
    assert after["weights_sha256"] != before["weights_sha256"]
    bridged = [(number, letter) for number, letter in pairs_of(after) if number == DISULFIDE]
    assert len(bridged) > len([pair for pair in pairs_of(before) if pair[0] == DISULFIDE])
    old = {pair: entry for pair, entry in zip(pairs_of(before), before["ranked"])}
    new = {pair: entry for pair, entry in zip(pairs_of(after), after["ranked"])}
    for pair in old.keys() & new.keys():
        for name in dm.COMPONENTS:
            expected = old[pair]["components"][name]
            if name == "disulfide_broken" and pair[0] == DISULFIDE:
                expected = 2.0 * expected
            assert new[pair]["components"][name] == pytest.approx(expected), (pair, name)


def test_a_weights_file_without_a_component_is_refused(tmp_path: Path) -> None:
    broken = tmp_path / "broken.yaml"
    broken.write_text("components: {steric_clash: 1.0}\ngeometry: {}\n", encoding="utf-8")
    with pytest.raises(dm.DesignError, match="has no weight for"):
        dm.load_weights(broken)


# ---------------------------------------------------------------------------------------------------------------
# Known mutations: literature or invented
# ---------------------------------------------------------------------------------------------------------------

def test_known_mutation_at_the_interface_is_literature(kit_dir: Path) -> None:
    write_candidate_block(kit_dir, "T157A")
    assert dm.main([str(kit_dir)]) == 0
    block = kitstate.load(kit_dir)["mutation"]
    assert block["source"] == "https://www.rcsb.org/structure/3IOG"      # the entry the mutation comes from
    first = block["ranked"][0]
    assert (first["residue"]["auth_seq_id"], first["replacement"]["letter"]) == (TIGHT_POCKET, "A")
    assert first["literature"]["mutation"] == "T157A"
    assert first["literature"]["entry_is_mutant"] is False
    assert first["components"]["known_vpr"] > 0.0
    assert "on record" in first["rationale"]
    assert block["known_mutation"]["at_interface"] is True
    assert block["known_mutation"]["residue"]["auth_seq_id"] == TIGHT_POCKET
    assert len(set(pairs_of(block))) == len(block["ranked"])


def test_known_mutation_away_from_the_interface_is_invented(kit_dir: Path) -> None:
    write_candidate_block(kit_dir, "Y218A")       # Tyr218 is in the structure but not at the interface
    assert dm.main([str(kit_dir)]) == 0
    block = kitstate.load(kit_dir)["mutation"]
    assert block["source"] == dm.COMPUTED
    assert block["known_mutation"] is None
    assert all(entry["literature"] is None for entry in block["ranked"])
    assert all(entry["components"]["known_vpr"] == 0.0 for entry in block["ranked"])


def test_known_mutation_with_the_wrong_residue_is_ignored(kit_dir: Path) -> None:
    write_candidate_block(kit_dir, "W157A")       # residue 157 is a threonine, not a tryptophan
    assert dm.main([str(kit_dir)]) == 0
    block = kitstate.load(kit_dir)["mutation"]
    assert block["source"] == dm.COMPUTED
    assert block["known_mutation"] is None


def test_curated_known_vpr_record_is_used(state: Dict[str, Any], coordinates: Any, weights: Any) -> None:
    curated = [dm.KnownMutation(wild_type="T", position=TIGHT_POCKET, replacement="W", note="invented for the test",
                                uniprot="P26918")]
    result = dm.design(state, coordinates, weights, log, known_vpr=curated)
    first = result.ranked[0]
    assert (first.site.auth_seq_id, first.to_letter) == (TIGHT_POCKET, "W")
    assert first.components["known_vpr"] == weights.weight("known_vpr")
    assert first.literature["note"] == "invented for the test"
    assert first.literature["accession"] == dm.KNOWN_VPR_RELATIVE
    # An accession that does not belong to this entry is not matched.
    other = [dm.KnownMutation(wild_type="T", position=TIGHT_POCKET, replacement="W", uniprot="P00000")]
    assert dm.design(state, coordinates, weights, log, known_vpr=other).known is None


def test_curated_file_is_read_and_its_reference_becomes_the_accession(tmp_path: Path) -> None:
    curated = tmp_path / "known_vpr.yaml"
    curated.write_text("mutations:\n"
                       "  - uniprot: Q6JP75\n"
                       "    mutation: Glu166Ala\n"
                       "    reference: 10.1074/jbc.M112.342279\n"
                       "    note: catalytic glutamate\n", encoding="utf-8")
    record = dm.load_known_vpr(curated)[0]
    assert (record.wild_type, record.position, record.replacement) == ("E", 166, "A")
    assert record.numbering == "author"
    assert record.accession == "https://doi.org/10.1074/jbc.M112.342279"
    assert dm.reference_url("https://www.uniprot.org/uniprotkb/Q6JP75") == \
        "https://www.uniprot.org/uniprotkb/Q6JP75"
    assert dm.reference_url(None) is None
    assert dm.load_known_vpr(tmp_path / "absent.yaml") == []
    # The file shipped with the repository is read without complaint, empty or not.
    assert isinstance(dm.load_known_vpr(), list)


def test_mutation_text_parsing() -> None:
    from baxterlite import aminoacids as aa
    assert aa.parse_mutations("E166A") == [("E", 166, "A")]
    assert aa.parse_mutations("Asp179Asn, S70G") == [("D", 179, "N"), ("S", 70, "G")]
    assert aa.parse_mutations("p.Glu166Ala") == [("E", 166, "A")]
    assert aa.parse_mutations("K53KCX") == []
    assert aa.parse_mutations("ENGINEERED MUTATION") == []
    assert aa.parse_mutations(None) == []


# ---------------------------------------------------------------------------------------------------------------
# Failure modes
# ---------------------------------------------------------------------------------------------------------------

def test_empty_interface_is_a_clear_error(kit_dir: Path, caplog: pytest.LogCaptureFixture) -> None:
    state = kitstate.load(kit_dir)
    state["ligand"]["interface"] = []
    kitstate.save(kit_dir, state)
    with caplog.at_level("ERROR"):
        assert dm.main([str(kit_dir)]) == 1
    assert "empty interface list" in caplog.text
    assert "02_pick_ligand" in caplog.text
    assert "mutation" not in kitstate.load(kit_dir)


def test_missing_ligand_block_names_the_script(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    kit_dir = tmp_path / "1ABC"
    kit_dir.mkdir()
    kitstate.save(kit_dir, kitstate.new_state("1ABC"))
    with caplog.at_level("ERROR"):
        assert dm.main([str(kit_dir)]) == 2
    assert "ligand" in caplog.text
    assert "scripts/02_pick_ligand.py" in caplog.text


def test_missing_structure_file_is_reported(kit_dir: Path, caplog: pytest.LogCaptureFixture) -> None:
    (kit_dir / "work" / "3IOG.cif").unlink()
    with caplog.at_level("ERROR"):
        assert dm.main([str(kit_dir)]) == 3
    assert "3IOG.cif" in caplog.text


def test_non_standard_interface_residue_is_skipped(kit_dir: Path) -> None:
    state = kitstate.load(kit_dir)
    records = state["ligand"]["interface"]
    unusual = dict(records[0])
    unusual["residue"] = "MSE"
    state["ligand"]["interface"] = [unusual] + records[1:]
    kitstate.save(kit_dir, state)
    assert dm.main([str(kit_dir)]) == 0       # MSE reads as methionine
    state["ligand"]["interface"][0]["residue"] = "UNK"
    kitstate.save(kit_dir, state)
    assert dm.main([str(kit_dir), "--force"]) == 0
    block = kitstate.load(kit_dir)["mutation"]
    assert all(number != records[0]["auth_seq_id"] for number, _letter in pairs_of(block))
