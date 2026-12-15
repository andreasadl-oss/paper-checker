"""Tests for GRIM (catalogue check #7).

Implements Heathers (2025) §4.4.1, "Assessing means": a mean of n whole
numbers is a whole number divided by n, so many printed decimals cannot be
such a mean. With a scale of `items` integer-scored items whose responses
are averaged into each participant's score, the sample mean is (sum of all
n * items responses) / (n * items), so the grain is 1/N with N = n * items.

The rule, worked out once for every example below. A printed mean v with
unit u (one unit in its last decimal) stands for the closed interval
[v - u/2, v + u/2] (exact halves accepted, whichever way they were rounded).
The mean is possible if some whole number k has k/N in that interval:

    ceil((v - u/2) * N) <= floor((v + u/2) * N).

It fits only if truncated (tier 2) if some k/N lies in [v, v + u) (for
v >= 0) but none in the closed interval. If N * u >= 1, the grain is no
coarser than the printed precision and every printed mean is possible:
GRIM can test nothing (NOT_CHECKABLE).

Page numbers are the printed pages of the Zenodo PDF, checked against the
rendered pages. No slips in this section, but the book's `grim()` calls
no longer run in scrutiny 1.0.0 (docs/book-errata.md, entry 11).
"""

import random
from fractions import Fraction

import pytest

from dtacheck.checks.grim import check_grim
from dtacheck.errors import InputError
from dtacheck.reported import Reported
from dtacheck.result import Tier


def grim(mean: str, n: int, items: int = 1, integer_data: bool = True):
    return check_grim(mean=Reported(mean), n=n, items=items, integer_data=integer_data)


# --- Book example, §4.4.1, p. 21 ---------------------------------------------------
# 30 people answer one 1-7 item in whole numbers; the paper reports 3.51.
# N = 30, u = .01: interval [3.505, 3.515], times 30 = [105.15, 105.45]:
# no whole number. The book: "it is possible for the answer to be 3.5 or
# 3.53, but not 3.51": 105/30 = 3.5, 106/30 = 3.5333...
# Truncated: [3.505, 3.52) * 30 = [105.15, 105.6): still none.
def test_book_example_3_51_with_n_30_is_infeasible():
    r = grim("3.51", 30)
    assert r.tier is Tier.INFEASIBLE
    assert r.reported_mean == "3.51"
    assert r.granularity == "1/30"
    assert r.nearest_below == "105/30 = 3.5"
    assert r.nearest_above == "106/30 ≈ 3.5333"
    assert r.inputs_tested == ("mean", "n", "items")


# The book then asks whether the denominator is really 30 (p. 21).
# n = 29: [3.505, 3.515] * 29 = [101.645, 101.935]: none. 101/29 = 3.4828,
# 102/29 = 3.5172. The book: "102/29 would round to 3.52 ... if that was the
# solution, the authors would have failed to round correctly". Truncated,
# [3.505, 3.52) * 29 = [101.645, 102.08) holds 102: 3.5172 truncates to
# 3.51. That is exactly tier 2.
def test_book_example_n_29_fits_only_if_truncated():
    r = grim("3.51", 29)
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert (r.nearest_below, r.nearest_above) == ("101/29 ≈ 3.4828", "102/29 ≈ 3.5172")


# n = 28: [3.505, 3.515] * 28 = [98.14, 98.42]; truncated [98.14, 98.56):
# none. 98/28 = 3.5, 99/28 = 3.5357 (the book's figures).
def test_book_example_n_28_is_infeasible():
    r = grim("3.51", 28)
    assert r.tier is Tier.INFEASIBLE
    assert (r.nearest_below, r.nearest_above) == ("98/28 = 3.5", "99/28 ≈ 3.5357")


# --- Book example, §4.4.1, p. 22: Bauer and Francis (2021), Table 1 ------------
# An expression of concern on a since-retracted paper (ADR 0001: already
# corrected). Two rows have two decimals:
# "4.71", n = 20: [4.705, 4.715] * 20 = [94.1, 94.3]; truncated
# [4.705, 4.72) * 20 = [94.1, 94.4): none. Table: 94/20 = 4.70, "No".
# "4.71", n = 17: [4.705, 4.715] * 17 = [79.985, 80.155] holds 80:
# 80/17 = 4.70588... -> 4.71. Table: "Yes".
def test_bauer_and_francis_two_decimal_rows():
    r = grim("4.71", 20)
    assert r.tier is Tier.INFEASIBLE
    assert (r.nearest_below, r.nearest_above) == ("94/20 = 4.7", "95/20 = 4.75")
    r = grim("4.71", 17)
    assert r.tier is Tier.FEASIBLE
    assert (r.nearest_below, r.nearest_above) == ("80/17 ≈ 4.7059", "81/17 ≈ 4.7647")


# The other two rows print one decimal: "5.3" with n = 20 and n = 23. The
# table reads them as 5.30 and says "Yes". Read as printed, "5.3" is
# [5.25, 5.35], width u = .1, and the grain is 1/20 or 1/23, finer than .1
# (N * u = 2 or 2.3 >= 1): every one-decimal mean is possible with these
# n, so the "Yes" carries no information. Not checkable, not a pass
# (ADR 0012).
def test_bauer_and_francis_one_decimal_rows_cannot_be_tested():
    for n in (20, 23):
        r = grim("5.3", n)
        assert r.tier is Tier.NOT_CHECKABLE
        assert "every" in r.explanation and "decimal" in r.explanation
        assert r.inputs_tested == ()
    # The nearest means are still shown: 106/20 = 5.3 itself.
    assert grim("5.3", 20).nearest_below == "106/20 = 5.3"


# --- Book example, §4.4.2, p. 22 (the section's opening GRIM calls) --------------
# grim("5.27", n = 43) FALSE, n = 44 TRUE, n = 45 TRUE.
# n = 43: [5.265, 5.275] * 43 = [226.395, 226.825]: none (226/43 = 5.2558,
# 227/43 = 5.2791). Truncated [5.265, 5.28) * 43 = [226.395, 227.04) holds
# 227: 5.2791 truncates to 5.27. scrutiny says FALSE; we say tier 2.
# n = 44: [231.66, 232.1] holds 232: 232/44 = 5.2727.
# n = 45: [236.925, 237.375] holds 237: 237/45 = 5.2667.
def test_book_5_27_series():
    assert grim("5.27", 43).tier is Tier.UNUSUAL_ROUNDING
    assert grim("5.27", 44).tier is Tier.FEASIBLE
    assert grim("5.27", 45).tier is Tier.FEASIBLE


# --- Hand examples: items -------------------------------------------------------
# "2.45", n = 10, a single item: [2.445, 2.455] * 10 = [24.45, 24.55];
# truncated [2.45, 2.46) * 10 = [24.5, 24.6): none. Infeasible.
# Same mean from a two-item scale, averaged per participant: N = 20,
# [48.9, 49.1] holds 49: 49/20 = 2.45. Feasible.
def test_items_set_the_grain():
    assert grim("2.45", 10).tier is Tier.INFEASIBLE
    r = grim("2.45", 10, items=2)
    assert r.tier is Tier.FEASIBLE
    assert r.granularity == "1/20"
    assert r.nearest_below == r.nearest_above == "49/20 = 2.45"


# --- Hand examples: exact halves never flag ---------------------------------------
# n = 4: 9/4 = 2.25 exactly. Half-up prints "2.3", half-down or half-even
# prints "2.2". Both are accepted: [2.25, 2.35] * 4 = [9, 9.4] and
# [2.15, 2.25] * 4 = [8.6, 9] both hold 9 at their closed end.
# "2.1": [2.05, 2.15] * 4 = [8.2, 8.6]; truncated [2.1, 2.2) * 4 =
# [8.4, 8.8): none.
def test_exact_halves_never_flag():
    assert grim("2.3", 4).tier is Tier.FEASIBLE
    assert grim("2.2", 4).tier is Tier.FEASIBLE
    assert grim("2.1", 4).tier is Tier.INFEASIBLE


# --- Hand examples: negative means (e.g. a -3..3 scale) ---------------------------
# n = 3: -4/3 = -1.3333 prints "-1.33". "-1.34": [-1.345, -1.335] * 3 =
# [-4.035, -4.005]; truncated towards zero, (-1.35, -1.335] * 3 =
# (-4.05, -4.005]: none.
def test_negative_means():
    assert grim("-1.33", 3).tier is Tier.FEASIBLE
    r = grim("-1.34", 3)
    assert r.tier is Tier.INFEASIBLE
    assert (r.nearest_below, r.nearest_above) == ("-5/3 ≈ -1.6667", "-4/3 ≈ -1.3333")


# A printed integer mean: "3", n = 2, unit 1, N * u = 2 >= 1: not checkable.
# "3.0" with n = 2: grain .5 > .1, checkable; 6/2 = 3 fits.
def test_precision_decides_checkability():
    assert grim("3", 2).tier is Tier.NOT_CHECKABLE
    assert grim("3.0", 2).tier is Tier.FEASIBLE


# N * u exactly 1: n = 100, two decimals. Grain .01 equals the unit, so
# every two-decimal mean is reachable: not checkable. n = 99 is checkable.
def test_boundary_of_checkability():
    assert grim("3.51", 100).tier is Tier.NOT_CHECKABLE
    assert grim("3.51", 99).tier is not Tier.NOT_CHECKABLE


# --- The declaration guards the scope ----------------------------------------------
# Without integer_data, GRIM never runs: age, BMI and lab values are not
# integers, and on them GRIM would flag honest means.
def test_missing_integer_declaration_is_not_checkable():
    r = grim("3.51", 30, integer_data=False)
    assert r.tier is Tier.NOT_CHECKABLE
    assert r.inputs_tested == ()
    assert "integer" in r.explanation and "age" in r.explanation
    assert r.nearest_below == r.nearest_above == ""


def test_default_is_undeclared():
    r = check_grim(mean=Reported("3.51"), n=30)
    assert r.tier is Tier.NOT_CHECKABLE


def test_experimental():
    assert grim("3.51", 30).experimental is True


# --- Input errors -------------------------------------------------------------------
@pytest.mark.parametrize(
    "kwargs, message",
    [
        (dict(mean=Reported("3.51"), n=0), "at least 1"),
        (dict(mean=Reported("3.51"), n=30, items=0), "at least 1"),
        (dict(mean=Reported("3.51"), n=30.0), "whole number"),
        (dict(mean=Reported("3.51"), n=True), "whole number"),
        (dict(mean=Reported("3.51"), n=30, items=2.5), "whole number"),
        (dict(mean=Reported("35.1%"), n=30), "percent"),
    ],
)
def test_input_errors(kwargs, message):
    with pytest.raises(InputError, match=message):
        check_grim(integer_data=True, **kwargs)


# =============================================================================
# Property: honest means of integer data, conventionally rounded, never flag
# =============================================================================
def _round(x: Fraction, decimals: int, mode: str) -> str:
    """x rounded to text: half-up (away from zero) or half-even."""
    sign, x = ("-" if x < 0 else ""), abs(x)
    scaled = x * 10**decimals
    q, rem = divmod(scaled.numerator, scaled.denominator)
    if 2 * rem > scaled.denominator or (
        2 * rem == scaled.denominator and (mode == "up" or q % 2 == 1)
    ):
        q += 1
    s = str(q).rjust(decimals + 1, "0")
    text = s if decimals == 0 else f"{s[:-decimals]}.{s[-decimals:]}"
    return sign + text if q else text


def test_property_honest_means_never_flag():
    rng = random.Random(20261215)
    for _ in range(3000):
        n = rng.randint(1, 80)
        items = rng.choice([1, 1, 1, 2, 3, 5, 10])
        lo = rng.randint(-5, 3)
        hi = lo + rng.randint(1, 9)
        total = sum(rng.randint(lo, hi) for _ in range(n * items))
        mean = Fraction(total, n * items)
        text = _round(mean, rng.choice([0, 1, 2, 3]), rng.choice(["up", "even"]))
        r = grim(text, n, items)
        assert r.tier in (Tier.FEASIBLE, Tier.NOT_CHECKABLE), (text, n, items, total)
