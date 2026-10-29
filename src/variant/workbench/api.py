"""The JSON API the React app talks to, under /api (Plan 07).

Every route returns a view model from views.py. Actions keep the rules the HTML workbench had: a
review needs a reviewer and a note, the audit log only grows, and the agent is offered only when a
key is configured.
"""

from collections.abc import Callable
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ValidationError

from variant.cases import CaseFile
from variant.match.matcher import Matcher
from variant.workbench.explain import build_map
from variant.workbench.store import ReviewNoteMissing, Store
from variant.workbench.views import (
    BriefView,
    Home,
    Meta,
    Preview,
    Reading,
    ReviewEvent,
    RunRow,
    preview,
    question_fact,
    read_case,
)


class ReadIn(BaseModel):
    gene: str
    text: str = ""
    cancer: str = ""


class Finding(BaseModel):
    gene: str
    reported: str


class Therapy(BaseModel):
    therapy: str
    outcome: Literal["progressed", "responding", "stopped", "unknown"] = "unknown"


class PreviewIn(ReadIn):
    negatives: list[Finding] = []


class CaseIn(BaseModel):
    question: str
    gene: str
    text: str
    cancer: str = ""
    stage: str = ""
    specimen: str = ""
    negatives: list[Finding] = []
    prior: list[Therapy] = []
    system: Literal["template", "agent"] = "template"


class Created(BaseModel):
    run_id: int
    case_id: str


class ReviewIn(BaseModel):
    decision: Literal["approved", "rejected"]
    reviewer: str
    note: str


def build_router(
    store: Store,
    matcher: Matcher,
    home: Home,
    snapshot: str,
    model: str,
    run_system: Callable[[CaseFile, str], int],
    agent_ready: bool,
) -> APIRouter:
    api = APIRouter(prefix="/api")

    def pending() -> int:
        return sum(1 for r in store.runs() if r.review_state == "pending")

    @api.get("/meta")
    def meta() -> Meta:
        return Meta(snapshot=snapshot, agent=agent_ready, model=model, pending=pending())

    @api.get("/home")
    def get_home() -> Home:
        return home

    @api.post("/read")
    def read(body: ReadIn) -> Reading:
        return read_case(body.gene, body.text, body.cancer, matcher)

    @api.post("/preview")
    def get_preview(body: PreviewIn) -> Preview:
        try:
            return preview(
                body.gene, body.text, body.cancer, [n.model_dump() for n in body.negatives], matcher
            )
        except ValidationError as exc:
            raise HTTPException(422, detail=exc.errors(include_url=False)) from exc

    @api.post("/cases")
    def create_case(body: CaseIn) -> Created:
        if body.system == "agent" and not agent_ready:
            raise HTTPException(
                400, detail="The agent isn't available: start the workbench with an OpenRouter key."
            )
        data = {
            "schema_version": 1,
            "id": store.next_case_id(f"{body.gene} {body.text}"),
            "question": body.question.strip(),
            "context": {
                "cancer": body.cancer.strip() or None,
                "stage": body.stage.strip() or None,
                "specimen": body.specimen.strip() or None,
                "prior_therapies": [t.model_dump() for t in body.prior],
            },
            "alterations": [{"gene": body.gene.strip().upper(), "reported": body.text.strip()}],
            "negative_findings": [n.model_dump() for n in body.negatives],
        }
        try:
            case = CaseFile.model_validate(data)
        except ValidationError as exc:
            raise HTTPException(422, detail=exc.errors(include_url=False)) from exc
        store.add_case(case)
        return Created(run_id=run_system(case, body.system), case_id=case.id)

    @api.post("/cases/{case_id}/runs")
    def rerun(case_id: str, system: Literal["template", "agent"] = "template") -> Created:
        case = store.case(case_id)
        if case is None:
            raise HTTPException(404, detail="No such case")
        if system == "agent" and not agent_ready:
            raise HTTPException(400, detail="The agent isn't available without an OpenRouter key.")
        return Created(run_id=run_system(case, system), case_id=case_id)

    def row(r) -> RunRow:
        return RunRow(
            run_id=r.id,
            case_id=r.case_id,
            title=r.brief.title,
            status=r.status,
            system=r.system,
            review_state=r.review_state,
            created=r.created,
            cost_usd=r.cost_usd,
        )

    @api.get("/cases")
    def library(status: str | None = None) -> list[RunRow]:
        latest = {}
        for r in store.runs():
            latest.setdefault(r.case_id, r)
        rows = [row(r) for r in latest.values()]
        return [r for r in rows if not status or status in (r.status, r.review_state)]

    @api.get("/queue")
    def queue() -> list[RunRow]:
        return [row(r) for r in store.runs() if r.review_state == "pending"]

    @api.get("/briefs/{run_id}")
    def brief(run_id: int) -> BriefView:
        run = store.run(run_id)
        if run is None:
            raise HTTPException(404, detail="No such brief")
        mp = build_map(run.brief, matcher.evidence) if run.brief.records else None
        return BriefView(
            run_id=run.id,
            case_id=run.case_id,
            system=run.system,
            review_state=run.review_state,
            brief=run.brief,
            evidence_map=mp,
            question_fact=question_fact(run.brief, mp) if mp else None,
            audit=[ReviewEvent(**e.__dict__) for e in store.history(run_id)],
            trace=run.trace,
        )

    @api.post("/briefs/{run_id}/review")
    def review(run_id: int, body: ReviewIn) -> BriefView:
        try:
            store.review(run_id, body.decision, body.reviewer, body.note)
        except KeyError as exc:
            raise HTTPException(404, detail="No such brief") from exc
        except ReviewNoteMissing as exc:
            raise HTTPException(400, detail=str(exc)) from exc
        return brief(run_id)

    @api.get("/briefs/{run_id}/export")
    def export(run_id: int) -> dict:
        try:
            return store.export(run_id)
        except KeyError as exc:
            raise HTTPException(404, detail="No such brief") from exc

    return api
