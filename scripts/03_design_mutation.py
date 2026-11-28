#!/usr/bin/env python3
"""Rank the interface residues of a kit and the replacements that would damage the protein-ligand interface most.

Usage: python scripts/03_design_mutation.py <kit_dir> [--residue AUTH_NUM] [--to AA] [--top 10]
       [--weights data/mutation_weights.yaml] [--explain] [--force] [--verbose]

The script reads the `ligand` block written by scripts/02_pick_ligand.py, measures what the coordinate file can
add about each interface residue (free space around the side chain, secondary structure, disulfides, disorder),
scores every (residue -> one of the other 19 amino acids) pair component by component, and records the ranked
list as the `mutation` block. Nothing here needs the network. See doc/03_design_mutation.md.
"""

import argparse
import hashlib
import logging
import math
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Final, List, Mapping, Optional, Sequence, Tuple

import gemmi
import yaml

from baxterlite import aminoacids as aa
from baxterlite import kitstate
from baxterlite.log import get_logger

SCRIPT: Final[str] = "scripts/03_design_mutation.py"
LOGGER_NAME: Final[str] = "03_design_mutation"
BLOCK: Final[str] = "mutation"
LIGAND_BLOCK: Final[str] = "ligand"
LIGAND_SCRIPT: Final[str] = "scripts/02_pick_ligand.py"
REPO: Final[Path] = Path(__file__).resolve().parents[1]
WEIGHTS_FILE: Final[Path] = REPO / "data" / "mutation_weights.yaml"
KNOWN_VPR_FILE: Final[Path] = REPO / "data" / "known_vpr.yaml"
KNOWN_VPR_RELATIVE: Final[str] = "data/known_vpr.yaml"
DEFAULT_TOP: Final[int] = 10

# `source` of the block, as doc/kit_schema.md requires it: an accession or URL where the mutation is published,
# or `computed` for a mutation this script invented. The words used about it in logs and documentation.
COMPUTED: Final[str] = "computed"
LITERATURE: Final[str] = "literature"
INVENTED: Final[str] = "invented"

# Geometry constants that are not tuning knobs.
DISULFIDE_MAX: Final[float] = 2.5          # S-S distance of a disulfide bridge, in Angstrom
SALT_BRIDGE_MAX: Final[float] = 4.0        # as in doc/02_pick_ligand.md
LIGAND_ENVIRONMENT: Final[float] = 5.0     # radius around a side-chain centroid in which the ligand is typed
POLAR_ELEMENTS: Final[Tuple[str, ...]] = ("N", "O", "P", "S")
HELIX: Final[str] = "helix"
STRAND: Final[str] = "strand"
COIL: Final[str] = "other"
UNKNOWN: Final[str] = "unknown"

# The score components, in reporting order; every ranked candidate carries all of them.
COMPONENTS: Final[Tuple[str, ...]] = ("steric_clash", "cavity_creation", "polarity_change", "charge_change",
                                      "hydrogen_bond_loss", "proline_introduction", "glycine_introduction",
                                      "cysteine_introduction", "disulfide_broken", "similar_replacement",
                                      "weak_contact", "poorly_ordered", "known_vpr")
BLOCK_KEYS: Final[Tuple[str, ...]] = ("source", "weights_file", "weights_sha256", "structure_file", "target_chain",
                                      "known_mutation", "forced", "top", "ranked")
RANKED_KEYS: Final[Tuple[str, ...]] = ("residue", "replacement", "score", "components", "literature", "rationale")
RESIDUE_KEYS: Final[Tuple[str, ...]] = ("auth_seq_id", "auth_ins_code", "label_seq_id", "name")

# Backbone dihedral windows (degrees) used to tell a helix from a strand; generous, and only used to add weight
# to a proline introduction.
HELIX_PHI: Final[Tuple[float, float]] = (-100.0, -30.0)
HELIX_PSI: Final[Tuple[float, float]] = (-80.0, -5.0)
STRAND_PHI: Final[Tuple[float, float]] = (-180.0, -45.0)
STRAND_PSI: Final[Tuple[Tuple[float, float], ...]] = ((90.0, 180.0), (-180.0, -150.0))
PEPTIDE_BOND_MAX: Final[float] = 1.8

# Thresholds the score components are built on; `load_weights` insists on all of them.
GEOMETRY_KEYS: Final[Tuple[str, ...]] = ("shell_radius", "crowding_saturation", "volume_unit", "polar_into_apolar",
                                         "apolar_ligand_fraction", "charge_reversal_at_partner", "charge_reversal",
                                         "charge_introduced", "charge_removed_at_partner", "charge_removed",
                                         "hbond_loss_at_salt_bridge", "weak_contact_distance", "weak_contact_span",
                                         "weak_contact_pairs", "high_b_ratio", "full_occupancy",
                                         "poorly_ordered_high_b", "poorly_ordered_occupancy",
                                         "poorly_ordered_partial", "default_rsa")

# `--residue 52` or `--residue 52A`.
_RESIDUE_RE: Final[re.Pattern[str]] = re.compile(r"(?P<number>-?\d+)(?P<icode>[A-Za-z]?)")


class DesignError(Exception):
    """The kit, the structure or the options do not allow a mutation to be designed."""


# ---------------------------------------------------------------------------------------------------------------
# Tuning files
# ---------------------------------------------------------------------------------------------------------------

@dataclass
class Weights:
    """`data/mutation_weights.yaml`: one weight per score component, plus the thresholds its factor is built on."""
    components: Dict[str, float]
    geometry: Dict[str, float]
    path: Path
    sha256: str

    def weight(self, name: str) -> float:
        return float(self.components.get(name, 0.0))

    def geom(self, name: str) -> float:
        return float(self.geometry[name])


def load_weights(path: Path = WEIGHTS_FILE) -> Weights:
    """Read the weights file and keep its SHA-256, so that a kit records which tuning produced its ranking."""
    path = Path(path)
    try:
        raw_text = path.read_text(encoding="utf-8")
    except OSError as err:
        msg = f"cannot read the weights file {path}: {err}"
        raise DesignError(msg) from err
    raw = yaml.safe_load(raw_text) or {}
    components = {str(key): float(value) for key, value in (raw.get("components") or {}).items()}
    geometry = {str(key): float(value) for key, value in (raw.get("geometry") or {}).items()}
    missing = [name for name in COMPONENTS + ("proline_in_secondary_structure",) if name not in components]
    if missing:
        msg = f"{path} has no weight for: {', '.join(missing)}"
        raise DesignError(msg)
    absent = [name for name in GEOMETRY_KEYS if name not in geometry]
    if absent:
        msg = f"{path} has no geometry threshold for: {', '.join(absent)}"
        raise DesignError(msg)
    digest = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
    return Weights(components=components, geometry=geometry, path=path, sha256=digest)


@dataclass
class KnownMutation:
    """One record of `data/known_vpr.yaml`, or the mutation the entry itself describes."""
    wild_type: str
    position: int
    replacement: str
    numbering: str = "author"
    note: str = ""
    reference: Optional[str] = None
    uniprot: Optional[str] = None
    gene: Optional[str] = None
    origin: str = "data/known_vpr.yaml"
    accession: str = KNOWN_VPR_RELATIVE

    @property
    def text(self) -> str:
        return f"{self.wild_type}{self.position}{self.replacement}"


def reference_url(reference: Optional[str]) -> Optional[str]:
    """A `reference` of `data/known_vpr.yaml` as a URL: a bare DOI is resolved, a URL kept, anything else left."""
    value = (reference or "").strip()
    if not value:
        return None
    if value.startswith(("http://", "https://")):
        return value
    return f"https://doi.org/{value}" if value.startswith("10.") else value


def load_known_vpr(path: Path = KNOWN_VPR_FILE) -> List[KnownMutation]:
    """Read the curated list of published resistance and virulence mutations; an empty file is legitimate."""
    path = Path(path)
    if not path.is_file():
        return []
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    found: List[KnownMutation] = []
    for record in raw.get("mutations") or []:
        parsed = aa.parse_mutations(str(record.get("mutation") or ""))
        if not parsed:
            continue
        wild, position, replacement = parsed[0]
        reference = record.get("reference")
        found.append(KnownMutation(wild_type=wild, position=position, replacement=replacement,
                                   numbering=str(record.get("numbering") or "author"),
                                   note=str(record.get("note") or "").strip(), reference=reference,
                                   uniprot=record.get("uniprot"), gene=record.get("gene"),
                                   accession=reference_url(reference) or KNOWN_VPR_RELATIVE))
    return found


def entry_mutations(state: Mapping[str, Any], coordinates: "Coordinates", entity_id: Optional[str],
                    log: logging.Logger) -> List[KnownMutation]:
    """Mutations the entry itself describes: from a `candidate` block (step 1) if there is one, else from the
    mmCIF `_entity.pdbx_mutation` of the target entity. Either way the entry itself is the accession."""
    candidate = state.get("candidate") or {}
    entry_url = str(candidate.get("url") or f"https://www.rcsb.org/structure/{state['pdb_id']}")
    if candidate.get("known_mutation"):
        text = str(candidate.get("mutation") or "")
        origin = f"candidate block ({candidate.get('mutation_source') or 'unknown'}): {text}"
        parsed = aa.parse_mutations(text)
        if not parsed:
            msg = f"the candidate block describes a mutation that is not a point substitution: {text!r}"
            log.debug(msg)
        return [KnownMutation(wild, position, replacement, origin=origin, accession=entry_url)
                for wild, position, replacement in parsed]
    text = coordinates.entity_mutations.get(str(entity_id), "")
    if not text:
        return []
    origin = f"mmCIF _entity.pdbx_mutation: {text}"
    return [KnownMutation(wild, position, replacement, origin=origin, accession=entry_url)
            for wild, position, replacement in aa.parse_mutations(text)]


# ---------------------------------------------------------------------------------------------------------------
# What the coordinates add about one interface residue
# ---------------------------------------------------------------------------------------------------------------

@dataclass
class Site:
    """One interface residue: what the `ligand` block records about it, plus what the coordinates add."""
    auth_seq_id: int
    auth_ins_code: Optional[str]
    label_seq_id: Optional[int]
    name: str
    letter: str
    chain: str
    min_distance: float
    contacts: int
    buried_area: float
    hydrogen_bond: bool
    salt_bridge: bool
    rsa: Optional[float]
    burial: float
    crowding: int
    secondary_structure: str = UNKNOWN
    mean_b: float = 0.0
    chain_mean_b: float = 0.0
    min_occupancy: float = 1.0
    side_chain_complete: bool = True
    disulfide_partner: Optional[str] = None
    charged_partner: Optional[str] = None
    ligand_polar_fraction: Optional[float] = None

    @property
    def residue_label(self) -> str:
        return aa.label(self.name, self.auth_seq_id, self.auth_ins_code)

    @property
    def key(self) -> Tuple[int, str]:
        return self.auth_seq_id, self.auth_ins_code or ""

    def record(self) -> Dict[str, Any]:
        return {"auth_seq_id": self.auth_seq_id, "auth_ins_code": self.auth_ins_code,
                "label_seq_id": self.label_seq_id, "name": self.name}


@dataclass
class Coordinates:
    """The coordinate file: the asymmetric unit as deposited, plus the mutations its metadata describes."""
    structure: gemmi.Structure
    entity_mutations: Dict[str, str] = field(default_factory=dict)
    path: Optional[Path] = None


def read_coordinates(path: Path) -> Coordinates:
    """Parse an mmCIF file (plain or gzipped) with crystal symmetry set up, so that neighbour searches see the
    symmetry mates packing against the target chain, and read `_entity.pdbx_mutation` while the file is open.

    The asymmetric unit is used as deposited: unlike step 2, this step needs no biological assembly, because the
    neighbours that matter for free space are found through the crystal symmetry anyway.
    """
    try:
        block = gemmi.cif.read(str(path)).sole_block()
        structure = gemmi.make_structure_from_block(block)
    except (RuntimeError, ValueError) as err:
        msg = f"cannot read the structure file {path}: {err}"
        raise DesignError(msg) from err
    structure.setup_entities()
    structure.remove_hydrogens()
    structure.remove_alternative_conformations()
    structure.remove_empty_chains()
    structure.setup_cell_images()
    table = block.find("_entity.", ["id", "?pdbx_mutation"])
    mutations: Dict[str, str] = {}
    for row in table:
        value = row[1] if row.has(1) else None
        if value is not None and value not in ("?", "."):
            mutations[gemmi.cif.as_string(row[0])] = gemmi.cif.as_string(value)
    return Coordinates(structure=structure, entity_mutations=mutations, path=Path(path))


def asu_chain_name(chain: str) -> str:
    """The asymmetric-unit chain behind a chain name of a biological assembly (`A-2` -> `A`)."""
    return chain.split("-", 1)[0]


def polymer_residues(structure: gemmi.Structure, chain_name: str) -> List[gemmi.Residue]:
    chain = structure[0].find_chain(asu_chain_name(chain_name))
    if chain is None:
        names = ", ".join(item.name for item in structure[0])
        msg = f"chain {chain_name} is not in the structure file (chains: {names})"
        raise DesignError(msg)
    return [residue for residue in chain if residue.entity_type == gemmi.EntityType.Polymer]


def side_chain_atoms(residue: gemmi.Residue) -> List[gemmi.Atom]:
    return [atom for atom in residue if atom.name not in aa.BACKBONE_ATOMS]


def side_chain_centre(residue: gemmi.Residue) -> Optional[gemmi.Position]:
    """Centroid of the side-chain heavy atoms; the CA of a glycine or of a residue whose side chain is missing."""
    atoms = side_chain_atoms(residue) or [atom for atom in residue if atom.name == "CA"]
    if not atoms:
        return None
    total = gemmi.Position(0.0, 0.0, 0.0)
    for atom in atoms:
        total += atom.pos
    return total / len(atoms)


def _is_own_atom(cra: gemmi.CRA, mark: gemmi.NeighborSearch.Mark, chain: str, residue: gemmi.Residue) -> bool:
    return (mark.image_idx == 0 and cra.chain.name == chain and cra.residue.seqid.num == residue.seqid.num
            and cra.residue.seqid.icode == residue.seqid.icode)


def _distance(cell: gemmi.UnitCell, centre: gemmi.Position, cra: gemmi.CRA,
              mark: gemmi.NeighborSearch.Mark) -> float:
    """Distance from `centre` to a neighbour-search hit, through the symmetry image the hit was found in.

    `mark.pos` must not be used for this: it is the position wrapped into the unit cell, and deposited
    coordinates need not lie inside the cell at all.
    """
    if mark.image_idx == 0:
        return cra.atom.pos.dist(centre)
    return cell.find_nearest_pbc_image(centre, cra.atom.pos, mark.image_idx).dist()


def crowding(structure: gemmi.Structure, search: gemmi.NeighborSearch, chain: str, residue: gemmi.Residue,
             centre: gemmi.Position, radius: float) -> int:
    """Heavy atoms within `radius` of a side-chain centroid: what is left of the free space a larger side chain
    would need.

    The residue's own atoms and all waters are left out; the ligand, the rest of the model and the crystal
    symmetry mates are counted.
    """
    model = structure[0]
    count = 0
    for mark in search.find_atoms(centre, "\0", radius=radius):
        cra = mark.to_cra(model)
        if cra.residue.is_water() or _is_own_atom(cra, mark, chain, residue):
            continue
        if _distance(structure.cell, centre, cra, mark) <= radius:
            count += 1
    return count


def _dihedral(a: gemmi.Atom, b: gemmi.Atom, c: gemmi.Atom, d: gemmi.Atom) -> float:
    return math.degrees(gemmi.calculate_dihedral(a.pos, b.pos, c.pos, d.pos))


def _atom(residue: Optional[gemmi.Residue], name: str) -> Optional[gemmi.Atom]:
    return None if residue is None else residue.find_atom(name, "*")


def _bonded(first: Optional[gemmi.Residue], second: Optional[gemmi.Residue]) -> bool:
    """True if the two residues are joined by a peptide bond, i.e. are consecutive in the modelled chain."""
    carbon, nitrogen = _atom(first, "C"), _atom(second, "N")
    return carbon is not None and nitrogen is not None and carbon.pos.dist(nitrogen.pos) <= PEPTIDE_BOND_MAX


def _within(value: float, window: Tuple[float, float]) -> bool:
    return window[0] <= value <= window[1]


def secondary_structure(residues: Sequence[gemmi.Residue]) -> Dict[int, str]:
    """Residue index in `residues` -> `helix`, `strand`, `other` or `unknown`, from the backbone dihedrals.

    This is an approximation: it classifies one residue at a time by its own phi/psi, without the hydrogen-bond
    pattern a real assignment would use. It is only used to add weight to a proline introduction.
    """
    assigned: Dict[int, str] = {}
    for index, residue in enumerate(residues):
        previous = residues[index - 1] if index > 0 else None
        following = residues[index + 1] if index + 1 < len(residues) else None
        atoms = [_atom(previous, "C"), _atom(residue, "N"), _atom(residue, "CA"), _atom(residue, "C"),
                 _atom(following, "N")]
        if None in atoms or not _bonded(previous, residue) or not _bonded(residue, following):
            assigned[index] = UNKNOWN
            continue
        phi = _dihedral(atoms[0], atoms[1], atoms[2], atoms[3])
        psi = _dihedral(atoms[1], atoms[2], atoms[3], atoms[4])
        if _within(phi, HELIX_PHI) and _within(psi, HELIX_PSI):
            assigned[index] = HELIX
        elif _within(phi, STRAND_PHI) and any(_within(psi, window) for window in STRAND_PSI):
            assigned[index] = STRAND
        else:
            assigned[index] = COIL
    return assigned


def _partner_label(cra: gemmi.CRA, mark: gemmi.NeighborSearch.Mark) -> str:
    image = "" if mark.image_idx == 0 else f", symmetry copy {mark.image_idx}"
    return f"{cra.residue.name} {cra.residue.seqid.num} (chain {cra.chain.name}{image})"


def disulfide_partner(structure: gemmi.Structure, search: gemmi.NeighborSearch, chain: str,
                      residue: gemmi.Residue) -> Optional[str]:
    """The cysteine whose SG is within disulfide distance of this residue's SG, as `CYS 164 (chain A)`."""
    sulfur = _atom(residue, "SG")
    if residue.name != "CYS" or sulfur is None:
        return None
    model = structure[0]
    for mark in search.find_atoms(sulfur.pos, "\0", radius=DISULFIDE_MAX):
        cra = mark.to_cra(model)
        if cra.residue.name != "CYS" or cra.atom.name != "SG" or _is_own_atom(cra, mark, chain, residue):
            continue
        if _distance(structure.cell, sulfur.pos, cra, mark) <= DISULFIDE_MAX:
            return _partner_label(cra, mark)
    return None


def charged_partner(structure: gemmi.Structure, search: gemmi.NeighborSearch, chain: str,
                    residue: gemmi.Residue) -> Optional[str]:
    """A protein side chain of the opposite charge within salt-bridge distance, as `GLU 247 (chain A)`."""
    own = aa.POSITIVE_ATOMS.get(residue.name) or aa.NEGATIVE_ATOMS.get(residue.name)
    if not own:
        return None
    wanted = aa.NEGATIVE_ATOMS if residue.name in aa.POSITIVE_ATOMS else aa.POSITIVE_ATOMS
    model = structure[0]
    for atom in residue:
        if atom.name not in own:
            continue
        for mark in search.find_atoms(atom.pos, "\0", radius=SALT_BRIDGE_MAX):
            cra = mark.to_cra(model)
            if cra.atom.name not in wanted.get(cra.residue.name, frozenset()):
                continue
            if _is_own_atom(cra, mark, chain, residue):
                continue
            if _distance(structure.cell, atom.pos, cra, mark) <= SALT_BRIDGE_MAX:
                return _partner_label(cra, mark)
    return None


def ligand_residues(structure: gemmi.Structure, chosen: Mapping[str, Any]) -> List[gemmi.Residue]:
    """The residues of the chosen ligand, looked up in the asymmetric unit by the `ligand` block's record."""
    chain = structure[0].find_chain(asu_chain_name(str(chosen.get("chain") or "")))
    if chain is None:
        return []
    kind = chosen.get("entity_type")
    if kind in ("non-polymer", "metal"):
        number = chosen.get("auth_seq_id")
        return [residue for residue in chain
                if residue.name.upper() == str(chosen.get("id") or "").upper() and residue.seqid.num == number]
    label_asym_id = chosen.get("label_asym_id")
    if kind == "branched" and label_asym_id:
        return [residue for residue in chain if residue.subchain == label_asym_id]
    if kind == "polymer":
        return [residue for residue in chain if residue.entity_type == gemmi.EntityType.Polymer]
    return []


def ligand_polarity(ligand: Sequence[gemmi.Residue], centre: gemmi.Position) -> Optional[float]:
    """Fraction of the ligand heavy atoms near a side chain that are N, O, P or S; None if none are near."""
    near = [atom for residue in ligand for atom in residue if atom.pos.dist(centre) <= LIGAND_ENVIRONMENT]
    if not near:
        return None
    polar = sum(1 for atom in near if atom.element.name.upper() in POLAR_ELEMENTS)
    return polar / len(near)


def build_sites(block: Mapping[str, Any], structure: gemmi.Structure, weights: Weights,
                log: logging.Logger) -> List[Site]:
    """One `Site` per record of the `ligand` block's interface list, enriched from the coordinate file."""
    interface = block.get("interface") or []
    if not interface:
        msg = (f"the '{LIGAND_BLOCK}' block has an empty interface list: there is no residue to mutate. Re-run "
               f"{LIGAND_SCRIPT} with a larger --cutoff or another --ligand.")
        raise DesignError(msg)
    chain_name = str(block.get("target_chain") or "")
    residues = polymer_residues(structure, chain_name)
    by_key: Dict[Tuple[int, str], Tuple[int, gemmi.Residue]] = {}
    for index, residue in enumerate(residues):
        by_key[(residue.seqid.num, residue.seqid.icode.strip())] = (index, residue)
    conformation = secondary_structure(residues)
    search = gemmi.NeighborSearch(structure[0], structure.cell, max(weights.geom("shell_radius"),
                                                                    SALT_BRIDGE_MAX)).populate()
    ligand = ligand_residues(structure, block.get("chosen") or {})
    if not ligand:
        msg = "the chosen ligand was not found in the structure file; polarity of the contact is left unknown"
        log.warning(msg)
    b_values = [atom.b_iso for residue in residues for atom in residue]
    chain_mean_b = sum(b_values) / len(b_values) if b_values else 0.0

    sites: List[Site] = []
    for record in interface:
        key = (int(record["auth_seq_id"]), record.get("auth_ins_code") or "")
        if key not in by_key:
            msg = f"interface residue {record['residue']} {key[0]}{key[1]} is not in {chain_name}; skipped"
            log.warning(msg)
            continue
        index, residue = by_key[key]
        letter = aa.one_letter(record["residue"]) or ""
        if not letter:
            msg = f"interface residue {record['residue']} {key[0]} is not a standard amino acid; skipped"
            log.info(msg)
            continue
        rsa = record.get("rsa")
        burial = 1.0 - (weights.geom("default_rsa") if rsa is None else min(max(float(rsa), 0.0), 1.0))
        centre = side_chain_centre(residue)
        own_atoms = side_chain_atoms(residue) or list(residue)
        shell = 0 if centre is None else crowding(structure, search, chain_name, residue, centre,
                                                  weights.geom("shell_radius"))
        site = Site(auth_seq_id=key[0], auth_ins_code=record.get("auth_ins_code"),
                    label_seq_id=record.get("label_seq_id"), name=record["residue"].upper(), letter=letter,
                    chain=chain_name, min_distance=float(record["min_distance"]), contacts=int(record["contacts"]),
                    buried_area=float(record.get("buried_area") or 0.0),
                    hydrogen_bond=bool(record.get("hydrogen_bond")), salt_bridge=bool(record.get("salt_bridge")),
                    rsa=None if rsa is None else float(rsa), burial=burial, crowding=shell,
                    secondary_structure=conformation.get(index, UNKNOWN),
                    mean_b=sum(atom.b_iso for atom in own_atoms) / len(own_atoms),
                    chain_mean_b=chain_mean_b, min_occupancy=min(atom.occ for atom in residue),
                    side_chain_complete=len(residue) >= aa.HEAVY_ATOMS[letter],
                    disulfide_partner=disulfide_partner(structure, search, chain_name, residue),
                    charged_partner=charged_partner(structure, search, chain_name, residue),
                    ligand_polar_fraction=None if centre is None else ligand_polarity(ligand, centre))
        sites.append(site)
    if not sites:
        msg = "no interface residue of the ligand block could be matched to a standard amino acid in the structure"
        raise DesignError(msg)
    return sites


# ---------------------------------------------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------------------------------------------

@dataclass
class Candidate:
    """One (interface residue -> replacement) pair with its score components and its rationale."""
    site: Site
    from_letter: str
    to_letter: str
    components: Dict[str, float] = field(default_factory=dict)
    score: float = 0.0
    literature: Optional[Dict[str, Any]] = None
    forced: bool = False

    @property
    def pair(self) -> Tuple[Tuple[int, str], str]:
        return self.site.key, self.to_letter

    @property
    def label(self) -> str:
        return f"{self.from_letter}{self.site.auth_seq_id}{self.site.auth_ins_code or ''}{self.to_letter}"


def crowding_factor(site: Site, weights: Weights) -> float:
    saturation = weights.geom("crowding_saturation")
    return min(site.crowding / saturation, 1.0) if saturation > 0.0 else 0.0


def apolar_contact(site: Site, weights: Weights) -> bool:
    """True if the part of the ligand this residue touches is apolar (no nearby ligand N, O, P or S)."""
    if site.ligand_polar_fraction is None:
        return not (site.hydrogen_bond or site.salt_bridge)
    return site.ligand_polar_fraction < weights.geom("apolar_ligand_fraction")


def score_pair(site: Site, from_letter: str, to_letter: str, weights: Weights,
               known: Optional[KnownMutation] = None) -> Dict[str, float]:
    """Every score component of one replacement, in `COMPONENTS` order. See doc/03_design_mutation.md."""
    values = {name: 0.0 for name in COMPONENTS}
    volume_change = (aa.VOLUME[to_letter] - aa.VOLUME[from_letter]) / weights.geom("volume_unit")
    if volume_change > 0.0:
        values["steric_clash"] = weights.weight("steric_clash") * volume_change * crowding_factor(site, weights)
    else:
        values["cavity_creation"] = weights.weight("cavity_creation") * -volume_change * site.burial

    delta_polarity = aa.POLARITY[to_letter] - aa.POLARITY[from_letter]
    if delta_polarity != 0.0:
        factor = abs(delta_polarity) * (0.5 + 0.5 * site.burial)
        if delta_polarity > 0.0 and apolar_contact(site, weights):
            factor *= weights.geom("polar_into_apolar")
        values["polarity_change"] = weights.weight("polarity_change") * factor

    from_charge, to_charge = aa.charge_of(from_letter), aa.charge_of(to_letter)
    at_partner = site.salt_bridge or site.charged_partner is not None
    if from_charge * to_charge < 0.0:
        factor = weights.geom("charge_reversal_at_partner" if at_partner else "charge_reversal")
    elif from_charge == 0.0 and to_charge != 0.0:
        factor = weights.geom("charge_introduced") * (1.0 + site.burial)
    elif from_charge != 0.0 and to_charge == 0.0:
        factor = weights.geom("charge_removed_at_partner" if at_partner else "charge_removed")
    else:
        factor = 0.0
    values["charge_change"] = weights.weight("charge_change") * factor

    if site.hydrogen_bond:
        lost = max(0.0, aa.HBOND_STRENGTH[from_letter] - aa.HBOND_STRENGTH[to_letter])
        if site.salt_bridge:
            lost *= weights.geom("hbond_loss_at_salt_bridge")
        values["hydrogen_bond_loss"] = weights.weight("hydrogen_bond_loss") * lost

    if to_letter == "P":
        values["proline_introduction"] = weights.weight("proline_introduction")
        if site.secondary_structure in (HELIX, STRAND):
            values["proline_introduction"] += weights.weight("proline_in_secondary_structure")
    if to_letter == "G":
        values["glycine_introduction"] = weights.weight("glycine_introduction")
    if to_letter == "C" and from_letter != "C":
        values["cysteine_introduction"] = weights.weight("cysteine_introduction")
    if from_letter == "C" and to_letter != "C" and site.disulfide_partner is not None:
        values["disulfide_broken"] = weights.weight("disulfide_broken")

    if aa.is_conservative(from_letter, to_letter):
        values["similar_replacement"] = weights.weight("similar_replacement")
    values["weak_contact"] = weights.weight("weak_contact") * weak_contact_factor(site, weights)
    values["poorly_ordered"] = weights.weight("poorly_ordered") * disorder_factor(site, weights)
    if known is not None and known.wild_type == from_letter and known.replacement == to_letter:
        values["known_vpr"] = weights.weight("known_vpr")
    # The `+ 0.0` turns a rounded -0.0 back into 0.0, which reads better in kit.json.
    return {name: round(value, 2) + 0.0 for name, value in values.items()}


def weak_contact_factor(site: Site, weights: Weights) -> float:
    """How weakly the residue touches the ligand, 0.0 (close, many contacts) ... 1.0 (far, a single contact)."""
    span = weights.geom("weak_contact_span")
    by_distance = (site.min_distance - weights.geom("weak_contact_distance")) / span if span > 0.0 else 0.0
    pairs = weights.geom("weak_contact_pairs")
    by_contacts = (pairs - site.contacts) / pairs if pairs > 0.0 else 0.0
    return min(max(max(by_distance, by_contacts), 0.0), 1.0)


def disorder_factor(site: Site, weights: Weights) -> float:
    """How poorly the residue is ordered: a partial side chain, a high B-factor or partial occupancy."""
    factors = [0.0]
    if not site.side_chain_complete:
        factors.append(weights.geom("poorly_ordered_partial"))
    if site.chain_mean_b > 0.0 and site.mean_b > weights.geom("high_b_ratio") * site.chain_mean_b:
        factors.append(weights.geom("poorly_ordered_high_b"))
    if site.min_occupancy < weights.geom("full_occupancy"):
        factors.append(weights.geom("poorly_ordered_occupancy"))
    return max(factors)


def total(components: Mapping[str, float]) -> float:
    return round(sum(components.values()), 2)


# ---------------------------------------------------------------------------------------------------------------
# Rationale, written for a human reader and reused verbatim in the teacher documentation
# ---------------------------------------------------------------------------------------------------------------

def burial_phrase(site: Site) -> str:
    if site.rsa is None:
        return "of unknown solvent accessibility"
    if site.rsa < 0.1:
        return f"almost completely buried (relative solvent accessibility {site.rsa:.2f})"
    if site.rsa < 0.3:
        return f"largely buried (relative solvent accessibility {site.rsa:.2f})"
    return f"solvent-exposed (relative solvent accessibility {site.rsa:.2f})"


def pocket_phrase(site: Site, weights: Weights) -> str:
    percent = 100.0 * crowding_factor(site, weights)
    radius = weights.geom("shell_radius")
    tightness = "tightly packed" if percent >= 70.0 else "moderately packed" if percent >= 40.0 else "open"
    return (f"a {tightness} environment ({site.crowding} heavy atoms within {radius:.2f} A of its side chain, "
            f"{percent:.2f}% of a full shell)")


def component_clause(name: str, site: Site, from_letter: str, to_letter: str, weights: Weights) -> str:
    """One plain-language clause explaining why a component fired, phrased to follow "Replacing it by X ..."."""
    delta_volume = aa.VOLUME[to_letter] - aa.VOLUME[from_letter]
    from_name, to_name = aa.full_name(from_letter), aa.full_name(to_letter)
    if name == "steric_clash":
        return (f"adds {delta_volume:.2f} A^3 of side-chain volume to a shell that has no room for it, so the "
                f"larger side chain cannot be fitted without pushing the ligand or the surrounding main chain "
                f"aside")
    if name == "cavity_creation":
        return (f"takes {-delta_volume:.2f} A^3 of side-chain volume out of a buried site, leaving a cavity and "
                f"losing the contact surface the {from_name} makes with the ligand")
    if name == "polarity_change":
        if aa.POLARITY[to_letter] > aa.POLARITY[from_letter]:
            where = "against an apolar part of the ligand" if apolar_contact(site, weights) else "at the interface"
            return f"buries the polar side chain of {to_name} {where}, where there is nothing to satisfy it"
        return (f"replaces a polar side chain by the apolar one of {to_name}, which cannot take over its part of "
                f"the interface")
    if name == "charge_change":
        from_charge, to_charge = aa.charge_of(from_letter), aa.charge_of(to_letter)
        partner = site.charged_partner or "the ligand"
        if from_charge * to_charge < 0.0:
            return (f"reverses the charge of the side chain, putting a {_sign(to_charge)} charge where "
                    f"{partner.split(' (')[0]} expects a {_sign(from_charge)} one")
        if from_charge == 0.0:
            where = "buried site, where there is no counter-charge to balance it" if site.burial > 0.5 \
                else "site that carries no charge of its own"
            return f"introduces a {_sign(to_charge)} charge into a {where}"
        if site.salt_bridge:
            return "removes the charge that holds the salt bridge to the ligand"
        return f"removes the charge of the {from_name} side chain"
    if name == "hydrogen_bond_loss":
        return (f"loses the hydrogen bond the {from_name} makes to the ligand, which {to_name} cannot replace"
                if aa.HBOND_STRENGTH[to_letter] == 0.0 else
                f"weakens the hydrogen bond the {from_name} makes to the ligand, which {to_name} can only "
                f"partly replace")
    if name == "proline_introduction":
        where = f" in the middle of a {site.secondary_structure}" if site.secondary_structure in (HELIX, STRAND) \
            else ""
        return f"introduces a proline{where}, which strains the backbone and distorts the whole contact"
    if name == "glycine_introduction":
        return "leaves no side chain at all and makes the backbone at the interface more flexible"
    if name == "cysteine_introduction":
        return "introduces a free, reactive thiol with no partner to pair with"
    if name == "disulfide_broken":
        return f"breaks the disulfide bridge to {site.disulfide_partner}, which holds this part of the fold"
    if name == "known_vpr":
        return "is a substitution that has already been reported as a resistance or virulence mutation"
    return ""


def _sign(charge: float) -> str:
    return "positive" if charge > 0.0 else "negative"


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"


def penalty_sentence(site: Site, components: Mapping[str, float], weights: Weights) -> str:
    """The sentence that tells the teacher why the score was reduced, or an empty string if it was not."""
    parts: List[str] = []
    if components.get("similar_replacement", 0.0) < 0.0:
        parts.append("the replacement is chemically close to the original, so the picture changes little")
    if components.get("weak_contact", 0.0) < 0.0:
        parts.append(f"the residue barely touches the ligand ({_count(site.contacts, 'atom contact')}, closest "
                     f"approach {site.min_distance:.2f} A)")
    if components.get("poorly_ordered", 0.0) < 0.0:
        reasons: List[str] = []
        if not site.side_chain_complete:
            reasons.append("its side chain is not modelled in full")
        if site.chain_mean_b > 0.0 and site.mean_b > weights.geom("high_b_ratio") * site.chain_mean_b:
            reasons.append(f"its mean B-factor is {site.mean_b:.2f} A^2 against {site.chain_mean_b:.2f} A^2 for "
                           f"the chain")
        if site.min_occupancy < weights.geom("full_occupancy"):
            reasons.append(f"its occupancy is {site.min_occupancy:.2f}")
        parts.append(f"the residue is poorly ordered: {', and '.join(reasons)}")
    if not parts:
        return ""
    return f"The score is reduced because {'; '.join(parts)}."


def rationale(candidate: Candidate, weights: Weights) -> str:
    """One paragraph, in plain language, reused verbatim in the teacher documentation."""
    site = candidate.site
    from_letter, to_letter = candidate.from_letter, candidate.to_letter
    deposited = ""
    if from_letter != site.letter:
        deposited = (f" The entry itself carries the {aa.full_name(site.letter)} of the published mutant at this "
                     f"position, so the environment described here is the mutant's.")
    opening = (f"{aa.label(aa.ONE_TO_THREE[from_letter], site.auth_seq_id, site.auth_ins_code)} of chain "
               f"{site.chain} touches the ligand at {site.min_distance:.2f} A with "
               f"{_count(site.contacts, 'atom contact')}, is {burial_phrase(site)} and sits in "
               f"{pocket_phrase(site, weights)}.{deposited}")
    positive = [(value, name) for name, value in candidate.components.items()
                if value > 0.0 and name != "known_vpr"]
    positive.sort(reverse=True)
    clauses = [clause for clause in (component_clause(name, site, from_letter, to_letter, weights)
                                     for _value, name in positive[:3]) if clause]
    if clauses:
        joined = clauses[0] if len(clauses) == 1 else f"{', '.join(clauses[:-1])}, and {clauses[-1]}"
        middle = f"Replacing it by {aa.full_name(to_letter)} {joined}."
    else:
        middle = (f"Replacing it by {aa.full_name(to_letter)} changes little that the structure can show: no "
                  f"component of the score is positive.")
    closing = penalty_sentence(site, candidate.components, weights)
    if candidate.literature:
        note = candidate.literature.get("note") or ""
        record = (f"This substitution is on record rather than invented: {candidate.literature['origin']}."
                  f"{(' ' + note) if note else ''}")
    elif candidate.components.get("known_vpr", 0.0) > 0.0:
        record = "The same substitution is on record as a resistance or virulence mutation."
    else:
        record = ""
    return " ".join(part for part in (opening, middle, closing, record) if part)


# ---------------------------------------------------------------------------------------------------------------
# Ranking
# ---------------------------------------------------------------------------------------------------------------

def match_known(sites: Sequence[Site], mutations: Sequence[KnownMutation], uniprot: Optional[str],
                log: logging.Logger) -> Optional[Tuple[Site, KnownMutation, bool]]:
    """The first known mutation whose position is an interface residue, as (site, mutation, entry_is_mutant).

    A record is accepted only if the residue in the structure is either the published wild type (the usual case)
    or the published replacement (the entry is itself the mutant); otherwise the numbering does not agree with
    the file and the record is skipped with a warning.
    """
    for mutation in mutations:
        if mutation.uniprot and uniprot and mutation.uniprot != uniprot:
            continue
        for site in sites:
            position = site.auth_seq_id if mutation.numbering != "label" else site.label_seq_id
            if position != mutation.position:
                continue
            if site.letter == mutation.wild_type:
                return site, mutation, False
            if site.letter == mutation.replacement:
                return site, mutation, True
            msg = (f"{mutation.origin}: position {mutation.position} is {site.name} in the structure, not "
                   f"{aa.ONE_TO_THREE[mutation.wild_type]}; the numbering does not agree, record ignored")
            log.warning(msg)
    return None


def all_candidates(sites: Sequence[Site], weights: Weights, known: Optional[KnownMutation],
                   residue_filter: Optional[Tuple[int, str]], to_filter: Optional[str]) -> List[Candidate]:
    """Every (interface residue -> one of the other 19 amino acids) pair, scored."""
    candidates: List[Candidate] = []
    for site in sites:
        if residue_filter is not None and site.key != residue_filter:
            continue
        for to_letter in aa.ALPHABET:
            if to_letter == site.letter or (to_filter is not None and to_letter != to_filter):
                continue
            components = score_pair(site, site.letter, to_letter, weights, known)
            candidates.append(Candidate(site=site, from_letter=site.letter, to_letter=to_letter,
                                        components=components, score=total(components)))
    return candidates


def literature_candidate(site: Site, mutation: KnownMutation, entry_is_mutant: bool,
                         weights: Weights) -> Candidate:
    """The published mutation as a candidate: scored like any other, but kept at the top of the ranking."""
    components = score_pair(site, mutation.wild_type, mutation.replacement, weights, mutation)
    record = {"accession": mutation.accession, "origin": mutation.origin, "mutation": mutation.text,
              "note": mutation.note, "reference": mutation.reference, "entry_is_mutant": entry_is_mutant}
    return Candidate(site=site, from_letter=mutation.wild_type, to_letter=mutation.replacement,
                     components=components, score=total(components), literature=record)


def rank_candidates(candidates: Sequence[Candidate], first: Optional[Candidate], top: int) -> List[Candidate]:
    """`first` (a forced or published pair) at rank 1, then the rest by descending score; at most `top` entries."""
    def key(candidate: Candidate) -> Tuple[Any, ...]:
        return -candidate.score, candidate.site.auth_seq_id, candidate.to_letter

    rest = [candidate for candidate in candidates if first is None or candidate.pair != first.pair]
    ordered = ([first] if first is not None else []) + sorted(rest, key=key)
    return ordered[:top]


def find_site(sites: Sequence[Site], spec: str) -> Site:
    """The interface residue named by `--residue`: an author residue number, with an insertion code if needed."""
    match = _RESIDUE_RE.fullmatch(spec.strip())
    if match is None:
        msg = f"--residue {spec}: expected an author residue number, optionally with an insertion code (52A)"
        raise DesignError(msg)
    wanted = (int(match.group("number")), match.group("icode").upper())
    for site in sites:
        if site.key == wanted:
            return site
    available = ", ".join(f"{site.name}{site.auth_seq_id}{site.auth_ins_code or ''}" for site in sites)
    msg = f"--residue {spec}: not an interface residue (interface: {available})"
    raise DesignError(msg)


def replacement_letter(spec: str) -> str:
    letter = aa.one_letter(spec)
    if letter is None:
        msg = f"--to {spec}: expected a standard amino acid, as one letter (W) or three (TRP)"
        raise DesignError(msg)
    return letter


# ---------------------------------------------------------------------------------------------------------------
# The `mutation` block
# ---------------------------------------------------------------------------------------------------------------

def ranked_record(candidate: Candidate, weights: Weights) -> Dict[str, Any]:
    replacement = {"letter": candidate.to_letter, "name": aa.ONE_TO_THREE[candidate.to_letter],
                   "from_letter": candidate.from_letter, "from_name": aa.ONE_TO_THREE[candidate.from_letter],
                   "label": candidate.label}
    return {"residue": candidate.site.record(), "replacement": replacement, "score": candidate.score,
            "components": candidate.components, "literature": candidate.literature,
            "rationale": rationale(candidate, weights)}


def build_block(ranked: Sequence[Candidate], weights: Weights, ligand_block: Mapping[str, Any],
                known: Optional[Tuple[Site, KnownMutation, bool]], forced: Optional[Dict[str, Any]],
                top: int) -> Dict[str, Any]:
    """The `mutation` block of kit.json; see doc/03_design_mutation.md."""
    first = ranked[0].literature if ranked else None
    known_record: Optional[Dict[str, Any]] = None
    if known is not None:
        site, mutation, entry_is_mutant = known
        known_record = {"mutation": mutation.text, "accession": mutation.accession, "origin": mutation.origin,
                        "note": mutation.note, "reference": mutation.reference, "residue": site.record(),
                        "entry_is_mutant": entry_is_mutant, "at_interface": True}
    try:
        weights_file = weights.path.resolve().relative_to(REPO).as_posix()
    except ValueError:
        weights_file = str(weights.path)
    # Where the mutation comes from: the accession or URL it is published under, or `computed` if it was invented.
    source = first["accession"] if first is not None else COMPUTED
    return {"source": source, "weights_file": weights_file,
            "weights_sha256": weights.sha256, "structure_file": ligand_block.get("structure_file"),
            "target_chain": ligand_block.get("target_chain"), "known_mutation": known_record, "forced": forced,
            "top": top, "ranked": [ranked_record(candidate, weights) for candidate in ranked]}


def print_breakdown(ranked: Sequence[Candidate]) -> None:
    """The component breakdown of the ranked candidates, as a table on stdout (`--explain`)."""
    header = f"{'#':>3}  {'mutation':<12} {'residue':<10} {'score':>6}  components"
    print(header)
    for rank, candidate in enumerate(ranked, start=1):
        parts = [f"{name}{value:+.2f}" for name, value in candidate.components.items() if value != 0.0]
        tags = [tag for tag, flag in (("lit", candidate.literature is not None), ("forced", candidate.forced))
                if flag] or ["inv"]
        line = (f"{rank:>3}  {candidate.label:<12} {candidate.site.residue_label:<10} {candidate.score:>6.2f}  "
                f"[{','.join(tags)}] {'; '.join(parts)}")
        print(line)


# ---------------------------------------------------------------------------------------------------------------
# Putting it together
# ---------------------------------------------------------------------------------------------------------------

@dataclass
class Design:
    """The result of a run: the sites, the ranking, and what decided the first entry."""
    sites: List[Site]
    ranked: List[Candidate]
    known: Optional[Tuple[Site, KnownMutation, bool]]
    forced: Optional[Dict[str, Any]]


def design(state: Mapping[str, Any], coordinates: Coordinates, weights: Weights, log: logging.Logger,
           residue: Optional[str] = None, to: Optional[str] = None, top: int = DEFAULT_TOP,
           known_vpr: Optional[Sequence[KnownMutation]] = None) -> Design:
    """Score every replacement at every interface residue and rank them (offline, no kit.json written)."""
    block = state[LIGAND_BLOCK]
    sites = build_sites(block, coordinates.structure, weights, log)
    entity = block.get("target_entity") or {}
    curated = list(load_known_vpr() if known_vpr is None else known_vpr)
    described = entry_mutations(state, coordinates, entity.get("entity_id"), log)
    known = match_known(sites, described + curated, entity.get("uniprot"), log)
    bonus = known[1] if known is not None else None
    forced_site = find_site(sites, residue) if residue is not None else None
    residue_filter = forced_site.key if forced_site is not None else None
    to_filter = replacement_letter(to) if to is not None else None
    # One of the two restricts the list; both together pin one pair at the top but leave the ranking to compare
    # it with, which is what the teacher documentation needs.
    both = residue_filter is not None and to_filter is not None
    if both and forced_site.letter == to_filter:
        msg = f"--residue {residue} --to {to}: residue {forced_site.residue_label} is already of that type"
        raise DesignError(msg)
    candidates = all_candidates(sites, weights, bonus, None if both else residue_filter,
                                None if both else to_filter)
    if not candidates:
        msg = "no replacement left to score after --residue/--to were applied"
        raise DesignError(msg)

    forced: Optional[Dict[str, Any]] = None
    first: Optional[Candidate] = None
    if both:
        first = next(candidate for candidate in candidates if candidate.pair == (residue_filter, to_filter))
        first.forced = True
        forced = {"residue": first.site.record(), "replacement": to_filter}
        if known is not None and known[0].key == residue_filter and known[1].replacement == to_filter:
            first = literature_candidate(*known, weights)
            first.forced = True
    elif known is not None:
        first = literature_candidate(*known, weights)
        msg = f"known mutation {known[1].text} is at the interface ({known[1].origin}); ranked first"
        log.info(msg)
    return Design(sites=sites, ranked=rank_candidates(candidates, first, top), known=known, forced=forced)


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Rank the interface residues of a kit and the amino-acid "
                                                 "replacements that would damage the interface most.")
    parser.add_argument("kit_dir", type=Path, help="kit directory holding kit.json, e.g. kits/1ABC")
    parser.add_argument("--residue", metavar="AUTH_NUM",
                        help="force the residue: its author number, with an insertion code if it has one (52A)")
    parser.add_argument("--to", metavar="AA", help="force the replacement amino acid, as one letter or three")
    parser.add_argument("--top", type=int, default=DEFAULT_TOP,
                        help=f"how many candidates to keep in the ranked list (default: {DEFAULT_TOP})")
    parser.add_argument("--weights", type=Path, default=WEIGHTS_FILE,
                        help="weights file to score with (default: data/mutation_weights.yaml)")
    parser.add_argument("--explain", action="store_true",
                        help="print the component breakdown of the ranked candidates on stdout")
    parser.add_argument("--force", action="store_true", help="replace an existing mutation block")
    parser.add_argument("--verbose", action="store_true", help="log the structure file and the known-mutation "
                                                                "lookups")
    args = parser.parse_args(argv)
    if args.top < 1:
        parser.error("--top must be at least 1")
    return args


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    log = get_logger(LOGGER_NAME, args.verbose)
    kit_dir = args.kit_dir
    try:
        state = kitstate.load(kit_dir)
        ligand_block = kitstate.require(state, LIGAND_BLOCK, LIGAND_SCRIPT)
    except kitstate.KitStateError as err:
        log.error(str(err))
        return 2
    if BLOCK in state and not args.force:
        msg = f"{kit_dir / kitstate.STATE_FILE} already has a '{BLOCK}' block; use --force to recompute it"
        log.info(msg)
        return 0
    path = kit_dir / str(ligand_block.get("structure_file") or "")
    if not path.is_file():
        msg = f"the structure file {path} recorded in the '{LIGAND_BLOCK}' block is missing; re-run {LIGAND_SCRIPT}"
        log.error(msg)
        return 3
    try:
        weights = load_weights(args.weights)
        msg = f"scoring with {weights.path} (sha256 {weights.sha256[:12]}), structure {path}"
        log.debug(msg)
        coordinates = read_coordinates(path)
        result = design(state, coordinates, weights, log, args.residue, args.to, args.top)
    except DesignError as err:
        log.error(str(err))
        return 1
    block = build_block(result.ranked, weights, ligand_block, result.known, result.forced, args.top)
    kitstate.record(state, BLOCK, block, SCRIPT, args)
    kitstate.save(kit_dir, state)
    if args.explain:
        print_breakdown(result.ranked)
    best = result.ranked[0]
    provenance = INVENTED if block["source"] == COMPUTED else f"{LITERATURE} ({block['source']})"
    msg = (f"{state['pdb_id']}: {len(result.sites)} interface residues, best of {len(result.ranked)} ranked "
           f"candidates {best.label} ({aa.full_name(best.from_letter)} -> {aa.full_name(best.to_letter)}), "
           f"score {best.score:.2f}, {provenance}")
    print(msg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
