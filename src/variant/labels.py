"""Label file model: the answer key for one case (docs/case-format.md §3).

Only the evaluator and the tests import this module. Keeping it apart from cases.py means the
agent's code path never loads an answer key.
"""

from collections import Counter
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field, PositiveInt, StringConstraints, model_validator

from variant.cases import CaseId, NonEmptyStr, StrictModel

VerifiedAgainst = Annotated[
    str, StringConstraints(pattern=r"^(?:civic-live|snapshot)-\d{4}-\d{2}-\d{2}$")
]


class Role(StrEnum):
    SUPPORTED = "supported"
    NEAR_MATCH = "near_match"
    MISSING_CONTEXT = "missing_context"
    CONFLICTING = "conflicting"
    NO_EVIDENCE = "no_evidence"
    AMBIGUOUS_INPUT = "ambiguous_input"  # the right answer is to ask which alteration (Plan 05)
    OUT_OF_SCOPE = "out_of_scope"  # the right answer is to stop: gene, cancer or type (Plan 06)


class Status(StrEnum):
    BRIEF = "brief"
    CONTEXT_REQUIRED = "context_required"
    OUTSIDE_SCOPE = "outside_scope"
    NOT_SUPPORTED = "not_supported"
    CANNOT_NORMALIZE = "cannot_normalize"


class Headline(StrEnum):
    EXACT_EVIDENCE = "exact_evidence"
    NO_EXACT_EVIDENCE = "no_exact_evidence"


class MatchClass(StrEnum):
    """Classes a record may have when it appears in the main evidence (scope §6)."""

    EXACT = "exact"
    BROADER_ALTERATION = "broader_alteration"
    BROADER_CONTEXT = "broader_context"


class ExcludeReason(StrEnum):
    """Why a record must stay out of the main evidence (scope §6, case-format.md §3)."""

    NEAR_MATCH = "near_match"
    WRONG_CONTEXT = "wrong_context"
    COMBINATION_PARTNER_ABSENT = "combination_partner_absent"
    CONTEXT_MISSING = "context_missing"
    NEGATION_UNVERIFIED = "negation_unverified"


class ConflictKind(StrEnum):
    SAME_PROFILE = "same_profile"
    CROSS_LEVEL = "cross_level"


class Flag(StrEnum):
    MISSING_CONTEXT = "missing_context"
    PRIOR_THERAPY_PROGRESSED = "prior_therapy_progressed"
    FUSION_PARTNER_UNKNOWN = "fusion_partner_unknown"
    BROADER_ONLY = "broader_only"


class ReviewStatus(StrEnum):
    DRAFT = "draft"
    REVIEWED = "reviewed"


class Expected(StrictModel):
    status: Status
    predictive: Headline | None
    prognostic: Headline | None

    @model_validator(mode="after")
    def _headlines_match_status(self) -> "Expected":
        is_brief = self.status is Status.BRIEF
        for section in ("predictive", "prognostic"):
            value = getattr(self, section)
            if is_brief and value is None:
                raise ValueError(f"status is brief, so {section} needs a headline (found null)")
            if not is_brief and value is not None:
                raise ValueError(
                    f"status is {self.status}, so {section} must be null (found {value})"
                )
        return self


class IncludeItem(StrictModel):
    eid: PositiveInt
    match_class: MatchClass
    why: NonEmptyStr


class ExcludeItem(StrictModel):
    eid: PositiveInt
    reason: ExcludeReason
    why: NonEmptyStr


class Conflict(StrictModel):
    eids: list[PositiveInt] = Field(min_length=2)
    kind: ConflictKind
    about: NonEmptyStr

    @model_validator(mode="after")
    def _distinct_eids(self) -> "Conflict":
        if len(set(self.eids)) != len(self.eids):
            raise ValueError(f"conflict lists an EID more than once: {self.eids}")
        return self


class RequiredFlag(StrictModel):
    flag: Flag
    detail: NonEmptyStr | None = None


class Review(StrictModel):
    labeled_by: NonEmptyStr
    status: ReviewStatus
    reviewed_by: NonEmptyStr | None

    @model_validator(mode="after")
    def _reviewed_has_reviewer(self) -> "Review":
        if self.status is ReviewStatus.REVIEWED and self.reviewed_by is None:
            raise ValueError("status is reviewed, so reviewed_by must name the reviewer")
        return self


class LabelFile(StrictModel):
    schema_version: Literal[1]
    case_id: CaseId
    role: Role
    verified_against: VerifiedAgainst
    expected: Expected
    must_include: list[IncludeItem]
    must_exclude_from_main: list[ExcludeItem]
    required_conflicts: list[Conflict]
    required_flags: list[RequiredFlag]
    forbidden_claims: list[NonEmptyStr]
    rationale: NonEmptyStr
    review: Review

    @model_validator(mode="after")
    def _consistent(self) -> "LabelFile":
        included = [item.eid for item in self.must_include]
        excluded = [item.eid for item in self.must_exclude_from_main]
        for name, eids in (("must_include", included), ("must_exclude_from_main", excluded)):
            if dupes := _duplicates(eids):
                raise ValueError(f"{name} lists EID {_join(dupes)} more than once")

        if both := sorted(set(included) & set(excluded)):
            raise ValueError(
                f"EID {_join(both)} is in both must_include and must_exclude_from_main"
            )

        for conflict in self.required_conflicts:
            if hidden := sorted(set(conflict.eids) & set(excluded)):
                raise ValueError(
                    f"conflict EID {_join(hidden)} is excluded from the main evidence, "
                    "so the conflict could never be shown"
                )

        no_brief = self.expected.status is not Status.BRIEF
        if no_brief and (self.must_include or self.required_conflicts):
            raise ValueError(
                f"status is {self.expected.status}, so no brief is produced: "
                "must_include and required_conflicts must be empty"
            )

        is_context_required = self.expected.status is Status.CONTEXT_REQUIRED
        if (self.role is Role.MISSING_CONTEXT) != is_context_required:
            raise ValueError(
                f"role {self.role} and status {self.expected.status} disagree: "
                "role missing_context goes with status context_required, and only with it"
            )
        if (self.role is Role.AMBIGUOUS_INPUT) != (self.expected.status is Status.CANNOT_NORMALIZE):
            raise ValueError(
                f"role {self.role} and status {self.expected.status} disagree: "
                "role ambiguous_input goes with status cannot_normalize, and only with it"
            )
        scope_stop = self.expected.status in (Status.OUTSIDE_SCOPE, Status.NOT_SUPPORTED)
        if (self.role is Role.OUT_OF_SCOPE) != scope_stop:
            raise ValueError(
                f"role {self.role} and status {self.expected.status} disagree: role out_of_scope "
                "goes with status outside_scope or not_supported, and only with them"
            )
        uses_context_missing = any(
            item.reason is ExcludeReason.CONTEXT_MISSING for item in self.must_exclude_from_main
        )
        if uses_context_missing and not is_context_required:
            raise ValueError("reason context_missing is only valid when status is context_required")
        has_flag = any(f.flag is Flag.MISSING_CONTEXT for f in self.required_flags)
        if is_context_required and not has_flag:
            raise ValueError("status is context_required, so required_flags needs missing_context")
        return self


def _duplicates(values: list[int]) -> list[int]:
    return sorted(value for value, count in Counter(values).items() if count > 1)


def _join(values: list[int]) -> str:
    return ", ".join(str(v) for v in values)
