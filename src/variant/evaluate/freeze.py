"""The freeze check for held-out runs (Plan 06, D3).

A held-out set is scored once, on exactly the code that existed before its labels were written. The
check compares the scoring code and reference data in the working tree with the frozen git tag.
The workbench and the failure review are left out: they are written after the freeze and never
change a score.
"""

import subprocess
from pathlib import Path

FROZEN_TAG = "v1.0-frozen"
FROZEN_PATHS = [
    "src/variant",
    "data/reference",
    "pyproject.toml",
    "uv.lock",
    ":(exclude)src/variant/workbench",
    ":(exclude)src/variant/evaluate/failures.py",
]


class FreezeError(RuntimeError):
    pass


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=False)


def check_frozen(repo: Path, tag: str = FROZEN_TAG) -> str:
    """Return '<tag>@<commit>' when the scoring code matches the tag; raise FreezeError if not."""
    found = _git(repo, "rev-parse", "--verify", "--quiet", f"refs/tags/{tag}^{{commit}}")
    if found.returncode != 0:
        raise FreezeError(f"tag {tag} does not exist; freeze the code before a held-out run")
    changed = _git(repo, "diff", "--name-only", tag, "--", *FROZEN_PATHS).stdout.split()
    untracked = _git(
        repo, "ls-files", "--others", "--exclude-standard", "--", *FROZEN_PATHS
    ).stdout.split()
    if changed or untracked:
        files = ", ".join(sorted(set(changed + untracked)))
        raise FreezeError(f"scoring code differs from {tag}: {files}")
    return f"{tag}@{found.stdout.strip()[:7]}"
