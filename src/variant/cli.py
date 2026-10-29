"""Command line for Variant.

variant validate [ROOT] [--snapshot DATE]   check case and label files (layers 1–5)
variant snapshot pull DATE                  download a CIViC monthly release
variant snapshot build DATE                 build the in-scope evidence table
variant eda DATE                            write the EDA report
variant normalize GENE TEXT --snapshot DATE  normalize one alteration
variant match CASE.yaml --snapshot DATE      classify every candidate record for a case
variant match-check [ROOT] --snapshot DATE   compare matcher output with every label
variant brief CASE.yaml --snapshot DATE      write the evidence brief (JSON + HTML)
variant evaluate --set dev --snapshot DATE   score a system on a case set; exits 1 on a regression
variant failures --snapshot DATE             check the held-out failure review and write its report
variant workbench --snapshot DATE            start the local review workbench on 127.0.0.1:8000
variant review-sheet --set dev               write the forbidden-claims checklist
variant agent smoke --model ID --snapshot DATE         check one model on one case (paid)
variant agent run CASE.yaml --model ID --snapshot DATE run one case and write its trace (paid)
variant compare --snapshot DATE                        compare every scored system
Agent commands need OPENROUTER_API_KEY: run them as `uv run --env-file .env variant ...`.
"""

import argparse
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from variant.loader import validate_dir

SNAPSHOTS = Path("data/snapshots")
REFERENCE = Path("data/reference")
PILOT = Path("data/pilot")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="variant", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)

    validate = commands.add_parser("validate", help="check case and label files")
    validate.add_argument(
        "root",
        nargs="?",
        type=Path,
        default=PILOT,
        help="folder containing cases/ and labels/ (default: data/pilot)",
    )
    validate.add_argument(
        "--snapshot", type=_release_date, help="also run layer 5 against this snapshot"
    )

    snapshot = commands.add_parser("snapshot", help="pull or build a CIViC snapshot")
    snapshot_commands = snapshot.add_subparsers(dest="action", required=True)
    for action in ("pull", "build"):
        sub = snapshot_commands.add_parser(action)
        sub.add_argument("release", type=_release_date, help="release date, e.g. 2026-10-01")

    eda = commands.add_parser("eda", help="write the EDA report for a snapshot")
    eda.add_argument("release", type=_release_date)
    eda.add_argument("--out", type=Path, help="default: reports/eda-<date>.html")

    normalize = commands.add_parser("normalize", help="normalize one alteration")
    normalize.add_argument("gene")
    normalize.add_argument("text")
    normalize.add_argument("--snapshot", type=_release_date, required=True)

    match = commands.add_parser("match", help="classify every candidate record for one case")
    match.add_argument("case", type=Path)
    match.add_argument("--snapshot", type=_release_date, required=True)
    match.add_argument(
        "--all", action="store_true", help="also list near matches and other cancers"
    )

    check = commands.add_parser("match-check", help="compare matcher output with the labels")
    check.add_argument("root", nargs="?", type=Path, default=PILOT)
    check.add_argument("--snapshot", type=_release_date, required=True)

    brief = commands.add_parser("brief", help="write the evidence brief for one case")
    brief.add_argument("case", type=Path)
    brief.add_argument("--snapshot", type=_release_date, required=True)
    brief.add_argument(
        "--out", type=Path, default=Path("briefs"), help="default: briefs/<snapshot>/"
    )

    evaluate = commands.add_parser("evaluate", help="score a system on a case set")
    evaluate.add_argument("--system", default="template")
    evaluate.add_argument("--set", dest="case_set", default="dev")
    evaluate.add_argument("--snapshot", type=_release_date, required=True)
    evaluate.add_argument(
        "--runs", type=int, default=3, help="runs per case for agents (default 3)"
    )

    agent = commands.add_parser("agent", help="run the bounded agent (needs an OpenRouter key)")
    agent_commands = agent.add_subparsers(dest="action", required=True)
    smoke = agent_commands.add_parser(
        "smoke", help="one model, one case: tool calls and a valid answer"
    )
    smoke.add_argument("--model", required=True)
    smoke.add_argument("--case", type=Path, default=PILOT / "cases" / "P02-kras-g12d.yaml")
    smoke.add_argument("--snapshot", type=_release_date, required=True)
    one = agent_commands.add_parser("run", help="run one case and write its trace")
    one.add_argument("case", type=Path)
    one.add_argument("--model", required=True)
    one.add_argument("--snapshot", type=_release_date, required=True)

    compare = commands.add_parser("compare", help="compare every scored system")
    compare.add_argument("--snapshot", type=_release_date, required=True)

    failures = commands.add_parser(
        "failures", help="check the held-out failure review and write its report"
    )
    failures.add_argument("--set", dest="case_set", default="heldout")
    failures.add_argument("--snapshot", type=_release_date, required=True)

    bench = commands.add_parser("workbench", help="start the local review workbench")
    bench.add_argument("--snapshot", type=_release_date, required=True)
    bench.add_argument("--db", type=Path, default=RUNS / "workbench.sqlite")
    bench.add_argument("--port", type=int, default=8000)

    sheet = commands.add_parser("review-sheet", help="write the forbidden-claims checklist")
    sheet.add_argument("--system", default="template")
    sheet.add_argument("--set", dest="case_set", default="dev")

    args = parser.parse_args(argv)
    if args.command == "brief":
        return _brief(args.case, args.snapshot, args.out)
    if args.command == "evaluate":
        return _evaluate(args.system, args.case_set, args.snapshot, args.runs)
    if args.command == "agent":
        return _agent(args.action, args.case, args.model, args.snapshot)
    if args.command == "compare":
        return _compare(args.snapshot)
    if args.command == "workbench":
        return _workbench(args.snapshot, args.db, args.port)
    if args.command == "failures":
        return _failures(args.case_set, args.snapshot)
    if args.command == "review-sheet":
        return _review_sheet(args.system, args.case_set)
    if args.command == "normalize":
        return _normalize(args.gene, args.text, args.snapshot)
    if args.command == "match":
        return _match(args.case, args.snapshot, args.all)
    if args.command == "match-check":
        return _match_check(args.root, args.snapshot)
    if args.command == "validate":
        return _validate(args.root, args.snapshot)
    if args.command == "snapshot":
        return _pull(args.release) if args.action == "pull" else _build(args.release)
    return _eda(args.release, args.out)


def _release_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"expected a date like 2026-10-01, got {value!r}"
        ) from None


def _snapshot_dir(release: date) -> Path:
    return SNAPSHOTS / release.isoformat()


def _validate(root: Path, release: date | None) -> int:
    snapshot = _snapshot_dir(release) if release else None
    if snapshot and not (snapshot / "evidence.jsonl").exists():
        print(f"{snapshot}: not built; run `variant snapshot build {release}` first")
        return 1
    report = validate_dir(root, snapshot)
    for problem in report.problems:
        print(problem)
    roles = Counter(label.role.value for label in report.labels.values())
    summary = ", ".join(f"{role} {n}" for role, n in sorted(roles.items()))
    layers = "1–5" if snapshot else "1–4"
    print(
        f"{len(report.cases)} cases, {len(report.labels)} labels"
        + (f" ({summary})" if summary else "")
        + f", layers {layers}, {len(report.problems)} problem{_plural(len(report.problems))}"
    )
    return 0 if report.ok else 1


def _plural(n: int) -> str:
    return "" if n == 1 else "s"


def _matcher(release: date):
    from variant.match.matcher import Matcher

    return Matcher.load(_snapshot_dir(release), REFERENCE)


def _normalize(gene: str, text: str, release: date) -> int:
    from variant.normalize.case import Stop, normalize_alteration

    m = _matcher(release)
    result = normalize_alteration(gene, text, m.catalog, m.proteins)
    if isinstance(result, Stop):
        print(f"{result.status}: {result.message}")
        return 1
    vid = result.allele.variant_id
    print(f"{result.canonical} (CIViC variant {vid if vid else 'none'})")
    for name in result.containing:
        print(f"  contained in: {name}")
    return 0


def _match(path: Path, release: date, show_all: bool) -> int:
    from variant.loader import load_case

    case, problems = load_case(path)
    if case is None:
        for problem in problems:
            print(problem)
        return 1
    result = _matcher(release).match(case)
    print(f"{case.id}: {result.status}" + (f" ({result.message})" if result.message else ""))
    if result.predictive:
        print(f"  predictive: {result.predictive} · prognostic: {result.prognostic}")
    hidden = {"near_match", "wrong_context"}
    by_outcome = Counter(str(r.outcome) for r in result.records)
    for outcome, n in sorted(by_outcome.items()):
        print(f"\n{outcome} ({n})")
        if outcome in hidden and not show_all:
            print("  (use --all to list)")
            continue
        for r in result.records:
            if str(r.outcome) == outcome:
                notes = f" [{'; '.join(r.notes)}]" if r.notes else ""
                print(f"  EID {r.eid:<6} {r.profile} · {r.disease} · {r.reason}{notes}")
    for c in result.conflicts:
        print(f"\nconflict ({c.kind}): {c.therapy}: EIDs {c.eids}")
    for f in result.flags:
        print(f"flag: {f.flag}" + (f" ({f.detail})" if f.detail else ""))
    return 0


def _match_check(root: Path, release: date) -> int:
    from variant.match.matcher import compare

    report = validate_dir(root)
    if not report.ok:
        for problem in report.problems:
            print(problem)
        return 1
    matcher, failures = _matcher(release), 0
    for case_id in sorted(report.cases):
        problems = compare(matcher.match(report.cases[case_id]), report.labels[case_id])
        print(f"{case_id}: {'conforms' if not problems else f'{len(problems)} difference(s)'}")
        for problem in problems:
            print(f"  {problem}")
        failures += bool(problems)
    print(f"{len(report.cases) - failures} of {len(report.cases)} cases conform to their labels")
    return 0 if failures == 0 else 1


CASE_SETS = Path("data/case_sets.yaml")
REVIEWS = Path("data/reviews")


def _brief(path: Path, release: date, out: Path) -> int:
    from variant.brief.build import build_brief
    from variant.brief.render import render_brief
    from variant.loader import load_case
    from variant.snapshot.download import read_manifest

    case, problems = load_case(path)
    if case is None:
        for problem in problems:
            print(problem)
        return 1
    matcher = _matcher(release)
    brief = build_brief(
        case, matcher.match(case), matcher.evidence, read_manifest(_snapshot_dir(release))
    )
    folder = out / release.isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{case.id}.json").write_text(
        brief.model_dump_json(indent=1) + "\n", encoding="utf-8"
    )
    (folder / f"{case.id}.html").write_text(render_brief(brief), encoding="utf-8")
    print(f"{brief.status.value}: {brief.title}")
    print(f"wrote {folder / case.id}.json and .html")
    return 0


RUNS = Path("runs")


def _safe(system: str) -> str:
    return system.replace(":", "-").replace("/", "__")


def _llm_client():
    from variant.agent.client import CachedClient, Ledger, OpenRouterClient

    return CachedClient(OpenRouterClient(), RUNS / "cache", Ledger.load(RUNS / "ledger.json"))


def _evaluate(system: str, case_set: str, release: date, runs: int = 3) -> int:
    from variant.brief.render import render_brief
    from variant.evaluate.report import render_report
    from variant.evaluate.runner import gate, run

    reviews = REVIEWS / f"{_safe(system)}-{case_set}.yaml"
    client, traces = None, None
    if system.startswith("agent:"):
        from variant.agent.client import MissingKey

        try:
            client = _llm_client()
        except MissingKey as exc:
            print(exc)
            return 1
        from variant.agent.loop import AGENT_VERSION

        traces = RUNS / "traces" / _safe(f"{system}@{AGENT_VERSION}")
    from variant.evaluate.freeze import FreezeError

    try:
        card, briefs = run(
            system,
            case_set,
            _snapshot_dir(release),
            REFERENCE,
            CASE_SETS,
            reviews,
            runs=runs,
            client=client,
            traces=traces,
        )
    except FreezeError as exc:
        print(f"refusing a held-out run: {exc}")
        return 1
    stem = f"eval-{_safe(card.system)}-{case_set}-{release.isoformat()}"
    Path("reports").mkdir(exist_ok=True)
    (Path("reports") / f"{stem}.json").write_text(
        card.model_dump_json(indent=1) + "\n", encoding="utf-8"
    )
    (Path("reports") / f"{stem}.html").write_text(render_report(card), encoding="utf-8")
    folder = Path("briefs") / release.isoformat()
    if system != "template" or case_set != "dev":
        folder = folder / _safe(card.system) / case_set
    folder.mkdir(parents=True, exist_ok=True)
    for case_id, brief in briefs.items():
        (folder / f"{case_id}.json").write_text(
            brief.model_dump_json(indent=1) + "\n", encoding="utf-8"
        )
        (folder / f"{case_id}.html").write_text(render_brief(brief), encoding="utf-8")
    for name, t in card.totals.items():
        print(f"{name:<28} {t.hits:>4} / {t.total:<4}")
    print(f"wrote reports/{stem}.html and {len(briefs)} briefs in {folder}")
    if system.startswith("agent:"):
        print(
            f"cost ${card.cost_usd:.4f} · "
            f"valid {sum(c.valid for c in card.cases)}/{len(card.cases)} runs"
        )
        return 0
    # The regression gate guards the template on the pilot set; on the messy and adversarial sets
    # the template is expected to fall short (that is what the agent is measured against).
    if case_set == "dev" and (problems := gate(card)):
        print("regression gate failed: " + "; ".join(problems))
        return 1
    return 0


def _agent(action: str, case_path: Path, model: str, release: date) -> int:
    from variant.agent.client import MissingKey
    from variant.agent.loop import run_agent, write_trace
    from variant.evaluate.compare import render_trace
    from variant.loader import load_case
    from variant.snapshot.download import read_manifest

    case, problems = load_case(case_path)
    if case is None:
        for problem in problems:
            print(problem)
        return 1
    try:
        client = _llm_client()
    except MissingKey as exc:
        print(exc)
        return 1
    matcher = _matcher(release)
    outcome = run_agent(case, model, client, matcher, read_manifest(_snapshot_dir(release)))
    from variant.agent.loop import AGENT_VERSION

    trace = write_trace(outcome, RUNS / "traces" / _safe(f"agent:{model}@{AGENT_VERSION}") / action)
    trace.with_suffix(".html").write_text(render_trace(trace), encoding="utf-8")
    print(
        f"{case.id} · {model}: {'valid' if outcome.valid else 'FAILED: ' + (outcome.error or '')}"
    )
    print(
        f"  tool calls {outcome.tool_calls} · "
        f"tokens {outcome.prompt_tokens}+{outcome.completion_tokens}"
        f" · ${outcome.cost_usd:.4f} · {outcome.latency_ms:.0f} ms"
    )
    if outcome.valid and action == "smoke":
        from variant.evaluate.metrics import score_brief
        from variant.loader import load_label

        label, _ = load_label(case_path.parent.parent / "labels" / case_path.name)
        if label is not None:
            scores = score_brief(outcome.brief, label, matcher.evidence)
            for name, s in scores.items():
                print(f"  {name:<28} {s.hits:>4} / {s.total}")
    print(f"  trace: {trace} (+ .html)")
    return 0 if outcome.valid else 1


def _compare(release: date) -> int:
    from variant.evaluate.compare import load_cards, render_compare

    cards = load_cards(Path("reports"), release.isoformat())
    if not cards:
        print("no scorecards found; run `variant evaluate` first")
        return 1
    out = Path("reports") / f"compare-{release.isoformat()}.html"
    out.write_text(render_compare(cards, release.isoformat()), encoding="utf-8")
    for trace in (RUNS / "traces").rglob("*.jsonl"):
        from variant.evaluate.compare import render_trace

        trace.with_suffix(".html").write_text(render_trace(trace), encoding="utf-8")
    print(f"wrote {out} ({len(cards)} scorecards)")
    return 0


def _workbench(release: date, db: Path, port: int) -> int:
    try:
        import uvicorn

        from variant.workbench.app import create_app
    except ImportError:
        print("the workbench needs its extra: uv run --extra workbench variant workbench ...")
        return 1
    from variant.agent.client import MissingKey

    try:
        _llm_client()
        client_factory = _llm_client
    except MissingKey:
        print("no OpenRouter key: the agent is off; run with --env-file .env to enable it")
        client_factory = None
    db.parent.mkdir(parents=True, exist_ok=True)
    import os

    token = os.environ.get("VARIANT_ACCESS_TOKEN") or None
    if token:
        print("access token set: the workbench asks for it before any /api request")
    app = create_app(db, _snapshot_dir(release), REFERENCE, client_factory, access_token=token)
    print(f"Variant workbench on http://127.0.0.1:{port} (local only; Ctrl+C to stop)", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
    return 0


def _failures(case_set: str, release: date) -> int:
    from variant.evaluate.compare import load_cards
    from variant.evaluate.failures import (
        ReviewError,
        blank_review,
        check_review,
        load_review,
        render_failures,
    )
    from variant.evaluate.runner import combine, load_case_sets

    split = load_case_sets(CASE_SETS)[case_set]["split"]
    cards = load_cards(Path("reports"), release.isoformat())
    held_out = [c for (_, s), c in sorted(cards.items()) if s == case_set]
    if not held_out:
        print(f"no scorecards for {case_set}; run `variant evaluate --set {case_set}` first")
        return 1
    path = REVIEWS / f"failures-{case_set}.yaml"
    if not path.exists():
        run = held_out[0].code_version or split
        import yaml

        path.write_text(yaml.safe_dump(blank_review(held_out, run), sort_keys=False))
        print(f"wrote {path}: give every failing run a cause, then run this again")
        return 1
    review = load_review(path)
    try:
        check_review(review, held_out)
    except ReviewError as exc:
        print(f"{path}: {exc}")
        return 1
    dev_sets = {
        n for n, spec in load_case_sets(CASE_SETS).items() if spec["split"] == "development"
    }
    development = {}
    for card in held_out:
        same = [c for (system, s), c in cards.items() if system == card.system and s in dev_sets]
        if same:
            development[card.system] = combine(same)
    out = Path("reports") / f"failures-{case_set}.html"
    out.write_text(render_failures(review, held_out, development), encoding="utf-8")
    print(f"{len(review.failures)} entries, every failing run has one cause; wrote {out}")
    return 0


def _review_sheet(system: str, case_set: str) -> int:
    import yaml

    from variant.evaluate.runner import review_sheet

    path = REVIEWS / f"{system}-{case_set}.yaml"
    if path.exists():
        print(f"{path} already exists; edit it rather than regenerating it")
        return 1
    REVIEWS.mkdir(parents=True, exist_ok=True)
    path.write_text(
        yaml.safe_dump(review_sheet(case_set, CASE_SETS), sort_keys=False, width=100),
        encoding="utf-8",
    )
    print(f"wrote {path}")
    return 0


def _pull(release: date) -> int:
    from variant.snapshot.download import pull

    target = _snapshot_dir(release)
    try:
        manifest = pull(target, release)
    except FileExistsError as exc:
        print(exc)
        return 1
    for name, meta in sorted(manifest["files"].items()):
        print(f"{name}: {meta['rows']:,} rows, sha256 {meta['sha256'][:12]}…")
    print(f"pulled {manifest['release']} into {target}")
    return 0


def _build(release: date) -> int:
    from variant.snapshot.build import BuildError, build, write

    target = _snapshot_dir(release)
    try:
        counts = write(target, build(target, REFERENCE))
    except BuildError as exc:
        for problem in exc.problems:
            print(problem)
        print(exc)
        return 1
    print(
        f"{counts['in_scope']:,} in-scope records of {counts['total_records']:,}; "
        f"dropped {counts['dropped']}; by context {counts['in_scope_by_context']}"
    )
    return 0


def _eda(release: date, out: Path | None) -> int:
    from variant.eda import write_report

    out = out or Path("reports") / f"eda-{release.isoformat()}.html"
    write_report(_snapshot_dir(release), REFERENCE, PILOT, out)
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
