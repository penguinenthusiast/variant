"""Command line for Variant.

variant validate [ROOT] [--snapshot DATE]   check case and label files (layers 1–5)
variant snapshot pull DATE                  download a CIViC monthly release
variant snapshot build DATE                 build the in-scope evidence table
variant eda DATE                            write the EDA report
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

    args = parser.parse_args(argv)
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
