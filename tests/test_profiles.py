"""The profile parser handles every shape found in the release and rejects malformed names."""

import re

import pytest

from variant.snapshot.profiles import ProfileParseError, leaves, parse_profile, positive_leaves
from variant.snapshot.records import Leaf, Op


def shape(tree):
    if isinstance(tree, Leaf):
        return tree.name
    return {tree.kind: [shape(a) for a in tree.args]}


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("EGFR T790M", "EGFR T790M"),
        ("EGFR L858R AND EGFR T790M", {"and": ["EGFR L858R", "EGFR T790M"]}),
        ("EGFR L858R OR EGFR Exon 19 Deletion", {"or": ["EGFR L858R", "EGFR Exon 19 Deletion"]}),
        (
            "MET Amplification AND NOT KRAS Mutation",
            {"and": ["MET Amplification", {"not": ["KRAS Mutation"]}]},
        ),
        (
            "BRAF Amplification AND ( BRAF V600E OR BRAF V600K )",
            {"and": ["BRAF Amplification", {"or": ["BRAF V600E", "BRAF V600K"]}]},
        ),
        # Parentheses attached to a word are part of the variant's name, not grouping.
        ("ALK Alternative Transcript (ATI)", "ALK Alternative Transcript (ATI)"),
        ("EML4::ALK e6::e20 AND ALK G1202R", {"and": ["EML4::ALK e6::e20", "ALK G1202R"]}),
    ],
)
def test_shapes(name, expected):
    assert shape(parse_profile(name)) == expected


def test_three_way_and_is_one_node():
    tree = parse_profile("EGFR T790M AND EGFR Exon 19 Deletion AND EGFR C797S")
    assert isinstance(tree, Op) and tree.kind == "and" and len(tree.args) == 3


def test_positive_leaves_skip_negated_components():
    tree = parse_profile("MET Amplification AND NOT KRAS Mutation")
    assert [leaf.name for leaf in positive_leaves(tree)] == ["MET Amplification"]
    assert [leaf.name for leaf in leaves(tree)] == ["MET Amplification", "KRAS Mutation"]


def test_double_negation_is_positive():
    tree = parse_profile("NOT NOT EGFR L858R")
    assert [leaf.name for leaf in positive_leaves(tree)] == ["EGFR L858R"]


@pytest.mark.parametrize(
    ("name", "message"),
    [
        ("", "empty"),
        ("EGFR L858R AND EGFR T790M OR EGFR C797S", "mixed AND/OR"),
        ("BRAF Amplification AND ( BRAF V600E OR BRAF V600K", "unclosed"),
        ("EGFR L858R AND", "ends where a variant was expected"),
        ("AND EGFR L858R", "unexpected 'AND'"),
        ("EGFR L858R )", "unexpected ')'"),
    ],
)
def test_malformed_names_are_rejected(name, message):
    with pytest.raises(ProfileParseError, match=re.escape(message)):
        parse_profile(name)
