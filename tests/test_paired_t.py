"""Tests for the paired (within-subjects) t-test check (catalogue check #17).

Implements Heathers (2025) §4.2.2, "Within-subjects t-tests" (pp. 13-15),
adapted from Jané et al. (2024). A paired t-test on n participants measured
twice is the mean of the differences over its standard error:

    d = mean1 - mean2  (the mean of the differences is the difference in means)
    sd_diff^2 = sd1^2 + sd2^2 - 2 r sd1 sd2
    t = d / (sd_diff / sqrt(n)),  df = n - 1

A paper rarely prints r or sd_diff, but a reported t (or the t a reported p
implies) fixes sd_diff, and so the correlation r between the two
measurements (the book's R code, p. 15):

    r = (t^2 (sd1^2 + sd2^2) - n d^2) / (2 t^2 sd1 sd2)

A correlation outside [-1, 1] is impossible. Printed means, SDs, t and p
stand for their rounding intervals, so r is a range; the result is flagged
only if, for every reading (two-sided p, or one-sided in either direction
of mean1 - mean2), the whole range lies outside [-1, 1]. A one-sided p
fixes the sign of t (greater: p = tail(t), below .5 only if t > 0), and t
has the sign of d. With nothing entered, a one-sided p is read in the
data's direction (at most .5), as the book does; the opposite tail is
tried only when a one-sided test is stated.

Ranges below were found by a brute-force grid over the rounding box (not
by the check's code), with tails from SciPy (scipy.stats.t.isf, as R's
qt(..., lower.tail = FALSE)). The check shows them to 4 significant
digits, rounded outwards.
"""

from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP

import numpy as np
import pytest
from scipy import stats

from dtacheck.checks.paired_t import check_paired_t
from dtacheck.errors import InputError
from dtacheck.recompute import Fit
from dtacheck.reported import Reported, ReportedP
from dtacheck.result import Tier
from honest_p import one_sided_note_expected
from rounding import round_float

GREATER, LESS = "one-sided (greater)", "one-sided (less)"
SIDES = ("two-sided", "one-sided")  # nothing entered: the book's two readings
NOTE = "one-sided-not-stated"


def paired(m1, s1, m2, s2, n, t=None, p=None, sidedness=None):
    """Means and SDs as printed, n a whole number. The paper is taken to name a
    paired t test, with its df and its own p. When a value is tested at all:
    test_by_df.py."""
    return check_paired_t(
        mean1=Reported(m1), sd1=Reported(s1), mean2=Reported(m2), sd2=Reported(s2), n=n,
        t=None if t is None else Reported(t),
        p=None if p is None else ReportedP(p),
        sidedness=sidedness, df=Reported(str(n - 1)), test="paired-t", ordinary_p=True,
    )


def notes(r):
    return [n.code for n in r.notes]


def sided_notes(r):
    """The notes about sidedness alone: an honest tiny p printed as "< .001" or
    "= .000" rightly carries the STALT note too, and a p flagged on the other
    side of .05 the decision-error note (tests/test_stalt.py,
    tests/test_decision_error.py)."""
    return [code for code in notes(r) if code not in ("p-far-below-threshold", "decision-error")]


def implied(result):
    return {i.variant: i.r for i in result.implied_correlation}


# --- Book worked example, §4.2.2 (pp. 13-14) ---------------------------------------
# n = 10, Time 1 = 10..19, Time 2 = 6, 15, 14, 11, 9, 7, 11, 18, 20, 22.
# Table 1: M = 14.5 (SD 3.03) and 13.3 (SD 5.46), mean change -1.2, squared
# deviations summing to 153.6, so sd_diff = sqrt(153.6/9) = 4.131 and the
# denominator is 4.131/sqrt(10) = 1.306; t = -1.2/1.306 = -0.919 (the book
# prints "t=0.92": docs/book-errata.md, entry 9), p = .382; r = .662.
# The book's R code recovers r from the summaries alone: two-sided
# |t| = qt(.382/2, 9, lower.tail = FALSE) = 0.919132, then
#     r = (0.919132^2 (3.03^2 + 5.46^2) - 10 * 1.2^2) / (2 * 0.919132^2 * 3.03 * 5.46)
#       = 0.6633
# Over the rounding box (means ±0.05, SDs ±0.005, p in [.3815, .3825]) the
# two-sided r ranges over 0.5714 to 0.7478, which holds the data's .6623.
# Read as one-sided in the data's direction, |t| = qt(.382, 9, lower.tail
# = FALSE) is near 0.31, far too small for a mean change of 1.2: r would be
# -4.215 to -2.597. So only the two-sided reading fits, and there is no
# note.
BOOK = ("14.5", "3.03", "13.3", "5.46", 10)


def test_book_worked_example_is_feasible_two_sided_only():
    r = paired(*BOOK, p="0.382")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == ("two-sided",)
    assert tuple(m.method for m in r.methods_tried) == SIDES
    assert {m.method: m.fit for m in r.methods_tried} == {"two-sided": Fit.ROUNDED, "one-sided": Fit.NONE}
    assert implied(r) == {"two-sided": "0.5713 to 0.7479", "one-sided": "-4.215 to -2.597"}
    assert r.notes == ()
    assert "0.5713 to 0.7479" in r.explanation
    assert r.inputs_tested == ("mean1", "sd1", "mean2", "sd2", "n", "p", "test")


# The book's t, either sign. t alone cannot tell one- from two-sided, so one
# reading is tried. t in [.915, .925] gives r from 0.5672 to 0.7524.
@pytest.mark.parametrize("t", ["0.92", "-0.92", "−0.92"])
def test_book_worked_example_t_either_sign(t):
    r = paired(*BOOK, t=t)
    assert r.tier is Tier.FEASIBLE
    assert r.matched == ("paired t",)
    assert implied(r) == {"paired t": "0.5672 to 0.7524"}
    assert r.inputs_tested == ("mean1", "sd1", "mean2", "sd2", "n", "t", "df", "test")


# --- Book example, Afsharpour et al. (2019), §4.2.2 (p. 15) ------------------------
# Propolis group, Time 1: 2060.10 (411.40); Time 2: 2089.85 (724.97); n = 30;
# reported p = 0.604. The book: two-sided |t| = qt(.604/2, 29, lower.tail
# = FALSE) = 0.5244, and
#     r = (0.5244^2 (411.40^2 + 724.97^2) - 30 * 29.75^2) / (2 * 0.5244^2 * 411.40 * 724.97)
#       = 1.002958,
# "an impossible value for a correlation coefficient".
# Over the rounding box r ranges over 1.0024 to 1.0035: all above 1. The
# other way round: at r = 1, sd_diff is at least 724.965 - 411.405 = 313.56,
# so |t| is at most 29.76 sqrt(30)/313.56 = 0.5198 and the two-sided p at
# least .6071 (and at most .8870, at r = -1).
# "0.604" claims [.6035, .6045].
# A one-sided p is read in the data's direction, at most .5 (as the book
# does), so .604 cannot be one. Infeasible, as the book concludes.
AFSHARPOUR = ("2060.10", "411.40", "2089.85", "724.97", 30)


@pytest.mark.parametrize("sidedness", [None, "two-sided"])
def test_book_example_afsharpour_is_infeasible(sidedness):
    r = paired(*AFSHARPOUR, p="0.604", sidedness=sidedness)
    assert r.tier is Tier.INFEASIBLE
    assert r.matched == ()
    assert all(m.fit is Fit.NONE for m in r.methods_tried)
    assert r.reported == "p: 0.604"
    assert r.reported_interval == "p: 0.6035 to 0.6045"
    assert implied(r)["two-sided"] == "1.002 to 1.004"
    assert implied(r).get("one-sided", "none") == "none"
    assert "1.002 to 1.004" in r.explanation
    assert "outside [-1, 1]" in r.explanation
    assert r.notes == ()


# Only a test stated one-sided in the other direction would fit: here
# mean1 < mean2 (d = -29.75), and a test of "greater" (mean1 > mean2) gives
# p = tail(t) above .5: tail(t, 29) = .604 at t = -0.2662, and
#     r = (0.2662^2 (411.40^2 + 724.97^2) - 30 * 29.75^2) / (2 * 0.2662^2 * 411.40 * 724.97)
#       = 0.537
# (over the rounding box, 0.5298 to 0.5431). The paper does not state
# that, so this is not tried unless entered.
@pytest.mark.parametrize("sidedness", ["greater", "one-sided"])
def test_book_example_afsharpour_only_as_a_stated_opposite_test(sidedness):
    r = paired(*AFSHARPOUR, p="0.604", sidedness=sidedness)
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (GREATER,)
    assert implied(r)[GREATER] == "0.5298 to 0.5431"
    assert r.notes == ()


# Truncated values do not rescue it two-sided: means [2060.095, 2060.11)
# and [2089.845, 2089.86), SDs [411.395, 411.41) and [724.965, 724.98), p
# in [.6035, .605). |t| at r = 1 is at most 29.765 sqrt(30)/313.555 =
# 0.5199, p at least .6070.
def test_book_example_afsharpour_not_rescued_by_truncation():
    assert paired(*AFSHARPOUR, p="= .604", sidedness="two-sided").tier is Tier.INFEASIBLE
    assert paired(*AFSHARPOUR, p="= .607", sidedness="two-sided").tier is Tier.FEASIBLE  # [.6065, .6075] reaches .6071


# --- Only one reading fits ----------------------------------------------------------
# The book's summaries with p = .10 ([.095, .105]). Over r in [-1, 1] the
# inputs allow |t| from 1.1 sqrt(10)/8.5 = 0.4092 to 1.3 sqrt(10)/2.42 =
# 1.6987 (at r = 1, sd_diff >= 5.455 - 3.035 = 2.42): two-sided p from
# .1236 to .6919, one-sided p from .0618 to .3460.
# Two-sided, .10 needs |t| = 1.79 to 1.87 (r from 1.020 to 1.075): too big.
# One-sided in the data's direction, .10 needs |t| = 1.33 to 1.43 (r from
# 0.8968 to 0.9980): fits, with the note. (Two-sided, .10 fits only with
# unusual rounding, (d) below: a worse fit, so the note stands.)
def test_only_one_sided_fits():
    r = paired(*BOOK, p=".10")
    assert r.tier is Tier.FEASIBLE
    assert {m.method: m.fit for m in r.methods_tried} == {"two-sided": Fit.UNUSUAL, "one-sided": Fit.ROUNDED}
    assert implied(r) == {"two-sided": "1.019 to 1.075", "one-sided": "0.8967 to 0.9980"}
    assert notes(r) == [NOTE]


# The opposite tail: "less" (mean1 < mean2) with p = .90 ([.895, .905]) is
# tail(-t) = .90, so t = 1.33 to 1.43 again (t > 0, as d is): the same r,
# 0.8967 to 0.9980. Not tried with nothing entered (flagged, no note);
# stated one-sided, it fits.
def test_opposite_tail_only_when_stated():
    r = paired(*BOOK, p=".90")
    assert r.tier is Tier.INFEASIBLE
    assert r.notes == ()
    stated = paired(*BOOK, p=".90", sidedness="one-sided")
    assert stated.matched == (LESS,)
    assert implied(stated)[LESS] == "0.8967 to 0.9980"


# --- Sidedness entered ----------------------------------------------------------------
# (d) Declared two-sided: .095 fits only one-sided, so it is flagged. (.10 is
# tier 2: with mean1 truncated, up to 14.6, and mean2 rounded twice, from
# 13.245, the change reaches 1.355; the SDs, likewise, differ by at least
# 5.4545 - 3.04 = 2.4145; t = 1.7747, p = .1098, below the .11 that a
# truncated ".10" reaches.)
# Declared one-sided: both tails, no note; .382 (two-sided only) is flagged.
# (e) A direction (of mean1 - mean2): here mean1 > mean2, so "greater" is
# the data's direction (.10) and "less" the opposite tail (.90).
@pytest.mark.parametrize("p, sidedness, tier", [
    (".095", "two-sided", Tier.INFEASIBLE),
    (".10", "two-sided", Tier.UNUSUAL_ROUNDING),
    (".095", None, Tier.FEASIBLE),
    (".382", "two-sided", Tier.FEASIBLE),
    (".10", "one-sided", Tier.FEASIBLE),
    (".90", "one-sided", Tier.FEASIBLE),
    (".382", "one-sided", Tier.INFEASIBLE),
    (".10", "greater", Tier.FEASIBLE),
    (".90", "greater", Tier.INFEASIBLE),
    (".90", "less", Tier.FEASIBLE),
    (".10", "less", Tier.INFEASIBLE),
])
def test_declared_sidedness(p, sidedness, tier):
    r = paired(*BOOK, p=p, sidedness=sidedness)
    assert r.tier is tier
    assert notes(r) == (["fits-opposite-direction"] if tier is Tier.INFEASIBLE and sidedness in ("greater", "less")
                        else [NOTE] if sidedness is None else [])


# (f) A p no reading fits: "< .001" needs |t| beyond what the inputs allow
# in every reading. Flagged, no sidedness note; every reading's p is above
# .05 (two-sided .382 at most correlations), so the decision-error note
# (issue 33).
def test_no_reading_fits_no_note():
    r = paired(*BOOK, p="< .001")
    assert r.tier is Tier.INFEASIBLE
    assert notes(r) == ["decision-error"]


# With t alone, sidedness is untested: entering one changes nothing.
def test_sidedness_with_t_alone_changes_nothing():
    r = paired(*BOOK, t="0.92", sidedness="less")
    assert r.matched == ("paired t",)
    assert r.notes == ()


# And .382 above: only two-sided fits.
def test_only_two_sided_fits():
    assert paired(*BOOK, p=".382").matched == ("two-sided",)


# A reported t and p must come from one reading. t = 0.92 with p = .382
# fits two-sided. With p = .191 ([.1905, .1915]) one-sided |t| is 0.9171
# to 0.9212, which meets t = 0.92; two-sided it is 1.41, which does not.
@pytest.mark.parametrize("p, matched", [(".382", ("t: paired t", "p: two-sided")), (".191", ("t: paired t", "p: one-sided")), (".05", ("t: paired t",))])
def test_t_and_p_must_fit_one_reading(p, matched):
    r = paired(*BOOK, t="0.92", p=p)
    assert r.matched == matched
    assert r.tier is (Tier.FEASIBLE if len(matched) == 2 else Tier.INFEASIBLE)
    assert r.reported == f"t: 0.92; p: {p}"


# --- Fits only if truncated: tier 2 --------------------------------------------------
# t = 1.75 ([1.745, 1.755]) on the book's summaries: |t| is at most 1.6987
# under conventional rounding (above), so r > 1 for every reading. If
# values may be truncated, the mean change reaches 14.6 - 13.25 = 1.35 and
# sd_diff at r = 1 falls to 5.455 - 3.04 = 2.415: |t| up to 1.7677, which
# meets [1.745, 1.76). Unusual rounding, not a flag.
def test_truncated_t_is_tier_two():
    r = paired(*BOOK, t="1.75")
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert r.matched == ("paired t",)
    assert {m.method: m.fit for m in r.methods_tried} == {"paired t": Fit.UNUSUAL}


# --- The lowest implied r can lie on an edge of the SD box, not at a corner -----
# Invented: 3 (SD 3) vs 5 (SD 2), n = 3, t = 2.9. Lowest r: largest |d|
# (5.5 - 2.5 = 3) and smallest |t| (2.85), so k = n d^2 / t^2 = 27 / 8.1225
# = 3.3241. With sd1 fixed, r = (sd1^2 - k) / (2 sd1 sd2) + sd2 / (2 sd1) is
# smallest at sd2 = sqrt(sd1^2 - k); on the edge sd1 = 2.5 that is
# sqrt(6.25 - 3.3241) = 1.7105, inside [1.5, 2.5], and r = 1.7105 / 2.5 =
# 0.6842. The best corner, (2.5, 1.5), gives only (6.25 + 2.25 - 3.3241) / 7.5
# = 0.6901. Highest r: smallest |d| (1) and largest |t| (2.95), k = 3 / 8.7025
# = 0.3447, at the corner (3.5, 1.5): (12.25 + 2.25 - 0.3447) / 10.5 = 1.3481.
def test_lowest_implied_r_on_an_edge():
    r = paired("3", "3", "5", "2", 3, t="2.9")
    assert r.tier is Tier.FEASIBLE
    assert implied(r) == {"paired t": "0.6842 to 1.349"}


# --- An impossible range never prints as touching 1 ----------------------------------
# Invented: 5.8 (SD 5.7) vs 5.5 (SD 5.4), n = 2, t = 8. Highest r: largest
# |t| (8.5) and smallest |d| (0.2), k = 2 * 0.04 / 72.25 = 0.0011073; at the
# corner (5.65, 5.45): (31.9225 + 29.7025 - 0.0011) / 61.585 = 1.000631.
# Lowest r is above that, about 1.0006 too. Four significant digits rounded
# outwards would print "1.000", which looks possible; more digits are
# shown until the printed bound is on the same side of 1 as the true one.
def test_impossible_range_never_prints_as_touching_one():
    r = paired("5.8", "5.7", "5.5", "5.4", 2, t="8")
    assert r.tier is Tier.INFEASIBLE
    lo, hi = _range(implied(r)["paired t"])
    assert lo > 1 and hi > lo


# --- Not checkable --------------------------------------------------------------------
@pytest.mark.parametrize("t, p", [(None, None), (None, "> 0"), (None, "<= 1")])
def test_nothing_to_test_is_not_checkable(t, p):
    r = paired(*BOOK, t=t, p=p)
    assert r.tier is Tier.NOT_CHECKABLE
    assert r.inputs_tested == ()
    assert r.implied_correlation == ()


# --- Edge cases ------------------------------------------------------------------
# SDs whose intervals overlap allow sd_diff = 0 at r = 1: |t| has no upper
# bound, so any small p fits. Never a crash, never a flag.
def test_equal_sds_allow_any_large_t():
    assert paired("10.0", "2.0", "12.0", "2.0", 20, p="< .0001").tier is Tier.FEASIBLE
    assert paired("10", "0", "12", "0", 20, t="500").tier is Tier.FEASIBLE


# Means whose intervals overlap allow d = 0, so t = 0 and p = 1.
def test_overlapping_means_allow_p_one():
    assert paired("5.0", "1.0", "5.0", "2.0", 20, p="= 1.00").tier is Tier.FEASIBLE


# Text input ("n.s.", "< .05") reads as an interval of p.
@pytest.mark.parametrize("p, tier", [("n.s.", Tier.FEASIBLE), ("< .001", Tier.INFEASIBLE)])
def test_p_forms(p, tier):
    # Book summaries: one- or two-sided p from .0618 to .6919 over r in [-1, 1].
    assert paired(*BOOK, p=p).tier is tier


# --- Input errors -----------------------------------------------------------------
@pytest.mark.parametrize("change, message", [
    (dict(n=1), "at least 2"),
    (dict(n=True), "whole number"),
    (dict(n=10.0), "whole number"),
    (dict(sd1=Reported("-3.03")), "negative"),
    (dict(mean2=Reported("13.3%")), "percent"),
    (dict(t=Reported("0.92%")), "percent"),
    (dict(sidedness="up"), "sidedness must be one of"),
])
def test_input_errors(change, message):
    kwargs = dict(
        mean1=Reported("14.5"), sd1=Reported("3.03"), mean2=Reported("13.3"), sd2=Reported("5.46"),
        n=10, p=ReportedP(".382"),
    )
    kwargs.update(change)
    with pytest.raises(InputError, match=message):
        check_paired_t(**kwargs)


def test_experimental():
    assert paired(*BOOK, p=".382").experimental is True


# =============================================================================
# Property: correlated pairs, honest summaries, t and p (two-sided or one-sided
# in either direction, sidedness entered or not), conventionally rounded,
# never flagged; the sample correlation always lies in the implied range of
# the reading that was run; the note appears exactly when nothing was
# entered and no two-sided reading fits
# =============================================================================
def _range(text: str) -> tuple[float, float]:
    lo, hi = text.split(" to ")
    return float(lo.replace("infinity", "inf")), float(hi.replace("infinity", "inf"))


def _sidedness(rng: np.random.Generator) -> tuple[str, str | None]:
    """The test the authors ran (two-sided, greater or less) and what the
    researcher enters: nothing, or a statement true of that test."""
    truth = str(rng.choice(["two-sided", "greater", "less"]))
    statements = [None, "two-sided"] if truth == "two-sided" else [None, "one-sided", truth]
    return truth, statements[int(rng.integers(len(statements)))]


def test_property_honest_paired_t_never_flags():
    rng = np.random.default_rng(20261214)
    for _ in range(1500):
        n = int(rng.integers(3, 80))
        rho = float(rng.uniform(-0.95, 0.99))
        scale = float(rng.choice([0.1, 1.0, 10.0, 500.0]))
        ratio = float(rng.choice([0.5, 1.0, 3.0]))
        effect = float(rng.choice([0.0, 0.2, 1.0]))
        z1, z2 = rng.standard_normal(n), rng.standard_normal(n)
        x1 = scale * z1
        x2 = scale * ratio * (rho * z1 + np.sqrt(1 - rho * rho) * z2) + effect * scale
        truth, entered = _sidedness(rng)
        test = stats.ttest_rel(x1, x2, alternative=truth)  # t of mean1 - mean2
        p_value = float(test.pvalue)
        if entered is None and truth != "two-sided" and p_value > 0.5:
            entered = truth  # a test against the data is tried only when stated (an honest paper says)
        mode = rng.choice([ROUND_HALF_UP, ROUND_HALF_EVEN])
        decimals = int(rng.integers(0, 4))
        summaries = [
            round_float(float(stat), decimals, mode) for x in (x1, x2) for stat in (x.mean(), x.std(ddof=1))
        ]
        t_text = round_float(float(test.statistic), int(rng.integers(0, 4)), mode)
        p_text = "= " + round_float(p_value, int(rng.integers(1, 5)), mode)
        give = int(rng.integers(3))  # t only, p only, or both
        r = paired(
            *summaries, n,
            t=t_text if give != 1 else None,
            p=p_text if give != 0 else None,
            sidedness=entered,
        )
        case = (summaries, n, t_text, p_text, give, truth, entered)
        vacuous_p = ReportedP(p_text).conventional() == ReportedP("<= 1").conventional()
        if give == 1 and vacuous_p:
            assert r.tier is Tier.NOT_CHECKABLE, case
            continue
        assert r.tier is Tier.FEASIBLE, case
        p_tested = give != 0 and not vacuous_p
        expect_note = p_tested and entered is None and one_sided_note_expected(r.methods_tried, lambda m: m.endswith("two-sided"), lambda m: "sided" in m)
        assert sided_notes(r) == ([NOTE] if expect_note else []), case
        # Entered the wrong way round: flagged only with the note
        # that the other direction fits.
        if truth != "two-sided":
            wrong = "less" if truth == "greater" else "greater"
            flipped = paired(*summaries, n, t=t_text if give != 1 else None, p=p_text if give != 0 else None, sidedness=wrong)
            assert flipped.tier is not Tier.INFEASIBLE or sided_notes(flipped) == ["fits-opposite-direction"], case
        # The sample correlation lies in the implied range of the reading that was run.
        sample_r = float(np.corrcoef(x1, x2)[0, 1])
        ranges = implied(r)
        side = (
            "paired t" if not p_tested
            else "two-sided" if truth == "two-sided"
            else "one-sided" if entered is None
            else f"one-sided ({truth})"
        )
        lo, hi = _range(ranges[side])
        assert lo - 1e-9 <= sample_r <= hi + 1e-9, (case, sample_r, ranges)


# --- A stated direction against the data -----------------------------------
# The book's example has mean1 > mean2: "greater" reaches p from .0618 to
# .346 (r unknown), "less" from .654 to .938. "p = .191" entered as "less"
# is flagged, with a note that the other direction fits.
def test_stated_direction_against_the_data():
    r = paired(*BOOK, p=".191", sidedness="less")
    assert r.tier is Tier.INFEASIBLE
    assert notes(r) == ["fits-opposite-direction"]
    assert paired(*BOOK, p=".191", sidedness="greater").notes == ()
