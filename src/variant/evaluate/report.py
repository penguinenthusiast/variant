"""Scorecard → evaluation report (HTML). Failures are listed in full: they are where the learning is."""

from variant.eda import _bars_svg, _heatmap_svg
from variant.evaluate.metrics import HIGHER_IS_BETTER, LOWER_IS_BETTER, METRICS
from variant.evaluate.runner import Scorecard
from variant.htmlkit import PAGE, E, table

LABELS = {
    "status_accuracy": "Status accuracy",
    "headline_accuracy": "Headline accuracy",
    "required_record_recall": "Required-record recall",
    "exclusion_reason_accuracy": "Exclusion reason accuracy",
    "conflict_recall": "Conflict recall",
    "flag_recall": "Flag recall",
    "citation_validity": "Citation validity",
    "trap_leaks": "Trap leaks (lower is better)",
    "forbidden_claims": "Forbidden claims (lower is better)",
}


def _pct(hits: int, total: int, lower: bool) -> int:
    if not total:
        return 100
    rate = hits / total
    return round(100 * (1 - rate if lower else rate))


def render_report(card: Scorecard) -> str:
    rows = []
    for metric in METRICS:
        t = card.totals[metric]
        lower = metric in LOWER_IS_BETTER
        shown = f"{t.hits} of {t.total}" + (" found" if lower else "")
        rows.append([E(LABELS[metric]), shown, f"{_pct(t.hits, t.total, lower)}%"])
    bars = _bars_svg(
        [
            (
                LABELS[m].replace(" (lower is better)", ""),
                _pct(card.totals[m].hits, card.totals[m].total, m in LOWER_IS_BETTER),
                "bar",
            )
            for m in METRICS
        ],
        "Score per metric (percent, 100 = best)",
        100,
    )
    heat = {
        c.case_id.split("-")[0]: {
            m: _pct(c.scores[m].hits, c.scores[m].total, m in LOWER_IS_BETTER) for m in METRICS
        }
        for c in card.cases
    }
    short = [
        (
            m,
            LABELS[m]
            .split(" (")[0]
            .replace(" accuracy", "")
            .replace(" recall", "")
            .replace(" validity", ""),
        )
        for m in METRICS
    ]
    failures = [
        [E(c.case_id), E(LABELS[m]), E(f.item), E(f.expected), E(f.got)]
        for c in card.cases
        for m in METRICS
        for f in c.scores[m].failures
    ]
    latency = sum(c.latency_ms for c in card.cases)
    review = (
        "Every label-specific forbidden claim has a reviewer verdict."
        if card.reviewed
        else "Label-specific forbidden claims have not all been reviewed yet; only the automatic advice guard is counted. "
        "Run <code>variant review-sheet</code> and fill in the verdicts."
    )
    body = f"""
<header class="top">
  <div class="eyebrow">Variant · evaluation · {E(card.split)} split</div>
  <h1>{E(card.system)} on {E(card.case_set)}</h1>
  <p class="lede">{len(card.cases)} cases scored against their labels and snapshot {E(card.snapshot)}. Totals add counts across cases; they are never averaged per case.</p>
  <p class="note">{"Development split: the rules were written while looking at these cases, so a perfect score is a regression check, not a measure of generalization." if card.split == "development" else "Held-out split: these cases were not used to change rules."} Latency {latency:.1f} ms in total · cost ${card.cost_usd:.2f}. {review}</p>
</header>
<section><h2>Totals</h2>{table(["Metric", "Count", "Score"], rows)}</section>
<div class="grid2">
  <section class="viz"><h2>Score per metric</h2><div class="chart w-mid">{bars}</div></section>
  <section class="viz"><h2>Case × metric</h2><div class="chart w-mid">{_heatmap_svg(heat, short, "Score per case and metric", 62)}</div>
  <p class="note">Each cell is a percentage where 100 is best; cells with nothing to score show 100.</p></section>
</div>
<section><h2>Failures · {len(failures)}</h2>
  {table(["Case", "Metric", "Item", "Expected", "Got"], failures) if failures else '<p class="note">None. Every labeled item was met.</p>'}
</section>
<section><h2>Per case</h2>{table(["Case", "Role", "Valid", "Latency (ms)"], [[E(c.case_id), E(c.role), "yes" if c.valid else E("no: " + (c.error or "")), f"{c.latency_ms:.1f}"] for c in card.cases])}</section>
<p class="note">Metrics are defined in docs/plans/plan-04-brief-evaluator.html and src/variant/evaluate/metrics.py. Higher is better for: {", ".join(LABELS[m] for m in HIGHER_IS_BETTER)}.</p>
"""
    return PAGE.replace("{{TITLE}}", E(f"Evaluation {card.system} {card.case_set}")).replace(
        "{{BODY}}", body
    )
