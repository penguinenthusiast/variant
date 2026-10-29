"""The review workbench (Plan 06): intake, run, brief, review and export, via FastAPI's TestClient.

Agent runs use the scripted oracle model, so nothing touches the network.
"""

import sqlite3

import pytest
from conftest import PILOT
from fake_llm import OracleClient

from variant.match.matcher import Matcher
from variant.normalize.case import Stop, normalize_alteration

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from variant.workbench.app import create_app, parse_lines, parse_therapies  # noqa: E402

ROOT = PILOT.parents[1]
SNAPSHOT = ROOT / "data" / "snapshots" / "2026-10-01"
REFERENCE = ROOT / "data" / "reference"
pytestmark = pytest.mark.skipif(
    not (SNAPSHOT / "evidence.jsonl").exists(), reason="snapshot not built"
)

P02 = {
    "question": "Does the KRAS G12C inhibitor evidence extend to G12D?",
    "cancer": "lung adenocarcinoma",
    "stage": "IV",
    "specimen": "tumor tissue",
    "alterations": "KRAS G12D",
    "negatives": "EGFR L858R\nALK fusion",
    "prior": "",
    "system": "template",
}


@pytest.fixture
def client(tmp_path):
    app = create_app(tmp_path / "wb.sqlite", SNAPSHOT, REFERENCE, client_factory=OracleClient)
    return TestClient(app)


def submit(client, **changes):
    return client.post("/cases", data={**P02, **changes}, follow_redirects=False)


def run_id(response) -> int:
    assert response.status_code == 303, response.text[:500]
    return int(response.headers["location"].rsplit("/", 1)[1])


def test_parsers_read_one_item_per_line():
    assert parse_lines("EGFR L858R\n\n kras g12d ") == [
        {"gene": "EGFR", "reported": "L858R"},
        {"gene": "KRAS", "reported": "g12d"},
    ]
    assert parse_therapies("erlotinib: progressed\nchemo") == [
        {"therapy": "erlotinib", "outcome": "progressed"},
        {"therapy": "chemo", "outcome": "unknown"},
    ]


def test_pages_render(client):
    for path in ("/", "/cases", "/queue"):
        r = client.get(path)
        assert r.status_code == 200 and "Variant workbench" in r.text


def test_template_run_produces_a_brief_waiting_for_review(client):
    rid = run_id(submit(client))
    page = client.get(f"/briefs/{rid}")
    assert page.status_code == 200
    assert "KRAS G12D in Lung Adenocarcinoma" in page.text
    assert "pending" in page.text
    assert "KRAS G12D" in client.get("/queue").text
    library = client.get("/cases").text
    assert "W001-kras-g12d" in library


def test_review_without_a_note_is_refused_with_a_clear_message(client):
    rid = run_id(submit(client))
    r = client.post(f"/briefs/{rid}/review", data={"decision": "approved", "reviewer": "me"})
    assert r.status_code == 400
    assert "needs a note" in r.text
    assert client.get(f"/briefs/{rid}.json").json()["workbench"]["review_state"] == "pending"


def test_exported_brief_carries_its_review(client):
    rid = run_id(submit(client))
    r = client.post(
        f"/briefs/{rid}/review",
        data={"decision": "approved", "reviewer": "Reviewer A", "note": "Checked G12C traps."},
        follow_redirects=False,
    )
    assert r.status_code == 303
    exported = client.get(f"/briefs/{rid}.json").json()
    assert exported["case_id"] == "W001-kras-g12d"
    review = exported["workbench"]["review"]
    assert review == {
        **review,
        "decision": "approved",
        "reviewer": "Reviewer A",
        "note": "Checked G12C traps.",
    }
    assert [e["action"] for e in exported["workbench"]["audit"]] == ["created", "approved"]
    assert "Reviewer A" in client.get(f"/briefs/{rid}").text
    assert "KRAS G12D" not in client.get("/queue").text.split("<tbody>")[-1]


def test_audit_log_only_grows(client):
    rid = run_id(submit(client))
    store = client.app.state.store
    store.review(rid, "rejected", "A", "first look")
    store.review(rid, "approved", "B", "second look")
    assert store.audit_count() == 3
    assert store.run(rid).review_state == "approved"
    for sql in ("UPDATE audit SET note = 'x'", "DELETE FROM audit"):
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            store.db.execute(sql)
    assert store.audit_count() == 3


def test_live_hint_matches_the_normalizer(client):
    matcher = Matcher.load(SNAPSHOT, REFERENCE)
    for gene, text in [("EGFR", "A763_Y764insFQEA"), ("EGFR", "K858R"), ("KRAS", "G12D mut")]:
        hint = client.post("/hint", json={"kind": "alteration", "gene": gene, "text": text}).json()
        direct = normalize_alteration(gene, text, matcher.catalog, matcher.proteins)
        if isinstance(direct, Stop):
            assert hint == {"ok": False, "status": direct.status.value, "message": direct.message}
        else:
            assert hint["ok"] and hint["label"].startswith(direct.canonical)
    cancer = client.post("/hint", json={"kind": "cancer", "text": "lung adenocarcinoma"}).json()
    assert cancer == {"ok": True, "label": "Lung Adenocarcinoma · nsclc subtype"}


def test_invalid_case_is_shown_back_with_errors(client):
    r = submit(client, alterations="")
    assert r.status_code == 422
    assert "can&#39;t be saved" in r.text or "can't be saved" in r.text
    assert client.get("/cases").text.count("W00") == 0


def test_missing_cancer_stops_and_asks(client):
    rid = run_id(submit(client, cancer=""))
    assert "context required" in client.get(f"/briefs/{rid}").text.lower()


def test_agent_run_uses_the_same_pipeline_and_shows_its_trace(client):
    rid = run_id(submit(client, system="agent"))
    store = client.app.state.store
    run = store.run(rid)
    assert run.system.startswith("agent:") and run.status == "brief"
    page = client.get(f"/briefs/{rid}").text
    assert "How the agent got here" in page and "normalize_alteration" in page


def test_agent_is_refused_without_a_key(tmp_path):
    app = create_app(tmp_path / "wb.sqlite", SNAPSHOT, REFERENCE, client_factory=None)
    r = TestClient(app).post("/cases", data={**P02, "system": "agent"})
    assert r.status_code == 422 and "OpenRouter key" in r.text
