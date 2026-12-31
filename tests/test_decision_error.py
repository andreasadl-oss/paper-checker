"""Tests for the decision-error note, `decision-error` (issue 33).

statcheck calls it a "decision error" when the reported p and the
recomputed p lie on different sides of alpha: the paper's conclusion about
significance may change, not only a digit. Here it is a note, never a tier
(docs/adr/0003, 0013): the tier says whether the p fits; the note says the
misfit crosses alpha.

It fires only when no reading fits the reported p, the claim lies wholly on
one side of alpha (a p at alpha counts as significant, as statcheck's
`pEqualAlphaSig = TRUE`; "n.s." reads as p >= alpha), and **every** reading
tried (two- and one-sided), over the printed statistic's whole rounding
interval, lies on the other side. Alpha is a run setting, .05 by default.

The examples are hand-worked (ADR 0010); the agreement with statcheck on
its own fixture is in test_decision_error_statcheck.py.
"""

from fractions import Fraction

import pytest

from dtacheck.checks.f_to_p import check_f_to_p
from dtacheck.checks.z_or_q import check_z_or_q
from dtacheck.errors import InputError
from dtacheck.reported import Reported, ReportedP
from dtacheck.result import Tier

CODE = "decision-error"
R, P = Reported, ReportedP


def notes(result):
    return [n.code for n in result.notes]


def test_significant_claim_recomputed_far_above_alpha():
    # F(1, 100) = 1.00 gives p ≈ .32 (F has one reading): "< .05" says
    # significant, the recomputed p says not.
    result = check_f_to_p(f=R("1.00"), df1=1, df2=100, p=P("< .05"), ordinary_p=True)
    assert result.tier is Tier.INFEASIBLE
    assert notes(result) == [CODE]
    text = result.notes[0].text
    assert "'< .05' is significant at alpha = 0.05" in text
    assert "every reading tried recomputes p above 0.05" in text


def test_not_significant_claim_recomputed_below_alpha():
    # Z = 2.58: two-sided p ≈ .0099, one-sided ≈ .0049, both below .05.
    result = check_z_or_q(z=R("2.58"), p=P("n.s."), ordinary_p=True)
    assert CODE in notes(result)
    assert "not significant" in result.notes[notes(result).index(CODE)].text
    assert CODE in notes(check_z_or_q(z=R("2.58"), p=P("> .05"), ordinary_p=True))


def test_no_note_when_one_reading_keeps_the_conclusion():
    # Z = 1.80: two-sided p ≈ .072 (above .05), one-sided ≈ .036 (below).
    # "= .20" is not significant and the two-sided reading agrees; "< .01"
    # is significant and the one-sided reading agrees. Neither p fits, but
    # no conclusion need change.
    for p in ("= .20", "< .01"):
        result = check_z_or_q(z=R("1.80"), p=P(p), ordinary_p=True)
        assert result.tier is Tier.INFEASIBLE
        assert CODE not in notes(result)


def test_no_note_when_the_claim_straddles_alpha():
    # "< .10" allows p on both sides of .05: it makes no claim about
    # significance at .05. Z = 0.67 gives p ≈ .50.
    result = check_z_or_q(z=R("0.67"), p=P("< .10"), ordinary_p=True)
    assert result.tier is Tier.INFEASIBLE
    assert CODE not in notes(result)


def test_no_note_when_a_reading_fits():
    result = check_z_or_q(z=R("2.58"), p=P("= .01"), ordinary_p=True)
    assert result.tier is Tier.FEASIBLE
    assert CODE not in notes(result)


def test_alpha_is_a_setting():
    # F(1, 100) = 4.00 gives p ≈ .048: below .05, above .01.
    at_05 = check_f_to_p(f=R("4.00"), df1=1, df2=100, p=P("< .01"), ordinary_p=True)
    at_01 = check_f_to_p(f=R("4.00"), df1=1, df2=100, p=P("< .01"), alpha=Fraction(1, 100), ordinary_p=True)
    assert at_05.tier is at_01.tier is Tier.INFEASIBLE
    assert CODE not in notes(at_05)
    assert notes(at_01) == [CODE]
    assert "alpha = 0.01" in at_01.notes[0].text
    for alpha in (".01", 0.01):
        assert notes(check_f_to_p(f=R("4.00"), df1=1, df2=100, p=P("< .01"), alpha=alpha, ordinary_p=True)) == [CODE]


def test_n_s_reads_as_at_or_above_alpha():
    # At alpha = .10, "n.s." claims p >= .10; Z = 1.80 recomputes .036 or
    # .072, both below .10.
    assert CODE in notes(check_z_or_q(z=R("1.80"), p=P("n.s."), alpha=".10", ordinary_p=True))
    assert CODE not in notes(check_z_or_q(z=R("1.80"), p=P("n.s."), ordinary_p=True))


def test_the_note_never_changes_the_tier():
    with_note = check_f_to_p(f=R("4.00"), df1=1, df2=100, p=P("< .01"), alpha=".01", ordinary_p=True)
    without = check_f_to_p(f=R("4.00"), df1=1, df2=100, p=P("< .01"), ordinary_p=True)
    assert with_note.tier is without.tier


@pytest.mark.parametrize("alpha", ["0", "1", "-0.05", "1.5", "abc"])
def test_alpha_must_lie_strictly_between_0_and_1(alpha):
    with pytest.raises(InputError):
        check_f_to_p(f=R("4.00"), df1=1, df2=100, p=P("< .01"), alpha=alpha, ordinary_p=True)
