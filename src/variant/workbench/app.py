"""The review workbench: a JSON API in Python and a React app on top (Plan 07).

The API under /api serves view models built from the same pipeline the evaluator scores; the
workbench adds no matching logic of its own. When the React app has been built (web/dist), this app
also serves it, so one command starts everything:

    uv run --extra workbench --env-file .env variant workbench --snapshot 2026-10-01

During frontend work, `npm run dev` in web/ serves the app with hot reload and forwards /api here.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from variant.agent.client import BUDGET_USD, Ledger
from variant.brief.build import build_brief
from variant.cases import CaseFile
from variant.match.matcher import Matcher
from variant.snapshot.download import read_manifest
from variant.workbench.api import build_router
from variant.workbench.explainer import build_explainer
from variant.workbench.guard import Guard, Limits, Refused
from variant.workbench.scene import build_home
from variant.workbench.store import Store

DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash-1017"
NOT_BUILT = """<!doctype html><meta charset="utf-8"><title>Variant</title>
<body style="font:16px/1.6 system-ui;max-width:640px;margin:64px auto;padding:0 16px">
<h1>The React app isn't built yet</h1>
<p>The API is running under <code>/api</code>. Build the interface once with:</p>
<pre>cd web &amp;&amp; npm install &amp;&amp; npm run build</pre>
<p>or run <code>npm run dev</code> in <code>web/</code> for hot reload.</p></body>"""


class ProgressClient:
    """Wraps the chat client and reports each tool call the model makes; the agent is unchanged."""

    def __init__(self, inner: Any, on_step: Callable[[str, str], None]) -> None:
        self.inner, self.on_step = inner, on_step

    def chat(self, *args: Any, **kwargs: Any) -> Any:
        result = self.inner.chat(*args, **kwargs)
        for call in result.tool_calls or []:
            self.on_step(call.name, call.arguments)
        return result

    def __getattr__(self, name: str) -> Any:
        return getattr(self.inner, name)


def create_app(
    db: Path,
    snapshot: Path,
    reference: Path,
    client_factory: Callable[[], Any] | None = None,
    model: str = DEFAULT_MODEL,
    web: Path | None = None,
    access_token: str | None = None,
    limits: Limits | None = None,
    ledger: Path | None = None,
) -> FastAPI:
    store = Store(db)
    matcher = Matcher.load(snapshot, reference)
    manifest = read_manifest(snapshot)
    repo = snapshot.parents[2]
    app = FastAPI(title="Variant workbench", docs_url=None, redoc_url=None)

    def run_system(
        case: CaseFile, system: str, on_step: Callable[[str, str], None] | None = None
    ) -> int:
        if system == "template":
            brief = build_brief(case, matcher.match(case), matcher.evidence, manifest)
            return store.add_run(brief, "template")
        from variant.agent.loop import AGENT_VERSION, run_agent
        from variant.evaluate.runner import Context, _failed_brief

        if client_factory is None:
            raise RuntimeError("the agent needs an OpenRouter client")
        name = f"agent:{model}@{AGENT_VERSION}"
        index = sum(1 for r in store.runs(case.id) if r.system == name)
        client = client_factory()
        if on_step is not None:
            client = ProgressClient(client, on_step)
        outcome = run_agent(case, model, client, matcher, manifest, index)
        brief = outcome.brief or _failed_brief(
            case, Context(matcher, manifest), name, outcome.error or "failed"
        )
        return store.add_run(brief, name, outcome.cost_usd, outcome.trace)

    home = build_home(repo, matcher, manifest, snapshot.name)
    guard = Guard(access_token, limits)
    ledger_path = ledger if ledger is not None else repo / "runs" / "ledger.json"

    def budget() -> tuple[float, float]:
        book = Ledger.load(ledger_path)
        return book.spent_usd, BUDGET_USD

    @app.middleware("http")
    async def guard_api(request: Request, call_next):
        """Access and request limits for every /api call (Plan 08); pages and assets pass."""
        if request.url.path.startswith("/api/"):
            try:
                guard.check_request(request)
            except Refused as r:
                return JSONResponse({"detail": r.detail}, status_code=r.status, headers=r.headers)
        return await call_next(request)

    app.include_router(
        build_router(
            store,
            matcher,
            home,
            snapshot.name,
            model,
            run_system,
            client_factory is not None,
            guard,
            budget,
            build_explainer(repo, matcher, manifest),
        )
    )

    dist = web if web is not None else repo / "web" / "dist"
    if (dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        """Every non-API path is a React route; the app decides what to show."""
        index = dist / "index.html"
        if path.startswith("api/"):
            return HTMLResponse("Not found", status_code=404)
        return FileResponse(index) if index.is_file() else HTMLResponse(NOT_BUILT)

    app.state.store = store
    return app
