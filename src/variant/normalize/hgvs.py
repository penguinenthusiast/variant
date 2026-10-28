"""Parse protein-level HGVS (one- or three-letter) into a canonical, CIViC-style form.

Accepted shapes, with or without a leading "p.":

    L858R  Leu858Arg  W1038*  Trp1038Ter        substitution / nonsense
    R1275fs  L747fs*2                            frameshift
    E746_A750del  E746_A750delELREA  T790del     deletion (trailing sequence checked, then dropped)
    A767_V769dup  A767_V769dupASV  S768dup       duplication
    A763_Y764insFQEA                              insertion
    L747_P753delinsS  D770delinsGY               deletion-insertion

The canonical form uses one-letter codes and drops redundant trailing sequence, so that
"p.Ala767_Val769dup" and CIViC's "A767_V769dupASV" compare equal.
"""

import re
from dataclasses import dataclass
from enum import StrEnum

THREE_TO_ONE = {
    "Ala": "A",
    "Arg": "R",
    "Asn": "N",
    "Asp": "D",
    "Cys": "C",
    "Gln": "Q",
    "Glu": "E",
    "Gly": "G",
    "His": "H",
    "Ile": "I",
    "Leu": "L",
    "Lys": "K",
    "Met": "M",
    "Phe": "F",
    "Pro": "P",
    "Ser": "S",
    "Thr": "T",
    "Trp": "W",
    "Tyr": "Y",
    "Val": "V",
    "Ter": "*",
}
ONE = "ACDEFGHIKLMNPQRSTVWY"


class Kind(StrEnum):
    SUBSTITUTION = "substitution"
    NONSENSE = "nonsense"
    FRAMESHIFT = "frameshift"
    DELETION = "deletion"
    DUPLICATION = "duplication"
    INSERTION = "insertion"
    DELINS = "delins"


class HgvsError(ValueError):
    pass


@dataclass(frozen=True)
class ProteinChange:
    kind: Kind
    start: int
    end: int
    ref_start: str  # one-letter residue at start
    ref_end: str  # one-letter residue at end (same as ref_start for single positions)
    alt: str = ""  # inserted or substituted residues ("*" for nonsense)
    stated_sequence: str = ""  # sequence written after del/dup, checked against the reference

    @property
    def canonical(self) -> str:
        first = f"{self.ref_start}{self.start}"
        span = first if self.start == self.end else f"{first}_{self.ref_end}{self.end}"
        match self.kind:
            case Kind.SUBSTITUTION | Kind.NONSENSE:
                return f"{first}{self.alt}"
            case Kind.FRAMESHIFT:
                return f"{first}fs"
            case Kind.DELETION:
                return f"{span}del"
            case Kind.DUPLICATION:
                return f"{span}dup"
            case Kind.INSERTION:
                return f"{span}ins{self.alt}"
            case Kind.DELINS:
                return f"{span}delins{self.alt}"

    @property
    def net_length_change(self) -> int:
        span = self.end - self.start + 1
        match self.kind:
            case Kind.DELETION:
                return -span
            case Kind.DUPLICATION:
                return span
            case Kind.INSERTION:
                return len(self.alt)
            case Kind.DELINS:
                return len(self.alt) - span
            case _:
                return 0


_AA3 = "|".join(THREE_TO_ONE)
_RES = rf"(?:{_AA3}|[{ONE}])"  # one residue, three- or one-letter
_SEQ = rf"(?:(?:{_AA3})+|[{ONE}]+)"  # a run of residues in one style
_POS = rf"({_RES})(\d+)"
_PATTERNS = [
    (Kind.FRAMESHIFT, re.compile(rf"^{_POS}(?:{_RES})?fs(?:\*\d+|Ter\d+)?$")),
    (Kind.DELINS, re.compile(rf"^{_POS}(?:_{_POS})?delins({_SEQ})$")),
    (Kind.DELETION, re.compile(rf"^{_POS}(?:_{_POS})?del({_SEQ})?$")),
    (Kind.DUPLICATION, re.compile(rf"^{_POS}(?:_{_POS})?dup({_SEQ})?$")),
    (Kind.INSERTION, re.compile(rf"^{_POS}_{_POS}ins({_SEQ})$")),
    (Kind.SUBSTITUTION, re.compile(rf"^{_POS}({_RES}|\*)$")),
]


def to_one_letter(residues: str) -> str:
    """'PheGlnGluAla' → 'FQEA'; one-letter input is returned unchanged."""
    if not residues or residues.isupper() or residues == "*":
        return residues
    out, i = [], 0
    while i < len(residues):
        code = residues[i : i + 3]
        if code not in THREE_TO_ONE:
            raise HgvsError(f"unknown amino-acid code {code!r} in {residues!r}")
        out.append(THREE_TO_ONE[code])
        i += 3
    return "".join(out)


def parse(text: str) -> ProteinChange:
    raw = text.strip()
    body = raw[2:] if raw.startswith("p.") else raw
    body = body.strip("()")  # "p.(Leu858Arg)" is predicted-consequence notation; same change
    for kind, pattern in _PATTERNS:
        m = pattern.match(body)
        if not m:
            continue
        groups = m.groups()
        ref_start, start = to_one_letter(groups[0]), int(groups[1])
        if kind in (Kind.SUBSTITUTION, Kind.FRAMESHIFT):
            ref_end, end = ref_start, start
            alt = to_one_letter(groups[2]) if kind is Kind.SUBSTITUTION else ""
            if kind is Kind.SUBSTITUTION and alt == "*":
                kind = Kind.NONSENSE
            if kind is Kind.SUBSTITUTION and alt == ref_start:
                raise HgvsError(f"{raw!r} does not change the residue")
            return ProteinChange(kind, start, end, ref_start, ref_end, alt)
        has_end = groups[2] is not None
        ref_end = to_one_letter(groups[2]) if has_end else ref_start
        end = int(groups[3]) if has_end else start
        if end < start:
            raise HgvsError(f"range in {raw!r} runs backwards")
        tail = to_one_letter(groups[4]) if groups[4] else ""
        if kind is Kind.INSERTION and end != start + 1:
            raise HgvsError(f"an insertion must sit between adjacent residues, not {start}_{end}")
        if kind in (Kind.INSERTION, Kind.DELINS):
            return ProteinChange(kind, start, end, ref_start, ref_end, alt=tail)
        return ProteinChange(kind, start, end, ref_start, ref_end, stated_sequence=tail)
    raise HgvsError(f"not a protein change this parser understands: {raw!r}")
