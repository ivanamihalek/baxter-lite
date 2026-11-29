#!/usr/bin/env python3
"""Write the teacher half of a kit: the teacher notes and the PyMOL and ChimeraX scripts that show the mutation.

Usage: python scripts/07_teacher_notes.py <kit_dir> [--render] [--template FILE] [-o FILE] [--force] [--verbose]

The script reads the `ligand` (step 2), `mutation` (step 3), `protein` (step 4), `cds` (step 5) and `snv` (step 6)
blocks of kit.json, and the `candidate` block if there is one. It collects the facts the notes need into one context
and renders teacher/teacher_notes.md from the jinja2 template templates/teacher_notes.md.j2, which holds all the
prose; teacher/show_mutation.pml and teacher/show_mutation.cxc are rendered the same way. Residue numbers in the two
visualisation scripts are PDB author numbers, read off the step-4 numbering map. With --render, PyMOL or ChimeraX,
whichever is on PATH, turns the script into teacher/show_mutation.png. Apart from a provenance record, kit.json is
left unchanged. See doc/07_teacher_notes.md.
"""

import argparse
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import OrderedDict
from logging import Logger
from pathlib import Path
from typing import Any, Dict, Final, List, Mapping, Optional, Sequence, Tuple

import jinja2

from baxterlite import aminoacids as aa
from baxterlite import kitstate
from baxterlite.log import get_logger

SCRIPT: Final[str] = "scripts/07_teacher_notes.py"
LOGGER_NAME: Final[str] = "07_teacher_notes"
REPO: Final[Path] = Path(__file__).resolve().parents[1]
TEMPLATE_DIR: Final[Path] = REPO / "templates"
NOTES_TEMPLATE: Final[str] = "teacher_notes.md.j2"
PML_TEMPLATE: Final[str] = "show_mutation.pml.j2"
CXC_TEMPLATE: Final[str] = "show_mutation.cxc.j2"
NOTES_FILE: Final[str] = "teacher/teacher_notes.md"
PML_FILE: Final[str] = "teacher/show_mutation.pml"
CXC_FILE: Final[str] = "teacher/show_mutation.cxc"
PNG_FILE: Final[str] = "teacher/show_mutation.png"
# Blocks the notes need, in pipeline order, with the script that writes each.
REQUIRED_BLOCKS: Final[Tuple[Tuple[str, str], ...]] = (("ligand", "scripts/02_pick_ligand.py"),
                                                        ("mutation", "scripts/03_design_mutation.py"),
                                                        ("protein", "scripts/04_protein_sequence.py"),
                                                        ("cds", "scripts/05_fetch_cds.py"),
                                                        ("snv", "scripts/06_make_snv.py"))
OPTIONAL_BLOCK: Final[str] = "candidate"
PLACEHOLDER_MARKS: Final[Tuple[str, ...]] = ("{{", "}}", "{%", "%}", "{#")
MISSING_TEXT: Final[str] = "—"
DRUGBANK_RE: Final[re.Pattern[str]] = re.compile(r"\bDrugBank (DB\d+)")
RENDER_WIDTH: Final[int] = 1600
RENDER_HEIGHT: Final[int] = 1200
RENDER_TIMEOUT_S: Final[int] = 300


class InconsistentBlocksError(Exception):
    """The blocks of kit.json disagree with one another, so the notes would contradict themselves."""


class RenderError(Exception):
    """A template could not be rendered, or left template syntax in its output."""


# ---------------------------------------------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------------------------------------------

def finalize(value: Any) -> Any:
    """Every value a template prints passes here: no `None` or `nan` reaches the page, and floats get two places."""
    if value is None:
        return MISSING_TEXT
    if isinstance(value, float):
        return MISSING_TEXT if math.isnan(value) else f"{value:.2f}"
    return value


def percent(value: Optional[float]) -> str:
    """A fraction as a percentage with two decimal places, e.g. 0.9956 -> 99.56%."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return MISSING_TEXT
    return f"{100 * value:.2f}%"


def residue_title(name: Optional[str]) -> str:
    """`HIS` -> `His`; anything that is not a standard residue name is returned as it is."""
    if not name:
        return MISSING_TEXT
    three = aa.three_letter(name) or name
    return three[0] + three[1:].lower() if len(three) == 3 else three


def split_author(text: str) -> Tuple[int, str]:
    """`82A` -> (82, 'A'); `-3` -> (-3, '')."""
    match = re.fullmatch(r"(-?\d+)([A-Za-z]?)", text.strip())
    if not match:
        msg = f"cannot read the author residue number {text!r}"
        raise InconsistentBlocksError(msg)
    return int(match.group(1)), match.group(2)


def author_number(mapping: Sequence[Mapping[str, Any]], uniprot_position: int) -> Optional[str]:
    """The PDB author number (with insertion code) of a UniProt position, read off the step-4 numbering map."""
    for segment in mapping:
        if segment.get("uniprot") is None:
            continue
        first_uniprot, last_uniprot = segment["uniprot"]
        if not first_uniprot <= uniprot_position <= last_uniprot:
            continue
        first_author, last_author = (split_author(str(value)) for value in segment["author"])
        if first_uniprot == last_uniprot:
            return f"{first_author[0]}{first_author[1]}"
        if first_author[1] or last_author[1] or last_author[0] - first_author[0] != last_uniprot - first_uniprot:
            msg = f"the numbering map segment {dict(segment)} is not a plain run of author numbers"
            raise InconsistentBlocksError(msg)
        return str(first_author[0] + uniprot_position - first_uniprot)
    return None


def last_runs(provenance: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """The last recorded run of every script, in the order the scripts first ran, with the options that were set."""
    runs: "OrderedDict[str, Mapping[str, Any]]" = OrderedDict()
    counts: Dict[str, int] = {}
    for entry in provenance:
        runs[entry["script"]] = entry
        counts[entry["script"]] = counts.get(entry["script"], 0) + 1
    rows = []
    for script, entry in runs.items():
        options = [f"{key}={value}" for key, value in (entry.get("args") or {}).items()
                   if value not in (None, False, [], "") and key not in ("kit_dir", "cache_dir", "kit_id", "root")]
        rows.append({"script": script, "version": entry["version"], "timestamp_utc": entry["timestamp_utc"],
                     "runs": counts[script], "options": ", ".join(options)})
    return rows


# ---------------------------------------------------------------------------------------------------------------
# The context: every fact the templates print, taken from kit.json
# ---------------------------------------------------------------------------------------------------------------

def read_blocks(state: Mapping[str, Any]) -> Dict[str, Dict[str, Any]]:
    """The required blocks, or `MissingBlockError` naming the first one missing and the script that writes it."""
    blocks = {block: kitstate.require(state, block, script) for block, script in REQUIRED_BLOCKS}
    blocks[OPTIONAL_BLOCK] = state.get(OPTIONAL_BLOCK)
    return blocks


def chosen_candidate(mutation: Mapping[str, Any], protein: Mapping[str, Any], snv: Mapping[str, Any]
                     ) -> Tuple[Mapping[str, Any], Mapping[str, Any]]:
    """The ranked `mutation` entry and the `protein` candidate the SNV was made for, checked against each other."""
    rank = snv["candidate_rank"]
    ranked = mutation["ranked"]
    if not 1 <= rank <= len(ranked) or ranked[rank - 1]["replacement"]["label"] != snv["candidate_label"]:
        msg = (f"the snv block names candidate {rank} ({snv['candidate_label']}), which the mutation block does not "
               f"rank there; re-run scripts/06_make_snv.py --force")
        raise InconsistentBlocksError(msg)
    mapped = [entry for entry in protein.get("candidates", []) if entry["rank"] == rank]
    if not mapped or mapped[0]["label"] != snv["candidate_label"]:
        msg = (f"the protein block maps no candidate {rank} ({snv['candidate_label']}); "
               f"re-run scripts/04_protein_sequence.py --force")
        raise InconsistentBlocksError(msg)
    return ranked[rank - 1], mapped[0]


def ranked_rows(mutation: Mapping[str, Any], protein: Mapping[str, Any], snv: Mapping[str, Any]
                ) -> List[Dict[str, Any]]:
    """One row per ranked candidate: its score breakdown, rationale, and what step 6 did with it."""
    p_by_rank = {entry["rank"]: entry.get("p_notation") for entry in protein.get("candidates", [])}
    skipped = {entry["rank"]: entry["reason"] for entry in snv.get("skipped_candidates", [])}
    rows = []
    for rank, entry in enumerate(mutation["ranked"], start=1):
        components = [(name.replace("_", " "), value) for name, value in (entry.get("components") or {}).items()
                      if value]
        components.sort(key=lambda item: -abs(item[1]))
        if rank == snv["candidate_rank"]:
            status = "chosen"
        elif rank in skipped:
            status = "skipped"
        else:
            status = "not_needed"
        rows.append({"rank": rank, "label": entry["replacement"]["label"], "p_notation": p_by_rank.get(rank),
                     "score": entry["score"], "components": components, "rationale": entry.get("rationale"),
                     "literature": entry.get("literature"), "status": status, "reason": skipped.get(rank)})
    return rows


def same_residue(first: Mapping[str, Any], second: Mapping[str, Any]) -> bool:
    """Whether two residue records have the same PDB author number and insertion code."""
    return (first["auth_seq_id"], first.get("auth_ins_code")) == (second["auth_seq_id"], second.get("auth_ins_code"))


def site_contact(ligand: Mapping[str, Any], residue: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    """The interface record of the mutated residue: how it touches the ligand."""
    for entry in ligand.get("interface", []):
        if same_residue(entry, residue):
            return dict(entry)
    return None


def ligand_site(chosen: Mapping[str, Any]) -> Dict[str, Any]:
    """The chosen ligand as the visualisation scripts select it: component id, author chain, author residue number."""
    number = chosen.get("auth_seq_id")
    if number is not None:
        number = f"{number}{chosen.get('auth_ins_code') or ''}"
    is_polymer = chosen.get("entity_type") == "polymer"
    return {"id": chosen["id"], "chain": chosen["chain"], "number": None if is_polymer else number,
            "is_polymer": is_polymer, "name": chosen.get("name")}


def strain_context(cds: Mapping[str, Any], protein: Mapping[str, Any]) -> Dict[str, Any]:
    structure = protein.get("structure_source") or {}
    return {"matches": cds.get("strain_matches_structure"), "cds": cds.get("strain"),
            "structure": cds.get("structure_strain") or structure.get("strain"),
            "structure_source": cds.get("structure_strain_source")}


def build_context(state: Mapping[str, Any], blocks: Mapping[str, Any]) -> Dict[str, Any]:
    """Everything the three templates print, as plain values taken from kit.json; no prose."""
    ligand, mutation, protein, cds, snv = (blocks[block] for block, _ in REQUIRED_BLOCKS)
    candidate = blocks[OPTIONAL_BLOCK]
    entry, mapped = chosen_candidate(mutation, protein, snv)
    numbering = snv["numbering"]
    author = author_number(protein.get("mapping") or [], snv["uniprot_position"])
    if author is None:
        msg = (f"UniProt position {snv['uniprot_position']} is not in the numbering map of the protein block; "
               f"re-run scripts/04_protein_sequence.py --force")
        raise InconsistentBlocksError(msg)
    if numbering.get("author_residue") is not None and numbering["author_residue"] != author:
        msg = (f"the numbering map gives author residue {author} for UniProt {snv['uniprot_position']}, the snv block "
               f"says {numbering['author_residue']}; re-run scripts/06_make_snv.py --force")
        raise InconsistentBlocksError(msg)
    residue = entry["residue"]
    replacement = entry["replacement"]
    literature = entry.get("literature")
    chosen = ligand["chosen"]
    drugbank = sorted({match.group(1) for reason in chosen.get("reasons", [])
                       for match in DRUGBANK_RE.finditer(reason)})
    genes = protein.get("gene_names") or []
    gene = genes[0] if genes else cds.get("gene") or (candidate or {}).get("gene")
    site_conflicts = [conflict["description"] for conflict in protein.get("conflicts", [])
                      if conflict.get("uniprot") and conflict["uniprot"][0] <= snv["uniprot_position"]
                      <= conflict["uniprot"][1] and conflict.get("label_seq_id")]
    interface = [{**row, "name": residue_title(row["residue"]), "is_site": same_residue(row, residue)}
                 for row in ligand.get("interface", [])]
    other_cds = [row for row in cds.get("candidates", []) if row.get("protein_id") != cds.get("protein_id")]
    organism = protein.get("organism") or cds.get("organism")
    length = cds["length_nt"]
    site = {"chain": numbering["chain"], "author": author, "uniprot": snv["uniprot_position"],
            "codon": snv["codon_number"], "label_seq_id": numbering.get("label_seq_id"),
            "wild": residue_title(replacement["from_name"]), "wild_full": aa.full_name(replacement["from_name"]),
            "target": residue_title(replacement["name"]), "target_full": aa.full_name(replacement["name"]),
            "structure_residue": residue_title(residue["name"]),
            "label": f"{residue_title(replacement['from_name'])}{author}{residue_title(replacement['name'])}",
            "contact": site_contact(ligand, residue)}
    entry_is_mutant = bool((literature or {}).get("entry_is_mutant")) or site["structure_residue"] == site["target"]
    return {"kit_id": state["kit_id"], "pdb_id": state["pdb_id"], "generated_utc": kitstate.utc_now(),
            "candidate": candidate, "organism": organism, "genus": (organism or "").split(" ")[0] or None,
            "gene": gene, "gene_names": genes,
            "ligand": ligand, "chosen_ligand": chosen, "ligand_site": ligand_site(chosen), "drugbank": drugbank,
            "rejected_ligands": ligand.get("rejected", []), "interface": interface,
            "mutation": mutation, "ranked": ranked_rows(mutation, protein, snv), "chosen": entry, "mapped": mapped,
            "is_literature": literature is not None, "literature": literature,
            "entry_is_mutant": entry_is_mutant,
            "protein": protein, "cds": cds, "other_cds": other_cds, "strain": strain_context(cds, protein),
            "snv": snv, "numbering": numbering, "site": site, "site_conflicts": site_conflicts,
            "identity_to_reference": percent((length - 1) / length) if length else None,
            "provenance": last_runs(state["provenance"]),
            "files": {"notes": NOTES_FILE, "pml": PML_FILE, "cxc": CXC_FILE, "png": PNG_FILE}}


# ---------------------------------------------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------------------------------------------

def environment(directory: Path) -> jinja2.Environment:
    env = jinja2.Environment(loader=jinja2.FileSystemLoader(str(directory)), undefined=jinja2.StrictUndefined,
                             finalize=finalize, trim_blocks=True, lstrip_blocks=True, keep_trailing_newline=True,
                             autoescape=False)
    env.filters["percent"] = percent
    return env


def render(template: Path, context: Mapping[str, Any]) -> str:
    """Render one template file; fail if it uses a value the context lacks, or leaves template syntax behind."""
    try:
        text = environment(template.parent).get_template(template.name).render(**context)
    except jinja2.TemplateNotFound as err:
        msg = f"template not found: {template}"
        raise RenderError(msg) from err
    except (jinja2.TemplateError, KeyError, TypeError) as err:
        msg = f"cannot render {template}: {err}"
        raise RenderError(msg) from err
    leftovers = sorted({mark for mark in PLACEHOLDER_MARKS if mark in text})
    if leftovers:
        msg = f"rendering {template} left template syntax in the output: {' '.join(leftovers)}"
        raise RenderError(msg)
    return text


def write_text(path: Path, text: str, log: Logger) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    msg = f"wrote {path}"
    log.debug(msg)


def render_commands(pml: Path, cxc: Path, png: Path) -> List[Tuple[str, List[str]]]:
    """The command lines that turn a visualisation script into a PNG, in order of preference."""
    pymol_png = f"png {png}, width={RENDER_WIDTH}, height={RENDER_HEIGHT}, dpi=300, ray=1"
    chimerax_cmd = (f"open {cxc}; save {png} width {RENDER_WIDTH} height {RENDER_HEIGHT} supersample 3; exit")
    return [("pymol", ["pymol", "-cq", str(pml), "-d", pymol_png]),
            ("chimerax", ["chimerax", "--nogui", "--offscreen", "--exit", "--cmd", chimerax_cmd])]


def outside_venv_environment() -> Dict[str, str]:
    """The environment without this script's virtual environment.

    A system-wide PyMOL is a Python script that runs under the first `python3` on PATH; inside the virtual
    environment that is the venv's interpreter, which cannot import the system's `pymol` module.
    """
    env = dict(os.environ)
    if sys.prefix == sys.base_prefix:
        return env
    venv_bin = str(Path(sys.prefix) / "bin")
    env["PATH"] = os.pathsep.join(part for part in env.get("PATH", "").split(os.pathsep) if part != venv_bin)
    for key in ("VIRTUAL_ENV", "PYTHONHOME", "PYTHONPATH"):
        env.pop(key, None)
    return env


def render_image(pml: Path, cxc: Path, png: Path, log: Logger) -> Optional[str]:
    """Run PyMOL or ChimeraX, whichever is on PATH, to write `png`; return the program used, or None."""
    env = outside_venv_environment()
    for program, command in render_commands(pml.resolve(), cxc.resolve(), png.resolve()):
        if shutil.which(program, path=env.get("PATH")) is None:
            msg = f"{program} is not on PATH"
            log.debug(msg)
            continue
        png.unlink(missing_ok=True)
        msg = f"rendering {png} with {program}; the entry is fetched from the PDB"
        log.info(msg)
        with tempfile.TemporaryDirectory(prefix="baxterlite_render_") as workdir:
            try:
                result = subprocess.run(command, cwd=workdir, env=env, capture_output=True, text=True,
                                        timeout=RENDER_TIMEOUT_S, check=False)
            except (OSError, subprocess.TimeoutExpired) as err:
                msg = f"{program} failed: {err}"
                log.warning(msg)
                continue
        if result.returncode == 0 and png.exists():
            return program
        tail = (result.stderr or result.stdout).strip().splitlines()[-3:]
        msg = f"{program} exited with {result.returncode} and wrote no image: {' | '.join(tail)}"
        log.warning(msg)
    msg = "--render: neither PyMOL nor ChimeraX produced an image; the .pml and .cxc scripts are written regardless"
    log.info(msg)
    return None


# ---------------------------------------------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------------------------------------------

def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Write the teacher notes of a kit and the PyMOL and ChimeraX scripts "
                                                 "that show its mutation.")
    parser.add_argument("kit_dir", type=Path, help="kit directory holding kit.json, e.g. kits/1ABC")
    parser.add_argument("--render", action="store_true",
                        help=f"also render {PNG_FILE} with PyMOL or ChimeraX, if one is on PATH")
    parser.add_argument("--template", type=Path, default=TEMPLATE_DIR / NOTES_TEMPLATE,
                        help=f"jinja2 template of the notes (default templates/{NOTES_TEMPLATE})")
    parser.add_argument("-o", "--output", type=Path, help=f"where to write the notes (default <kit_dir>/{NOTES_FILE})")
    parser.add_argument("--force", action="store_true", help="overwrite existing teacher notes and scripts")
    parser.add_argument("--verbose", action="store_true", help="log every file written")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    log = get_logger(LOGGER_NAME, args.verbose)
    kit_dir = args.kit_dir
    try:
        state = kitstate.load(kit_dir)
        blocks = read_blocks(state)
    except kitstate.KitStateError as err:
        log.error(str(err))
        return 2
    notes_path = args.output or kit_dir / NOTES_FILE
    if notes_path.exists() and not args.force:
        msg = f"{notes_path} already exists; use --force to rewrite it"
        log.info(msg)
        return 0
    if blocks[OPTIONAL_BLOCK] is None:
        msg = "kit.json has no 'candidate' block; the notes say the entry was chosen by hand"
        log.info(msg)
    try:
        context = build_context(state, blocks)
        notes = render(args.template, context)
        pml = render(TEMPLATE_DIR / PML_TEMPLATE, context)
        cxc = render(TEMPLATE_DIR / CXC_TEMPLATE, context)
    except KeyError as err:
        msg = f"kit.json lacks the field {err}; re-run the script that writes the block it belongs to with --force"
        log.error(msg)
        return 3
    except InconsistentBlocksError as err:
        log.error(str(err))
        return 3
    except RenderError as err:
        log.error(str(err))
        return 1
    write_text(notes_path, notes, log)
    write_text(kit_dir / PML_FILE, pml, log)
    write_text(kit_dir / CXC_FILE, cxc, log)
    image = render_image(kit_dir / PML_FILE, kit_dir / CXC_FILE, kit_dir / PNG_FILE, log) if args.render else None
    kitstate.append_provenance(state, SCRIPT, args)
    kitstate.save(kit_dir, state)
    rendered = f"; rendered {PNG_FILE} with {image}" if image else ""
    origin = "literature" if context["is_literature"] else "invented"
    msg = (f"{state['kit_id']}: {context['snv']['c_notation']} {context['snv']['p_notation']} "
           f"({context['site']['label']} in author numbering, {origin}); wrote {notes_path}, {PML_FILE}, "
           f"{CXC_FILE}{rendered}")
    print(msg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
