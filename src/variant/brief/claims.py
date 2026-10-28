"""The advice guard (Plan 04, D4): briefs describe evidence and never recommend or rank treatment.

The fixed disclaimer is added by the renderer, outside the checked text, so its "does not
recommend" never trips the guard.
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


class AdviceError(ValueError):
    pass


def find_advice(texts: list[str]) -> list[tuple[str, str]]:
    """Return (kind, sentence) for each sentence containing advice language."""
    hits = []
    for text in texts:
        for pattern, kind in ADVICE_PATTERNS:
            if pattern.search(text):
                hits.append((kind, text))
                break
    return hits


def assert_no_advice(texts: list[str]) -> None:
    if hits := find_advice(texts):
        kind, sentence = hits[0]
        raise AdviceError(f"generated text contains {kind} language: {sentence!r}")
