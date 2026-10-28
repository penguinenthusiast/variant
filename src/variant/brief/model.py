"""The Brief: a complete, structured evidence brief (Plan 04, decision D1).

The JSON form is the source of truth: the evaluator scores it, the HTML page is generated from it,
and the M3 agent must produce it. Every candidate record keeps its outcome in `records`, so grouping
for readability never hides anything from the evaluator.
"""

from pydantic import Field

from variant.cases import StrictModel
from variant.labels import ConflictKind, ExcludeReason, Headline, MatchClass, Status
from variant.match.result import AlterationOut, FlagOut
from variant.snapshot.records import Direction, EvidenceType, Level, Significance

SCHEMA_VERSION = 1


class EvidenceEntry(StrictModel):
    """One record shown as evidence, with the fields a reader needs and the evaluator checks."""

    eid: int
    match_class: MatchClass
    evidence_type: EvidenceType
    significance: Significance
    direction: Direction
    level: Level
    rating: int | None
    disease: str
    profile: str
    notes: list[str] = Field(default_factory=list)


class TherapyRow(StrictModel):
    therapies: list[str]
    best_level: Level
    exact: list[EvidenceEntry]
    broader: list[EvidenceEntry]
    notes: list[str] = Field(default_factory=list)


class SectionHeadline(StrictModel):
    headline: Headline
    sentence: str
    eids: list[int]


class ConflictStatement(StrictModel):
    kind: ConflictKind
    therapy: str
    eids: list[int]
    sentence: str


class NotApplicableGroup(StrictModel):
    reason: ExcludeReason
    profile: str
    count: int
    eids: list[int]
    in_case_context: bool  # filed under the case's own disease context: the likeliest to mislead


class RecordOutcome(StrictModel):
    eid: int
    outcome: MatchClass | ExcludeReason
    reason: str


class CaseSummary(StrictModel):
    question: str
    cancer: str | None
    disease: str | None
    stage: str | None
    specimen: str | None
    alterations: list[AlterationOut]
    progressed_therapies: list[str]


class Provenance(StrictModel):
    snapshot: str
    release: str
    evidence_sha256: dict[str, str]  # release file → checksum, from the snapshot manifest


class Brief(StrictModel):
    schema_version: int = SCHEMA_VERSION
    case_id: str
    system: str
    status: Status
    title: str
    message: str | None = None
    summary: CaseSummary
    predictive: SectionHeadline | None = None
    prognostic: SectionHeadline | None = None
    therapy_rows: list[TherapyRow] = Field(default_factory=list)
    outcome_rows: list[EvidenceEntry] = Field(default_factory=list)
    conflicts: list[ConflictStatement] = Field(default_factory=list)
    not_applicable: list[NotApplicableGroup] = Field(default_factory=list)
    unknowns: list[str] = Field(default_factory=list)
    flags: list[FlagOut] = Field(default_factory=list)
    records: list[RecordOutcome] = Field(default_factory=list)
    text: list[str] = Field(default_factory=list)  # every generated sentence, for the claim check
    provenance: Provenance

    def shown_entries(self) -> list[EvidenceEntry]:
        rows = [e for row in self.therapy_rows for e in row.exact + row.broader]
        return rows + list(self.outcome_rows)
