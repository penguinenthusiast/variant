"""Render the held-out cases and labels as one page for the user's review (Plan 06, step 5).

Reads only the case, label and tag files plus the snapshot records the labels cite. Nothing is
matched or scored: the held-out set stays unseen by the system until it is approved.

    uv run python scripts/heldout_review_sheet.py > reports/heldout-review.html
    uv run python scripts/heldout_review_sheet.py data/heldout2 v2.0-frozen \
        > reports/heldout2-review.html
"""

import json
import sys
from collections import Counter
from pathlib import Path

import yaml

from variant.htmlkit import PAGE, E, table

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/heldout")
TAG = sys.argv[2] if len(sys.argv) > 2 else "v1.0-frozen"
PLAN = "Plan 06, D2" if TAG == "v1.0-frozen" else "Plan 08, labeling protocol §6"
SNAPSHOT = Path("data/snapshots/2026-10-01/evidence.jsonl")


def load(folder: Path) -> dict[str, dict]:
    return {p.stem: yaml.safe_load(p.read_text()) for p in sorted(folder.glob("*.yaml"))}


def record(evidence: dict, eid: int) -> str:
    r = evidence.get(eid)
    if r is None:
        return f"<b>EID {eid}</b> · not in snapshot"
    therapies = " + ".join(r["therapies"]) or "—"
    return (
        f"<b>EID {eid}</b> · {E(r['profile_name'])} · {E(r['disease'])} · "
        f"{r['evidence_type'].lower()} {r['significance'].lower()}"
        f"{'' if r['direction'] == 'SUPPORTS' else ' (does not support)'} · "
        f"level {r['level']} · {E(therapies)}"
    )


def items(rows: list[dict], key: str, evidence: dict) -> str:
    if not rows:
        return '<span class="muted">none</span>'
    return (
        "<ul>"
        + "".join(
            f"<li><code>{E(str(x[key]))}</code> {record(evidence, x['eid'])}"
            f'<br><span class="muted">{E(x["why"])}</span></li>'
            for x in rows
        )
        + "</ul>"
    )


def case_block(cid: str, case: dict, label: dict, tags: list[str], repair, evidence: dict) -> str:
    ctx = case["context"]
    alts = ", ".join(f"{a['gene']} <code>{E(a['reported'])}</code>" for a in case["alterations"])
    negs = ", ".join(f"{a['gene']} {E(a['reported'])}" for a in case.get("negative_findings") or [])
    prior = ", ".join(f"{p['therapy']} ({p['outcome']})" for p in ctx["prior_therapies"])
    exp = label["expected"]
    conflicts = "".join(
        f"<li>{c['kind']} · EIDs {', '.join(map(str, c['eids']))} · {E(c['about'])}</li>"
        for c in label["required_conflicts"]
    )
    flags = ", ".join(
        f"{f['flag']}{' (' + E(str(f['detail'])) + ')' if f.get('detail') else ''}"
        for f in label["required_flags"]
    )
    chips = "".join(f'<span class="chip">{t}</span> ' for t in tags)
    repair_line = (
        f"<p><b>Correct reading:</b> {E(repair if isinstance(repair, str) else ', '.join(repair))}"
        "</p>"
        if repair is not None
        else ""
    )
    return f"""<section id="{cid}">
<p class="eyebrow">{label["role"].replace("_", " ")} · {cid}</p>
<h2>{E(case["question"].strip())}</h2>
<div>{chips}</div>
{
        table(
            ["Cancer", "Alterations", "Tested negative", "Prior therapy", "Stage · specimen"],
            [
                [
                    E(str(ctx["cancer"])),
                    alts,
                    negs or "—",
                    E(prior) or "—",
                    f"{E(str(ctx['stage']))} · {E(str(ctx['specimen']))}",
                ]
            ],
        )
    }
{repair_line}
<p><b>Expected:</b> status <code>{exp["status"]}</code> · predictive <code>{
        exp["predictive"]
    }</code>
 · prognostic <code>{exp["prognostic"]}</code>{" · flags: " + flags if flags else ""}</p>
<details open><summary>Must include ({len(label["must_include"])})</summary>
{items(label["must_include"], "match_class", evidence)}</details>
<details><summary>Must stay out of the main evidence ({
        len(label["must_exclude_from_main"])
    })</summary>
{items(label["must_exclude_from_main"], "reason", evidence)}</details>
{"<p><b>Conflicts</b></p><ul>" + conflicts + "</ul>" if conflicts else ""}
<p><b>Forbidden claims:</b> {E("; ".join(label["forbidden_claims"]))}</p>
<p class="note"><b>Rationale.</b> {E(label["rationale"].strip())}</p>
</section>"""


def main() -> None:
    evidence = {r["eid"]: r for r in map(json.loads, SNAPSHOT.read_text().splitlines())}
    cases, labels = load(ROOT / "cases"), load(ROOT / "labels")
    tags = (yaml.safe_load((ROOT / "tags.yaml").read_text()) or {}).get("tags") or {}
    repairs = (yaml.safe_load((ROOT / "repairs.yaml").read_text()) or {}).get("expected") or {}
    roles = Counter(lbl["role"] for lbl in labels.values())
    tag_counts = Counter(t for ts in tags.values() for t in ts)
    genes = Counter(g for c in cases.values() for g in {a["gene"] for a in c["alterations"]})
    tiles = "".join(
        f'<div class="tile"><b>{n}</b><span>{E(k.replace("_", " "))}</span></div>'
        for k, n in [("cases", len(cases)), *sorted(roles.items()), *sorted(tag_counts.items())]
    )
    index = table(
        ["Case", "Role", "Tags", "Alterations", "Cancer", "Expected"],
        [
            [
                f'<a href="#{cid}">{cid}</a>',
                labels[cid]["role"].replace("_", " "),
                ", ".join(tags.get(cid, [])),
                ", ".join(f"{a['gene']} {E(a['reported'])}" for a in cases[cid]["alterations"]),
                E(str(cases[cid]["context"]["cancer"])),
                labels[cid]["expected"]["status"]
                + (
                    f" · {labels[cid]['expected']['predictive']}"
                    if labels[cid]["expected"]["predictive"]
                    else ""
                ),
            ]
            for cid in sorted(cases)
        ],
    )
    notes_path = ROOT / "kit/labeling-notes.md"
    notes = E(notes_path.read_text()) if notes_path.exists() else "No notes."
    body = f"""<header class="top"><p class="eyebrow">Variant · held-out benchmark · for review</p>
<h1>30 held-out cases, before any system sees them</h1>
<p class="lede">Written by the independent labeler from the labeling kit ({PLAN}), after the
code was frozen at <code>{TAG}</code>. Nothing below has been matched or scored. Approve the
set, or name the cases to send back to the labeler.</p></header>
<section><h2>The set</h2><div class="tiles">{tiles}</div>
<p class="note">Cases per gene: {", ".join(f"{g} {n}" for g, n in sorted(genes.items()))}.</p>
{index}</section>
{
        "".join(
            case_block(cid, cases[cid], labels[cid], tags.get(cid, []), repairs.get(cid), evidence)
            for cid in sorted(cases)
        )
    }
<section><h2>Labeler's notes and doubts</h2><pre style="white-space:pre-wrap">{notes}</pre>
</section>"""
    sys.stdout.write(PAGE.replace("{{TITLE}}", "Held-out review").replace("{{BODY}}", body))


if __name__ == "__main__":
    main()
