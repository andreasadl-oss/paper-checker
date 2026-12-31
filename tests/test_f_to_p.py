"""Tests for the F-to-p conversion check (catalogue check #18).

Implements Heathers (2025) §4.2.4, "Two-way ANOVAs etc.": an N-way ANOVA
cannot be rebuilt from its summary statistics, but the conversion from the
F value and its degrees of freedom to the p-value can be checked. In R:

    pf(F, df1, df2, lower.tail = FALSE)

i.e. p is the upper tail of the F(df1, df2) distribution at F. It falls as
F rises, so a printed F, which stands for an interval of true values, gives
an interval of p: [upper tail at the top of F's interval, upper tail at
the bottom]. The check asks whether that interval meets the interval the
reported p claims:

    "= .032"  -> [.0315, .0325]  (rounded; truncated: [.032, .033))
    "= .000"  -> [0, .0005]      (below half a unit; truncated: [0, .001))
    "< .001"  -> [0, .001]
    "> .05"   -> [.05, 1]
    "n.s."    -> [.05, 1]        (not significant at the conventional .05)

The tails below were computed with SciPy (scipy.stats.f.sf, the same
function as R's pf(..., lower.tail = FALSE)) and are given to enough digits
to verify each expected tier by eye.
"""

from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP

import numpy as np
import pytest
from scipy import stats

from dtacheck.checks.f_to_p import check_f_to_p
from dtacheck.errors import InputError
from dtacheck.recompute import Fit
from dtacheck.reported import Reported, ReportedP
from dtacheck.result import Tier
from rounding import round_float


def f_to_p(f: str, df1: int, df2: int, p: str | None):
    return check_f_to_p(
        f=Reported(f), df1=df1, df2=df2, p=None if p is None else ReportedP(p), ordinary_p=True
    )


# --- Book example 1, §4.2.4 (p. 17) -------------------------------------------
# Gino and Moore (2007): "F(1,23) = 6.193, p = 0.021". The book's R line
# pf(6.193, 1, 23, lower.tail = FALSE) gives 0.02050397, which rounds to
# .021. The printed F stands for [6.1925, 6.1935], so the true p lies in
#     [tail(6.1935), tail(6.1925)] = [0.0204994..., 0.0205085...],
# which meets [.0205, .0215]. Feasible.
def test_book_example_gino_moore_is_feasible():
    r = f_to_p("6.193", 1, 23, "0.021")
    assert r.tier is Tier.FEASIBLE
    assert r.reported == "0.021"
    assert r.reported_interval == "0.0205 to 0.0215"
    # Shown to 4 significant digits, rounded outwards.
    assert r.recomputed == "0.02049 to 0.02051"
    assert r.matched == ("F upper tail",)
    assert r.inputs_tested == ("f", "df1", "df2", "p")


# The same F also allows ".020": the interval of p above straddles .0205, so
# a true F of 6.1935 (printed "6.193") gives p = 0.0204994, which rounds to
# .020. A check that used F = 6.193 as exact would wrongly flag this.
def test_book_example_rounded_f_also_allows_020():
    assert f_to_p("6.193", 1, 23, "= .020").tier is Tier.FEASIBLE


# --- Book example 2, §4.2.4 (pp. 17-18) ---------------------------------------
# The next paragraph of Gino and Moore (2007): "F(1,60) = 28.55, p < 0.0001".
# The book's R output is 1.486112e-06; over F in [28.545, 28.555] the tail
# stays near 1.49e-06, far below .0001. Feasible.
def test_book_example_below_one_ten_thousandth_is_feasible():
    r = f_to_p("28.55", 1, 60, "< 0.0001")
    assert r.tier is Tier.FEASIBLE
    assert r.reported_interval == "0 to 0.0001"


# --- One example per printed p form ------------------------------------------
# Each row is F(1,23) = 6.193 (true p 0.02050 to 0.02051, from above) with a
# different printed p. The p-value is read as the claim it makes:
#   "p = .021", "P=0.021", ".021"  -> [.0205, .0215]: meets.
#   "= 0.0205"                     -> [.02045, .02055]: meets.
#   "< .05"                        -> [0, .05]: meets.
#   "<= .05", "≤ .05"              -> [0, .055]: meets ("≤" takes the number as rounded).
#   "< .025"                       -> [0, .025]: meets.
#   "> .05"                        -> [.05, 1]: does not.
#   "≥ .05", ">= 0.05"             -> [.045, 1]: does not.
#   "n.s.", "ns", "NS"             -> [.05, 1]: does not.
#   "= .000"                       -> [0, .0005]: does not. Truncated, [0, .001): no.
#   "< .001"                       -> [0, .001]: does not.
#   "= .012"                       -> [.0115, .0125]: does not. Truncated, [.012, .013): no.
@pytest.mark.parametrize(
    "p",
    ["p = .021", "P=0.021", ".021", "= 0.0205", "< .05", "<= .05", "≤ .05", "p < .05", "< .025"],
)
def test_book_f_with_consistent_p_forms(p):
    assert f_to_p("6.193", 1, 23, p).tier is Tier.FEASIBLE


@pytest.mark.parametrize(
    "p", ["> .05", "≥ .05", ">= 0.05", "n.s.", "ns", "NS", "= .000", "< .001", "= .012"]
)
def test_book_f_with_inconsistent_p_forms(p):
    assert f_to_p("6.193", 1, 23, p).tier is Tier.INFEASIBLE


# "= .000" is the software convention for p below half a unit (.0005). The
# book's second example (p near 1.49e-06) fits it, and "< .001" as well.
@pytest.mark.parametrize("p", ["= .000", "p = 0.000", "< .001"])
def test_tiny_p_fits_000_and_below_001(p):
    assert f_to_p("28.55", 1, 60, p).tier is Tier.FEASIBLE


# F(1,23) = 4.000: F in [3.9995, 4.0005], tail in [0.057430, 0.057459].
# "> 0.05" ([.05, 1]) and "n.s." ([.05, 1]) both fit, "= .06" ([.055, .065])
# fits, "< .05" ([0, .05]) does not.
@pytest.mark.parametrize("p, tier", [
    ("> 0.05", Tier.FEASIBLE),
    ("n.s.", Tier.FEASIBLE),
    ("= .06", Tier.FEASIBLE),
    ("< .05", Tier.INFEASIBLE),
])
def test_non_significant_forms(p, tier):
    assert f_to_p("4.000", 1, 23, p).tier is tier


# "≤" and "≥" usually come from a rounded p: software prints ".001", the
# author writes "p ≤ .001". So the number after them is read as rounded:
# "≤ .001" claims [0, .0015], while "< .001" stays [0, .001].
# F(1,200) = 10.55: F in [10.545, 10.555], tail 0.0013592 to 0.0013663.
# "≤ .001" meets; "< .001" does not; "= .001" ([.0005, .0015]) meets.
@pytest.mark.parametrize("p, tier", [
    ("≤ .001", Tier.FEASIBLE),
    ("<= .001", Tier.FEASIBLE),
    ("= .001", Tier.FEASIBLE),
    ("< .001", Tier.INFEASIBLE),
])
def test_at_most_takes_a_rounded_number(p, tier):
    assert f_to_p("10.55", 1, 200, p).tier is tier


# --- Rounded inputs as intervals ------------------------------------------------
# F(1,23) printed "6" stands for [5.5, 6.5]: tail(6.5) = 0.017918,
# tail(5.5) = 0.028012. At F = 6 exactly the tail is 0.022341 (".022"), but
# "p = .027" ([.0265, .0275]) is reached by a true F near 5.6 and fits.
# "p = .029" ([.0285, .0295]) is above 0.028012; truncating F (true F in
# [6, 7), tail down to 0.014447) only lowers p, and truncating p
# ([.029, .030)) does not help either. Rounded twice, F reaches 5.45 (tail
# 0.028662), above .0285: tier 2. "p = .030" (from .02945) is out of reach:
# infeasible.
def test_rounded_f_is_an_interval():
    r = f_to_p("6", 1, 23, "= .027")
    assert r.tier is Tier.FEASIBLE
    assert r.recomputed == "0.01791 to 0.02802"
    twice = f_to_p("6", 1, 23, "= .029")
    assert twice.tier is Tier.UNUSUAL_ROUNDING
    assert "only if F or p was rounded twice" in twice.explanation
    assert f_to_p("6", 1, 23, "= .030").tier is Tier.INFEASIBLE


# --- Floating-point error leans towards feasibility ------------------------------
# With df1 = 2 the tail has a closed form: p = (d / (d + 2F))^(d/2), d = df2.
# F(2, 6) printed "4" stands for [3.5, 4.5]; at F = 4.5 (which rounds half
# to even to "4") p = (6/15)^3 = (2/5)^3 = 8/125 = .064 exactly, so
# "p < .064" is honestly met at its (closed) bound. SciPy computes that tail as
# 0.06400000000000002, one rounding error above .064; the tolerance must
# not turn that into a flag.
def test_float_error_at_a_bound_is_tolerated():
    assert f_to_p("4", 2, 6, "< .064").tier is Tier.FEASIBLE


# --- Fits only if truncated: tier 2 --------------------------------------------
# F(1,23) = 4.000, tail in [0.057430, 0.057459] (above). "p = .05" rounded
# claims [.045, .055]: no. Truncated it claims [.05, .06): yes, p = .0574
# cut to two decimals is .05. Unusual rounding, not a flag.
# "p = .04" claims [.035, .045] or truncated [.04, .05): neither. Infeasible.
def test_p_truncated_only_is_tier_two():
    r = f_to_p("4.000", 1, 23, "= .05")
    assert r.tier is Tier.UNUSUAL_ROUNDING
    [method] = r.methods_tried
    assert method.method == "F upper tail"
    assert method.fit is Fit.UNUSUAL
    assert r.matched == ("F upper tail",)
    assert f_to_p("4.000", 1, 23, "= .04").tier is Tier.INFEASIBLE


# An infeasible result shows that nothing matched, and the recomputed range
# next to the reported claim.
def test_infeasible_evidence():
    r = f_to_p("6.193", 1, 23, "= .012")
    assert r.matched == ()
    [method] = r.methods_tried
    assert method.fit is Fit.NONE
    assert (r.reported_interval, r.recomputed) == ("0.0115 to 0.0125", "0.02049 to 0.02051")
    assert "0.02049 to 0.02051" in r.explanation


# --- Not checkable ---------------------------------------------------------------
# No p, or a p claim that every p satisfies ("> 0" reads as [0, 1]; "<= 1"
# likewise): nothing is tested, and that is never a pass.
@pytest.mark.parametrize("p", [None, "> 0", "<= 1"])
def test_nothing_to_test_is_not_checkable(p):
    r = f_to_p("6.193", 1, 23, p)
    assert r.tier is Tier.NOT_CHECKABLE
    assert r.inputs_tested == ()


# --- Input errors ------------------------------------------------------------------
@pytest.mark.parametrize(
    "kwargs, message",
    [
        (dict(f="-1.2", df1=1, df2=23, p="= .5"), "negative"),
        (dict(f="6.1%", df1=1, df2=23, p="= .5"), "percent"),
        (dict(f="6.193", df1=0, df2=23, p="= .5"), "df1"),
        (dict(f="6.193", df1=1, df2=0, p="= .5"), "df2"),
        (dict(f="6.193", df1=True, df2=23, p="= .5"), "whole number"),
        (dict(f="6.193", df1=1, df2=23.0, p="= .5"), "whole number"),
    ],
)
def test_input_errors(kwargs, message):
    with pytest.raises(InputError, match=message):
        f_to_p(**kwargs)


# A p-value is a probability printed as a decimal: above 1, negative, with a
# percent sign, or not a number at all, it is refused with the text shown.
# So is a claim no p can meet ("> 1", "< 0"): a typo, never a flag.
@pytest.mark.parametrize(
    "text", ["= 1.2", "< 1.5", "-.01", "5%", "abc", "<", "p =", "> 1", "> 1.00", "< 0", "< .000"]
)
def test_p_values_that_are_not_p_values(text):
    with pytest.raises(InputError, match="p-value"):
        f_to_p("6.193", 1, 23, text)


def test_experimental():
    assert f_to_p("6.193", 1, 23, "= .021").experimental is True


# =============================================================================
# Property: F and p from real data, conventionally rounded, never flag
# =============================================================================
def _printed_p(p: float, rng: np.random.Generator) -> str:
    """p as a paper might print it, honestly, in one of the accepted forms."""
    rounded = round_float(p, int(rng.integers(1, 5)), str(rng.choice([ROUND_HALF_UP, ROUND_HALF_EVEN])))
    forms = [f"= {rounded}", f"p = {rounded}", f"≤ {rounded}", f">= {rounded}"]
    below = [t for t in ("0.001", "0.01", "0.05") if p < float(t)]
    if below:
        forms.append(f"< {below[0]}")
    if p >= 0.05:
        forms += ["n.s.", "> .05"]
    return forms[int(rng.integers(len(forms)))]


def test_property_honest_f_and_p_never_flag():
    rng = np.random.default_rng(20261214)
    for _ in range(1500):
        k = int(rng.integers(2, 9))
        sizes = rng.integers(2, 60, size=k)
        effect = rng.choice([0.0, 0.3, 1.0, 3.0])
        groups = [rng.normal(effect * i, 1.0, size=n) for i, n in enumerate(sizes)]
        f_value, p_value = stats.f_oneway(*groups)
        df1, df2 = k - 1, int(sizes.sum()) - k
        f_text = round_float(float(f_value), int(rng.integers(0, 4)), str(rng.choice([ROUND_HALF_UP, ROUND_HALF_EVEN])))
        p_text = _printed_p(float(p_value), rng)
        r = check_f_to_p(f=Reported(f_text), df1=df1, df2=df2, p=ReportedP(p_text), ordinary_p=True)
        # ">= 0.000" (a tiny p rounded to zero) allows every p: nothing to test.
        vacuous = p_text.startswith(">=") and float(p_text[2:]) == 0
        expected = Tier.NOT_CHECKABLE if vacuous else Tier.FEASIBLE
        assert r.tier is expected, (f_value, p_value, f_text, p_text, df1, df2)
