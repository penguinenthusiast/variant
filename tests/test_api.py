"""The JSON API for the React workbench (Plan 07), through FastAPI's TestClient.

Agent runs use the scripted oracle model, so nothing touches the network.
"""

import pytest
from conftest import PILOT
from fake_llm import OracleClient

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from variant.workbench.app import create_app  # noqa: E402

ROOT = PILOT.parents[1]
SNAPSHOT = ROOT / "data" / "snapshots" / "2026-10-01"
REFERENCE = ROOT / "data" / "reference"
pytestmark = pytest.mark.skipif(
    not (SNAPSHOT / "evidence.jsonl").exists(), reason="snapshot not built"
)

CASE = {
    "question": "Does the KRAS G12C inhibitor evidence extend to G12D?",
    "gene": "KRAS",
    "text": "G12D",
    "cancer": "lung adenocarcinoma",
    "stage": "IV",
    "negatives": [{"gene": "ALK", "reported": "fusion"}],
}


@pytest.fixture
def api(tmp_path):
    return TestClient(
        create_app(tmp_path / "wb.sqlite", SNAPSHOT, REFERENCE, client_factory=OracleClient)
    )


def test_meta_reports_the_agent(api):
    meta = api.get("/api/meta").json()
    assert meta == {**meta, "snapshot": "2026-10-01", "agent": True, "pending": 0}


def test_home_scene_is_built_from_the_matcher(api):
    home = api.get("/api/home").json()
    scene = home["scene"]
    assert scene["typed"] == "KRAS p.Gly12Asp" and scene["canonical"] == "KRAS G12D"
    assert scene["counts"] == {"exact": 2, "broader": 30, "set_aside": 157}
    assert scene["spotlight"]["eid"] == 9431
    assert sorted(c["eid"] for c in scene["conflict"]) == [999, 2998]
    assert next(r for r in scene["window"] if r["at"])["aa"] == "D"


def test_read_agrees_with_the_normalizer(api):
    ok = api.post(
        "/api/read", json={"gene": "KRAS", "text": "p.Gly12Asp", "cancer": "lung adenocarcinoma"}
    ).json()
    assert ok["status"] == "ok" and ok["canonical"] == "KRAS G12D" and ok["cancer"]["level"] == 3
    typo = api.post("/api/read", json={"gene": "EGFR", "text": "K858R"}).json()
    assert (
        typo["status"] == "mismatch"
        and "858 is L" in typo["message"]
        and typo["reference_at_pos"] == "L"
    )
    dna = api.post("/api/read", json={"gene": "EGFR", "text": "c.2303G>T (p.S768I)"}).json()
    assert dna["status"] == "agent" and "S768I" in dna["message"]
    assert (
        api.post("/api/read", json={"gene": "ROS1", "text": "fusion"}).json()["status"] == "scope"
    )
    assert (
        api.post("/api/read", json={"gene": "KRAS", "text": "G12D", "cancer": ""}).json()["cancer"][
            "kind"
        ]
        == "unknown"
    )


def test_preview_counts_match_a_full_run(api):
    pv = api.post(
        "/api/preview", json={"gene": "KRAS", "text": "G12D", "cancer": "lung adenocarcinoma"}
    ).json()
    assert (pv["exact"], pv["broader"], pv["set_aside"]) == (2, 30, 157)
    created = api.post("/api/cases", json=CASE).json()
    view = api.get(f"/api/briefs/{created['run_id']}").json()
    assert [lane["count"] for lane in view["evidence_map"]["lanes"]] == [2, 30, 157]


def test_brief_view_carries_explanations_and_the_question_fact(api):
    run_id = api.post("/api/cases", json=CASE).json()["run_id"]
    view = api.get(f"/api/briefs/{run_id}").json()
    assert view["review_state"] == "pending"
    assert view["evidence_map"]["explanations"]["9431"]["verdict"] == "Near match"
    assert view["question_fact"].startswith("All 17 KRAS G12C records are set aside")


def test_review_needs_a_note_and_the_log_grows(api):
    run_id = api.post("/api/cases", json=CASE).json()["run_id"]
    bad = api.post(
        f"/api/briefs/{run_id}/review", json={"decision": "approved", "reviewer": "A", "note": " "}
    )
    assert bad.status_code == 400 and "note" in bad.json()["detail"]
    ok = api.post(
        f"/api/briefs/{run_id}/review",
        json={"decision": "approved", "reviewer": "A", "note": "Checked."},
    ).json()
    assert ok["review_state"] == "approved" and [e["action"] for e in ok["audit"]] == [
        "created",
        "approved",
    ]
    assert api.get("/api/queue").json() == []
    export = api.get(f"/api/briefs/{run_id}/export").json()
    assert export["workbench"]["review"]["note"] == "Checked."


def test_agent_run_and_refusal_without_key(api, tmp_path):
    run = api.post("/api/cases", json={**CASE, "system": "agent"}).json()
    view = api.get(f"/api/briefs/{run['run_id']}").json()
    assert view["system"].startswith("agent:") and view["trace"]
    no_key = TestClient(create_app(tmp_path / "b.sqlite", SNAPSHOT, REFERENCE, client_factory=None))
    refused = no_key.post("/api/cases", json={**CASE, "system": "agent"})
    assert refused.status_code == 400 and "OpenRouter key" in refused.json()["detail"]


def test_invalid_case_is_a_422_with_the_field(api):
    bad = api.post("/api/cases", json={**CASE, "gene": "kras!"})
    assert bad.status_code == 422
    assert any("gene" in ".".join(map(str, e["loc"])) for e in bad.json()["detail"])


def test_library_lists_latest_run_per_case(api):
    api.post("/api/cases", json=CASE)
    rows = api.get("/api/cases").json()
    assert len(rows) == 1 and rows[0]["title"] == "KRAS G12D in Lung Adenocarcinoma"


def test_react_routes_fall_back_to_the_app(tmp_path):
    web = tmp_path / "dist"
    (web / "assets").mkdir(parents=True)
    (web / "index.html").write_text("<div id=root></div>")
    client = TestClient(create_app(tmp_path / "w.sqlite", SNAPSHOT, REFERENCE, web=web))
    for path in ("/", "/cases/new", "/briefs/3"):
        assert client.get(path).text == "<div id=root></div>"
    assert client.get("/api/nope").status_code == 404


def test_unbuilt_app_explains_how_to_build(tmp_path):
    client = TestClient(
        create_app(tmp_path / "w.sqlite", SNAPSHOT, REFERENCE, web=tmp_path / "none")
    )
    assert "npm run build" in client.get("/").text
