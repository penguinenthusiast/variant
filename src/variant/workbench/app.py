"""The review workbench: a local FastAPI app over the same pipeline the evaluator scores (Plan 06).

Pages are rendered on the server with Jinja templates inside the shared page skeleton, plus a few
lines of plain JS for the live normalizer hints. The workbench adds no matching logic: it calls the
normalizer, the template brief and the agent loop exactly as the CLI and the evaluator do.

    uv run --extra workbench --env-file .env variant workbench --snapshot 2026-10-01
"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Form
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from jinja2 import Environment, FileSystemLoader, select_autoescape
from pydantic import ValidationError

from variant.brief.build import build_brief
from variant.brief.render import render_brief
from variant.cases import CaseFile
from variant.htmlkit import PAGE
from variant.match.matcher import Matcher
from variant.normalize.case import Stop, normalize_alteration, normalize_cancer
from variant.snapshot.download import read_manifest
from variant.workbench.store import ReviewNoteMissing, Store

DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash-1017"
OUTCOMES = ("progressed", "responding", "stopped", "unknown")
TEMPLATES = Path(__file__).parent / "templates"


def parse_lines(text: str) -> list[dict[str, str]]:
    """'EGFR L858R' per line -> [{'gene': 'EGFR', 'reported': 'L858R'}]; gene first."""
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        gene, _, rest = line.partition(" ")
        out.append({"gene": gene.upper(), "reported": rest.strip() or gene})
    return out


def parse_therapies(text: str) -> list[dict[str, str]]:
    """'erlotinib: progressed' per line; the outcome defaults to unknown."""
    out = []
    for line in text.splitlines():
        if not line.strip():
            continue
        therapy, _, outcome = line.partition(":")
        outcome = outcome.strip().lower() or "unknown"
        out.append({"therapy": therapy.strip(), "outcome": outcome})
    return out


def create_app(
    db: Path,
    snapshot: Path,
    reference: Path,
    client_factory: Callable[[], Any] | None = None,
    model: str = DEFAULT_MODEL,
) -> FastAPI:
    store = Store(db)
    matcher = Matcher.load(snapshot, reference)
    manifest = read_manifest(snapshot)
    env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=select_autoescape())
    app = FastAPI(title="Variant workbench", docs_url=None, redoc_url=None)

    def page(template: str, title: str, status_code: int = 200, **ctx: Any) -> HTMLResponse:
        body = env.get_template(template).render(
            snapshot=snapshot.name, pending=_pending(), model=model, **ctx
        )
        html = PAGE.replace("{{TITLE}}", title).replace("{{BODY}}", body)
        return HTMLResponse(html, status_code=status_code)

    def _pending() -> int:
        return sum(1 for r in store.runs() if r.review_state == "pending")

    def hint(kind: str, gene: str, text: str) -> dict[str, Any]:
        if kind == "cancer":
            result = normalize_cancer(text, matcher.cancers)
            if isinstance(result, Stop):
                return {"ok": False, "message": result.message}
            disease, context = result
            return {"ok": True, "label": f"{disease} · {context.value.replace('_', ' ')}"}
        result = normalize_alteration(gene.upper(), text, matcher.catalog, matcher.proteins)
        if isinstance(result, Stop):
            return {"ok": False, "status": result.status.value, "message": result.message}
        extra = f" (in {', '.join(result.containing)})" if result.containing else ""
        return {"ok": True, "label": result.canonical + extra}

    def run_system(case: CaseFile, system: str) -> int:
        if system == "template":
            brief = build_brief(case, matcher.match(case), matcher.evidence, manifest)
            return store.add_run(brief, "template")
        from variant.agent.loop import AGENT_VERSION, run_agent
        from variant.evaluate.runner import Context, _failed_brief

        if client_factory is None:
            raise RuntimeError("the agent needs an OpenRouter client")
        name = f"agent:{model}@{AGENT_VERSION}"
        index = sum(1 for r in store.runs(case.id) if r.system == name)
        outcome = run_agent(case, model, client_factory(), matcher, manifest, index)
        brief = outcome.brief or _failed_brief(
            case, Context(matcher, manifest), name, outcome.error or "failed"
        )
        return store.add_run(brief, name, outcome.cost_usd, outcome.trace)

    @app.get("/", response_class=HTMLResponse)
    def intake() -> HTMLResponse:
        return page(
            "intake.html", "Case intake", form={}, errors=[], agent=client_factory is not None
        )

    @app.post("/hint")
    def hint_route(payload: dict) -> JSONResponse:
        return JSONResponse(
            hint(
                payload.get("kind", "alteration"), payload.get("gene", ""), payload.get("text", "")
            )
        )

    @app.post("/cases")
    def create_case(
        question: str = Form(...),
        cancer: str = Form(""),
        stage: str = Form(""),
        specimen: str = Form(""),
        alterations: str = Form(""),
        negatives: str = Form(""),
        prior: str = Form(""),
        system: str = Form("template"),
    ):
        form = dict(
            question=question,
            cancer=cancer,
            stage=stage,
            specimen=specimen,
            alterations=alterations,
            negatives=negatives,
            prior=prior,
            system=system,
        )
        alts = parse_lines(alterations)
        data = {
            "schema_version": 1,
            "id": store.next_case_id(" ".join(f"{a['gene']} {a['reported']}" for a in alts[:1])),
            "question": question.strip(),
            "context": {
                "cancer": cancer.strip() or None,
                "stage": stage.strip() or None,
                "specimen": specimen.strip() or None,
                "prior_therapies": parse_therapies(prior),
            },
            "alterations": alts,
            "negative_findings": parse_lines(negatives),
        }
        try:
            case = CaseFile.model_validate(data)
        except ValidationError as exc:
            errors = [f"{'.'.join(map(str, e['loc'])) or 'case'}: {e['msg']}" for e in exc.errors()]
            return page(
                "intake.html",
                "Case intake",
                422,
                form=form,
                errors=errors,
                agent=client_factory is not None,
            )
        if system != "template" and client_factory is None:
            return page(
                "intake.html",
                "Case intake",
                422,
                form=form,
                agent=False,
                errors=["The agent isn't available: start the workbench with an OpenRouter key."],
            )
        store.add_case(case)
        run_id = run_system(case, system)
        return RedirectResponse(f"/briefs/{run_id}", status_code=303)

    @app.get("/cases", response_class=HTMLResponse)
    def library(status: str | None = None) -> HTMLResponse:
        rows = []
        for case in store.cases():
            latest = store.latest_run(case.id)
            if status and (latest is None or status not in (latest.status, latest.review_state)):
                continue
            rows.append({"case": case, "run": latest, "runs": len(store.runs(case.id))})
        return page("library.html", "Case library", rows=rows, status=status)

    @app.get("/queue", response_class=HTMLResponse)
    def queue() -> HTMLResponse:
        waiting = [r for r in store.runs() if r.review_state == "pending"]
        return page("queue.html", "Review queue", runs=waiting)

    @app.post("/cases/{case_id}/runs")
    def rerun(case_id: str, system: str = Form("template")):
        case = store.case(case_id)
        if case is None:
            return HTMLResponse("No such case", status_code=404)
        if system != "template" and client_factory is None:
            return HTMLResponse("The agent isn't available without an OpenRouter key", 400)
        return RedirectResponse(f"/briefs/{run_system(case, system)}", status_code=303)

    def brief_page(run_id: int, error: str | None = None, status_code: int = 200) -> HTMLResponse:
        run = store.run(run_id)
        if run is None:
            return HTMLResponse("No such brief", status_code=404)
        panel = env.get_template("review.html").render(
            run=run,
            history=store.history(run_id),
            error=error,
            pending=_pending(),
            snapshot=snapshot.name,
            agent=client_factory is not None,
            tools=[s for s in (run.trace or []) if s.get("kind") == "tool"],
            dumps=lambda v: json.dumps(v, ensure_ascii=False)[:600],
        )
        nav, _, rest = panel.partition("<!-- end nav -->")
        html = render_brief(run.brief)
        html = html.replace("<main>", "<main>" + nav, 1).replace("</main>", rest + "</main>", 1)
        return HTMLResponse(html, status_code=status_code)

    @app.get("/briefs/{run_id}.json")
    def export(run_id: int) -> JSONResponse:
        try:
            return JSONResponse(store.export(run_id))
        except KeyError:
            return JSONResponse({"error": "no such brief"}, status_code=404)

    @app.get("/briefs/{run_id}", response_class=HTMLResponse)
    def show_brief(run_id: int) -> HTMLResponse:
        return brief_page(run_id)

    @app.post("/briefs/{run_id}/review")
    def review(
        run_id: int,
        decision: str = Form(...),
        reviewer: str = Form(""),
        note: str = Form(""),
    ):
        try:
            store.review(run_id, decision, reviewer, note)
        except KeyError:
            return HTMLResponse("No such brief", status_code=404)
        except (ReviewNoteMissing, ValueError) as exc:
            return brief_page(run_id, error=str(exc), status_code=400)
        return RedirectResponse(f"/briefs/{run_id}", status_code=303)

    from variant.workbench.api import build_router
    from variant.workbench.scene import build_home

    home = build_home(snapshot.parents[2], matcher, manifest, snapshot.name)
    app.include_router(
        build_router(
            store, matcher, home, snapshot.name, model, run_system, client_factory is not None
        )
    )
    app.state.store = store
    return app
