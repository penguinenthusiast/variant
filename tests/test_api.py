"""The JSON API for the React workbench (Plan 07), through FastAPI's TestClient.

Agent runs use the scripted oracle model, so nothing touches the network.
"""

import time

import pytest
from conftest import PILOT
from fake_llm import OracleClient

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from variant.cases import CaseFile  # noqa: E402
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
    assert scene["headline"].startswith("Exact evidence exists, and it is weak")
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
    both = api.post("/api/read", json={"gene": "EGFR", "text": "c.2303G>T (p.S768I)"}).json()
    assert both["status"] == "ok" and both["canonical"] == "EGFR S768I"  # v3 reads the protein
    dna = api.post("/api/read", json={"gene": "EGFR", "text": "c.2303G>T"}).json()
    assert dna["status"] == "unsupported" and "protein change" in dna["message"]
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
    res = api.get(f"/api/briefs/{run_id}/export")
    assert "attachment" in res.headers["content-disposition"]
    export = res.json()
    assert export["workbench"]["review"]["note"] == "Checked."
    assert export["evidence_map"]["lanes"]


def wait_for(api, job_id):
    for _ in range(200):
        job = api.get(f"/api/jobs/{job_id}").json()
        if job["state"] != "running":
            return job
        time.sleep(0.02)
    raise AssertionError("the agent job never finished")


def test_agent_run_and_refusal_without_key(api, tmp_path):
    run = api.post("/api/cases", json={**CASE, "system": "agent"}).json()
    assert run["run_id"] is None and run["job_id"]
    job = wait_for(api, run["job_id"])
    assert job["state"] == "done", job
    assert job["steps"][0] == "Reading the alteration: G12D"
    assert "Writing the brief" in job["steps"]
    view = api.get(f"/api/briefs/{job['run_id']}").json()
    assert view["system"].startswith("agent:") and view["trace"]
    assert view["agent_summary"] and "PREDICTIVE" not in view["agent_summary"]
    steps = view["trace_steps"]
    assert steps[0] == {"label": "Read the alteration", "detail": "“G12D” → KRAS G12D", "ok": True}
    assert "Sorted the records" in [s["label"] for s in steps]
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


def test_case_id_uses_the_canonical_alteration(api):
    made = api.post("/api/cases", json={**CASE, "text": "p.Gly12Asp"}).json()
    assert "g12d" in made["case_id"].lower() and "gly" not in made["case_id"].lower()


def test_unknown_job_is_a_404(api):
    assert api.get("/api/jobs/nope").status_code == 404


def test_adding_the_tumor_type_reruns_as_a_new_case(api):
    first = api.post("/api/cases", json={**CASE, "cancer": ""}).json()
    view = api.get(f"/api/briefs/{first['run_id']}").json()
    assert view["brief"]["status"] != "brief"
    again = api.post(
        f"/api/cases/{first['case_id']}/context", json={"cancer": "lung adenocarcinoma"}
    ).json()
    assert again["case_id"] != first["case_id"]
    view = api.get(f"/api/briefs/{again['run_id']}").json()
    assert view["brief"]["status"] == "brief"
    blank = api.post(f"/api/cases/{first['case_id']}/context", json={"cancer": " "})
    assert blank.status_code == 400
    assert api.post("/api/cases/none/context", json={"cancer": "x"}).status_code == 404


def test_stop_messages_are_in_plain_words(api):
    made = api.post("/api/cases", json={**CASE, "cancer": ""}).json()
    view = api.get(f"/api/briefs/{made['run_id']}").json()
    assert view["message"] and "_" not in view["message"]


def test_failed_tool_calls_read_as_sentences():
    from variant.workbench.views import trace_steps

    trace = [
        {
            "kind": "tool",
            "name": "normalize_alteration",
            "arguments": '{"gene":"EGFR","text":"c.2303G>T (p.S768I)"}',
            "result": {
                "ok": False,
                "message": "'c.2303G>T (p.S768I)' is DNA-level notation; "
                "give the protein change (scope §4)",
            },
        }
    ]
    (step,) = trace_steps(trace)
    assert not step.ok and "§" not in step.detail and step.detail.startswith("“c.2303G>T")


def test_agent_jobs_survive_a_new_app_instance(api, tmp_path):
    run = api.post("/api/cases", json={**CASE, "system": "agent"}).json()
    job = wait_for(api, run["job_id"])
    again = TestClient(
        create_app(tmp_path / "wb.sqlite", SNAPSHOT, REFERENCE, client_factory=OracleClient)
    )
    assert again.get(f"/api/jobs/{run['job_id']}").json() == job


def test_a_restart_closes_jobs_it_interrupted(tmp_path):
    from variant.workbench.store import INTERRUPTED, Store

    store = Store(tmp_path / "s.sqlite")
    case = CaseFile.model_validate(
        {
            "schema_version": 1,
            "id": "W001-x",
            "question": "q",
            "context": {"cancer": None, "stage": None, "specimen": None, "prior_therapies": []},
            "alterations": [{"gene": "KRAS", "reported": "G12D"}],
            "negative_findings": [],
        }
    )
    store.add_case(case)
    store.add_job("j1", case.id, "agent")
    store.add_job_step("j1", "Reading the alteration: G12D")
    reopened = Store(tmp_path / "s.sqlite")
    job = reopened.job("j1")
    assert job["state"] == "failed" and job["error"] == INTERRUPTED
    assert job["steps"] == ["Reading the alteration: G12D"]


# ---- access, limits and budget (Plan 08, item 6) ----


def test_access_token_gates_every_api_request(tmp_path):
    client = TestClient(
        create_app(tmp_path / "a.sqlite", SNAPSHOT, REFERENCE, access_token="s3cret-token")
    )
    assert client.get("/api/session").json() == {"required": True, "signed_in": False}
    refused = client.get("/api/meta")
    assert refused.status_code == 401 and "access token" in refused.json()["detail"]
    assert client.post("/api/session", json={"token": "wrong"}).status_code == 401
    ok = client.post("/api/session", json={"token": "s3cret-token"})
    assert ok.status_code == 200 and "s3cret-token" not in ok.headers["set-cookie"]
    assert "httponly" in ok.headers["set-cookie"].lower()
    assert client.get("/api/meta").status_code == 200  # the cookie now travels with requests


def test_without_a_token_nothing_asks_for_one(api):
    assert api.get("/api/session").json() == {"required": False, "signed_in": True}
    assert api.get("/api/meta").status_code == 200


def test_agent_runs_are_limited_per_hour(tmp_path):
    from variant.workbench.guard import Limits

    client = TestClient(
        create_app(
            tmp_path / "l.sqlite",
            SNAPSHOT,
            REFERENCE,
            client_factory=OracleClient,
            limits=Limits(agent_per_hour=2, agent_at_once=5),
            ledger=tmp_path / "ledger.json",
        )
    )
    for _ in range(2):
        wait_for(
            client, client.post("/api/cases", json={**CASE, "system": "agent"}).json()["job_id"]
        )
    third = client.post("/api/cases", json={**CASE, "system": "agent"})
    assert third.status_code == 429 and "2 times an hour" in third.json()["detail"]
    assert int(third.headers["retry-after"]) > 0
    assert client.post("/api/cases", json=CASE).status_code == 200  # the rules are never limited
    assert len(client.get("/api/cases").json()) == 3  # the refused run left no orphan case


def test_requests_per_minute_spare_job_polling(tmp_path):
    from variant.workbench.guard import Limits

    client = TestClient(
        create_app(
            tmp_path / "r.sqlite",
            SNAPSHOT,
            REFERENCE,
            client_factory=OracleClient,
            limits=Limits(requests_per_minute=3),
            ledger=tmp_path / "ledger.json",
        )
    )
    job = client.post("/api/cases", json={**CASE, "system": "agent"}).json()["job_id"]
    for _ in range(10):  # polling a job never counts
        assert client.get(f"/api/jobs/{job}").status_code == 200
    assert client.get("/api/meta").status_code == 200
    assert client.get("/api/meta").status_code == 200
    too_many = client.get("/api/meta")
    assert too_many.status_code == 429 and "wait" in too_many.json()["detail"]


def test_spent_budget_turns_the_agent_off_with_a_reason(tmp_path):
    import json as _json

    ledger = tmp_path / "ledger.json"
    ledger.write_text(_json.dumps({"spent_usd": 10.0, "calls": 999}))
    client = TestClient(
        create_app(
            tmp_path / "b.sqlite", SNAPSHOT, REFERENCE, client_factory=OracleClient, ledger=ledger
        )
    )
    meta = client.get("/api/meta").json()
    assert meta["agent"] is False and meta["spent_usd"] == 10.0 and "budget" in meta["agent_note"]
    refused = client.post("/api/cases", json={**CASE, "system": "agent"})
    assert refused.status_code == 400 and "budget" in refused.json()["detail"]


def test_explainer_states_the_matchers_facts(api):
    x = api.get("/api/explainer").json()
    assert x["canonical"] == "EGFR S768I" and x["counts"] == {
        "exact": 5,
        "broader": 20,
        "set_aside": 249,
    }
    assert [r["eid"] for r in x["exact"]] == [11229, 1394, 1395, 2906, 4273]
    assert x["conflict"] == {
        "therapy": "Erlotinib",
        "response": [1394],
        "resistance": [4273],
        "no_support": [2906],
    }
    assert "".join(r["aa"] for r in x["window"]) == "YVMAIVDNP"
    assert x["snapshot"]["in_scope"] == 852 and x["snapshot"]["dropped"] == 4088
    assert len(x["metrics_good"]) == 7 and x["metrics_zero"] == ["trap_leaks", "forbidden_claims"]
    assert x["trace"][0]["ok"] is False and x["trace"][2]["detail"] == "“S768I” → EGFR S768I"
