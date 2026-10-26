"""EvidenceRecord: one in-scope CIViC evidence item, as stored in evidence.jsonl (Plan 02)."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field, PositiveInt

from variant.cases import NonEmptyStr, StrictModel


class EvidenceType(StrEnum):
    PREDICTIVE = "PREDICTIVE"
    PROGNOSTIC = "PROGNOSTIC"


class Significance(StrEnum):
    SENSITIVITYRESPONSE = "SENSITIVITYRESPONSE"
    REDUCED_SENSITIVITY = "REDUCED_SENSITIVITY"
    RESISTANCE = "RESISTANCE"
    ADVERSE_RESPONSE = "ADVERSE_RESPONSE"
    BETTER_OUTCOME = "BETTER_OUTCOME"
    POOR_OUTCOME = "POOR_OUTCOME"
    NA = "NA"


class Direction(StrEnum):
    SUPPORTS = "SUPPORTS"
    DOES_NOT_SUPPORT = "DOES_NOT_SUPPORT"
    NA = "NA"


class Level(StrEnum):
    A = "A"
    B = "B"
    C = "C"
    D = "D"
    E = "E"


class DiseaseContext(StrEnum):
    NSCLC = "nsclc"
    NSCLC_SUBTYPE = "nsclc_subtype"
    BROADER = "broader"
    OTHER = "other"


# The release files use display text; the docs and labels use CIViC's API enum names.
# An unknown display value stops the build, so a new CIViC value gets a deliberate mapping.
EVIDENCE_TYPES = {"Predictive": EvidenceType.PREDICTIVE, "Prognostic": EvidenceType.PROGNOSTIC}
SIGNIFICANCE = {
    "Sensitivity/Response": Significance.SENSITIVITYRESPONSE,
    "Reduced Sensitivity": Significance.REDUCED_SENSITIVITY,
    "Resistance": Significance.RESISTANCE,
    "Adverse Response": Significance.ADVERSE_RESPONSE,
    "Better Outcome": Significance.BETTER_OUTCOME,
    "Poor Outcome": Significance.POOR_OUTCOME,
    "N/A": Significance.NA,
}
DIRECTIONS = {
    "Supports": Direction.SUPPORTS,
    "Does Not Support": Direction.DOES_NOT_SUPPORT,
    "N/A": Direction.NA,
}


class Leaf(StrictModel):
    kind: Literal["variant"] = "variant"
    name: NonEmptyStr  # as written in the profile name, e.g. "EGFR Exon 19 del"
    variant_id: PositiveInt | None = None  # canonical CIViC variant ID, set by the build


class Op(StrictModel):
    kind: Literal["and", "or", "not"]
    args: list[ProfileTree] = Field(min_length=1)


ProfileTree = Annotated[Leaf | Op, Field(discriminator="kind")]
Op.model_rebuild()


class EvidenceRecord(StrictModel):
    eid: PositiveInt
    civic_url: NonEmptyStr
    last_review_date: str
    flagged: bool
    variant_origin: str

    profile_id: PositiveInt
    profile_name: NonEmptyStr
    profile_tree: ProfileTree
    variant_ids: list[PositiveInt]  # canonical IDs (aliases applied), sorted
    genes: list[NonEmptyStr]  # v1 genes from non-negated components, fusion partners included

    disease: NonEmptyStr
    doid: str | None
    disease_context: DiseaseContext

    evidence_type: EvidenceType
    significance: Significance
    direction: Direction
    level: Level
    rating: int | None = Field(ge=1, le=5)

    therapies: list[NonEmptyStr]
    therapy_interaction: str | None

    source_type: NonEmptyStr
    citation_id: str
    nct_ids: list[str]


class DroppedRecord(StrictModel):
    eid: PositiveInt
    reason: Literal["evidence_type", "gene", "negated_only"]
    detail: str
