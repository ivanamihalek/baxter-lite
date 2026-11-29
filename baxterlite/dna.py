"""Coding-sequence helpers shared by the steps that read or change a CDS: codon splitting and translation."""

from typing import List

from Bio.Seq import Seq


def codons(sequence: str) -> List[str]:
    """The sequence cut into consecutive triplets from its first base."""
    return [sequence[index:index + 3] for index in range(0, len(sequence), 3)]


def translate(sequence: str, table: int) -> str:
    """Translate a CDS without its stop codon, the start codon as Met (as the ribosome reads it)."""
    body = str(Seq(sequence[:-3]).translate(table=table))
    return "M" + body[1:] if body else body
