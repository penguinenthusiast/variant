"""The matcher: pilot conformance, every grid cell, every operator, and a check that can fail."""

import copy
from pathlib import Path

import pytest
import yaml
from conftest import PILOT

from variant.cli import main
from variant.labels import ExcludeReason, LabelFile, MatchClass
from variant.loader import validate_dir
from variant.match.classify import classify
from variant.match.matcher import Matcher, compare
from variant.match.relations import DiseaseRel, Rel, Relation, tree_relation
from variant.normalize.case import normalize_alteration
from variant.snapshot.records import Leaf, Op

ROOT = PILOT.parents[1]
SNAPSHOT = ROOT / "data" / "snapshots" / "2026-10-01"
REFERENCE = ROOT / "data" / "reference"
needs_snapshot = pytest.mark.skipif(
    not (SNAPSHOT / "evidence.jsonl").exists(), reason="snapshot not built"
)


@pytest.fixture(scope="module")
def matcher():
    return Matcher.load(SNAPSHOT, REFERENCE)


@pytest.fixture(scope="module")
def pilot():
    return validate_dir(PILOT)


# Acceptance: the five pilot labels


@needs_snapshot
@pytest.mark.parametrize("case_id", sorted(p.stem for p in (PILOT / "cases").glob("*.yaml")))
def test_pilot_case_conforms_to_its_label(matcher, pilot, case_id):
    assert compare(matcher.match(pilot.cases[case_id]), pilot.labels[case_id]) == []


@needs_snapshot
def test_a_wrong_label_is_caught(matcher, pilot):
    case_id = "P02-kras-g12d"
    data = yaml.safe_load((PILOT / "labels" / f"{case_id}.yaml").read_text())
    wrong = copy.deepcopy(data)
    wrong["must_include"][0]["match_class"] = "broader_context"  # EID 91 is really exact
    problems = compare(matcher.match(pilot.cases[case_id]), LabelFile.model_validate(wrong))
    assert problems == [
        "must_include EID 91: expected broader_context, "
        "got exact (KRAS G12D is the case's KRAS G12D)"
    ]


@needs_snapshot
def test_every_candidate_gets_one_outcome_and_a_reason(matcher, pilot):
    for case in pilot.cases.values():
        result = matcher.match(case)
        eids = [r.eid for r in result.records]
        assert len(eids) == len(set(eids))
        assert all(r.reason for r in result.records)


@needs_snapshot
def test_match_check_command(capsys, monkeypatch):
    monkeypatch.chdir(ROOT)
    assert main(["match-check", "--snapshot", "2026-10-01"]) == 0
    assert "5 of 5 cases conform" in capsys.readouterr().out


# The grid, cell by cell


EXACT = Relation(Rel.EXACT, "same")
CONTAINS = Relation(Rel.CONTAINS, "category")


@pytest.mark.parametrize(
    ("alteration", "disease", "expected"),
    [
        (EXACT, DiseaseRel.SAME, MatchClass.EXACT),
        (EXACT, DiseaseRel.RELATED, MatchClass.BROADER_CONTEXT),
        (EXACT, DiseaseRel.BROADER, MatchClass.BROADER_CONTEXT),
        (EXACT, DiseaseRel.OTHER, ExcludeReason.WRONG_CONTEXT),
        (CONTAINS, DiseaseRel.SAME, MatchClass.BROADER_ALTERATION),
        (CONTAINS, DiseaseRel.RELATED, MatchClass.BROADER_ALTERATION),
        (CONTAINS, DiseaseRel.BROADER, MatchClass.BROADER_ALTERATION),
        (CONTAINS, DiseaseRel.OTHER, ExcludeReason.WRONG_CONTEXT),
        (
            Relation(Rel.SIBLING, "x"),
            DiseaseRel.OTHER,
            ExcludeReason.NEAR_MATCH,
        ),  # alteration judged first
        (Relation(Rel.NEGATIVE, "x"), DiseaseRel.SAME, ExcludeReason.NEAR_MATCH),
        (
            Relation(Rel.PARTNER_ABSENT, "x"),
            DiseaseRel.OTHER,
            ExcludeReason.COMBINATION_PARTNER_ABSENT,
        ),
        (Relation(Rel.UNVERIFIED, "x"), DiseaseRel.SAME, ExcludeReason.NEGATION_UNVERIFIED),
        (Relation(Rel.CONTRADICTED, "x"), DiseaseRel.SAME, ExcludeReason.NEAR_MATCH),
    ],
)
def test_grid(alteration, disease, expected):
    assert classify(alteration, disease, "Melanoma")[0] == expected


def test_broader_notes():
    _, _, notes = classify(CONTAINS, DiseaseRel.BROADER, "Cancer")
    assert notes == [
        "broader alteration: may not apply to this specific variant",
        "broader disease context: not specific to NSCLC",
    ]


# Operators on real CIViC variants


def case_with(matcher, alterations, negatives=()):
    from variant.normalize.case import NormalizedCase

    case = NormalizedCase(case_id="T", disease="Lung Adenocarcinoma")
    case.alterations = [
        normalize_alteration(g, t, matcher.catalog, matcher.proteins) for g, t in alterations
    ]
    case.negatives = [
        normalize_alteration(g, t, matcher.catalog, matcher.proteins) for g, t in negatives
    ]
    return case


L858R, T790M, EXON19, KRAS_MUT, G12C, G12D = 33, 34, 133, 336, 78, 79


def leaf(vid):
    return Leaf(name=str(vid), variant_id=vid)


@needs_snapshot
@pytest.mark.parametrize(
    ("tree", "alterations", "negatives", "expected"),
    [
        (leaf(L858R), [("EGFR", "L858R")], [], Rel.EXACT),
        (leaf(KRAS_MUT), [("KRAS", "G12D")], [], Rel.CONTAINS),
        (leaf(G12C), [("KRAS", "G12D")], [], Rel.SIBLING),
        (
            Op(kind="and", args=[leaf(L858R), leaf(T790M)]),
            [("EGFR", "L858R"), ("EGFR", "T790M")],
            [],
            Rel.EXACT,
        ),
        (
            Op(kind="and", args=[leaf(T790M), leaf(EXON19)]),
            [("EGFR", "L858R"), ("EGFR", "T790M")],
            [],
            Rel.PARTNER_ABSENT,
        ),
        (Op(kind="or", args=[leaf(L858R), leaf(EXON19)]), [("EGFR", "L858R")], [], Rel.EXACT),
        (Op(kind="or", args=[leaf(G12C), leaf(T790M)]), [("KRAS", "G12D")], [], Rel.SIBLING),
        (
            Op(kind="and", args=[leaf(L858R), Op(kind="not", args=[leaf(KRAS_MUT)])]),
            [("EGFR", "L858R")],
            [],
            Rel.UNVERIFIED,
        ),
        (
            Op(kind="and", args=[leaf(L858R), Op(kind="not", args=[leaf(G12C)])]),
            [("EGFR", "L858R")],
            [("KRAS", "G12C")],
            Rel.EXACT,
        ),
        (
            Op(kind="and", args=[leaf(L858R), Op(kind="not", args=[leaf(KRAS_MUT)])]),
            [("EGFR", "L858R"), ("KRAS", "G12D")],
            [],
            Rel.CONTRADICTED,
        ),
    ],
)
def test_operators(matcher, tree, alterations, negatives, expected):
    case = case_with(matcher, alterations, negatives)
    assert tree_relation(tree, case, matcher.catalog).rel is expected


@needs_snapshot
def test_partner_absent_names_the_missing_part(matcher):
    case = case_with(matcher, [("EGFR", "L858R"), ("EGFR", "T790M")])
    relation = tree_relation(
        Op(kind="and", args=[leaf(T790M), leaf(EXON19)]), case, matcher.catalog
    )
    assert relation.detail == "combination partner absent: EGFR Exon 19 Deletion"


def test_unrecognised_cancer_asks_for_context(tmp_path):
    case = yaml.safe_load((PILOT / "cases" / "P02-kras-g12d.yaml").read_text())
    case["context"]["cancer"] = "lung tumour of some kind"
    path: Path = tmp_path / "P02-kras-g12d.yaml"
    path.write_text(yaml.safe_dump(case))
    from variant.loader import load_case

    parsed, _ = load_case(path)
    result = Matcher.load(SNAPSHOT, REFERENCE).match(parsed)
    assert result.status.value == "context_required" and "not recognised" in result.message
