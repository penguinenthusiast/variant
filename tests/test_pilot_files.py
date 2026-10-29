"""The real pilot files pass every validation layer."""

from conftest import PILOT

from variant.cli import main
from variant.labels import Role
from variant.loader import validate_dir


def test_pilot_files_have_no_problems():
    report = validate_dir(PILOT)
    assert report.problems == []


def test_every_case_has_exactly_one_label():
    report = validate_dir(PILOT)
    assert len(report.cases) == 5
    assert report.cases.keys() == report.labels.keys()


def test_lineup_covers_each_role_once():
    report = validate_dir(PILOT)
    pilot_roles = [
        Role.SUPPORTED,
        Role.NEAR_MATCH,
        Role.MISSING_CONTEXT,
        Role.CONFLICTING,
        Role.NO_EVIDENCE,
    ]
    assert sorted(label.role for label in report.labels.values()) == sorted(pilot_roles)


def test_cli_exits_zero_on_pilot(capsys):
    assert main(["validate", str(PILOT)]) == 0
    assert "5 cases, 5 labels" in capsys.readouterr().out
