#!/usr/bin/env python3
"""Pick the biologically relevant ligand of a kit's PDB entry and map its interface with the target protein chain.

Usage: python scripts/02_pick_ligand.py <kit_dir> [--ligand COMP_OR_ENTITY] [--chain CHAIN] [--cutoff 4.5]
       [--assembly N|asu] [--list] [--force] [--no-annotations] [--cache-dir DIR] [--verbose]

The code falls into four groups: structure retrieval and parsing (`fetch_structure`, `load_structure`), optional
network annotations (`fetch_annotations`), candidate assessment (`enumerate_candidates`, `assess_candidates`,
`rank_candidates`), and interface mapping (`map_interface`). Everything after retrieval works offline on a parsed
structure, so it can be tested on the committed fixture. See doc/02_pick_ligand.md.
"""

import argparse
import logging
import math
import os
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Final, FrozenSet, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

import gemmi
import numpy as np
import requests
import yaml

from baxterlite import kitstate
from baxterlite.additives import is_additive, load_additives
from baxterlite.cache import DEFAULT_CACHE, ResponseCache
from baxterlite.log import get_logger

SCRIPT: Final[str] = "scripts/02_pick_ligand.py"
LOGGER_NAME: Final[str] = "02_pick_ligand"
BLOCK: Final[str] = "ligand"
REPO: Final[Path] = Path(__file__).resolve().parents[1]
COFACTORS_FILE: Final[Path] = REPO / "data" / "cofactors.yaml"
HTTP_TIMEOUT: Final[float] = 60.0
ASU: Final[str] = "asu"

# Geometry, in Angstrom.
DEFAULT_CUTOFF: Final[float] = 4.5
HBOND_MAX: Final[float] = 3.5
HBOND_MIN: Final[float] = 2.2          # anything shorter between two polar atoms is a covalent bond
SALT_BRIDGE_MAX: Final[float] = 4.0
COORDINATION_MAX: Final[float] = 3.0
BOND_TOLERANCE: Final[float] = 0.45    # bonded if closer than the sum of covalent radii plus this
PROBE: Final[float] = 1.4
METAL_RADIUS: Final[float] = 1.4
MAX_VDW_RADIUS: Final[float] = 2.0
SASA_REACH: Final[float] = 2.0 * (MAX_VDW_RADIUS + PROBE)
SPHERE_POINTS: Final[int] = 96

# Score contributions; see "Scoring" in doc/02_pick_ligand.md.
W_ADDITIVE: Final[float] = -4.0
W_FEW_ATOMS: Final[float] = -1.5
MIN_HEAVY_ATOMS: Final[int] = 7
W_PER_ATOM: Final[float] = 0.1
W_SIZE_CAP: Final[float] = 3.0
W_HIGH_B: Final[float] = -1.5
HIGH_B_RATIO: Final[float] = 1.5
W_LOW_OCCUPANCY: Final[float] = -1.0
FULL_OCCUPANCY: Final[float] = 0.99
W_SURFACE: Final[float] = -2.0
SURFACE_BURIED_FRACTION: Final[float] = 0.5
SURFACE_MAX_RESIDUES: Final[int] = 4
W_DEEP_POCKET: Final[float] = 2.0
DEEP_BURIED_FRACTION: Final[float] = 0.7
W_HALF_BURIED: Final[float] = 1.0
W_PER_RESIDUE: Final[float] = 0.15
W_RESIDUES_CAP: Final[float] = 2.0
BSA_PER_POINT: Final[float] = 250.0
W_BSA_CAP: Final[float] = 3.0
W_SCATTERED: Final[float] = -1.5
SCATTERED_COPIES_PER_CHAIN: Final[float] = 3.0
W_SUBJECT_OF_INVESTIGATION: Final[float] = 3.0
W_COFACTOR: Final[float] = 2.0
W_DRUGBANK: Final[float] = 1.5
W_ANNOTATED_SITE: Final[float] = 2.0
W_METAL_SITE: Final[float] = 2.0
W_LOOSE_METAL: Final[float] = -1.0
METAL_MIN_PARTNERS: Final[int] = 3
METAL_BURIED_PARTNERS: Final[int] = 2
METAL_BURIED_FRACTION: Final[float] = 0.75
W_CRYSTAL_CONTACT: Final[float] = -3.0
CRYSTAL_CONTACT_BSA: Final[float] = 400.0
SUBSTANTIAL_BSA: Final[float] = 800.0
PARTNER_BSA_PER_POINT: Final[float] = 400.0
W_PARTNER_CAP: Final[float] = 5.0
W_HOMO_OLIGOMER: Final[float] = -2.0

# Kinds of candidate, recorded as `entity_type`.
NON_POLYMER: Final[str] = "non-polymer"
METAL: Final[str] = "metal"
BRANCHED: Final[str] = "branched"
POLYMER: Final[str] = "polymer"
WATER: Final[str] = "water"
_ENTITY_TYPES: Final[Dict[Any, str]] = {gemmi.EntityType.Polymer: POLYMER, gemmi.EntityType.NonPolymer: NON_POLYMER,
                                        gemmi.EntityType.Branched: BRANCHED, gemmi.EntityType.Water: WATER,
                                        gemmi.EntityType.Unknown: NON_POLYMER}
_PROTEIN_TYPES: Final[FrozenSet[Any]] = frozenset({gemmi.PolymerType.PeptideL, gemmi.PolymerType.PeptideD})

BLOCK_KEYS: Final[Tuple[str, ...]] = ("source", "structure_file", "assembly", "cutoff_angstrom", "target_chain",
                                      "target_entity", "chosen", "rejected", "interface")
CANDIDATE_KEYS: Final[Tuple[str, ...]] = ("id", "entity_type", "entity_id", "chain", "label_asym_id", "auth_seq_id",
                                          "auth_ins_code", "name", "formula", "copies", "target_chain",
                                          "heavy_atoms", "contact_residues", "buried_fraction", "buried_area",
                                          "plausible", "score", "reasons")
INTERFACE_KEYS: Final[Tuple[str, ...]] = ("auth_seq_id", "auth_ins_code", "label_seq_id", "residue", "min_distance",
                                          "contacts", "buried_area", "hydrogen_bond", "salt_bridge", "rsa")

# Maximum accessible surface area per residue, theoretical values of Tien et al. (2013), PLoS ONE 8:e80635.
MAX_ASA: Final[Dict[str, float]] = {"A": 129.0, "R": 274.0, "N": 195.0, "D": 193.0, "C": 167.0, "Q": 225.0,
                                    "E": 223.0, "G": 104.0, "H": 224.0, "I": 197.0, "L": 201.0, "K": 236.0,
                                    "M": 224.0, "F": 240.0, "P": 159.0, "S": 155.0, "T": 172.0, "W": 285.0,
                                    "Y": 263.0, "V": 174.0}

# Polar atoms of the standard amino acids. Backbone N (not in proline) is a donor, backbone O and OXT acceptors.
_SIDE_CHAIN_DONORS: Final[Dict[str, FrozenSet[str]]] = {
    "ARG": frozenset({"NE", "NH1", "NH2"}), "ASN": frozenset({"ND2"}), "GLN": frozenset({"NE2"}),
    "HIS": frozenset({"ND1", "NE2"}), "LYS": frozenset({"NZ"}), "SER": frozenset({"OG"}), "THR": frozenset({"OG1"}),
    "TYR": frozenset({"OH"}), "TRP": frozenset({"NE1"})}
_SIDE_CHAIN_ACCEPTORS: Final[Dict[str, FrozenSet[str]]] = {
    "ASP": frozenset({"OD1", "OD2"}), "GLU": frozenset({"OE1", "OE2"}), "ASN": frozenset({"OD1"}),
    "GLN": frozenset({"OE1"}), "HIS": frozenset({"ND1", "NE2"}), "SER": frozenset({"OG"}),
    "THR": frozenset({"OG1"}), "TYR": frozenset({"OH"})}
_POSITIVE: Final[Dict[str, FrozenSet[str]]] = {"ARG": frozenset({"NE", "NH1", "NH2"}), "LYS": frozenset({"NZ"}),
                                               "HIS": frozenset({"ND1", "NE2"})}
_NEGATIVE: Final[Dict[str, FrozenSet[str]]] = {"ASP": frozenset({"OD1", "OD2"}), "GLU": frozenset({"OE1", "OE2"})}


class PickError(Exception):
    """The structure, the options or the candidates do not allow a ligand to be picked."""


# ---------------------------------------------------------------------------------------------------------------
# Parsed structure
# ---------------------------------------------------------------------------------------------------------------

@dataclass
class EntityInfo:
    """One entity of the entry, with its UniProt reference if any."""
    entity_id: str
    kind: str
    is_protein: bool
    description: str
    length: int
    uniprot: Optional[str] = None
    # (first label_seq_id, last label_seq_id, UniProt position of the first) per aligned segment
    unp_segments: List[Tuple[int, int, int]] = field(default_factory=list)


@dataclass
class ResidueInfo:
    """One residue of the model used; `atoms` index into the atom arrays of `Structure`."""
    chain: str
    asu_chain: str
    in_asu: bool
    subchain: str
    entity_id: str
    kind: str
    name: str
    auth_seq_id: int
    auth_ins_code: Optional[str]
    label_seq_id: Optional[int]
    atoms: np.ndarray


@dataclass
class Structure:
    """The model used (asymmetric unit or biological assembly), flattened into arrays of heavy atoms."""
    pdb_id: str
    assembly: str
    model: gemmi.Model
    search: gemmi.NeighborSearch
    xyz: np.ndarray
    radius: np.ndarray
    b_iso: np.ndarray
    occupancy: np.ndarray
    element: List[str]
    atom_name: List[str]
    atom_residue: np.ndarray
    is_polymer: np.ndarray
    residues: List[ResidueInfo]
    entities: Dict[str, EntityInfo]
    chem_comp: Dict[str, Tuple[str, Optional[str]]]
    subject_of_investigation: FrozenSet[str]
    mark_index: Dict[Tuple[int, int, int], int]
    first_last: Dict[str, Tuple[int, int]] = field(default_factory=dict)

    def near(self, atoms: Iterable[int], radius: float) -> np.ndarray:
        """Indices of all atoms within `radius` of any of `atoms` (the atoms themselves included)."""
        found: Set[int] = set()
        for index in atoms:
            position = gemmi.Position(*self.xyz[index])
            for mark in self.search.find_atoms(position, "\0", radius=radius):
                hit = self.mark_index.get((mark.chain_idx, mark.residue_idx, mark.atom_idx))
                if hit is not None:
                    found.add(hit)
        return np.array(sorted(found), dtype=int)

    def residue_label(self, residue_index: int) -> str:
        residue = self.residues[residue_index]
        icode = residue.auth_ins_code or ""
        return f"{residue.name} {residue.auth_seq_id}{icode}"


def _table(block: gemmi.cif.Block, prefix: str, columns: Sequence[str]) -> List[Dict[str, Optional[str]]]:
    """Rows of an mmCIF category as dictionaries; missing columns and values `?` and `.` become None."""
    table = block.find(prefix, list(columns))
    rows: List[Dict[str, Optional[str]]] = []
    for row in table:
        values: Dict[str, Optional[str]] = {}
        for index, column in enumerate(columns):
            name = column.lstrip("?")
            raw = row[index] if row.has(index) else None
            values[name] = None if raw is None or raw in ("?", ".") else gemmi.cif.as_string(raw)
        rows.append(values)
    return rows


def read_entities(st: gemmi.Structure, block: gemmi.cif.Block) -> Dict[str, EntityInfo]:
    """Entities of the entry with their descriptions and UniProt segments (from _struct_ref and _struct_ref_seq)."""
    entity_rows = _table(block, "_entity.", ["id", "?pdbx_description"])
    descriptions = {row["id"]: row["pdbx_description"] or "" for row in entity_rows}
    entities: Dict[str, EntityInfo] = {}
    for entity in st.entities:
        kind = _ENTITY_TYPES.get(entity.entity_type, NON_POLYMER)
        is_protein = kind == POLYMER and entity.polymer_type in _PROTEIN_TYPES
        entities[entity.name] = EntityInfo(entity.name, kind, is_protein, descriptions.get(entity.name, ""),
                                           len(entity.full_sequence))
    refs: Dict[str, Tuple[str, str]] = {}
    for row in _table(block, "_struct_ref.", ["id", "db_name", "entity_id", "?pdbx_db_accession"]):
        if (row["db_name"] or "").upper() == "UNP" and row["pdbx_db_accession"] and row["entity_id"] in entities:
            refs[row["id"]] = (row["entity_id"], row["pdbx_db_accession"])
    ref_seq_columns = ["ref_id", "seq_align_beg", "seq_align_end", "db_align_beg"]
    for row in _table(block, "_struct_ref_seq.", ref_seq_columns):
        if row["ref_id"] not in refs or None in (row["seq_align_beg"], row["seq_align_end"], row["db_align_beg"]):
            continue
        entity_id, accession = refs[row["ref_id"]]
        info = entities[entity_id]
        info.uniprot = info.uniprot or accession
        segment = (int(row["seq_align_beg"]), int(row["seq_align_end"]), int(row["db_align_beg"]))
        if accession == info.uniprot and segment not in info.unp_segments:
            info.unp_segments.append(segment)
    for entity_id, accession in refs.values():
        entities[entity_id].uniprot = entities[entity_id].uniprot or accession
    return entities


def read_chem_comp(block: gemmi.cif.Block) -> Dict[str, Tuple[str, Optional[str]]]:
    """Chemical component id -> (name, formula), from _chem_comp."""
    rows = _table(block, "_chem_comp.", ["id", "?name", "?formula"])
    return {row["id"].upper(): (row["name"] or "", row["formula"]) for row in rows if row["id"]}


def read_subject_of_investigation(block: gemmi.cif.Block) -> FrozenSet[str]:
    """Component ids that the depositors flagged as the subject of investigation (_pdbx_entity_instance_feature)."""
    rows = _table(block, "_pdbx_entity_instance_feature.", ["feature_type", "?comp_id"])
    flagged = {row["comp_id"].upper() for row in rows
               if row["comp_id"] and "SUBJECT OF INVESTIGATION" in (row["feature_type"] or "").upper()}
    return frozenset(flagged)


def build_model(st: gemmi.Structure, assembly: str) -> Tuple[gemmi.Model, Dict[str, Tuple[str, bool]]]:
    """The model for `assembly` (a name from _pdbx_struct_assembly, or `asu`), and for every chain of it the
    asymmetric-unit chain it copies plus whether the copy is untransformed. Chains copied by a non-identity
    operator are named `<chain>-<operator>`; untransformed chains keep their names."""
    if assembly == ASU:
        model = st[0].clone()
        return model, {chain.name: (chain.name, True) for chain in model}
    found = next((item for item in st.assemblies if item.name == assembly), None)
    if found is None:
        names = ", ".join(item.name for item in st.assemblies) or "none"
        msg = f"assembly {assembly!r} not in the entry (available: {names}, or asu)"
        raise PickError(msg)
    model = gemmi.Model("1")
    origin: Dict[str, Tuple[str, bool]] = {}
    for generator in found.generators:
        subchains = set(generator.subchains)
        chains = set(generator.chains)
        for operator in generator.operators:
            identity = operator.transform.is_identity()
            for chain in st[0]:
                selected = [res for res in chain if res.subchain in subchains or chain.name in chains]
                if not selected:
                    continue
                name = chain.name if identity else f"{chain.name}-{operator.name}"
                if model.find_chain(name) is None:
                    model.add_chain(gemmi.Chain(name))
                    origin[name] = (chain.name, identity)
                target = model.find_chain(name)
                for res in selected:
                    copy = res.clone()
                    if not identity:
                        for atom in copy:
                            atom.pos = gemmi.Position(operator.transform.apply(atom.pos))
                    target.add_residue(copy)
    return model, origin


def default_assembly(st: gemmi.Structure) -> str:
    """The first biological assembly of the entry, or `asu` if it defines none."""
    return st.assemblies[0].name if len(st.assemblies) else ASU


def load_structure(path: Path, pdb_id: str, assembly: Optional[str] = None,
                   cutoff: float = DEFAULT_CUTOFF) -> Structure:
    """Parse an mmCIF file (plain or gzipped) into a `Structure` for the requested assembly."""
    block = gemmi.cif.read(str(path)).sole_block()
    st = gemmi.make_structure_from_block(block)
    st.setup_entities()
    st.remove_hydrogens()
    st.remove_alternative_conformations()
    st.remove_empty_chains()
    chosen_assembly = assembly or default_assembly(st)
    model, origin = build_model(st, chosen_assembly)
    entities = read_entities(st, block)

    coords: List[Tuple[float, float, float]] = []
    radii: List[float] = []
    b_iso: List[float] = []
    occupancy: List[float] = []
    elements: List[str] = []
    names: List[str] = []
    owner: List[int] = []
    polymer_flags: List[bool] = []
    residues: List[ResidueInfo] = []
    mark_index: Dict[Tuple[int, int, int], int] = {}
    first_last: Dict[str, Tuple[int, int]] = {}
    for chain_idx, chain in enumerate(model):
        asu_chain, in_asu = origin.get(chain.name, (chain.name, True))
        for residue_idx, res in enumerate(chain):
            kind = _ENTITY_TYPES.get(res.entity_type, NON_POLYMER)
            start = len(coords)
            for atom_idx, atom in enumerate(res):
                element = atom.element
                mark_index[(chain_idx, residue_idx, atom_idx)] = len(coords)
                coords.append((atom.pos.x, atom.pos.y, atom.pos.z))
                radii.append(METAL_RADIUS if element.is_metal else min(element.vdw_r, MAX_VDW_RADIUS))
                b_iso.append(atom.b_iso)
                occupancy.append(atom.occ)
                elements.append(element.name.upper())
                names.append(atom.name)
                owner.append(len(residues))
                polymer_flags.append(kind == POLYMER)
            icode = res.seqid.icode.strip() or None
            label_seq = res.label_seq if kind == POLYMER and res.label_seq is not None else None
            residues.append(ResidueInfo(chain.name, asu_chain, in_asu, res.subchain, res.entity_id or "", kind,
                                        res.name, res.seqid.num, icode, label_seq,
                                        np.arange(start, len(coords), dtype=int)))
            if kind == POLYMER:
                index = len(residues) - 1
                first, _last = first_last.get(chain.name, (index, index))
                first_last[chain.name] = (first, index)
    search = gemmi.NeighborSearch(model, gemmi.UnitCell(), max(cutoff, SASA_REACH, COORDINATION_MAX)).populate()
    return Structure(pdb_id=pdb_id, assembly=chosen_assembly, model=model, search=search,
                     xyz=np.array(coords, dtype=float).reshape(-1, 3), radius=np.array(radii, dtype=float),
                     b_iso=np.array(b_iso, dtype=float), occupancy=np.array(occupancy, dtype=float),
                     element=elements, atom_name=names, atom_residue=np.array(owner, dtype=int),
                     is_polymer=np.array(polymer_flags, dtype=bool), residues=residues, entities=entities,
                     chem_comp=read_chem_comp(block), subject_of_investigation=read_subject_of_investigation(block),
                     mark_index=mark_index, first_last=first_last)


# ---------------------------------------------------------------------------------------------------------------
# Network: structure file and optional annotations
# ---------------------------------------------------------------------------------------------------------------

def structure_url(pdb_id: str) -> str:
    return f"https://files.rcsb.org/download/{pdb_id.upper()}.cif.gz"


def existing_structure(work_dir: Path, pdb_id: str) -> Optional[Path]:
    """A structure file already in `work/`: `<PDB>.cif.gz` or `<PDB>.cif`."""
    for name in (f"{pdb_id}.cif.gz", f"{pdb_id}.cif"):
        path = work_dir / name
        if path.is_file():
            return path
    return None


def fetch_structure(pdb_id: str, work_dir: Path, force: bool, log: logging.Logger) -> Path:
    """Download the entry's mmCIF into `work/` once; reuse the file on later runs unless `force`."""
    present = existing_structure(work_dir, pdb_id)
    if present is not None and not force:
        msg = f"using {present}"
        log.debug(msg)
        return present
    url = structure_url(pdb_id)
    msg = f"downloading {url}"
    log.info(msg)
    response = requests.get(url, timeout=HTTP_TIMEOUT)
    response.raise_for_status()
    work_dir.mkdir(parents=True, exist_ok=True)
    target = work_dir / f"{pdb_id}.cif.gz"
    fd, tmp_name = tempfile.mkstemp(dir=work_dir, prefix=f".{pdb_id}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(response.content)
        os.replace(tmp_name, target)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise
    return target


def _get_json(url: str, cache: ResponseCache, kind: str, key: str, log: logging.Logger) -> Optional[Any]:
    """GET a JSON document through the cache; a 404 is cached as None, other failures are logged and skipped."""
    cached = cache.get(kind, key)
    if cached is not None:
        return cached.get("body")
    try:
        response = requests.get(url, timeout=HTTP_TIMEOUT)
        if response.status_code == 404:
            body = None
        else:
            response.raise_for_status()
            body = response.json()
    except (requests.RequestException, ValueError) as err:
        msg = f"annotation request {url} failed: {err}"
        log.warning(msg)
        return None
    entry = {"url": url, "body": body}
    cache.put(kind, key, entry)
    return body


def uniprot_sites(accession: str, cache: ResponseCache, log: logging.Logger) -> Dict[int, str]:
    """UniProt position -> feature type for the active, binding and other sites of an accession. An inactive
    (demerged) accession is followed to the first replacement that has site features."""
    queue = [accession]
    seen: Set[str] = set()
    while queue:
        current = queue.pop(0)
        if current in seen:
            continue
        seen.add(current)
        url = f"https://rest.uniprot.org/uniprotkb/{current}.json?fields=ft_act_site,ft_binding,ft_site"
        body = _get_json(url, cache, "uniprot", current, log)
        if not body:
            continue
        sites: Dict[int, str] = {}
        for feature in body.get("features") or []:
            location = feature.get("location") or {}
            start = (location.get("start") or {}).get("value")
            end = (location.get("end") or {}).get("value")
            if isinstance(start, int) and isinstance(end, int):
                for position in range(start, end + 1):
                    sites.setdefault(position, feature.get("type", "site"))
        if sites:
            return sites
        queue.extend((body.get("inactiveReason") or {}).get("mergeDemergeTo") or [])
    return {}


def drugbank_ids(comp_ids: Iterable[str], cache: ResponseCache, log: logging.Logger) -> Dict[str, str]:
    """Component id -> DrugBank accession, from the RCSB chemical component records."""
    found: Dict[str, str] = {}
    for comp_id in sorted(set(comp_ids)):
        url = f"https://data.rcsb.org/rest/v1/core/chemcomp/{comp_id}"
        body = _get_json(url, cache, "chemcomp", comp_id, log)
        accession = ((body or {}).get("rcsb_chem_comp_container_identifiers") or {}).get("drugbank_id")
        if accession:
            found[comp_id] = accession
    return found


@dataclass
class Annotations:
    """Evidence from outside the coordinate file; all of it optional."""
    site_labels: Dict[int, str] = field(default_factory=dict)     # label_seq_id of the target entity -> site type
    drugbank: Dict[str, str] = field(default_factory=dict)
    ligands_of_interest: FrozenSet[str] = frozenset()


def sites_to_label(entity: EntityInfo, sites: Mapping[int, str]) -> Dict[int, str]:
    """Translate UniProt site positions to label_seq_id through the entity's aligned segments."""
    labelled: Dict[int, str] = {}
    for label_begin, label_end, db_begin in entity.unp_segments:
        for label_seq in range(label_begin, label_end + 1):
            position = db_begin + label_seq - label_begin
            if position in sites:
                labelled[label_seq] = sites[position]
    return labelled


def fetch_annotations(structure: Structure, target_entity: str, comp_ids: Iterable[str], cache: ResponseCache,
                      log: logging.Logger) -> Annotations:
    entity = structure.entities[target_entity]
    labels: Dict[int, str] = {}
    if entity.uniprot:
        labels = sites_to_label(entity, uniprot_sites(entity.uniprot, cache, log))
    msg = f"UniProt {entity.uniprot or '-'}: {len(labels)} annotated site residues in the structure"
    log.debug(msg)
    return Annotations(site_labels=labels, drugbank=drugbank_ids(comp_ids, cache, log))


def load_cofactors(path: Path = COFACTORS_FILE) -> FrozenSet[str]:
    """Read data/cofactors.yaml: chemical component ids of common cofactors, upper-cased."""
    with Path(path).open(encoding="utf-8") as handle:
        raw = yaml.safe_load(handle) or {}
    return frozenset(str(item).upper() for item in raw.get("cofactors") or ())


# ---------------------------------------------------------------------------------------------------------------
# Geometry: solvent accessible surface (Shrake-Rupley) and bonds
# ---------------------------------------------------------------------------------------------------------------

def _sphere(count: int) -> np.ndarray:
    """Evenly spread unit vectors (golden spiral)."""
    k = np.arange(count) + 0.5
    polar = np.arccos(1.0 - 2.0 * k / count)
    azimuth = math.pi * (1.0 + math.sqrt(5.0)) * k
    return np.column_stack((np.cos(azimuth) * np.sin(polar), np.sin(azimuth) * np.sin(polar), np.cos(polar)))


_SPHERE: Final[np.ndarray] = _sphere(SPHERE_POINTS)


def sasa(xyz: np.ndarray, radii: np.ndarray, occ_xyz: np.ndarray, occ_radii: np.ndarray) -> np.ndarray:
    """Solvent accessible area (A^2) of each query atom among the occluding atoms; radii include the probe.
    A query atom may be among the occluders: atoms at the same position are skipped."""
    area = np.zeros(len(xyz))
    for i in range(len(xyz)):
        delta = occ_xyz - xyz[i]
        dist2 = np.einsum("ij,ij->i", delta, delta)
        reach = radii[i] + occ_radii
        mask = (dist2 < reach * reach) & (dist2 > 1e-6)
        exposed = 1.0
        if mask.any():
            points = xyz[i] + _SPHERE * radii[i]
            diff = points[:, None, :] - occ_xyz[mask][None, :, :]
            hidden = (np.einsum("ijk,ijk->ij", diff, diff) < (occ_radii[mask] ** 2)[None, :]).any(axis=1)
            exposed = 1.0 - hidden.mean()
        area[i] = 4.0 * math.pi * radii[i] ** 2 * exposed
    return area


def atom_sasa(structure: Structure, query: np.ndarray, occluders: np.ndarray) -> np.ndarray:
    radii = structure.radius + PROBE
    return sasa(structure.xyz[query], radii[query], structure.xyz[occluders], radii[occluders])


def pair_burial(structure: Structure, ligand: np.ndarray, receptor: np.ndarray) -> Dict[int, float]:
    """Atom index -> area (A^2) it loses when ligand and receptor come together, for the atoms that lose any;
    the two-body system is considered alone, without the rest of the model."""
    ligand_set = set(ligand.tolist())
    receptor_set = set(receptor.tolist())
    touched_receptor = [i for i in structure.near(ligand, SASA_REACH) if i in receptor_set]
    if not touched_receptor:
        return {}
    touched_ligand = [i for i in structure.near(touched_receptor, SASA_REACH) if i in ligand_set]
    query = np.array(touched_receptor + touched_ligand, dtype=int)
    occluders = np.array([i for i in structure.near(query, SASA_REACH) if i in ligand_set or i in receptor_set])
    occ_ligand = np.array([i for i in occluders if i in ligand_set], dtype=int)
    occ_receptor = np.array([i for i in occluders if i in receptor_set], dtype=int)
    together = atom_sasa(structure, query, occluders)
    alone_receptor = atom_sasa(structure, query[:len(touched_receptor)], occ_receptor)
    alone_ligand = atom_sasa(structure, query[len(touched_receptor):], occ_ligand)
    alone = np.concatenate((alone_receptor, alone_ligand))
    return {int(index): float(lost) for index, lost in zip(query, alone - together) if lost > 1e-6}


def buried_fraction(structure: Structure, ligand: np.ndarray) -> float:
    """Fraction of the ligand's own accessible surface covered by the polymer chains of the model."""
    ligand_set = set(ligand.tolist())
    around = structure.near(ligand, SASA_REACH)
    environment = np.array([i for i in around if i in ligand_set or structure.is_polymer[i]], dtype=int)
    free = atom_sasa(structure, ligand, ligand).sum()
    if free <= 0.0:
        return 1.0
    bound = atom_sasa(structure, ligand, environment).sum()
    return float(1.0 - bound / free)


def bonded_neighbours(structure: Structure, atoms: np.ndarray) -> Dict[int, List[int]]:
    """Bonds within a group of atoms inferred from distances and covalent radii."""
    covalent = np.array([gemmi.Element(structure.element[i]).covalent_r for i in atoms])
    xyz = structure.xyz[atoms]
    neighbours: Dict[int, List[int]] = {int(i): [] for i in atoms}
    for a in range(len(atoms)):
        dist = np.linalg.norm(xyz - xyz[a], axis=1)
        for b in np.nonzero((dist > 0.1) & (dist < covalent + covalent[a] + BOND_TOLERANCE))[0]:
            neighbours[int(atoms[a])].append(int(atoms[b]))
    return neighbours


# ---------------------------------------------------------------------------------------------------------------
# Polar atom typing (no hydrogens: donors, acceptors and charges are inferred from atom names or bonds)
# ---------------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class PolarRole:
    donor: bool = False
    acceptor: bool = False
    charge: int = 0


_NO_ROLE: Final[PolarRole] = PolarRole()


def amino_acid_role(structure: Structure, atom: int) -> PolarRole:
    """Donor/acceptor/charge of an atom of a polymer residue, from the residue and atom names."""
    residue_index = int(structure.atom_residue[atom])
    residue = structure.residues[residue_index]
    name = structure.atom_name[atom]
    element = structure.element[atom]
    if element not in ("N", "O"):
        return _NO_ROLE
    first, last = structure.first_last.get(residue.chain, (-1, -1))
    if name == "N":
        charge = 1 if residue_index == first else 0
        return PolarRole(donor=residue.name != "PRO", acceptor=False, charge=charge)
    if name == "OXT":
        return PolarRole(acceptor=True, charge=-1)
    if name == "O":
        charge = -1 if residue_index == last and _has_oxt(structure, residue) else 0
        return PolarRole(acceptor=True, charge=charge)
    standard = gemmi.find_tabulated_residue(residue.name)
    if standard is None or not standard.is_amino_acid():
        return PolarRole(donor=True, acceptor=True)
    donor = name in _SIDE_CHAIN_DONORS.get(residue.name, frozenset())
    acceptor = name in _SIDE_CHAIN_ACCEPTORS.get(residue.name, frozenset())
    charge = 1 if name in _POSITIVE.get(residue.name, frozenset()) else 0
    charge = -1 if name in _NEGATIVE.get(residue.name, frozenset()) else charge
    return PolarRole(donor=donor, acceptor=acceptor, charge=charge)


def _has_oxt(structure: Structure, residue: ResidueInfo) -> bool:
    return any(structure.atom_name[i] == "OXT" for i in residue.atoms)


def small_molecule_roles(structure: Structure, atoms: np.ndarray) -> Dict[int, PolarRole]:
    """Roles of the atoms of a non-polymer ligand: every N and O may donate and accept; charged groups
    (phosphate, sulfate, carboxylate; amine, amidine, guanidine, quaternary N) are recognised from bonds."""
    bonds = bonded_neighbours(structure, atoms)
    element = structure.element
    roles: Dict[int, PolarRole] = {}
    for atom in atoms.tolist():
        if element[atom] not in ("N", "O"):
            continue
        roles[atom] = PolarRole(donor=True, acceptor=True, charge=_group_charge(structure, atom, bonds))
    return roles


def _group_charge(structure: Structure, atom: int, bonds: Mapping[int, List[int]]) -> int:
    element = structure.element
    partners = bonds.get(atom, [])
    if element[atom] == "O" and len(partners) == 1:
        centre = partners[0]
        terminal_o = [i for i in bonds.get(centre, []) if element[i] == "O" and len(bonds.get(i, [])) == 1]
        if element[centre] == "P":
            return -1
        if element[centre] == "S" and len([i for i in bonds.get(centre, []) if element[i] == "O"]) >= 3:
            return -1
        if element[centre] == "C" and len(terminal_o) == 2 and len(bonds.get(centre, [])) == 3:
            return -1
        return 0
    if element[atom] == "N":
        if len(partners) == 4:
            return 1
        for centre in partners:
            if element[centre] != "C":
                continue
            nitrogens = [i for i in bonds.get(centre, []) if element[i] == "N"]
            terminal_n = [i for i in nitrogens if len(bonds.get(i, [])) == 1]
            if len(nitrogens) == 3 or (len(terminal_n) >= 2 and len(bonds.get(centre, [])) == 3):
                return 1
        if len(partners) == 1 and element[partners[0]] == "C":
            distance = float(np.linalg.norm(structure.xyz[atom] - structure.xyz[partners[0]]))
            if distance >= 1.45:
                return 1
    return 0


def ligand_roles(structure: Structure, candidate: "Candidate") -> Dict[int, PolarRole]:
    if candidate.kind == POLYMER:
        return {int(atom): amino_acid_role(structure, int(atom)) for atom in candidate.atoms}
    if candidate.kind == METAL:
        return {}
    return small_molecule_roles(structure, candidate.atoms)


# ---------------------------------------------------------------------------------------------------------------
# Candidates
# ---------------------------------------------------------------------------------------------------------------

@dataclass
class Candidate:
    """A bound entity that could be the ligand of the exercise."""
    kind: str
    component: str                     # chemical component id, joined ids of a glycan, or polymer entity id
    chain: str
    residue_indices: List[int]
    atoms: np.ndarray
    name: str = ""
    formula: Optional[str] = None
    copies: int = 1
    target_chain: Optional[str] = None
    in_asu: bool = True
    target_in_asu: bool = True
    features: Dict[str, Any] = field(default_factory=dict)
    contributions: List[Tuple[float, str]] = field(default_factory=list)
    excluded: Optional[str] = None
    score: float = 0.0

    @property
    def plausible(self) -> bool:
        return self.excluded is None and self.score > 0.0

    @property
    def reasons(self) -> List[str]:
        if self.excluded is not None:
            return [self.excluded]
        return [f"{weight:+.2f} {text}" for weight, text in self.contributions]


def candidate_label(structure: Structure, candidate: Candidate) -> str:
    if candidate.kind == WATER:
        return f"HOH ({candidate.copies} molecules)"
    if candidate.kind == POLYMER:
        return f"entity {candidate.component} chain {candidate.chain}"
    if candidate.kind == BRANCHED:
        return f"{candidate.component} chain {candidate.chain}"
    residue = structure.residues[candidate.residue_indices[0]]
    return f"{candidate.component} {candidate.chain}:{residue.auth_seq_id}{residue.auth_ins_code or ''}"


def target_entity_id(structure: Structure, chain: Optional[str], hint_entity: Optional[str]) -> str:
    """The protein entity the exercise is about: that of `--chain`, else the hint from the `candidate` block,
    else the longest protein entity with a UniProt reference, else the longest protein entity."""
    proteins = {key: info for key, info in structure.entities.items() if info.is_protein}
    present = {res.entity_id for res in structure.residues if res.kind == POLYMER}
    if chain is not None:
        entity_ids = {res.entity_id for res in structure.residues if res.chain == chain and res.kind == POLYMER}
        protein_ids = sorted(entity_ids & proteins.keys())
        if not protein_ids:
            msg = f"chain {chain} is not a protein chain of the model used"
            raise PickError(msg)
        return protein_ids[0]
    if hint_entity in proteins and hint_entity in present:
        return hint_entity
    usable = [info for key, info in proteins.items() if key in present]
    if not usable:
        msg = "the model contains no protein chain"
        raise PickError(msg)
    usable.sort(key=lambda info: (info.uniprot is not None, info.length, -_entity_number(info.entity_id)),
                reverse=True)
    return usable[0].entity_id


def _entity_number(entity_id: str) -> int:
    return int(entity_id) if entity_id.isdigit() else 0


def target_chains(structure: Structure, entity_id: str, chain: Optional[str]) -> List[str]:
    """Polymer chains of the target entity that are untransformed asymmetric-unit chains (or just `--chain`)."""
    if chain is not None:
        return [chain]
    names = {res.chain for res in structure.residues if res.kind == POLYMER and res.entity_id == entity_id
             and res.in_asu}
    if not names:
        names = {res.chain for res in structure.residues if res.kind == POLYMER and res.entity_id == entity_id}
    return sorted(names)


def enumerate_candidates(structure: Structure) -> List[Candidate]:
    """Every non-polymer residue, branched (glycan) chain and polymer chain, plus one record for all waters."""
    candidates: List[Candidate] = []
    waters = 0
    groups: Dict[Tuple[str, str, str], List[int]] = {}
    for index, residue in enumerate(structure.residues):
        if residue.kind == WATER:
            waters += 1
        elif residue.kind == NON_POLYMER:
            groups[(NON_POLYMER, residue.chain, str(index))] = [index]
        else:
            groups.setdefault((residue.kind, residue.chain, residue.subchain if residue.kind == BRANCHED else ""),
                              []).append(index)
    for (kind, chain, _key), indices in groups.items():
        residues = [structure.residues[i] for i in indices]
        atoms = np.concatenate([res.atoms for res in residues]) if residues else np.array([], dtype=int)
        if len(atoms) == 0:
            continue
        first = residues[0]
        if kind == NON_POLYMER:
            is_metal = len(atoms) == 1 and gemmi.Element(structure.element[atoms[0]]).is_metal
            name, formula = structure.chem_comp.get(first.name.upper(), ("", None))
            candidates.append(Candidate(METAL if is_metal else NON_POLYMER, first.name.upper(), chain, indices,
                                        atoms, name=name, formula=formula, in_asu=first.in_asu))
        else:
            entity = structure.entities.get(first.entity_id)
            description = entity.description if entity else ""
            component = first.entity_id if kind == POLYMER else "+".join(res.name for res in residues)
            candidates.append(Candidate(kind, component, chain, indices, atoms, name=description,
                                        in_asu=first.in_asu))
    copies: Dict[Tuple[str, str], int] = {}
    for candidate in candidates:
        key = (candidate.kind, candidate.component)
        copies[key] = copies.get(key, 0) + 1
    for candidate in candidates:
        candidate.copies = copies[(candidate.kind, candidate.component)]
    if waters:
        candidates.append(Candidate(WATER, "HOH", "", [], np.array([], dtype=int), name="water", copies=waters,
                                    excluded="solvent (water)"))
    return candidates


def contacts(structure: Structure, atoms: np.ndarray, chains: Iterable[str],
             cutoff: float) -> Dict[int, List[Tuple[int, int, float]]]:
    """Residue index -> (residue atom, ligand atom, distance) for every heavy-atom pair within `cutoff` between
    `atoms` and the polymer residues of `chains`, found with gemmi.NeighborSearch."""
    wanted = set(chains)
    own = set(atoms.tolist())
    found: Dict[int, List[Tuple[int, int, float]]] = {}
    for ligand_atom in atoms.tolist():
        position = gemmi.Position(*structure.xyz[ligand_atom])
        for mark in structure.search.find_atoms(position, "\0", radius=cutoff):
            other = structure.mark_index.get((mark.chain_idx, mark.residue_idx, mark.atom_idx))
            if other is None or other in own or not structure.is_polymer[other]:
                continue
            residue_index = int(structure.atom_residue[other])
            if structure.residues[residue_index].chain not in wanted:
                continue
            distance = float(np.linalg.norm(structure.xyz[other] - structure.xyz[ligand_atom]))
            if distance <= cutoff:
                found.setdefault(residue_index, []).append((other, ligand_atom, distance))
    return found


def coordination_partners(structure: Structure, atom: int) -> List[str]:
    """Protein N, O and S atoms within coordination distance of a metal ion, e.g. 'HIS 263 NE2'."""
    partners: List[str] = []
    position = gemmi.Position(*structure.xyz[atom])
    for mark in structure.search.find_atoms(position, "\0", radius=COORDINATION_MAX):
        other = structure.mark_index.get((mark.chain_idx, mark.residue_idx, mark.atom_idx))
        if other is None or not structure.is_polymer[other] or structure.element[other] not in ("N", "O", "S"):
            continue
        if np.linalg.norm(structure.xyz[other] - structure.xyz[atom]) <= COORDINATION_MAX:
            residue = structure.residue_label(int(structure.atom_residue[other]))
            partners.append(f"{residue} {structure.atom_name[other]}")
    return sorted(partners)


@dataclass
class Context:
    """What the assessment needs besides the candidates themselves."""
    target_entity: str
    target_chains: List[str]
    cutoff: float
    additives: Tuple[str, ...]
    cofactors: FrozenSet[str]
    annotations: Annotations
    structure_mean_b: float
    subject_of_investigation: FrozenSet[str] = frozenset()


def make_context(structure: Structure, target_entity: str, chains: List[str], cutoff: float,
                 annotations: Optional[Annotations] = None, additives: Optional[Tuple[str, ...]] = None,
                 cofactors: Optional[FrozenSet[str]] = None) -> Context:
    polymer_b = structure.b_iso[structure.is_polymer]
    mean_b = float(polymer_b.mean()) if len(polymer_b) else 0.0
    return Context(target_entity=target_entity, target_chains=chains, cutoff=cutoff,
                   additives=load_additives() if additives is None else additives,
                   cofactors=load_cofactors() if cofactors is None else cofactors,
                   annotations=annotations or Annotations(), structure_mean_b=mean_b,
                   subject_of_investigation=structure.subject_of_investigation)


def assess_candidates(structure: Structure, candidates: List[Candidate], context: Context) -> List[Candidate]:
    """Find each candidate's target chain, compute its features and score it. Copies made by symmetry that touch
    no target chain are dropped; everything else is returned, scored or excluded with a reason."""
    kept: List[Candidate] = []
    target_set = set(context.target_chains)
    for candidate in candidates:
        if candidate.kind == WATER:
            kept.append(candidate)
            continue
        eligible = sorted(target_set - {candidate.chain}) if candidate.kind == POLYMER else context.target_chains
        if not eligible:
            continue
        found = contacts(structure, candidate.atoms, eligible, context.cutoff)
        per_chain: Dict[str, Tuple[int, int]] = {}
        for residue_index, pairs in found.items():
            chain = structure.residues[residue_index].chain
            n_residues, n_pairs = per_chain.get(chain, (0, 0))
            per_chain[chain] = (n_residues + 1, n_pairs + len(pairs))
        if not per_chain:
            if not candidate.in_asu:
                continue
            chains_text = ", ".join(eligible) if eligible else "none"
            candidate.excluded = f"no contact with the target chain ({chains_text}) within {context.cutoff:.2f} A"
            kept.append(candidate)
            continue
        candidate.target_chain = max(per_chain, key=lambda name: (per_chain[name], name in target_set, name))
        candidate.target_in_asu = any(res.in_asu for res in structure.residues if res.chain == candidate.target_chain)
        chain_contacts = {index: pairs for index, pairs in found.items()
                          if structure.residues[index].chain == candidate.target_chain}
        describe(structure, candidate, chain_contacts, context)
        score(candidate, context)
        kept.append(candidate)
    return kept


def describe(structure: Structure, candidate: Candidate, chain_contacts: Mapping[int, List[Tuple[int, int, float]]],
             context: Context) -> None:
    """Fill in `candidate.features` from the coordinates."""
    atoms = candidate.atoms
    receptor = np.concatenate([res.atoms for res in structure.residues
                               if res.chain == candidate.target_chain and res.kind == POLYMER])
    burial = pair_burial(structure, atoms, receptor)
    features: Dict[str, Any] = {"heavy_atoms": int(len(atoms)), "mean_b": float(structure.b_iso[atoms].mean()),
                                "mean_occupancy": float(structure.occupancy[atoms].mean()),
                                "contact_residues": len(chain_contacts),
                                "contact_pairs": sum(len(pairs) for pairs in chain_contacts.values()),
                                "buried_area": float(sum(burial.values())), "burial": burial,
                                "contact_labels": sorted(structure.residues[i].label_seq_id or 0
                                                         for i in chain_contacts)}
    features["buried_fraction"] = None if candidate.kind == POLYMER else buried_fraction(structure, atoms)
    if candidate.kind == METAL:
        features["coordination"] = coordination_partners(structure, int(atoms[0]))
    if candidate.kind == POLYMER:
        partner_entity = structure.residues[candidate.residue_indices[0]].entity_id
        features["same_entity"] = partner_entity == context.target_entity
    candidate.features = features


def score(candidate: Candidate, context: Context) -> None:
    """Sum the score contributions; see "Scoring" in doc/02_pick_ligand.md."""
    features = candidate.features
    contributions: List[Tuple[float, str]] = []
    n_residues = features["contact_residues"]
    bsa = features["buried_area"]
    if candidate.kind == POLYMER:
        if bsa < CRYSTAL_CONTACT_BSA:
            contributions.append((W_CRYSTAL_CONTACT, f"crystal contact, interface {bsa:.2f} A^2"))
        else:
            quality = "substantial interface" if bsa >= SUBSTANTIAL_BSA else "interface"
            contributions.append((min(bsa / PARTNER_BSA_PER_POINT, W_PARTNER_CAP), f"{quality} {bsa:.2f} A^2"))
        if features["same_entity"]:
            text = f"homo-oligomer partner (same entity as chain {candidate.target_chain})"
            contributions.append((W_HOMO_OLIGOMER, text))
        _finish(candidate, contributions, context)
        return

    component = candidate.component
    fraction = features["buried_fraction"]
    additive = candidate.kind != BRANCHED and is_additive(component, context.additives)
    if candidate.kind == METAL:
        partners = features["coordination"]
        coordinated = len(partners) >= METAL_MIN_PARTNERS or (len(partners) >= METAL_BURIED_PARTNERS
                                                               and fraction >= METAL_BURIED_FRACTION)
        if coordinated:
            text = f"metal site: {len(partners)} protein coordination partners ({', '.join(partners)})"
            contributions.append((W_METAL_SITE, text))
            if additive:
                contributions.append((0.0, "on the additive list, kept because it is protein-coordinated"))
        else:
            if additive:
                contributions.append((W_ADDITIVE, "buffer, salt or cryoprotectant component"))
            contributions.append((W_LOOSE_METAL, _count(len(partners), "protein coordination partner")))
    else:
        if additive:
            contributions.append((W_ADDITIVE, "buffer, salt or cryoprotectant component"))
        n_atoms = features["heavy_atoms"]
        if n_atoms < MIN_HEAVY_ATOMS:
            contributions.append((W_FEW_ATOMS, _count(n_atoms, "heavy atom")))
        else:
            contributions.append((min(n_atoms * W_PER_ATOM, W_SIZE_CAP), _count(n_atoms, "heavy atom")))
    mean_b = features["mean_b"]
    if context.structure_mean_b > 0.0 and mean_b > HIGH_B_RATIO * context.structure_mean_b:
        text = f"mean B {mean_b:.2f} A^2 vs structure mean {context.structure_mean_b:.2f} A^2"
        contributions.append((W_HIGH_B, text))
    if features["mean_occupancy"] < FULL_OCCUPANCY:
        contributions.append((W_LOW_OCCUPANCY, f"occupancy {features['mean_occupancy']:.2f}"))
    percent = 100.0 * fraction
    if fraction < SURFACE_BURIED_FRACTION and n_residues <= SURFACE_MAX_RESIDUES:
        text = f"surface, {_count(n_residues, 'contacting residue')} (buried {percent:.2f}%)"
        contributions.append((W_SURFACE, text))
    elif fraction >= DEEP_BURIED_FRACTION:
        contributions.append((W_DEEP_POCKET, f"deep pocket, buried {percent:.2f}%"))
    elif fraction >= SURFACE_BURIED_FRACTION:
        contributions.append((W_HALF_BURIED, f"half buried, {percent:.2f}%"))
    contributions.append((min(n_residues * W_PER_RESIDUE, W_RESIDUES_CAP), _count(n_residues, "contacting residue")))
    contributions.append((min(bsa / BSA_PER_POINT, W_BSA_CAP), f"buried area {bsa:.2f} A^2"))
    chains = max(len(context.target_chains), 1)
    if candidate.copies / chains >= SCATTERED_COPIES_PER_CHAIN and component not in _flagged(context):
        contributions.append((W_SCATTERED, f"{candidate.copies} copies in the structure"))
    _finish(candidate, contributions, context)


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"


def _flagged(context: Context) -> FrozenSet[str]:
    return context.subject_of_investigation | context.annotations.ligands_of_interest


def _finish(candidate: Candidate, contributions: List[Tuple[float, str]], context: Context) -> None:
    """Add the annotation-based contributions and total the score."""
    component = candidate.component
    annotations = context.annotations
    if candidate.kind in (NON_POLYMER, METAL, BRANCHED):
        if component in _flagged(context):
            contributions.append((W_SUBJECT_OF_INVESTIGATION, "annotated as subject of investigation"))
        if component in context.cofactors:
            contributions.append((W_COFACTOR, "known cofactor (data/cofactors.yaml)"))
        if component in annotations.drugbank:
            contributions.append((W_DRUGBANK, f"DrugBank {annotations.drugbank[component]}"))
    sites = sorted(label for label in candidate.features["contact_labels"] if label in annotations.site_labels)
    if sites:
        kinds = sorted({annotations.site_labels[label].lower() for label in sites})
        text = f"contacts UniProt {', '.join(kinds)} residues (label_seq_id {', '.join(str(s) for s in sites)})"
        contributions.append((W_ANNOTATED_SITE, text))
    candidate.contributions = contributions
    candidate.score = round(sum(weight for weight, _text in contributions), 2)


def rank_candidates(structure: Structure, candidates: Iterable[Candidate]) -> List[Candidate]:
    """Plausible candidates first, then by score; symmetry copies after the asymmetric-unit originals."""
    def key(candidate: Candidate) -> Tuple[Any, ...]:
        return (not candidate.plausible, candidate.excluded is not None, -candidate.score,
                not candidate.target_in_asu, not candidate.in_asu, candidate_label(structure, candidate))
    return sorted(candidates, key=key)


def find_forced(structure: Structure, ranked: Sequence[Candidate], spec: str) -> Candidate:
    """The candidate named by `--ligand`: `COMP`, `COMP:CHAIN` or `COMP:CHAIN:RESNUM`; a polymer entity is named
    by its entity id, optionally with a chain (`2:B`). The best-ranked match wins."""
    parts = spec.strip().split(":")
    wanted = parts[0].upper()
    chain = parts[1] if len(parts) > 1 and parts[1] else None
    number = parts[2] if len(parts) > 2 and parts[2] else None
    matches: List[Candidate] = []
    for candidate in ranked:
        if candidate.kind == WATER or candidate.component.upper() != wanted:
            continue
        if chain is not None and candidate.chain != chain:
            continue
        if number is not None:
            residue = structure.residues[candidate.residue_indices[0]]
            if f"{residue.auth_seq_id}{residue.auth_ins_code or ''}" != number:
                continue
        matches.append(candidate)
    if not matches:
        available = ", ".join(sorted({c.component for c in ranked if c.kind != WATER}))
        msg = f"--ligand {spec}: no such candidate (available: {available})"
        raise PickError(msg)
    touching = [candidate for candidate in matches if candidate.excluded is None]
    if not touching:
        msg = f"--ligand {spec}: {matches[0].excluded}"
        raise PickError(msg)
    return touching[0]


def relative_accessibility(structure: Structure, residue_indices: Sequence[int],
                           ligand: np.ndarray) -> Dict[int, Optional[float]]:
    """Residue index -> accessible area relative to the Tien et al. maximum, among the polymer chains of the
    model without the ligand; None for residues that are not amino acids."""
    if not residue_indices:
        return {}
    query = np.concatenate([structure.residues[i].atoms for i in residue_indices])
    ligand_set = set(ligand.tolist())
    occluders = np.array([i for i in structure.near(query, SASA_REACH)
                          if structure.is_polymer[i] and i not in ligand_set], dtype=int)
    areas = dict(zip(query.tolist(), atom_sasa(structure, query, occluders).tolist()))
    result: Dict[int, Optional[float]] = {}
    for index in residue_indices:
        residue = structure.residues[index]
        standard = gemmi.find_tabulated_residue(residue.name)
        letter = standard.one_letter_code.upper() if standard is not None and standard.is_amino_acid() else ""
        if letter not in MAX_ASA:
            result[index] = None
            continue
        result[index] = sum(areas[i] for i in residue.atoms.tolist()) / MAX_ASA[letter]
    return result


def map_interface(structure: Structure, candidate: Candidate, cutoff: float) -> List[Dict[str, Any]]:
    """One record per residue of the target chain with a heavy atom within `cutoff` of a ligand heavy atom."""
    chain = candidate.target_chain
    found = contacts(structure, candidate.atoms, [chain], cutoff)
    polar = contacts(structure, candidate.atoms, [chain], max(HBOND_MAX, SALT_BRIDGE_MAX))
    roles = ligand_roles(structure, candidate)
    burial = candidate.features.get("burial")
    if burial is None:
        receptor = np.concatenate([res.atoms for res in structure.residues if res.chain == chain
                                   and res.kind == POLYMER])
        burial = pair_burial(structure, candidate.atoms, receptor)
    rsa = relative_accessibility(structure, sorted(found), candidate.atoms)
    records: List[Dict[str, Any]] = []
    for index in sorted(found, key=lambda i: (structure.residues[i].label_seq_id or 0, i)):
        residue = structure.residues[index]
        pairs = found[index]
        hydrogen_bond = False
        salt_bridge = False
        for residue_atom, ligand_atom, distance in polar.get(index, []):
            mine = amino_acid_role(structure, residue_atom)
            theirs = roles.get(ligand_atom, _NO_ROLE)
            if HBOND_MIN <= distance <= HBOND_MAX:
                if (mine.donor and theirs.acceptor) or (mine.acceptor and theirs.donor):
                    hydrogen_bond = True
            if distance <= SALT_BRIDGE_MAX and mine.charge * theirs.charge < 0:
                salt_bridge = True
        buried = sum(burial.get(i, 0.0) for i in residue.atoms.tolist())
        relative = rsa.get(index)
        record = {"auth_seq_id": residue.auth_seq_id, "auth_ins_code": residue.auth_ins_code,
                  "label_seq_id": residue.label_seq_id, "residue": residue.name,
                  "min_distance": round(min(distance for _a, _b, distance in pairs), 2), "contacts": len(pairs),
                  "buried_area": round(buried, 2), "hydrogen_bond": hydrogen_bond, "salt_bridge": salt_bridge,
                  "rsa": None if relative is None else round(relative, 2)}
        records.append(record)
    return records


# ---------------------------------------------------------------------------------------------------------------
# The `ligand` block
# ---------------------------------------------------------------------------------------------------------------

def _round(value: Optional[float]) -> Optional[float]:
    return None if value is None else round(float(value), 2)


def candidate_record(structure: Structure, candidate: Candidate) -> Dict[str, Any]:
    residue = structure.residues[candidate.residue_indices[0]] if candidate.residue_indices else None
    single = candidate.kind in (NON_POLYMER, METAL) and residue is not None
    features = candidate.features
    return {"id": candidate.component, "entity_type": candidate.kind,
            "entity_id": residue.entity_id if residue else None, "chain": candidate.chain or None,
            "label_asym_id": residue.subchain if residue else None,
            "auth_seq_id": residue.auth_seq_id if single else None,
            "auth_ins_code": residue.auth_ins_code if single else None, "name": candidate.name,
            "formula": candidate.formula, "copies": candidate.copies, "target_chain": candidate.target_chain,
            "heavy_atoms": int(len(candidate.atoms)) if residue else None,
            "contact_residues": features.get("contact_residues"),
            "buried_fraction": _round(features.get("buried_fraction")),
            "buried_area": _round(features.get("buried_area")), "plausible": candidate.plausible,
            "score": candidate.score if candidate.excluded is None else None, "reasons": candidate.reasons}


def lost_reason(structure: Structure, candidate: Candidate, chosen: Candidate, overridden: Optional[Candidate],
                spec: Optional[str]) -> str:
    """Why a candidate was not chosen, in one phrase."""
    if candidate.excluded is not None:
        return candidate.excluded
    if candidate is overridden:
        return f"overridden by --ligand {spec}"
    if not candidate.plausible:
        negatives = [text for weight, text in candidate.contributions if weight < 0.0]
        return "; ".join(negatives) if negatives else f"score {candidate.score:.2f} is not above zero"
    return f"outscored by {candidate_label(structure, chosen)} ({candidate.score:.2f} vs {chosen.score:.2f})"


def target_entity_record(structure: Structure, entity_id: str, chain: str) -> Dict[str, Any]:
    entity = structure.entities[entity_id]
    subchains = sorted({res.subchain for res in structure.residues if res.chain == chain and res.kind == POLYMER})
    return {"entity_id": entity_id, "label_asym_id": subchains[0] if subchains else None,
            "description": entity.description, "length": entity.length, "uniprot": entity.uniprot}


def build_block(structure: Structure, ranked: Sequence[Candidate], chosen: Candidate, spec: Optional[str],
                cutoff: float, structure_file: str, target_entity: str) -> Dict[str, Any]:
    """The `ligand` block of kit.json; see doc/02_pick_ligand.md."""
    overridden = ranked[0] if spec is not None and ranked[0] is not chosen and ranked[0].plausible else None
    chosen_record = candidate_record(structure, chosen)
    chosen_record["forced"] = spec is not None
    rejected: List[Dict[str, Any]] = []
    for candidate in ranked:
        if candidate is chosen:
            continue
        record = candidate_record(structure, candidate)
        record["reason"] = lost_reason(structure, candidate, chosen, overridden, spec)
        rejected.append(record)
    return {"source": structure_url(structure.pdb_id), "structure_file": structure_file,
            "assembly": structure.assembly, "cutoff_angstrom": cutoff, "target_chain": chosen.target_chain,
            "target_entity": target_entity_record(structure, target_entity, chosen.target_chain),
            "chosen": chosen_record, "rejected": rejected, "interface": map_interface(structure, chosen, cutoff)}


# ---------------------------------------------------------------------------------------------------------------
# Putting it together
# ---------------------------------------------------------------------------------------------------------------

@dataclass
class Analysis:
    structure: Structure
    target_entity: str
    context: Context
    ranked: List[Candidate]


def analyse(structure: Structure, chain: Optional[str] = None, cutoff: float = DEFAULT_CUTOFF,
            hints: Optional[Mapping[str, Any]] = None, annotations: Optional[Annotations] = None) -> Analysis:
    """Choose the target entity and chains, then enumerate, assess and rank the candidates (offline)."""
    hints = hints or {}
    hint_entity = hints.get("entity_id")
    entity_id = target_entity_id(structure, chain, None if hint_entity is None else str(hint_entity))
    if hints.get("uniprot") and structure.entities[entity_id].uniprot is None:
        structure.entities[entity_id].uniprot = str(hints["uniprot"])
    annotations = annotations or Annotations()
    interesting = frozenset(str(item).upper() for item in hints.get("ligands_of_interest") or ())
    annotations.ligands_of_interest = annotations.ligands_of_interest | interesting
    context = make_context(structure, entity_id, target_chains(structure, entity_id, chain), cutoff, annotations)
    candidates = assess_candidates(structure, enumerate_candidates(structure), context)
    return Analysis(structure, entity_id, context, rank_candidates(structure, candidates))


def choose(analysis: Analysis, spec: Optional[str]) -> Candidate:
    if spec is not None:
        return find_forced(analysis.structure, analysis.ranked, spec)
    best = analysis.ranked[0] if analysis.ranked else None
    if best is None or not best.plausible:
        label = candidate_label(analysis.structure, best) if best else "none"
        msg = f"no plausible ligand (best candidate: {label}); use --list to inspect and --ligand to force one"
        raise PickError(msg)
    return best


def print_ranking(analysis: Analysis) -> None:
    structure = analysis.structure
    chains = ", ".join(analysis.context.target_chains)
    print(f"# {structure.pdb_id}, assembly {structure.assembly}, target entity {analysis.target_entity} "
          f"(chains {chains})")
    header = f"{'#':>3}  {'score':>7}  {'ok':<3} {'candidate':<24} {'type':<12} {'target':<7} {'atoms':>5} " \
             f"{'res':>4} {'buried':>7}  reasons"
    print(header)
    for rank, candidate in enumerate(analysis.ranked, start=1):
        features = candidate.features
        fraction = features.get("buried_fraction")
        buried = f"{100.0 * fraction:.2f}%" if fraction is not None else "-"
        score_text = f"{candidate.score:.2f}" if candidate.excluded is None else "-"
        atoms = len(candidate.atoms) if len(candidate.atoms) else "-"
        line = f"{rank:>3}  {score_text:>7}  {'yes' if candidate.plausible else 'no':<3} " \
               f"{candidate_label(structure, candidate):<24} {candidate.kind:<12} {candidate.target_chain or '-':<7} " \
               f"{atoms:>5} {features.get('contact_residues', '-'):>4} {buried:>7}  {'; '.join(candidate.reasons)}"
        print(line)


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Pick the relevant ligand of a kit's structure and map its "
                                                 "interface with the target protein chain.")
    parser.add_argument("kit_dir", type=Path, help="kit directory holding kit.json, e.g. kits/1ABC")
    parser.add_argument("--ligand", metavar="COMP_OR_ENTITY",
                        help="force the ligand: component id or polymer entity id, optionally :CHAIN[:RESNUM]")
    parser.add_argument("--chain", help="target protein chain (default: longest protein chain with a UniProt "
                                        "reference)")
    parser.add_argument("--cutoff", type=float, default=DEFAULT_CUTOFF,
                        help=f"interface distance cutoff in Angstrom (default: {DEFAULT_CUTOFF:.2f})")
    parser.add_argument("--assembly", metavar="N|asu",
                        help="biological assembly to use, or asu for the asymmetric unit (default: assembly 1)")
    parser.add_argument("--list", action="store_true", help="print the ranked candidates and exit; kit.json is "
                                                            "not written")
    parser.add_argument("--force", action="store_true", help="download the structure again and replace an "
                                                             "existing ligand block")
    parser.add_argument("--no-annotations", action="store_true",
                        help="do not query UniProt and RCSB for site and drug annotations")
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE,
                        help="directory for cached annotation responses (default: .cache in the repository)")
    parser.add_argument("--verbose", action="store_true", help="log the structure file and annotation lookups")
    args = parser.parse_args(argv)
    if args.cutoff <= 0.0:
        parser.error("--cutoff must be positive")
    if args.assembly is not None and args.assembly.lower() == ASU:
        args.assembly = ASU
    return args


def annotation_components(structure: Structure, additives: Sequence[str]) -> List[str]:
    """Components worth an RCSB lookup: organic, not on the additive list, not tiny."""
    sizes: Dict[str, int] = {}
    for residue in structure.residues:
        if residue.kind == NON_POLYMER:
            sizes[residue.name.upper()] = max(sizes.get(residue.name.upper(), 0), len(residue.atoms))
    return sorted(comp for comp, size in sizes.items() if size >= MIN_HEAVY_ATOMS and not is_additive(comp, additives))


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    log = get_logger(LOGGER_NAME, args.verbose)
    kit_dir = args.kit_dir
    try:
        state = kitstate.load(kit_dir)
    except kitstate.KitStateError as err:
        log.error(str(err))
        return 2
    if BLOCK in state and not args.force and not args.list:
        msg = f"{kit_dir / kitstate.STATE_FILE} already has a '{BLOCK}' block; use --force to recompute it"
        log.info(msg)
        return 0
    pdb_id = state["pdb_id"]
    work_dir = kit_dir / "work"
    try:
        path = fetch_structure(pdb_id, work_dir, args.force and not args.list, log)
    except requests.RequestException as err:
        msg = f"could not download the structure of {pdb_id}: {err}"
        log.error(msg)
        return 3
    try:
        structure = load_structure(path, pdb_id, args.assembly, args.cutoff)
        hints = state.get("candidate") or {}
        annotations = Annotations()
        if not args.no_annotations:
            cache = ResponseCache(args.cache_dir, namespace="annotations")
            preliminary = target_entity_id(structure, args.chain, None if hints.get("entity_id") is None
                                           else str(hints["entity_id"]))
            components = annotation_components(structure, load_additives())
            annotations = fetch_annotations(structure, preliminary, components, cache, log)
        analysis = analyse(structure, args.chain, args.cutoff, hints, annotations)
        if args.list:
            print_ranking(analysis)
            return 0
        chosen = choose(analysis, args.ligand)
        structure_file = path.relative_to(kit_dir).as_posix() if path.is_relative_to(kit_dir) else str(path)
        block = build_block(structure, analysis.ranked, chosen, args.ligand, args.cutoff, structure_file,
                            analysis.target_entity)
    except PickError as err:
        log.error(str(err))
        return 1
    kitstate.record(state, BLOCK, block, SCRIPT, args)
    kitstate.save(kit_dir, state)
    forced = " (forced)" if args.ligand else ""
    msg = f"{pdb_id}: ligand {candidate_label(structure, chosen)}{forced}, target chain {chosen.target_chain}, " \
          f"{len(block['interface'])} interface residues at {args.cutoff:.2f} A"
    print(msg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
