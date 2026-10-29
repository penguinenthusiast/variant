"""Case file model: the input Variant sees (docs/case-format.md §2).

The agent and the lookup baseline may import this module. They must never import labels.py.
"""

import re
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
GeneSymbol = Annotated[str, StringConstraints(pattern=r"^[A-Z][A-Z0-9-]*$")]
# P = pilot, B = benchmark, W = entered in the workbench (Plan 06)
CaseId = Annotated[
    str, StringConstraints(pattern=r"^(?:[PB]\d{2}|W\d{3,})-[a-z0-9]+(?:-[a-z0-9]+)*$")
]

# Text that would reveal the answer key if it appeared in a case
# (case-format.md §2, "Never in a case file").
_LEAK_PATTERNS = [
    re.compile(r"\bEIDs?\s*\d+", re.IGNORECASE),
    re.compile(r"\bcivic\b", re.IGNORECASE),
    re.compile(r"\b(?:near_match|missing_context|no_evidence|must_include|must_exclude)\b"),
]


class StrictModel(BaseModel):
    """Base for every file model: unknown fields are errors, and loaded data is read-only."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class TherapyOutcome(StrEnum):
    PROGRESSED = "progressed"
    RESPONDING = "responding"
    STOPPED = "stopped"
    UNKNOWN = "unknown"


class PriorTherapy(StrictModel):
    therapy: NonEmptyStr
    outcome: TherapyOutcome


class Context(StrictModel):
    # Every field is required but may be null: null means "not provided", which is different
    # from the key being forgotten.
    cancer: NonEmptyStr | None
    stage: NonEmptyStr | None
    specimen: NonEmptyStr | None
    prior_therapies: list[PriorTherapy]


class Alteration(StrictModel):
    gene: GeneSymbol
    reported: NonEmptyStr  # kept exactly as reported; normalization happens in M2


class CaseFile(StrictModel):
    schema_version: Literal[1]
    id: CaseId
    question: NonEmptyStr
    context: Context
    alterations: list[Alteration] = Field(min_length=1)
    negative_findings: list[Alteration] = Field(default_factory=list)

    @model_validator(mode="after")
    def _no_answer_leaks(self) -> "CaseFile":
        texts = [self.question, *(a.reported for a in self.alterations + self.negative_findings)]
        for text in texts:
            for pattern in _LEAK_PATTERNS:
                if match := pattern.search(text):
                    raise ValueError(
                        f"case text must not reveal the answer key; found {match.group(0)!r}"
                    )
        return self
