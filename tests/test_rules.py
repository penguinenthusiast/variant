"""Broken files fail, and the error names the file and the field.

Each test copies the pilot data, breaks one thing, and checks the validator reports exactly that.
A validator that accepted everything would pass test_pilot_files.py; these tests prove it doesn't.
"""

from pathlib import Path

from conftest import P01, P03

from variant.cli import main
from variant.loader import Problem, validate_dir


def problems_for(root: Path, path: Path) -> list[Problem]:
    return [p for p in validate_dir(root).problems if p.path == path]


def only_problem(root: Path, path: Path) -> Problem:
    problems = validate_dir(root).problems
    assert len(problems) == 1, [str(p) for p in problems]
    assert problems[0].path == path
    return problems[0]


# Layer 1: readable YAML


def test_unreadable_yaml_reports_the_line(pilot_copy):
    path = pilot_copy / "labels" / f"{P01}.yaml"
    path.write_text("case_id: P01\nexpected: [unclosed\n")
    problem = only_problem(pilot_copy, path)
    assert problem.location.startswith("line ")
    assert "not valid YAML" in problem.message


def test_top_level_list_is_rejected(pilot_copy):
    path = pilot_copy / "cases" / f"{P01}.yaml"
    path.write_text("- just\n- a list\n")
    assert "mapping" in only_problem(pilot_copy, path).message


# Layer 2: structure


def test_unknown_field_is_rejected(pilot_copy, edit):
    path = edit("cases", P01, lambda d: d["context"].update(cancr="typo"))
    problem = only_problem(pilot_copy, path)
    assert problem.location == "context.cancr"


def test_missing_required_key_is_an_error_not_a_null(pilot_copy, edit):
    path = edit("cases", P01, lambda d: d["context"].pop("cancer"))
    problem = only_problem(pilot_copy, path)
    assert problem.location == "context.cancer"
    assert "required" in problem.message.lower()


def test_match_class_outside_vocabulary(pilot_copy, edit):
    path = edit("labels", P01, lambda d: d["must_include"][3].update(match_class="broader"))
    problem = only_problem(pilot_copy, path)
    assert problem.location == "must_include[3].match_class"
    assert "exact" in problem.message and "broader_alteration" in problem.message


def test_lowercase_gene_symbol_is_rejected(pilot_copy, edit):
    path = edit("cases", P01, lambda d: d["alterations"][0].update(gene="egfr"))
    assert only_problem(pilot_copy, path).location == "alterations[0].gene"


def test_case_needs_an_alteration(pilot_copy, edit):
    path = edit("cases", P01, lambda d: d.update(alterations=[]))
    assert only_problem(pilot_copy, path).location == "alterations"


def test_empty_why_is_rejected(pilot_copy, edit):
    path = edit("labels", P01, lambda d: d["must_exclude_from_main"][0].update(why="   "))
    assert only_problem(pilot_copy, path).location == "must_exclude_from_main[0].why"


# Layer 3: rules within a file


def test_headlines_must_be_null_without_a_brief(pilot_copy, edit):
    path = edit("labels", P03, lambda d: d["expected"].update(predictive="exact_evidence"))
    problem = only_problem(pilot_copy, path)
    assert problem.location == "expected"
    assert "predictive must be null" in problem.message


def test_brief_needs_both_headlines(pilot_copy, edit):
    path = edit("labels", P01, lambda d: d["expected"].update(prognostic=None))
    assert "prognostic needs a headline" in only_problem(pilot_copy, path).message


def test_eid_cannot_be_both_included_and_excluded(pilot_copy, edit):
    def change(d):
        d["must_exclude_from_main"][0]["eid"] = d["must_include"][0]["eid"]

    path = edit("labels", P01, change)
    message = only_problem(pilot_copy, path).message
    assert "in both must_include and must_exclude_from_main" in message


def test_duplicate_eid_within_a_list(pilot_copy, edit):
    path = edit("labels", P01, lambda d: d["must_include"].append(dict(d["must_include"][0])))
    assert "more than once" in only_problem(pilot_copy, path).message


def test_conflict_eid_cannot_be_excluded(pilot_copy, edit):
    def change(d):
        d["required_conflicts"][0]["eids"][0] = d["must_exclude_from_main"][0]["eid"]

    path = edit("labels", P01, change)
    assert "could never be shown" in only_problem(pilot_copy, path).message


def test_missing_context_role_requires_context_required_status(pilot_copy, edit):
    path = edit("labels", P01, lambda d: d.update(role="missing_context"))
    assert "disagree" in only_problem(pilot_copy, path).message


def test_out_of_scope_role_requires_a_scope_stop(pilot_copy, edit):
    path = edit("labels", P01, lambda d: d.update(role="out_of_scope"))
    assert "out_of_scope" in only_problem(pilot_copy, path).message


def test_context_required_needs_the_missing_context_flag(pilot_copy, edit):
    path = edit("labels", P03, lambda d: d.update(required_flags=[]))
    assert "needs missing_context" in only_problem(pilot_copy, path).message


def test_reviewed_label_names_its_reviewer(pilot_copy, edit):
    path = edit("labels", P01, lambda d: d["review"].update(status="reviewed"))
    problem = only_problem(pilot_copy, path)
    assert problem.location == "review"
    assert "reviewed_by" in problem.message


def test_case_text_cannot_leak_the_answer_key(pilot_copy, edit):
    path = edit("cases", P01, lambda d: d.update(question="What does EID 11599 say?"))
    assert "must not reveal the answer key" in only_problem(pilot_copy, path).message


# Layer 4: rules across files


def test_id_must_match_filename(pilot_copy, edit):
    path = edit("cases", P01, lambda d: d.update(id="P01-something-else"))
    problem = only_problem(pilot_copy, path)
    assert problem.location == "id"
    assert "must match the filename" in problem.message


def test_case_without_label(pilot_copy):
    (pilot_copy / "labels" / f"{P01}.yaml").unlink()
    problem = only_problem(pilot_copy, pilot_copy / "cases" / f"{P01}.yaml")
    assert problem.message == "no matching file in labels/"


def test_label_without_case(pilot_copy):
    (pilot_copy / "cases" / f"{P01}.yaml").unlink()
    problem = only_problem(pilot_copy, pilot_copy / "labels" / f"{P01}.yaml")
    assert problem.message == "no matching file in cases/"


def test_broken_file_is_not_also_reported_as_unpaired(pilot_copy):
    path = pilot_copy / "labels" / f"{P01}.yaml"
    path.write_text("not: [valid\n")
    assert len(validate_dir(pilot_copy).problems) == 1


# Reporting


def test_every_problem_is_reported_not_just_the_first(pilot_copy, edit):
    edit("cases", P01, lambda d: d["context"].update(cancr="typo"))
    edit("labels", P03, lambda d: d["expected"].update(predictive="exact_evidence"))
    assert len(validate_dir(pilot_copy).problems) == 2


def test_cli_exits_one_and_prints_file_and_field(pilot_copy, edit, capsys):
    edit("labels", P01, lambda d: d["must_include"][3].update(match_class="broader"))
    assert main(["validate", str(pilot_copy)]) == 1
    out = capsys.readouterr().out
    assert f"{P01}.yaml: must_include[3].match_class:" in out
    assert out.strip().endswith("1 problem")
