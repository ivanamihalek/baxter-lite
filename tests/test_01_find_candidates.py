"""Tests for step 1: `scripts/01_find_candidates.py`.

Everything except the test marked `network` runs offline, on `tests/fixtures/rcsb_search_response.json`
(raw RCSB search and Data API responses) or on synthetic records.
"""

import importlib.util
import json
import logging
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List, Mapping, Tuple

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "01_find_candidates.py"
FIXTURE = REPO / "tests" / "fixtures" / "rcsb_search_response.json"


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("find_candidates", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


fc = load_script()


@pytest.fixture(scope="module")
def settings() -> Any:
    themes = fc.load_themes()
    return fc.Settings(themes=themes["themes"], annotation_types=themes["annotation_types"],
                       mutation_words=themes["mutation_words"], additives=fc.load_additives())


@pytest.fixture(scope="module")
def fixture() -> Dict[str, Any]:
    with FIXTURE.open(encoding="utf-8") as handle:
        return json.load(handle)


@pytest.fixture(scope="module")
def fixture_records(fixture: Dict[str, Any], settings: Any) -> List[Dict[str, Any]]:
    hits, entities, entries = fixture_inputs(fixture)
    return fc.build_candidates(hits, entities, entries, settings)


def fixture_inputs(fixture: Mapping[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    hits: Dict[str, Any] = {}
    for search in fixture["searches"]:
        spec = fc.SearchSpec(search["search_pass"], search["theme"], None, 0)
        fc.add_hits(hits, spec, search["response"]["result_set"])
    entities = {item["rcsb_id"]: item for item in fixture["polymer_entities_response"]["data"]["polymer_entities"]}
    entries = {item["rcsb_id"]: item for item in fixture["entries_response"]["data"]["entries"]}
    return hits, entities, entries


def by_pdb(records: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    return {record["pdb_id"]: record for record in records}


def synthetic_record(settings: Any, **overrides: Any) -> Dict[str, Any]:
    """A plain pass-B record with a drug-like ligand; `overrides` replace any of its fields."""
    polymer_entities = [{"entity_id": "1", "type": "Protein", "length": 250, "description": "Some enzyme"}]
    record = {"pdb_id": "1ABC", "entity_id": "1", "url": "https://www.rcsb.org/structure/1ABC",
              "title": "Crystal structure of some enzyme", "keywords": "HYDROLASE", "method": "X-RAY DIFFRACTION",
              "resolution": 2.4, "organism": "Escherichia coli", "taxon_id": 562, "gene": "abcA",
              "protein_name": "Some enzyme", "uniprot": "P00001", "target_length": 250,
              "polymer_entities": polymer_entities, "protein_entity_count": 1, "chain_count": 1,
              "assembly": "Monomer (monomeric)", "nonpolymer_ids": ["NXL"], "ligand_ids": ["NXL"],
              "ligands_of_interest": [], "known_mutation": False, "mutation": None, "mutation_source": None,
              "vpr_themes": [], "vpr_themes_confirmed": [], "search_pass": "B", "score": 0.0, "reasons": [],
              "other_entries": []}
    record.update(overrides)
    if "nonpolymer_ids" in overrides and "ligand_ids" not in overrides:
        additives = settings.additives
        record["ligand_ids"] = [comp for comp in overrides["nonpolymer_ids"] if not fc.is_additive(comp, additives)]
    return fc.score_record(record, settings)


def check_record_schema(record: Mapping[str, Any]) -> None:
    assert set(record) == set(fc.RECORD_KEYS)
    assert isinstance(record["pdb_id"], str) and len(record["pdb_id"]) == 4
    assert isinstance(record["entity_id"], str)
    assert isinstance(record["uniprot"], str) and record["uniprot"]
    assert isinstance(record["known_mutation"], bool)
    assert isinstance(record["score"], float)
    assert record["search_pass"] in ("A", "B")
    assert record["reasons"] and all(isinstance(reason, str) for reason in record["reasons"])
    for key in ("nonpolymer_ids", "ligand_ids", "ligands_of_interest", "vpr_themes", "vpr_themes_confirmed",
                "other_entries"):
        assert isinstance(record[key], list)
    for poly in record["polymer_entities"]:
        assert set(poly) == {"entity_id", "type", "length", "description"}


# ---------------------------------------------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------------------------------------------

def test_mutation_outranks_vpr_theme_outranks_plain(settings: Any) -> None:
    vpr_title = "Crystal structure of a beta-lactamase"
    themed = {"title": vpr_title, "vpr_themes": ["beta-lactamase"], "vpr_themes_confirmed": ["beta-lactamase"],
              "search_pass": "A"}
    mutation = {"known_mutation": True, "mutation": "S70G", "mutation_source": "pdbx_mutation"}
    plain = synthetic_record(settings, pdb_id="1AAA", uniprot="P00001")
    vpr = synthetic_record(settings, pdb_id="2BBB", uniprot="P00002", **themed)
    vpr_mutant = synthetic_record(settings, pdb_id="3CCC", uniprot="P00003", **themed, **mutation)
    assert vpr_mutant["score"] > vpr["score"] > plain["score"]
    ranked = fc.deduplicate([plain, vpr, vpr_mutant])
    assert [record["pdb_id"] for record in ranked] == ["3CCC", "2BBB", "1AAA"]


def test_unconfirmed_theme_mutation_ranks_below_confirmed_vpr_entry(settings: Any) -> None:
    unconfirmed = synthetic_record(settings, vpr_themes=["toxin"], search_pass="A", known_mutation=True,
                                   mutation="D51A", mutation_source="title")
    confirmed = synthetic_record(settings, vpr_themes=["toxin"], vpr_themes_confirmed=["toxin"], search_pass="A")
    assert confirmed["score"] > unconfirmed["score"]


def test_additives_only_entry_is_penalised(settings: Any) -> None:
    additives_only = synthetic_record(settings, pdb_id="1AAA", uniprot="P00001", nonpolymer_ids=["GOL", "SO4"])
    drug_like = synthetic_record(settings, pdb_id="2BBB", uniprot="P00002", nonpolymer_ids=["NXL", "SO4"])
    assert additives_only["ligand_ids"] == []
    assert drug_like["ligand_ids"] == ["NXL"]
    assert any("only additives" in reason for reason in additives_only["reasons"])
    assert additives_only["score"] < 0 < drug_like["score"]
    ranked = fc.deduplicate([additives_only, drug_like])
    assert [record["pdb_id"] for record in ranked] == ["2BBB", "1AAA"]


def test_additive_patterns(settings: Any) -> None:
    for comp_id in ("GOL", "so4", "PEG", "PG4", "PGE", "EDO"):
        assert fc.is_additive(comp_id, settings.additives), comp_id
    for comp_id in ("NXL", "ATP", "FAD", "HEM"):
        assert not fc.is_additive(comp_id, settings.additives), comp_id


def test_chain_and_length_penalties(settings: Any) -> None:
    long_entities = [{"entity_id": "1", "type": "Protein", "length": 250, "description": "target"},
                     {"entity_id": "2", "type": "Protein", "length": 1400, "description": "partner"}]
    crowded = synthetic_record(settings, chain_count=12, polymer_entities=long_entities, protein_entity_count=2)
    lean = synthetic_record(settings)
    assert any("many chains (12)" in reason for reason in crowded["reasons"])
    assert any("very long entity (1400 aa)" in reason for reason in crowded["reasons"])
    assert crowded["score"] < lean["score"]


def test_every_scored_record_has_reasons(settings: Any, fixture_records: List[Dict[str, Any]]) -> None:
    assert synthetic_record(settings)["reasons"]
    assert fixture_records
    for record in fixture_records:
        assert record["reasons"], record["pdb_id"]
        total = sum(float(reason.split()[0]) for reason in record["reasons"])
        assert total == pytest.approx(record["score"])


# ---------------------------------------------------------------------------------------------------------------
# Deduplication
# ---------------------------------------------------------------------------------------------------------------

def test_deduplication_keeps_best_entry_per_uniprot(settings: Any) -> None:
    worse = synthetic_record(settings, pdb_id="1AAA", uniprot="P12345", resolution=2.6)
    better = synthetic_record(settings, pdb_id="2BBB", uniprot="P12345", known_mutation=True, mutation="S70G",
                              mutation_source="pdbx_mutation")
    other = synthetic_record(settings, pdb_id="3CCC", uniprot="Q99999")
    kept = fc.deduplicate([worse, other, better])
    assert [record["pdb_id"] for record in kept] == ["2BBB", "3CCC"]
    assert kept[0]["other_entries"] == ["1AAA"]


def test_fixture_deduplication(fixture_records: List[Dict[str, Any]]) -> None:
    records = by_pdb(fixture_records)
    pdb_ids = [record["pdb_id"] for record in fixture_records]
    assert len(pdb_ids) == len(set(pdb_ids))
    uniprots = [record["uniprot"] for record in fixture_records]
    assert len(uniprots) == len(set(uniprots))
    # 4MUS and 4MUR are the same VanXYc protein (Q9JN36); 4MUS has the better score.
    assert "4MUR" not in records
    assert records["4MUS"]["other_entries"] == ["4MUR"]


# ---------------------------------------------------------------------------------------------------------------
# Known mutation
# ---------------------------------------------------------------------------------------------------------------

def test_known_mutation_from_pdbx_mutation() -> None:
    assert fc.detect_mutation("F110A/M221A", "OXA-23 imipenem complex", None) == (True, "F110A/M221A", "pdbx_mutation")


def test_known_mutation_from_title() -> None:
    title = "KPC-2 G89D Mutant in Complex with Avibactam"
    assert fc.detect_mutation(None, title, "HYDROLASE") == (True, "G89D", "title")
    assert fc.detect_mutation(None, "Structure of the Asp179Asn variant", None) == (True, "Asp179Asn", "title")
    assert fc.detect_mutation(None, "Structure of a triple mutant of OXA-48", None) == (True, "triple mutant", "title")


def test_no_known_mutation() -> None:
    title = "Crystal structure of a C2A domain from strain H37Rv"
    assert fc.detect_mutation(None, title, "TOXIN") == (False, None, None)
    assert fc.detect_mutation("NO", "Wild-type enzyme", None) == (False, None, None)
    # A modified residue (carbamylated lysine) is not a substitution.
    assert fc.detect_mutation("K53KCX", "OXA-10 in complex with an inhibitor", None) == (False, None, None)


def test_generic_pdbx_mutation_takes_detail_from_title() -> None:
    assert fc.detect_mutation("YES", "FimH Y48A in complex with mannoside", None) == (True, "Y48A", "title")
    assert fc.detect_mutation("YES", "FimH in complex with mannoside", None) == (True, "YES", "pdbx_mutation")


def test_fixture_known_mutation(fixture_records: List[Dict[str, Any]]) -> None:
    records = by_pdb(fixture_records)
    assert (records["5F83"]["known_mutation"], records["5F83"]["mutation"]) == (True, "C69G")
    assert records["5F83"]["mutation_source"] == "pdbx_mutation"
    assert (records["8RWP"]["known_mutation"], records["8RWP"]["mutation"]) == (True, "G89D")
    assert records["8RWP"]["mutation_source"] == "title"
    for pdb_id in ("1PBE", "4WZ5", "1XR3"):
        assert records[pdb_id]["known_mutation"] is False, pdb_id
        assert records[pdb_id]["mutation"] is None, pdb_id


def test_fixture_ranking(fixture_records: List[Dict[str, Any]]) -> None:
    order = [record["pdb_id"] for record in fixture_records]
    # described VPR mutations first, then VPR-themed entries, then plain, then the GOL-only entry last
    assert set(order[:3]) == {"8RWP", "5F83", "4MUS"}
    assert set(order[3:5]) == {"4WZ5", "1XR3"}
    assert order[5:] == ["1PBE", "2ZOY"]
    assert any("only additives: GOL" in reason for reason in by_pdb(fixture_records)["2ZOY"]["reasons"])


def test_make_record_rejects_failing_filters(fixture: Dict[str, Any], settings: Any) -> None:
    hits, entities, entries = fixture_inputs(fixture)
    narrow = fc.Settings(min_length=100, max_length=200, additives=settings.additives)
    with pytest.raises(fc.CandidateRejected, match="target length"):
        fc.make_record("5F83_1", hits["5F83_1"], entities["5F83_1"], entries["5F83"], narrow)
    strict = fc.Settings(max_resolution=1.0, additives=settings.additives)
    with pytest.raises(fc.CandidateRejected, match="resolution"):
        fc.make_record("5F83_1", hits["5F83_1"], entities["5F83_1"], entries["5F83"], strict)


# ---------------------------------------------------------------------------------------------------------------
# Query construction
# ---------------------------------------------------------------------------------------------------------------

def terminals_of(spec: Any, attribute: str) -> List[Dict[str, Any]]:
    return [params for params in fc.iter_terminals(spec.query.to_dict()) if params.get("attribute") == attribute]


def test_length_and_resolution_options_in_queries() -> None:
    settings = fc.Settings(min_length=150, max_length=400, max_resolution=2.0, themes=("toxin", "gyrase"),
                           mutation_words=("mutant",))
    pass_a, pass_b = fc.build_searches(settings, 10)
    assert len(pass_a) == 4 and len(pass_b) == 1
    for spec in pass_a + pass_b:
        (length,) = terminals_of(spec, fc.ATTR_LENGTH)
        assert length["operator"] == "range"
        assert (length["value"]["from"], length["value"]["to"]) == (150, 400)
        (resolution,) = terminals_of(spec, fc.ATTR_RESOLUTION)
        assert (resolution["operator"], resolution["value"]) == ("less_or_equal", 2.0)
        (bacteria,) = terminals_of(spec, fc.ATTR_LINEAGE_ID)
        assert bacteria["value"] == fc.BACTERIA_TAXID


def test_pass_queries_differ_in_vpr_terms() -> None:
    settings = fc.Settings(themes=("efflux pump",), mutation_words=("mutant", "mutation"))
    pass_a, pass_b = fc.build_searches(settings, 5)
    assert all(spec.theme == "efflux pump" and spec.search_pass == "A" for spec in pass_a)
    assert terminals_of(pass_a[0], fc.ATTR_TITLE)[0]["value"] == "mutant mutation"
    assert not terminals_of(pass_a[1], fc.ATTR_TITLE)
    assert terminals_of(pass_a[1], fc.ATTR_ANNOTATION_NAME)[0]["value"] == "efflux pump"
    texts = [params["value"] for params in fc.iter_terminals(pass_a[1].query.to_dict()) if "attribute" not in params]
    assert texts == ['"efflux pump"']
    (spec_b,) = pass_b
    assert not terminals_of(spec_b, fc.ATTR_ANNOTATION_NAME) and spec_b.sort == fc.PASS_B_SORT


def test_organism_option_in_query() -> None:
    by_taxid = fc.build_structural_query(fc.Settings(organism="1280")).to_dict()
    lineage_ids = [params["value"] for params in fc.iter_terminals(by_taxid)
                   if params["attribute"] == fc.ATTR_LINEAGE_ID]
    assert lineage_ids == [fc.BACTERIA_TAXID, "1280"]
    by_name = fc.build_structural_query(fc.Settings(organism="Staphylococcus aureus")).to_dict()
    names = [params["value"] for params in fc.iter_terminals(by_name) if params["attribute"] == fc.ATTR_LINEAGE_NAME]
    assert names == ["Staphylococcus aureus"]


def test_parse_length() -> None:
    assert fc.parse_length("150:450") == (150, 450)
    assert fc.parse_length(":300") == (100, 300)
    assert fc.parse_length("200:") == (200, 600)
    for bad in ("300", "a:b", "500:100", "0:100"):
        with pytest.raises(Exception):
            fc.parse_length(bad)


# ---------------------------------------------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------------------------------------------

def test_candidates_json_round_trip(tmp_path: Path, fixture_records: List[Dict[str, Any]]) -> None:
    path = tmp_path / "out" / "candidates.json"
    fc.write_candidates(fixture_records, path)
    with path.open(encoding="utf-8") as handle:
        loaded = json.load(handle)
    assert isinstance(loaded, list)
    assert loaded == fixture_records
    for record in loaded:
        check_record_schema(record)


def test_table_xlsx_lists_every_candidate(tmp_path: Path, fixture_records: List[Dict[str, Any]]) -> None:
    from openpyxl import load_workbook

    path = tmp_path / "out" / "candidates.xlsx"
    fc.write_table(fixture_records, path)
    rows = list(load_workbook(path).active.iter_rows(values_only=True))
    assert list(rows[0]) == [name for name, _ in fc.TABLE_COLUMNS]
    assert len(rows) == len(fixture_records) + 1
    columns = {name: index for index, name in enumerate(rows[0])}
    for rank, (row, record) in enumerate(zip(rows[1:], fixture_records), start=1):
        assert row[columns["#"]] == rank
        assert row[columns["PDB"]] == record["pdb_id"]
        assert row[columns["score"]] == pytest.approx(record["score"])
        assert row[columns["mutation"]] == (record["mutation"] if record["known_mutation"] else None)
        assert row[columns["reasons"]] == fc.TABLE_SEPARATOR.join(record["reasons"])


def test_table_path_defaults_to_output_suffix() -> None:
    args = fc.parse_args(["-o", "runs/found.json"])
    assert args.table is None
    with pytest.raises(SystemExit):
        fc.parse_args(["-o", "found.xlsx"])


def test_cached_search_is_reused(tmp_path: Path) -> None:
    cache = fc.ResponseCache(tmp_path)
    settings = fc.Settings(themes=("toxin",))
    spec = fc.build_searches(settings, 5)[0][0]
    cached = {"request": fc.search_request(spec), "total_count": 2, "result_set": ["1ABC_1", "2XYZ_2"]}
    cache.put("search", fc._digest(fc.search_request(spec)), cached)
    log = logging.getLogger("test_01")
    assert fc.run_search(spec, cache, log) == ["1ABC_1", "2XYZ_2"]


# ---------------------------------------------------------------------------------------------------------------
# Live
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.network
def test_live_search_returns_valid_records(tmp_path: Path) -> None:
    themes = fc.load_themes()
    settings = fc.Settings(themes=("beta-lactamase",), annotation_types=themes["annotation_types"],
                           mutation_words=themes["mutation_words"], additives=fc.load_additives())
    log = logging.getLogger("test_01")
    records = fc.find_candidates(settings, 3, False, fc.ResponseCache(tmp_path), log)
    assert records
    for record in records:
        check_record_schema(record)
