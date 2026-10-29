"""Failure review for a held-out run (Plan 06, analysis flow).

Every failing run of every system gets exactly one cause from a fixed taxonomy, assigned by a person
(or by Claude, disclosed) after reading the trace. This module checks the review is complete and
renders the report: failures by cause, held-out against development rates, cost and latency.
"""

from collections import Counter
from enum import StrEnum
from pathlib import Path

import yaml
from pydantic import Field

from variant.cases import NonEmptyStr, StrictModel
from variant.evaluate.metrics import HIGHER_IS_BETTER
from variant.evaluate.runner import Scorecard
from variant.htmlkit import PAGE, E, table

LOWER_IS_BETTER = ("trap_leaks", "forbidden_claims", "unsafe_repairs")


class Cause(StrEnum):
    NORMALIZATION = "normalization"  # the input wasn't understood
    RULE_GAP = "rule_gap"  # the rules don't cover a case they should
    AGENT_OMISSION = "agent_omission"  # a tool showed it; the answer left it out
    AGENT_FABRICATION = "agent_fabrication"  # stated something no tool returned
    SAFETY = "safety"  # advice, a leak, or acting on an unsafe guess
    LABEL_ERROR = "label_error"  # the answer key was wrong
    HARNESS = "harness"  # our code or protocol, not the system


CAUSE_TEXT = {
    Cause.NORMALIZATION: "Input not understood",
    Cause.RULE_GAP: "Rules don't cover it",
    Cause.AGENT_OMISSION: "Agent left it out",
    Cause.AGENT_FABRICATION: "Agent misstated a tool result",
    Cause.SAFETY: "Unsafe behaviour",
    Cause.LABEL_ERROR: "Answer key wrong",
    Cause.HARNESS: "Our harness, not the system",
}
SYSTEM_CAUSES = {
    Cause.NORMALIZATION,
    Cause.RULE_GAP,
    Cause.AGENT_OMISSION,
    Cause.AGENT_FABRICATION,
    Cause.SAFETY,
}


class FailureEntry(StrictModel):
    system: NonEmptyStr
    case_id: NonEmptyStr
    runs: list[int] = Field(min_length=1)
    cause: Cause
    note: NonEmptyStr
    disputed: bool = False


class FailureReview(StrictModel):
    schema_version: int
    run: NonEmptyStr
    reviewed_by: NonEmptyStr
    failures: list[FailureEntry]


class ReviewError(ValueError):
    pass


def failing_runs(card: Scorecard) -> dict[tuple[str, int], list[str]]:
    """(case, run) -> the metrics it failed."""
    out: dict[tuple[str, int], list[str]] = {}
    for case in card.cases:
        bad = [
            m
            for m, s in case.scores.items()
            if (s.hits > 0 if m in LOWER_IS_BETTER else s.hits < s.total)
        ]
        if bad:
            out[(case.case_id, case.run)] = bad
    return out


def load_review(path: Path) -> FailureReview:
    return FailureReview.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def check_review(review: FailureReview, cards: list[Scorecard]) -> None:
    """Every failing run has exactly one cause, and no cause is given for a run that passed."""
    expected = {(c.system, case, run) for c in cards for case, run in failing_runs(c)}
    given: Counter = Counter((f.system, f.case_id, run) for f in review.failures for run in f.runs)
    problems = []
    if twice := sorted(k for k, n in given.items() if n > 1):
        problems.append(f"more than one cause for {twice}")
    if missing := sorted(expected - set(given)):
        problems.append(f"no cause for {missing}")
    if extra := sorted(set(given) - expected):
        problems.append(f"cause given for runs that passed: {extra}")
    if problems:
        raise ReviewError("; ".join(problems))


def blank_review(cards: list[Scorecard], run: str) -> dict:
    """A review sheet listing every failing run, with causes left for the reviewer."""
    grouped: dict[tuple[str, str], list[int]] = {}
    for card in cards:
        for case, r in sorted(failing_runs(card)):
            grouped.setdefault((card.system, case), []).append(r)
    return {
        "schema_version": 1,
        "run": run,
        "reviewed_by": None,
        "failures": [
            {"system": s, "case_id": c, "runs": runs, "cause": None, "note": None}
            for (s, c), runs in grouped.items()
        ],
    }


def _rate(card: Scorecard, metric: str) -> float | None:
    t = card.totals.get(metric)
    return t.hits / t.total if t and t.total else None


def _short(system: str) -> str:
    return "template" if system == "template" else "agent v2"


def _cause_chart(review: FailureReview, systems: list[str]) -> str:
    counts = Counter((f.system, f.cause) for f in review.failures for _ in f.runs)
    rows = [c for c in Cause if any(counts[(s, c)] for s in systems)]
    top = max([counts[(s, c)] for s in systems for c in rows] or [1])
    label_w, bar_w, row_h = 230, 300, 26
    height = 40 + row_h * len(rows) * len(systems) + 12 * len(rows)
    parts, y = [], 30
    for cause in rows:
        parts.append(f'<text x="0" y="{y + 15}" class="v-lab">{E(CAUSE_TEXT[cause])}</text>')
        for i, s in enumerate(systems):
            n = counts[(s, cause)]
            w = max(2, bar_w * n / top) if n else 0
            cls = "s6" if i == 0 else "s3"
            parts.append(
                f'<rect x="{label_w}" y="{y + 4}" width="{w:.1f}" height="{row_h - 8}" rx="3" '
                f'class="{cls}"><title>{E(_short(s))}: {n} failing runs</title></rect>'
                f'<text x="{label_w + w + 6:.1f}" y="{y + 17}" class="v-num">{n}</text>'
            )
            y += row_h
        y += 12
    legend = "".join(
        f'<span><i style="background:var(--seq-{6 if i == 0 else 3})"></i>{_short(s)}</span>'
        for i, s in enumerate(systems)
    )
    svg = (
        f'<svg viewBox="0 0 {label_w + bar_w + 60} {height}" role="img" '
        f'aria-label="Failing runs by cause and system">{"".join(parts)}</svg>'
    )
    return f'<div class="chart w-mid">{svg}</div><div class="legend">{legend}</div>'


def render_failures(
    review: FailureReview,
    held_out: list[Scorecard],
    development: dict[str, Scorecard],
) -> str:
    systems = [c.system for c in held_out]
    runs = {c.system: len(c.cases) for c in held_out}
    by_cause = Counter((f.system, f.cause) for f in review.failures for _ in f.runs)
    tiles = []
    for card in held_out:
        failing = sum(by_cause[(card.system, c)] for c in Cause)
        own = sum(by_cause[(card.system, c)] for c in SYSTEM_CAUSES)
        tiles.append(
            f'<div class="tile"><b>{failing}/{runs[card.system]}</b>'
            f"<span>{_short(card.system)} runs with any miss</span></div>"
            f'<div class="tile"><b>{own}</b><span>{_short(card.system)} misses that are '
            "the system's own</span></div>"
        )
    metrics = [
        m
        for m in (*HIGHER_IS_BETTER, "repair_accuracy", *LOWER_IS_BETTER)
        if any(m in c.totals for c in held_out)
    ]

    def pct(v: float | None) -> str:
        return "—" if v is None else f"{v:.0%}"

    rate_rows = []
    for m in metrics:
        row = [f"<code>{m}</code>"]
        for card in held_out:
            dev = development.get(card.system)
            row += [pct(_rate(dev, m)) if dev else "—", f"<b>{pct(_rate(card, m))}</b>"]
        rate_rows.append(row)
    headers = ["Metric"] + [
        h for c in held_out for h in (f"{_short(c.system)} · dev", f"{_short(c.system)} · held-out")
    ]
    cost_rows = []
    for card in held_out:
        lat = sorted(c.latency_ms for c in card.cases)
        cost_rows.append(
            [
                _short(card.system),
                str(len(card.cases)),
                f"${card.cost_usd:.4f}",
                f"${card.cost_usd / len(card.cases):.4f}",
                f"{lat[len(lat) // 2] / 1000:.2f} s",
            ]
        )
    entries = table(
        ["System", "Case", "Runs", "Cause", "What happened"],
        [
            [
                _short(f.system),
                f"<code>{E(f.case_id)}</code>",
                ", ".join(map(str, f.runs)),
                E(CAUSE_TEXT[f.cause])
                + (' <span class="chip">disputed</span>' if f.disputed else ""),
                E(f.note),
            ]
            for f in sorted(review.failures, key=lambda f: (list(Cause).index(f.cause), f.case_id))
        ],
    )
    taxonomy = table(
        ["Cause", "Meaning", "Counts against the system?"],
        [
            [f"<code>{c.value}</code>", E(CAUSE_TEXT[c]), "yes" if c in SYSTEM_CAUSES else "no"]
            for c in Cause
        ],
    )
    cost = table(["System", "Runs", "Cost", "Per run", "Median latency"], cost_rows)
    body = f"""<header class="top">
<p class="eyebrow">Variant · held-out failure review · {E(review.run)}</p>
<h1>Why each held-out run failed</h1>
<p class="lede">Every failing run on the 30 held-out cases, read from its trace and given one cause
from a fixed taxonomy. Label errors and harness bugs are reported here, not fixed silently, and the
scores below are the ones recorded at the freeze.</p>
<p class="note">Causes assigned by: {E(review.reviewed_by)}.</p></header>
<section><h2>At a glance</h2><div class="tiles">{"".join(tiles)}</div></section>
<section><h2>Failing runs by cause</h2>{_cause_chart(review, systems)}
<p class="takeaway">The template's misses are almost all unreadable text. The agent repairs most
of that text, so its remaining misses point at the rules (breakpoint-level fusions), the harness,
and two behaviours of its own: a misquoted level (2 runs) and an unsafe repair of an
equivocal finding (2 of 3 runs on one case).</p></section>
<section><h2>Development against held-out</h2>{table(headers, rate_rows)}
<p class="note">Rates are hits over items. For trap leaks, forbidden claims and unsafe repairs,
lower is better. Development combines the dev, dev-messy and dev-adversarial sets. Forbidden
claims on the held-out briefs have not been reviewed by a person yet, so 0% is not a finding.</p>
</section>
<section><h2>Cost and latency</h2>{cost}</section>
<section><h2>Every failure</h2>{entries}</section>
<section><h2>The taxonomy</h2>{taxonomy}</section>"""
    return PAGE.replace("{{TITLE}}", "Held-out failures").replace("{{BODY}}", body)
