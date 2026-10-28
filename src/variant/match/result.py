"""MatchResult: the matcher's structured output, using the label vocabularies exactly (Plan 03)."""

from pydantic import Field

from variant.cases import NonEmptyStr, StrictModel
from variant.labels import ConflictKind, ExcludeReason, Flag, Headline, MatchClass, Status


class AlterationOut(StrictModel):
    gene: str
    reported: str
    canonical: str
    civic_variant_id: int | None
    containing: list[str]


class RecordMatch(StrictModel):
    eid: int
    profile: str
    disease: str
    outcome: MatchClass | ExcludeReason
    reason: NonEmptyStr
    notes: list[str] = Field(default_factory=list)

    @property
    def shown(self) -> bool:
        """Main or broader evidence, as opposed to 'does not apply'."""
        return isinstance(self.outcome, MatchClass)


class ConflictOut(StrictModel):
    kind: ConflictKind
    eids: list[int]
    therapy: str
    about: str


class FlagOut(StrictModel):
    flag: Flag
    detail: str | None = None


class MatchResult(StrictModel):
    case_id: str
    snapshot: str
    status: Status
    message: str | None = None
    disease: str | None = None
    alterations: list[AlterationOut]
    predictive: Headline | None = None
    prognostic: Headline | None = None
    records: list[RecordMatch]
    conflicts: list[ConflictOut]
    flags: list[FlagOut]
    notes: list[str] = Field(default_factory=list)

    def outcome(self, eid: int) -> RecordMatch | None:
        return next((r for r in self.records if r.eid == eid), None)
