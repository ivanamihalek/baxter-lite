"""Tests for step 5: `scripts/05_fetch_cds.py`.

Everything except the `network` test runs offline on the fixture kit `tests/fixtures/kit_protein/` (a synthetic
entry 9TST with a hand-written `protein` block for E. coli CsrA, UniProt P69913, 61 aa), the CDS
`tests/fixtures/reference_cds.fasta` that translates into it exactly, and the stored ENA browser API response
`tests/fixtures/ena_cds_response.txt` for its CDS AAC75738.1. For the ENA path the tests put that response and a
minimal UniProt cross-reference record into a temporary cache directory, and make every real request fail.
"""

import importlib.util
import json
import shutil
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List, Optional

import pytest
import requests
from Bio import SeqIO

from baxterlite import kitstate
from baxterlite.log import get_logger

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "05_fetch_cds.py"
FIXTURES = REPO / "tests" / "fixtures"
KIT = FIXTURES / "kit_protein"
CDS_FASTA = FIXTURES / "reference_cds.fasta"
ENA_RESPONSE = FIXTURES / "ena_cds_response.txt"
ACCESSION = "P69913"
PROTEIN_ID = "AAC75738.1"
UNIPROT = "MLILTRRVGETLMIGDEVTVTVLGVKGNQVRIGVNAPKEVSVHREEIYQRIQAEKSQQSSY"


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("fetch_cds", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


fc = load_script()
log = get_logger("test_05_fetch_cds", False)


def reference_cds() -> str:
    return str(SeqIO.read(CDS_FASTA, "fasta").seq)


def replace_codon(sequence: str, number: int, codon: str) -> str:
    start = 3 * (number - 1)
    return sequence[:start] + codon + sequence[start + 3:]


def write_cds(path: Path, sequence: str, header: str = "test_cds") -> Path:
    path.write_text(f">{header}\n{sequence}\n", encoding="utf-8")
    return path


@pytest.fixture
def kit(tmp_path: Path) -> Path:
    target = tmp_path / "9TST"
    shutil.copytree(KIT, target)
    return target


@pytest.fixture
def offline(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make every HTTP request fail and NCBI_EMAIL unset, so that nothing reaches the network."""
    def refuse(*args: Any, **kwargs: Any) -> None:
        raise requests.ConnectionError("network disabled in tests")
    monkeypatch.setattr(fc.requests, "get", refuse)
    monkeypatch.delenv("NCBI_EMAIL", raising=False)


def make_cache(root: Path, references: Optional[List[Dict[str, Any]]] = None) -> Path:
    """A cache directory holding the UniProt cross-references of P69913 and the stored ENA response."""
    cache = fc.ResponseCache(root, namespace=fc.CACHE_NAMESPACE)
    if references is None:
        properties = [{"key": "ProteinId", "value": PROTEIN_ID}, {"key": "Status", "value": "-"},
                      {"key": "MoleculeType", "value": "Genomic_DNA"}]
        references = [{"database": "EMBL", "id": "U00096", "properties": properties}]
    body = {"primaryAccession": ACCESSION, "uniProtKBCrossReferences": references}
    cache.put("uniprot_xrefs", ACCESSION, {"url": "fixture", "params": {}, "text": json.dumps(body)})
    ena_text = ENA_RESPONSE.read_text(encoding="utf-8")
    cache.put("ena", PROTEIN_ID, {"url": "fixture", "params": {}, "text": ena_text})
    return root


def run(kit: Path, *extra: str) -> int:
    return fc.main([str(kit), *extra])


def check(sequence: str, table: int = 11) -> Any:
    return fc.validate_cds(sequence, UNIPROT, table, ACCESSION)


# ---------------------------------------------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------------------------------------------

def test_matching_cds_passes_and_is_recorded(kit: Path, tmp_path: Path, offline: None) -> None:
    assert run(kit, "--cds", str(CDS_FASTA), "--cache-dir", str(tmp_path / "cache")) == 0
    block = kitstate.load(kit)["cds"]
    result = block["translation_check"]
    assert result["passed"] is True
    assert result["translation_identical"] is True
    assert result["codon_offset"] == 0
    assert result["start_codon"] == "ATG" and result["stop_codon"] == "TAA"
    assert block["sequence"] == reference_cds()
    assert block["length_nt"] == 186
    assert block["codon_table"] == 11
    assert block["database"] == fc.MANUAL


def test_length_not_divisible_by_three_names_the_length() -> None:
    sequence = reference_cds()[:-1]
    with pytest.raises(fc.CdsError, match=r"185 nt is not divisible by three"):
        check(sequence)


def test_internal_stop_names_the_codon() -> None:
    sequence = replace_codon(reference_cds(), 10, "TAA")
    with pytest.raises(fc.CdsError, match=r"TAA at codon 10 \(nt 28-30\)"):
        check(sequence)


def test_three_mismatches_name_the_first() -> None:
    sequence = replace_codon(reference_cds(), 5, "GCT")       # T5A
    sequence = replace_codon(sequence, 20, "GCC")             # V20A
    sequence = replace_codon(sequence, 40, "GCG")             # V40A
    with pytest.raises(fc.CdsError) as caught:
        check(sequence)
    message = str(caught.value)
    assert "at 3 of the compared positions" in message
    assert "5 T->A (codon GCT)" in message
    assert message.index("5 T->A") < message.index("20 V->A") < message.index("40 V->A")


def test_extra_leading_methionine_is_tolerated_with_a_note(kit: Path, tmp_path: Path, offline: None) -> None:
    cds = write_cds(tmp_path / "extra_met.fasta", "ATG" + reference_cds())
    assert run(kit, "--cds", str(cds), "--cache-dir", str(tmp_path / "cache")) == 0
    result = kitstate.load(kit)["cds"]["translation_check"]
    assert result["passed"] is True
    assert result["translation_identical"] is False
    assert result["codon_offset"] == 1
    assert any("leading Met" in note for note in result["tolerances"])


def test_missing_leading_methionine_is_tolerated() -> None:
    result = fc.validate_cds(reference_cds(), "M" + UNIPROT, 11, ACCESSION)
    assert result.codon_offset == -1
    assert any("leading Met" in note for note in result.notes)


def test_documented_alternative_start_is_trimmed_undocumented_fails() -> None:
    longer = "GTGAAACGC" + reference_cds()                    # three codons upstream of the UniProt Met1
    trimmed = fc.validate_cds(longer, UNIPROT, 11, ACCESSION, alt_init_documented=True)
    assert trimmed.sequence == reference_cds()
    assert trimmed.translation_identical is True
    assert any("alternative translation start" in note for note in trimmed.notes)
    with pytest.raises(fc.CdsError, match=r"3 codons upstream"):
        fc.validate_cds(longer, UNIPROT, 11, ACCESSION)


def test_table_11_start_codon_and_table_1_rejects_it(kit: Path, tmp_path: Path, offline: None) -> None:
    # Tables 1 and 11 assign the same amino acids; they differ in start codons. GTG starts under 11 only.
    gtg = replace_codon(reference_cds(), 1, "GTG")
    result = check(gtg, table=11)
    assert result.translation.startswith("M")
    assert any("GTG" in note for note in result.notes)
    with pytest.raises(fc.CdsError, match=r"starts with GTG, not a start codon of table 1"):
        check(gtg, table=1)
    cds = write_cds(tmp_path / "gtg.fasta", gtg)
    cache = str(tmp_path / "cache")
    assert run(kit, "--cds", str(cds), "--table", "1", "--cache-dir", cache) == 1
    assert "cds" not in kitstate.load(kit)
    assert run(kit, "--cds", str(cds), "--cache-dir", cache) == 0
    assert kitstate.load(kit)["cds"]["translation_check"]["start_codon"] == "GTG"


# ---------------------------------------------------------------------------------------------------------------
# ENA path and strain
# ---------------------------------------------------------------------------------------------------------------

def test_parse_stored_ena_response() -> None:
    candidate = fc.parse_ena_record(ENA_RESPONSE.read_text(encoding="utf-8"))
    assert candidate.protein_id == PROTEIN_ID
    assert candidate.nucleotide_accession == "U00096.3"
    assert candidate.location == "complement(U00096.3:2818961..2819146)"
    assert candidate.organism == "Escherichia coli str. K-12 substr. MG1655"
    assert candidate.strain == "K-12 substr. MG1655"
    assert candidate.taxon_id == 511145
    assert candidate.gene == "csrA"
    assert candidate.record_transl_table == 11
    assert candidate.partial is False
    assert candidate.sequence == reference_cds()


def test_ena_path_offline_from_cache(kit: Path, tmp_path: Path, offline: None) -> None:
    cache = make_cache(tmp_path / "cache")
    assert run(kit, "--cache-dir", str(cache)) == 0
    block = kitstate.load(kit)["cds"]
    assert block["database"] == fc.ENA
    assert block["resolution"] == fc.VIA_UNIPROT
    assert block["source"] == f"{fc.ENA_VIEW}/{PROTEIN_ID}"
    assert block["accessions"]["nucleotide"] == "U00096.3"
    assert block["translation_check"]["translation_identical"] is True
    assert block["strain_matches_structure"] is True
    assert block["structure_strain"] == "K-12"


def test_flagged_cross_references_are_not_fetched(tmp_path: Path, offline: None) -> None:
    flagged = [{"key": "ProteinId", "value": "XYZ00001.1"}, {"key": "Status", "value": "ALT_FRAME"}]
    plain = [{"key": "ProteinId", "value": PROTEIN_ID}, {"key": "Status", "value": "-"}]
    references = [{"database": "EMBL", "id": "X00001", "properties": flagged},
                  {"database": "EMBL", "id": "U00096", "properties": plain}]
    cache = fc.ResponseCache(make_cache(tmp_path / "cache", references), namespace=fc.CACHE_NAMESPACE)
    found = fc.uniprot_cross_references(ACCESSION, cache, log)
    assert [item.protein_id for item in found] == [PROTEIN_ID, "XYZ00001.1"]
    assert [item.usable for item in found] == [True, False]


def test_strain_mismatch_is_recorded(kit: Path, tmp_path: Path, offline: None) -> None:
    state = kitstate.load(kit)
    state["protein"]["structure_source"]["strain"] = "O157:H7"
    kitstate.save(kit, state)
    cache = make_cache(tmp_path / "cache")
    assert run(kit, "--cache-dir", str(cache)) == 0
    block = kitstate.load(kit)["cds"]
    assert block["strain_matches_structure"] is False
    assert block["strain"] == "K-12 substr. MG1655"
    assert block["structure_strain"] == "O157:H7"
    assert any("strain mismatch" in note for note in block["notes"])


def test_strains_match() -> None:
    assert fc.strains_match("K12", "K-12 substr. MG1655") is True
    assert fc.strains_match("ATCC 25618 / H37Rv", "H37Rv") is True
    assert fc.strains_match("O157:H7", "K-12") is False
    assert fc.strains_match(None, "K-12") is None


def test_written_fasta(kit: Path, tmp_path: Path, offline: None) -> None:
    cache = make_cache(tmp_path / "cache")
    assert run(kit, "--cache-dir", str(cache)) == 0
    block = kitstate.load(kit)["cds"]
    record = SeqIO.read(kit / fc.CDS_FASTA, "fasta")
    assert str(record.seq) == block["sequence"]
    assert record.id == PROTEIN_ID
    for expected in ("csrA", "Escherichia coli", "K-12 substr. MG1655", "U00096.3", "186 nt", "table 11",
                     f"UniProt {ACCESSION}", "identical", "kit 9TST"):
        assert expected in record.description


# ---------------------------------------------------------------------------------------------------------------
# NCBI path and errors
# ---------------------------------------------------------------------------------------------------------------

def test_missing_ncbi_email_is_a_configuration_error(kit: Path, tmp_path: Path, offline: None) -> None:
    with pytest.raises(fc.ConfigurationError, match="NCBI_EMAIL"):
        fc.ncbi_email()
    cache = make_cache(tmp_path / "cache", references=[])     # no EMBL cross-reference: falls through to NCBI
    assert run(kit, "--cache-dir", str(cache)) == 5
    assert "cds" not in kitstate.load(kit)


def test_ipg_rows_prefer_the_structure_strain() -> None:
    report = ("Id\tSource\tNucleotide Accession\tStart\tStop\tStrand\tProtein\tProtein Name\tOrganism\tStrain\t"
              "Assembly\n"
              "1\tSwiss-Prot\tN/A\t\t\t\tP69913.1\tCsrA\tEscherichia coli\t\t\n"
              "1\tRefSeq\tNC_002695.2\t100\t285\t-\tWP_000906486.1\tCsrA\tEscherichia coli O157:H7 str. Sakai\t"
              "Sakai\t\n"
              "1\tINSDC\tU00096.3\t2818961\t2819146\t-\tAAC75738.1\tCsrA\tEscherichia coli str. K-12 substr. "
              "MG1655\tK-12\t\n")
    rows = fc.parse_ipg_report(report)
    assert [row.protein for row in rows] == ["WP_000906486.1", PROTEIN_ID]
    ranked = fc.rank_ipg_rows(rows, "K12", "Escherichia coli", [])
    assert ranked[0].protein == PROTEIN_ID
    assert fc.rank_ipg_rows(rows, "K12", "Escherichia coli", [PROTEIN_ID])[0].protein == "WP_000906486.1"


def test_missing_protein_block_fails_loudly(tmp_path: Path) -> None:
    target = tmp_path / "9TST"
    shutil.copytree(KIT, target)
    state = kitstate.load(target)
    del state["protein"]
    kitstate.save(target, state)
    assert run(target) == 2


def test_existing_block_needs_force(kit: Path, tmp_path: Path, offline: None) -> None:
    cache = str(tmp_path / "cache")
    assert run(kit, "--cds", str(CDS_FASTA), "--cache-dir", cache) == 0
    records = len(kitstate.load(kit)["provenance"])
    assert run(kit, "--cds", str(CDS_FASTA), "--cache-dir", cache) == 0
    assert len(kitstate.load(kit)["provenance"]) == records
    assert run(kit, "--cds", str(CDS_FASTA), "--cache-dir", cache, "--force") == 0
    assert len(kitstate.load(kit)["provenance"]) == records + 1


@pytest.mark.network
def test_real_uniprot_accession_resolves_through_ena(kit: Path, tmp_path: Path) -> None:
    assert run(kit, "--cache-dir", str(tmp_path / "cache")) == 0
    block = kitstate.load(kit)["cds"]
    assert block["database"] == fc.ENA
    assert block["translation_check"]["passed"] is True
    assert fc.translate(block["sequence"], 11) == UNIPROT
