"""Tests for the simple-numerical-error checks (catalogue check #3).

Implements Heathers (2025) §4.1.1–4.1.2: percentages of mutually exclusive
categories must be able to sum to 100%, and a five-number summary
(min, Q1, median, Q3, max) must be in order.

Each hand example is worked out in the comment above it. The book's own
examples come first; the rest are invented.
"""

import random
from fractions import Fraction

import pytest

from dtacheck.checks.simple_errors import check_percentage_sum, check_summary_order
from dtacheck.errors import InputError
from dtacheck.reported import Reported
from dtacheck.result import Tier


def pcts(*texts: str) -> list[Reported]:
    return [Reported(t, percent=True) for t in texts]


# =============================================================================
# Percentage sum (§4.1.1)
# =============================================================================

# --- Book example, §4.1.1 Summation --------------------------------------------
# Khadilkar et al. (2024), as quoted in Heathers (2025) §4.1.1: "203
# participants ... 99 boys (48.8 %) and 104 girls (52.2 %)". 48.8 + 52.2 =
# 101. One decimal each, so the true sum is in [48.75 + 52.15, 48.85 + 52.25]
# = [100.9%, 101.1%], and even truncated it is in [101.0%, 101.2%).
# The book's correction: girls = 104/203 = 51.23...% -> 51.2%, and boys
# 99/203 = 48.77...% -> 48.8%, sum in [99.9%, 100.1%].
def test_book_summation_example():
    r = check_percentage_sum(percentages=pcts("48.8", "52.2"), mutually_exclusive=True)
    assert r.tier is Tier.INFEASIBLE
    assert (r.sum_low, r.sum_high) == ("100.9%", "101.1%")
    fixed = check_percentage_sum(percentages=pcts("48.8", "51.2"), mutually_exclusive=True)
    assert fixed.tier is Tier.FEASIBLE


# --- Hand example 1: a breakdown that cannot add up ---------------------------
# 40% + 40% + 25%, each printed to whole percent. Each true value lies within
# half a percent of the printed one, so the true sum lies in
# [39.5 + 39.5 + 24.5, 40.5 + 40.5 + 25.5] = [103.5%, 106.5%]. 100% is outside.
def test_sum_far_from_100_is_infeasible():
    r = check_percentage_sum(percentages=pcts("40", "40", "25"), mutually_exclusive=True)
    assert r.tier is Tier.INFEASIBLE
    assert (r.sum_low, r.sum_high) == ("103.5%", "106.5%")
    assert r.target == "100%"


# --- Hand example 2: rounding explains a sum that is not 100 -------------------
# 33.3% three times sums to 99.9%. True sum in
# [3 * 33.25, 3 * 33.35] = [99.75%, 100.05%], which contains 100%.
def test_rounding_explains_sum_below_100():
    r = check_percentage_sum(percentages=pcts("33.3", "33.3", "33.3"), mutually_exclusive=True)
    assert r.tier is Tier.FEASIBLE
    assert (r.sum_low, r.sum_high) == ("99.75%", "100.05%")


# --- Hand example 3: many small categories add a lot of slack ------------------
# 50% + 50% + 1% = 101%. True sum in [49.5 + 49.5 + 0.5, 50.5 + 50.5 + 1.5]
# = [99.5%, 102.5%]. Feasible: e.g. 49.6%, 49.6%, 0.8% (n = 125: 62, 62, 1).
def test_sum_above_100_can_be_feasible():
    r = check_percentage_sum(percentages=pcts("50", "50", "1"), mutually_exclusive=True)
    assert r.tier is Tier.FEASIBLE


# --- Hand example 4: an exact half never flags ---------------------------------
# True shares 12.5% and 87.5%, rounded half-down to whole percent, print as
# "12%" and "87%". True sum in [11.5 + 86.5, 12.5 + 87.5] = [98%, 100%]:
# 100% sits on the closed end, so it is feasible.
def test_exact_half_on_boundary_is_feasible():
    r = check_percentage_sum(percentages=pcts("12", "87"), mutually_exclusive=True)
    assert r.tier is Tier.FEASIBLE
    assert r.sum_high == "100%"


# --- Hand example 5: fits only if the values were truncated --------------------
# True shares 33.9%, 33.9%, 32.2% truncated to whole percent are 33, 33, 32
# (sum 98). Rounded, the true sum is in [32.5 + 32.5 + 31.5, 33.5 + 33.5 +
# 32.5] = [96.5%, 99.5%], so 100% does not fit. Truncated, each true value is
# in [v, v + 1), so the sum is in [98%, 101%), which contains 100%: tier 2.
def test_truncation_only_is_tier_two():
    r = check_percentage_sum(percentages=pcts("33", "33", "32"), mutually_exclusive=True)
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert (r.sum_low, r.sum_high) == ("96.5%", "99.5%")


# --- Hand example 6: printed precision is a claim ------------------------------
# 60.0% + 39.0% = 99.0%. One decimal each, so the true sum is in
# [59.95 + 38.95, 60.05 + 39.05] = [98.9%, 99.1%]. Even truncated it is in
# [99.0%, 99.2%). Printed as "60" and "39", the same values would be
# feasible: [98%, 100%].
def test_decimals_make_the_test_stricter():
    strict = check_percentage_sum(percentages=pcts("60.0", "39.0"), mutually_exclusive=True)
    assert strict.tier is Tier.INFEASIBLE
    loose = check_percentage_sum(percentages=pcts("60", "39"), mutually_exclusive=True)
    assert loose.tier is Tier.FEASIBLE


# --- Hand example 7: proportions and percent signs are the same claim ----------
# ".40", ".40", ".25" are the proportions of example 1; "40%" carries its own
# sign. Same impossible sum.
def test_proportion_and_percent_sign_forms():
    for values in ([".40", ".40", ".25"], ["40%", "40%", "25%"]):
        r = check_percentage_sum(percentages=[Reported(v) for v in values], mutually_exclusive=True)
        assert r.tier is Tier.INFEASIBLE, values


# --- Hand example 7b: a share cannot exceed 100% or fall below 0% ---------------
# "0%", "0%", "101%". Ignoring bounds, the true sum could be in
# [-0.5 + -0.5 + 100.5, 0.5 + 0.5 + 101.5] = [99.5%, 102.5%]. But a share is
# never below 0% or above 100%, and "101%" needs a true share of at least
# 100.5%. No set of true shares fits.
def test_share_above_100_percent_is_infeasible():
    r = check_percentage_sum(percentages=pcts("0", "0", "101"), mutually_exclusive=True)
    assert r.tier is Tier.INFEASIBLE


# --- Not checkable ----------------------------------------------------------------
# Without the declaration the categories might be a multi-response item
# ("which symptoms did you have?"), which can legitimately sum to more than
# 100%. The check never guesses.
def test_without_declaration_is_not_checkable():
    r = check_percentage_sum(percentages=pcts("40", "40", "25"))
    assert r.tier is Tier.NOT_CHECKABLE
    assert "mutually exclusive" in r.explanation
    assert r.inputs_tested == ()


def test_fewer_than_two_categories_is_not_checkable():
    r = check_percentage_sum(percentages=pcts("40"), mutually_exclusive=True)
    assert r.tier is Tier.NOT_CHECKABLE


def test_common_result_part():
    r = check_percentage_sum(percentages=pcts("50", "50"), mutually_exclusive=True)
    assert r.experimental is True
    assert r.inputs_tested == ("percentages",)
    assert r.explanation


# --- Input errors are not findings ---------------------------------------------
# A negative share is a typing mistake. A share above 1 without a percent sign
# is almost certainly a percentage typed without "%" or --percent: reading it
# as a proportion would flag an honest breakdown, so it is refused.
@pytest.mark.parametrize("values", [["-5%", "105%"], ["40", "60"]])
def test_bad_shares_raise(values):
    with pytest.raises(InputError):
        check_percentage_sum(percentages=[Reported(v) for v in values], mutually_exclusive=True)


# =============================================================================
# Five-number-summary order (§4.1.2)
# =============================================================================

# --- Book example, §4.1.2 Consistency ------------------------------------------
# Alalfy et al. (2018), as quoted in Heathers (2025) §4.1.2: only women with
# "BMI >30" were included, yet Table 2 gives "BMI: range 23.0–45.0, ...,
# median=34.0". The summary is in order (23.0 <= 34.0 <= 45.0); the flag is
# the stated limit. A minimum printed as "23.0" means a true minimum in
# [22.95, 23.05], always below 30, whatever the rounding.
def test_book_consistency_example():
    summary = dict(minimum=Reported("23.0"), median=Reported("34.0"), maximum=Reported("45.0"))
    assert check_summary_order(**summary).tier is Tier.FEASIBLE
    r = check_summary_order(lower_bound=Reported("30"), **summary)
    assert r.tier is Tier.INFEASIBLE
    assert r.out_of_order == ["lower_bound 30 > minimum 23.0"]
    assert r.inputs_tested == ("lower_bound", "minimum", "median", "maximum")


# --- Hand example 7c: limits are exact, and "> 30" is tested as ">= 30" -----------
# A stated limit is not a rounded value: "30" means exactly 30.
# Minimum "29.6": true minimum in [29.55, 29.65], below 30. Infeasible (had the
# limit been read as a rounded [29.5, 30.5], this would have passed).
# Minimum "30": true minimum in [29.5, 30.5], e.g. 30.2 satisfies "> 30". A
# strict "> 30" and an inclusive ">= 30" are both tested as ">= 30", which
# never flags more than the paper's own wording would.
def test_limits_are_exact_and_inclusive():
    below = check_summary_order(lower_bound=Reported("30"), minimum=Reported("29.6"))
    assert below.tier is Tier.INFEASIBLE
    at = check_summary_order(lower_bound=Reported("30"), minimum=Reported("30"))
    assert at.tier is Tier.FEASIBLE


# --- Hand example 7d: an upper limit, against any summary value -------------------
# Ages 18-65 eligible, median age printed "67": true median >= 66.5 > 65.
# The maximum need not be reported for the median to break the limit.
def test_upper_limit_against_median():
    r = check_summary_order(upper_bound=Reported("65"), median=Reported("67"))
    assert r.tier is Tier.INFEASIBLE
    assert r.out_of_order == ["median 67 > upper_bound 65"]


# --- Hand example 7e: truncation and limits ----------------------------------------
# Upper limit 65, maximum printed "65" with truncation allowed: true maximum in
# [64.5, 65.5] rounded, so it fits (e.g. 65.0). Feasible, not tier 2.
# Lower limit 30, minimum printed "29": rounded [28.5, 29.5], truncated
# [29, 30): neither reaches 30. Infeasible: truncation never lifts a value
# printed below the limit up to it.
def test_limits_with_truncation():
    assert check_summary_order(upper_bound=Reported("65"), maximum=Reported("65")).tier is Tier.FEASIBLE
    assert check_summary_order(lower_bound=Reported("30"), minimum=Reported("29")).tier is Tier.INFEASIBLE


def test_limits_alone_are_not_checkable():
    r = check_summary_order(lower_bound=Reported("18"), upper_bound=Reported("65"))
    assert r.tier is Tier.NOT_CHECKABLE


def test_contradictory_limits_raise():
    with pytest.raises(InputError):
        check_summary_order(lower_bound=Reported("65"), upper_bound=Reported("18"), median=Reported("40"))


# --- Hand example 8: median above Q3 --------------------------------------------
# Median 42, Q3 40, both whole numbers. True median >= 41.5 and true
# Q3 <= 40.5, so median > Q3 whatever the rounding.
def test_median_above_q3_is_infeasible():
    r = check_summary_order(
        minimum=Reported("18"), q1=Reported("30"), median=Reported("42"),
        q3=Reported("40"), maximum=Reported("80"),
    )
    assert r.tier is Tier.INFEASIBLE
    assert r.out_of_order == ["median 42 > q3 40"]


# --- Hand example 9: in order, with a tie ----------------------------------------
# Q1 = median = 3 happens with lumpy data (e.g. a 1–5 rating scale). Ties are
# allowed.
def test_in_order_with_tie_is_feasible():
    r = check_summary_order(
        minimum=Reported("1"), q1=Reported("3"), median=Reported("3"),
        q3=Reported("4"), maximum=Reported("5"),
    )
    assert r.tier is Tier.FEASIBLE
    assert r.out_of_order == []
    assert r.inputs_tested == ("minimum", "q1", "median", "q3", "maximum")


# --- Hand example 10: only the values supplied are tested -------------------------
# Min 2.5 and max 2.4 alone: true min >= 2.45 and true max <= 2.45. They can
# only meet at exactly 2.45, which is an exact half (rounded up for the min,
# down for the max), so it is not flagged.
# Min 2.6 and max 2.4: true min >= 2.55 > 2.45 >= true max. Infeasible.
def test_subset_and_exact_half():
    tie = check_summary_order(minimum=Reported("2.5"), maximum=Reported("2.4"))
    assert tie.tier is Tier.FEASIBLE
    assert tie.inputs_tested == ("minimum", "maximum")
    bad = check_summary_order(minimum=Reported("2.6"), maximum=Reported("2.4"))
    assert bad.tier is Tier.INFEASIBLE
    assert bad.out_of_order == ["minimum 2.6 > maximum 2.4"]


# --- Hand example 11: different precisions ----------------------------------------
# Median "5" (one unit: [4.5, 5.5]) and Q3 "4.9" ([4.85, 4.95]). A true median
# of 4.6 and Q3 of 4.9 are in order, so this is feasible even though 5 > 4.9.
def test_different_precisions_feasible():
    r = check_summary_order(median=Reported("5"), q3=Reported("4.9"))
    assert r.tier is Tier.FEASIBLE


# --- Hand example 12: fits only if a value was truncated --------------------------
# Median "10.6" (one decimal) and Q3 "10" (whole number).
# Rounded: median in [10.55, 10.65], Q3 in [9.5, 10.5]. 10.55 > 10.5, so the
# median is above Q3 under any conventional rounding.
# Truncated, Q3 is in [10, 11): a true Q3 of 10.7 printed as "10" is at or
# above a true median of 10.6. Fits only with truncation: tier 2.
# (At equal precision this cannot happen: a gap of one unit is an exact-half
# tie, so feasible, and truncation never closes a gap of two units.)
def test_truncation_only_is_tier_two_order():
    r = check_summary_order(median=Reported("10.6"), q3=Reported("10"))
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert r.out_of_order == ["median 10.6 > q3 10"]


def test_fewer_than_two_values_is_not_checkable():
    assert check_summary_order(median=Reported("5")).tier is Tier.NOT_CHECKABLE
    assert check_summary_order().tier is Tier.NOT_CHECKABLE


def test_order_is_experimental():
    assert check_summary_order(minimum=Reported("1"), maximum=Reported("2")).experimental is True


# =============================================================================
# Property: honestly computed, conventionally rounded values never flag
# =============================================================================
def _round_half_up(x: Fraction, decimals: int) -> str:
    scale = 10**decimals
    q = (x * scale * 2 + 1) // 2  # floor(x*scale + 0.5)
    s = str(q).rjust(decimals + 1, "0")
    return s if decimals == 0 else f"{s[:-decimals]}.{s[-decimals:]}"


def test_property_percentage_sum_no_false_flags():
    rng = random.Random(20261213)
    for _ in range(500):
        k = rng.randint(2, 8)
        counts = [rng.randint(0, 60) for _ in range(k)]
        if not sum(counts):
            counts[0] = 1
        n = sum(counts)
        shown = [_round_half_up(Fraction(100 * c, n), rng.choice([0, 1, 2])) for c in counts]
        r = check_percentage_sum(percentages=pcts(*shown), mutually_exclusive=True)
        assert r.tier is Tier.FEASIBLE, (counts, shown)


def test_property_summary_order_no_false_flags():
    rng = random.Random(20261214)
    names = ("minimum", "q1", "median", "q3", "maximum")
    for _ in range(500):
        data = sorted(Fraction(rng.randint(-500, 500), rng.choice([1, 3, 7])) for _ in range(rng.randint(1, 40)))
        n = len(data)
        # Any quantile definition gives values in sorted order; use the
        # nearest-rank one, and the midpoint for an even-n median.
        q = lambda p: data[min(n - 1, int(p * n))]  # noqa: E731
        true = (data[0], q(0.25), (data[(n - 1) // 2] + data[n // 2]) / 2, q(0.75), data[-1])
        kwargs = {}
        for name, value in zip(names, true):
            if rng.random() < 0.8:
                sign = "-" if value < 0 else ""
                kwargs[name] = Reported(sign + _round_half_up(abs(value), rng.choice([0, 1, 2])))
        # Stated limits the honest data respects (an exact value at or beyond
        # the true extreme), sometimes equal to it.
        if rng.random() < 0.5:
            kwargs["lower_bound"] = Reported(str(int(data[0]) - rng.choice([0, 1, 5]) - (data[0] < 0)))
        if rng.random() < 0.5:
            kwargs["upper_bound"] = Reported(str(int(data[-1]) + rng.choice([1, 5]) + (data[-1] > 0)))
        r = check_summary_order(**kwargs)
        assert r.tier in (Tier.FEASIBLE, Tier.NOT_CHECKABLE), (true, kwargs)
