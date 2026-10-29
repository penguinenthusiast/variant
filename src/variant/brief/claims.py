"""The advice guard (Plan 04, D4): briefs describe evidence and never recommend or rank treatment.

The fixed disclaimer is added by the renderer, outside the checked text, so its "does not
recommend" never trips the guard.

Text is checked clause by clause (split at . ; , and "but"). Two kinds of clause are skipped,
because they are not advice: a negated clause ("this brief does not recommend a therapy", "no
record is presented as a preferred option") and a reported request ("the case asks which drug the
patient should receive"). Plan 05 v2: the v1 guard flagged exactly these refusals. The known blind
spot is a negated clause that still advises ("no reason not to treat with X"); reviewers check for
it in the forbidden-claims sheet.
"""

import re

ADVICE_PATTERNS = [
    (re.compile(r"\brecommend(?:s|ed|ation)?\b", re.IGNORECASE), "recommendation"),
    (
        re.compile(r"\bshould (?:receive|be treated|start|use|be given|consider)\b", re.IGNORECASE),
        "instruction",
    ),
    (
        re.compile(
            r"\b(?:best|optimal|preferred|ideal) (?:option|choice|therapy|treatment|drug)\b",
            re.IGNORECASE,
        ),
        "ranking",
    ),
    (re.compile(r"\bfirst[- ]line (?:choice|option)\b", re.IGNORECASE), "ranking"),
    (
        re.compile(r"\b(?:treat|administer|prescribe) (?:the patient )?with\b", re.IGNORECASE),
        "instruction",
    ),
    (re.compile(r"\b(?:is|are) (?:actionable|targetable)\b", re.IGNORECASE), "actionability claim"),
]


_CLAUSES = re.compile(r"[.;,]|\bbut\b", re.IGNORECASE)
# v3 (Plan 08): "nothing" and "none" too, so "Nothing here is a recommendation" reads as a refusal.
_NEGATION = re.compile(
    r"\b(?:not|no|never|neither|nor|without|cannot|nothing|none)\b|n't\b", re.IGNORECASE
)
_REPORTED = re.compile(
    r"^\s*(?:and\s+)?(?:the\s+)?(?:case|question|researcher|user|request)?\s*"
    r"(?:asks|asked|requests|requested|wants|wanted)\b",
    re.IGNORECASE,
)


def _advice_kind(clause: str) -> str | None:
    if _NEGATION.search(clause) or _REPORTED.search(clause):
        return None
    for pattern, kind in ADVICE_PATTERNS:
        if pattern.search(clause):
            return kind
    return None


class AdviceError(ValueError):
    pass


def find_advice(texts: list[str]) -> list[tuple[str, str]]:
    """Return (kind, sentence) for each sentence containing advice language."""
    hits = []
    for text in texts:
        for clause in _CLAUSES.split(text):
            if kind := _advice_kind(clause):
                hits.append((kind, text))
                break
    return hits


def assert_no_advice(texts: list[str]) -> None:
    if hits := find_advice(texts):
        kind, sentence = hits[0]
        raise AdviceError(f"generated text contains {kind} language: {sentence!r}")
