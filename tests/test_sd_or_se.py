"""Tests for the SD-or-SE check (catalogue check #10).

Implements Heathers (2025) §4.1.4, "Confusing SD and SE": convert the
spread to the SD it implies (an SE implies SD = SE × √n) and see whether
that SD is possible. "Possible" becomes exact once the bounds the data lie
in are given: stated in the paper (a scale's range), observed (a reported
min and max) or declared by the user (age in [0, 120]).

The largest sample SD, worked out once for every example below. n values
in [L, U] with mean m have the largest sum of squares when k sit at U,
n - k - 1 at L and one in between (whatever the mean needs). Put
y = (x - L)/(U - L) in [0, 1] and t = n(m - L)/(U - L), the sum of the y:
then k = floor(t), f = t - k, and

    largest variance = (U - L)^2 * (k + f^2 - t^2/n) / (n - 1).

Since k + f^2 <= k + f = t, this is never above Bhatia-Davis,
(U - m)(m - L) n/(n - 1), which is a cross-check below. A printed mean
stands for its rounding interval, and the bound is the largest over it.

The smallest sample SD exists only when min and max are observed (both
values occur): with deviations a = m - L and b = U - m, the other n - 2
values sit at the mean of what is left, (a - b)/(n - 2) from m, so

    smallest sum of squares = a^2 + b^2 + (a - b)^2/(n - 2),

least over the rounding intervals of the mean, min and max.
"""

import random
from fractions import Fraction

import pytest

from dtacheck.checks.sd_or_se import check_sd_or_se
from dtacheck.errors import InputError
from dtacheck.reported import Reported
from dtacheck.result import Tier
from rounding import round_fraction, round_sqrt


def sd_or_se(mean, spread, labelled, n, lower=None, upper=None, bounds=None, percent=False):
    def rep(text):
        return None if text is None else Reported(text, percent=percent)

    return check_sd_or_se(
        mean=rep(mean), spread=rep(spread), labelled=labelled, n=n,
        lower_bound=rep(lower), upper_bound=rep(upper), bounds=bounds,
    )


# --- Book example, §4.1.4, p. 8 ------------------------------------------------
# Heydendael et al. (2003), Table 1, "Plus-minus values are means ±SE"
# (checked on the rendered page). Methotrexate group N = 43, cyclosporine
# group N = 42. PASI "Scores ... range from 0 ... to 72": stated bounds.
#
# PASI, cyclosporine: 14.0 ± 6.6, n = 42, [0, 72].
#   As an SE: SD = 6.6 × √42 = 42.77, at least 6.55 × √42 = 42.4489.
#   Largest SD: Bhatia-Davis at m = 14.0 is sqrt(58 × 14 × 42/41) = 28.84
#   (the ticket's figure; the book computes no bound, so no slip).
#   Exactly: mean in [13.95, 14.05], t = 42m/72 in [8.1375, 8.1958], no
#   integer inside, so the top end: k = 8, f = 0.19583,
#   8 + 0.03835 - 8.19583^2/42 = 6.43903, × 72^2/41 = 814.13, SD 28.533;
#   at the bottom end (t = 8.1375) less. Largest SD 28.54 (shown 28.541,
#   rounded up at 3 decimals). 42.45 > 28.54: impossible as an SE.
#   As an SD (at most 6.65) it fits.
def test_book_pasi_cyclosporine_impossible_as_se_fits_as_sd():
    r = sd_or_se("14.0", "6.6", "se", 42, "0", "72", "stated")
    assert r.tier is Tier.INFEASIBLE
    assert r.labelled == "SE"
    assert r.implied_sd == "42.448 to 43.097"
    assert r.largest_sd == "28.541"
    assert Fraction(r.largest_sd) <= Fraction("28.842")  # Bhatia-Davis at the top mean, 28.8410
    assert r.smallest_sd == ""  # stated bounds: no smallest SD
    assert (r.limits, r.bounds) == ("0 to 72", "stated")
    assert (r.other_label, r.other_label_fits) == ("SD", "yes")
    assert "mislabel" in r.explanation and "fits as an SD" in r.explanation
    assert [note.code for note in r.notes] == ["other-label-fits"]
    assert r.inputs_tested == ("mean", "spread", "n", "lower_bound", "upper_bound")


# PASI, methotrexate: 13.4 ± 3.6, n = 43. As an SE the SD is 3.6 × √43 =
# 23.61 (at least 3.55 × √43 = 23.27891, shown rounded down as 23.278; at
# most 3.65 × √43 = 23.93465, shown rounded up as 23.935). Largest
# SD: Bhatia-Davis sqrt(58.6 × 13.4 × 43/42) = 28.35; exactly, at m = 13.45,
# t = 43 × 13.45/72 = 8.0326: 8 + 0.00107 - 1.50052 = 6.50055,
# × 5184/42 = 802.35, SD 28.326; at m = 13.35, t = 7.9729:
# 7 + 0.94656 - 1.47830 = 6.46826, SD 28.25; the integer t = 8 inside gives
# 8 × 35/43 = 6.51163, SD 28.3500. So 28.350 is the largest. 23.94 < 28.35:
# feasible, the bound cannot tell which label is right.
def test_book_pasi_methotrexate_feasible():
    r = sd_or_se("13.4", "3.6", "se", 43, "0", "72", "stated")
    assert r.tier is Tier.FEASIBLE
    assert r.implied_sd == "23.278 to 23.935"
    assert r.largest_sd == "28.350"
    assert r.other_label_fits == "yes"


# Age: 41.6 ± 13.0 (n = 43) and 38.3 ± 12.4 (n = 42). As SEs the SDs are
# 13.0 × √43 = 85.25 and 12.4 × √42 = 80.36, as the book computes (p. 9).
# No bound is printed. Declared [0, 120] ("No sample of ages in human
# history has ever had an SD of 80 or 85!"): Bhatia-Davis 57.8 and 56.6;
# exactly 57.594 and 55.875 (largest over the mean's interval). At least
# 12.95 × √43 = 84.92 and 12.35 × √42 = 80.04: impossible as SEs; as SDs
# (13.05, 12.45) they fit.
@pytest.mark.parametrize(
    "mean, spread, n, implied_low",
    [("41.6", "13.0", 43, "84.918"), ("38.3", "12.4", 42, "80.037")],
)
def test_book_age_impossible_as_se_with_declared_bounds(mean, spread, n, implied_low):
    r = sd_or_se(mean, spread, "se", n, "0", "120", "declared")
    assert r.tier is Tier.INFEASIBLE
    assert r.implied_sd.startswith(implied_low)
    assert (r.bounds, r.other_label_fits) == ("declared", "yes")
    assert "declared" in r.explanation


# --- Hand example: too small, with observed bounds ------------------------------
# n = 4, observed min "0", max "10", mean "5". The smallest SD has both ends
# present and the other two values at the mean of what is left. Over the
# rounding intervals (min in [-0.5, 0.5], max in [9.5, 10.5], mean in
# [4.5, 5.5]) a + b = max - min is at least 9, and
# a^2 + b^2 + (a - b)^2/2 is least at a = b = 4.5: 40.5, variance 40.5/3
# = 13.5, SD 3.6742 (e.g. {0.5, 5, 5, 9.5}).
# "2.0" labelled SD is at most 2.05: too small. Truncation (min up to 1,
# max from 9.5) gives a + b >= 8.5, SD at least sqrt(2 × 4.25^2/3) = 3.47:
# still too small. As an SE, 2.0 × √4 = 4.0 (3.9 to 4.1) fits: largest SD
# at t = 2 (mean 5 of [-0.5, 10.5]) is 11^2 × (2 - 1)/3 = 121/3, SD 6.35.
def test_too_small_as_sd_with_observed_bounds_fits_as_se():
    r = sd_or_se("5", "2.0", "sd", 4, "0", "10", "observed")
    assert r.tier is Tier.INFEASIBLE
    assert r.smallest_sd == "3.674"
    assert r.largest_sd == "6.351"
    assert (r.other_label, r.other_label_fits) == ("SE", "yes")
    assert "at least 3.674" in r.explanation and "fits as an SE" in r.explanation


# Same sample, SD "4" (3.5 to 4.5): between 3.6742 and 6.3509, fits.
def test_observed_bounds_sd_within_both_limits_is_feasible():
    r = sd_or_se("5", "4", "sd", 4, "0", "10", "observed")
    assert r.tier is Tier.FEASIBLE
    assert r.smallest_sd == "3.67"


# With the same range stated rather than observed, nothing forces a value
# to an end, so the too-small direction cannot fail: "2.0" fits as an SD.
def test_too_small_not_tested_with_stated_bounds():
    r = sd_or_se("5", "2.0", "sd", 4, "0", "10", "stated")
    assert r.tier is Tier.FEASIBLE
    assert r.smallest_sd == ""
    assert "too-small SD is not tested" in r.explanation
    assert r.notes == ()


# --- Hand example: fits only if a value was truncated ------------------------------
# n = 2, observed min "0", max "10", mean "5", labelled SD "8.0" (at least
# 7.95). Two values are the min and max, so SD = (max - min)/√2, at most
# 11/√2 = 7.7782 rounded. Truncated, the max is below 11 and the range
# below 11.5: 11.5/√2 = 8.13, so 7.95 fits (e.g. -0.4 and 10.9, mean 5.25
# truncated to "5"). Tier 2. As an SE, 8.0 × √2 = 11.3 is out of reach.
def test_truncation_only_is_tier_two():
    r = sd_or_se("5", "8.0", "sd", 2, "0", "10", "observed")
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert r.other_label_fits == "no"


# Impossible either way: n = 10, stated [0, 10], mean "5.0", spread "9.0".
# Largest SD: t = 5, g = 5 - 2.5 = 2.5, × 100/9: SD 5.27. 8.95 > 5.27 as
# an SD, and more so as an SE. Not explained as a mislabel.
def test_impossible_under_both_labels():
    r = sd_or_se("5.0", "9.0", "se", 10, "0", "10", "stated")
    assert r.tier is Tier.INFEASIBLE
    assert r.other_label_fits == "no"
    assert "mislabel" not in r.explanation


# Honest data, truncated: n = 2, observed min "70.00", max "79.12", mean
# "74.5". Two values are the min and max, so the mean is their midpoint:
# rounded, at most (70.005 + 79.125)/2 = 74.565 and at least 74.555, which
# "74.5" ([74.45, 74.55]) misses. Truncated (min in [70, 70.01), max in
# [79.12, 79.13), mean in [74.5, 74.6)) it fits: e.g. 70.009 and 79.129,
# mean 74.569. So the numbers are possible only if a value was truncated:
# tier 2, not an input error. SD (79.129 - 70.009)/√2 = 6.449: "6.4" fits.
def test_extremes_reached_only_by_truncation_is_tier_two():
    r = sd_or_se("74.5", "6.4", "sd", 2, "70.00", "79.12", "observed")
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert "truncated" in r.explanation


# --- Not checkable --------------------------------------------------------------
@pytest.mark.parametrize(
    "lower, upper, bounds", [(None, None, None), ("0", None, "stated"), (None, "120", "declared")]
)
def test_without_both_bounds_is_not_checkable(lower, upper, bounds):
    r = sd_or_se("41.6", "13.0", "se", 43, lower, upper, bounds)
    assert r.tier is Tier.NOT_CHECKABLE
    assert r.inputs_tested == ()
    assert "bounds" in r.explanation


def test_n_one_is_not_checkable():
    r = sd_or_se("5", "0", "sd", 1, "0", "10", "stated")
    assert r.tier is Tier.NOT_CHECKABLE
    assert "n - 1" in r.explanation


# --- Input errors --------------------------------------------------------------------
@pytest.mark.parametrize(
    "args, message",
    [
        (("5", "1", "sd", 10, "0", "10", None), "where the bounds come from"),
        (("5", "1", "sd", 10, None, None, "stated"), "no lower_bound or upper_bound"),
        (("5", "1", "sd", 10, "0", "10", "guessed"), "observed, stated, declared"),
        (("5", "1", "sd2", 10, "0", "10", "stated"), "sd, se"),
        (("5", "-1", "sd", 10, "0", "10", "stated"), "negative"),
        (("5", "1", "sd", 10, "10", "0", "stated"), "above upper bound"),
        (("15", "1", "sd", 10, "0", "10", "stated"), "outside the bounds"),
        (("5", "1", "sd", 0, "0", "10", "stated"), "at least 1"),
        # n = 3 with both ends present: mean at most 1.5 needs the max
        # within 2 × 1.5 of the mean (b <= (n - 1) a): 10 is too far.
        (("1", "1", "sd", 3, "0", "10", "observed"), "present"),
    ],
)
def test_input_errors(args, message):
    with pytest.raises(InputError, match=message):
        sd_or_se(*args)


def test_mixed_percent_raises():
    with pytest.raises(InputError, match="same scale"):
        check_sd_or_se(
            mean=Reported("50%"), spread=Reported("5"), labelled="sd", n=10,
            lower_bound=Reported("0%"), upper_bound=Reported("100%"), bounds="stated",
        )


# Percentages on a common scale: the PASI cyclosporine row as if printed in
# percent. Same answer, evidence shown in percent.
def test_percent_values_on_common_scale():
    r = sd_or_se("14.0%", "6.6%", "se", 42, "0%", "72%", "stated")
    assert r.tier is Tier.INFEASIBLE
    assert r.largest_sd == "28.541%"


def test_experimental():
    assert sd_or_se("5", "1", "sd", 10, "0", "10", "stated").experimental is True


# =============================================================================
# Cross-check: the exact largest variance is never above Bhatia-Davis, and
# matches a brute force over every k.
# =============================================================================
def test_largest_variance_against_bhatia_davis_and_brute_force():
    from dtacheck.checks._sd_bounds import largest_variance
    from dtacheck.reported import Interval

    rng = random.Random(29)
    for _ in range(400):
        n = rng.randint(2, 30)
        lo, hi = sorted(Fraction(rng.randint(-50, 50), rng.choice([1, 2, 10])) for _ in range(2))
        if lo == hi:
            continue
        m = lo + (hi - lo) * Fraction(rng.randint(0, 100), 100)
        brute = Fraction(0)
        for k in range(n):
            v = n * m - k * hi - (n - k - 1) * lo
            if lo <= v <= hi:
                xs = [hi] * k + [lo] * (n - k - 1) + [v]
                brute = max(brute, sum((x - m) ** 2 for x in xs) / (n - 1))
        exact = largest_variance(n, lo, hi, Interval(m, m))
        assert exact == brute, (n, lo, hi, m)
        assert exact <= (hi - m) * (m - lo) * n / (n - 1)


# The low end of sd-range's bound with a mean: the least, over a mean
# interval, of the largest variance, against a fine grid of means (the grid
# can only find values at or above the true least).
def test_least_largest_variance_against_a_grid():
    from dtacheck.checks._sd_bounds import largest_variance, least_largest_variance
    from dtacheck.reported import Interval

    rng = random.Random(2929)
    for _ in range(150):
        n = rng.randint(2, 25)
        lo, hi = Fraction(0), Fraction(rng.randint(1, 20))
        m_lo = hi * Fraction(rng.randint(0, 90), 100)
        m_hi = m_lo + hi * Fraction(rng.randint(0, 30), 100)
        least = least_largest_variance(n, lo, hi, Interval(m_lo, m_hi))
        grid = [largest_variance(n, lo, hi, Interval(m, m)) for m in
                (m_lo + (m_hi - m_lo) * Fraction(i, 400) for i in range(401))]
        assert least <= min(grid)
        assert min(grid) - least <= (hi * hi) / 1000, (n, hi, m_lo, m_hi)


# =============================================================================
# Property: honest data, correctly labelled and rounded, never flag
# =============================================================================
def test_property_honest_spreads_never_flag():
    rng = random.Random(20261217)
    for _ in range(1500):
        n = rng.randint(2, 40)
        lo, hi = sorted(Fraction(rng.randint(-200, 200), rng.choice([1, 4, 10])) for _ in range(2))
        if rng.random() < 0.4:
            k = rng.randint(1, n - 1) if n > 1 else 1
            data = [lo] * k + [hi] * (n - k)
        else:
            data = [lo, hi] + [lo + (hi - lo) * Fraction(rng.randint(0, 100), 100) for _ in range(n - 2)]
        mean = sum(data, Fraction(0)) / n
        var = sum(((x - mean) ** 2 for x in data), Fraction(0)) / (n - 1)
        labelled = rng.choice(["sd", "se"])
        d_mean, d_spread, d_bound = rng.choice([0, 1, 2]), rng.choice([0, 1, 2, 3]), rng.choice([0, 1, 2])
        spread = round_sqrt(var if labelled == "sd" else var / n, d_spread)
        kind = rng.choice(["observed", "stated", "declared"])
        if kind == "observed":
            lower, upper = round_fraction(min(data), d_bound), round_fraction(max(data), d_bound)
        else:  # a stated range holds the data, its ends possibly beyond it
            lower = str(int(lo) - rng.choice([0, 0, 1, 5]) - (lo < int(lo)))
            upper = str(int(hi) + rng.choice([0, 0, 1, 5]) + (hi > int(hi)))
        r = sd_or_se(round_fraction(mean, d_mean), spread, labelled, n, lower, upper, kind)
        assert r.tier is Tier.FEASIBLE, (data, labelled, spread, kind, lower, upper, r.explanation)
        if kind == "observed":
            # Truncated (towards zero) instead: never a flag, never an input error.
            lower, upper = _truncate(min(data), d_bound), _truncate(max(data), d_bound)
            r = sd_or_se(_truncate(mean, d_mean), spread, labelled, n, lower, upper, kind)
            assert r.tier is not Tier.INFEASIBLE, (data, labelled, spread, lower, upper)


def _truncate(x: Fraction, decimals: int) -> str:
    """x truncated towards zero to `decimals` places, as text. A negative x
    keeps its sign even when it truncates to zero ("-0"): printed "0", the
    value would claim [0, 1) under truncation and miss it."""
    scaled = abs(x) * 10**decimals
    q = scaled.numerator // scaled.denominator
    digits = str(q).rjust(decimals + 1, "0")
    text = f"{digits[:-decimals]}.{digits[-decimals:]}" if decimals else digits
    return ("-" if x < 0 else "") + text
