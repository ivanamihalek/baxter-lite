"""Tests for step 6: `scripts/06_make_snv.py`.

Everything runs offline on the fixture kit `tests/fixtures/kit_ready/` (a synthetic entry 9TST): hand-written,
mutually consistent `mutation`, `protein` and `cds` blocks for an invented 19-residue protein and its 60-nt CDS

    codon  1  2  3   4   5   6   7   8   9   10  11  12  13  14  15  16  17  18  19  20
           ATG AAA TGG GGA CTG AGC GAA TTC CAT GAT CCG ACC ATC GCG TAT CGT GTG AAC CAG TAA
           M   K   W   G   L   S   E   F   H   D   P   T   I   A   Y   R   V   N   Q   *

The author numbering is UniProt + 10, so the labels (W13K, ...) differ from the `p.` positions. The ranked
candidates are W13K (TGG -> Lys needs 2 changes), G14R (GGA -> AGA transition or CGA transversion), E17K (GAA ->
AAA, destroys the EcoRI site GAATTC at nt 19), H19W (CAT -> TGG needs 3 changes) and D20V (GAT -> GTT transversion).
"""

import copy
import importlib.util
import json
import re
import shutil
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List

import pytest

from baxterlite import kitstate
from baxterlite.dna import translate
from baxterlite.log import get_logger

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "06_make_snv.py"
KIT = REPO / "tests" / "fixtures" / "kit_ready"
REFERENCE = "ATGAAATGGGGACTGAGCGAATTCCATGATCCGACCATCGCGTATCGTGTGAACCAGTAA"
PROTEIN = "MKWGLSEFHDPTIAYRVNQ"
HEADER_RE = re.compile(r">BX-[0-9A-F]{6}")


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("make_snv", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ms = load_script()
log = get_logger("test_06_make_snv", False)


@pytest.fixture
def kit(tmp_path: Path) -> Path:
    target = tmp_path / "9TST"
    shutil.copytree(KIT, target)
    return target


def run(kit: Path, *extra: str) -> int:
    return ms.main([str(kit), *extra])


def block(kit: Path) -> Dict[str, Any]:
    return kitstate.load(kit)["snv"]


def fasta_lines(kit: Path) -> List[str]:
    return (kit / "student" / "sequence.fasta").read_text(encoding="utf-8").splitlines()


def student_sequence(kit: Path) -> str:
    return "".join(fasta_lines(kit)[1:])


def edit_state(kit: Path, **blocks: Dict[str, Any]) -> None:
    path = kit / kitstate.STATE_FILE
    state = json.loads(path.read_text(encoding="utf-8"))
    state.update(blocks)
    path.write_text(json.dumps(state, indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------------------------------------------
# The candidate walk
# ---------------------------------------------------------------------------------------------------------------

def test_unreachable_top_candidate_is_skipped_and_the_second_used(kit: Path) -> None:
    assert run(kit) == 0
    snv = block(kit)
    assert snv["candidate_rank"] == 2
    assert snv["candidate_label"] == "G14R"
    assert snv["picked"] is False
    assert snv["skipped_candidates"] == [{"rank": 1, "label": "W13K",
                                          "reason": "needs 2 nucleotide changes (TGG Trp -> Lys)"}]


def test_sequence_differs_from_the_reference_at_the_recorded_position_only(kit: Path) -> None:
    assert run(kit) == 0
    snv = block(kit)
    mutant = student_sequence(kit)
    differences = [index + 1 for index, (one, two) in enumerate(zip(REFERENCE, mutant)) if one != two]
    assert len(mutant) == len(REFERENCE)
    assert differences == [snv["cds_position"]] == [10]
    assert REFERENCE[9] == snv["ref_base"] == "G" and mutant[9] == snv["alt_base"] == "A"
    assert (snv["codon_number"], snv["codon_position"], snv["codon_ref"], snv["codon_alt"]) == (4, 1, "GGA", "AGA")


def test_translation_differs_at_the_intended_residue_only(kit: Path) -> None:
    assert run(kit) == 0
    mutated = translate(student_sequence(kit), 11)
    differences = [index + 1 for index, (one, two) in enumerate(zip(PROTEIN, mutated)) if one != two]
    assert len(mutated) == len(PROTEIN)
    assert differences == [4]
    assert PROTEIN[3] == "G" and mutated[3] == "R"
    assert block(kit)["verification"]["residue_differences"] == 1


@pytest.mark.parametrize("pick, c_notation, p_notation, kind, label", [
    ("2", "c.10G>A", "p.Gly4Arg", "transition", "G14R"),
    ("3", "c.19G>A", "p.Glu7Lys", "transition", "E17K"),
    ("5", "c.29A>T", "p.Asp10Val", "transversion", "D20V")])
def test_c_and_p_notation_hand_checked(kit: Path, pick: str, c_notation: str, p_notation: str, kind: str,
                                       label: str) -> None:
    assert run(kit, "--pick", pick) == 0
    snv = block(kit)
    assert snv["picked"] is True
    assert snv["candidate_label"] == label
    assert snv["c_notation"] == c_notation
    assert snv["p_notation"] == p_notation
    assert snv["substitution_type"] == kind
    assert snv["skipped_candidates"] == []


def test_transition_is_preferred_and_the_transversion_discarded(kit: Path) -> None:
    assert run(kit) == 0
    snv = block(kit)
    assert snv["c_notation"] == "c.10G>A" and snv["substitution_type"] == "transition"
    other = [entry for entry in snv["discarded_alternatives"] if entry["c_notation"] == "c.10G>C"]
    assert len(other) == 1
    assert other[0]["amino_acid"] == "Arg" and other[0]["type"] == "transversion"
    assert other[0]["reason"].startswith("transversion; the transition c.10G>A also gives Arg")
    assert len(snv["discarded_alternatives"]) == 8


def test_base_change_creating_a_stop_is_rejected() -> None:
    code = ms.CodonTable.unambiguous_dna_by_id[11]
    candidate = ms.Candidate(1, "W13C", 3, "W", "C")
    result, reason = ms.evaluate(candidate, REFERENCE, 0, code)
    assert reason is None
    assert result.chosen.codon_alt in {"TGT", "TGC"}
    stops = {entry["codon_alt"]: entry["reason"] for entry in result.discarded_alternatives
             if entry["amino_acid"] == "Ter"}
    assert set(stops) == {"TAG", "TGA"}
    assert all(reason.startswith("creates an internal stop codon") for reason in stops.values())


def test_restriction_site_change_is_recorded(kit: Path) -> None:
    assert run(kit, "--pick", "3") == 0
    sites = block(kit)["restriction_sites"]
    assert sites["destroyed"] == ["EcoRI"] and sites["created"] == []
    assert "EcoRI" in sites["enzymes_checked"]
    assert run(kit, "--force") == 0
    sites = block(kit)["restriction_sites"]
    assert sites["destroyed"] == [] and sites["created"] == []


def test_restriction_site_neutral_change_is_preferred() -> None:
    created, destroyed = ms.restriction_changes("TTGAATTATT", "TTGAATTCTT", 7)
    assert created == ["EcoRI"] and destroyed == []
    plain = ms.BaseChange(5, 2, 2, "A", "G", "AAA", "AGA", "R", "transition")
    cutting = ms.BaseChange(4, 2, 1, "A", "G", "AAA", "GAA", "R", "transition", ["EcoRI"])
    transversion = ms.BaseChange(3, 1, 3, "A", "C", "AAA", "AAC", "R", "transversion")
    assert sorted([transversion, cutting, plain], key=ms.BaseChange.preference) == [plain, cutting, transversion]


def test_leading_met_offset_is_honoured(kit: Path) -> None:
    state = kitstate.load(kit)
    protein, cds = copy.deepcopy(state["protein"]), copy.deepcopy(state["cds"])
    protein["uniprot_sequence"] = PROTEIN[1:]
    for entry in protein["candidates"]:
        entry["uniprot_position"] -= 1
    cds["translation_check"]["codon_offset"] = 1
    edit_state(kit, protein=protein, cds=cds)
    assert run(kit) == 0
    snv = block(kit)
    assert snv["c_notation"] == "c.10G>A"
    assert snv["p_notation"] == "p.Gly3Arg"
    assert snv["codon_number"] == 4 and snv["uniprot_position"] == 3
    assert snv["numbering"]["cds_codon"] == 4 and snv["numbering"]["uniprot_position"] == 3


# ---------------------------------------------------------------------------------------------------------------
# Numbering
# ---------------------------------------------------------------------------------------------------------------

def test_numbering_gives_author_uniprot_and_codon(kit: Path) -> None:
    assert run(kit) == 0
    numbering = block(kit)["numbering"]
    assert numbering["chain"] == "A" and numbering["author_residue"] == "14" and numbering["label_seq_id"] == 4
    assert numbering["uniprot_position"] == 4 and numbering["cds_codon"] == 4
    assert numbering["p_notation_uniprot"] == "p.Gly4Arg" and numbering["p_notation_author"] == "p.Gly14Arg"
    assert numbering["author_equals_uniprot"] is False
    assert numbering["author_scheme"] == "sequential" and numbering["author_minus_uniprot"] == [10]
    assert "Gly14 of chain A" in numbering["note"] and "Gly4 in UniProt Q9FIX0" in numbering["note"]
    assert "counts 4" in numbering["note"] and "say 14" in numbering["note"] and "shifted by +10" in numbering["note"]


def test_author_scheme_of_a_family_numbering() -> None:
    # Ambler-like: 58 and 253 skipped while UniProt runs on, insertion 140A; the 300-302 break is a disordered
    # stretch (both numberings jump) and is not a skipped author number.
    mapping = [{"author": ["22", "57"], "uniprot": [27, 62]}, {"author": ["59", "140"], "uniprot": [63, 144]},
               {"author": ["140A", "140A"], "uniprot": [145, 145]}, {"author": ["141", "252"], "uniprot": [146, 257]},
               {"author": ["254", "299"], "uniprot": [258, 303]}, {"author": ["303", "305"], "uniprot": [307, 309]}]
    scheme = ms.author_scheme(mapping)
    assert scheme["author_scheme"] == "non-sequential"
    assert scheme["author_minus_uniprot"] == [-5, -4]
    assert scheme["insertion_codes"] == ["140A"]
    assert scheme["skipped_author_numbers"] == [[58, 58], [253, 253]]


def test_author_scheme_skips_runs_not_in_uniprot() -> None:
    # An expression tag (author -13 to 0) has no UniProt position; step 4 writes `"uniprot": null` for it.
    mapping = [{"author": ["-13", "0"], "uniprot": None}, {"author": ["1", "250"], "uniprot": [25, 274]}]
    scheme = ms.author_scheme(mapping)
    assert scheme["author_scheme"] == "sequential"
    assert scheme["author_minus_uniprot"] == [-24]


def test_author_scheme_without_mapping_is_unknown(kit: Path) -> None:
    protein = copy.deepcopy(kitstate.load(kit)["protein"])
    del protein["mapping"]
    edit_state(kit, protein=protein)
    assert run(kit) == 0
    numbering = block(kit)["numbering"]
    assert numbering["author_scheme"] == "unknown" and numbering["p_notation_author"] == "p.Gly14Arg"


# ---------------------------------------------------------------------------------------------------------------
# The student file
# ---------------------------------------------------------------------------------------------------------------

def test_header_is_neutral(kit: Path) -> None:
    assert run(kit) == 0
    header = fasta_lines(kit)[0]
    assert HEADER_RE.fullmatch(header)
    state = kitstate.load(kit)
    assert header == f">{kitstate.exercise_code(state['kit_id'])}"
    assert state["kit_id"].lower() not in header.lower()
    protein, cds = state["protein"], state["cds"]
    giveaways = [protein["organism"], protein["accession"], protein["entry_name"], protein["protein_name"],
                 *protein["gene_names"], cds["organism"], cds["strain"], cds["gene"], cds["product"],
                 cds["protein_id"], cds["accessions"]["nucleotide"], "mutant", "variant", "mutation"]
    for word in giveaways:
        assert word.lower() not in header.lower(), word
    assert "fixturella" not in header.lower()


@pytest.mark.parametrize("width, lengths", [("25", [25, 25, 10]), ("60", [60]), ("7", [7] * 8 + [4]),
                                            ("0", [60])])
def test_wrapping_honours_wrap(kit: Path, width: str, lengths: List[int]) -> None:
    assert run(kit, "--wrap", width) == 0
    assert [len(line) for line in fasta_lines(kit)[1:]] == lengths
    assert block(kit)["wrap"] == int(width)


def test_plain_writes_the_bare_sequence(kit: Path) -> None:
    assert run(kit, "--plain", "--wrap", "25") == 0
    plain = (kit / "student" / "sequence.txt").read_text(encoding="utf-8")
    assert plain == student_sequence(kit) + "\n"
    assert block(kit)["student_plain"] == "student/sequence.txt"
    assert run(kit, "--force") == 0
    assert not (kit / "student" / "sequence.txt").exists()
    assert block(kit)["student_plain"] is None


# ---------------------------------------------------------------------------------------------------------------
# Failures
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("pick, needed", [("1", "needs 2 nucleotide changes"), ("4", "needs 3 nucleotide changes")])
def test_pick_on_an_unreachable_candidate_fails(kit: Path, pick: str, needed: str,
                                                caplog: pytest.LogCaptureFixture) -> None:
    assert run(kit, "--pick", pick) == 1
    message = caplog.text
    assert f"--pick {pick}" in message and "cannot be made with a single base change" in message
    assert needed in message
    assert "snv" not in kitstate.load(kit)
    assert not (kit / "student" / "sequence.fasta").exists()


def test_pick_out_of_range_fails(kit: Path, caplog: pytest.LogCaptureFixture) -> None:
    assert run(kit, "--pick", "6") == 1
    assert "ranks 5 candidate(s)" in caplog.text


def test_no_reachable_candidate_fails_naming_how_many_were_tried(kit: Path, caplog: pytest.LogCaptureFixture) -> None:
    state = kitstate.load(kit)
    mutation, protein = copy.deepcopy(state["mutation"]), copy.deepcopy(state["protein"])
    mutation["ranked"] = [mutation["ranked"][0], mutation["ranked"][3]]
    protein["candidates"] = [protein["candidates"][0], protein["candidates"][3]]
    protein["candidates"][1]["rank"] = 2
    edit_state(kit, mutation=mutation, protein=protein)
    assert run(kit) == 1
    message = caplog.text
    assert "none of the 2 ranked candidate(s) tried" in message
    assert "W13K" in message and "H19W" in message
    assert not (kit / "student").joinpath("sequence.fasta").exists()


def test_cds_not_matching_the_protein_is_detected_before_writing(kit: Path, caplog: pytest.LogCaptureFixture) -> None:
    state = kitstate.load(kit)
    cds = copy.deepcopy(state["cds"])
    cds["sequence"] = REFERENCE[:33] + "GCC" + REFERENCE[36:]           # codon 12 ACC (Thr) -> GCC (Ala)
    edit_state(kit, cds=cds)
    before = (kit / kitstate.STATE_FILE).read_text(encoding="utf-8")
    assert run(kit) == 3
    assert "does not translate" in caplog.text
    assert (kit / kitstate.STATE_FILE).read_text(encoding="utf-8") == before
    assert not (kit / "student" / "sequence.fasta").exists()


def test_missing_cds_block_names_the_script(kit: Path, caplog: pytest.LogCaptureFixture) -> None:
    state = kitstate.load(kit)
    del state["cds"]
    kitstate.save(kit, state)
    assert run(kit) == 2
    assert "scripts/05_fetch_cds.py" in caplog.text


def test_existing_block_is_kept_without_force(kit: Path) -> None:
    assert run(kit) == 0
    assert run(kit, "--pick", "3") == 0
    assert block(kit)["candidate_rank"] == 2
    assert run(kit, "--pick", "3", "--force") == 0
    assert block(kit)["candidate_rank"] == 3
