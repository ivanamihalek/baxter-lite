#!/usr/bin/env python3
"""Build whole exercise kits by running the stage scripts in order, then validate each kit as a whole.

Usage: python scripts/09_make_kit.py [--pdb ID | --from-candidates FILE [--top N]]
                                     [--lang en|es|zh|ja|hr|all ...] [--root kits] [--force] [--keep-going]
                                     [--validate-only] [--verbose]

The stage scripts are found in scripts/ by their numeric prefix and run in order, in-process through their
`main(argv)` (as a subprocess when a script has none). A stage whose block is already in kit.json (for steps 7 and 8:
whose files are already on disk) is skipped unless --force. With --from-candidates, the candidate record of each
entry is stored in kit.json as the `candidate` block, which steps 2, 3 and 7 read. After the build, the validation
pass checks the kit as a whole: the student sequence differs from the reference CDS at exactly the recorded base and
changes exactly the intended residue, that residue is on the ligand interface (compared in UniProt numbering through
the step-4 numbering map), nothing in the student material names the organism, the gene, an accession, the PDB id or
a blacklisted resource, every block and file the teacher notes and the decks draw on is there, and the residues the
visualisation scripts select exist in the structure. Three problems a student may find hard to get around give a
warning and the verdict TENTATIVE: PDB author numbering that differs from the numbering of the reference protein
(UniProt) sequence (numbering_problem), a UniProt entry without a Function annotation (missing_function), and more
than one copy of the target protein in the structure (multiple_chains). The Function and Caution texts of the UniProt
entry are added to the teacher notes. The kit is then filed by its verdict: kits/<KIT_ID>/ for PASS,
kits/tentative/<warning>/<KIT_ID>/ for TENTATIVE (the first of its warnings in the order above), kits/failed/<KIT_ID>/
for FAIL; a filed kit is moved back to kits/<KIT_ID>/ before it is built or validated again. The result goes to
VALIDATION.md in the kit, a one-line verdict per kit to stdout, and a row per kit to kits/index.md. See
doc/09_make_kit.md.
"""

import argparse
import contextlib
import importlib.util
import json
import logging
import re
import shutil
import subprocess
import sys
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any, Callable, Dict, Final, List, Mapping, Optional, Sequence, Set, Tuple

import gemmi
import requests
from pptx import Presentation

from baxterlite import __version__
from baxterlite import kitstate
from baxterlite.cache import DEFAULT_CACHE, ResponseCache
from baxterlite.dna import translate
from baxterlite.log import get_logger

SCRIPT: Final[str] = "scripts/09_make_kit.py"
LOGGER_NAME: Final[str] = "09_make_kit"
REPO: Final[Path] = Path(__file__).resolve().parents[1]
SCRIPTS_DIR: Final[Path] = REPO / "scripts"
STAGE_RE: Final[re.Pattern[str]] = re.compile(r"(?P<number>\d{2})_(?P<slug>\w+)\.py")
SELF_NUMBER: Final[int] = 9
# Step 1 searches the PDB and writes candidates.json; it works on no kit, so it is an input to this script, not a stage.
NOT_KIT_STAGES: Final[Tuple[int, ...]] = (1, SELF_NUMBER)
CANDIDATE_BLOCK: Final[str] = "candidate"
VALIDATION_FILE: Final[str] = "VALIDATION.md"
INDEX_FILE: Final[str] = "index.md"
STUDENT_DIR: Final[str] = "student"
DEFAULT_SEQUENCE: Final[str] = "student/sequence.fasta"
NOTES_FILE: Final[str] = "teacher/teacher_notes.md"
PML_FILE: Final[str] = "teacher/show_mutation.pml"
CXC_FILE: Final[str] = "teacher/show_mutation.cxc"
DEFAULT_LANG: Final[str] = "en"
ALL_LANGS: Final[str] = "all"
LANGS: Final[Tuple[str, ...]] = ("en", "es", "zh", "ja", "hr")
DECK_RE: Final[re.Pattern[str]] = re.compile(r"exercise_(?P<lang>[a-z]{2})\.pptx")
SHOWN: Final[int] = 10
# The blocks the teacher notes (step 7) and the decks (step 8) draw on, the script that writes each, and the fields
# without which the block is as good as empty.
DRAWN_ON: Final[Tuple[Tuple[str, str, Tuple[str, ...]], ...]] = (
    ("ligand", "scripts/02_pick_ligand.py", ("chosen", "interface", "structure_file")),
    ("mutation", "scripts/03_design_mutation.py", ("ranked",)),
    ("protein", "scripts/04_protein_sequence.py", ("accession", "uniprot_sequence", "mapping", "chain")),
    ("cds", "scripts/05_fetch_cds.py", ("sequence", "codon_table", "translation_check")),
    ("snv", "scripts/06_make_snv.py", ("candidate_rank", "uniprot_position", "codon_number", "cds_position",
                                       "ref_base", "alt_base", "numbering", "student_fasta")))
AUTHOR_RE: Final[re.Pattern[str]] = re.compile(r"(-?\d+)([A-Za-z]?)")
PML_MUTATED_RE: Final[re.Pattern[str]] = re.compile(r"^select mutated, .*?\bchain (\S+) and resi (\S+)", re.MULTILINE)
PML_LIGAND_RE: Final[re.Pattern[str]] = re.compile(r"^select ligand, .*?\bchain (\S+)(?: and resi (\S+) and resn \S+)?",
                                                   re.MULTILINE)
CXC_MUTATED_RE: Final[re.Pattern[str]] = re.compile(r"^name mut #1/(\w+):(\S+)", re.MULTILINE)
CXC_LIGAND_RE: Final[re.Pattern[str]] = re.compile(r"^name lig #1/(\w+)(?::(\S+) & :\w+)?", re.MULTILINE)
INDEX_HEADER: Final[Tuple[str, ...]] = ("kit", "verdict", "checks", "change", "ligand", "organism", "gene", "decks",
                                        "problem", "validated (UTC)")
INDEX_INTRO: Final[str] = ("# Kits\n\nOne row per kit built or validated by `scripts/09_make_kit.py`; re-running a kit "
                           "replaces its row. The kit's `VALIDATION.md`, linked from its id, lists every check with "
                           "the value observed. A PASS kit is in `<KIT_ID>/`, a TENTATIVE kit in "
                           "`tentative/<warning>/<KIT_ID>/` (`numbering_problem`: its PDB numbering differs from the "
                           "reference protein sequence; `missing_function`: UniProt has no Function annotation; "
                           "`multiple_chains`: the structure holds more than one copy of the target protein), a FAIL "
                           "kit in `failed/<KIT_ID>/`.\n\n")
PASS: Final[str] = "PASS"
FAIL: Final[str] = "FAIL"
TENTATIVE: Final[str] = "TENTATIVE"
TENTATIVE_DIR: Final[str] = "tentative"
FAILED_DIR: Final[str] = "failed"
NUMBERING_PROBLEM: Final[str] = "numbering_problem"
MISSING_FUNCTION: Final[str] = "missing_function"
MULTIPLE_CHAINS: Final[str] = "multiple_chains"
# The warnings in order of precedence: a TENTATIVE kit is filed under the first one it has.
WARNING_KINDS: Final[Tuple[str, ...]] = (NUMBERING_PROBLEM, MISSING_FUNCTION, MULTIPLE_CHAINS)
NUMBERING_TITLE: Final[str] = "PDB author numbering matches the numbering of the reference protein (UniProt) sequence"
FUNCTION_TITLE: Final[str] = "the UniProt entry of the protein describes its function"
CHAINS_TITLE: Final[str] = "the structure holds a single copy of the target protein"
UNIPROT_REST: Final[str] = "https://rest.uniprot.org/uniprotkb"
UNIPROT_ENTRY: Final[str] = "https://www.uniprot.org/uniprotkb"
UNIPROT_NAMESPACE: Final[str] = "uniprot"
FUNCTION_CACHE_KIND: Final[str] = "function"
HTTP_TIMEOUT: Final[float] = 60.0
FUNCTION_COMMENT: Final[str] = "FUNCTION"
CAUTION_COMMENT: Final[str] = "CAUTION"
FUNCTION_START: Final[str] = "<!-- uniprot-function: written by scripts/09_make_kit.py -->"
FUNCTION_END: Final[str] = "<!-- /uniprot-function -->"
FUNCTION_SECTION_RE: Final[re.Pattern[str]] = re.compile(re.escape(FUNCTION_START) + r".*?" + re.escape(FUNCTION_END)
                                                         + r"\n*", re.DOTALL)
# The function section of the teacher notes goes before this heading, or at the end when the notes have none.
FUNCTION_ANCHOR: Final[str] = "## Answer key"


class CandidatesError(Exception):
    """The candidates file is missing, unreadable, or holds no record with a `pdb_id`."""


# ---------------------------------------------------------------------------------------------------------------
# Stages
# ---------------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Stage:
    """One stage script, by its step number and file."""
    number: int
    path: Path

    @property
    def script(self) -> str:
        return f"scripts/{self.path.name}"

    @property
    def name(self) -> str:
        return self.path.stem


@dataclass
class StageOutcome:
    stage: Stage
    status: int
    message: str = ""

    @property
    def failed(self) -> bool:
        return self.status != 0


@dataclass
class BuildResult:
    kit_id: str
    ran: List[str] = field(default_factory=list)
    skipped: List[str] = field(default_factory=list)
    failure: Optional[StageOutcome] = None
    failures: List[StageOutcome] = field(default_factory=list)


def discover_stages(directory: Path = SCRIPTS_DIR) -> List[Stage]:
    """The kit stage scripts of `directory` in numeric order: every `NN_<slug>.py` except step 1 and this script."""
    stages = []
    for path in sorted(directory.glob("[0-9][0-9]_*.py")):
        match = STAGE_RE.fullmatch(path.name)
        if match and int(match.group("number")) not in NOT_KIT_STAGES:
            stages.append(Stage(int(match.group("number")), path))
    numbers = [stage.number for stage in stages]
    duplicates = sorted({number for number in numbers if numbers.count(number) > 1})
    if duplicates:
        msg = f"more than one stage script for step(s) {', '.join(map(str, duplicates))} in {directory}"
        raise ValueError(msg)
    return stages


_MODULES: Dict[Path, ModuleType] = {}


class _ErrorTail(logging.Handler):
    """Keeps the warnings and errors a stage logs, so that its failure can be reported with its own message."""

    def __init__(self) -> None:
        super().__init__(logging.WARNING)
        self.messages: List[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage())


_TAIL: Final[_ErrorTail] = _ErrorTail()


def _capturing(get_logger_fn: Callable[[str, bool], logging.Logger]) -> Callable[[str, bool], logging.Logger]:
    def wrapper(name: str, verbose: bool) -> logging.Logger:
        logger = get_logger_fn(name, verbose)
        if _TAIL not in logger.handlers:
            logger.addHandler(_TAIL)
        return logger
    return wrapper


def load_module(path: Path) -> ModuleType:
    """Import a script by file name (the names start with digits), once; its logger also reports to this script."""
    path = path.resolve()
    if path not in _MODULES:
        spec = importlib.util.spec_from_file_location(f"baxterlite_stage_{path.stem}", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        if callable(getattr(module, "get_logger", None)):
            module.get_logger = _capturing(module.get_logger)
        _MODULES[path] = module
    return _MODULES[path]


def invoke(stage: Stage, argv: List[str]) -> int:
    """Run one stage, in-process when it has a `main(argv)`, otherwise as a subprocess; return its exit status.

    Whatever the stage prints goes to stderr, so that stdout carries only the verdicts of this script.
    """
    module = load_module(stage.path)
    main_fn = getattr(module, "main", None)
    if callable(main_fn):
        with contextlib.redirect_stdout(sys.stderr):
            try:
                status = main_fn(argv)
            except SystemExit as err:
                status = err.code if isinstance(err.code, int) else 1
        return int(status or 0)
    result = subprocess.run([sys.executable, str(stage.path), *argv], cwd=REPO, capture_output=True, text=True,
                            check=False)
    sys.stderr.write(result.stdout + result.stderr)
    _TAIL.messages.extend(line for line in result.stderr.splitlines() if line.startswith(("ERROR", "WARNING")))
    return result.returncode


def run_stage(stage: Stage, argv: List[str], log: logging.Logger) -> StageOutcome:
    """Run a stage and turn any exception it raises into a failed outcome carrying the exception's message."""
    _TAIL.messages.clear()
    msg = f"running {stage.script} {' '.join(argv)}"
    log.info(msg)
    try:
        status = invoke(stage, argv)
    except Exception as err:
        log.debug(traceback.format_exc())
        message = f"raised {type(err).__name__}: {err}"
        return StageOutcome(stage, 1, message)
    message = _TAIL.messages[-1] if status and _TAIL.messages else ""
    if status and not message:
        message = f"exited with status {status}"
    return StageOutcome(stage, status, message)


def resolve_langs(requested: Optional[Sequence[str]]) -> List[str]:
    """The requested deck languages in canonical order, `all` expanded; empty when none was asked for."""
    chosen = set(requested or [])
    if ALL_LANGS in chosen:
        return list(LANGS)
    return [lang for lang in LANGS if lang in chosen]


def deck_path(kit_dir: Path, lang: str) -> Path:
    return kit_dir / STUDENT_DIR / f"exercise_{lang}.pptx"


def stage_done(stage: Stage, kit_dir: Path, state: Optional[Mapping[str, Any]], langs: Sequence[str]) -> bool:
    """Whether the stage's output is already there: kit.json for step 0, the files for steps 7 and 8, else its block."""
    if stage.number == 0:
        return state is not None
    if state is None:
        return False
    if stage.number == 7:
        return all((kit_dir / name).is_file() for name in (NOTES_FILE, PML_FILE, CXC_FILE))
    if stage.number == 8:
        return all(deck_path(kit_dir, lang).is_file() for lang in langs)
    block = getattr(load_module(stage.path), "BLOCK", None)
    if block is not None:
        return block in state
    return any(entry.get("script") == stage.script for entry in state.get("provenance", []))


def stage_argv(stage: Stage, kit_id: str, root: Path, langs: Sequence[str], force: bool, verbose: bool) -> List[str]:
    """The command line of a stage: step 0 takes the kit id and the root, the others the kit directory."""
    if stage.number == 0:
        argv = [kit_id, "--root", str(root)]
    else:
        argv = [str(root / kit_id)]
    if stage.number == 8:
        for lang in langs:
            argv += ["--lang", lang]
    if force:
        argv.append("--force")
    if verbose:
        argv.append("--verbose")
    return argv


def try_load(kit_dir: Path) -> Optional[Dict[str, Any]]:
    try:
        return kitstate.load(kit_dir)
    except kitstate.KitStateError:
        return None


def record_candidate(kit_dir: Path, candidate: Mapping[str, Any], force: bool, args: argparse.Namespace,
                     log: logging.Logger) -> None:
    """Store the candidate record of step 1 as the `candidate` block, unless one is there already (and no --force)."""
    state = kitstate.load(kit_dir)
    if CANDIDATE_BLOCK in state and not force:
        return
    pdb_id = state["pdb_id"]
    source = candidate.get("url") or f"https://www.rcsb.org/structure/{pdb_id}"
    payload = {"source": source, **{key: value for key, value in candidate.items() if key != "source"}}
    kitstate.record(state, CANDIDATE_BLOCK, payload, SCRIPT, args)
    kitstate.save(kit_dir, state)
    msg = f"{state['kit_id']}: stored the candidate record as the '{CANDIDATE_BLOCK}' block"
    log.info(msg)


def build_kit(kit_id: str, stages: Sequence[Stage], root: Path, langs: Sequence[str], args: argparse.Namespace,
              log: logging.Logger, candidate: Optional[Mapping[str, Any]] = None) -> BuildResult:
    """Run every stage not yet done (every stage with --force); stop at the first failure unless --keep-going."""
    result = BuildResult(kit_id)
    kit_dir = root / kit_id
    for stage in stages:
        state = try_load(kit_dir)
        if stage.number > 0 and state is None:
            message = f"no usable {kitstate.STATE_FILE} in {kit_dir}"
            outcome = StageOutcome(stage, 2, message)
        elif not args.force and stage_done(stage, kit_dir, state, langs):
            result.skipped.append(stage.script)
            msg = f"{kit_id}: {stage.script} already done, skipped"
            log.debug(msg)
            outcome = None
        else:
            outcome = run_stage(stage, stage_argv(stage, kit_id, root, langs, args.force, args.verbose), log)
            result.ran.append(stage.script)
        if outcome is not None and outcome.failed:
            result.failures.append(outcome)
            result.failure = result.failure or outcome
            msg = f"{kit_id}: {stage.script} failed: {outcome.message}"
            log.error(msg)
            if not args.keep_going or stage.number == 0:
                break
            continue
        if stage.number == 0 and candidate is not None:
            try:
                record_candidate(kit_dir, candidate, args.force, args, log)
            except kitstate.KitStateError as err:
                message = f"cannot store the candidate record: {err}"
                outcome = StageOutcome(stage, 2, message)
                result.failures.append(outcome)
                result.failure = result.failure or outcome
                msg = f"{kit_id}: {message}"
                log.error(msg)
                break
    return result


def read_candidates(path: Path, top: Optional[int]) -> List[Dict[str, Any]]:
    """The first `top` records of a step-1 candidates file that have a `pdb_id`, one per PDB id, in file order."""
    try:
        with path.open(encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as err:
        msg = f"no candidates file {path}"
        raise CandidatesError(msg) from err
    except json.JSONDecodeError as err:
        msg = f"{path} is not valid JSON: {err}"
        raise CandidatesError(msg) from err
    if isinstance(data, Mapping):
        data = data.get("candidates", [])
    if not isinstance(data, list):
        msg = f"{path} must hold a list of candidate records"
        raise CandidatesError(msg)
    records: List[Dict[str, Any]] = []
    seen: Set[str] = set()
    for record in data:
        if not isinstance(record, Mapping) or not record.get("pdb_id"):
            continue
        pdb_id = str(record["pdb_id"]).upper()
        if pdb_id in seen:
            continue
        seen.add(pdb_id)
        records.append(dict(record))
        if top is not None and len(records) >= top:
            break
    if not records:
        msg = f"{path} holds no candidate record with a pdb_id"
        raise CandidatesError(msg)
    return records


# ---------------------------------------------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Check:
    """One line of VALIDATION.md: what was checked, whether it held, and what was seen."""
    name: str
    title: str
    passed: bool
    observed: str


@dataclass(frozen=True)
class Caution:
    """A warning of VALIDATION.md: it does not fail the kit, but makes it TENTATIVE."""
    name: str
    title: str
    observed: str


@dataclass
class Validation:
    kit_id: str
    checks: List[Check]
    summary: Dict[str, str] = field(default_factory=dict)
    warnings: List[Caution] = field(default_factory=list)
    location: str = ""

    @property
    def passed(self) -> bool:
        return all(check.passed for check in self.checks)

    @property
    def verdict(self) -> str:
        if not self.passed:
            return FAIL
        return TENTATIVE if self.warnings else PASS

    @property
    def category(self) -> Optional[str]:
        """The warning a TENTATIVE kit is filed under: the first of WARNING_KINDS it has."""
        names = {caution.name for caution in self.warnings}
        return next((kind for kind in WARNING_KINDS if kind in names), None)

    @property
    def count(self) -> str:
        return f"{sum(check.passed for check in self.checks)}/{len(self.checks)}"

    def failed_names(self) -> List[str]:
        return [check.name for check in self.checks if not check.passed]


class CheckFailed(Exception):
    """A check could not even be carried out (missing block, missing file); its message is the observed value."""


def slides_module() -> ModuleType:
    return load_module(SCRIPTS_DIR / "08_student_slides.py")


def block(state: Mapping[str, Any], name: str) -> Mapping[str, Any]:
    payload = state.get(name)
    if not isinstance(payload, Mapping):
        writer = {block_name: script for block_name, script, _ in DRAWN_ON}.get(name, "the script that writes it")
        msg = f"kit.json has no '{name}' block (written by {writer})"
        raise CheckFailed(msg)
    return payload


def read_fasta(path: Path) -> Tuple[List[str], str]:
    """The header lines and the sequence (upper case, no white space) of a FASTA or plain sequence file."""
    if not path.is_file():
        msg = f"no file {path}"
        raise CheckFailed(msg)
    lines = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    headers = [line for line in lines if line.startswith(">")]
    sequence = "".join(line for line in lines if not line.startswith(">")).upper()
    return headers, sequence


def student_fasta(kit_dir: Path, state: Mapping[str, Any]) -> Path:
    relative = (state.get("snv") or {}).get("student_fasta") or DEFAULT_SEQUENCE
    return kit_dir / relative


def reference_cds(state: Mapping[str, Any]) -> str:
    sequence = re.sub(r"\s+", "", str(block(state, "cds").get("sequence") or "")).upper()
    if not sequence:
        msg = "the cds block holds no sequence"
        raise CheckFailed(msg)
    return sequence


def codon_table(state: Mapping[str, Any]) -> int:
    return int(block(state, "cds").get("codon_table") or 11)


def differences(first: str, second: str) -> List[int]:
    """1-based positions at which two equally long strings differ."""
    return [index + 1 for index, (one, two) in enumerate(zip(first, second)) if one != two]


def shown(items: Sequence[str]) -> str:
    more = f" and {len(items) - SHOWN} more" if len(items) > SHOWN else ""
    return ", ".join(items[:SHOWN]) + more


def chosen_entry(state: Mapping[str, Any]) -> Mapping[str, Any]:
    """The ranked step-3 candidate the SNV was designed for."""
    snv = block(state, "snv")
    ranked = block(state, "mutation").get("ranked") or []
    rank = snv.get("candidate_rank")
    if not isinstance(rank, int) or not 1 <= rank <= len(ranked):
        msg = f"snv.candidate_rank {rank!r} is not a rank of the mutation block ({len(ranked)} ranked)"
        raise CheckFailed(msg)
    return ranked[rank - 1]


def split_author(text: Any) -> Tuple[int, str]:
    match = AUTHOR_RE.fullmatch(str(text).strip())
    if not match:
        msg = f"cannot read the author residue number {text!r}"
        raise CheckFailed(msg)
    return int(match.group(1)), match.group(2).upper()


def author_to_uniprot(mapping: Sequence[Mapping[str, Any]], number: int, ins_code: Optional[str]) -> Optional[int]:
    """The UniProt position of a PDB author residue (number + insertion code), read off the step-4 numbering map."""
    icode = (ins_code or "").strip().upper()
    for segment in mapping:
        if segment.get("uniprot") is None:
            continue
        first_uniprot, last_uniprot = segment["uniprot"]
        first, last = (split_author(value) for value in segment["author"])
        if first == last:
            if (number, icode) == first:
                return int(first_uniprot)
            continue
        plain_run = not first[1] and not last[1] and last[0] - first[0] == last_uniprot - first_uniprot
        if not plain_run:
            msg = f"the numbering map segment {dict(segment)} is not a plain run of author numbers"
            raise CheckFailed(msg)
        if not icode and first[0] <= number <= last[0]:
            return int(first_uniprot) + number - first[0]
    return None


def uniprot_to_author(mapping: Sequence[Mapping[str, Any]], position: int) -> Optional[str]:
    for segment in mapping:
        if segment.get("uniprot") is None:
            continue
        first_uniprot, last_uniprot = segment["uniprot"]
        if first_uniprot <= position <= last_uniprot:
            first, _ = (split_author(value) for value in segment["author"])
            if first_uniprot == last_uniprot:
                return f"{first[0]}{first[1]}"
            return str(first[0] + position - first_uniprot)
    return None


def organism_terms(name: Optional[str]) -> List[str]:
    """`Escherichia coli (strain K12)` -> the full name, `Escherichia coli`, `E. coli` and `Escherichia`."""
    if not name:
        return []
    bare = re.sub(r"\s*\(.*?\)", "", name).strip()
    words = bare.split()
    terms = [name.strip(), bare]
    if len(words) >= 2:
        terms += [f"{words[0]} {words[1]}", f"{words[0][0]}. {words[1]}"]
    if words:
        terms.append(words[0])
    return terms


def accession_terms(value: Any) -> List[str]:
    """An accession as given and without its version (`CAA27871.1` -> also `CAA27871`); a location gives its id."""
    if not value or not isinstance(value, str):
        return []
    head = value.split(":")[0].strip()
    return [term for term in {value.strip(), head, head.split(".")[0]} if len(term) >= 4]


def leak_terms(state: Mapping[str, Any]) -> List[Tuple[str, str]]:
    """Every (kind, term) of this kit that the student material must not contain."""
    protein = state.get("protein") or {}
    cds = state.get("cds") or {}
    snv = state.get("snv") or {}
    candidate = state.get(CANDIDATE_BLOCK) or {}
    found: List[Tuple[str, str]] = []
    for name in (protein.get("organism"), cds.get("organism"), candidate.get("organism")):
        found += [("organism", term) for term in organism_terms(name)]
    genes = [*(protein.get("gene_names") or []), cds.get("gene"), candidate.get("gene")]
    found += [("gene name", str(gene)) for gene in genes if gene]
    accessions = [protein.get("accession"), protein.get("requested_accession"), protein.get("entry_name"),
                  cds.get("protein_id"), cds.get("uniprot_accession"), snv.get("uniprot_accession"),
                  candidate.get("uniprot"), *((cds.get("accessions") or {}).values())]
    for value in accessions:
        found += [("accession", term) for term in accession_terms(value)]
    found += [("PDB id", state["pdb_id"]), ("kit id", state["kit_id"])]
    unique: Dict[str, Tuple[str, str]] = {}
    for kind, term in found:
        unique.setdefault(term.lower(), (kind, term))
    return list(unique.values())


def leak_patterns(state: Mapping[str, Any]) -> List[Tuple[str, str, re.Pattern[str]]]:
    """(kind, term, pattern) for the kit's own terms and the forbidden-resource blacklist of step 8."""
    slides = slides_module()
    patterns = [(kind, term, slides.term_pattern(term)) for kind, term in leak_terms(state)]
    blacklist = slides.load_blacklist()
    patterns += [("blacklisted resource", name, pattern) for name, pattern in blacklist.terms + blacklist.patterns]
    return patterns


def find_leaks(text: str, patterns: Sequence[Tuple[str, str, re.Pattern[str]]]) -> List[str]:
    hits = []
    for kind, term, pattern in patterns:
        match = pattern.search(text)
        if match:
            hits.append(f"{match.group(0)!r} ({kind} {term!r})")
    return hits


def structure_path(kit_dir: Path, state: Mapping[str, Any]) -> Path:
    for name in ("ligand", "protein", "mutation"):
        relative = (state.get(name) or {}).get("structure_file")
        if relative and (kit_dir / relative).is_file():
            return kit_dir / relative
    msg = f"no structure file in {kit_dir / 'work'} (ligand.structure_file)"
    raise CheckFailed(msg)


def residue_names(structure: gemmi.Structure, chain: str, number: Optional[str]) -> Set[str]:
    """Names of the residues of the first model at PDB author chain `chain` and number (with insertion code)."""
    if number is None:
        return {residue.name for model_chain in structure[0] if model_chain.name == chain for residue in model_chain}
    num, icode = split_author(number)
    names = set()
    for model_chain in structure[0]:
        if model_chain.name != chain:
            continue
        for residue in model_chain:
            if residue.seqid.num == num and residue.seqid.icode.strip().upper() == icode:
                names.add(residue.name)
    return names


# ---------------------------------------------------------------------------------------------------------------
# The checks
# ---------------------------------------------------------------------------------------------------------------

def check_blocks(kit_dir: Path, state: Mapping[str, Any]) -> str:
    problems = []
    for name, writer, fields in DRAWN_ON:
        payload = state.get(name)
        if not isinstance(payload, Mapping) or not payload:
            problems.append(f"'{name}' missing (run {writer})")
            continue
        empty = [key for key in fields if payload.get(key) in (None, "", [], {})]
        if empty:
            problems.append(f"'{name}' lacks {', '.join(empty)} (re-run {writer} --force)")
    if problems:
        msg = "; ".join(problems)
        raise CheckFailed(msg)
    return f"present: {', '.join(name for name, _, _ in DRAWN_ON)}"


def check_reference_translation(kit_dir: Path, state: Mapping[str, Any]) -> str:
    cds = block(state, "cds")
    protein = block(state, "protein")
    reference = reference_cds(state)
    table = codon_table(state)
    offset = int((cds.get("translation_check") or {}).get("codon_offset") or 0)
    uniprot = str(protein.get("uniprot_sequence") or "")
    if len(reference) % 3:
        msg = f"the reference CDS is {len(reference)} nt long, not a whole number of codons"
        raise CheckFailed(msg)
    expected = {0: uniprot, 1: "M" + uniprot, -1: uniprot[1:]}.get(offset)
    translation = translate(reference, table)
    recorded = (cds.get("translation_check") or {}).get("passed")
    observed = (f"{len(reference)} nt translate under table {table} to {len(translation)} aa; UniProt "
                f"{protein.get('accession')} has {len(uniprot)} aa, codon offset {offset}; recorded flag {recorded}")
    if translation != expected:
        mismatches = [f"{position}" for position in differences(translation, expected or "")]
        msg = f"{observed}; translation differs at residue(s) {shown(mismatches) or 'beyond the shorter end'}"
        raise CheckFailed(msg)
    reference_file = kit_dir / str(cds.get("fasta") or "")
    if cds.get("fasta") and reference_file.is_file() and read_fasta(reference_file)[1] != reference:
        msg = f"{observed}; but {cds['fasta']} does not hold the sequence of the cds block"
        raise CheckFailed(msg)
    return f"{observed}: identical"


def check_nucleotide_change(kit_dir: Path, state: Mapping[str, Any]) -> str:
    snv = block(state, "snv")
    reference = reference_cds(state)
    _, student = read_fasta(student_fasta(kit_dir, state))
    recorded = f"c.{snv.get('cds_position')}{snv.get('ref_base')}>{snv.get('alt_base')}"
    if len(student) != len(reference):
        msg = f"the student sequence is {len(student)} nt, the reference CDS {len(reference)} nt; recorded {recorded}"
        raise CheckFailed(msg)
    diffs = differences(reference, student)
    seen = [f"c.{pos}{reference[pos - 1]}>{student[pos - 1]}" for pos in diffs]
    observed = f"{len(diffs)} difference(s){': ' + shown(seen) if seen else ''}; recorded {recorded}"
    if seen != [recorded]:
        raise CheckFailed(observed)
    return observed


def check_protein_change(kit_dir: Path, state: Mapping[str, Any]) -> str:
    snv = block(state, "snv")
    replacement = chosen_entry(state)["replacement"]
    reference = reference_cds(state)
    _, student = read_fasta(student_fasta(kit_dir, state))
    if len(student) != len(reference) or len(student) % 3:
        msg = f"the student sequence ({len(student)} nt) cannot be translated codon for codon against the reference"
        raise CheckFailed(msg)
    table = codon_table(state)
    before, after = translate(reference, table), translate(student, table)
    codons = differences(before, after)
    seen = [f"codon {number} {before[number - 1]}>{after[number - 1]}" for number in codons]
    intended = f"codon {snv.get('codon_number')} {replacement['from_letter']}>{replacement['letter']}"
    observed = (f"{len(codons)} residue change(s){': ' + shown(seen) if seen else ' (synonymous or none)'}; "
                f"intended {intended} ({snv.get('p_notation')}, {snv.get('p_numbering')})")
    if seen != [intended]:
        raise CheckFailed(observed)
    return observed


def mutated_codon(kit_dir: Path, state: Mapping[str, Any]) -> Tuple[int, str]:
    """The codon the student sequence actually changes, when it changes exactly one; else the recorded codon."""
    snv = block(state, "snv")
    try:
        reference = reference_cds(state)
        _, student = read_fasta(student_fasta(kit_dir, state))
        if len(student) == len(reference) and not len(student) % 3:
            table = codon_table(state)
            codons = differences(translate(reference, table), translate(student, table))
            if len(codons) == 1:
                return codons[0], "changed by the student sequence"
    except CheckFailed:
        pass
    return int(snv["codon_number"]), "recorded in snv.codon_number (the student sequence does not change one codon)"


def check_interface(kit_dir: Path, state: Mapping[str, Any]) -> str:
    """Compare in UniProt numbering: the mutated codon converted through the codon offset, the interface residues
    (PDB author numbers) through the step-4 numbering map."""
    protein = block(state, "protein")
    ligand = block(state, "ligand")
    cds = block(state, "cds")
    mapping = protein.get("mapping") or []
    accession = protein.get("accession")
    offset = int((cds.get("translation_check") or {}).get("codon_offset") or 0)
    codon, origin = mutated_codon(kit_dir, state)
    position = codon - offset
    target_chain = ligand.get("target_chain")
    if target_chain and protein.get("chain") and target_chain != protein["chain"]:
        msg = (f"the interface is listed for chain {target_chain}, the numbering map is for chain "
               f"{protein['chain']}")
        raise CheckFailed(msg)
    interface: Dict[int, str] = {}
    unmapped = []
    for row in ligand.get("interface") or []:
        author = f"{row['auth_seq_id']}{row.get('auth_ins_code') or ''}"
        uniprot = author_to_uniprot(mapping, int(row["auth_seq_id"]), row.get("auth_ins_code"))
        if uniprot is None:
            unmapped.append(author)
        else:
            interface[uniprot] = author
    listed = ", ".join(f"{uniprot} (author {author})" for uniprot, author in sorted(interface.items()))
    author = uniprot_to_author(mapping, position)
    observed = (f"numbering: UniProt {accession}; mutated residue: codon {codon} ({origin}) = UniProt {position}"
                f"{f' = author {author}' if author else ' (not in the numbering map)'}; interface: {listed or 'none'}"
                f"{f'; author numbers not in the map: {shown(unmapped)}' if unmapped else ''}")
    if position not in interface:
        raise CheckFailed(observed)
    return observed


def check_fasta_leak(kit_dir: Path, state: Mapping[str, Any]) -> str:
    path = student_fasta(kit_dir, state)
    headers, _ = read_fasta(path)
    if len(headers) > 1:
        msg = f"{path.name} holds {len(headers)} records; the student file must hold one"
        raise CheckFailed(msg)
    shown_header = headers[0] if headers else "(no header)"
    hits = find_leaks(" ".join(headers), leak_patterns(state))
    if hits:
        msg = f"header {shown_header!r} contains {shown(hits)}"
        raise CheckFailed(msg)
    return f"header {shown_header!r}: none of {len(leak_terms(state))} kit terms nor the blacklist"


def present_decks(kit_dir: Path) -> List[Path]:
    directory = kit_dir / STUDENT_DIR
    return sorted(path for path in directory.glob("exercise_*.pptx") if DECK_RE.fullmatch(path.name))


def check_deck_leak(kit_dir: Path, state: Mapping[str, Any]) -> str:
    """Every text of every deck on disk; a practice deck may name the PDB id in its Task 4 statement only."""
    slides = slides_module()
    decks = present_decks(kit_dir)
    if not decks:
        msg = f"no exercise_<lang>.pptx deck in {kit_dir / STUDENT_DIR}"
        raise CheckFailed(msg)
    patterns = leak_patterns(state)
    values = {"code": kitstate.exercise_code(state["kit_id"]), "file": student_fasta(kit_dir, state).name,
              "pdb": state["pdb_id"]}
    hits = []
    modes = []
    for path in decks:
        try:
            prs = Presentation(str(path))
        except Exception as err:
            hits.append(f"{path.name}: cannot be opened ({type(err).__name__})")
            continue
        lang = DECK_RE.fullmatch(path.name).group("lang")
        mode = slides.deck_mode(prs)
        modes.append(f"{path.name} ({mode})")
        exempt = slides.exempt_texts(slides.load_strings(lang), mode, values) if lang in LANGS else []
        for where, text in slides.deck_texts(prs):
            for allowed in exempt:
                text = text.replace(allowed, "\n")
            hits += [f"{path.name} {where}: {hit}" for hit in find_leaks(text, patterns)]
    if hits:
        msg = shown(hits)
        raise CheckFailed(msg)
    return f"clean: {', '.join(modes)}"


def nonempty_file(path: Path) -> bool:
    return path.is_file() and bool(path.read_bytes().strip())


def check_teacher_document(kit_dir: Path, state: Mapping[str, Any]) -> str:
    path = kit_dir / NOTES_FILE
    if not nonempty_file(path):
        msg = f"{NOTES_FILE} {'is empty' if path.is_file() else 'is missing'} (run scripts/07_teacher_notes.py)"
        raise CheckFailed(msg)
    return f"{NOTES_FILE}, {path.stat().st_size} bytes"


def check_visualisation_scripts(kit_dir: Path, state: Mapping[str, Any]) -> str:
    seen = []
    problems = []
    for name in (PML_FILE, CXC_FILE):
        path = kit_dir / name
        if nonempty_file(path):
            seen.append(f"{name}, {path.stat().st_size} bytes")
        else:
            problems.append(f"{name} {'is empty' if path.is_file() else 'is missing'}")
    if problems:
        msg = f"{'; '.join(problems)} (run scripts/07_teacher_notes.py)"
        raise CheckFailed(msg)
    return "; ".join(seen)


def check_decks(kit_dir: Path, state: Mapping[str, Any], langs: Sequence[str]) -> str:
    """The requested decks (every deck present when none was requested) exist, open, and have slides."""
    paths = [deck_path(kit_dir, lang) for lang in langs] if langs else present_decks(kit_dir)
    if not paths:
        msg = f"no exercise_<lang>.pptx deck in {kit_dir / STUDENT_DIR} (run scripts/08_student_slides.py)"
        raise CheckFailed(msg)
    seen = []
    problems = []
    for path in paths:
        if not path.is_file():
            problems.append(f"{path.name} is missing")
            continue
        if not path.stat().st_size:
            problems.append(f"{path.name} is empty")
            continue
        try:
            count = len(Presentation(str(path)).slides)
        except Exception as err:
            problems.append(f"{path.name} is not a slide deck ({type(err).__name__})")
            continue
        if not count:
            problems.append(f"{path.name} has no slides")
        else:
            seen.append(f"{path.name} ({count} slides)")
    if problems:
        msg = "; ".join(problems + seen)
        raise CheckFailed(msg)
    return ", ".join(seen)


def check_visualisation_residues(kit_dir: Path, state: Mapping[str, Any]) -> str:
    """The residues the PyMOL and ChimeraX scripts select, looked up in the structure by PDB author numbering, which
    is what both programs read from an mmCIF entry."""
    ligand = block(state, "ligand")
    expected_mutated = chosen_entry(state)["residue"]["name"]
    expected_ligand = ligand["chosen"]["id"]
    structure = gemmi.read_structure(str(structure_path(kit_dir, state)))
    specs = [(PML_FILE, PML_MUTATED_RE, PML_LIGAND_RE), (CXC_FILE, CXC_MUTATED_RE, CXC_LIGAND_RE)]
    seen = []
    problems = []
    for name, mutated_re, ligand_re in specs:
        path = kit_dir / name
        if not path.is_file():
            problems.append(f"{name} is missing")
            continue
        text = path.read_text(encoding="utf-8")
        mutated, lig = mutated_re.search(text), ligand_re.search(text)
        if not mutated or not lig:
            problems.append(f"{name} selects no {'mutated residue' if not mutated else 'ligand'}")
            continue
        selections = [("mutated", mutated.group(1), mutated.group(2), expected_mutated),
                      ("ligand", lig.group(1), lig.group(2), expected_ligand)]
        for role, chain, number, expected in selections:
            names = residue_names(structure, chain, number)
            where = f"{chain}:{number}" if number is not None else f"chain {chain}"
            if role == "ligand" and number is None:
                ok = bool(names)
            else:
                ok = expected in names
            text_seen = f"{name} {role} {where} = {'/'.join(sorted(names)) or 'absent'} (expected {expected})"
            (seen if ok else problems).append(text_seen)
    if problems:
        msg = "; ".join(problems)
        raise CheckFailed(msg)
    return "; ".join(seen)


def span(first: Any, last: Any) -> str:
    return f"{first}" if str(first) == str(last) else f"{first}–{last}"


def numbering_warning(state: Mapping[str, Any]) -> Optional[Caution]:
    """A warning when, in any run of the step-4 numbering map that is in UniProt, the PDB author numbers are not the
    UniProt positions; runs not in UniProt (expression tags) have no reference number and are left out."""
    protein = state.get("protein") or {}
    runs = [segment for segment in protein.get("mapping") or [] if segment.get("uniprot") is not None]
    differing = []
    for segment in runs:
        first_author, last_author = (str(value) for value in segment["author"])
        first_uniprot, last_uniprot = (str(value) for value in segment["uniprot"])
        if (first_author, last_author) != (first_uniprot, last_uniprot):
            differing.append(f"author {span(first_author, last_author)} = UniProt {span(first_uniprot, last_uniprot)}")
    if not differing:
        return None
    numbering = (state.get("snv") or {}).get("numbering") or {}
    mutated = ""
    if numbering.get("author_residue") is not None:
        same = " (the same number in all three)" if numbering.get("author_equals_uniprot") else ""
        mutated = (f"; mutated residue: author {numbering['author_residue']} = UniProt "
                   f"{numbering.get('uniprot_position')} = codon {numbering.get('cds_codon')}{same}")
    observed = (f"chain {protein.get('chain')}: the PDB author numbers differ from the positions in UniProt "
                f"{protein.get('accession')} in {len(differing)} of {len(runs)} run(s) of the numbering map: "
                f"{shown(differing)}{mutated}. Residue numbers taken from the structure (viewer, teacher notes, "
                f"literature) and from the translated sequence will not agree; review the kit before use")
    return Caution(NUMBERING_PROBLEM, NUMBERING_TITLE, observed)


def fetch_function_comments(accession: str, cache_dir: Optional[Path] = DEFAULT_CACHE) -> Dict[str, List[str]]:
    """The texts of the FUNCTION and CAUTION comments of a UniProtKB entry, keyed by comment type, from
    `<cache_dir>/uniprot/function/<ACC>.json` or from the REST API."""
    cache = ResponseCache(cache_dir, namespace=UNIPROT_NAMESPACE)
    texts = cache.get(FUNCTION_CACHE_KIND, accession)
    if texts is not None:
        return texts
    params = {"fields": "cc_function,cc_caution"}
    response = requests.get(f"{UNIPROT_REST}/{accession}.json", params=params, timeout=HTTP_TIMEOUT)
    response.raise_for_status()
    texts = {FUNCTION_COMMENT: [], CAUTION_COMMENT: []}
    for comment in response.json().get("comments") or []:
        kind = comment.get("commentType")
        if kind in texts:
            texts[kind] += [str(text["value"]).strip() for text in comment.get("texts") or [] if text.get("value")]
    cache.put(FUNCTION_CACHE_KIND, accession, texts)
    return texts


def function_section(accession: str, texts: Mapping[str, Sequence[str]]) -> str:
    """The teacher-notes section quoting what the Function section of the UniProt entry says."""
    link = f"[{accession}]({UNIPROT_ENTRY}/{accession}/entry)"
    lines = [FUNCTION_START, "## UniProt function annotation", "",
             f"What the *Function* section of UniProt {link} says, the first place a student looks for the role of "
             f"the gene product (Task 2).", ""]
    functions = texts.get(FUNCTION_COMMENT) or []
    if functions:
        for text in functions:
            lines += [f"> {text}", ""]
    else:
        lines += ["**None.** UniProt has no Function annotation for this entry: the student will find no coherent "
                  "description of the protein's role there and has to infer it from the protein name, the "
                  "homologues, the domains or the literature. Grade Task 2 accordingly.", ""]
    for text in texts.get(CAUTION_COMMENT) or []:
        lines += [f"**Caution** (shown in the same section): {text}", ""]
    lines.append(FUNCTION_END)
    return "\n".join(lines) + "\n\n"


def write_function_notes(kit_dir: Path, accession: str, texts: Mapping[str, Sequence[str]]) -> Optional[Path]:
    """Put the UniProt function section into the teacher notes, replacing the one an earlier run wrote."""
    path = kit_dir / NOTES_FILE
    if not path.is_file():
        return None
    notes = FUNCTION_SECTION_RE.sub("", path.read_text(encoding="utf-8"))
    section = function_section(accession, texts)
    at = notes.find(f"\n{FUNCTION_ANCHOR}\n")
    if at < 0:
        notes = notes.rstrip("\n") + "\n\n" + section
    else:
        notes = notes[:at + 1] + section + notes[at + 1:]
    path.write_text(notes.rstrip("\n") + "\n", encoding="utf-8")
    return path


def function_warning(kit_dir: Path, state: Mapping[str, Any], log: logging.Logger) -> Optional[Caution]:
    """A warning when the UniProt entry has no Function annotation; its Function and Caution texts go into the
    teacher notes either way. When UniProt cannot be reached the warning is not given, and the log says so."""
    accession = (state.get("protein") or {}).get("accession")
    if not accession:
        observed = "the protein block names no UniProt accession, so there is no Function annotation to look up"
        return Caution(MISSING_FUNCTION, FUNCTION_TITLE, observed)
    try:
        texts = fetch_function_comments(accession)
    except (requests.RequestException, ValueError) as err:
        msg = f"{state['kit_id']}: cannot fetch the UniProt function annotation of {accession}: {err}"
        log.warning(msg)
        return None
    write_function_notes(kit_dir, accession, texts)
    if texts.get(FUNCTION_COMMENT):
        return None
    cautions = texts.get(CAUTION_COMMENT) or []
    shown_cautions = f"; its Function section shows only the caution {' '.join(cautions)!r}" if cautions else ""
    observed = (f"UniProt {accession} has no Function annotation{shown_cautions}. A student looking up the role of "
                f"the gene product finds no coherent description there; see the UniProt function annotation in "
                f"{NOTES_FILE}")
    return Caution(MISSING_FUNCTION, FUNCTION_TITLE, observed)


def target_subchains(structure: gemmi.Structure, label_asym_id: str) -> List[str]:
    """The label_asym_ids of every copy of the entity that holds `label_asym_id`."""
    for entity in structure.entities:
        if label_asym_id in entity.subchains:
            return list(entity.subchains)
    return [label_asym_id]


def chains_warning(kit_dir: Path, state: Mapping[str, Any]) -> Optional[Caution]:
    """A warning when the first model of the structure holds more than one copy of the target protein; it lists
    the copies the chosen ligand contacts, since each of them may show the ligand bound."""
    ligand = block(state, "ligand")
    protein = state.get("protein") or {}
    label_asym_id = (ligand.get("target_entity") or {}).get("label_asym_id") or protein.get("label_asym_id")
    if not label_asym_id:
        return None
    structure = gemmi.read_structure(str(structure_path(kit_dir, state)))
    model = structure[0]
    subchains = set(target_subchains(structure, label_asym_id))
    copies = sorted({chain.name for chain in model for residue in chain if residue.subchain in subchains})
    if len(copies) < 2:
        return None
    chosen = ligand.get("chosen") or {}
    cutoff = float(ligand.get("cutoff_angstrom") or 4.5)
    bound: Set[str] = set()
    if chosen.get("entity_type") == "non-polymer" and chosen.get("id"):
        # No crystal cell: only contacts within the deposited model count, not those with symmetry mates.
        search = gemmi.NeighborSearch(model, gemmi.UnitCell(), 6).populate()
        for chain in model:
            for residue in chain:
                if residue.name != chosen["id"]:
                    continue
                for atom in residue:
                    for mark in search.find_atoms(atom.pos, "\0", radius=cutoff):
                        cra = mark.to_cra(model)
                        if cra.residue.subchain in subchains:
                            bound.add(cra.chain.name)
    with_ligand = (f"; ligand {chosen['id']} is bound to chain(s) {', '.join(sorted(bound))}" if bound else "")
    observed = (f"the structure holds {len(copies)} copies of the target protein (chains {', '.join(copies)})"
                f"{with_ligand}; the kit uses chain {ligand.get('target_chain') or protein.get('chain')}. A student "
                f"opening the entry may not know which copy and which ligand to look at")
    return Caution(MULTIPLE_CHAINS, CHAINS_TITLE, observed)


def kit_warnings(kit_dir: Path, state: Mapping[str, Any], log: logging.Logger) -> List[Caution]:
    """The warnings of a kit in the order of WARNING_KINDS; a warning that cannot be checked is logged and left out."""
    found: List[Caution] = []
    funcs: Tuple[Callable[[], Optional[Caution]], ...] = (lambda: numbering_warning(state),
                                                          lambda: function_warning(kit_dir, state, log),
                                                          lambda: chains_warning(kit_dir, state))
    for kind, func in zip(WARNING_KINDS, funcs):
        try:
            caution = func()
        except Exception as err:
            msg = f"{state['kit_id']}: the {kind} warning could not be checked: {type(err).__name__}: {err}"
            log.warning(msg)
            continue
        if caution is not None:
            found.append(caution)
    return found


CHECKS: Final[Tuple[Tuple[str, str], ...]] = (
    ("blocks", "kit.json blocks the teacher notes and decks draw on are present and non-empty"),
    ("reference_translation", "reference CDS still translates to the protein sequence (rechecked)"),
    ("nucleotide_change", "student sequence differs from the reference CDS at exactly the recorded position"),
    ("protein_change", "its translation differs at exactly the intended residue, to the intended amino acid"),
    ("ligand_interface", "the mutated residue is on the recorded ligand interface (UniProt numbering)"),
    ("fasta_leak", "student FASTA header names no organism, gene, accession, PDB id or blacklisted resource"),
    ("deck_leak", "no deck names the organism, gene, an accession, the PDB id or a blacklisted resource"),
    ("teacher_document", "teacher notes exist and are non-empty"),
    ("visualisation_scripts", "PyMOL and ChimeraX scripts exist and are non-empty"),
    ("decks", "every requested deck exists and is non-empty"),
    ("visualisation_residues", "residues selected by the visualisation scripts exist in the structure, as named"))


def run_check(name: str, title: str, func: Callable[[], str]) -> Check:
    try:
        return Check(name, title, True, func())
    except CheckFailed as err:
        return Check(name, title, False, str(err))
    except Exception as err:
        message = f"could not be checked: {type(err).__name__}: {err}"
        return Check(name, title, False, message)


def validate_kit(kit_dir: Path, langs: Sequence[str] = ()) -> Validation:
    """Every check of the validation pass on one kit; each one is a line of VALIDATION.md."""
    kit_id = kit_dir.name
    try:
        state = kitstate.load(kit_dir)
    except kitstate.KitStateError as err:
        title = "kit.json exists and follows the schema"
        return Validation(kit_id, [Check("kit_state", title, False, str(err))])
    funcs: Dict[str, Callable[[], str]] = {
        "blocks": lambda: check_blocks(kit_dir, state),
        "reference_translation": lambda: check_reference_translation(kit_dir, state),
        "nucleotide_change": lambda: check_nucleotide_change(kit_dir, state),
        "protein_change": lambda: check_protein_change(kit_dir, state),
        "ligand_interface": lambda: check_interface(kit_dir, state),
        "fasta_leak": lambda: check_fasta_leak(kit_dir, state),
        "deck_leak": lambda: check_deck_leak(kit_dir, state),
        "teacher_document": lambda: check_teacher_document(kit_dir, state),
        "visualisation_scripts": lambda: check_visualisation_scripts(kit_dir, state),
        "decks": lambda: check_decks(kit_dir, state, langs),
        "visualisation_residues": lambda: check_visualisation_residues(kit_dir, state)}
    checks = [run_check(name, title, funcs[name]) for name, title in CHECKS]
    warnings = kit_warnings(kit_dir, state, logging.getLogger(LOGGER_NAME))
    return Validation(state["kit_id"], checks, kit_summary(kit_dir, state), warnings)


def kit_summary(kit_dir: Path, state: Mapping[str, Any]) -> Dict[str, str]:
    """The facts kits/index.md shows for a kit."""
    snv = state.get("snv") or {}
    protein = state.get("protein") or {}
    chosen = (state.get("ligand") or {}).get("chosen") or {}
    candidate = state.get(CANDIDATE_BLOCK) or {}
    genes = [*(protein.get("gene_names") or []), (state.get("cds") or {}).get("gene"), candidate.get("gene")]
    organism = protein.get("organism") or candidate.get("organism") or "—"
    change = snv.get("p_notation") or "—"
    return {"change": change, "ligand": chosen.get("id") or "—", "organism": organism,
            "gene": next((gene for gene in genes if gene), "—"),
            "decks": " ".join(DECK_RE.fullmatch(path.name).group("lang") for path in present_decks(kit_dir)) or "—",
            "code": kitstate.exercise_code(state["kit_id"])}


# ---------------------------------------------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------------------------------------------

def build_check(build: Optional[BuildResult]) -> Optional[Check]:
    """The build itself as the first line of VALIDATION.md, when this run built the kit."""
    if build is None:
        return None
    title = "every stage script ran without error"
    if build.failures:
        failed = "; ".join(f"{outcome.stage.script}: {outcome.message}" for outcome in build.failures)
        return Check("build", title, False, failed)
    observed = f"ran {len(build.ran)} ({', '.join(build.ran) or 'none'}), skipped {len(build.skipped)} as done"
    return Check("build", title, True, observed)


def validation_markdown(validation: Validation, timestamp: str) -> str:
    code = validation.summary.get("code")
    warned = f", {len(validation.warnings)} warning(s)" if validation.warnings else ""
    filed = f" Filed under `{validation.location}/`." if validation.location else ""
    lines = [f"# Validation of kit {validation.kit_id}", "",
             f"Checked {timestamp} by `{SCRIPT}` {__version__}"
             f"{f'; exercise code {code}' if code else ''}.", "",
             f"**Verdict: {validation.verdict}** — {validation.count} checks passed{warned}.{filed}", "",
             "Each line: `[x]` passed or `[ ]` failed, the check, and what was observed.", ""]
    for check in validation.checks:
        mark = "x" if check.passed else " "
        state = "pass" if check.passed else "FAIL"
        lines.append(f"- [{mark}] **{check.name}** ({state}) — {check.title}. Observed: {check.observed}")
    if validation.warnings:
        lines += ["", "## Warnings", "",
                  "A warning does not fail the kit, but makes it TENTATIVE: it needs a teacher's review before use.",
                  ""]
        for caution in validation.warnings:
            lines.append(f"- [!] **{caution.name}** (WARNING) — expected: {caution.title}. Observed: "
                         f"{caution.observed}")
    return "\n".join(lines) + "\n"


def write_validation(kit_dir: Path, validation: Validation, timestamp: str) -> Optional[Path]:
    if not kit_dir.is_dir():
        return None
    path = kit_dir / VALIDATION_FILE
    path.write_text(validation_markdown(validation, timestamp), encoding="utf-8")
    return path


def verdict_line(validation: Validation, build: Optional[BuildResult]) -> str:
    line = f"{validation.kit_id}: {validation.verdict}, {validation.count} checks passed"
    failed = validation.failed_names()
    if build is not None and build.failure is not None:
        line += f"; build stopped at {build.failure.stage.script} ({build.failure.message})"
    elif failed:
        line += f"; failed: {', '.join(failed)}"
    if validation.warnings:
        line += f"; warning: {', '.join(caution.name for caution in validation.warnings)}"
    if validation.location:
        line += f"; filed under {validation.location}/"
    return line


def cell(text: Any) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def index_row(validation: Validation, timestamp: str) -> Dict[str, str]:
    summary = validation.summary
    failed = [check for check in validation.checks if not check.passed]
    problem = f"{failed[0].name}: {failed[0].observed}" if failed else ""
    if not problem and validation.warnings:
        problem = f"warning {validation.warnings[0].name}: {validation.warnings[0].observed}"
    if len(problem) > 120:
        problem = problem[:117] + "..."
    directory = f"{validation.location}/" if validation.location else ""
    return {"kit": f"[{validation.kit_id}]({directory}{validation.kit_id}/{VALIDATION_FILE})",
            "verdict": validation.verdict, "checks": validation.count,
            "change": summary.get("change", "—"), "ligand": summary.get("ligand", "—"),
            "organism": summary.get("organism", "—"), "gene": summary.get("gene", "—"),
            "decks": summary.get("decks", "—"), "problem": problem or "—", "validated (UTC)": timestamp}


def row_kit_id(first_cell: str) -> str:
    match = re.fullmatch(r"\[(?P<id>[^\]]+)\]\(.*\)", first_cell.strip())
    return match.group("id") if match else first_cell.strip()


def read_index(path: Path) -> Dict[str, List[str]]:
    """Existing rows of kits/index.md, keyed by kit id."""
    rows: Dict[str, List[str]] = {}
    if not path.is_file():
        return rows
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|") or set(line) <= set("|- "):
            continue
        cells = [part.strip() for part in re.split(r"(?<!\\)\|", line.strip())[1:-1]]
        if not cells or cells[0] == INDEX_HEADER[0]:
            continue
        rows[row_kit_id(cells[0])] = cells
    return rows


def update_index(root: Path, validations: Sequence[Validation], timestamp: str) -> Path:
    """Replace or add one row per validated kit in `<root>/index.md`, sorted by kit id."""
    path = root / INDEX_FILE
    rows = read_index(path)
    for validation in validations:
        row = index_row(validation, timestamp)
        rows[validation.kit_id] = [cell(row[key]) for key in INDEX_HEADER]
    lines = [f"| {' | '.join(INDEX_HEADER)} |", f"|{'|'.join('---' for _ in INDEX_HEADER)}|"]
    lines += [f"| {' | '.join(rows[kit_id])} |" for kit_id in sorted(rows)]
    root.mkdir(parents=True, exist_ok=True)
    path.write_text(INDEX_INTRO + "\n".join(lines) + "\n", encoding="utf-8")
    return path


# ---------------------------------------------------------------------------------------------------------------
# Filing kits by verdict
# ---------------------------------------------------------------------------------------------------------------

def filed_copies(root: Path, kit_id: str) -> List[Path]:
    """The copies of a kit under `<root>/tentative/<warning>/`, `<root>/failed/`, and `<root>/tentative/` (where
    TENTATIVE kits were filed before the warnings had their own directories)."""
    dirs = [root / TENTATIVE_DIR / kind for kind in WARNING_KINDS] + [root / FAILED_DIR, root / TENTATIVE_DIR]
    return [directory / kit_id for directory in dirs if (directory / kit_id).is_dir()]


def unfile_kit(root: Path, kit_id: str, log: logging.Logger) -> Path:
    """Move a filed kit back to `<root>/<KIT_ID>`, where the stage scripts expect it."""
    kit_dir = root / kit_id
    copies = filed_copies(root, kit_id)
    if kit_dir.exists():
        for copy in copies:
            msg = f"{kit_id}: {kit_dir} is used; the older copy {copy} is left where it is"
            log.warning(msg)
        return kit_dir
    if copies:
        shutil.move(str(copies[0]), str(kit_dir))
        msg = f"{kit_id}: moved {copies[0]} back to {kit_dir}"
        log.info(msg)
        for copy in copies[1:]:
            msg = f"{kit_id}: the older copy {copy} is left where it is"
            log.warning(msg)
    return kit_dir


def file_kit(root: Path, kit_id: str, verdict: str, log: logging.Logger, category: Optional[str] = None) -> Path:
    """Move `<root>/<KIT_ID>` to the directory of its verdict (for a TENTATIVE kit, the subdirectory of its warning
    `category`) and return where the kit now is."""
    kit_dir = root / kit_id
    tentative = Path(TENTATIVE_DIR, category) if category else Path(TENTATIVE_DIR)
    subdir = {TENTATIVE: tentative, FAIL: Path(FAILED_DIR)}.get(verdict)
    if subdir is None or not kit_dir.is_dir():
        return kit_dir
    destination = root / subdir / kit_id
    if destination.exists():
        msg = f"{kit_id}: cannot file the {verdict} kit under {destination.parent}: {destination} already exists"
        log.error(msg)
        return kit_dir
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(kit_dir), str(destination))
    msg = f"{kit_id}: {verdict}, moved to {destination}"
    log.info(msg)
    return destination


# ---------------------------------------------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------------------------------------------

def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build whole exercise kits from a PDB id or a candidates file, and "
                                                 "validate each kit as a whole.")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--pdb", metavar="ID", help="build (or validate) the kit of one PDB entry")
    source.add_argument("--from-candidates", type=Path, metavar="FILE",
                        help="build a kit for each record of a candidates.json from scripts/01_find_candidates.py")
    parser.add_argument("--top", type=int, metavar="N", help="with --from-candidates: only the first N records")
    parser.add_argument("--lang", action="append", choices=[*LANGS, ALL_LANGS], metavar="LANG",
                        help=f"deck language, repeatable, passed to step 8: {', '.join(LANGS)} or {ALL_LANGS} "
                             f"(default {DEFAULT_LANG}; with --validate-only, every deck present)")
    parser.add_argument("--root", type=Path, default=Path("kits"), help="directory holding all kits (default: kits)")
    parser.add_argument("--force", action="store_true",
                        help="re-run every stage with --force: a fresh kit.json and every block and file recomputed")
    parser.add_argument("--keep-going", action="store_true",
                        help="after a failed stage, still run the later stages of the same kit")
    parser.add_argument("--validate-only", action="store_true", help="run no stage; only validate existing kits")
    parser.add_argument("--verbose", action="store_true", help="log every stage skipped, and pass --verbose on")
    args = parser.parse_args(argv)
    if args.top is not None and args.from_candidates is None:
        parser.error("--top needs --from-candidates")
    if args.top is not None and args.top < 1:
        parser.error("--top must be at least 1")
    return args


def kit_jobs(args: argparse.Namespace) -> List[Tuple[str, Optional[Dict[str, Any]]]]:
    """(kit id, candidate record or None) for every kit this run is about."""
    if args.pdb:
        return [(kitstate.normalise_kit_id(args.pdb), None)]
    records = read_candidates(args.from_candidates, args.top)
    return [(kitstate.normalise_pdb_id(str(record["pdb_id"])), record) for record in records]


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    log = get_logger(LOGGER_NAME, args.verbose)
    try:
        jobs = kit_jobs(args)
        stages = [] if args.validate_only else discover_stages()
    except (CandidatesError, kitstate.KitIdError, ValueError) as err:
        log.error(str(err))
        return 2
    requested = resolve_langs(args.lang)
    build_langs = requested or [DEFAULT_LANG]
    validations = []
    for kit_id, candidate in jobs:
        kit_dir = unfile_kit(args.root, kit_id, log)
        build = None
        if not args.validate_only:
            build = build_kit(kit_id, stages, args.root, build_langs, args, log, candidate)
        validation = validate_kit(kit_dir, build_langs if build is not None else requested)
        validation.kit_id = kit_id
        extra = build_check(build)
        if extra is not None:
            validation.checks.insert(0, extra)
        kit_dir = file_kit(args.root, kit_id, validation.verdict, log, validation.category)
        if kit_dir.parent != args.root:
            validation.location = kit_dir.parent.relative_to(args.root).as_posix()
        timestamp = kitstate.utc_now()
        write_validation(kit_dir, validation, timestamp)
        validations.append(validation)
        print(verdict_line(validation, build), flush=True)
    index = update_index(args.root, validations, kitstate.utc_now())
    passed = sum(validation.passed for validation in validations)
    tentative = [validation.category for validation in validations if validation.verdict == TENTATIVE]
    breakdown = ", ".join(f"{tentative.count(kind)} {kind}" for kind in WARNING_KINDS if kind in tentative)
    msg = (f"{passed} of {len(validations)} kit(s) passed validation, {len(tentative)} of them tentative"
           f"{f' ({breakdown})' if breakdown else ''}; see {index}")
    log.info(msg)
    return 0 if passed == len(validations) else 1


if __name__ == "__main__":
    sys.exit(main())
