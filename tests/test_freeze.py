"""The held-out freeze check (Plan 06, D3): held-out runs refuse code that differs from the tag."""

import subprocess
from pathlib import Path

import pytest

from variant.evaluate.freeze import FreezeError, check_frozen


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.email", "t@example.com")
    git(tmp_path, "config", "user.name", "t")
    (tmp_path / "src/variant").mkdir(parents=True)
    (tmp_path / "src/variant/rules.py").write_text("RULES = 1\n")
    (tmp_path / "data/heldout").mkdir(parents=True)
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "base")
    return tmp_path


def test_missing_tag_is_refused(repo):
    with pytest.raises(FreezeError, match="does not exist"):
        check_frozen(repo)


def test_matching_code_returns_tag_and_commit(repo):
    git(repo, "tag", "v1.0-frozen")
    assert check_frozen(repo).startswith("v1.0-frozen@")


def test_edited_scoring_code_is_refused(repo):
    git(repo, "tag", "v1.0-frozen")
    (repo / "src/variant/rules.py").write_text("RULES = 2\n")
    with pytest.raises(FreezeError, match="rules.py"):
        check_frozen(repo)


def test_new_untracked_scoring_file_is_refused(repo):
    git(repo, "tag", "v1.0-frozen")
    (repo / "src/variant/extra.py").write_text("")
    with pytest.raises(FreezeError, match="extra.py"):
        check_frozen(repo)


def test_held_out_data_and_workbench_may_change(repo):
    git(repo, "tag", "v1.0-frozen")
    (repo / "data/heldout/B01.yaml").write_text("x: 1\n")
    (repo / "src/variant/workbench").mkdir()
    (repo / "src/variant/workbench/app.py").write_text("")
    check_frozen(repo)
