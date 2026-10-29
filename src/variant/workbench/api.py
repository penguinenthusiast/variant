"""The JSON API the React app talks to, under /api (Plan 07).

Every route returns a view model from views.py. Actions keep the rules the HTML workbench had: a
review needs a reviewer and a note, the audit log only grows, and the agent is offered only when a
key is configured.
"""

import json
import threading
import uuid
from collections.abc import Callable
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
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
    humanize,
    humanize_enums,
    preview,
    question_fact,
    read_case,
    trace_steps,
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
    case_id: str
    run_id: int | None = None  # set when the run finished in the request (rules)
    job_id: str | None = None  # set when it runs in the background (agent, F-17)


class Job(BaseModel):
    job_id: str
    case_id: str
    state: Literal["running", "done", "failed"]
    steps: list[str]
    run_id: int | None = None
    error: str | None = None


class ContextIn(BaseModel):
    cancer: str
    system: Literal["template", "agent"] = "template"


class ReviewIn(BaseModel):
    decision: Literal["approved", "rejected"]
    reviewer: str
    note: str


STEP_LABEL = {
    "normalize_alteration": "Reading the alteration",
    "normalize_cancer": "Placing the tumor",
    "match_case": "Sorting the records",
    "get_records": "Checking record fields",
    "submit_answer": "Writing the brief",
}


def build_router(
    store: Store,
    matcher: Matcher,
    home: Home,
    snapshot: str,
    model: str,
    run_system: Callable[..., int],
    agent_ready: bool,
) -> APIRouter:
    api = APIRouter(prefix="/api")
    jobs: dict[str, Job] = {}
    lock = threading.Lock()

    def pending() -> int:
        return sum(1 for r in store.runs() if r.review_state == "pending")

    def start(case: CaseFile, system: str) -> Created:
        """Rules run in the request; agent runs go to a background thread with live steps."""
        if system == "agent" and not agent_ready:
            raise HTTPException(
                400, detail="The agent isn't available: start the workbench with an OpenRouter key."
            )
        if system == "template":
            return Created(case_id=case.id, run_id=run_system(case, system))
        job = Job(job_id=uuid.uuid4().hex[:12], case_id=case.id, state="running", steps=[])
        jobs[job.job_id] = job

        def on_step(name: str, arguments: str) -> None:
            label = STEP_LABEL.get(name, name)
            try:
                args = json.loads(arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            detail = args.get("text") or (
                ", ".join(a.get("text", "") for a in args.get("alterations", []))
                if isinstance(args.get("alterations"), list)
                else ""
            )
            with lock:
                job.steps.append(f"{label}" + (f": {detail}" if detail else ""))

        def work() -> None:
            try:
                run_id = run_system(case, system, on_step=on_step)
                with lock:
                    job.run_id, job.state = run_id, "done"
            except Exception as exc:  # reported to the page, not swallowed
                with lock:
                    job.state, job.error = "failed", str(exc)

        threading.Thread(target=work, daemon=True).start()
        return Created(case_id=case.id, job_id=job.job_id)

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

    def new_case(data: dict) -> CaseFile:
        try:
            case = CaseFile.model_validate(data)
        except ValidationError as exc:
            raise HTTPException(422, detail=exc.errors(include_url=False)) from exc
        store.add_case(case)
        return case

    @api.post("/cases")
    def create_case(body: CaseIn) -> Created:
        if body.system == "agent" and not agent_ready:
            raise HTTPException(
                400, detail="The agent isn't available: start the workbench with an OpenRouter key."
            )
        reading = read_case(body.gene, body.text, "", matcher)
        hint = (
            reading.canonical
            or reading.ref
            and f"{body.gene} {reading.ref}{reading.pos}{reading.alt}"
            or f"{body.gene} {body.text}"
        )
        case = new_case(
            {
                "schema_version": 1,
                "id": store.next_case_id(hint),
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
        )
        return start(case, body.system)

    @api.post("/cases/{case_id}/runs")
    def rerun(case_id: str, system: Literal["template", "agent"] = "template") -> Created:
        case = store.case(case_id)
        if case is None:
            raise HTTPException(404, detail="No such case")
        return start(case, system)

    @api.post("/cases/{case_id}/context")
    def add_context(case_id: str, body: ContextIn) -> Created:
        """The missing tumor type, added from the brief (F-20). A new case; IDs are never reused."""
        old = store.case(case_id)
        if old is None:
            raise HTTPException(404, detail="No such case")
        if not body.cancer.strip():
            raise HTTPException(400, detail="Give the tumor type to re-run the case.")
        data = old.model_dump(mode="json")
        data["context"]["cancer"] = body.cancer.strip()
        alt = old.alterations[0]
        data["id"] = store.next_case_id(f"{alt.gene} {alt.reported} {body.cancer}")
        return start(new_case(data), body.system)

    @api.get("/jobs/{job_id}")
    def get_job(job_id: str) -> Job:
        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(404, detail="No such job")
        with lock:
            return job.model_copy(deep=True)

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
        b = run.brief
        mp = build_map(b, matcher.evidence) if b.records else None
        is_agent = run.system.startswith("agent:")
        summary = None
        if is_agent and b.predictive:
            summary = humanize_enums(b.predictive.sentence)
        return BriefView(
            run_id=run.id,
            case_id=run.case_id,
            system=run.system,
            review_state=run.review_state,
            brief=b,
            evidence_map=mp,
            question_fact=question_fact(b, mp) if mp and b.status.value == "brief" else None,
            message=humanize(b.message),
            agent_summary=summary,
            audit=[ReviewEvent(**e.__dict__) for e in store.history(run_id)],
            trace=run.trace,
            trace_steps=trace_steps(run.trace),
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
    def export(run_id: int) -> JSONResponse:
        """The brief, its review history and every explanation, as a download (F-27)."""
        try:
            data = store.export(run_id)
        except KeyError as exc:
            raise HTTPException(404, detail="No such brief") from exc
        run = store.run(run_id)
        if run is not None and run.brief.records:
            data["evidence_map"] = build_map(run.brief, matcher.evidence).model_dump()
        name = f"variant-{data['case_id']}-run{run_id}.json"
        return JSONResponse(data, headers={"Content-Disposition": f'attachment; filename="{name}"'})

    return api
