#!/usr/bin/env python3
"""Write the student half of a kit: the slide deck that tells the student what to do with their sequence.

Usage: python scripts/08_student_slides.py <kit_dir> [--lang en|es|zh|ja|hr|all ...] [--mode practice|exam]
                                           [--template FILE] [--font NAME] [-o DIR] [--check] [--force] [--verbose]

From kit.json the script reads only the kit id, the PDB id and the location of the student sequence file
(`snv.student_fasta`, default student/sequence.fasta); nothing else, so nothing else can leak into the deck. The deck
shows the sequence itself and does not refer to the file. The seven slides (title, instructions with the sequence, the
five tasks) are built with python-pptx from the strings in
i18n/<lang>.yaml, one deck per language, written to student/exercise_<lang>.pptx. The students answer by adding
their own slides to the deck. In exam mode the title slide shows an opaque exercise code derived from the kit id,
never the kit id itself, because the kit id is a PDB id; in practice mode it shows no code.

Two modes. In practice mode (the default) Task 4 names the PDB identifier of the structure to use and hints at a
visualisation tool (highlighted in red), Tasks 1-4 carry a "Student:" subtitle for the name of the team member who does the task, and
Task 5 a "Team work" subtitle; in exam mode Task 4 asks the student to find a structure, and no deck may contain the
PDB id. The mode is recorded in the deck's core properties (`category`). Every deck is checked against the blacklist
in data/forbidden_terms.yaml before it is written; in practice mode only the practice-only Task 4 statement and hint
(the `*_practice` strings) are exempt. --check runs the same check on decks already on disk. Apart from a provenance record, kit.json is left unchanged. See doc/08_student_slides.md.
"""

import argparse
import io
import math
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from logging import Logger
from pathlib import Path
from typing import Any, Dict, Final, Iterator, List, Mapping, Optional, Sequence, Tuple

import yaml
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE, PP_PLACEHOLDER
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_AUTO_SIZE
from pptx.oxml.ns import qn
from pptx.slide import Slide, SlideLayout
from pptx.util import Emu, Inches, Pt

from baxterlite import kitstate
from baxterlite.kitstate import exercise_code
from baxterlite.log import get_logger

SCRIPT: Final[str] = "scripts/08_student_slides.py"
LOGGER_NAME: Final[str] = "08_student_slides"
REPO: Final[Path] = Path(__file__).resolve().parents[1]
I18N_DIR: Final[Path] = REPO / "i18n"
FORBIDDEN_FILE: Final[Path] = REPO / "data" / "forbidden_terms.yaml"
REFERENCE_LANG: Final[str] = "en"
DEFAULT_SEQUENCE: Final[str] = "student/sequence.fasta"
STUDENT_DIR: Final[str] = "student"
PRACTICE: Final[str] = "practice"
EXAM: Final[str] = "exam"
MODES: Final[Tuple[str, ...]] = (PRACTICE, EXAM)
PRACTICE_SUFFIX: Final[str] = "_practice"
NUCLEOTIDE_RE: Final[re.Pattern[str]] = re.compile(r"[ACGTN]+")
DECK_NAME_RE: Final[re.Pattern[str]] = re.compile(r"exercise_(?P<lang>[a-z]{2})\.pptx")
AUTHOR: Final[str] = "Baxter-lite"
HIGHLIGHT: Final[RGBColor] = RGBColor(0xC0, 0x00, 0x00)


@dataclass(frozen=True)
class Locale:
    """How one language is set on the page: its language id and the font that covers its script."""
    code: str
    lang_id: str
    font: str
    east_asian: bool


# Noto Sans has full Latin Extended-A coverage (č ć ž š đ); the CJK variants carry Latin glyphs as well.
LOCALES: Final[Dict[str, Locale]] = {"en": Locale("en", "en-GB", "Noto Sans", False),
                                     "es": Locale("es", "es-ES", "Noto Sans", False),
                                     "zh": Locale("zh", "zh-CN", "Noto Sans CJK SC", True),
                                     "ja": Locale("ja", "ja-JP", "Noto Sans CJK JP", True),
                                     "hr": Locale("hr", "hr-HR", "Noto Sans", False)}
ALL_LANGS: Final[str] = "all"
TASKS: Final[Tuple[str, ...]] = ("task1", "task2", "task3", "task4", "task5")
# The subtitle of each task slide in practice mode: a line for the student's name, or the note that it is team work.
PRACTICE_SUBTITLES: Final[Dict[str, str]] = {"task1": "practice.student", "task2": "practice.student",
                                             "task3": "practice.student", "task4": "practice.student",
                                             "task5": "practice.team"}
PLACEHOLDERS: Final[Tuple[str, ...]] = ("code", "pdb")
PLACEHOLDER_RE: Final[re.Pattern[str]] = re.compile(r"\{(\w+)\}")
BULLET_KEY_RE: Final[re.Pattern[str]] = re.compile(r"bullet(\d+)")
# A blacklisted term matches only where it is not glued to other Latin letters or digits; CJK is a boundary.
LATIN: Final[str] = r"0-9A-Za-zÀ-ɏ"

# Geometry used when no --template is given: 16:9, with the placeholders of the default layouts moved to fit.
SLIDE_SIZE: Final[Tuple[Emu, Emu]] = (Inches(13.333), Inches(7.5))
TITLE_SLIDE_BOXES: Final[Tuple[Tuple[float, float, float, float], ...]] = ((0.9, 1.6, 11.5, 1.6),
                                                                           (0.9, 3.5, 11.5, 2.8))
CONTENT_SLIDE_BOXES: Final[Tuple[Tuple[float, float, float, float], ...]] = ((0.6, 0.35, 12.1, 1.15),
                                                                             (0.6, 1.65, 12.1, 5.45))
SIZES: Final[Dict[str, int]] = {"heading": 40, "subtitle": 24, "subline": 20, "title": 32, "statement": 24,
                                "bullet": 20, "answer": 20, "instruction": 16, "label": 14}
# The instructions slide splits the body area: the instructions on top, the sequence below, in a monospaced font
# sized so that the whole sequence fits (line length a multiple of 10, never below MIN_SEQUENCE_SIZE points).
SEQUENCE_SHAPE: Final[str] = "Sequence"
MONO_FONT: Final[str] = "Noto Sans Mono"
INSTRUCTIONS_BOX: Final[Tuple[float, float, float, float]] = (0.6, 1.55, 12.1, 5.75)
INSTRUCTIONS_SHARE: Final[float] = 0.55
MONO_ADVANCE: Final[float] = 0.6
LINE_HEIGHT: Final[float] = 1.2
SEQUENCE_FILL: Final[float] = 0.95
SEQUENCE_SIZES: Final[Tuple[float, ...]] = tuple(size / 2 for size in range(28, 11, -1))
EMU_PER_PT: Final[int] = 12700
TEXTBOX_INSETS_PT: Final[Tuple[float, float]] = (14.4, 7.2)


class I18nError(Exception):
    """A localisation file is missing, malformed, or does not have the key set of the reference file."""


class TemplateError(Exception):
    """The --template file lacks a title layout or a title-and-content layout."""


class SequenceFileError(Exception):
    """The student sequence file is absent, outside student/, or would give something away."""


# ---------------------------------------------------------------------------------------------------------------
# Localisation strings
# ---------------------------------------------------------------------------------------------------------------

def flatten(data: Mapping[str, Any], prefix: str = "") -> Dict[str, Any]:
    """`{"task3": {"title": ...}}` -> `{"task3.title": ...}`."""
    flat: Dict[str, Any] = {}
    for key, value in data.items():
        name = f"{prefix}{key}"
        if isinstance(value, Mapping):
            flat.update(flatten(value, f"{name}."))
        else:
            flat[name] = value
    return flat


def read_strings(path: Path) -> Dict[str, Any]:
    try:
        with path.open(encoding="utf-8") as handle:
            data = yaml.safe_load(handle)
    except FileNotFoundError as err:
        msg = f"no localisation file {path}"
        raise I18nError(msg) from err
    except yaml.YAMLError as err:
        msg = f"{path} is not valid YAML: {err}"
        raise I18nError(msg) from err
    if not isinstance(data, Mapping):
        msg = f"{path} must hold a mapping of keys to strings"
        raise I18nError(msg)
    return flatten(data)


def load_strings(lang: str, i18n_dir: Path = I18N_DIR) -> Dict[str, str]:
    """The strings of one language, checked key for key against the reference language; any mismatch raises."""
    reference = read_strings(i18n_dir / f"{REFERENCE_LANG}.yaml")
    path = i18n_dir / f"{lang}.yaml"
    strings = reference if lang == REFERENCE_LANG else read_strings(path)
    missing = sorted(reference.keys() - strings.keys())
    extra = sorted(strings.keys() - reference.keys())
    if missing or extra:
        problems = [f"missing {', '.join(missing)}" if missing else "", f"extra {', '.join(extra)}" if extra else ""]
        msg = f"{path} does not match {REFERENCE_LANG}.yaml: {'; '.join(part for part in problems if part)}"
        raise I18nError(msg)
    for key, value in strings.items():
        if not isinstance(value, str) or not value.strip():
            msg = f"{path}: {key} must be a non-empty string"
            raise I18nError(msg)
        used = set(PLACEHOLDER_RE.findall(value))
        unknown = sorted(used - set(PLACEHOLDERS))
        if unknown:
            msg = f"{path}: {key} uses unknown placeholders {', '.join(unknown)}"
            raise I18nError(msg)
        expected = set(PLACEHOLDER_RE.findall(reference[key]))
        if used != expected:
            msg = (f"{path}: {key} must use the placeholders {sorted(expected)} of {REFERENCE_LANG}.yaml, "
                   f"uses {sorted(used)}")
            raise I18nError(msg)
    return {key: value.strip() for key, value in strings.items()}


def fill(text: str, values: Mapping[str, str]) -> str:
    for name, value in values.items():
        text = text.replace(f"{{{name}}}", value)
    return text


def bullets(strings: Mapping[str, str], section: str) -> List[str]:
    """The `<section>.bulletN` strings in numeric order."""
    numbered = []
    for key, value in strings.items():
        head, _, tail = key.partition(".")
        match = BULLET_KEY_RE.fullmatch(tail)
        if head == section and match:
            numbered.append((int(match.group(1)), value))
    return [value for _, value in sorted(numbered)]


# ---------------------------------------------------------------------------------------------------------------
# Inputs from the kit
# ---------------------------------------------------------------------------------------------------------------

def read_sequence(path: Path) -> str:
    """The nucleotides of a one-record FASTA (or plain) file, upper case, without the header or line breaks."""
    lines = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    headers = [line for line in lines if line.startswith(">")]
    sequence = "".join(line for line in lines if not line.startswith(">")).upper()
    if len(headers) > 1:
        msg = f"{path} holds {len(headers)} records; the student file must hold one sequence"
        raise SequenceFileError(msg)
    if not NUCLEOTIDE_RE.fullmatch(sequence):
        msg = f"{path} does not hold a nucleotide sequence (A, C, G, T, N)"
        raise SequenceFileError(msg)
    return sequence


def student_sequence(state: Mapping[str, Any], kit_dir: Path) -> Path:
    """The student sequence file named in kit.json (or the default), checked to exist and to give nothing away."""
    relative = (state.get("snv") or {}).get("student_fasta") or DEFAULT_SEQUENCE
    path = Path(kit_dir) / relative
    student = (Path(kit_dir) / STUDENT_DIR).resolve()
    if student not in path.resolve().parents:
        msg = f"the student sequence file {relative} is not under {STUDENT_DIR}/"
        raise SequenceFileError(msg)
    if not path.is_file():
        msg = f"no student sequence file {path}; run scripts/06_make_snv.py first"
        raise SequenceFileError(msg)
    if state["pdb_id"].lower() in path.name.lower():
        msg = f"the student sequence file name {path.name} contains the PDB id; rename it before making slides"
        raise SequenceFileError(msg)
    return path


# ---------------------------------------------------------------------------------------------------------------
# Building the deck
# ---------------------------------------------------------------------------------------------------------------

def open_template(template: Optional[Path]) -> Presentation:
    """The template with its slides removed, or the python-pptx default resized to 16:9."""
    if template is None:
        prs = Presentation()
        prs.slide_width, prs.slide_height = SLIDE_SIZE
        return prs
    try:
        prs = Presentation(str(template))
    except Exception as err:
        msg = f"cannot open the template {template}: {err}"
        raise TemplateError(msg) from err
    slide_ids = prs.slides._sldIdLst
    for slide_id in list(slide_ids):
        prs.part.drop_rel(slide_id.rId)
        slide_ids.remove(slide_id)
    return prs


def placeholder_types(layout: SlideLayout) -> List[Any]:
    return [shape.placeholder_format.type for shape in layout.placeholders]


def pick_layouts(prs: Presentation) -> Tuple[SlideLayout, SlideLayout]:
    """The first layout with a centred title and a subtitle, and the first with a title and a body."""
    title_layout = content_layout = None
    for layout in prs.slide_layouts:
        types = placeholder_types(layout)
        if title_layout is None and PP_PLACEHOLDER.CENTER_TITLE in types and PP_PLACEHOLDER.SUBTITLE in types:
            title_layout = layout
        has_body = PP_PLACEHOLDER.BODY in types or PP_PLACEHOLDER.OBJECT in types
        if content_layout is None and PP_PLACEHOLDER.TITLE in types and has_body:
            content_layout = layout
    if title_layout is None or content_layout is None:
        msg = "the template needs a title-slide layout (title + subtitle) and a title-and-content layout"
        raise TemplateError(msg)
    return title_layout, content_layout


def placeholder(slide: Slide, kinds: Sequence[Any]) -> Any:
    for shape in slide.placeholders:
        if shape.placeholder_format.type in kinds:
            return shape
    msg = f"the slide layout {slide.slide_layout.name!r} has no placeholder of type {', '.join(map(str, kinds))}"
    raise TemplateError(msg)


def place(shape: Any, box: Tuple[float, float, float, float]) -> None:
    left, top, width, height = box
    shape.left, shape.top, shape.width, shape.height = Inches(left), Inches(top), Inches(width), Inches(height)


def style_run(run: Any, locale: Locale, font: str, size: int, bold: bool = False) -> None:
    """Font, size and language of one run; East Asian text gets the CJK font in the `ea` slot as well."""
    run.font.name = font
    run.font.size = Pt(size)
    run.font.bold = bold
    r_pr = run._r.get_or_add_rPr()
    r_pr.set("lang", locale.lang_id)
    ea = r_pr.find(qn("a:ea"))
    if ea is None:
        ea = r_pr.makeelement(qn("a:ea"), {})
        r_pr.find(qn("a:latin")).addnext(ea)
    ea.set("typeface", font)
    if locale.east_asian:
        r_pr.set("altLang", "en-US")


def no_bullet(paragraph: Any) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    if p_pr.find(qn("a:buNone")) is None:
        p_pr.append(p_pr.makeelement(qn("a:buNone"), {}))
    p_pr.set("marL", "0")
    p_pr.set("indent", "0")


def write_lines(shape: Any, lines: Sequence[Tuple[str, int, int, bool, bool]], locale: Locale, font: str) -> None:
    """Fill a placeholder with (text, size, level, bold, bulleted) lines, replacing whatever it held."""
    frame = shape.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    for index, (text, size, level, bold, bulleted) in enumerate(lines):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.level = level
        if not bulleted:
            no_bullet(paragraph)
        if index:
            paragraph.space_before = Pt(size * 0.6)
        style_run(paragraph.add_run(), locale, font, size, bold)
        paragraph.runs[0].text = text


def add_title_slide(prs: Presentation, layout: SlideLayout, strings: Mapping[str, str], values: Mapping[str, str],
                    locale: Locale, font: str, resize: bool, mode: str = PRACTICE) -> None:
    """The title slide: heading, subtitle and the sequence line; in exam mode also the exercise code."""
    slide = prs.slides.add_slide(layout)
    title = placeholder(slide, (PP_PLACEHOLDER.CENTER_TITLE, PP_PLACEHOLDER.TITLE))
    subtitle = placeholder(slide, (PP_PLACEHOLDER.SUBTITLE,))
    write_lines(title, [(strings["title.heading"], SIZES["heading"], 0, True, False)], locale, font)
    lines = [(strings["title.subtitle"], SIZES["subtitle"], 0, False, False)]
    if mode != PRACTICE:
        lines.append((fill(strings["title.code"], values), SIZES["subline"], 0, False, False))
    lines.append((fill(strings["title.sequence"], values), SIZES["subline"], 0, False, False))
    write_lines(subtitle, lines, locale, font)
    if resize:
        for shape, box in zip((title, subtitle), TITLE_SLIDE_BOXES):
            place(shape, box)


def add_content_slide(prs: Presentation, layout: SlideLayout, heading: str,
                      lines: Sequence[Tuple[str, int, int, bool, bool]], locale: Locale, font: str,
                      resize: bool, subtitle: str = "") -> Tuple[Slide, Any]:
    """One slide: a title, optionally with a subtitle line under it, and a body of (text, size, level, bold, bulleted)
    lines; returns the slide and its body."""
    slide = prs.slides.add_slide(layout)
    title = placeholder(slide, (PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE))
    body = placeholder(slide, (PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT))
    title_lines = [(heading, SIZES["title"], 0, True, False)]
    if subtitle:
        title_lines.append((subtitle, SIZES["subline"], 0, False, False))
    write_lines(title, title_lines, locale, font)
    write_lines(body, lines, locale, font)
    if resize:
        for shape, box in zip((title, body), CONTENT_SLIDE_BOXES):
            place(shape, box)
    return slide, body


def fit_sequence(length: int, width_pt: float, height_pt: float, label_pt: float) -> Tuple[float, int]:
    """The largest monospaced size, and the line length (a multiple of 10), at which `length` nucleotides fit."""
    usable_width = width_pt - TEXTBOX_INSETS_PT[0]
    usable_height = (height_pt - TEXTBOX_INSETS_PT[1] - label_pt * LINE_HEIGHT) * SEQUENCE_FILL
    per_line = 10
    for size in SEQUENCE_SIZES:
        per_line = max(10, int(usable_width / (MONO_ADVANCE * size)) // 10 * 10)
        if math.ceil(length / per_line) * size * LINE_HEIGHT <= usable_height:
            return size, per_line
    return SEQUENCE_SIZES[-1], per_line


def add_sequence_box(slide: Slide, box: Tuple[int, int, int, int], label: str, sequence: str, locale: Locale,
                     font: str) -> None:
    """A text box with a label and the sequence in unbroken monospaced lines, so that it copies cleanly."""
    left, top, width, height = box
    shape = slide.shapes.add_textbox(left, top, width, height)
    shape.name = SEQUENCE_SHAPE
    frame = shape.text_frame
    frame.word_wrap = False
    frame.auto_size = MSO_AUTO_SIZE.NONE
    size, per_line = fit_sequence(len(sequence), width / EMU_PER_PT, height / EMU_PER_PT, SIZES["label"])
    paragraph = frame.paragraphs[0]
    style_run(paragraph.add_run(), locale, font, SIZES["label"], True)
    paragraph.runs[0].text = label
    for start in range(0, len(sequence), per_line):
        paragraph = frame.add_paragraph()
        paragraph.line_spacing = Pt(size * LINE_HEIGHT)
        run = paragraph.add_run()
        style_run(run, locale, MONO_FONT, size)
        run._r.get_or_add_rPr().set("noProof", "1")
        run.text = sequence[start:start + per_line]


def add_instructions_slide(prs: Presentation, layout: SlideLayout, strings: Mapping[str, str],
                           values: Mapping[str, str], sequence: str, locale: Locale, font: str, resize: bool) -> None:
    """The instructions in the upper part of the body area, the sequence itself in the lower part."""
    lines = [(item, SIZES["instruction"], 0, False, True) for item in bullets(strings, "instructions")]
    slide, body = add_content_slide(prs, layout, strings["instructions.title"], lines, locale, font, resize)
    if resize:
        place(body, INSTRUCTIONS_BOX)
    left, top, width, height = body.left, body.top, body.width, body.height
    upper = Emu(int(height * INSTRUCTIONS_SHARE))
    body.left, body.top, body.width, body.height = left, top, width, upper
    box = (left, top + upper, width, height - upper)
    add_sequence_box(slide, box, fill(strings["instructions.sequence_label"], values), sequence, locale, font)


def statement(strings: Mapping[str, str], task: str, mode: str) -> str:
    """The task statement; in practice mode its `statement_practice` variant, where the task has one."""
    practice = f"{task}.statement{PRACTICE_SUFFIX}"
    return strings[practice] if mode == PRACTICE and practice in strings else strings[f"{task}.statement"]


def task_lines(strings: Mapping[str, str], task: str, mode: str,
               values: Mapping[str, str]) -> List[Tuple[str, int, int, bool, bool]]:
    """The statement, the guidance questions as bullets, what the answer slides should show, and in practice mode
    the hint, where the task has one."""
    lines = [(fill(statement(strings, task, mode), values), SIZES["statement"], 0, True, False)]
    lines += [(item, SIZES["bullet"], 1, False, True) for item in bullets(strings, task)]
    lines.append((strings[f"{task}.answer"], SIZES["answer"], 0, False, False))
    hint = f"{task}.hint{PRACTICE_SUFFIX}"
    if mode == PRACTICE and hint in strings:
        lines.append((fill(strings[hint], values), SIZES["instruction"], 0, False, False))
    return lines


def highlight_hint(body: Any, strings: Mapping[str, str], task: str, mode: str) -> None:
    """In practice mode, the hint (the last paragraph of the task body, where the task has one) in red."""
    if mode != PRACTICE or f"{task}.hint{PRACTICE_SUFFIX}" not in strings:
        return
    for run in body.text_frame.paragraphs[-1].runs:
        run.font.color.rgb = HIGHLIGHT


def task_subtitle(strings: Mapping[str, str], task: str, mode: str) -> str:
    """The subtitle under the task title: in practice mode "Student:" or "Team work", in exam mode none."""
    return strings[PRACTICE_SUBTITLES[task]] if mode == PRACTICE else ""


def set_core_properties(prs: Presentation, strings: Mapping[str, str], code: str, locale: Locale, mode: str) -> None:
    """Language, mode and neutral metadata; every field the default template fills is overwritten."""
    props = prs.core_properties
    now = datetime.now(timezone.utc).replace(microsecond=0, tzinfo=None)
    props.language = locale.lang_id
    props.title = f"{strings['title.heading']} — {code}"
    props.subject = strings["title.subtitle"]
    props.author = AUTHOR
    props.last_modified_by = AUTHOR
    props.keywords = ""
    props.comments = ""
    props.category = mode
    props.content_status = ""
    props.identifier = ""
    props.version = ""
    props.revision = 1
    props.created = now
    props.modified = now


def build_deck(strings: Mapping[str, str], locale: Locale, code: str, sequence: str, mode: str = PRACTICE,
               pdb_id: str = "", template: Optional[Path] = None, font: Optional[str] = None) -> Presentation:
    """The seven slides in order: title, instructions with the sequence, tasks 1-5."""
    if mode == PRACTICE and not pdb_id:
        msg = "a practice deck names the PDB id in Task 4; pdb_id is required"
        raise ValueError(msg)
    prs = open_template(template)
    title_layout, content_layout = pick_layouts(prs)
    font = font or locale.font
    resize = template is None
    values = {"code": code, "pdb": pdb_id}
    add_title_slide(prs, title_layout, strings, values, locale, font, resize, mode)
    add_instructions_slide(prs, content_layout, strings, values, sequence, locale, font, resize)
    for task in TASKS:
        _, body = add_content_slide(prs, content_layout, strings[f"{task}.title"],
                                    task_lines(strings, task, mode, values), locale, font, resize,
                                    task_subtitle(strings, task, mode))
        highlight_hint(body, strings, task, mode)
    set_core_properties(prs, strings, code, locale, mode)
    return prs


# ---------------------------------------------------------------------------------------------------------------
# Leak check
# ---------------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Blacklist:
    terms: Tuple[Tuple[str, re.Pattern[str]], ...]
    patterns: Tuple[Tuple[str, re.Pattern[str]], ...]


def term_pattern(term: str) -> re.Pattern[str]:
    return re.compile(f"(?<![{LATIN}]){re.escape(term)}(?![{LATIN}])", re.IGNORECASE)


def load_blacklist(path: Path = FORBIDDEN_FILE, extra_terms: Sequence[str] = ()) -> Blacklist:
    """The forbidden terms and patterns of `data/forbidden_terms.yaml`, plus kit-specific terms."""
    with Path(path).open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    terms = [str(term) for term in data.get("terms") or []] + list(extra_terms)
    patterns = [str(pattern) for pattern in data.get("patterns") or []]
    return Blacklist(tuple((term, term_pattern(term)) for term in terms),
                     tuple((pattern, re.compile(pattern, re.IGNORECASE)) for pattern in patterns))


def shape_texts(shapes: Any) -> Iterator[str]:
    for shape in shapes:
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from shape_texts(shape.shapes)
        if getattr(shape, "has_text_frame", False) and shape.has_text_frame:
            yield shape.text_frame.text
        if getattr(shape, "has_table", False) and shape.has_table:
            for row in shape.table.rows:
                for cell in row.cells:
                    yield cell.text


def deck_texts(prs: Presentation) -> List[Tuple[str, str]]:
    """Every piece of text in a deck, as (where, text): slides, speaker notes, and the core properties."""
    texts = []
    for number, slide in enumerate(prs.slides, start=1):
        texts += [(f"slide {number}", text) for text in shape_texts(slide.shapes)]
        if slide.has_notes_slide:
            texts += [(f"notes of slide {number}", text) for text in shape_texts(slide.notes_slide.shapes)]
    props = prs.core_properties
    for name in ("title", "subject", "keywords", "comments", "category", "author", "last_modified_by",
                 "content_status", "identifier", "version"):
        value = getattr(props, name)
        if value:
            texts.append((f"core property {name}", str(value)))
    return texts


def deck_mode(prs: Presentation) -> str:
    """The mode recorded in a deck; a deck without one counts as an exam deck, so that it is checked strictly."""
    return PRACTICE if prs.core_properties.category == PRACTICE else EXAM


def exempt_texts(strings: Mapping[str, str], mode: str, values: Mapping[str, str]) -> List[str]:
    """Text a deck may hold in spite of the blacklist: in practice mode, the practice-only strings (the statement
    that names the structure, the hint that names a visualisation tool)."""
    if mode != PRACTICE:
        return []
    return [fill(value, values) for key, value in strings.items() if key.endswith(PRACTICE_SUFFIX)]


def find_forbidden(prs: Presentation, blacklist: Blacklist, exempt: Sequence[str] = ()) -> List[str]:
    """One message per forbidden term or pattern found anywhere in the deck, outside the exempt texts."""
    found = []
    for where, text in deck_texts(prs):
        for allowed in exempt:
            text = text.replace(allowed, "\n")
        for name, pattern in blacklist.terms + blacklist.patterns:
            match = pattern.search(text)
            if match:
                found.append(f"{where}: {match.group(0)!r} (blacklisted as {name!r})")
    return found


# ---------------------------------------------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------------------------------------------

def resolve_languages(requested: Optional[Sequence[str]]) -> List[str]:
    """The requested codes in the order of LOCALES, `all` expanded; duplicates collapse."""
    chosen = set(requested or [])
    if ALL_LANGS in chosen:
        return list(LOCALES)
    return [code for code in LOCALES if code in chosen]


def deck_path(out_dir: Path, lang: str) -> Path:
    return out_dir / f"exercise_{lang}.pptx"


def kit_terms(state: Mapping[str, Any]) -> List[str]:
    """Kit-specific text no deck may contain: the kit id and the PDB id it is built from."""
    return sorted({state["kit_id"], state["pdb_id"]})


def existing_mode(path: Path) -> Optional[str]:
    """The mode of a deck already on disk, or None when the file is not a deck."""
    try:
        return deck_mode(Presentation(str(path)))
    except Exception:
        return None


def check_decks(out_dir: Path, langs: Sequence[str], blacklist: Blacklist, values: Mapping[str, str],
                log: Logger) -> int:
    """--check: validate decks already on disk, each in the mode it records; all decks present when no language
    was asked for."""
    if langs:
        paths = [deck_path(out_dir, lang) for lang in langs]
    else:
        paths = sorted(path for path in out_dir.glob("exercise_*.pptx") if DECK_NAME_RE.fullmatch(path.name))
    if not paths:
        msg = f"no exercise_<lang>.pptx deck in {out_dir}"
        log.error(msg)
        return 2
    status = 0
    for path in paths:
        if not path.is_file():
            msg = f"no deck {path}"
            log.error(msg)
            status = max(status, 2)
            continue
        prs = Presentation(str(path))
        mode = deck_mode(prs)
        lang = DECK_NAME_RE.fullmatch(path.name).group("lang")
        try:
            exempt = exempt_texts(load_strings(lang), mode, values) if lang in LOCALES else []
        except I18nError as err:
            log.error(str(err))
            return 1
        found = find_forbidden(prs, blacklist, exempt)
        for item in found:
            msg = f"{path.name}: {item}"
            log.error(msg)
        if found:
            status = max(status, 1)
        else:
            print(f"{path}: {mode} deck, no forbidden terms")
    return status


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Write the localised student slide deck of a kit.")
    parser.add_argument("kit_dir", type=Path, help="kit directory holding kit.json, e.g. kits/1ABC")
    parser.add_argument("--lang", action="append", choices=[*LOCALES, ALL_LANGS], metavar="LANG",
                        help=f"deck language, repeatable: {', '.join(LOCALES)} or {ALL_LANGS} (default en; "
                             f"with --check, every deck present)")
    parser.add_argument("--mode", choices=MODES, default=PRACTICE,
                        help="practice: Task 4 names the PDB id of the structure and a visualisation tool, and the "
                             "task slides carry Student/Team work subtitles; exam: the student finds a structure "
                             "(default practice; --check reads the mode from each deck)")
    parser.add_argument("--template", type=Path, help="a .pptx whose layouts and theme to use (its slides are dropped)")
    parser.add_argument("--font", help="font for every language, instead of the per-language default")
    parser.add_argument("-o", "--output", type=Path, help=f"output directory (default <kit_dir>/{STUDENT_DIR})")
    parser.add_argument("--check", action="store_true", help="only check existing decks for forbidden terms")
    parser.add_argument("--force", action="store_true", help="overwrite existing decks")
    parser.add_argument("--verbose", action="store_true", help="log every file written")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    log = get_logger(LOGGER_NAME, args.verbose)
    kit_dir = args.kit_dir
    out_dir = args.output or kit_dir / STUDENT_DIR
    langs = resolve_languages(args.lang)
    try:
        state = kitstate.load(kit_dir)
    except kitstate.KitStateError as err:
        log.error(str(err))
        return 2
    blacklist = load_blacklist(extra_terms=kit_terms(state))
    code = exercise_code(state["kit_id"])
    values = {"code": code, "pdb": state["pdb_id"]}
    if args.check:
        return check_decks(out_dir, langs, blacklist, values, log)
    langs = langs or [REFERENCE_LANG]
    try:
        sequence_file = student_sequence(state, kit_dir)
        sequence = read_sequence(sequence_file)
    except SequenceFileError as err:
        log.error(str(err))
        return 2
    status = 0
    written = []
    for lang in langs:
        path = deck_path(out_dir, lang)
        if path.exists() and not args.force:
            mode = existing_mode(path)
            if mode is not None and mode != args.mode:
                msg = f"{path} was built in {mode} mode, not {args.mode}; use --force to rewrite it"
                log.error(msg)
                status = 1
            else:
                msg = f"{path} already exists; use --force to rewrite it"
                log.info(msg)
            continue
        try:
            strings = load_strings(lang)
            prs = build_deck(strings, LOCALES[lang], code, sequence, args.mode, state["pdb_id"], args.template,
                             args.font)
        except (I18nError, TemplateError) as err:
            log.error(str(err))
            return 1
        buffer = io.BytesIO()
        prs.save(buffer)
        reloaded = Presentation(io.BytesIO(buffer.getvalue()))
        found = find_forbidden(reloaded, blacklist, exempt_texts(strings, deck_mode(reloaded), values))
        if found:
            for item in found:
                msg = f"exercise_{lang}.pptx not written: {item}"
                log.error(msg)
            return 1
        out_dir.mkdir(parents=True, exist_ok=True)
        path.write_bytes(buffer.getvalue())
        written.append(path)
        msg = f"wrote {path}"
        log.debug(msg)
    if written:
        kitstate.append_provenance(state, SCRIPT, args)
        kitstate.save(kit_dir, state)
    names = ", ".join(path.name for path in written) or "nothing"
    msg = f"{state['kit_id']}: exercise code {code}; {args.mode} mode; wrote {names}"
    print(msg)
    return status


if __name__ == "__main__":
    sys.exit(main())
