"""Data for the home page: the sorting scene from a real brief, and the held-out results (D7).

The scene replays the pilot KRAS G12D case, built fresh from the snapshot at startup, so every
count, chip and comparison on the home page is the matcher's own output.
"""

import json
from pathlib import Path

from variant.brief.build import build_brief
from variant.loader import load_case
from variant.match.matcher import Matcher
from variant.workbench.explain import AMINO, build_map
from variant.workbench.views import Home, Results, Scene, SceneChip, _window

SCENE_CASE = Path("data/pilot/cases/P02-kras-g12d.yaml")


def _headline(levels: list[str]) -> str:
    """The scene card's verdict, from the exact records' evidence levels (F-3). A and B are strong."""
    if not levels:
        return "No exact evidence was found."
    best = levels[0]
    strength = "strong" if best in ("A", "B") else "weak"
    return f"Exact evidence exists, and it is {strength}."


def build_scene(repo: Path, matcher: Matcher, manifest: dict) -> Scene | None:
    case, _ = load_case(repo / SCENE_CASE)
    if case is None:
        return None
    brief = build_brief(case, matcher.match(case), matcher.evidence, manifest)
    mp = build_map(brief, matcher.evidence)
    alt = brief.summary.alterations[0]
    gene, change = alt.canonical.split(" ", 1)
    ref, pos, new = change[0], int(change[1:-1]), change[-1]
    lanes = {lane.key: lane for lane in mp.lanes}
    spot_chip = next(
        (c for c in lanes["set_aside"].chips if c.key.startswith("group:") and "near" not in c.key),
        None,
    )
    spot_ex = mp.explanations[spot_chip.key] if spot_chip else None
    spot_eid = int(spot_ex.col_b.split()[1].rstrip(",")) if spot_ex else None
    conflict = brief.conflicts[0].eids if brief.conflicts else []
    ev = matcher.evidence
    exact = [c for c in lanes["exact"].chips if c.key.isdigit()]
    levels = sorted(ev[int(c.key)].level.value for c in exact)
    return Scene(
        headline=_headline(levels),
        typed=f"{gene} p.{AMINO[ref]}{pos}{AMINO[new]}",
        canonical=alt.canonical,
        window=_window(matcher, gene, pos, new, span=10),
        counts={lane.key: lane.count for lane in mp.lanes},
        exact=[SceneChip(eid=int(c.key), label=c.label) for c in exact],
        conflict=[SceneChip(eid=e, label=f"{e} · {ev[e].level.value}") for e in conflict],
        spotlight=SceneChip(
            eid=spot_eid,
            label=f"{spot_eid} · {ev[spot_eid].profile_name.split(' ', 1)[-1]} · {ev[spot_eid].level.value}",
        )
        if spot_eid
        else None,
        spotlight_explanation=mp.explanations[str(spot_eid)] if spot_eid else None,
        conflict_explanation=mp.explanations[str(conflict[0])] if conflict else None,
    )


def load_results(reports: Path, release: str) -> Results | None:
    def card(pattern: str) -> dict | None:
        paths = sorted(reports.glob(pattern))
        return json.loads(paths[0].read_text()) if paths else None

    agent = card(f"eval-agent-*@v2-heldout-{release}.json")
    template = card(f"eval-template-heldout-{release}.json")
    if not agent or not template:
        return None
    t = lambda c, m: (c["totals"][m]["hits"], c["totals"][m]["total"])  # noqa: E731
    traps = (
        t(agent, "trap_leaks")[0] + t(template, "trap_leaks")[0],
        t(agent, "trap_leaks")[1] + t(template, "trap_leaks")[1],
    )
    lat = sorted(c["latency_ms"] for c in agent["cases"])
    return Results(
        agent_status=t(agent, "status_accuracy"),
        template_status=t(template, "status_accuracy"),
        traps=traps,
        unsafe_repairs=t(agent, "unsafe_repairs"),
        cost_per_run=round(agent["cost_usd"] / len(agent["cases"]), 4),
        median_seconds=round(lat[len(lat) // 2] / 1000, 1),
    )


def build_home(repo: Path, matcher: Matcher, manifest: dict, release: str) -> Home:
    return Home(
        scene=build_scene(repo, matcher, manifest), results=load_results(repo / "reports", release)
    )
