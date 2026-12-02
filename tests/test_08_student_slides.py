"""Tests for step 8: `scripts/08_student_slides.py`.

Everything runs offline on the fixture kit `tests/fixtures/kit_minimal_student/`: the step-0 `kit.json` of kit 1ABC
and a student sequence file `student/sequence.fasta`. The shared decks are built in the default (practice) mode, in
which Task 4 names the PDB id; `exam_decks` are built with `--mode exam`. The leak test merges the step blocks of the
step-7 fixture `kit_complete` (organism Fixturella testensis, gene fixA, protein fixturin, accessions Q9FIX0 and
FIX00001.1, ligand FXL fixturol) into that kit.json, so the names the deck must not contain are on hand in blocks the
step must not read.
"""

import importlib.util
import json
import shutil
from pathlib import Path
from types import ModuleType
from typing import Dict, List, Set

import pytest
import yaml
from pptx import Presentation
from pptx.oxml.ns import qn
from pptx.util import Inches

from baxterlite import kitstate

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "08_student_slides.py"
KIT = REPO / "tests" / "fixtures" / "kit_minimal_student"
COMPLETE = REPO / "tests" / "fixtures" / "kit_complete"
LANGS = ("en", "es", "zh", "ja", "hr")
CROATIAN_LETTERS = "čćžšđ"
# Keys whose text may legitimately be the same as the English source in a given language; none so far.
UNTRANSLATED: Dict[str, Set[str]] = {}
EXPECTED_LOCALE = {"zh": ("zh-CN", "Noto Sans CJK SC"), "ja": ("ja-JP", "Noto Sans CJK JP"),
                   "hr": ("hr-HR", "Noto Sans")}
VALUES = {"code": "", "pdb": "1ABC"}


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("student_slides", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ss = load_script()
VALUES["code"] = ss.exercise_code("1ABC")
SEQUENCE = ss.read_sequence(KIT / "student" / "sequence.fasta")


@pytest.fixture
def kit(tmp_path: Path) -> Path:
    target = tmp_path / "1ABC"
    shutil.copytree(KIT, target)
    return target


@pytest.fixture(scope="module")
def decks(tmp_path_factory: pytest.TempPathFactory) -> Dict[str, Path]:
    """One kit with all five decks, built once for the read-only tests."""
    target = tmp_path_factory.mktemp("decks") / "1ABC"
    shutil.copytree(KIT, target)
    assert ss.main([str(target), "--lang", "all"]) == 0
    return {lang: target / "student" / f"exercise_{lang}.pptx" for lang in LANGS}


@pytest.fixture(scope="module")
def exam_decks(tmp_path_factory: pytest.TempPathFactory) -> Dict[str, Path]:
    target = tmp_path_factory.mktemp("exam") / "1ABC"
    shutil.copytree(KIT, target)
    assert ss.main([str(target), "--lang", "all", "--mode", "exam"]) == 0
    return {lang: target / "student" / f"exercise_{lang}.pptx" for lang in LANGS}


def run(kit: Path, *extra: str) -> int:
    return ss.main([str(kit), *extra])


def deck_files(kit: Path) -> List[str]:
    return sorted(path.name for path in (kit / "student").glob("*.pptx"))


def all_text(path: Path) -> str:
    return "\n".join(text for _, text in ss.deck_texts(Presentation(str(path))))


def runs(path: Path, sequence: bool = False) -> List:
    """The runs of every text shape; those of the sequence box only, with `sequence`."""
    found = []
    for slide in Presentation(str(path)).slides:
        for shape in slide.shapes:
            if shape.has_text_frame and (shape.name == ss.SEQUENCE_SHAPE) == sequence:
                found += [run for paragraph in shape.text_frame.paragraphs for run in paragraph.runs]
    return found


def body_paragraphs(slide) -> List:
    body = [shape for shape in slide.placeholders if shape.placeholder_format.idx == 1][0]
    return body.text_frame.paragraphs


def is_bulleted(paragraph) -> bool:
    p_pr = paragraph._p.pPr
    return p_pr is None or p_pr.find(qn("a:buNone")) is None


def exempt(path: Path, lang: str) -> List[str]:
    return ss.exempt_texts(ss.load_strings(lang), ss.deck_mode(Presentation(str(path))), VALUES)


def i18n_copy(tmp_path: Path) -> Path:
    target = tmp_path / "i18n"
    shutil.copytree(REPO / "i18n", target)
    return target


# ---------------------------------------------------------------------------------------------------------------
# The decks
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("lang", LANGS)
def test_deck_has_seven_slides_in_order(decks: Dict[str, Path], lang: str) -> None:
    prs = Presentation(str(decks[lang]))
    strings = ss.load_strings(lang)
    tasks = [f"{strings[f'{task}.title']}\n{strings[ss.PRACTICE_SUBTITLES[task]]}" for task in ss.TASKS]
    expected = [strings["title.heading"], strings["instructions.title"], *tasks]
    assert [slide.shapes.title.text_frame.text for slide in prs.slides] == expected
    for slide in prs.slides:
        texts = [shape.text_frame.text.strip() for shape in slide.shapes if shape.has_text_frame]
        assert texts and all(texts)


@pytest.mark.parametrize("lang", LANGS)
def test_task_slides_carry_statement_bullets_and_what_to_show(decks: Dict[str, Path], lang: str) -> None:
    prs = Presentation(str(decks[lang]))
    strings = ss.load_strings(lang)
    for slide, task in zip(list(prs.slides)[2:7], ss.TASKS):
        paragraphs = body_paragraphs(slide)
        hint = f"{task}.hint{ss.PRACTICE_SUFFIX}"
        if hint in strings:
            assert paragraphs[-1].text == strings[hint] and not is_bulleted(paragraphs[-1])
            paragraphs = paragraphs[:-1]
        assert paragraphs[0].text == ss.fill(ss.statement(strings, task, ss.PRACTICE), VALUES)
        assert not is_bulleted(paragraphs[0]) and not is_bulleted(paragraphs[-1])
        assert 2 <= sum(is_bulleted(paragraph) for paragraph in paragraphs[1:-1]) == len(paragraphs) - 2 <= 3
        assert paragraphs[-1].text == strings[f"{task}.answer"]


@pytest.mark.parametrize("lang", LANGS)
def test_instructions_slide_holds_the_sequence(decks: Dict[str, Path], lang: str) -> None:
    slide = Presentation(str(decks[lang])).slides[1]
    strings = ss.load_strings(lang)
    assert [paragraph.text for paragraph in body_paragraphs(slide)] == ss.bullets(strings, "instructions")
    box = [shape for shape in slide.shapes if shape.name == ss.SEQUENCE_SHAPE][0]
    label, *lines = [paragraph.text for paragraph in box.text_frame.paragraphs]
    assert label == ss.fill(strings["instructions.sequence_label"], VALUES)
    assert "".join(lines) == SEQUENCE
    assert all(len(line) == len(lines[0]) and len(line) % 10 == 0 for line in lines[:-1])
    assert all(run_.font.name == ss.MONO_FONT for run_ in runs(decks[lang], sequence=True)[1:])


def test_sequence_fits_its_box() -> None:
    size, per_line = ss.fit_sequence(2415, 871.0, 186.0, ss.SIZES["label"])
    assert per_line % 10 == 0 and 2415 / per_line * size * ss.LINE_HEIGHT <= 186.0
    assert ss.fit_sequence(90, 871.0, 186.0, ss.SIZES["label"])[0] == ss.SEQUENCE_SIZES[0]


def test_sequence_file_that_is_not_a_sequence_fails(kit: Path) -> None:
    (kit / "student" / "sequence.fasta").write_text(">x\nMKVLA*\n", encoding="utf-8")
    assert run(kit) == 2
    assert deck_files(kit) == []


@pytest.mark.parametrize("lang", LANGS)
def test_forbidden_term_check_passes(decks: Dict[str, Path], exam_decks: Dict[str, Path], lang: str) -> None:
    blacklist = ss.load_blacklist(extra_terms=["1ABC"])
    assert ss.find_forbidden(Presentation(str(exam_decks[lang])), blacklist, exempt(exam_decks[lang], lang)) == []
    assert exempt(exam_decks[lang], lang) == []
    assert ss.find_forbidden(Presentation(str(decks[lang])), blacklist, exempt(decks[lang], lang)) == []


@pytest.mark.parametrize("lang", LANGS)
def test_practice_exemption_covers_only_the_task4_statement_and_hint(decks: Dict[str, Path], lang: str) -> None:
    blacklist = ss.load_blacklist(extra_terms=["1ABC"])
    found = ss.find_forbidden(Presentation(str(decks[lang])), blacklist)
    assert found and all(item.startswith("slide 6:") for item in found)
    prs = Presentation(str(decks[lang]))
    prs.slides[3].notes_slide.notes_text_frame.text = "PDB"
    expected = ["notes of slide 4: 'PDB' (blacklisted as 'PDB')"]
    assert ss.find_forbidden(prs, blacklist, exempt(decks[lang], lang)) == expected


def test_seeded_deck_fails_the_check(tmp_path: Path) -> None:
    prs = ss.build_deck(ss.load_strings("en"), ss.LOCALES["en"], "BX-000000", SEQUENCE, ss.EXAM)
    box = prs.slides[1].shapes.add_textbox(Inches(1), Inches(6), Inches(4), Inches(0.5))
    box.text_frame.text = "Start by running blast on the sequence."
    path = tmp_path / "seeded.pptx"
    prs.save(str(path))
    found = ss.find_forbidden(Presentation(str(path)), ss.load_blacklist())
    assert len(found) == 1 and "slide 2" in found[0] and "BLAST" in found[0]


def test_check_option_flags_a_seeded_deck(kit: Path) -> None:
    assert run(kit, "--lang", "en", "--lang", "hr") == 0
    assert run(kit, "--check") == 0
    path = kit / "student" / "exercise_hr.pptx"
    prs = Presentation(str(path))
    prs.slides[4].notes_slide.notes_text_frame.text = "Struktura je na rcsb.org."
    prs.save(str(path))
    assert run(kit, "--check", "--lang", "en") == 0
    assert run(kit, "--check") == 1


@pytest.mark.parametrize("text, blacklisted", [("用BLAST比对", True), ("PDB-ova datoteka", True),
                                               ("Visit www.example.net", True), ("žena", False),
                                               ("a long string of letters", True), ("PDBe", True),
                                               ("sequence.fasta", False), ("c.100A>G i p.Lys34Glu", False)])
def test_term_boundaries(text: str, blacklisted: bool) -> None:
    blacklist = ss.load_blacklist()
    hits = [name for name, pattern in blacklist.terms + blacklist.patterns if pattern.search(text)]
    assert bool(hits) == blacklisted, hits


def test_no_deck_names_what_the_student_must_find(kit: Path) -> None:
    complete = json.loads((COMPLETE / kitstate.STATE_FILE).read_text(encoding="utf-8"))
    state = json.loads((kit / kitstate.STATE_FILE).read_text(encoding="utf-8"))
    state.update({key: value for key, value in complete.items() if key not in kitstate.RESERVED_KEYS})
    (kit / kitstate.STATE_FILE).write_text(json.dumps(state, indent=2), encoding="utf-8")
    protein, cds = state["protein"], state["cds"]
    secrets = {protein["organism"], protein["organism"].split()[0], *protein["gene_names"], protein["protein_name"],
               cds["protein_id"], cds["protein_id"].split(".")[0], cds["uniprot_accession"], cds["strain"],
               cds["structure_strain"], state["ligand"]["chosen"]["id"], state["ligand"]["chosen"]["name"],
               state["kit_id"], state["pdb_id"], complete["kit_id"]}
    assert run(kit, "--lang", "all", "--mode", "exam") == 0
    for lang in LANGS:
        text = all_text(kit / "student" / f"exercise_{lang}.pptx").lower()
        leaked = sorted(secret for secret in secrets if secret.lower() in text)
        assert leaked == [], f"{lang}: {leaked}"
        assert ss.exercise_code("1ABC") in text.upper()
    # A practice deck names the PDB id in the Task 4 statement, and nothing else from that list anywhere.
    assert run(kit, "--lang", "all", "--force") == 0
    for lang in LANGS:
        path = kit / "student" / f"exercise_{lang}.pptx"
        leaked = sorted(secret for secret in secrets - {"1ABC"} if secret.lower() in all_text(path).lower())
        assert leaked == [], f"{lang}: {leaked}"
        slides = [slide for slide in Presentation(str(path)).slides if "1ABC" in all_slide_text(slide)]
        assert len(slides) == 1 and body_paragraphs(slides[0])[0].text.count("1ABC") == 1


def all_slide_text(slide) -> str:
    return "\n".join(shape.text_frame.text for shape in slide.shapes if shape.has_text_frame)


def test_sequence_file_named_after_the_entry_is_refused(kit: Path) -> None:
    (kit / "student" / "sequence.fasta").rename(kit / "student" / "1abc.fasta")
    state = kitstate.load(kit)
    state["snv"] = {"source": "computed", "student_fasta": "student/1abc.fasta"}
    kitstate.save(kit, state)
    assert run(kit) == 2
    assert deck_files(kit) == []


def test_missing_sequence_file_fails(kit: Path) -> None:
    (kit / "student" / "sequence.fasta").unlink()
    assert run(kit) == 2


# ---------------------------------------------------------------------------------------------------------------
# Localisation
# ---------------------------------------------------------------------------------------------------------------

def test_i18n_files_have_identical_key_sets() -> None:
    keys = {lang: set(ss.flatten(yaml.safe_load((REPO / "i18n" / f"{lang}.yaml").read_text("utf-8"))))
            for lang in LANGS}
    assert all(keys[lang] == keys["en"] for lang in LANGS)
    for lang in LANGS:
        ss.load_strings(lang)


def test_i18n_file_with_a_key_removed_raises(tmp_path: Path) -> None:
    directory = i18n_copy(tmp_path)
    path = directory / "hr.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    del data["task3"]["bullet2"]
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    with pytest.raises(ss.I18nError, match="missing task3.bullet2"):
        ss.load_strings("hr", directory)


def test_i18n_file_with_a_key_added_raises(tmp_path: Path) -> None:
    directory = i18n_copy(tmp_path)
    path = directory / "ja.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["task2"]["bullet4"] = "余分な行"
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    with pytest.raises(ss.I18nError, match="extra task2.bullet4"):
        ss.load_strings("ja", directory)


def test_i18n_placeholder_dropped_in_translation_raises(tmp_path: Path) -> None:
    directory = i18n_copy(tmp_path)
    path = directory / "es.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["title"]["code"] = "Código del ejercicio"
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    with pytest.raises(ss.I18nError, match="title.code"):
        ss.load_strings("es", directory)


@pytest.mark.parametrize("lang", [lang for lang in LANGS if lang != "en"])
def test_no_string_left_in_english(lang: str) -> None:
    english = ss.load_strings("en")
    strings = ss.load_strings(lang)
    same = sorted(key for key in english if strings[key] == english[key] and key not in UNTRANSLATED.get(lang, set()))
    assert same == []


@pytest.mark.parametrize("lang", ["zh", "ja", "hr"])
def test_font_and_language_id(decks: Dict[str, Path], lang: str) -> None:
    lang_id, font = EXPECTED_LOCALE[lang]
    found = runs(decks[lang])
    assert found
    for run_ in found:
        r_pr = run_._r.find(qn("a:rPr"))
        assert r_pr.get("lang") == lang_id
        assert r_pr.find(qn("a:latin")).get("typeface") == font
        assert r_pr.find(qn("a:ea")).get("typeface") == font


def test_font_option_overrides(kit: Path) -> None:
    assert run(kit, "--lang", "hr", "--font", "DejaVu Sans") == 0
    fonts = {run_.font.name for run_ in runs(kit / "student" / "exercise_hr.pptx")}
    assert fonts == {"DejaVu Sans"}


def test_croatian_letters_round_trip(decks: Dict[str, Path]) -> None:
    paragraphs = set()
    for slide in Presentation(str(decks["hr"])).slides:
        for shape in slide.shapes:
            if shape.has_text_frame:
                paragraphs |= {paragraph.text for paragraph in shape.text_frame.paragraphs}
    shown = ss.load_strings("hr")
    del shown["task4.statement"], shown["title.code"]
    strings = [ss.fill(value, VALUES) for key, value in shown.items() if not key.startswith("meta.")]
    assert set(strings) <= paragraphs
    text = "".join(paragraphs)
    assert all(letter in text for letter in CROATIAN_LETTERS)


@pytest.mark.parametrize("lang", LANGS)
def test_core_properties_record_the_language(decks: Dict[str, Path], lang: str) -> None:
    props = Presentation(str(decks[lang])).core_properties
    assert props.language == ss.LOCALES[lang].lang_id
    assert props.author == ss.AUTHOR and props.keywords == "" and props.comments == ""


# ---------------------------------------------------------------------------------------------------------------
# Practice and exam mode
# ---------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("lang", LANGS)
def test_mode_sets_the_task4_statement_and_is_recorded(decks: Dict[str, Path], exam_decks: Dict[str, Path],
                                                       lang: str) -> None:
    strings = ss.load_strings(lang)
    practice, exam = Presentation(str(decks[lang])), Presentation(str(exam_decks[lang]))
    assert ss.deck_mode(practice) == ss.PRACTICE and ss.deck_mode(exam) == ss.EXAM
    assert body_paragraphs(practice.slides[5])[0].text == ss.fill(strings["task4.statement_practice"], VALUES)
    assert body_paragraphs(exam.slides[5])[0].text == strings["task4.statement"]
    assert "1ABC" in body_paragraphs(practice.slides[5])[0].text and "1ABC" not in all_text(exam_decks[lang])
    assert body_paragraphs(practice.slides[5])[-1].text == strings["task4.hint_practice"]
    assert body_paragraphs(exam.slides[5])[-1].text == strings["task4.answer"]


@pytest.mark.parametrize("lang", LANGS)
def test_practice_task_slides_carry_student_and_team_subtitles(decks: Dict[str, Path], exam_decks: Dict[str, Path],
                                                               lang: str) -> None:
    strings = ss.load_strings(lang)
    practice, exam = list(Presentation(str(decks[lang])).slides), list(Presentation(str(exam_decks[lang])).slides)
    subtitles = [slide.shapes.title.text_frame.paragraphs[1].text for slide in practice[2:7]]
    assert subtitles == [strings["practice.student"]] * 4 + [strings["practice.team"]]
    assert all(len(slide.shapes.title.text_frame.paragraphs) == 1 for slide in exam[2:7])
    text = all_text(exam_decks[lang])
    assert strings["practice.student"] not in text and strings["practice.team"] not in text


@pytest.mark.parametrize("lang", LANGS)
def test_only_exam_title_slide_shows_the_exercise_code(decks: Dict[str, Path], exam_decks: Dict[str, Path],
                                                        lang: str) -> None:
    code = ss.fill(ss.load_strings(lang)["title.code"], VALUES)
    assert code not in all_slide_text(Presentation(str(decks[lang])).slides[0])
    assert code in all_slide_text(Presentation(str(exam_decks[lang])).slides[0])


def test_practice_needs_the_pdb_id() -> None:
    with pytest.raises(ValueError):
        ss.build_deck(ss.load_strings("en"), ss.LOCALES["en"], "BX-000000", SEQUENCE)


def test_existing_deck_of_the_other_mode_is_an_error(kit: Path) -> None:
    assert run(kit, "--lang", "en") == 0
    before = (kit / "student" / "exercise_en.pptx").read_bytes()
    assert run(kit, "--lang", "en", "--mode", "exam") == 1
    assert (kit / "student" / "exercise_en.pptx").read_bytes() == before
    assert run(kit, "--lang", "en", "--mode", "exam", "--force") == 0
    assert run(kit, "--check") == 0
    assert ss.deck_mode(Presentation(str(kit / "student" / "exercise_en.pptx"))) == ss.EXAM


def test_check_treats_a_deck_without_a_mode_as_exam(kit: Path) -> None:
    assert run(kit, "--lang", "en") == 0
    path = kit / "student" / "exercise_en.pptx"
    prs = Presentation(str(path))
    prs.core_properties.category = ""
    prs.save(str(path))
    assert run(kit, "--check") == 1


# ---------------------------------------------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------------------------------------------

def test_lang_all_writes_five_files(kit: Path) -> None:
    assert run(kit, "--lang", "all") == 0
    assert deck_files(kit) == sorted(f"exercise_{lang}.pptx" for lang in LANGS)


def test_two_langs_write_two_files(kit: Path) -> None:
    assert run(kit, "--lang", "ja", "--lang", "hr") == 0
    assert deck_files(kit) == ["exercise_hr.pptx", "exercise_ja.pptx"]


def test_default_language_is_english(kit: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert run(kit, "-o", str(out)) == 0
    assert sorted(path.name for path in out.iterdir()) == ["exercise_en.pptx"]


def test_unknown_language_lists_supported_codes(kit: Path, capsys: pytest.CaptureFixture) -> None:
    with pytest.raises(SystemExit):
        run(kit, "--lang", "fr")
    err = capsys.readouterr().err
    assert "fr" in err and all(f"'{lang}'" in err for lang in (*LANGS, "all"))


def test_existing_deck_needs_force(kit: Path) -> None:
    assert run(kit, "--lang", "es") == 0
    path = kit / "student" / "exercise_es.pptx"
    path.write_bytes(b"hand edited")
    assert run(kit, "--lang", "es") == 0
    assert path.read_bytes() == b"hand edited"
    assert run(kit, "--lang", "es", "--force") == 0
    Presentation(str(path))


def test_provenance_is_the_only_change_to_kit_json(kit: Path) -> None:
    before = kitstate.load(kit)
    assert run(kit, "--lang", "en") == 0
    after = kitstate.load(kit)
    assert len(after["provenance"]) == len(before["provenance"]) + 1
    assert after["provenance"][-1]["script"] == ss.SCRIPT
    after["provenance"] = before["provenance"]
    assert after == before


def test_template_option(kit: Path, tmp_path: Path) -> None:
    template = tmp_path / "template.pptx"
    prs = Presentation()
    prs.slides.add_slide(prs.slide_layouts[0]).shapes.title.text = "Old slide mentioning PyMOL"
    prs.save(str(template))
    assert run(kit, "--lang", "en", "--template", str(template)) == 0
    deck = Presentation(str(kit / "student" / "exercise_en.pptx"))
    assert len(deck.slides) == 7
    assert deck.slide_width == prs.slide_width
