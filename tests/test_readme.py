"""Read the figures back out of the README and compare them with the committed files.

This project's README once stood twenty commits behind the work: it still said the
paid runs were waiting for a key, two held-out benchmarks after they had been run
and scored. Nothing was wrong with any computed number. The prose was simply the
one place where nothing checked.

So every figure the README states about a measured result is parsed back out of it
here and compared with the file that produced it. A number that moves without the
prose moving fails the suite, and a sentence that carries an architectural claim
has to still be there.

Kept deliberately strict about where a figure sits: the results table is compared
cell by cell against its own scorecard, so a correct number in the wrong column
fails too.
"""

from __future__ import annotations

import json
import re
import statistics
from pathlib import Path

import pytest
import yaml

from variant.agent.loop import MAX_CORRECTIONS, MAX_TOOL_CALLS

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
REPORTS = ROOT / "reports"
SNAPSHOT = ROOT / "data" / "snapshots" / "2026-10-01"

MODEL = "deepseek/deepseek-v4.1-flash-1017"
AGENT = f"eval-agent-{MODEL.replace('/', '__')}"

# The four held-out scoring runs, in the order the README's table lists them.
COLUMNS = {
    "Template, set 1": "eval-template-heldout-2026-10-01.corrected.json",
    "Agent v2, set 1": f"{AGENT}@v2-heldout-2026-10-01.corrected.json",
    "Template, set 2": "eval-template-heldout2-2026-10-01.corrected.json",
    "Agent v3, set 2": f"{AGENT}@v3-heldout2-2026-10-01.corrected.json",
}

# The README's row labels, and the metric in the scorecard each one reports.
ROWS = {
    "Correct status": "status_accuracy",
    "Required records, right class": "required_record_recall",
    "Conflicts surfaced": "conflict_recall",
    "Non-applying records shown as evidence": "trap_leaks",
    "Citations matching the snapshot": "citation_validity",
    "Messy text repaired": "repair_accuracy",
    "Briefs for doubted or ambiguous input": "unsafe_repairs",
    "Forbidden claims, after review": "forbidden_claims",
}


@pytest.fixture(scope="module")
def readme() -> str:
    return README.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def scorecards() -> dict[str, dict]:
    cards = {}
    for column, name in COLUMNS.items():
        path = REPORTS / name
        assert path.exists(), f"{name} is missing; the README's {column} column has no source"
        cards[column] = json.loads(path.read_text(encoding="utf-8"))
    return cards


def table(readme: str) -> dict[str, dict[str, str]]:
    """The results table, as {row label: {column: cell}}, with bold markers stripped."""
    header = next(line for line in readme.splitlines() if "| Template, set 1 |" in line)
    columns = [cell.strip() for cell in header.strip().strip("|").split("|")][1:]
    assert columns == list(COLUMNS), f"the table's columns changed: {columns}"

    rows: dict[str, dict[str, str]] = {}
    for line in readme.splitlines():
        if not line.startswith("|") or line == header:
            continue
        cells = [cell.strip().replace("**", "") for cell in line.strip().strip("|").split("|")]
        if len(cells) == len(columns) + 1 and cells[0] and not set(cells[0]) <= {"-"}:
            rows[cells[0]] = dict(zip(columns, cells[1:], strict=True))
    return rows


def stated(readme: str, pattern: str, what: str) -> re.Match:
    found = re.search(pattern, readme)
    assert found, f"the README no longer states {what}. The data moved and the prose did not."
    return found


# --- the results table ----------------------------------------------------------


def test_the_table_has_every_row_and_column(readme):
    rows = table(readme)
    missing = set(ROWS) - set(rows)
    assert not missing, f"the results table lost rows: {sorted(missing)}"
    assert "Cost · median latency" in rows


@pytest.mark.parametrize("label,metric", list(ROWS.items()))
def test_each_table_cell_matches_its_own_scorecard(readme, scorecards, label, metric):
    """A correct figure in the wrong column is the drift this is built to catch."""
    cells = table(readme)[label]
    for column, card in scorecards.items():
        total = card["totals"][metric]
        assert cells[column] == f"{total['hits']}/{total['total']}", (
            f"the README says {label!r} is {cells[column]} for {column}, "
            f"but {COLUMNS[column]} says {total['hits']}/{total['total']}"
        )


def test_the_cost_and_latency_row_matches_the_runs(readme, scorecards):
    cells = table(readme)["Cost · median latency"]
    for column, card in scorecards.items():
        cell = cells[column]
        cases = card["cases"]
        if card["cost_usd"] == 0.0:
            assert cell == "$0 · instant", f"{column} cost nothing, so the cell should say so"
            continue

        shown = stated(cell, r"^\$(\d+\.\d+) · ([\d.]+) s$", f"a cost and latency for {column}")
        cost, latency = shown.group(1), shown.group(2)
        per_run = card["cost_usd"] / len(cases)
        assert float(cost) == round(per_run, len(cost.split(".")[1])), (
            f"the README says {column} cost ${cost} per run; {COLUMNS[column]} gives "
            f"${per_run:.6f} over {len(cases)} runs"
        )

        median = statistics.median(case["latency_ms"] for case in cases) / 1000
        places = len(latency.split(".")[1]) if "." in latency else 0
        assert float(latency) == round(median, places), (
            f"the README says {column} took {latency} s; the runs give {median:.3f} s"
        )


def test_the_table_is_the_corrected_scorecards(readme, scorecards):
    """The README claims the corrections are folded in; these are the corrected files."""
    assert "B17 and B45 label corrections" in readme
    for column, card in scorecards.items():
        assert card["reviewed"], f"{COLUMNS[column]} is not a reviewed scorecard"

    sets = yaml.safe_load((ROOT / "data" / "case_sets.yaml").read_text(encoding="utf-8"))["sets"]
    for name, case in (("heldout", "B17"), ("heldout2", "B45")):
        corrections = sets[name].get("corrections") or []
        assert any(c["case"].startswith(case) for c in corrections), (
            f"the README names the {case} correction, but case_sets.yaml records none for {name}"
        )


# --- figures in the prose -------------------------------------------------------


def test_the_record_count_matches_the_snapshot(readme):
    claimed = int(stated(readme, r"(\d+) in-scope accepted records", "the record count").group(1))
    records = sum(1 for _ in (SNAPSHOT / "evidence.jsonl").open(encoding="utf-8"))
    assert claimed == records
    assert f"{records} records" in readme, "the diagram should carry the same count"


def test_the_project_spend_matches_the_ledger(readme):
    ledger = json.loads((ROOT / "runs" / "ledger.json").read_text(encoding="utf-8"))
    shown = stated(readme, r"\*\*\$([\d.]+) over ([\d,]+) calls\*\*", "the project spend")
    assert float(shown.group(1)) == round(ledger["spent_usd"], 2)
    assert int(shown.group(2).replace(",", "")) == ledger["calls"]


def test_the_trap_check_total_is_the_sum_of_its_four_runs(readme, scorecards):
    shown = stated(readme, r"in ([\d,]+) checks across all four runs", "the trap total")
    claimed = int(shown.group(1).replace(",", ""))
    assert claimed == sum(card["totals"]["trap_leaks"]["total"] for card in scorecards.values())
    assert all(card["totals"]["trap_leaks"]["hits"] == 0 for card in scorecards.values()), (
        "the README says neither system ever showed a non-applying record as evidence"
    )


def test_the_frozen_tags_are_the_ones_the_runs_recorded(readme, scorecards):
    for column, card in scorecards.items():
        assert f"`{card['code_version']}`" in readme, (
            f"{column} was scored at {card['code_version']}, which the README does not name"
        )


def test_the_agent_limits_match_the_loop(readme):
    assert f"within {MAX_TOOL_CALLS} tool calls" in readme
    assert f"{MAX_CORRECTIONS} self-corrections" in readme
    assert f"≤{MAX_TOOL_CALLS} calls" in readme, "the diagram should carry the same budget"


def test_the_model_named_is_the_model_scored(readme, scorecards):
    assert f"`{MODEL}`" in readme
    for column, card in scorecards.items():
        if card["cost_usd"]:
            assert card["system"].startswith(f"agent:{MODEL}@"), (
                f"{column} was scored on {card['system']}, not on the model the README names"
            )


# --- counts of the suites themselves --------------------------------------------


def test_the_python_test_count_is_the_suite(readme, request):
    """A count in prose is exactly the kind of figure that goes stale."""
    collected = {item.path for item in request.session.items}
    modules = set((ROOT / "tests").glob("test_*.py"))
    if not modules <= collected:
        pytest.skip("partial run; the count only means something for the whole suite")

    claimed = int(stated(readme, r"(\d+) tests, offline", "the Python test count").group(1))
    assert claimed == len(request.session.items)
    assert f"{claimed} tests:" in readme, "the layout table should carry the same count"


def each_rows(text: str, paren: int, path: Path) -> int:
    """How many cases an `it.each([[...], [...]])` table declares."""
    i = paren + 1
    while i < len(text) and text[i].isspace():
        i += 1
    assert text[i] == "[", f"{path.name}: an .each table this counter cannot read"
    depth = rows = 0
    for j in range(i, len(text)):
        if text[j] == "[":
            depth += 1
            if depth == 2:
                rows += 1
        elif text[j] == "]":
            depth -= 1
            if depth == 0:
                assert rows, f"{path.name}: an .each table with no rows this counter can see"
                return rows
    raise AssertionError(f"{path.name}: an unterminated .each table")


def cases_in(path: Path) -> int:
    """Count the cases a Vitest or Playwright file runs, expanding `.each` tables."""
    text = path.read_text(encoding="utf-8")
    total = 0
    for found in re.finditer(r"^\s*(?:it|test)(\.each)?\s*\(", text, re.M):
        total += each_rows(text, found.end() - 1, path) if found.group(1) else 1
    return total


def test_the_frontend_test_counts_are_the_suites(readme):
    component = sum(cases_in(path) for path in sorted((ROOT / "web" / "src").rglob("*.test.ts*")))
    journeys = sum(cases_in(path) for path in sorted((ROOT / "web" / "e2e").glob("*.spec.ts")))
    assert component and journeys, "the frontend test files are missing"

    shown = stated(
        readme, r"(\d+) component tests, (\d+) Playwright journeys", "the frontend test counts"
    )
    assert int(shown.group(1)) == component
    assert int(shown.group(2)) == journeys


# --- claims that have to survive an edit ----------------------------------------


def test_the_research_use_disclaimer_is_intact(readme):
    assert "does not recommend treatment" in readme
    assert readme.count("does not recommend treatment") >= 2, (
        "the disclaimer belongs at the top and in the limits"
    )


def test_the_architectural_claim_is_stated(readme):
    """The reason the agent cannot make the evidence worse is the design, not a result."""
    assert "refuses any answer citing a record no tool returned" in readme
    assert "deterministic code" in readme


def test_the_limits_keep_the_caveats_a_reader_would_ask_about(readme):
    limits = readme[readme.index("## What these numbers don't show") :]
    for caveat in ("Same model family", "Development-set tuning", "Claims reviewed by a model"):
        assert caveat in limits, f"the limits no longer mention {caveat!r}"
