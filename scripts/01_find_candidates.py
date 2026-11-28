#!/usr/bin/env python3
"""Search the PDB for bacterial protein-ligand structures suitable for an exercise kit, and rank them.

Usage: python scripts/01_find_candidates.py [-o candidates.json] [--table candidates.xlsx] [--max N]
       [--theme THEME ...] [--organism NAME_OR_TAXID] [--resolution MAX_A] [--length MIN:MAX] [--no-vpr] [--verbose]

The code falls into three groups that do not depend on each other:
query construction (`build_*`), network access (`run_search`, `fetch_data`), and result handling
(`build_candidates` and the functions it calls), so that result handling can be tested offline on fixtures.
See doc/01_find_candidates.md.
"""

import argparse
import functools
import json
import logging
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, Final, FrozenSet, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

import httpx
import yaml
from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from baxterlite.additives import is_additive, load_additives
from baxterlite.cache import DEFAULT_CACHE, ResponseCache
from baxterlite.cache import digest as _digest
from baxterlite.log import get_logger

SCRIPT: Final[str] = "scripts/01_find_candidates.py"
LOGGER_NAME: Final[str] = "01_find_candidates"
REPO: Final[Path] = Path(__file__).resolve().parents[1]
THEMES_FILE: Final[Path] = REPO / "data" / "vpr_themes.yaml"

BACTERIA_TAXID: Final[str] = "2"
ALLOWED_METHODS: Final[Tuple[str, ...]] = ("X-RAY DIFFRACTION", "ELECTRON MICROSCOPY")
RETURN_TYPE: Final[str] = "polymer_entity"
PASS_B_SORT: Final[Tuple[str, str]] = ("rcsb_accession_info.initial_release_date", "desc")
SEARCH_RETRIES: Final[int] = 3
DATA_BATCH_SIZE: Final[int] = 200

# Search attributes, verified against the rcsb-api 1.7.3 search schema.
ATTR_LINEAGE_ID: Final[str] = "rcsb_entity_source_organism.taxonomy_lineage.id"
ATTR_LINEAGE_NAME: Final[str] = "rcsb_entity_source_organism.taxonomy_lineage.name"
ATTR_POLYMER_TYPE: Final[str] = "entity_poly.rcsb_entity_polymer_type"
ATTR_LENGTH: Final[str] = "entity_poly.rcsb_sample_sequence_length"
ATTR_RESOLUTION: Final[str] = "rcsb_entry_info.resolution_combined"
ATTR_METHOD: Final[str] = "exptl.method"
ATTR_REF_DB: Final[str] = "rcsb_polymer_entity_container_identifiers.reference_sequence_identifiers.database_name"
ATTR_NONPOLYMER_COUNT: Final[str] = "rcsb_entry_info.nonpolymer_entity_count"
ATTR_PROTEIN_COUNT: Final[str] = "rcsb_entry_info.polymer_entity_count_protein"
ATTR_ANNOTATION_TYPE: Final[str] = "rcsb_polymer_entity_annotation.type"
ATTR_ANNOTATION_NAME: Final[str] = "rcsb_polymer_entity_annotation.name"
ATTR_TITLE: Final[str] = "struct.title"
ATTR_KEYWORDS: Final[str] = "struct_keywords.text"

# Data API fields fetched in batches for every hit.
_IDS: Final[str] = "rcsb_polymer_entity_container_identifiers"
_ORG: Final[str] = "rcsb_entity_source_organism"
_UNP: Final[str] = "uniprots.rcsb_uniprot_protein"
_NPE: Final[str] = "nonpolymer_entities"
ENTITY_FIELDS: Final[Tuple[str, ...]] = ("rcsb_id", "rcsb_polymer_entity.pdbx_description",
                                         "rcsb_polymer_entity.pdbx_mutation", "entity_poly.rcsb_entity_polymer_type",
                                         "entity_poly.rcsb_sample_sequence_length", f"{_IDS}.entity_id",
                                         f"{_IDS}.uniprot_ids", f"{_IDS}.reference_sequence_identifiers.database_name",
                                         f"{_IDS}.reference_sequence_identifiers.database_accession",
                                         f"{_ORG}.scientific_name", f"{_ORG}.ncbi_taxonomy_id",
                                         f"{_ORG}.rcsb_gene_name.value", f"{_UNP}.name.value",
                                         f"{_UNP}.gene.name.type", f"{_UNP}.gene.name.value")
ENTRY_FIELDS: Final[Tuple[str, ...]] = ("rcsb_id", "struct.title", "struct_keywords.pdbx_keywords",
                                        "struct_keywords.text", "exptl.method", "rcsb_entry_info.resolution_combined",
                                        "rcsb_entry_info.deposited_polymer_entity_instance_count",
                                        f"{_NPE}.nonpolymer_comp.chem_comp.id",
                                        f"{_NPE}.nonpolymer_comp.chem_comp.name",
                                        f"{_NPE}.nonpolymer_entity_instances.rcsb_nonpolymer_instance_validation_score"
                                        ".is_subject_of_investigation",
                                        "assemblies.rcsb_struct_symmetry.stoichiometry",
                                        "assemblies.pdbx_struct_assembly.oligomeric_details",
                                        f"polymer_entities.{_IDS}.entity_id",
                                        "polymer_entities.entity_poly.rcsb_entity_polymer_type",
                                        "polymer_entities.entity_poly.rcsb_sample_sequence_length",
                                        "polymer_entities.rcsb_polymer_entity.pdbx_description")

# Score contributions; see "Scoring" in doc/01_find_candidates.md.
W_VPR_THEME: Final[float] = 3.0
W_VPR_THEME_UNCONFIRMED: Final[float] = 1.5
W_EXTRA_THEME: Final[float] = 0.25
W_EXTRA_THEME_CAP: Final[float] = 0.75
W_MUTATION_VPR: Final[float] = 3.0
W_MUTATION_PLAIN: Final[float] = 1.0
W_LIGAND: Final[float] = 1.0
W_LIGAND_OF_INTEREST: Final[float] = 0.5
W_PROTEIN_PARTNER: Final[float] = 0.5
W_ADDITIVES_ONLY: Final[float] = -2.0
W_HIGH_RESOLUTION: Final[float] = 0.5
HIGH_RESOLUTION_A: Final[float] = 2.0
W_PER_EXTRA_CHAIN: Final[float] = -0.25
CHAIN_ALLOWANCE: Final[int] = 4
W_CHAINS_CAP: Final[float] = -2.0
W_LONG_ENTITY: Final[float] = -1.0

RECORD_KEYS: Final[Tuple[str, ...]] = ("pdb_id", "entity_id", "url", "title", "keywords", "method", "resolution",
                                       "organism", "taxon_id", "gene", "protein_name", "uniprot", "target_length",
                                       "polymer_entities", "protein_entity_count", "chain_count", "assembly",
                                       "nonpolymer_ids", "ligand_ids", "ligands_of_interest", "known_mutation",
                                       "mutation", "mutation_source", "vpr_themes", "vpr_themes_confirmed",
                                       "search_pass", "score", "reasons", "other_entries")

# The ranked table written to the spreadsheet: column name and width in characters.
TABLE_SHEET: Final[str] = "candidates"
TABLE_SEPARATOR: Final[str] = "; "
TABLE_COLUMNS: Final[Tuple[Tuple[str, int], ...]] = (("#", 5), ("PDB", 7), ("ent", 5), ("score", 7), ("res", 6),
                                                     ("organism", 30), ("gene", 12), ("UniProt", 12), ("ligands", 18),
                                                     ("mutation", 24), ("reasons", 120))
TABLE_TWO_DECIMALS: Final[FrozenSet[str]] = frozenset({"score", "res"})

# `pdbx_mutation` values that mean "no mutation".
_NO_MUTATION: Final[FrozenSet[str]] = frozenset({"", "no", "none", "n/a", "na", "?", ".", "wt", "wild type",
                                                 "wild-type"})
# `pdbx_mutation` values that say "mutated" without saying how; the title may then give the substitution.
_GENERIC_YES: Final[FrozenSet[str]] = frozenset({"yes", "y"})
_AA1: Final[str] = "ACDEFGHIKLMNPQRSTVWY"
_AA3: Final[str] = "Ala|Arg|Asn|Asp|Cys|Gln|Glu|Gly|His|Ile|Leu|Lys|Met|Phe|Pro|Ser|Thr|Trp|Tyr|Val"
# Residue numbers of two to four digits, which keeps domain names such as "C2A" out.
_POINT_MUTATION_RE: Final[re.Pattern[str]] = re.compile(
    rf"\b(?:[{_AA1}]\d{{2,4}}[{_AA1}]|(?:{_AA3})\d{{2,4}}(?:{_AA3}))\b")
_MUTANT_WORD_RE: Final[re.Pattern[str]] = re.compile(r"\b(?:[\w-]+\s+)?(?:mutants?|mutations?)\b", re.IGNORECASE)
# A residue replaced by a non-standard component: one-letter code, number, three-character chemical component id.
_MODIFICATION_RE: Final[re.Pattern[str]] = re.compile(r"[A-Z]\d+([A-Z][A-Z0-9]{2})")


class CandidateRejected(Exception):
    """A search hit fails one of the structural filters when checked against its metadata."""


@dataclass(frozen=True)
class Settings:
    """Everything that shapes the queries and the scoring; built from the command line and the data/ files."""
    min_length: int = 100
    max_length: int = 600
    max_resolution: float = 2.8
    organism: Optional[str] = None
    themes: Tuple[str, ...] = ()
    annotation_types: Tuple[str, ...] = ("GO", "InterPro", "Pfam")
    mutation_words: Tuple[str, ...] = ("mutant", "mutation")
    additives: Tuple[str, ...] = ()


@dataclass(frozen=True)
class SearchSpec:
    """One search request: the query object plus the paging and sorting it is run with."""
    search_pass: str
    theme: Optional[str]
    query: Any
    rows: int
    sort: Optional[Tuple[str, str]] = None


@dataclass
class Hit:
    """How a polymer entity was found: the best pass that returned it and the VPR themes it matched."""
    search_pass: str
    themes: List[str] = field(default_factory=list)


# ---------------------------------------------------------------------------------------------------------------
# Tuning files
# ---------------------------------------------------------------------------------------------------------------

def load_themes(path: Path = THEMES_FILE) -> Dict[str, Tuple[str, ...]]:
    """Read data/vpr_themes.yaml into tuples `themes`, `annotation_types` and `mutation_words`."""
    with Path(path).open(encoding="utf-8") as handle:
        raw = yaml.safe_load(handle) or {}
    keys = ("themes", "annotation_types", "mutation_words")
    return {key: tuple(str(item) for item in raw.get(key) or ()) for key in keys}


# ---------------------------------------------------------------------------------------------------------------
# Query construction (no network: query objects are only built here, never executed)
# ---------------------------------------------------------------------------------------------------------------

def _empty_schema(_self: Any, *_args: Any, **_kwargs: Any) -> Dict[str, Any]:
    return {"type": "object", "properties": {}}


@functools.cache
def import_rcsb_search() -> ModuleType:
    """Import `rcsbapi.search`, falling back to an empty attribute schema when the schema cannot be downloaded.

    rcsb-api 1.7.3 fetches the search schema at import time and ships no local copy, so without network the
    import fails. Query objects can still be built without the schema, because every attribute query here
    names its service explicitly; only running them needs the network.
    """
    rcsb_logger = logging.getLogger("rcsbapi")
    previous_level = rcsb_logger.level
    rcsb_logger.setLevel(logging.CRITICAL)
    try:
        import rcsbapi.search as search
    except RuntimeError:
        schema_module = sys.modules.get("rcsbapi.search.search_schema")
        if schema_module is None:
            raise
        schema_module.SearchSchema._reload_schema = _empty_schema
        import rcsbapi.search as search
        msg = "could not download the RCSB search schema; query objects are built without it"
        logging.getLogger(LOGGER_NAME).warning(msg)
    finally:
        rcsb_logger.setLevel(previous_level)
    return search


def _attr(attribute: str, operator: str, value: Any = None) -> Any:
    search = import_rcsb_search()
    return search.AttributeQuery(attribute, operator, value, service="text")


def build_organism_query(organism: str) -> Any:
    """A taxon id (digits) matches anywhere in the NCBI lineage; a name must equal a lineage member's name."""
    organism = organism.strip()
    if organism.isdigit():
        return _attr(ATTR_LINEAGE_ID, "exact_match", organism)
    return _attr(ATTR_LINEAGE_NAME, "exact_match", organism)


def build_structural_query(settings: Settings) -> Any:
    """The filters shared by both passes: bacterial protein of teachable size, resolution, ligand or partner."""
    search = import_rcsb_search()
    length_range = {"from": settings.min_length, "to": settings.max_length, "include_lower": True,
                    "include_upper": True}
    ligand_or_partner = search.Group("or", [_attr(ATTR_NONPOLYMER_COUNT, "greater_or_equal", 1),
                                            _attr(ATTR_PROTEIN_COUNT, "greater_or_equal", 2)])
    nodes = [_attr(ATTR_LINEAGE_ID, "exact_match", BACTERIA_TAXID), _attr(ATTR_POLYMER_TYPE, "exact_match", "Protein"),
             _attr(ATTR_LENGTH, "range", length_range),
             _attr(ATTR_RESOLUTION, "less_or_equal", settings.max_resolution),
             _attr(ATTR_METHOD, "in", list(ALLOWED_METHODS)), _attr(ATTR_REF_DB, "exact_match", "UniProt"),
             ligand_or_partner]
    if settings.organism:
        nodes.append(build_organism_query(settings.organism))
    return search.Group("and", nodes)


def build_theme_query(theme: str, settings: Settings) -> Any:
    """Full-text phrase search for the theme, or the theme phrase in a GO/InterPro/Pfam annotation name."""
    search = import_rcsb_search()
    phrase = search.TextQuery(f'"{theme}"')
    if not settings.annotation_types:
        return phrase
    annotation_nodes = [_attr(ATTR_ANNOTATION_TYPE, "in", list(settings.annotation_types)),
                        _attr(ATTR_ANNOTATION_NAME, "contains_phrase", theme)]
    annotation = search.Group("and", annotation_nodes, keep_nested=True)
    return search.Group("or", [phrase, annotation])


def build_mutation_text_query(settings: Settings) -> Any:
    """Any of the mutation words in the structure title or keywords."""
    search = import_rcsb_search()
    words = " ".join(settings.mutation_words)
    nodes = [_attr(ATTR_TITLE, "contains_words", words), _attr(ATTR_KEYWORDS, "contains_words", words)]
    return search.Group("or", nodes)


def build_searches(settings: Settings, max_hits: int) -> Tuple[List[SearchSpec], List[SearchSpec]]:
    """Return the pass A searches (two per theme: mutation-biased and plain) and the pass B search."""
    search = import_rcsb_search()
    structural = build_structural_query(settings)
    rows_a = max(2 * max_hits, 25)
    rows_b = max(5 * max_hits, 100)
    pass_a: List[SearchSpec] = []
    for theme in settings.themes:
        theme_query = build_theme_query(theme, settings)
        if settings.mutation_words:
            biased = search.Group("and", [structural, theme_query, build_mutation_text_query(settings)])
            pass_a.append(SearchSpec("A", theme, biased, rows_a))
        pass_a.append(SearchSpec("A", theme, search.Group("and", [structural, theme_query]), rows_a))
    pass_b = [SearchSpec("B", None, structural, rows_b, PASS_B_SORT)]
    return pass_a, pass_b


def iter_terminals(query_dict: Mapping[str, Any]) -> Iterable[Dict[str, Any]]:
    """Yield the `parameters` of every terminal node in a query's dictionary form."""
    if query_dict.get("type") == "terminal":
        yield query_dict["parameters"]
    for node in query_dict.get("nodes", ()):
        yield from iter_terminals(node)


# ---------------------------------------------------------------------------------------------------------------
# Network access, with a file cache under .cache/
# ---------------------------------------------------------------------------------------------------------------

def search_request(spec: SearchSpec) -> Dict[str, Any]:
    """The part of a search request that determines its result; also the cache key."""
    sort = [{"sort_by": spec.sort[0], "direction": spec.sort[1]}] if spec.sort else []
    return {"query": spec.query.to_dict(), "return_type": RETURN_TYPE, "rows": spec.rows, "sort": sort}


def run_search(spec: SearchSpec, cache: ResponseCache, log: logging.Logger) -> List[str]:
    """Run one search (first page only, `spec.rows` hits) and return polymer entity ids such as `4WMC_1`."""
    request = search_request(spec)
    key = _digest(request)
    cached = cache.get("search", key)
    if cached is not None:
        msg = f"search pass {spec.search_pass} {spec.theme or '-'}: {len(cached['result_set'])} hits (cached)"
        log.debug(msg)
        return list(cached["result_set"])
    search = import_rcsb_search()
    from rcsbapi.search.search_query import Session
    sort = [search.Sort(spec.sort[0], spec.sort[1])] if spec.sort else None
    session = Session(query=spec.query, return_type=RETURN_TYPE, rows=spec.rows, sort=sort, max_retries=SEARCH_RETRIES)
    response = session.to_dict()
    result_set = [item if isinstance(item, str) else item["identifier"] for item in response.get("result_set", [])]
    cache_entry = {"request": request, "total_count": response.get("total_count", 0), "result_set": result_set}
    cache.put("search", key, cache_entry)
    total = response.get("total_count", 0)
    msg = f"search pass {spec.search_pass} {spec.theme or '-'}: {len(result_set)} of {total} hits"
    log.debug(msg)
    return result_set


def fetch_data(input_type: str, ids: Sequence[str], fields: Sequence[str], cache: ResponseCache,
               log: logging.Logger) -> Dict[str, Dict[str, Any]]:
    """Fetch Data API records for `ids` in batches, one cache file per id; return them keyed by `rcsb_id`."""
    kind = f"data/{input_type}-{_digest(list(fields))[:12]}"
    found: Dict[str, Dict[str, Any]] = {}
    missing: List[str] = []
    for rcsb_id in dict.fromkeys(item.upper() for item in ids):
        cached = cache.get(kind, rcsb_id)
        if cached is None:
            missing.append(rcsb_id)
        else:
            found[rcsb_id] = cached
    msg = f"{input_type}: {len(found)} cached, {len(missing)} to fetch"
    log.debug(msg)
    if missing:
        from rcsbapi.data import DataQuery
        query = DataQuery(input_type=input_type, input_ids=missing, return_data_list=list(fields),
                          suppress_autocomplete_warning=True)
        response = query.exec(batch_size=DATA_BATCH_SIZE)
        for item in (response.get("data") or {}).get(input_type) or []:
            if item:
                found[item["rcsb_id"]] = item
                cache.put(kind, item["rcsb_id"], item)
    return found


# ---------------------------------------------------------------------------------------------------------------
# Result handling (offline)
# ---------------------------------------------------------------------------------------------------------------

def _dig(obj: Any, *keys: str) -> Any:
    for key in keys:
        if not isinstance(obj, Mapping):
            return None
        obj = obj.get(key)
    return obj


def add_hits(hits: Dict[str, Hit], spec: SearchSpec, entity_ids: Iterable[str]) -> None:
    """Merge search results into `hits`; pass A wins over pass B, and themes accumulate."""
    for entity_id in entity_ids:
        hit = hits.setdefault(entity_id.upper(), Hit(spec.search_pass))
        if spec.search_pass < hit.search_pass:
            hit.search_pass = spec.search_pass
        if spec.theme and spec.theme not in hit.themes:
            hit.themes.append(spec.theme)


def is_modification_only(pdbx_mutation: str) -> bool:
    """True if every item names a modified residue (`K53KCX`, `C69CSO`) rather than an amino-acid substitution."""
    tokens = [token for token in re.split(r"[\s,;/]+", pdbx_mutation) if token]
    if not tokens:
        return False
    for token in tokens:
        match = _MODIFICATION_RE.fullmatch(token)
        if match is None or match.group(1).title() in _AA3.split("|"):
            return False
    return True


def detect_mutation(pdbx_mutation: Optional[str], title: Optional[str],
                    keywords: Optional[str]) -> Tuple[bool, Optional[str], Optional[str]]:
    """Return (known_mutation, mutation text, source) from `pdbx_mutation`, else the title, else the keywords.

    `pdbx_mutation` is recorded verbatim, unless it only lists modified residues such as `K53KCX`. In the title
    and keywords, point mutations such as `S70G` or `Asp179Asn` are recorded as found; failing those, a phrase
    ending in "mutant" or "mutation". A bare `pdbx_mutation` "yes" is replaced by a point mutation from the title
    or keywords when there is one.
    """
    value = (pdbx_mutation or "").strip()
    generic = value.lower() in _GENERIC_YES
    if value.lower() not in _NO_MUTATION and not is_modification_only(value) and not generic:
        return True, value, "pdbx_mutation"
    for source, text in (("title", title), ("keywords", keywords)):
        points = list(dict.fromkeys(_POINT_MUTATION_RE.findall(text or "")))
        if points:
            return True, ", ".join(points), source
    if generic:
        return True, value, "pdbx_mutation"
    for source, text in (("title", title), ("keywords", keywords)):
        word = _MUTANT_WORD_RE.search(text or "")
        if word:
            return True, word.group(0), source
    return False, None, None


def _normalise_text(text: str) -> str:
    text = text.lower().replace("\u03b2", "beta").replace("-", " ")
    return re.sub(r"\s+", " ", text)


def confirm_themes(themes: Iterable[str], texts: Iterable[Optional[str]]) -> List[str]:
    """The themes whose phrase occurs in one of `texts` (title, keywords, protein names), ignoring case and hyphens."""
    haystack = " | ".join(_normalise_text(text) for text in texts if text)
    return [theme for theme in themes if _normalise_text(theme) in haystack]


def _gene_name(entity: Mapping[str, Any]) -> Optional[str]:
    for uniprot in entity.get("uniprots") or []:
        for gene in _dig(uniprot, "rcsb_uniprot_protein", "gene") or []:
            for name in gene.get("name") or []:
                if name.get("type") == "PRIMARY" and name.get("value"):
                    return name["value"]
    for organism in entity.get("rcsb_entity_source_organism") or []:
        for name in organism.get("rcsb_gene_name") or []:
            if name.get("value"):
                return name["value"]
    return None


def _uniprot_accessions(entity: Mapping[str, Any]) -> List[str]:
    container = entity.get("rcsb_polymer_entity_container_identifiers") or {}
    accessions = list(container.get("uniprot_ids") or [])
    if not accessions:
        references = container.get("reference_sequence_identifiers") or []
        accessions = [ref["database_accession"] for ref in references if ref.get("database_name") == "UniProt"]
    return list(dict.fromkeys(accessions))


def _ligands(entry: Mapping[str, Any]) -> Tuple[List[str], List[str]]:
    """All non-polymer component ids, and those flagged by wwPDB as ligands of interest."""
    comp_ids: List[str] = []
    of_interest: List[str] = []
    for nonpolymer in entry.get("nonpolymer_entities") or []:
        comp_id = _dig(nonpolymer, "nonpolymer_comp", "chem_comp", "id")
        if not comp_id:
            continue
        comp_ids.append(comp_id)
        for instance in nonpolymer.get("nonpolymer_entity_instances") or []:
            scores = instance.get("rcsb_nonpolymer_instance_validation_score") or []
            if any(score.get("is_subject_of_investigation") == "Y" for score in scores if score):
                of_interest.append(comp_id)
                break
    return list(dict.fromkeys(comp_ids)), list(dict.fromkeys(of_interest))


def _assembly(entry: Mapping[str, Any]) -> Optional[str]:
    assemblies = entry.get("assemblies") or []
    if not assemblies:
        return None
    first = assemblies[0]
    symmetry = first.get("rcsb_struct_symmetry") or []
    stoichiometry = ", ".join(symmetry[0].get("stoichiometry") or []) if symmetry else ""
    oligomeric = _dig(first, "pdbx_struct_assembly", "oligomeric_details") or ""
    text = f"{stoichiometry} ({oligomeric})" if stoichiometry and oligomeric else stoichiometry or oligomeric
    return text or None


def make_record(entity_id: str, hit: Hit, entity: Mapping[str, Any], entry: Mapping[str, Any],
                settings: Settings) -> Dict[str, Any]:
    """Build an unscored candidate record, or raise `CandidateRejected` if the hit fails a structural filter."""
    pdb_id, _, entity_num = entity_id.upper().partition("_")
    polymer_type = _dig(entity, "entity_poly", "rcsb_entity_polymer_type")
    length = _dig(entity, "entity_poly", "rcsb_sample_sequence_length")
    if polymer_type != "Protein":
        msg = f"target entity is {polymer_type}, not a protein"
        raise CandidateRejected(msg)
    if length is None or not settings.min_length <= length <= settings.max_length:
        msg = f"target length {length} outside {settings.min_length}-{settings.max_length}"
        raise CandidateRejected(msg)
    accessions = _uniprot_accessions(entity)
    if len(accessions) != 1:
        msg = f"{len(accessions)} UniProt references on the target entity, need exactly one"
        raise CandidateRejected(msg)

    methods = [item.get("method") for item in entry.get("exptl") or [] if item.get("method")]
    if not set(methods) & set(ALLOWED_METHODS):
        msg = f"experimental method {', '.join(methods) or 'unknown'}"
        raise CandidateRejected(msg)
    resolutions = [value for value in _dig(entry, "rcsb_entry_info", "resolution_combined") or [] if value is not None]
    resolution = min(resolutions) if resolutions else None
    if resolution is None or resolution > settings.max_resolution:
        msg = f"resolution {resolution} above {settings.max_resolution:.2f} A"
        raise CandidateRejected(msg)

    polymer_entities = []
    for poly in entry.get("polymer_entities") or []:
        poly_record = {"entity_id": _dig(poly, "rcsb_polymer_entity_container_identifiers", "entity_id"),
                       "type": _dig(poly, "entity_poly", "rcsb_entity_polymer_type"),
                       "length": _dig(poly, "entity_poly", "rcsb_sample_sequence_length"),
                       "description": _dig(poly, "rcsb_polymer_entity", "pdbx_description")}
        polymer_entities.append(poly_record)
    polymer_entities.sort(key=lambda item: int(item["entity_id"]) if str(item["entity_id"]).isdigit() else 0)
    protein_count = sum(1 for poly in polymer_entities if poly["type"] == "Protein")
    nonpolymer_ids, of_interest = _ligands(entry)
    if not nonpolymer_ids and protein_count < 2:
        msg = "no non-polymer ligand and no protein partner"
        raise CandidateRejected(msg)

    organisms = entity.get("rcsb_entity_source_organism") or [{}]
    title = _dig(entry, "struct", "title")
    keywords = _dig(entry, "struct_keywords", "text")
    pdbx_mutation = _dig(entity, "rcsb_polymer_entity", "pdbx_mutation")
    known_mutation, mutation, mutation_source = detect_mutation(pdbx_mutation, title, keywords)
    uniprots = entity.get("uniprots") or []
    uniprot_name = next((_dig(item, "rcsb_uniprot_protein", "name", "value") for item in uniprots), None)
    protein_name = uniprot_name or _dig(entity, "rcsb_polymer_entity", "pdbx_description")
    chain_count = _dig(entry, "rcsb_entry_info", "deposited_polymer_entity_instance_count")
    ligand_ids = [comp_id for comp_id in nonpolymer_ids if not is_additive(comp_id, settings.additives)]
    of_interest = [comp_id for comp_id in of_interest if comp_id in ligand_ids]
    theme_texts = [title, keywords, protein_name, _dig(entity, "rcsb_polymer_entity", "pdbx_description")]
    # Pass B hits carry no themes from the search; the theme list is then checked against the texts alone.
    confirmed = confirm_themes(hit.themes or settings.themes, theme_texts)
    vpr_themes = list(hit.themes) or list(confirmed)
    return {"pdb_id": pdb_id, "entity_id": entity_num, "url": f"https://www.rcsb.org/structure/{pdb_id}",
            "title": title, "keywords": keywords, "method": "; ".join(methods), "resolution": resolution,
            "organism": organisms[0].get("scientific_name"), "taxon_id": organisms[0].get("ncbi_taxonomy_id"),
            "gene": _gene_name(entity), "protein_name": protein_name, "uniprot": accessions[0],
            "target_length": length, "polymer_entities": polymer_entities, "protein_entity_count": protein_count,
            "chain_count": chain_count, "assembly": _assembly(entry), "nonpolymer_ids": nonpolymer_ids,
            "ligand_ids": ligand_ids, "ligands_of_interest": of_interest, "known_mutation": known_mutation,
            "mutation": mutation, "mutation_source": mutation_source, "vpr_themes": vpr_themes,
            "vpr_themes_confirmed": confirmed, "search_pass": hit.search_pass, "score": 0.0, "reasons": [],
            "other_entries": []}


def score_record(record: Dict[str, Any], settings: Settings) -> Dict[str, Any]:
    """Set `score` and `reasons` on the record (in place) and return it. Every contribution gets a reason."""
    contributions: List[Tuple[float, str]] = []
    themes = record["vpr_themes"]
    confirmed = record["vpr_themes_confirmed"]
    if confirmed:
        extra = min(W_EXTRA_THEME * (len(confirmed) - 1), W_EXTRA_THEME_CAP)
        contributions.append((W_VPR_THEME + extra, f"VPR theme: {', '.join(confirmed)}"))
    elif themes:
        phrase = f"VPR theme only in full text or annotations: {', '.join(themes)}"
        contributions.append((W_VPR_THEME_UNCONFIRMED, phrase))
    else:
        contributions.append((0.0, f"pass {record['search_pass']}: no VPR theme"))

    if record["known_mutation"]:
        described = f"described mutation ({record['mutation_source']}): {_cell(record['mutation'], 40)}"
        if confirmed:
            contributions.append((W_MUTATION_VPR, described))
        elif themes:
            contributions.append((W_MUTATION_PLAIN, f"{described}, VPR theme not confirmed"))
        else:
            contributions.append((W_MUTATION_PLAIN, f"{described}, not VPR-themed"))

    ligands = record["ligand_ids"]
    if ligands:
        contributions.append((W_LIGAND, f"ligand: {', '.join(ligands[:4])}"))
    elif record["nonpolymer_ids"]:
        contributions.append((W_ADDITIVES_ONLY, f"only additives: {', '.join(record['nonpolymer_ids'][:6])}"))
    if record["ligands_of_interest"]:
        phrase = f"wwPDB ligand of interest: {', '.join(record['ligands_of_interest'][:4])}"
        contributions.append((W_LIGAND_OF_INTEREST, phrase))
    if record["protein_entity_count"] >= 2:
        phrase = f"protein partner ({record['protein_entity_count']} protein entities)"
        contributions.append((W_PROTEIN_PARTNER, phrase))

    resolution = record["resolution"]
    if resolution is not None and resolution <= HIGH_RESOLUTION_A:
        contributions.append((W_HIGH_RESOLUTION, f"resolution {resolution:.2f} A"))
    chains = record["chain_count"] or 0
    if chains > CHAIN_ALLOWANCE:
        penalty = max(W_PER_EXTRA_CHAIN * (chains - CHAIN_ALLOWANCE), W_CHAINS_CAP)
        contributions.append((penalty, f"many chains ({chains})"))
    lengths = [poly["length"] for poly in record["polymer_entities"] if poly["length"]]
    longest = max(lengths, default=0)
    if longest > settings.max_length:
        contributions.append((W_LONG_ENTITY, f"very long entity ({longest} aa)"))

    record["score"] = round(sum(value for value, _ in contributions), 2)
    record["reasons"] = [f"{value:+.2f} {phrase}" for value, phrase in contributions]
    return record


def rank_key(record: Mapping[str, Any]) -> Tuple[float, float, str, str]:
    resolution = record["resolution"] if record["resolution"] is not None else 99.0
    return -record["score"], resolution, record["pdb_id"], record["entity_id"]


def deduplicate(records: Iterable[Dict[str, Any]], log: Optional[logging.Logger] = None) -> List[Dict[str, Any]]:
    """Rank the records and keep the best per UniProt accession and per PDB entry.

    Entries dropped for sharing the accession are listed in the kept record's `other_entries`.
    """
    kept: Dict[str, Dict[str, Any]] = {}
    seen_pdb: Set[str] = set()
    for record in sorted(records, key=rank_key):
        keeper = kept.get(record["uniprot"])
        if keeper is not None:
            if record["pdb_id"] not in keeper["other_entries"] and record["pdb_id"] != keeper["pdb_id"]:
                keeper["other_entries"].append(record["pdb_id"])
            continue
        if record["pdb_id"] in seen_pdb:
            if log:
                msg = f"{record['pdb_id']}_{record['entity_id']}: entry already listed through another entity"
                log.debug(msg)
            continue
        kept[record["uniprot"]] = record
        seen_pdb.add(record["pdb_id"])
    return list(kept.values())


def build_candidates(hits: Mapping[str, Hit], entities: Mapping[str, Mapping[str, Any]],
                     entries: Mapping[str, Mapping[str, Any]], settings: Settings,
                     log: Optional[logging.Logger] = None) -> List[Dict[str, Any]]:
    """Turn search hits plus Data API records into scored, deduplicated, ranked candidate records."""
    records = []
    for entity_id, hit in hits.items():
        pdb_id = entity_id.partition("_")[0]
        entity = entities.get(entity_id)
        entry = entries.get(pdb_id)
        try:
            if entity is None or entry is None:
                msg = "no metadata returned"
                raise CandidateRejected(msg)
            records.append(score_record(make_record(entity_id, hit, entity, entry, settings), settings))
        except CandidateRejected as err:
            if log:
                msg = f"{entity_id}: rejected, {err}"
                log.debug(msg)
    return deduplicate(records, log)


# ---------------------------------------------------------------------------------------------------------------
# Orchestration, output and CLI
# ---------------------------------------------------------------------------------------------------------------

def collect(hits: Mapping[str, Hit], settings: Settings, cache: ResponseCache,
            log: logging.Logger) -> List[Dict[str, Any]]:
    entities = fetch_data("polymer_entities", list(hits), ENTITY_FIELDS, cache, log)
    pdb_ids = [entity_id.partition("_")[0] for entity_id in hits]
    entries = fetch_data("entries", pdb_ids, ENTRY_FIELDS, cache, log)
    return build_candidates(hits, entities, entries, settings, log)


def find_candidates(settings: Settings, max_hits: int, no_vpr: bool, cache: ResponseCache,
                    log: logging.Logger) -> List[Dict[str, Any]]:
    """Run pass A (unless `no_vpr`), then pass B if fewer than `max_hits` candidates; return the top `max_hits`."""
    pass_a, pass_b = build_searches(settings, max_hits)
    hits: Dict[str, Hit] = {}
    records: List[Dict[str, Any]] = []
    if not no_vpr:
        for spec in pass_a:
            add_hits(hits, spec, run_search(spec, cache, log))
        records = collect(hits, settings, cache, log)
        msg = f"pass A: {len(hits)} polymer entities, {len(records)} candidates after filtering and deduplication"
        log.info(msg)
    if no_vpr or len(records) < max_hits:
        for spec in pass_b:
            add_hits(hits, spec, run_search(spec, cache, log))
        records = collect(hits, settings, cache, log)
        msg = f"pass B: {len(hits)} polymer entities in total, {len(records)} candidates"
        log.info(msg)
    return records[:max_hits]


def write_candidates(records: Sequence[Mapping[str, Any]], path: Path) -> None:
    path = Path(path)
    if path.parent != Path(""):
        path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(list(records), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _cell(value: Any, width: int) -> str:
    text = "-" if value in (None, "", []) else str(value)
    return text if len(text) <= width else text[:width - 1] + "~"


def table_rows(records: Sequence[Mapping[str, Any]]) -> List[List[Any]]:
    """One row per candidate in rank order, with the columns of TABLE_COLUMNS."""
    rows = []
    for rank, rec in enumerate(records, start=1):
        ligands = ",".join(rec["ligand_ids"]) or ("partner" if rec["protein_entity_count"] >= 2 else None)
        mutation = rec["mutation"] if rec["known_mutation"] else None
        rows.append([rank, rec["pdb_id"], rec["entity_id"], rec["score"], rec["resolution"], rec["organism"],
                     rec["gene"], rec["uniprot"], ligands, mutation, TABLE_SEPARATOR.join(rec["reasons"])])
    return rows


def write_table(records: Sequence[Mapping[str, Any]], path: Path) -> None:
    """The ranked table as a spreadsheet, with a bold, frozen and filterable header row."""
    path = Path(path)
    if path.parent != Path(""):
        path.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = TABLE_SHEET
    sheet.append([name for name, _ in TABLE_COLUMNS])
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for row in table_rows(records):
        sheet.append(row)
    for index, (name, width) in enumerate(TABLE_COLUMNS, start=1):
        letter = get_column_letter(index)
        sheet.column_dimensions[letter].width = width
        if name in TABLE_TWO_DECIMALS:
            for row in range(2, len(records) + 2):
                sheet[f"{letter}{row}"].number_format = "0.00"
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    workbook.save(path)


def parse_length(text: str) -> Tuple[int, int]:
    """Parse `MIN:MAX`; either side may be left empty to keep its default (100 and 600)."""
    low, sep, high = text.partition(":")
    try:
        if not sep:
            raise ValueError
        bounds = (int(low) if low.strip() else Settings.min_length, int(high) if high.strip() else Settings.max_length)
    except ValueError:
        msg = f"invalid length range {text!r}: expected MIN:MAX, e.g. 100:600"
        raise argparse.ArgumentTypeError(msg) from None
    if not 0 < bounds[0] <= bounds[1]:
        msg = f"invalid length range {text!r}: need 0 < MIN <= MAX"
        raise argparse.ArgumentTypeError(msg)
    return bounds


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Find and rank candidate PDB entries for exercise kits.")
    parser.add_argument("-o", "--output", type=Path, default=Path("candidates.json"),
                        help="where to write the candidate records (default: candidates.json)")
    parser.add_argument("--table", type=Path, metavar="PATH",
                        help="where to write the ranked table as a spreadsheet (default: OUTPUT with suffix .xlsx)")
    parser.add_argument("--max", type=int, default=20, help="number of candidates to report (default: 20)")
    parser.add_argument("--theme", action="extend", nargs="+", metavar="THEME",
                        help="VPR theme(s) for pass A, replacing the list in data/vpr_themes.yaml")
    parser.add_argument("--organism", metavar="NAME_OR_TAXID",
                        help="restrict to a taxon: NCBI taxonomy id, or exact lineage name such as 'Staphylococcus'")
    parser.add_argument("--resolution", type=float, default=Settings.max_resolution, metavar="MAX_A",
                        help=f"maximum resolution in Angstrom (default: {Settings.max_resolution:.2f})")
    parser.add_argument("--length", type=parse_length, default=(Settings.min_length, Settings.max_length),
                        metavar="MIN:MAX", help="target entity length range in residues (default: 100:600)")
    parser.add_argument("--no-vpr", action="store_true", help="skip pass A and run the structural filters only")
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE,
                        help="directory for cached RCSB responses (default: .cache in the repository)")
    parser.add_argument("--verbose", action="store_true", help="log every search, cache use and rejected hit")
    args = parser.parse_args(argv)
    if args.max < 1:
        parser.error("--max must be at least 1")
    if args.output.suffix.lower() == ".xlsx":
        parser.error("-o writes JSON; use --table for the spreadsheet")
    return args


def settings_from_args(args: argparse.Namespace) -> Settings:
    themes_config = load_themes()
    themes = tuple(args.theme) if args.theme else themes_config["themes"]
    return Settings(min_length=args.length[0], max_length=args.length[1], max_resolution=args.resolution,
                    organism=args.organism, themes=themes, annotation_types=themes_config["annotation_types"],
                    mutation_words=themes_config["mutation_words"], additives=load_additives())


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    log = get_logger(LOGGER_NAME, args.verbose)
    settings = settings_from_args(args)
    cache = ResponseCache(args.cache_dir)
    try:
        records = find_candidates(settings, args.max, args.no_vpr, cache, log)
    except (httpx.HTTPError, RuntimeError, ValueError) as err:
        msg = f"RCSB request failed: {err}"
        log.error(msg)
        return 3
    if not records:
        msg = "no candidates passed the filters"
        log.error(msg)
        return 1
    table_path = args.table or args.output.with_suffix(".xlsx")
    write_candidates(records, args.output)
    write_table(records, table_path)
    msg = f"wrote {len(records)} candidates to {args.output}, ranked table to {table_path}"
    log.info(msg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
