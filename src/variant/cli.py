"""Command line: `variant validate [ROOT]` checks every case and label file under ROOT."""

import argparse
import sys
from collections import Counter
from pathlib import Path

from variant.loader import validate_dir


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="variant", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    validate = commands.add_parser("validate", help="check case and label files")
    validate.add_argument(
        "root",
        nargs="?",
        type=Path,
        default=Path("data/pilot"),
        help="folder containing cases/ and labels/ (default: data/pilot)",
    )
    args = parser.parse_args(argv)

    report = validate_dir(args.root)
    for problem in report.problems:
        print(problem)
    roles = Counter(label.role.value for label in report.labels.values())
    summary = ", ".join(f"{role} {n}" for role, n in sorted(roles.items()))
    print(
        f"{len(report.cases)} cases, {len(report.labels)} labels"
        + (f" ({summary})" if summary else "")
        + f", {len(report.problems)} problem{'s' if len(report.problems) != 1 else ''}"
    )
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
