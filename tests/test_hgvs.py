"""Protein HGVS parsing: every accepted shape, and clear rejections."""

import pytest

from variant.normalize.hgvs import HgvsError, Kind, parse


@pytest.mark.parametrize(
    ("text", "canonical", "kind"),
    [
        ("L858R", "L858R", Kind.SUBSTITUTION),
        ("p.L858R", "L858R", Kind.SUBSTITUTION),
        ("p.Leu858Arg", "L858R", Kind.SUBSTITUTION),
        ("p.(Leu858Arg)", "L858R", Kind.SUBSTITUTION),
        ("W1038*", "W1038*", Kind.NONSENSE),
        ("p.Trp1038Ter", "W1038*", Kind.NONSENSE),
        ("R1275fs", "R1275fs", Kind.FRAMESHIFT),
        ("p.Leu747fsTer2", "L747fs", Kind.FRAMESHIFT),
        ("E746_A750del", "E746_A750del", Kind.DELETION),
        ("E746_A750delELREA", "E746_A750del", Kind.DELETION),
        ("T790del", "T790del", Kind.DELETION),
        ("A767_V769dupASV", "A767_V769dup", Kind.DUPLICATION),
        ("p.Ala767_Val769dup", "A767_V769dup", Kind.DUPLICATION),
        ("p.Ala763_Tyr764insPheGlnGluAla", "A763_Y764insFQEA", Kind.INSERTION),
        ("L747_P753delinsS", "L747_P753delinsS", Kind.DELINS),
        ("D770delinsGY", "D770delinsGY", Kind.DELINS),
    ],
)
def test_accepted_shapes(text, canonical, kind):
    change = parse(text)
    assert (change.canonical, change.kind) == (canonical, kind)


def test_stated_sequence_is_kept_for_checking():
    assert parse("E746_A750delELREA").stated_sequence == "ELREA"


def test_net_length_change():
    assert parse("E746_A750del").net_length_change == -5
    assert parse("A763_Y764insFQEA").net_length_change == 4
    assert parse("L747_P753delinsS").net_length_change == -6
    assert parse("D770delinsGY").net_length_change == 1


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("L858L", "does not change the residue"),
        ("A764_A763del", "runs backwards"),
        ("A763_V769insFQEA", "adjacent residues"),
        ("p.Leu858Xyz", "not a protein change"),
        ("exon 19 deletion", "not a protein change"),
        ("c.2573T>G", "not a protein change"),
    ],
)
def test_rejections(text, message):
    with pytest.raises(HgvsError, match=message):
        parse(text)
