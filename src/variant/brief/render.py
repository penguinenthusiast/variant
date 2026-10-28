"""Render a Brief as one self-contained HTML page (Plan 04, D1). The page is generated from the JSON;
nothing here changes what the brief says."""

from variant.brief.build import describe
from variant.brief.model import Brief, EvidenceEntry
from variant.htmlkit import PAGE, E, table
from variant.labels import Headline

CIVIC = "https://civicdb.org/links/evidence_items/"
DISCLAIMER = (
    "Research summary of published evidence for human review. It does not recommend or rank "
    "treatments. Evidence levels and directions are CIViC's, shown as recorded."
)
_REASON = {
    "near_match": "near match: a different alteration",
    "combination_partner_absent": "combination partner absent",
    "negation_unverified": "NOT condition unverified",
    "wrong_context": "other cancer",
    "context_missing": "waiting for the tumor type",
}
_EXTRA_CSS = """<style>
:root { --done: #2f7a5b; --warn: #9a6a12; --warn-wash: #f6ecd8; }
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) { --done: #74c39e; --warn: #e0b45e; --warn-wash: #3a2f1a; } }
:root[data-theme="dark"] { --done: #74c39e; --warn: #e0b45e; --warn-wash: #3a2f1a; }
.headlines { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
@media (max-width: 760px) { .headlines { grid-template-columns: 1fr; } }
.hl { border: 1px solid var(--line); border-radius: 10px; padding: 14px; display: grid; gap: 6px; background: var(--surface); }
.hl b { font: 500 0.72rem/1 var(--mono); letter-spacing: 0.06em; text-transform: uppercase; color: var(--muted); }
.cls { display: inline-block; font: 500 0.72rem/1 var(--mono); padding: 4px 7px; border-radius: 4px; border: 1px solid var(--line); width: fit-content; }
.cls.exact { color: var(--done); border-color: currentColor; }
.cls.none { color: var(--muted); }
.conflict { border-left: 4px solid var(--warn); background: var(--warn-wash); border-radius: 6px; padding: 10px 14px; }
.facts { display: flex; flex-wrap: wrap; gap: 6px 18px; font-size: 0.88rem; color: var(--muted); }
td .ev { display: block; white-space: nowrap; }
.disclaimer { font-size: 0.82rem; color: var(--muted); border-top: 1px solid var(--line); padding-top: 12px; }
</style>"""


def _link(eid: int) -> str:
    return f'<a href="{CIVIC}{eid}">{eid}</a>'


def _why(entry: EvidenceEntry) -> list[str]:
    """Why a record is shown with a qualification, in words a reader can check on the page."""
    reasons = []
    if entry.match_class.value == "broader_alteration":
        reasons.append(f"category record: {entry.profile}")
    elif entry.match_class.value != "exact":
        reasons.append(entry.profile)
    if any(n.startswith("broader disease") for n in entry.notes):
        reasons.append(f"filed under {entry.disease}, a broader disease than NSCLC")
    elif any(n.startswith("related subtype") for n in entry.notes):
        reasons.append(f"filed under {entry.disease}, a different NSCLC subtype")
    if any(n.startswith("curator flag") for n in entry.notes):
        reasons.append("curator flag: CIViC marks it for re-review")
    return reasons


def _entry_html(entry: EvidenceEntry) -> str:
    text = E(describe(entry)).replace(f"EID {entry.eid}", f"EID {_link(entry.eid)}")
    why = _why(entry)
    extra = f' <span class="muted">({E(" · ".join(why))})</span>' if why else ""
    return f'<span class="ev">{text}{extra}</span>'


def _headline_card(title: str, head) -> str:
    if head is None:
        return ""
    chip = (
        '<span class="cls exact">exact evidence</span>'
        if head.headline is Headline.EXACT_EVIDENCE
        else '<span class="cls none">no exact evidence</span>'
    )
    return f'<div class="hl"><b>{title}</b>{chip}<span>{E(head.sentence)}</span></div>'


def render_brief(brief: Brief) -> str:
    s = brief.summary
    facts = [f"Reported as {', '.join(E(a.reported) for a in s.alterations) or '—'}"]
    facts += [E(x) for x in (s.stage and f"Stage {s.stage}", s.specimen) if x]
    contained = sorted({c for a in s.alterations for c in a.containing})
    if contained:
        facts.append("Belongs to: " + E(", ".join(contained)))
    facts.append(f"CIViC snapshot {E(brief.provenance.snapshot)} ({E(brief.provenance.release)})")
    parts = [
        _EXTRA_CSS,
        '<header class="top">',
        f'<div class="eyebrow">Variant · evidence brief · {E(brief.system)} · research use only</div>',
        f"<h1>{E(brief.title)}</h1>",
        f'<p class="lede">{E(s.question)}</p>',
        '<div class="facts">' + "".join(f"<span>{f}</span>" for f in facts) + "</div>",
        "</header>",
    ]
    if brief.status.value != "brief":
        parts.append(f"<section><h2>No brief: {E(brief.status.value.replace('_', ' '))}</h2>")
        parts += [f"<p>{E(t)}</p>" for t in brief.text]
        parts.append("</section>")
    else:
        parts.append(
            '<section class="headlines">'
            + _headline_card("Therapy response", brief.predictive)
            + _headline_card("Outcome association", brief.prognostic)
            + "</section>"
        )
        if brief.conflicts:
            parts.append(
                "<section><h2>Conflicts</h2>"
                + "".join(
                    f'<div class="conflict"><b>{E(c.kind.value.replace("_", " "))} · {E(c.therapy)}.</b> {E(c.sentence)}</div>'
                    for c in brief.conflicts
                )
                + "</section>"
            )
        rows = [
            [
                E(", ".join(r.therapies)),
                "".join(_entry_html(e) for e in r.exact) or "—",
                "".join(_entry_html(e) for e in r.broader) or "—",
                r.best_level.value,
                E("; ".join(r.notes)),
            ]
            for r in brief.therapy_rows
        ]
        parts.append(
            f"<section><h2>Therapy response · {len(brief.therapy_rows)} therapies</h2>"
            + '<p class="note">Row order follows the evidence each row holds: rows with exact evidence '
            "first, then by CIViC evidence level (A strongest, E weakest). It is not a ranking of "
            "therapies. Exact and broader records stay in separate columns, and each broader record "
            "says why it may not apply.</p>"
            + (
                table(["Therapy", "Exact", "Broader (may not apply)", "Best level", "Notes"], rows)
                if rows
                else "<p class='note'>No therapy evidence is shown.</p>"
            )
            + "</section>"
        )
        outcome = [
            [
                _entry_html(e),
                E(e.match_class.value.replace("_", " ")),
                E(e.disease),
                E("; ".join(e.notes)),
            ]
            for e in brief.outcome_rows
        ]
        parts.append(
            "<section><h2>Outcome association</h2>"
            + (
                table(["Record", "Match", "Disease", "Notes"], outcome)
                if outcome
                else "<p class='note'>No outcome evidence is shown.</p>"
            )
            + "</section>"
        )
        if brief.unknowns:
            parts.append(
                "<section><h2>Unknowns and notes</h2><ul>"
                + "".join(f"<li>{E(u)}</li>" for u in brief.unknowns)
                + "</ul></section>"
            )
    total = sum(g.count for g in brief.not_applicable)
    if total:
        digest = [
            [
                E(_REASON.get(g.reason.value, g.reason.value)),
                f"<code>{E(g.profile)}</code>",
                str(g.count),
                "yes" if g.in_case_context else "",
                ", ".join(_link(e) for e in g.eids[:8]) + (" …" if g.count > 8 else ""),
            ]
            for g in brief.not_applicable
        ]
        top = [g for g in brief.not_applicable if g.in_case_context][:5] or brief.not_applicable[:5]
        lead = "; ".join(f"{g.profile} ({g.count})" for g in top)
        if brief.status.value == "context_required":
            # Nothing has been judged yet, so these records are pending, not rejected.
            heading = f"Records waiting for the tumor type · {total} records"
            intro = (
                "These records mention the case's genes. Whether any applies depends on the tumor "
                f"type, so none is shown as evidence yet. Largest groups: {lead}."
            )
            columns = ["Status", "Profile", "Records", "Same disease context", "EIDs"]
        else:
            heading = f"Evidence that does not apply · {total} records"
            intro = f"Largest groups: {lead}. Every record and its reason is in the JSON."
            columns = [
                "Why it does not apply",
                "Profile",
                "Records",
                "Same disease context",
                "EIDs",
            ]
        parts.append(
            f"<section><h2>{E(heading)}</h2>"
            f'<p class="note">{E(intro)}</p>'
            f"<details><summary>Show all {len(brief.not_applicable)} groups</summary>"
            + table(columns, digest)
            + "</details></section>"
        )
    files = ", ".join(f"{E(n)} {E(h[:12])}…" for n, h in brief.provenance.evidence_sha256.items())
    parts.append(
        f'<section><h2>Provenance</h2><p class="note">Case {E(brief.case_id)} · system {E(brief.system)} · '
        f"snapshot {E(brief.provenance.snapshot)} · {files}</p></section>"
    )
    parts.append(f'<p class="disclaimer">{E(DISCLAIMER)}</p>')
    return PAGE.replace("{{TITLE}}", E(f"Brief {brief.case_id}")).replace(
        "{{BODY}}", "\n".join(parts)
    )
