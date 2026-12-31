"""Tests for the regression-statistics check (catalogue check #14).

Implements Heathers (2025) §4.2.6, "Checking regression statistics"
(pp. 19-20): "the unstandardised regression coefficient (B) divided by the
standard error (SE) equals the t-value, (t) and the p-value shown should be
congruent with that t-value":

    t = (B - B0) / SE,  B0 = 0;   p = 2 tail(|t|) two-sided,
                                  tail(t) one-sided (greater: B > 0), tail(-t) (less)

The book gives the formula only, with no worked example, so every example
below is worked by hand (arithmetic in the comments; tails from SciPy's
norm.sf and t.sf).

A logistic model's row is often printed with the odds ratio where B would
be, so three readings of the printed coefficient are tried:

    coefficient = B:                        |t| = |B| / SE
    coefficient = OR, SE of ln OR:          |t| = |ln OR| / SE
    coefficient = OR, delta-method SE       |t| = OR |ln OR| / SE
      (Stata's `logistic`: SE(OR) = OR SE(ln OR))

and p is read from z (normal) and from t, each two-sided and one-sided in
either direction (the sign of B, or of ln OR). t uses df when it is
given; without df any df is possible, so p may be anywhere between the z
tail and the t(1) tail ("t, df not given"). A statistic printed without a
sign is compared as |t|. Every printed value stands for its rounding
interval.
"""

from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP
import math

import numpy as np
import pytest
from scipy import stats

from dtacheck.checks.regression import check_regression
from dtacheck.errors import InputError
from dtacheck.reported import Reported, ReportedP
from dtacheck.result import Tier
from honest_p import one_sided_note_expected
from rounding import round_float

B = "coefficient = B"
OR = "coefficient = OR (SE of ln OR)"
DELTA = "coefficient = OR (delta-method SE)"
READINGS = [B, OR, DELTA]
NO_DF = "t, df not given"
SQUARED = "statistic = t² (Wald χ², F)"


GREATER, LESS = "one-sided (greater)", "one-sided (less)"
NOTE = "one-sided-not-stated"


def regression(coefficient=None, se=None, statistic=None, p=None, df=None, sidedness=None):
    """Every value declared, so that it is tested (tests/test_regression_declared.py: undeclared)."""
    return check_regression(
        coefficient=None if coefficient is None else Reported(coefficient),
        se=None if se is None else Reported(se),
        statistic=None if statistic is None else Reported(statistic),
        p=None if p is None else ReportedP(p),
        df=df,
        sidedness=sidedness,
        statistic_name="wald", ordinary_p=True,
    )


def notes(r):
    return [n.code for n in r.notes]


def sided_notes(r):
    """The notes about sidedness alone: an honest tiny p printed as "< .001" or
    "= .000" rightly carries the STALT note too, and a p flagged on the other
    side of .05 the decision-error note (tests/test_stalt.py,
    tests/test_decision_error.py)."""
    return [code for code in notes(r) if code not in ("p-far-below-threshold", "decision-error")]


# --- A linear regression row, all four values ------------------------------
# B = 0.52, SE = 0.21, t = 2.48, df = 96, p = .015.
#   B in [.515, .525], SE in [.205, .215], so B / SE in
#   [.515 / .215, .525 / .205] = [2.395, 2.561]: t = 2.48 fits.
#   p from the t the inputs and the reported t both allow, [2.475, 2.485]:
#     t(96) two-sided: 2 tail = [.01469, .01508], claim [.0145, .0155]: fits
#     z two-sided:     2 tail = [.01296, .01332]: no
#     one-sided (half of those, or 1 minus half, against B's sign): no
#   The OR readings: |ln .52| / .21 = 3.11, .52 |ln .52| / .21 = 1.62: no.
def test_linear_row_is_feasible():
    r = regression("0.52", "0.21", "2.48", "= .015", df=96)
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (f"{B}, t(96) two-sided",)
    assert r.inputs_tested == ("coefficient", "se", "statistic", "p", "df")
    assert r.reported == "statistic: 2.48; p: = .015"
    # three readings; statistic as |t| or t²; z and t(96); two-sided and
    # one-sided (in the data's direction: nothing was entered)
    assert len(r.methods_tried) == 3 * 2 * 2 * 2
    assert r.notes == ()


# t = 3.48 is outside [2.395, 2.561] under every reading:
#   B: [2.395, 2.561]; OR: |ln .52| / .21 = 3.11 (range [2.997, 3.237]);
#   delta: .52 |ln .52| / .21 = 1.62. No t in [3.475, 3.485].
#   Read as t², 3.48 needs |t| = 1.865: no reading gives that either
#   (B: t² in [5.74, 6.56]; OR: [8.98, 10.48]; delta: [2.47, 2.78]).
def test_statistic_that_b_over_se_does_not_give_is_infeasible():
    r = regression("0.52", "0.21", "3.48", "= .015", df=96)
    assert r.tier is Tier.INFEASIBLE
    assert r.matched == ()
    assert r.methods_tried[0].recomputed.startswith("statistic: 2.395 to 2.561")


# p = .15 is far from every reading of t = 2.48 (.013 to .015 two-sided).
def test_p_that_the_statistic_does_not_give_is_infeasible():
    r = regression("0.52", "0.21", "2.48", "= .15", df=96)
    assert r.tier is Tier.INFEASIBLE


# --- Mixed OR / log-OR reporting: each reading is the only one that fits ----
# OR = 2.10, SE = 0.31 (of ln OR), z = 2.39, p = .017:
#   ln 2.10 / .31 = .7419 / .31 = 2.393 (range [2.348, 2.440]): fits
#   B reading: 2.10 / .31 = 6.77: no;  delta: 2.10 * .7419 / .31 = 5.03: no
#   p from |z| in [2.385, 2.395]: two-sided [.01662, .01708] in [.0165, .0175].
# B = 0.74, SE = 0.31, z = 2.39, p = .017:
#   .74 / .31 = 2.387 (range [2.333, 2.443]): fits
#   |ln .74| / .31 = 0.97, .74 |ln .74| / .31 = 0.72: no
# OR = 2.10, SE = 0.65 (= 2.10 * .31, Stata's delta-method SE of the OR), z = 2.39:
#   2.10 * .7419 / .65 = 2.397 (range [2.365, 2.429]): fits
#   ln 2.10 / .65 = 1.14, 2.10 / .65 = 3.23: no
# No df is given, so "t, df not given" (z up to t(1)) fits too, two- and
# one-sided; the readings are still told apart.
@pytest.mark.parametrize("coefficient, se, reading", [
    ("2.10", "0.31", OR),
    ("0.74", "0.31", B),
    ("2.10", "0.65", DELTA),
])
def test_only_one_reading_fits(coefficient, se, reading):
    r = regression(coefficient, se, "2.39", "= .017")
    assert r.tier is Tier.FEASIBLE
    assert r.matched[0] == f"{reading}, z two-sided"
    assert all(m.startswith(reading + ",") for m in r.matched)


# Same rows, statistic only (no p): the readings alone are tried.
@pytest.mark.parametrize("coefficient, se, reading", [
    ("2.10", "0.31", OR),
    ("0.74", "0.31", B),
    ("2.10", "0.65", DELTA),
])
def test_statistic_alone_tells_the_readings_apart(coefficient, se, reading):
    r = regression(coefficient, se, "2.39")
    assert r.tier is Tier.FEASIBLE
    assert [m.method for m in r.methods_tried] == [x for b in READINGS for x in (b, f"{b}, {SQUARED}")]
    assert r.matched == (reading,)
    assert r.inputs_tested == ("coefficient", "se", "statistic")


# --- A squared statistic: SPSS's "Wald" column, or F(1, df) ------------------
# SPSS prints Wald = (B / SE)², a χ² with 1 df. B = 0.693, SE = 0.250:
#   B / SE in [.6925 / .2505, .6935 / .2495] = [2.7645, 2.7796], squared
#   [7.642, 7.726]: Wald = 7.684 fits only read as t². p = 2 tail_z(2.772)
#   = .0056, printed .006.
def test_spss_wald_chi_squared_is_read_as_t_squared():
    r = regression("0.693", "0.250", "7.684", "= .006")
    assert r.tier is Tier.FEASIBLE
    assert r.matched[0] == f"{B}, {SQUARED}, z two-sided"
    assert all(SQUARED in m for m in r.matched)


# F(1, 96) = 6.25 is t² with |t| = 2.5 (range [2.4990, 2.5010]):
# t(96) two-sided p = .0141 (range .01408 to .01415), printed .014.
# z gives .0124; read as |t| = 6.25, p is below 1e-7. Only one variant fits.
def test_f_with_one_df_is_read_as_t_squared():
    r = regression(statistic="6.25", p="= .014", df=96)
    assert r.matched == (f"{SQUARED}, t(96) two-sided",)


# A statistic printed negative cannot be a square: only |t| is read.
def test_negative_statistic_is_not_read_as_squared():
    r = regression(statistic="-6.25", p="= .014", df=96)
    assert r.tier is Tier.INFEASIBLE
    assert all(SQUARED not in m.method for m in r.methods_tried)


# A negative coefficient cannot be an odds ratio: only B is read.
def test_negative_coefficient_is_read_as_b_only():
    r = regression("-0.52", "0.21", "-2.48")
    assert [m.method for m in r.methods_tried] == [B]
    assert r.tier is Tier.FEASIBLE


# --- The sign of the statistic: one way only ---------------------------------
# t has the sign of B (SE > 0), and of ln OR under the OR readings. Some
# tables print |t|, so a statistic printed without a minus sign is never
# compared by sign. One printed negative must fit a reading that is
# negative there: B < 0, or OR < 1.
#   B = -0.52, t = 2.48: |t| compared only (a |t| table): fits.
#   B = -0.52, t = -2.48: B / SE in [-2.561, -2.395]: fits.
#   1.30 / .21 = 6.19 = t: fits; t = -6.19 needs a negative reading, but
#   B = 1.30 > 0 and ln 1.30 > 0: none.
@pytest.mark.parametrize("coefficient, statistic, tier", [
    ("-0.52", "2.48", Tier.FEASIBLE),
    ("-0.52", "−2.48", Tier.FEASIBLE),
    ("1.30", "6.19", Tier.FEASIBLE),
    ("1.30", "-6.19", Tier.INFEASIBLE),
])
def test_negative_statistic_is_compared_with_its_sign(coefficient, statistic, tier):
    assert regression(coefficient, "0.21", statistic).tier is tier


# B = 0.52, t = -2.48: B / SE is +2.48, so the sign does not fit B. Read as
# an OR, .52 < 1 and the statistic is negative, but ln .52 / .21 is in
# [-3.237, -2.997] and .52 ln .52 / .21 = -1.62: no reading gives -2.48.
# Printed -3.11, the OR reading fits.
@pytest.mark.parametrize("statistic, tier, matched", [
    ("-2.48", Tier.INFEASIBLE, ()),
    ("-3.11", Tier.FEASIBLE, (OR,)),
])
def test_negative_statistic_with_positive_b(statistic, tier, matched):
    r = regression("0.52", "0.21", statistic)
    assert r.tier is tier
    assert r.matched == matched


# --- Statistic and p without the coefficient --------------------------------
# z = 1.96: |z| in [1.955, 1.965]
#   z two-sided [.0494, .0506]; z one-sided [.0247, .0253]
#   t(10) two-sided .0784 (range .0780 to .0789); t(10) one-sided .0392
# A one-sided p fits with the note. (With nothing entered the one-sided p
# is read in the data's direction, so 1 - .025 = .975 is not tried.)
@pytest.mark.parametrize("p, only", [
    ("= .05", ("z two-sided",)),
    ("= .025", ("z one-sided",)),
    ("= .078", ("t(10) two-sided",)),
    ("= .039", ("t(10) one-sided",)),
])
def test_statistic_and_p_each_distribution(p, only):
    r = regression(statistic="1.96", p=p, df=10)
    assert r.tier is Tier.FEASIBLE
    assert r.matched == only
    assert r.inputs_tested == ("statistic", "p", "df")
    assert notes(r) == ([] if "two-sided" in only[0] else [NOTE])


# Printed without a sign and with no coefficient, the statistic may be |t|:
# its sign, and so the direction, is open. Stated one-sided, each tail
# ("greater" and "less") holds both the small p and the opposite one
# (1 - .025 = .975), so either fits both.
@pytest.mark.parametrize("p", ["= .025", "= .975"])
def test_unsigned_statistic_leaves_the_direction_open(p):
    r = regression(statistic="1.96", p=p, df=10, sidedness="one-sided")
    assert r.matched == (f"z {GREATER}", f"z {LESS}")
    assert regression(statistic="1.96", p=p, df=10, sidedness="greater").tier is Tier.FEASIBLE


# A statistic printed negative, with no coefficient, gives the direction:
# t < 0, so "greater" (B > 0) has p = tail(t) above .5 and "less" the
# small tail. Entered as "less", .025 fits; as "greater", only .975 does.
@pytest.mark.parametrize("sidedness, p, tier", [
    ("less", "= .025", Tier.FEASIBLE),
    ("less", "= .975", Tier.INFEASIBLE),
    ("greater", "= .975", Tier.FEASIBLE),
    ("greater", "= .025", Tier.INFEASIBLE),
])
def test_negative_statistic_gives_the_direction(sidedness, p, tier):
    r = regression(statistic="-1.96", p=p, sidedness=sidedness)
    assert r.tier is tier
    # "greater" with ".025" also crosses .05 (every p .85 to .975): decision-error,
    # tested in tests/test_decision_error.py
    assert sided_notes(r) == (["fits-opposite-direction"] if tier is Tier.INFEASIBLE and sidedness in ("greater", "less") else [])


# Without df, any df is possible. t = 2.50 from a model with 13 residual df:
# two-sided p = 2 tail_t(13)(2.50) = .0266, printed .027. z alone gives
# .0124 two-sided, .0062 one-sided: no. "t, df not given", two-sided, spans
# z's 2 tail(2.505) = .0122 to t(1)'s 2 tail(2.495) = .2428: fits.
# One-sided in B's direction (greater) it spans .0061 to .1214: fits too.
def test_without_df_any_df_is_possible():
    r = regression("1.00", "0.40", "2.50", "= .027")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (f"{B}, {NO_DF} two-sided", f"{B}, {NO_DF} one-sided")
    assert r.notes == ()
    assert regression(statistic="2.50", p="= .027").tier is Tier.FEASIBLE


# Without df, p below the z tail still fits nothing: |z| in [2.495, 2.505]
# gives at least .0061 (z one-sided), and read as t², |t| = 1.58 gives
# more; "= .001" claims [.0005, .0015].
def test_without_df_p_below_z_is_infeasible():
    r = regression(statistic="2.50", p="= .001")
    assert r.tier is Tier.INFEASIBLE
    assert r.notes == ()
    distributions = ["z two-sided", "z one-sided", f"{NO_DF} two-sided", f"{NO_DF} one-sided"]
    assert [m.method for m in r.methods_tried] == distributions + [f"{SQUARED}, {d}" for d in distributions]


def test_statistic_and_p_that_disagree_is_infeasible():
    # z = 1.96 gives at least .0247 (z one-sided); p = .01 claims [.005, .015].
    r = regression(statistic="1.96", p="= .01", df=10)
    assert r.tier is Tier.INFEASIBLE
    assert r.reported_interval == "p: 0.005 to 0.015"


# A coefficient without its SE says nothing about t: it is not tested.
def test_coefficient_without_se_is_set_aside():
    r = regression(coefficient="0.52", statistic="1.96", p="= .05")
    assert r.tier is Tier.FEASIBLE
    assert r.inputs_tested == ("statistic", "p")
    assert "without its SE" in r.explanation


# --- Coefficient, SE and p, no statistic ------------------------------------
# B / SE in [2.395, 2.561] (above): t(96) two-sided p from .0120 to .0185,
# so p = .015 fits. p = .03 fits no reading: B gives .0104 to .0185
# two-sided (z or t(96)) and half that one-sided; OR gives |t| from 3.00
# (p below .003); delta gives .52 |ln .52| / .21 in [1.573, 1.667], p from
# .095 two-sided and from .048 one-sided. (p = .05 would fit the delta
# reading, one-sided.)
@pytest.mark.parametrize("p, tier", [("= .015", Tier.FEASIBLE), ("= .03", Tier.INFEASIBLE), ("< .05", Tier.FEASIBLE)])
def test_coefficient_se_and_p(p, tier):
    r = regression("0.52", "0.21", p=p, df=96)
    assert r.tier is tier
    assert r.inputs_tested == ("coefficient", "se", "p", "df")


# --- Sidedness (ticket 23) --------------------------------------------------
# B = 0.52, SE = 0.21, df = 96, no statistic: B / SE in [2.395, 2.561],
#   t(96) two-sided p .0120 to .0185;
#   one-sided in the data's direction (here greater, B > 0, p = tail(t)):
#   .0060 to .0093; stated "less" (p = tail(-t) = 1 - tail(t)), the
#   opposite tail: .9907 to .9940.
# (a) ".015" fits two-sided: no note. (b) ".008" fits only one-sided:
# note, FEASIBLE. (c) ".992", the opposite tail, is not tried with nothing
# entered (as the book reads p): flagged, no note.
# (f) ".30" fits no reading (B as above; as an OR, |t| >= 3.00 gives p
# below .003 or above .997; the delta reading, t in [-1.667, -1.573],
# gives two-sided .095 to .116 and one-sided .048 to .058 or .942 to
# .952): flagged, no note.
ROW = ("0.52", "0.21")


@pytest.mark.parametrize("p, tier, note", [
    ("= .015", Tier.FEASIBLE, []),
    ("= .008", Tier.FEASIBLE, [NOTE]),
    ("= .992", Tier.INFEASIBLE, []),
    ("= .30", Tier.INFEASIBLE, []),
])
def test_sidedness_not_given(p, tier, note):
    r = regression(*ROW, p=p, df=96)
    assert r.tier is tier
    assert notes(r) == note


# (d) Declared two-sided: ".008" fits only one-sided, so it is flagged.
# (e) The direction is B's sign: B > 0, so "greater" gives .008 and "less"
# the opposite tail, .992. Entered against the paper's ordering, it flags.
@pytest.mark.parametrize("sidedness, p, tier", [
    ("two-sided", "= .015", Tier.FEASIBLE),
    ("two-sided", "= .008", Tier.INFEASIBLE),
    ("one-sided", "= .008", Tier.FEASIBLE),
    ("one-sided", "= .992", Tier.FEASIBLE),
    ("one-sided", "= .015", Tier.INFEASIBLE),
    ("greater", "= .008", Tier.FEASIBLE),
    ("greater", "= .992", Tier.INFEASIBLE),
    ("less", "= .992", Tier.FEASIBLE),
    ("less", "= .008", Tier.INFEASIBLE),
])
def test_declared_sidedness(sidedness, p, tier):
    r = regression(*ROW, p=p, df=96, sidedness=sidedness)
    assert r.tier is tier
    assert notes(r) == (["fits-opposite-direction"] if tier is Tier.INFEASIBLE and sidedness in ("greater", "less") else [])


# For an odds ratio the direction is OR > 1 (ln OR > 0): OR = 0.48 with
# SE(ln OR) = 0.21 gives ln .48 / .21 = -3.495 (range -3.56 to -3.43), so
# "less" gives the small tail and "greater" the opposite one.
def test_odds_ratio_direction():
    assert regression("0.48", "0.21", p="< .001", sidedness="less").tier is Tier.FEASIBLE
    assert regression("0.48", "0.21", p="> .99", sidedness="greater").tier is Tier.FEASIBLE
    assert regression("0.48", "0.21", p="< .001", sidedness="greater").tier is Tier.INFEASIBLE


# --- Truncation -------------------------------------------------------------
# B = -0.52, SE = 0.21, t = -2.58: B / SE is in [-2.561, -2.395] rounded,
# and "-2.58" claims [-2.585, -2.575]. Truncated, B in (-.53, -.515] and SE
# in [.205, .22), so B / SE reaches -.53 / .205 = -2.585, and "-2.58"
# truncated claims (-2.59, -2.575]: they meet only if truncated. (Printed
# negative, so it is not read as t²; B < 0, so no OR reading.)
def test_fits_only_if_truncated():
    r = regression("-0.52", "0.21", "-2.58")
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert r.matched == (B,)


# An SE printed as 0.00 may be tiny: any statistic fits.
def test_se_printed_zero_allows_any_statistic():
    assert regression("0.52", "0.00", "250.0").tier is Tier.FEASIBLE


# --- Not checkable ----------------------------------------------------------
@pytest.mark.parametrize("values", [
    {},
    {"coefficient": "0.52"},
    {"coefficient": "0.52", "se": "0.21"},
    {"coefficient": "0.52", "statistic": "2.48"},
    {"se": "0.21", "p": "= .015"},
    {"coefficient": "0.52", "p": "= .015"},
    {"statistic": "2.48"},
    {"p": "= .015", "df": 96},
    {"statistic": "2.48", "p": "≥ 0"},  # a p claim every p meets
])
def test_fewer_than_two_related_values_is_not_checkable(values):
    r = regression(**values)
    assert r.tier is Tier.NOT_CHECKABLE
    assert r.matched == ()


@pytest.mark.parametrize("change, message", [
    (dict(se=Reported("-0.21")), "negative"),
    (dict(se=Reported("21%")), "percent"),
    (dict(coefficient=Reported("52%")), "percent"),
    (dict(statistic=Reported("2%")), "percent"),
    (dict(df=0), "df"),
    (dict(df=9.5), "whole number"),
    (dict(df=True), "whole number"),
    (dict(sidedness="positive"), "sidedness must be one of"),
])
def test_input_errors(change, message):
    kwargs = dict(coefficient=Reported("0.52"), se=Reported("0.21"), statistic=Reported("2.48"), p=ReportedP(".015"))
    kwargs.update(change)
    with pytest.raises(InputError, match=message):
        check_regression(**kwargs)


def test_experimental():
    assert regression("0.52", "0.21", "2.48").experimental is True


# =============================================================================
# Property: honest rows (p two-sided or one-sided in either direction of B,
# sidedness entered or not), conventionally rounded, never flag; the note
# appears exactly when nothing was entered and no two-sided reading fits
# =============================================================================
def _printed_p(p: float, decimals: int, mode: str, rng: np.random.Generator) -> str:
    rounded = round_float(p, decimals, mode)
    forms = [f"= {rounded}", f"p = {rounded}"]
    below = [b for b in ("0.001", "0.01", "0.05") if p < float(b)]
    if below:
        forms.append(f"< {below[0]}")
    if p >= 0.05:
        forms.append("n.s.")
    return forms[int(rng.integers(len(forms)))]


def _sidedness(rng: np.random.Generator) -> tuple[str, str | None]:
    """The test the authors ran (two-sided, greater or less) and what the
    researcher enters: nothing, or a statement true of that test."""
    truth = str(rng.choice(["two-sided", "greater", "less"]))
    statements = [None, "two-sided"] if truth == "two-sided" else [None, "one-sided", truth]
    return truth, statements[int(rng.integers(len(statements)))]


def test_property_honest_rows_never_flag():
    rng = np.random.default_rng(20261215)
    names = ("coefficient", "se", "statistic", "p")
    for _ in range(2000):
        b = float(rng.normal(0.0, 1.5))
        se_b = float(rng.lognormal(-1.0, 1.0))
        df = int(rng.integers(3, 500)) if rng.integers(2) else None
        stat = b / se_b
        dist = stats.norm if df is None or rng.integers(2) else stats.t(df)
        truth, entered = _sidedness(rng)  # the direction is B's sign
        if truth == "two-sided":
            p_value = min(1.0, 2 * float(dist.sf(abs(stat))))
        else:
            p_value = float(dist.sf(stat if truth == "greater" else -stat))
        if entered is None and truth != "two-sided" and p_value > 0.5:
            entered = truth  # a test against the data is tried only when stated (an honest paper says)
        reading = int(rng.integers(3))  # B, OR with SE of ln OR, OR with delta SE
        coefficient, se = b, se_b
        if reading:
            coefficient = math.exp(b)
            se = se_b * coefficient if reading == 2 else se_b
        mode = rng.choice([ROUND_HALF_UP, ROUND_HALF_EVEN])
        printed = {
            "coefficient": round_float(coefficient, int(rng.integers(1, 4)), mode),
            "se": round_float(se, int(rng.integers(1, 4)), mode),
            # a quarter print t² (SPSS's Wald χ², an F(1, df)), a quarter |t|
            "statistic": round_float(
                [stat * stat, abs(stat), stat, stat][int(rng.integers(4))], int(rng.integers(1, 4)), mode
            ),
            "p": _printed_p(p_value, int(rng.integers(1, 5)), mode, rng),
        }
        given = [n for n in names if rng.integers(4)]  # each value printed 3 times in 4
        values = {n: printed[n] for n in given}
        df_given = df if rng.integers(2) else None  # df often left out
        r = regression(**values, df=df_given, sidedness=entered)
        case = (values, df, reading, truth, entered, b, se_b)
        assert r.tier is not Tier.INFEASIBLE, case
        expect_note = (
            "p" in r.inputs_tested and entered is None and r.tier is not Tier.NOT_CHECKABLE
            and one_sided_note_expected(r.methods_tried, lambda m: m.endswith("two-sided"))
        )
        assert sided_notes(r) == ([NOTE] if expect_note else []), case
        # Entered the wrong way round: flagged only with the note
        # that the other direction fits.
        if truth != "two-sided":
            wrong = "less" if truth == "greater" else "greater"
            flipped = regression(**values, df=df_given, sidedness=wrong)
            assert flipped.tier is not Tier.INFEASIBLE or sided_notes(flipped) == ["fits-opposite-direction"], case


# --- A stated direction against the data -----------------------------------
# The odds-ratio case above: OR = 0.48 points to "less". "p < .001" entered
# as "greater" is flagged, with a note that the other direction fits.
def test_stated_direction_against_the_data():
    r = regression("0.48", "0.21", p="< .001", sidedness="greater")
    assert r.tier is Tier.INFEASIBLE
    assert notes(r) == ["fits-opposite-direction"]
    assert regression("0.48", "0.21", p="< .001", sidedness="less").notes == ()
