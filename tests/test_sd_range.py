"""Tests for the SD-bounded-by-range check (catalogue check #9).

Implements Heathers (2025) §4.1.5, "The 'quick' SD check": given a sample's
minimum, maximum and size n, its standard deviation cannot exceed a bound
that is "just over half the range". The check uses the exact bound, not the
rule of thumb.

The bound, worked out once for every example below. With n values in
[a, b], the sum of squared deviations is largest when every value sits at
an end: k at a and n - k at b gives k(n - k)/n * R^2 (R = b - a), largest at
k = floor(n/2). So the largest sample variance (n - 1 correction) is

    c(n) * R^2,  c(n) = floor(n/2) * ceil(n/2) / (n * (n - 1))

    n even: c = n / (4(n - 1))      (n = 20: c = 100/380 = 5/19)
    n odd:  c = (n + 1) / (4n)      (n = 3:  c = 1*2/(3*2) = 1/3)

and the largest SD is sqrt(c(n)) * R. Each printed value stands for the
interval it could have been rounded from, so the widest range is
(top of max's interval) - (bottom of min's interval), and the SD is tested
at the bottom of its own interval.
"""

import random
from fractions import Fraction
from math import isqrt

import pytest

from dtacheck.checks.sd_range import check_sd_range
from dtacheck.errors import InputError
from dtacheck.reported import Reported
from dtacheck.result import Tier
from rounding import round_fraction


def sd_range(sd: str, minimum: str, maximum: str, n: int, percent: bool = False):
    return check_sd_range(
        sd=Reported(sd, percent=percent),
        minimum=Reported(minimum, percent=percent),
        maximum=Reported(maximum, percent=percent),
        n=n,
    )


# --- Book example, §4.1.5 ----------------------------------------------------
# Heathers (2025) §4.1.5: min 10, max 20, n = 20. Ten 10s and ten 20s give
# mean 15, sum of squared deviations 20 * 5^2 = 500, sample variance
# 500/19 = 26.316 and SD sqrt(500/19) = 5.130 ("just over half the range").
# Same from the formula: c(20) * 10^2 = 5/19 * 100 = 500/19.
#
# Printed as "10" and "20", the true min is in [9.5, 10.5] and the true max
# in [19.5, 20.5], so the true range is in [9, 11] and the largest SD in
# [sqrt(5/19) * 9, sqrt(5/19) * 11] = [4.61690..., 5.64288...]. The book's
# own SD, printed "5.130", is at most 5.1305 - comfortably feasible.
# The evidence shows the bound to two decimals more than the SD was printed
# with, rounded outwards: 4.61690 (down) and 5.64289 (up).
def test_book_example_maximum_sd_is_feasible():
    r = sd_range("5.130", "10", "20", 20)
    assert r.tier is Tier.FEASIBLE
    assert r.reported_sd == "5.130"
    assert r.smallest_sd == "5.1295"
    assert r.widest_range == "11"
    assert (r.max_sd_low, r.max_sd_high) == ("4.61690", "5.64289")
    assert r.inputs_tested == ("sd", "minimum", "maximum", "n")


# Same sample, SD printed "6.5": the true SD is at least 6.45. The widest
# range is 11 (largest SD 5.643). Even if the max was truncated rather
# than rounded (true max in [20, 21), so range below 11.5 and SD below
# sqrt(5/19) * 11.5 = 5.8997...), 6.45 is out of reach.
def test_book_sample_with_too_large_sd_is_infeasible():
    r = sd_range("6.5", "10", "20", 20)
    assert r.tier is Tier.INFEASIBLE
    assert r.smallest_sd == "6.45"
    assert (r.max_sd_low, r.max_sd_high) == ("4.616", "5.643")


# --- Hand example 1: "half the range" would wrongly flag ----------------------
# Min "10.00", max "20.00", n = 20, SD "5.13". The rule of thumb says an SD
# above half the range, 5.00 (at most (20.005 - 9.995)/2 = 5.005), is
# suspicious. But the exact bound at the widest range 10.01 is
# sqrt(5/19) * 10.01 = 5.13502..., and the SD is at least 5.125: feasible.
# (Ten 10s and ten 20s give SD 5.12989..., which prints as "5.13".)
def test_exact_bound_does_not_flag_what_half_the_range_would():
    r = sd_range("5.13", "10.00", "20.00", 20)
    assert r.tier is Tier.FEASIBLE
    assert Fraction(r.smallest_sd) > Fraction("20.005") / 2 - Fraction("9.995") / 2


# Same, SD "5.15": at least 5.145 > 5.13502. Truncation widens the range
# only to 20.01 - 9.995 = 10.015, bound sqrt(5/19) * 10.015 = 5.13759...:
# still below 5.145, so no reading fits.
def test_just_above_exact_bound_is_infeasible():
    assert sd_range("5.15", "10.00", "20.00", 20).tier is Tier.INFEASIBLE


# --- Hand example 2: odd n -------------------------------------------------------
# n = 3, min "0", max "6". c(3) = 1/3. At the printed values the largest SD is
# 6 / sqrt(3) = 3.464 ({0, 0, 6}: mean 2, squares 4 + 4 + 16 = 24, / 2 = 12).
# Widest range 6.5 - (-0.5) = 7, bound 7 / sqrt(3) = 4.0414...
# SD "4": at least 3.5, feasible. SD "5": at least 4.5 > 4.0414; truncated
# max (below 7) widens the range below 7.5, bound below 4.3302: infeasible.
def test_odd_n():
    assert sd_range("4", "0", "6", 3).tier is Tier.FEASIBLE
    assert sd_range("5", "0", "6", 3).tier is Tier.INFEASIBLE


# --- Hand example 3: fits only if the maximum was truncated --------------------
# n = 2, min "0", max "10". c(2) = 1/2, largest SD = R / sqrt(2).
# Rounded: widest range 10.5 - (-0.5) = 11, bound 11/sqrt(2) = 7.7781...
# SD "8.0" is at least 7.95 > 7.7781, so no conventional reading fits.
# Truncated, the true max is in [10, 11), the range below 11.5 and the bound
# below 11.5/sqrt(2) = 8.1317...: an SD of 7.95 fits (e.g. values -0.4 and
# 10.9: SD 11.3/sqrt(2) = 7.990 -> "8.0", min rounded to "0", max truncated
# to "10"). Tier 2.
# SD "8" (one unit: at least 7.5) fits conventionally.
def test_truncation_only_is_tier_two():
    assert sd_range("8.0", "0", "10", 2).tier is Tier.UNUSUAL_ROUNDING
    assert sd_range("8", "0", "10", 2).tier is Tier.FEASIBLE


# --- Hand example 4: percent values on a common scale -----------------------------
# The bound scales with the data, so the check works on any common scale.
# "6.5%", "10%", "20%" is the "6.5" example above, read as percentages
# (all three divided by 100): same answer. With percent=True the plain
# texts are read the same way. The evidence is shown in percent, floored
# and ceiled at the same decimals as before: 4.616% and 5.643%.
def test_percent_values_on_common_scale():
    r = sd_range("6.5%", "10%", "20%", 20)
    assert r.tier is Tier.INFEASIBLE
    assert (r.max_sd_low, r.max_sd_high) == ("4.616%", "5.643%")
    assert sd_range("5.130", "10", "20", 20, percent=True).tier is Tier.FEASIBLE


# A percent on some values and not others mixes two scales: an input error.
def test_mixed_percent_raises():
    with pytest.raises(InputError, match="same scale"):
        check_sd_range(sd=Reported("5%"), minimum=Reported("10"), maximum=Reported("20"), n=20)


# --- Not checkable and input errors -----------------------------------------------
# n = 1: a sample SD (n - 1 in the denominator) does not exist, so there is
# nothing to test. Not an input error: a paper may print "SD" for n = 1, but
# that is not what this check tests.
def test_n_one_is_not_checkable():
    r = sd_range("0", "5", "5", 1)
    assert r.tier is Tier.NOT_CHECKABLE
    assert "n - 1" in r.explanation
    assert r.inputs_tested == ()


# n < 1 is not a sample size; a minimum whose rounding interval lies wholly
# above the maximum's is almost always a swapped entry (if the paper really prints it so, the summary-order
# check is the one that tests it); an SD is never negative; n must be a
# whole number.
@pytest.mark.parametrize(
    "kwargs, message",
    [
        (dict(sd="1", minimum="0", maximum="5", n=0), "at least 1"),
        (dict(sd="1", minimum="7", maximum="5", n=10), "summary-order"),
        (dict(sd="-1", minimum="0", maximum="5", n=10), "negative"),
        (dict(sd="1", minimum="0", maximum="5", n=True), "whole number"),
    ],
)
def test_input_errors(kwargs, message):
    with pytest.raises(InputError, match=message):
        sd_range(**kwargs)


# Printed at mixed precision, a min above the max can still be honest:
# "10.0" is [9.95, 10.05], "9.97" is [9.965, 9.975] (true min 9.96, true
# max 9.97). The intervals overlap, so the check runs. Widest range
# 9.975 - 9.95 = 0.025; n = 2 bound 0.025/sqrt(2) = 0.0177; SD "0.01"
# (at least 0.005) fits.
def test_mixed_precision_min_above_printed_max_is_checked():
    assert sd_range("0.01", "10.0", "9.97", 2).tier is Tier.FEASIBLE


def test_n_must_be_an_integer():
    with pytest.raises(InputError, match="whole number"):
        check_sd_range(sd=Reported("1"), minimum=Reported("0"), maximum=Reported("5"), n=10.0)


# --- Edges ---------------------------------------------------------------------------
# min = max printed "5" and "5": true range at most 5.5 - 4.5 = 1. n = 10,
# c(10) = 25/90, bound sqrt(25/90) = 0.527. SD "0" always fits (constant
# data); SD "0.5" (at least 0.45) fits too; SD "1" (at least 0.5) fits:
# 0.5 <= 0.527. SD "1.0" (at least 0.95) does not, and truncating the max
# (range below 1.5, bound below 0.79) does not help.
def test_equal_min_and_max():
    assert sd_range("0", "5", "5", 10).tier is Tier.FEASIBLE
    assert sd_range("1", "5", "5", 10).tier is Tier.FEASIBLE
    assert sd_range("1.0", "5", "5", 10).tier is Tier.INFEASIBLE


# Negative values: min "-20", max "-10", n = 20 is the book example shifted
# down by 30; the SD does not change. Truncation towards zero now widens the
# range at the minimum (true min in (-21, -19.5]): widest range below
# -9.5 - (-21) = 11.5, bound below 5.8997. SD "5.8" (at least 5.75) is above
# the rounded bound 5.6429 but below that: tier 2. "6.5" fits neither.
def test_negative_values():
    assert sd_range("5.130", "-20", "-10", 20).tier is Tier.FEASIBLE
    assert sd_range("5.8", "-20", "-10", 20).tier is Tier.UNUSUAL_ROUNDING
    assert sd_range("6.5", "-20", "-10", 20).tier is Tier.INFEASIBLE


def test_experimental():
    assert sd_range("1", "0", "5", 10).experimental is True


# =============================================================================
# Property: SDs of real datasets, conventionally rounded, never flag
# =============================================================================
def _round_sqrt_half_up(v: Fraction, decimals: int) -> str:
    """sqrt(v) rounded half-up to text, exactly.

    q = floor(sqrt(v) * s + 1/2) = floor((t + 1) / 2) with t = sqrt(4 v s^2),
    and floor((t + 1) / 2) = (floor(t) + 1) // 2.
    """
    s = 10**decimals
    y = 4 * v * s * s
    q = (isqrt(y.numerator // y.denominator) + 1) // 2
    text = str(q).rjust(decimals + 1, "0")
    return text if decimals == 0 else f"{text[:-decimals]}.{text[-decimals:]}"


def test_property_honest_sds_never_flag():
    rng = random.Random(20261214)
    for _ in range(1500):
        n = rng.randint(2, 40)
        lo, hi = sorted(Fraction(rng.randint(-500, 500), rng.choice([1, 4, 10])) for _ in range(2))
        if rng.random() < 0.4:
            # Extreme data: every value at an end, where the bound is reached.
            k = rng.choice([n // 2, (n + 1) // 2, rng.randint(1, n - 1)])
            data = [lo] * k + [hi] * (n - k)
        else:
            data = [lo, hi] + [lo + (hi - lo) * Fraction(rng.randint(0, 100), 100) for _ in range(n - 2)]
        mean = sum(data, Fraction(0)) / n
        var = sum(((x - mean) ** 2 for x in data), Fraction(0)) / (n - 1)
        d_min, d_max, d_sd = rng.choice([0, 1, 2]), rng.choice([0, 1, 2]), rng.choice([0, 1, 2, 3])
        r = check_sd_range(
            sd=Reported(_round_sqrt_half_up(var, d_sd)),
            minimum=Reported(round_fraction(min(data), d_min)),
            maximum=Reported(round_fraction(max(data), d_max)),
            n=n,
        )
        assert r.tier is Tier.FEASIBLE, (data, var, d_min, d_max, d_sd)


# =============================================================================
# With a mean (ticket 29): the exact bound for n values in [a, b] with that
# mean, shared with sd-or-se. k values at b, n - k - 1 at a and one in
# between: with t = n(m - a)/R, k = floor(t), f = t - k, the largest
# variance is R^2 (k + f^2 - t^2/n)/(n - 1), largest over the mean's
# rounding interval. Never above the bound without a mean.
# =============================================================================
def sd_range_mean(sd: str, mean: str, minimum: str, maximum: str, n: int):
    return check_sd_range(
        sd=Reported(sd), mean=Reported(mean), minimum=Reported(minimum), maximum=Reported(maximum), n=n,
    )


# The book's sample (min 10, max 20, n = 20) with mean "11.0", near the
# minimum. Widest range [9.5, 20.5], R = 11; mean in [10.95, 11.05], so t in
# [20 × 1.45/11, 20 × 1.55/11] = [2.636, 2.818], no integer inside. At the
# top, t = 31/11, k = 2, f = 9/11: g = 2 + 81/121 - 961/2420 = 5499/2420,
# variance 121 × 5499/(2420 × 19) = 5499/380 = 14.4711, SD 3.804084. (The
# bottom end gives g = 2.0575, less.) The book's SD "5.130" fits without a
# mean (bound 5.643) but not with this one. Truncation (mean below 12, max
# below 21) gives at most t = 20 × 2.5/11.5 = 4.348, g = 3.176, variance
# 132.25 × 3.176/19 = 22.1, SD 4.70 < 5.1295: tier 1.
# The low end of the bound is its least as the min, max and mean vary: at
# the narrowest range [10.5, 19.5], R = 9, t in [1, 11/9]. Between 1 and 2
# g = 1 + (t - 1)^2 - t^2/20 is least where 2(t - 1) = t/10, t = 20/19
# (inside), g = 1 × 18/19 (below g(1) = 0.95 and g(11/9) = 0.97469):
# variance 81 × 18/361, SD 9 √18/19 = 2.009672.
def test_mean_near_an_end_tightens_the_bound():
    r = sd_range_mean("5.130", "11.0", "10", "20", 20)
    assert r.tier is Tier.INFEASIBLE
    assert r.max_sd_high == "3.80409"  # sqrt(5499/380) = 3.8040837..., rounded up
    assert r.max_sd_low == "2.00967"
    assert r.inputs_tested == ("sd", "mean", "minimum", "maximum", "n")
    assert "mean 11.0" in r.explanation
    assert sd_range_mean("3.80", "11.0", "10", "20", 20).tier is Tier.FEASIBLE


# Mean "15", in the middle: t in [20 × 5/11, 20 × 6/11] = [9.09, 10.91]
# holds t = 10 = n/2, so the top of the bound is the one without a mean:
# 5.64289. Its low end drops: at the narrowest range (R = 9) t is in
# [20 × 4/9, 20 × 5/9] = [8.89, 11.11], which holds the stationary points
# t = 9 × 20/19 and 10 × 20/19 of g, where g = 9 × 10/19 = 90/19 (below
# g(9) = 4.95 and the ends, 4.84): SD 9 √90/19 = 4.493763.
def test_mean_in_the_middle_leaves_the_top_of_the_bound_unchanged():
    r = sd_range_mean("5.130", "15", "10", "20", 20)
    assert r.tier is Tier.FEASIBLE
    assert (r.max_sd_low, r.max_sd_high) == ("4.49376", "5.64289")


# Min = max printed "-27", mean "-27.69": no rounded value of the mean
# lies in [-27.5, -26.5], but truncated towards zero the min may be as low
# as -28 (exclusive), so honest truncated data can give it: checked, not
# refused. The SD "0.0" fits.
def test_mean_reached_only_by_truncation_is_checked():
    assert sd_range_mean("0.0", "-27.69", "-27", "-27", 3).tier is Tier.FEASIBLE


def test_mean_outside_the_range_raises():
    with pytest.raises(InputError, match="outside"):
        sd_range_mean("1", "25", "10", "20", 20)


def test_mean_on_another_scale_raises():
    with pytest.raises(InputError, match="same scale"):
        check_sd_range(sd=Reported("1"), mean=Reported("15%"), minimum=Reported("10"), maximum=Reported("20"), n=20)


def test_property_honest_sds_with_mean_never_flag():
    rng = random.Random(20261229)
    for _ in range(1000):
        n = rng.randint(2, 40)
        lo, hi = sorted(Fraction(rng.randint(-500, 500), rng.choice([1, 4, 10])) for _ in range(2))
        if rng.random() < 0.4:
            k = rng.randint(1, n - 1)
            data = [lo] * k + [hi] * (n - k)
        else:
            data = [lo, hi] + [lo + (hi - lo) * Fraction(rng.randint(0, 100), 100) for _ in range(n - 2)]
        mean = sum(data, Fraction(0)) / n
        var = sum(((x - mean) ** 2 for x in data), Fraction(0)) / (n - 1)
        d = [rng.choice([0, 1, 2]) for _ in range(3)]
        r = check_sd_range(
            sd=Reported(_round_sqrt_half_up(var, rng.choice([0, 1, 2, 3]))),
            mean=Reported(round_fraction(mean, d[0])),
            minimum=Reported(round_fraction(min(data), d[1])),
            maximum=Reported(round_fraction(max(data), d[2])),
            n=n,
        )
        assert r.tier is Tier.FEASIBLE, (data, var, d)
