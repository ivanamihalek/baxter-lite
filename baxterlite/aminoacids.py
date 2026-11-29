"""Amino-acid reference data used by the mutation heuristics: names, volumes, polarity, charge, hydrogen-bonding
capacity, exchange groups and the atoms that carry a formal charge.

The tables are data, not heuristics: the weights that turn them into a damage score live in
`data/mutation_weights.yaml`. See doc/03_design_mutation.md for the sources.
"""

import re
from typing import Dict, Final, FrozenSet, List, Optional, Tuple

# One-letter code -> three-letter code and full name.
ONE_TO_THREE: Final[Dict[str, str]] = {
    "A": "ALA", "R": "ARG", "N": "ASN", "D": "ASP", "C": "CYS", "Q": "GLN", "E": "GLU", "G": "GLY", "H": "HIS",
    "I": "ILE", "L": "LEU", "K": "LYS", "M": "MET", "F": "PHE", "P": "PRO", "S": "SER", "T": "THR", "W": "TRP",
    "Y": "TYR", "V": "VAL"}
THREE_TO_ONE: Final[Dict[str, str]] = {three: one for one, three in ONE_TO_THREE.items()}
# Residues that stand in for a standard one in a coordinate file.
THREE_TO_ONE_EXTRA: Final[Dict[str, str]] = {"MSE": "M", "SEC": "C", "PYL": "K", "HSD": "H", "HSE": "H", "HSP": "H"}
FULL_NAME: Final[Dict[str, str]] = {
    "A": "alanine", "R": "arginine", "N": "asparagine", "D": "aspartate", "C": "cysteine", "Q": "glutamine",
    "E": "glutamate", "G": "glycine", "H": "histidine", "I": "isoleucine", "L": "leucine", "K": "lysine",
    "M": "methionine", "F": "phenylalanine", "P": "proline", "S": "serine", "T": "threonine", "W": "tryptophan",
    "Y": "tyrosine", "V": "valine"}
ALPHABET: Final[Tuple[str, ...]] = tuple(sorted(ONE_TO_THREE))

# Residue volumes in A^3 (Zamyatnin 1972, Annu. Rev. Biophys. Bioeng. 1:145), as used for packing arguments.
VOLUME: Final[Dict[str, float]] = {
    "A": 88.6, "R": 173.4, "N": 114.1, "D": 111.1, "C": 108.5, "Q": 143.8, "E": 138.4, "G": 60.1, "H": 153.2,
    "I": 166.7, "L": 166.7, "K": 168.6, "M": 162.9, "F": 189.9, "P": 112.7, "S": 89.0, "T": 116.1, "W": 227.8,
    "Y": 193.6, "V": 140.0}

# Side-chain polarity class, 0.0 apolar ... 1.0 polar. The intermediate values are the side chains that are
# amphipathic (Trp, Tyr, Thr) or weakly polar (Cys, Met, Gly, Pro).
POLARITY: Final[Dict[str, float]] = {
    "A": 0.0, "V": 0.0, "L": 0.0, "I": 0.0, "F": 0.0, "M": 0.2, "C": 0.3, "G": 0.2, "P": 0.2, "W": 0.4, "Y": 0.5,
    "T": 0.7, "S": 0.8, "H": 0.9, "N": 1.0, "Q": 1.0, "D": 1.0, "E": 1.0, "K": 1.0, "R": 1.0}

# Formal side-chain charge at pH 7; histidine is counted as half positive because it titrates in this range.
CHARGE: Final[Dict[str, float]] = {"D": -1.0, "E": -1.0, "K": 1.0, "R": 1.0, "H": 0.5}

# How well a side chain can replace a hydrogen bond, 0.0 (cannot) ... 1.0 (strong donor and acceptor).
HBOND_STRENGTH: Final[Dict[str, float]] = {
    "R": 1.0, "K": 0.9, "N": 1.0, "Q": 1.0, "D": 1.0, "E": 1.0, "H": 1.0, "S": 0.9, "T": 0.9, "Y": 0.6, "W": 0.4,
    "C": 0.3, "M": 0.1, "G": 0.0, "A": 0.0, "V": 0.0, "L": 0.0, "I": 0.0, "F": 0.0, "P": 0.0}

# Replacements too conservative to build an exercise on: within one of these groups the chemistry barely changes.
EXCHANGE_GROUPS: Final[Tuple[FrozenSet[str], ...]] = (frozenset({"I", "L", "V", "M"}), frozenset({"F", "Y"}),
                                                      frozenset({"D", "E"}), frozenset({"N", "Q"}),
                                                      frozenset({"S", "T"}), frozenset({"K", "R"}))

# Heavy atoms of a complete residue, backbone N, CA, C, O included and OXT excluded.
HEAVY_ATOMS: Final[Dict[str, int]] = {
    "A": 5, "R": 11, "N": 8, "D": 8, "C": 6, "Q": 9, "E": 9, "G": 4, "H": 10, "I": 8, "L": 8, "K": 9, "M": 8,
    "F": 11, "P": 7, "S": 6, "T": 7, "W": 14, "Y": 12, "V": 7}

BACKBONE_ATOMS: Final[FrozenSet[str]] = frozenset({"N", "CA", "C", "O", "OXT"})

# Side-chain atoms carrying a formal charge, as in doc/02_pick_ligand.md (His is taken as positive).
POSITIVE_ATOMS: Final[Dict[str, FrozenSet[str]]] = {"ARG": frozenset({"NE", "NH1", "NH2"}), "LYS": frozenset({"NZ"}),
                                                    "HIS": frozenset({"ND1", "NE2"})}
NEGATIVE_ATOMS: Final[Dict[str, FrozenSet[str]]] = {"ASP": frozenset({"OD1", "OD2"}),
                                                    "GLU": frozenset({"OE1", "OE2"})}

# `D179N`, `Asp179Asn`, `ASP179ASN` and `p.Asp179Asn`.
_MUTATION_RE: Final[re.Pattern[str]] = re.compile(r"\b(?:p\.)?(?P<from>[A-Za-z]{3}|[A-Z])(?P<position>\d{1,5})"
                                                  r"(?P<to>[A-Za-z]{3}|[A-Z])\b")


def one_letter(name: str) -> Optional[str]:
    """One-letter code of a residue name (three-letter, or already one letter), or None if it is not standard."""
    key = name.strip().upper()
    if len(key) == 1:
        return key if key in ONE_TO_THREE else None
    return THREE_TO_ONE.get(key) or THREE_TO_ONE_EXTRA.get(key)


def three_letter(name: str) -> Optional[str]:
    """Three-letter code of a residue name given in either notation, or None if it is not standard."""
    letter = one_letter(name)
    return None if letter is None else ONE_TO_THREE[letter]


def full_name(name: str) -> str:
    """Plain-language name of a residue type, for the rationale text; the input itself if it is not standard."""
    letter = one_letter(name)
    return FULL_NAME[letter] if letter else name


def label(name: str, position: int, ins_code: Optional[str] = None) -> str:
    """A residue label as a teacher reads it, e.g. `Leu223` or `Ser52A`."""
    three = three_letter(name) or name.upper()
    pretty = three[0] + three[1:].lower() if len(three) == 3 else three
    return f"{pretty}{position}{ins_code or ''}"


def hgvs_protein(wild_letter: str, position: int, replacement_letter: str) -> str:
    """Protein-level HGVS notation of a substitution, e.g. `p.Ser130Gly`."""
    def three(letter: str) -> str:
        code = ONE_TO_THREE[letter]
        return code[0] + code[1:].lower()

    return f"p.{three(wild_letter)}{position}{three(replacement_letter)}"


def is_conservative(from_letter: str, to_letter: str) -> bool:
    """True if the two residue types sit in the same exchange group, so the replacement changes little."""
    return any({from_letter, to_letter} <= group for group in EXCHANGE_GROUPS)


def charge_of(letter: str) -> float:
    return CHARGE.get(letter, 0.0)


def parse_mutations(text: Optional[str]) -> List[Tuple[str, int, str]]:
    """Point mutations in a free-text description, as (wild-type letter, position, replacement letter).

    Understands `S70G`, `Asp179Asn`, `ASP179ASN` and `p.Asp179Asn`; anything whose two residue names are not
    standard amino acids (`K53KCX`, `PRO 24 DEL`), and anything that replaces a residue by its own type, is
    ignored, as are duplicates.
    """
    found: List[Tuple[str, int, str]] = []
    for match in _MUTATION_RE.finditer(text or ""):
        wild = one_letter(match.group("from"))
        new = one_letter(match.group("to"))
        if wild is None or new is None or wild == new:
            continue
        entry = (wild, int(match.group("position")), new)
        if entry not in found:
            found.append(entry)
    return found
