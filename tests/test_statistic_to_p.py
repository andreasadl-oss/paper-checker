"""Tests for t, χ² and r against p (catalogue check #16, StatCheck's
recalculation).

Implements Heathers (2025) §4.3, "StatCheck" (p. 20): StatCheck
"recalculates t, F, χ2, Z and Q values relative to their presented
p-values and degrees of freedom"; the R package also reads r(df). F is
`f-to-p` and Z, Q are `z-or-q`; this check takes the rest, as a paper
prints them without the underlying data: "t(28) = 2.20, p = .036",
"χ²(2) = 7.81, p = .020", "r(48) = .31, p = .03". §4.3 has no worked
numbers (only StatCheck's screenshot), so every example below is
hand-worked, with its arithmetic in the comment. Values were computed with
SciPy (scipy.stats.t.sf, scipy.stats.chi2.sf), the same functions as R's
pt(..., lower.tail = FALSE) and pchisq(..., lower.tail = FALSE).

    t(df): p = 2 tail(|t|) two-sided, tail(|t|) one-sided (t distribution)
    χ²(df): p = upper tail of chi-squared(df) (with df = 2: exp(-χ²/2))
    r(df): t = r √df / √(1 − r²), then as t(df) (df = n − 2)

A printed statistic stands for its rounding interval, and every tail falls
as the statistic rises (t rises with r), so p is an interval between the
tails at the ends.
"""

import math
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP

import numpy as np
import pytest

from dtacheck.checks.statistic_to_p import check_statistic_to_p
from dtacheck.errors import InputError
from dtacheck.recompute import Fit
from dtacheck.reported import Reported, ReportedP
from dtacheck.result import Tier
from honest_p import one_sided_note_expected, printed_p, sidedness, stated_if_against_the_data, true_p, vacuous
from rounding import round_float


def check(
    *, t: str | None = None, chi2: str | None = None, r: str | None = None, df: int | None = None,
    p: str | None = None, sidedness: str | None = None,
):
    return check_statistic_to_p(
        t=None if t is None else Reported(t),
        chi2=None if chi2 is None else Reported(chi2),
        r=None if r is None else Reported(r),
        df=df,
        p=None if p is None else ReportedP(p),
        sidedness=sidedness,
        ordinary_p=True,
    )


NOTE, OPPOSITE = "one-sided-not-stated", "fits-opposite-direction"


def notes(result):
    return [n.code for n in result.notes]


def sided_notes(result):
    """The notes about sidedness alone: an honest tiny p printed as "< .001" or
    "= .000" rightly carries the STALT note too, and a p flagged on the other
    side of .05 the decision-error note (tests/test_stalt.py,
    tests/test_decision_error.py)."""
    return [code for code in notes(result) if code not in ("p-far-below-threshold", "decision-error")]


# --- t(df) ---------------------------------------------------------------------------
# t(28) = 2.20 stands for t in [2.195, 2.205]:
#   two-sided p = 2 tail: [2 * .0179178, 2 * .0183096] = [.035836, .036619]
#   one-sided (the data's direction) p = tail(|t|): [.017918, .018310]
# "p = .036" claims [.0355, .0365]: the two-sided reading meets it. No note:
# a two-sided reading fits.
def test_t_feasible():
    r = check(t="2.20", df=28, p="= .036")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == ("t two-sided",)
    assert [(m.method, m.fit) for m in r.methods_tried] == [
        ("t two-sided", Fit.ROUNDED),
        ("t one-sided", Fit.NONE),
    ]
    assert r.methods_tried[0].recomputed == "0.03583 to 0.03662"
    assert r.inputs_tested == ("t", "df", "p")
    assert r.notes == ()
    assert "t(28) = 2.20 gives p from" in r.explanation


# "p = .010" claims [.0095, .0105]; truncated, [.010, .011). Both readings
# lie above it either way: flagged.
def test_t_infeasible():
    r = check(t="2.20", df=28, p="= .010")
    assert r.tier is Tier.INFEASIBLE
    assert r.matched == ()
    assert r.reported_interval == "0.0095 to 0.0105"
    assert "0.03583 to 0.03662 two-sided, 0.01791 to 0.01831 one-sided" in r.explanation


# "p = .018" claims [.0175, .0185]: only the one-sided reading meets it.
# Nothing was entered, so the result keeps its tier and carries the note.
def test_t_one_sided_only_carries_a_note():
    r = check(t="2.20", df=28, p="= .018")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == ("t one-sided",)
    assert notes(r) == [NOTE]


# The note follows the tier: t(8) = -3.00 stands for |t| in [2.995, 3.005],
#   two-sided p: [.016942, .017205]; one-sided: [.008471, .008602].
# "p = .01" claims [.005, .015]: the one-sided reading meets it rounded.
# The two-sided one meets it only if p was truncated ([.01, .02)). So the
# FEASIBLE rests on the one-sided reading alone, and the note says so
# (decided with the user, 2026-12-17: before, a truncated two-sided fit
# silenced it).
def test_t_note_when_two_sided_fits_only_truncated():
    r = check(t="-3.00", df=8, p="= .01")
    assert r.tier is Tier.FEASIBLE
    assert [(m.method, m.fit) for m in r.methods_tried] == [
        ("t two-sided", Fit.UNUSUAL),
        ("t one-sided", Fit.ROUNDED),
    ]
    assert notes(r) == [NOTE]


# "p = .03" claims [.025, .035]: the two-sided low end .035836 is just
# above it. Truncated, [.03, .04), and the statistic truncated too
# (t in [2.20, 2.21): p down to .035450), it meets: tier 2.
def test_t_truncated_p_is_tier_two():
    r = check(t="2.20", df=28, p="= .03")
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert r.matched == ("t two-sided",)
    assert r.methods_tried[0].fit is Fit.UNUSUAL


def test_t_not_checkable_without_p():
    r = check(t="2.20", df=28)
    assert r.tier is Tier.NOT_CHECKABLE
    assert r.inputs_tested == ()
    assert "No p-value" in r.explanation


# The df matters: t = 2.20 with df = 5 gives two-sided p in [.0786, .0794]
# (tail of t(5)), so ".036" no longer fits.
def test_t_uses_the_df():
    assert check(t="2.20", df=5, p="= .036").tier is Tier.INFEASIBLE
    assert check(t="2.20", df=5, p="= .079").tier is Tier.FEASIBLE


# A t printed without a minus sign may be |t| (which group came first is
# arbitrary, and APA-style reports often print |t|), so it leaves the
# direction open, as a Z does in z-or-q: each stated tail holds .018 and
# .982. A minus sign sets it.
@pytest.mark.parametrize("sidedness", ["greater", "less"])
def test_t_without_a_minus_leaves_the_direction_open(sidedness):
    assert check(t="2.20", df=28, p="= .018", sidedness=sidedness).tier is Tier.FEASIBLE
    assert check(t="2.20", df=28, p="= .982", sidedness=sidedness).tier is Tier.FEASIBLE


def test_t_minus_sign_sets_the_direction():
    assert check(t="-2.20", df=28, p="= .018", sidedness="less").tier is Tier.FEASIBLE
    r = check(t="-2.20", df=28, p="= .018", sidedness="greater")
    assert r.tier is Tier.INFEASIBLE
    # .018 is significant and the stated tail, .982, is not: decision-error too
    assert notes(r) == ["decision-error", OPPOSITE]


# The book's StatCheck output (§4.3 p. 20, checked on the rendered page):
# four Welch t-tests with fractional df, all "Consistent" with p < .001.
# df here is a whole number, so each is entered rounded down (2516.78 ->
# 2516): the t tail rises as df falls, so p at the lower df is the larger,
# and these p are far below .001 at any df above 300 (t = -4.89 at df 386:
# two-sided p = 1.5e-6). Three of them are also far below the printed
# threshold: below .001 × 10^-6 = 1e-9 (STALT, tests/test_stalt.py), so they
# carry the note p-far-below-threshold; t = -4.89 (1.5e-6) does not.
@pytest.mark.parametrize(
    "t, df, stalt", [("13.974", 2516, True), ("35.393", 2382, True), ("-4.89", 386, False), ("12.655", 359, True)]
)
def test_book_statcheck_output(t, df, stalt):
    r = check(t=t, df=df, p="< .001")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == ("t two-sided", "t one-sided")
    assert notes(r) == (["p-far-below-threshold"] if stalt else [])


# Declared two-sided: the one-sided p is not the stated test's p.
def test_t_declared_two_sided_flags_a_one_sided_p():
    r = check(t="2.20", df=28, p="= .018", sidedness="two-sided")
    assert r.tier is Tier.INFEASIBLE
    assert r.notes == ()


# --- χ²(df) ---------------------------------------------------------------------------
# χ²(2) = 7.81 stands for [7.805, 7.815]; p = exp(-χ²/2) over it is
# [exp(-3.9075), exp(-3.9025)] = [.0200907, .0201914].
#   "= .020" ([.0195, .0205]): fits.
#   "= .050" ([.0495, .0505]); truncated [.050, .051): no either way.
#   "= .0199" ([.01985, .01995]): no; truncated, [.0199, .0200) with χ² in
#   [7.81, 7.82): p down to exp(-3.91) = .0200405, still above: no.
@pytest.mark.parametrize("p, tier", [
    ("= .020", Tier.FEASIBLE),
    ("< .05", Tier.FEASIBLE),
    ("= .050", Tier.INFEASIBLE),
    ("= .0199", Tier.INFEASIBLE),
    ("n.s.", Tier.INFEASIBLE),
])
def test_chi2_df_two(p, tier):
    assert check(chi2="7.81", df=2, p=p).tier is tier


def test_chi2_evidence():
    r = check(chi2="7.81", df=2, p="= .020")
    assert r.matched == ("χ² upper tail",)
    assert r.recomputed == "0.02009 to 0.02020"
    assert r.inputs_tested == ("chi2", "df", "p")
    assert "χ²(2) = 7.81" in r.explanation
    assert r.notes == ()


def test_chi2_not_checkable_without_p():
    assert check(chi2="7.81", df=2).tier is Tier.NOT_CHECKABLE


# χ² is an upper tail with no direction: half its p is not tried. With
# df = 1, χ² = 3.84 ([3.835, 3.845], p in [.049907, .050195]) fits "= .05",
# and "= .025" (half of it) is flagged.
def test_chi2_has_no_one_sided_reading():
    assert check(chi2="3.84", df=1, p="= .05").tier is Tier.FEASIBLE
    r = check(chi2="3.84", df=1, p="= .025")
    assert r.tier is Tier.INFEASIBLE
    assert r.notes == ()


# A χ² that rounds to 0 ("0.0", [-0.05, 0.05]) is read from 0: p up to 1.
def test_chi2_rounded_to_zero():
    assert check(chi2="0.0", df=1, p="= .90").tier is Tier.FEASIBLE


# --- r(df) ---------------------------------------------------------------------------
# r(48) = .31 stands for r in [.305, .315]; t = r √48 / √(1 − r²) is
# [2.218824, 2.299445], so
#   two-sided p: [.025873, .031261]; one-sided: [.012937, .015630].
#   "= .03" ([.025, .035]): fits two-sided.
#   "= .014" ([.0135, .0145]): fits only one-sided: the note.
#   "= .05" ([.045, .055]); truncated [.05, .06): no either way.
def test_r_feasible():
    r = check(r=".31", df=48, p="= .03")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == ("r two-sided",)
    assert r.methods_tried[0].recomputed == "0.02587 to 0.03127"
    assert r.inputs_tested == ("r", "df", "p")
    # The explanation shows the t that r gives.
    assert "r(48) = .31 (t from 2.218 to 2.300) gives p from" in r.explanation


def test_r_one_sided_only_carries_a_note():
    r = check(r=".31", df=48, p="= .014")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == ("r one-sided",)
    assert notes(r) == [NOTE]


def test_r_infeasible():
    r = check(r=".31", df=48, p="= .05")
    assert r.tier is Tier.INFEASIBLE
    assert r.notes == ()


def test_r_not_checkable_without_p():
    assert check(r=".31", df=48).tier is Tier.NOT_CHECKABLE


# A correlation is printed with its sign: unlike a t, whose sign only says
# which group came first, an r printed without a minus is positive. So a
# stated direction is tested against the sign as printed: r = .31 with
# "greater" (a positive correlation) gives p = .013 to .016; with "less",
# p = .984 to .987, and ".014" is flagged, with the note that the other
# direction fits. r = −.31 is the mirror image.
@pytest.mark.parametrize("value, sidedness, p, tier", [
    (".31", "greater", "= .014", Tier.FEASIBLE),
    (".31", "less", "= .986", Tier.FEASIBLE),
    (".31", "less", "= .014", Tier.INFEASIBLE),
    ("-.31", "less", "= .014", Tier.FEASIBLE),
    ("-.31", "greater", "= .014", Tier.INFEASIBLE),
])
def test_r_sign_gives_the_direction(value, sidedness, p, tier):
    r = check(r=value, df=48, p=p, sidedness=sidedness)
    assert r.tier is tier
    # A flag here (.014 against .984 to .987) also crosses .05: decision-error
    assert notes(r) == (["decision-error", OPPOSITE] if tier is Tier.INFEASIBLE else [])


# The sign does not matter two-sided: r = −.31 fits ".03" as .31 does.
def test_r_sign_does_not_matter_two_sided():
    assert check(r="−.31", df=48, p="= .03").tier is Tier.FEASIBLE


# Near 1: r(10) = .99 ([.985, .995]) gives t from 18.0 to 31.4, p below
# 1e-8: "< .001" fits. Truncated, ".99" stands for [.99, 1.00), which
# reaches t = infinity (p = 0); the check must not fail there. ".50" is
# far off either way.
def test_r_near_one():
    assert check(r=".99", df=10, p="< .001").tier is Tier.FEASIBLE
    assert check(r=".99", df=10, p="= .50").tier is Tier.INFEASIBLE


# --- Not checkable and input errors ------------------------------------------------
@pytest.mark.parametrize("kwargs", [dict(p="= .05"), dict(), dict(df=2, p="= .05"), dict(t="2.20", df=28, p="> 0")])
def test_not_checkable(kwargs):
    r = check(**kwargs)
    assert r.tier is Tier.NOT_CHECKABLE
    assert r.inputs_tested == ()
    assert r.explanation


@pytest.mark.parametrize("kwargs, message", [
    (dict(t="2.20", r=".31", df=28, p="= .05"), "only one"),
    (dict(t="2.20", chi2="7.81", df=28, p="= .05"), "only one"),
    (dict(t="2.20", p="= .05"), "df"),
    (dict(chi2="7.81", p="= .05"), "df"),
    (dict(r=".31", p="= .05"), "df"),
    (dict(t="2.20", df=0, p="= .05"), "at least 1"),
    (dict(t="2.20", df=True, p="= .05"), "whole number"),
    (dict(r=".31", df=48.0, p="= .05"), "whole number"),
    (dict(chi2="-1.5", df=2, p="= .05"), "negative"),
    (dict(r="1.00", df=48, p="= .05"), "between -1 and 1"),
    (dict(r="-1", df=48, p="= .05"), "between -1 and 1"),
    (dict(r="1.5", df=48, p="= .05"), "between -1 and 1"),
    (dict(t="2.2%", df=28, p="= .05"), "percent"),
    (dict(r="31%", df=48, p="= .05"), "percent"),
    (dict(t="2.20", df=28, p="= .05", sidedness="both"), "sidedness must be one of"),
    (dict(chi2="7.81", df=2, p="= .05", sidedness="greater"), "does not apply"),
    (dict(chi2="7.81", df=2, p="= .05", sidedness="one-sided"), "does not apply"),
])
def test_input_errors(kwargs, message):
    with pytest.raises(InputError, match=message):
        check(**kwargs)


def test_chi2_may_be_declared_two_sided():
    assert check(chi2="7.81", df=2, p="= .020", sidedness="two-sided").tier is Tier.FEASIBLE


def test_experimental():
    assert check(t="2.20", df=28, p="= .036").experimental is True


# =============================================================================
# Property: honest statistics and p, conventionally rounded, never flag; the
# one-sided note appears exactly when nothing was entered and no two-sided
# reading fits
# =============================================================================
def _rounded(x: float, rng: np.random.Generator, decimals: tuple[int, int] = (0, 4)) -> str:
    return round_float(x, int(rng.integers(*decimals)), str(rng.choice([ROUND_HALF_UP, ROUND_HALF_EVEN])))


def _check_honest(name: str, printed: str, df: int, p: float, truth: str, entered: str | None, rng) -> None:
    p_text = printed_p(p, rng)
    result = check_statistic_to_p(**{name: Reported(printed)}, df=df, p=ReportedP(p_text), sidedness=entered, ordinary_p=True)
    case = (name, printed, df, p, p_text, truth, entered)
    if vacuous(p_text):
        assert result.tier is Tier.NOT_CHECKABLE, case
        return
    assert result.tier is Tier.FEASIBLE, case
    # χ² has one reading, so it never carries the note.
    expect_note = (
        name != "chi2" and entered is None
        and one_sided_note_expected(result.methods_tried, lambda m: m == f"{name} two-sided")
    )
    assert sided_notes(result) == ([NOTE] if expect_note else []), case


def test_property_honest_t_never_flags():
    from scipy import stats

    rng = np.random.default_rng(20261217)
    for _ in range(1500):
        # A two-sample t-test from data: df = n1 + n2 - 2.
        n1, n2 = (int(x) for x in rng.integers(2, 100, size=2))
        effect = rng.choice([0.0, 0.3, 0.8])
        t = float(stats.ttest_ind(rng.normal(effect, 1, n1), rng.normal(0, 1, n2)).statistic)
        df = n1 + n2 - 2
        truth, entered = sidedness(rng)
        p = true_p(truth, t, lambda x: stats.t.sf(x, df))
        entered = stated_if_against_the_data(truth, entered, p)
        _check_honest("t", _rounded(t, rng), df, p, truth, entered, rng)


def test_property_honest_chi2_never_flags():
    from scipy import stats

    rng = np.random.default_rng(20261218)
    for _ in range(1500):
        # Pearson's χ² of an r×c table of counts: df = (r - 1)(c - 1).
        rows, cols = (int(x) for x in rng.integers(2, 5, size=2))
        table = rng.integers(1, 60, size=(rows, cols))
        chi2, p, df, _ = stats.chi2_contingency(table, correction=False)
        _check_honest("chi2", _rounded(float(chi2), rng), int(df), float(p), "two-sided", None, rng)


def test_property_honest_r_never_flags():
    from scipy import stats

    rng = np.random.default_rng(20261219)
    checked = 0
    while checked < 1500:
        # A Pearson correlation of n pairs: df = n - 2.
        n = int(rng.integers(4, 200))
        rho = float(rng.choice([0.0, 0.2, 0.5, -0.4, 0.9]))
        x = rng.normal(size=n)
        y = rho * x + math.sqrt(1 - rho**2) * rng.normal(size=n)
        r = float(stats.pearsonr(x, y).statistic)
        printed = _rounded(r, rng, (1, 4))
        if abs(float(printed)) >= 1:  # "1.00" is an input error, never printed for a correlation test
            continue
        df = n - 2
        t = r * math.sqrt(df) / math.sqrt(1 - r * r)
        truth, entered = sidedness(rng)
        p = true_p(truth, t, lambda v: stats.t.sf(v, df))
        entered = stated_if_against_the_data(truth, entered, p)
        _check_honest("r", printed, df, p, truth, entered, rng)
        checked += 1
