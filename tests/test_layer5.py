"""Layer 5: labels are checked against the snapshot they claim to describe."""

import copy
from pathlib import Path

import pytest
import yaml
from conftest import P01, PILOT
from release_fixture import make_reference, make_snapshot

from variant.cli import main
from variant.labels import LabelFile
from variant.loader import validate_dir
from variant.snapshot.build import build, load_dropped, load_evidence, write
from variant.snapshot.check_labels import check_label

SNAPSHOT = PILOT.parents[1] / "data" / "snapshots" / "2026-10-01"
PATH = Path("labels/X01-fixture.yaml")


# On the committed real snapshot


@pytest.mark.skipif(not (SNAPSHOT / "evidence.jsonl").exists(), reason="real snapshot not built")
def test_pilot_labels_pass_layer_5():
    assert validate_dir(PILOT, SNAPSHOT).problems == []


@pytest.mark.skipif(not (SNAPSHOT / "evidence.jsonl").exists(), reason="real snapshot not built")
def test_every_pilot_eid_is_in_scope():
    evidence = load_evidence(SNAPSHOT)
    for label in validate_dir(PILOT).labels.values():
        eids = [i.eid for i in label.must_include] + [i.eid for i in label.must_exclude_from_main]
        assert all(eid in evidence for eid in eids)


# On the fixture snapshot, with one deliberate mistake per test


@pytest.fixture(scope="module")
def snapshot(tmp_path_factory):
    root = tmp_path_factory.mktemp("layer5")
    snap = make_snapshot(root)
    write(snap, build(snap, make_reference(root)))
    return load_evidence(snap), load_dropped(snap)


BASE = yaml.safe_load((PILOT / "labels" / f"{P01}.yaml").read_text())


def problems(snapshot, include=(), exclude=(), conflicts=()):
    data = copy.deepcopy(BASE)
    data.update(
        must_include=[{"eid": e, "match_class": m, "why": "test"} for e, m in include],
        must_exclude_from_main=[{"eid": e, "reason": r, "why": "test"} for e, r in exclude],
        required_conflicts=[{"eids": list(e), "kind": k, "about": "test"} for e, k in conflicts],
    )
    return [p.message for p in check_label(PATH, LabelFile.model_validate(data), *snapshot)]


def test_consistent_label_passes(snapshot):
    assert (
        problems(
            snapshot,
            include=[(1, "exact"), (13, "exact"), (14, "broader_context")],
            exclude=[(2, "wrong_context"), (5, "near_match")],
            conflicts=[((3, 12), "same_profile")],
        )
        == []
    )


def test_dropped_eid(snapshot):
    assert problems(snapshot, include=[(11, "exact")]) == [
        "EID 11 was dropped from the snapshot (evidence_type: Diagnostic)"
    ]


def test_missing_eid(snapshot):
    assert problems(snapshot, exclude=[(999, "near_match")]) == [
        "EID 999 not found in the snapshot"
    ]


def test_exact_record_must_be_nsclc_context(snapshot):
    assert problems(snapshot, include=[(2, "exact")]) == [
        "EID 2 is labeled exact but its disease (Lung Small Cell Carcinoma) is other"
    ]


def test_wrong_context_record_must_be_another_cancer(snapshot):
    assert problems(snapshot, exclude=[(1, "wrong_context")]) == [
        "EID 1 is labeled wrong_context but its disease (Lung Non-small Cell Carcinoma) is nsclc"
    ]


def test_broader_context_needs_a_broader_disease(snapshot):
    assert "is labeled broader_context" in problems(snapshot, include=[(1, "broader_context")])[0]


def test_same_profile_conflict_must_share_a_profile(snapshot):
    assert "span profiles" in problems(snapshot, conflicts=[((1, 3), "same_profile")])[0]


def test_cross_level_conflict_must_span_profiles(snapshot):
    assert problems(snapshot, conflicts=[((3, 12), "cross_level")]) == [
        "EIDs 3, 12 are labeled cross_level but share profile 101"
    ]


def test_conflict_records_must_disagree(snapshot):
    assert "do not disagree" in problems(snapshot, conflicts=[((1, 13), "cross_level")])[0]


def test_cli_reports_unbuilt_snapshot(capsys, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    assert main(["validate", str(PILOT), "--snapshot", "2026-10-01"]) == 1
    assert "not built" in capsys.readouterr().out
