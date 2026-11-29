"""Tests for step 4: `scripts/04_protein_sequence.py`.

Everything except the `network` test runs offline on the fixture kit `tests/fixtures/kit_mutation/` (a synthetic
entry 9TST with a hand-written `mutation` block) and the stored UniProt record `tests/fixtures/uniprot_P00000.fasta`,
which the tests put into a temporary cache directory. Both are written by `tests/fixtures/make_kit_mutation.py`.

The fixture construct is a His-tagged UniProt 24-150 whose author numbering is UniProt + 2 up to author 100, with
insertions 100A and 100B (UniProt 99 and 100), and equal to UniProt from author 101 on. UniProt Ser70 (author 72)
is an engineered Ala, UniProt 120-127 an unresolved loop.
"""

import importlib.util
import json
import shutil
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List, Optional, Tuple

import pytest
import requests
from Bio import SeqIO

from baxterlite import kitstate
from baxterlite.log import get_logger

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "04_protein_sequence.py"
FIXTURES = REPO / "tests" / "fixtures"
KIT = FIXTURES / "kit_mutation"
UNIPROT_FASTA = FIXTURES / "uniprot_P00000.fasta"
ACCESSION = "P00000"

FIRST_OBSERVED = (26, None)     # author number of the first residue with coordinates: UniProt 24
AFTER_LOOP = (128, None)        # first residue after the unresolved loop UniProt 120-127


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("protein_sequence", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ps = load_script()
log = get_logger("test_04_protein_sequence", False)


def write_cache(cache: Path, accession: str, text: str) -> None:
    path = cache / "uniprot" / "fasta" / f"{accession}.fasta"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def mutate_fasta(text: str, position: int, letter: str) -> str:
    header, *lines = text.strip().split("\n")
    sequence = list("".join(lines))
    sequence[position - 1] = letter
    return f"{header}\n{''.join(sequence)}\n"


@pytest.fixture()
def kit_dir(tmp_path: Path) -> Path:
    target = tmp_path / "9TST"
    shutil.copytree(KIT, target)
    return target


@pytest.fixture()
def cache(tmp_path: Path) -> Path:
    root = tmp_path / "cache"
    write_cache(root, ACCESSION, UNIPROT_FASTA.read_text(encoding="utf-8"))
    return root


def run(kit_dir: Path, cache: Path, *extra: str) -> int:
    return ps.main([str(kit_dir), "--cache-dir", str(cache), *extra])


@pytest.fixture(scope="module")
def entity() -> Any:
    return ps.read_entity(KIT / "work" / "9TST.cif", "A")


@pytest.fixture(scope="module")
def uniprot() -> Any:
    return ps.parse_uniprot_fasta(UNIPROT_FASTA.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def result(entity: Any, uniprot: Any) -> Any:
    state = kitstate.load(KIT)
    return ps.build(state, entity, uniprot, "mmCIF _struct_ref", ACCESSION, ps.DEFAULT_MIN_IDENTITY,
                    "work/9TST.cif", log)


def expand(mapping: List[Dict[str, Any]], entity: Any) -> Dict[Tuple[int, Optional[str]], Optional[int]]:
    """(author number, insertion code) -> UniProt position, read back from the block's mapping segments."""
    by_label = {residue.label_seq_id: residue for residue in entity.residues}
    found: Dict[Tuple[int, Optional[str]], Optional[int]] = {}
    for segment in mapping:
        first, last = segment["label_seq_id"]
        for offset, label in enumerate(range(first, last + 1)):
            residue = by_label[label]
            uniprot = None if segment["uniprot"] is None else segment["uniprot"][0] + offset
            found[(residue.auth_seq_id, residue.auth_ins_code)] = uniprot
    return found


@pytest.fixture(scope="module")
def author_map(result: Any, entity: Any) -> Dict[Tuple[int, Optional[str]], Optional[int]]:
    return expand(result.block["mapping"], entity)


# ---------------------------------------------------------------------------------------------------------------
# Reading the structure
# ---------------------------------------------------------------------------------------------------------------

def test_seqres_and_author_numbering_come_from_poly_seq_scheme(entity: Any) -> None:
    assert len(entity.residues) == 147
    assert entity.sequence.startswith("MGSSHHHHHH")
    assert entity.residues[0].auth_seq_id == 6 and not entity.residues[0].observed
    insertion = [residue for residue in entity.residues if residue.auth_ins_code]
    assert [(residue.label_seq_id, residue.author) for residue in insertion] == [(96, "100A"), (97, "100B")]
    assert entity.accessions == [(ACCESSION, "TEST_ECOLI")]
    assert entity.source_organism["taxon_id"] == 562


def test_modified_residue_takes_its_parent_letter(entity: Any) -> None:
    selenomethionine = next(residue for residue in entity.residues if residue.mon_id == "MSE")
    assert selenomethionine.letter == "M"


def test_uniprot_fasta_header_is_parsed(uniprot: Any) -> None:
    assert uniprot.accession == ACCESSION and uniprot.entry_name == "TEST_ECOLI" and uniprot.reviewed
    assert uniprot.organism == "Escherichia coli (strain K12)" and uniprot.taxon_id == 83333
    assert uniprot.gene_names == ["tstA"] and uniprot.sequence_version == 1
    assert uniprot.protein_name == "Synthetic test protein"
    assert len(uniprot.sequence) == 160


# ---------------------------------------------------------------------------------------------------------------
# The mapping
# ---------------------------------------------------------------------------------------------------------------

def test_first_observed_residue_maps_to_uniprot_24_and_the_offset_is_uniform(entity: Any, author_map: Dict) -> None:
    first = next(residue for residue in entity.residues if residue.observed)
    assert (first.auth_seq_id, first.auth_ins_code) == FIRST_OBSERVED
    assert author_map[FIRST_OBSERVED] == 24
    offsets = {author_map[(number, None)] - number for number in range(26, 101)}
    assert offsets == {-2}


def test_tag_has_no_uniprot_position(entity: Any, author_map: Dict) -> None:
    tag = [residue for residue in entity.residues if residue.label_seq_id <= 20]
    assert all(author_map[(residue.auth_seq_id, None)] is None for residue in tag)


def test_unresolved_loop_does_not_shift_the_numbering(author_map: Dict) -> None:
    assert author_map[(119, None)] == 119
    assert author_map[(123, None)] == 123          # inside the loop: no coordinates, but a SEQRES position
    assert author_map[AFTER_LOOP] == 128
    assert author_map[(130, None)] == 130


def test_insertion_codes_do_not_make_the_mapping_drift(author_map: Dict) -> None:
    assert author_map[(100, None)] == 98
    assert author_map[(100, "A")] == 99
    assert author_map[(100, "B")] == 100
    assert author_map[(101, None)] == 101
    assert author_map[(150, None)] == 150


def test_mapping_segments_break_at_insertion_codes(result: Any) -> None:
    segments = [(segment["author"][0], segment["author"][1], segment["uniprot"])
                for segment in result.block["mapping"]]
    assert segments == [("6", "25", None), ("26", "100", [24, 98]), ("100A", "100A", [99, 99]),
                        ("100B", "100B", [100, 100]), ("101", "150", [101, 150])]


def test_alignment_statistics(result: Any) -> None:
    statistics = result.block["alignment"]
    assert statistics["aligned_columns"] == 127 and statistics["identical"] == 126
    assert statistics["identity"] == pytest.approx(126 / 127, abs=1e-4)
    assert statistics["internal_gaps"] == 0
    assert statistics["uniprot_coverage"] == pytest.approx(127 / 160, abs=1e-4)
    assert result.block["crosscheck"] == []


def test_unannotated_tag_is_kept_off_uniprot_by_the_struct_ref_seq_range(entity: Any, uniprot: Any) -> None:
    stripped = ps.Entity(**{**entity.__dict__, "seq_dif": [dif for dif in entity.seq_dif
                                                          if "tag" not in dif.details]})
    alignment = ps.align(stripped.sequence, uniprot.sequence, stripped.tag_indices(ACCESSION))
    mapping = alignment.seqres_to_uniprot()
    assert min(mapping) == 20 and mapping[20] == 24


def test_terminal_trim_drops_a_tag_paired_with_a_signal_peptide() -> None:
    columns = [(0, 0), (1, 1), (2, 2), (3, 3), (4, 4), (5, 5)]
    trimmed, counts = ps.trim_terminals(columns, "WWAKLM", "CCAKLM", ps.make_aligner().substitution_matrix)
    assert [column for column in trimmed if None not in column] == [(2, 2), (3, 3), (4, 4), (5, 5)]
    assert counts["n_terminal"] == 2


# ---------------------------------------------------------------------------------------------------------------
# Conflicts
# ---------------------------------------------------------------------------------------------------------------

def conflicts_of(result: Any, kind: str) -> List[Dict[str, Any]]:
    return [conflict for conflict in result.block["conflicts"] if conflict["class"] == kind]


def test_engineered_mutation_is_classified_and_does_not_abort(result: Any, kit_dir: Path, cache: Path) -> None:
    engineered = conflicts_of(result, ps.ENGINEERED)
    assert len(engineered) == 1
    record = engineered[0]
    assert record["annotated"] and record["details"] == "engineered mutation"
    assert record["author"] == ["72", "72"] and record["uniprot"] == [70, 70]
    assert record["structure_residues"] == "A" and record["uniprot_residues"] == "S"
    assert run(kit_dir, cache) == 0


def test_other_conflict_classes(result: Any) -> None:
    tag = conflicts_of(result, ps.TAG)
    assert len(tag) == 1 and tag[0]["label_seq_id"] == [1, 20] and tag[0]["annotated"]
    assert tag[0]["position"] == ps.N_TERMINAL
    unresolved = {tuple(conflict["author"]): conflict["position"] for conflict in conflicts_of(result, ps.UNRESOLVED)}
    assert unresolved == {("6", "25"): ps.N_TERMINAL, ("120", "127"): ps.INTERNAL, ("148", "150"): ps.C_TERMINAL}
    loop = next(conflict for conflict in conflicts_of(result, ps.UNRESOLVED) if conflict["position"] == ps.INTERNAL)
    assert loop["uniprot"] == [120, 127]
    absent = {conflict["position"]: conflict["uniprot"] for conflict in conflicts_of(result, ps.NOT_IN_CONSTRUCT)}
    assert absent == {ps.N_TERMINAL: [1, 23], ps.C_TERMINAL: [151, 160]}
    modified = conflicts_of(result, ps.MODIFIED)
    assert len(modified) == 1 and modified[0]["uniprot"] == [60, 60]
    assert not conflicts_of(result, ps.UNEXPLAINED)


def test_classify_details() -> None:
    assert ps.classify_details("engineered mutation") == ps.ENGINEERED
    assert ps.classify_details("expression tag") == ps.TAG
    assert ps.classify_details("cloning artifact") == ps.ARTEFACT
    assert ps.classify_details("SEE REMARK 999") == ps.VARIANT
    assert ps.classify_details("conflict") == ps.VARIANT
    assert ps.classify_details("something new") == ps.OTHER


# ---------------------------------------------------------------------------------------------------------------
# Candidates and abort conditions
# ---------------------------------------------------------------------------------------------------------------

def test_candidates_in_all_three_numberings(result: Any) -> None:
    found = [(candidate["label"], candidate["auth_seq_id"], candidate["auth_ins_code"], candidate["label_seq_id"],
              candidate["uniprot_position"], candidate["p_notation"]) for candidate in result.block["candidates"]]
    assert found == [("W50R", 50, None, 45, 48, "p.Trp48Arg"), ("H100AD", 100, "A", 96, 99, "p.His99Asp"),
                     ("Y130C", 130, None, 127, 130, "p.Tyr130Cys"), ("S72A", 72, None, 67, 70, "p.Ser70Ala")]
    engineered = result.block["candidates"][3]
    assert engineered["structure_residue"] == "ALA" and engineered["uniprot_residue"] == "SER"
    assert "engineered" in engineered["note"]


@pytest.mark.parametrize("wild, position, replacement, expected", [("S", 130, "G", "p.Ser130Gly"),
                                                                   ("W", 48, "R", "p.Trp48Arg"),
                                                                   ("E", 171, "A", "p.Glu171Ala"),
                                                                   ("Q", 1, "K", "p.Gln1Lys"),
                                                                   ("I", 2041, "M", "p.Ile2041Met")])
def test_p_notation(wild: str, position: int, replacement: str, expected: str) -> None:
    assert ps.hgvs_protein(wild, position, replacement) == expected


def test_identity_disagreement_aborts_naming_both_positions_and_residues(kit_dir: Path, cache: Path,
                                                                         entity: Any) -> None:
    tampered = mutate_fasta(UNIPROT_FASTA.read_text(encoding="utf-8"), 48, "F")
    write_cache(cache, ACCESSION, tampered)
    state = kitstate.load(kit_dir)
    with pytest.raises(ps.MappingError) as raised:
        ps.build(state, entity, ps.parse_uniprot_fasta(tampered), "mmCIF _struct_ref", ACCESSION,
                 ps.DEFAULT_MIN_IDENTITY, "work/9TST.cif", log)
    message = str(raised.value)
    assert "author 50" in message and "UniProt 48" in message
    assert "TRP" in message and "PHE" in message
    assert run(kit_dir, cache) == 1
    assert "protein" not in kitstate.load(kit_dir)


def test_mutation_block_disagreeing_with_seqres_aborts(kit_dir: Path, cache: Path) -> None:
    state = kitstate.load(kit_dir)
    state["mutation"]["ranked"][0]["residue"]["label_seq_id"] = 46
    kitstate.save(kit_dir, state)
    assert run(kit_dir, cache) == 1


def test_low_identity_aborts_with_its_own_message(kit_dir: Path, cache: Path, entity: Any, uniprot: Any) -> None:
    state = kitstate.load(kit_dir)
    with pytest.raises(ps.MappingError, match="below --min-identity"):
        ps.build(state, entity, uniprot, "mmCIF _struct_ref", ACCESSION, 1.0, "work/9TST.cif", log)
    assert run(kit_dir, cache, "--min-identity", "1.0") == 1
    assert "protein" not in kitstate.load(kit_dir)


def test_missing_mutation_block_fails_loudly(tmp_path: Path, cache: Path) -> None:
    target = tmp_path / "1ABC"
    shutil.copytree(FIXTURES / "kit_minimal", target)
    assert run(target, cache) == 2


# ---------------------------------------------------------------------------------------------------------------
# Inactive accessions
# ---------------------------------------------------------------------------------------------------------------

def test_demerged_accession_is_replaced_by_the_best_matching_entry(kit_dir: Path, cache: Path) -> None:
    status = {"entryType": "Inactive", "primaryAccession": "P99999",
              "inactiveReason": {"inactiveReasonType": "DEMERGED", "mergeDemergeTo": ["Q00001", ACCESSION]}}
    path = cache / "uniprot" / "status" / "P99999.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(status), encoding="utf-8")
    text = UNIPROT_FASTA.read_text(encoding="utf-8")
    weaker = mutate_fasta(text.replace(ACCESSION, "Q00001"), 40, "W")
    write_cache(cache, "Q00001", mutate_fasta(weaker, 41, "W"))
    assert run(kit_dir, cache, "--uniprot", "P99999") == 0
    block = kitstate.load(kit_dir)["protein"]
    assert block["accession"] == ACCESSION and block["requested_accession"] == "P99999"
    assert block["accession_source"] == "--uniprot" and "demerged" in block["accession_note"]


# ---------------------------------------------------------------------------------------------------------------
# The kit: block, provenance and FASTA files
# ---------------------------------------------------------------------------------------------------------------

def test_block_provenance_and_fasta_files(kit_dir: Path, cache: Path) -> None:
    assert run(kit_dir, cache) == 0
    state = kitstate.load(kit_dir)
    block = state["protein"]
    assert block["source"] == f"https://www.uniprot.org/uniprotkb/{ACCESSION}/entry"
    assert block["accession"] == ACCESSION and block["entry_name"] == "TEST_ECOLI"
    assert block["organism"] == "Escherichia coli (strain K12)" and block["taxon_id"] == 83333
    assert state["provenance"][-1]["script"] == ps.SCRIPT
    assert "mutation" in state
    uniprot_record = SeqIO.read(kit_dir / ps.UNIPROT_FASTA, "fasta")
    seqres_record = SeqIO.read(kit_dir / ps.SEQRES_FASTA, "fasta")
    assert str(uniprot_record.seq) == block["uniprot_sequence"]
    assert str(seqres_record.seq) == block["seqres_sequence"]
    assert uniprot_record.id == ACCESSION and seqres_record.id == "9TST_A"
    assert "UniProt 24-150" in uniprot_record.description and "identity 99.21%" in seqres_record.description


def test_existing_block_is_kept_without_force(kit_dir: Path, cache: Path) -> None:
    assert run(kit_dir, cache) == 0
    runs = len(kitstate.load(kit_dir)["provenance"])
    assert run(kit_dir, cache) == 0
    assert len(kitstate.load(kit_dir)["provenance"]) == runs
    assert run(kit_dir, cache, "--force") == 0
    assert len(kitstate.load(kit_dir)["provenance"]) == runs + 1


# ---------------------------------------------------------------------------------------------------------------
# Network
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.network
def test_4ev4_maps_ambler_numbering_to_uniprot(tmp_path: Path) -> None:
    """SFC-1 beta-lactamase in Ambler numbering: author Glu166 (engineered Ala) is UniProt Q6JP75 Glu171, as in
    the SIFTS mapping of the entry (label 1-283 -> UniProt 27-309)."""
    kit_dir = tmp_path / "4EV4"
    (kit_dir / "work").mkdir(parents=True)
    response = requests.get("https://files.rcsb.org/download/4EV4.cif.gz", timeout=60)
    response.raise_for_status()
    (kit_dir / "work" / "4EV4.cif.gz").write_bytes(response.content)
    state = kitstate.new_state("4EV4")
    record = {"auth_seq_id": 166, "auth_ins_code": None, "label_seq_id": 145, "name": "ALA"}
    replacement = {"letter": "A", "name": "ALA", "from_letter": "E", "from_name": "GLU", "label": "E166A"}
    ranked = [{"residue": record, "replacement": replacement}]
    state["mutation"] = {"source": "computed", "structure_file": "work/4EV4.cif.gz", "target_chain": "A",
                         "ranked": ranked}
    kitstate.save(kit_dir, state)
    assert ps.main([str(kit_dir), "--cache-dir", str(tmp_path / "cache")]) == 0
    block = kitstate.load(kit_dir)["protein"]
    assert block["accession"] == "Q6JP75"
    assert block["mapping"][0]["author"][0] == "22" and block["mapping"][0]["uniprot"][0] == 27
    candidate = block["candidates"][0]
    assert candidate["uniprot_position"] == 171 and candidate["p_notation"] == "p.Glu171Ala"
    assert block["crosscheck"] == []
