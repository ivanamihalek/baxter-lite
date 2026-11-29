"""Tests for step 7: `scripts/07_teacher_notes.py`.

Everything runs offline on the fixture kit `tests/fixtures/kit_complete/` (a synthetic entry 9TST): the step-6
fixture `kit_ready` with the `snv` block step 6 writes for it, completed by hand with a `candidate` and a `ligand`
block. The author numbering is UniProt + 10: the chosen candidate G14R (author numbering) is p.Gly4Arg, made by
c.10G>A in codon 4; the top candidate W13K is discarded because it needs two base changes. The ligand is FXL A:101,
with a glycerol rejected as a cryoprotectant. The CDS comes from strain FX1, the structure from strain FX2.
"""

import copy
import importlib.util
import json
import re
import shutil
from pathlib import Path
from types import ModuleType
from typing import Any, Dict

import pytest

from baxterlite import kitstate

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "07_teacher_notes.py"
KIT = REPO / "tests" / "fixtures" / "kit_complete"
HEADINGS = ("## Summary", "## How this kit was made", "## Answer key", "## Pitfalls and grading hints")
TASKS = ("### Task 1 — Gene and species", "### Task 2 — Role of the gene product",
         "### Task 3 — The difference and the protein change", "### Task 4 — Structure, image and interpretation")
CAVEAT = "It is a structural heuristic, not an experimentally validated variant"
LITERATURE = "This substitution is on record rather than invented"
STRAIN_MISMATCH = "**Strain mismatch.**"


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("teacher_notes", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tn = load_script()


@pytest.fixture
def kit(tmp_path: Path) -> Path:
    target = tmp_path / "9TST"
    shutil.copytree(KIT, target)
    return target


def run(kit: Path, *extra: str) -> int:
    return tn.main([str(kit), *extra])


def notes(kit: Path) -> str:
    return (kit / "teacher" / "teacher_notes.md").read_text(encoding="utf-8")


def section(text: str, heading: str) -> str:
    """The text of one `## ` section, up to the next `## ` heading."""
    start = text.index(heading)
    following = text.find("\n## ", start + len(heading))
    return text[start:] if following < 0 else text[start:following]


def edit_state(kit: Path, **blocks: Dict[str, Any]) -> None:
    path = kit / kitstate.STATE_FILE
    state = json.loads(path.read_text(encoding="utf-8"))
    state.update(blocks)
    path.write_text(json.dumps(state, indent=2), encoding="utf-8")


def make_literature(kit: Path) -> None:
    mutation = copy.deepcopy(kitstate.load(kit)["mutation"])
    literature = {"accession": "https://www.rcsb.org/structure/9TSU", "origin": "known_vpr.yaml: G14R",
                  "mutation": "G14R", "note": "", "reference": "PMID 00000000", "entry_is_mutant": False}
    mutation["ranked"][1]["literature"] = literature
    mutation["known_mutation"] = {**literature, "residue": mutation["ranked"][1]["residue"], "at_interface": True}
    edit_state(kit, mutation=mutation)


# ---------------------------------------------------------------------------------------------------------------
# The notes
# ---------------------------------------------------------------------------------------------------------------

def test_notes_carry_the_key_facts(kit: Path) -> None:
    assert run(kit) == 0
    text = notes(kit)
    for fact in ("9TST", "Fixturella testensis", "fixA", "FXL", "c.10G>A", "p.Gly4Arg", "p.Gly14Arg"):
        assert fact in text, fact


def test_every_required_section_is_present(kit: Path) -> None:
    assert run(kit) == 0
    text = notes(kit)
    for heading in (*HEADINGS, *TASKS, "## Caveat"):
        assert re.search(rf"^{re.escape(heading)}$", text, re.MULTILINE), heading


def test_answer_key_follows_the_task_order(kit: Path) -> None:
    assert run(kit) == 0
    key = section(notes(kit), "## Answer key")
    positions = [key.index(task) for task in TASKS]
    assert positions == sorted(positions)
    task1, task2, task3, task4 = (key[start:end] for start, end in zip(positions, [*positions[1:], len(key)]))
    assert "*fixA*" in task1 and "Fixturella testensis" in task1
    assert "Fixturin" in task2
    assert "**10**" in task3 and "`c.10G>A`" in task3 and "`p.Gly4Arg`" in task3 and "`p.Gly14Arg`" in task3
    assert "fixturol" in task4 and "Gly14" in task4 and "hydrogen bond" in task4
    assert "pushing the ligand aside" in task4                       # the step-3 rationale, verbatim


def test_invented_mutation_gets_the_caveat(kit: Path) -> None:
    assert run(kit) == 0
    text = notes(kit)
    assert CAVEAT in section(text, "## Caveat")
    assert LITERATURE not in text and "## Literature record" not in text


def test_literature_mutation_gets_the_citation_and_no_caveat(kit: Path) -> None:
    make_literature(kit)
    assert run(kit) == 0
    text = notes(kit)
    record = section(text, "## Literature record")
    assert LITERATURE in record and "known_vpr.yaml: G14R" in record and "PMID 00000000" in record
    assert CAVEAT not in text and "## Caveat" not in text
    assert "| origin of the mutation | literature |" in text


def test_rejected_ligand_and_discarded_candidate_are_explained(kit: Path) -> None:
    assert run(kit) == 0
    made = section(notes(kit), "## How this kit was made")
    assert re.search(r"\| GOL \| A:102 \| GLYCEROL \| buffer, salt or cryoprotectant component; 6 heavy atoms \|", made)
    assert re.search(r"\| W13K \|.*discarded: needs 2 nucleotide changes \(TGG Trp -> Lys\)", made)
    assert "rank 1, W13K: needs 2 nucleotide changes" in made


def test_strain_mismatch_is_a_pitfall(kit: Path) -> None:
    assert run(kit) == 0
    pitfalls = section(notes(kit), "## Pitfalls and grading hints")
    assert STRAIN_MISMATCH in pitfalls and "FX1" in pitfalls and "FX2" in pitfalls


def test_matching_strains_are_not_a_pitfall(kit: Path) -> None:
    cds = copy.deepcopy(kitstate.load(kit)["cds"])
    cds.update({"strain_matches_structure": True, "structure_strain": "FX1", "notes": []})
    edit_state(kit, cds=cds)
    assert run(kit) == 0
    pitfalls = section(notes(kit), "## Pitfalls and grading hints")
    assert STRAIN_MISMATCH not in pitfalls and "FX2" not in pitfalls


def test_numbering_offset_and_codon_pitfalls(kit: Path) -> None:
    assert run(kit) == 0
    pitfalls = section(notes(kit), "## Pitfalls and grading hints")
    assert "Gly14 in the PDB entry, Gly4 in UniProt" in pitfalls
    assert "nucleotide 10" in pitfalls and "codon number (4)" in pitfalls


def test_no_template_syntax_none_or_nan_reaches_the_page(kit: Path) -> None:
    assert run(kit) == 0
    for name in ("teacher_notes.md", "show_mutation.pml", "show_mutation.cxc"):
        text = (kit / "teacher" / name).read_text(encoding="utf-8")
        assert "{{" not in text and "{%" not in text and "{#" not in text, name
        assert not re.search(r"\bNone\b|\bnan\b", text), name


def test_candidate_block_is_optional(kit: Path) -> None:
    state = kitstate.load(kit)
    del state["candidate"]
    kitstate.save(kit, state)
    assert run(kit) == 0
    assert "has no `candidate` block" in notes(kit)


# ---------------------------------------------------------------------------------------------------------------
# The visualisation scripts
# ---------------------------------------------------------------------------------------------------------------

def test_pymol_script_uses_author_numbering(kit: Path) -> None:
    assert run(kit) == 0
    pml = (kit / "teacher" / "show_mutation.pml").read_text(encoding="utf-8")
    assert "fetch 9TST" in pml
    assert "select mutated, kit and chain A and resi 14 and polymer.protein" in pml
    assert "select ligand, kit and chain A and resi 101 and resn FXL" in pml
    assert "resi 4 " not in pml and '"Gly14Arg"' in pml
    assert "distance polar_contacts, mutated, ligand, mode=2" in pml


def test_chimerax_script_uses_author_numbering(kit: Path) -> None:
    assert run(kit) == 0
    cxc = (kit / "teacher" / "show_mutation.cxc").read_text(encoding="utf-8")
    assert "open 9TST" in cxc
    assert "name mut #1/A:14 & protein" in cxc and "name lig #1/A:101 & :FXL" in cxc
    assert "hbonds mut restrict lig" in cxc and '"Gly14Arg"' in cxc


def test_author_number_is_read_off_the_numbering_map() -> None:
    mapping = [{"label_seq_id": [1, 68], "author": ["15", "82"], "uniprot": [15, 82]},
               {"label_seq_id": [69, 69], "author": ["82A", "82A"], "uniprot": [83, 83]},
               {"label_seq_id": [70, 86], "author": ["83", "99"], "uniprot": [84, 100]}]
    assert tn.author_number(mapping, 15) == "15"
    assert tn.author_number(mapping, 83) == "82A"
    assert tn.author_number(mapping, 90) == "89"
    assert tn.author_number(mapping, 5) is None


def test_author_number_skips_runs_not_in_uniprot() -> None:
    mapping = [{"label_seq_id": [1, 14], "author": ["-13", "0"], "uniprot": None},
               {"label_seq_id": [15, 264], "author": ["1", "250"], "uniprot": [25, 274]}]
    assert tn.author_number(mapping, 25) == "1"
    assert tn.author_number(mapping, 3) is None


def test_numbering_map_disagreeing_with_the_snv_block_is_refused(kit: Path, caplog: pytest.LogCaptureFixture
                                                                 ) -> None:
    protein = copy.deepcopy(kitstate.load(kit)["protein"])
    protein["mapping"][0]["author"] = ["21", "39"]
    edit_state(kit, protein=protein)
    assert run(kit) == 3
    assert "the numbering map gives author residue 24" in caplog.text
    assert not (kit / "teacher" / "teacher_notes.md").exists()


# ---------------------------------------------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("block, script", tn.REQUIRED_BLOCKS)
def test_missing_block_names_block_and_script(kit: Path, block: str, script: str,
                                              caplog: pytest.LogCaptureFixture) -> None:
    state = kitstate.load(kit)
    del state[block]
    kitstate.save(kit, state)
    assert run(kit) == 2
    assert f"no '{block}' block" in caplog.text and script in caplog.text
    assert "Traceback" not in caplog.text
    assert not (kit / "teacher" / "teacher_notes.md").exists()


def test_render_without_pymol_or_chimerax_succeeds(kit: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                   caplog: pytest.LogCaptureFixture) -> None:
    empty = tmp_path / "empty_bin"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    assert run(kit, "--render") == 0
    assert "neither PyMOL nor ChimeraX produced an image" in caplog.text
    assert (kit / "teacher" / "show_mutation.pml").exists() and (kit / "teacher" / "show_mutation.cxc").exists()
    assert not (kit / "teacher" / "show_mutation.png").exists()


def test_provenance_is_the_only_change_to_kit_json(kit: Path) -> None:
    before = kitstate.load(kit)
    assert run(kit) == 0
    after = kitstate.load(kit)
    assert after["provenance"][:-1] == before["provenance"]
    assert after["provenance"][-1]["script"] == "scripts/07_teacher_notes.py"
    assert {key: value for key, value in after.items() if key != "provenance"} == \
        {key: value for key, value in before.items() if key != "provenance"}


def test_existing_notes_are_kept_without_force(kit: Path) -> None:
    assert run(kit) == 0
    path = kit / "teacher" / "teacher_notes.md"
    path.write_text("edited by hand\n", encoding="utf-8")
    assert run(kit) == 0
    assert path.read_text(encoding="utf-8") == "edited by hand\n"
    assert run(kit, "--force") == 0
    assert "## Answer key" in path.read_text(encoding="utf-8")


def test_output_and_template_options(kit: Path, tmp_path: Path) -> None:
    template = tmp_path / "short.md.j2"
    template.write_text("{{ kit_id }} {{ snv.c_notation }} {{ site.label }}\n", encoding="utf-8")
    output = tmp_path / "out" / "notes.md"
    assert run(kit, "--template", str(template), "-o", str(output)) == 0
    assert output.read_text(encoding="utf-8") == "9TST c.10G>A Gly14Arg\n"
    assert not (kit / "teacher" / "teacher_notes.md").exists()


def test_template_using_an_unknown_value_fails_cleanly(kit: Path, tmp_path: Path,
                                                       caplog: pytest.LogCaptureFixture) -> None:
    template = tmp_path / "broken.md.j2"
    template.write_text("{{ no_such_value }}\n", encoding="utf-8")
    assert run(kit, "--template", str(template)) == 1
    assert "no_such_value" in caplog.text
