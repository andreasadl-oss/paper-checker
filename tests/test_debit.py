"""Tests for DEBIT (catalogue check #15).

Implements Heathers (2025) §6.1, "Analyzing regression coefficients with
DEBIT" (Heathers and Brown's DEBIT): the mean of binary data fixes its SD.

The rule, worked out once for every example below. With k ones among n
values (a = n - k zeros, b = k ones in the book's notation, p. 39):

    mean = k / n,
    SD² = k (n - k) / (n (n - 1))    (sample SD, n - 1 denominator; the book's formula)
    SD² = k (n - k) / n²             (population SD, n denominator; the book's σ = √(ab/N²))

So the printed mean and SD are possible only if some whole k in 0..n has
k/n in the mean's rounding interval (GRIM on the mean) and, under one of
the two formulas, an SD in the SD's rounding interval. Both intervals are
closed (exact halves fit either way); SD² is compared with the squared
interval, so everything is exact. Tier 2 (UNUSUAL_ROUNDING) if they fit
only when the mean or the SD (or both) was truncated or rounded twice.

Page numbers are the printed pages of the Zenodo PDF, checked against the
rendered pages.
"""

import random
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP
from fractions import Fraction
from math import isqrt

import pytest

from dtacheck.checks.debit import check_debit
from dtacheck.errors import InputError
from dtacheck.reported import Reported
from dtacheck.result import Tier
from rounding import round_fraction


def debit(mean: str, sd: str, n: int, binary_data: bool = True):
    return check_debit(mean=Reported(mean), sd=Reported(sd), n=n, binary_data=binary_data)


# --- Book example, §6.1 pp. 40-41: Regnerus (2012), Table 1 --------------------------
# The book: "If the mean is 0.01, DEBIT tells us the SD will be approximately
# equal to (0.01*0.99)^0.5 which is 0.1, and very much not 0.75. In fact, an SD
# of 0.75 is impossible in binary data." (p. 40)
# Mean .01, n = 2988: k/2988 in [.005, .015] gives k = 15..44.
# Largest SD over those k (k = 44): 44 × 2944 / (2988 × 2987) = .014513, SD = .1205
# (n - 1); .1204 (n). SD .75 needs SD² in [.555025, .570025]: no k, either formula.
# Truncated: k/2988 in [.005, .02): k = 15..59; SD at most .1386; SD .75 truncated
# [.75, .76): no. Infeasible. The table has two such rows (father had a same-sex
# relationship; adopted age 0-2), both marked in red on p. 41.
#
# The table's title says "Weighted summary statistics". DEBIT assumes each
# participant counts once, so a weighted mean is outside its scope (the
# declaration says so). The book's flag stands anyway: a weighted 0/1 SD
# cannot reach .75 unless the weights leave fewer than two effective
# participants.
def test_book_example_sd_of_75_is_impossible_for_a_binary_mean_of_01():
    r = debit("0.01", "0.75", 2988)
    assert r.tier is Tier.INFEASIBLE
    assert r.inputs_tested == ("mean", "sd", "n")
    assert r.witnesses == ()
    # k = 44: 44 × 2944 / (2988 × 2987) = 129536 / 8925156, SD = 0.120473...
    assert r.nearest_sd_below == "44/2988 ≈ 0.0147, SD (n - 1) ≈ 0.1205"
    assert r.nearest_sd_above == ""
    assert "SD of 0.75" in r.explanation


# The row above it, same mean and n: SD .10. k = 28: 28 × 2960 / (2988 × 2987)
# = 82880 / 8925156 = .0092861, SD = .096365 (n - 1); 28 × 2960 / 2988² =
# .0092829, SD = .096348 (n). Both in [.095, .105]. Feasible.
def test_book_example_sd_of_10_fits_a_binary_mean_of_01():
    r = debit("0.01", "0.10", 2988)
    assert r.tier is Tier.FEASIBLE
    assert r.formulas == ("n - 1", "n")
    assert r.witnesses[0] == "28/2988 ≈ 0.0094, SD (n - 1) ≈ 0.0964"


# Every other row of the book's Table 1 (p. 40, all three parts) fits; only the
# two SDs of .75 are flagged, as the book says. Worked out by brute force over
# k = 0..n and both formulas (rounded), not by the check.
REGNERUS_TABLE_1 = [
    ("0.41", "0.49", 2988), ("0.15", "0.36", 2988), ("0.34", "0.47", 2669), ("0.21", "0.41", 2952),
    ("0.45", "0.50", 2988), ("0.12", "0.32", 2988), ("0.55", "0.50", 2960), ("0.36", "0.48", 2961),
    ("0.07", "0.25", 2953), ("0.11", "0.32", 2934), ("0.85", "0.36", 2946), ("0.06", "0.23", 1056),
    ("0.19", "0.39", 1869), ("0.11", "0.32", 2911), ("0.07", "0.26", 2877), ("0.13", "0.33", 2874),
    ("0.40", "0.49", 2988), ("0.01", "0.10", 2988), ("0.06", "0.23", 2988), ("0.17", "0.38", 2988),
    ("0.19", "0.40", 2988), ("0.15", "0.35", 2988), ("0.28", "0.45", 2988), ("0.26", "0.44", 2988),
    ("0.08", "0.28", 2988), ("0.13", "0.34", 2988), ("0.19", "0.39", 2988), ("0.25", "0.43", 2988),
    ("0.14", "0.34", 2988), ("0.05", "0.22", 2988), ("0.01", "0.11", 2988), ("0.22", "0.42", 2988),
]


@pytest.mark.parametrize("mean, sd, n", REGNERUS_TABLE_1)
def test_book_table_other_rows_fit(mean, sd, n):
    assert debit(mean, sd, n).tier is Tier.FEASIBLE


# With many fitting counts, both formulas are still reported: mean .41, n = 2988 allows
# k = 1211..1240, and more than ten of them fit under each formula.
def test_both_formulas_reported_when_many_counts_fit():
    r = debit("0.41", "0.49", 2988)
    assert r.formulas == ("n - 1", "n")
    assert len(r.witnesses) == 10


# Figure 9 (p. 41) is scrutiny's DEBIT vignette plot of its example data `pigs3`
# (n = 1683 for every row, from scrutiny; the figure does not print n). Only
# "0.19; 0.35" is red. Mean .19: k/1683 in [.185, .195], k = 312..328;
# SD at k = 312: 312 × 1371 / (1683 × 1682) = .151107, SD = .3887; at k = 328:
# .3962. SD .35 needs SD² in [.119025, .126025]: below every k. Truncated, k up to
# .2 × 1683 = 336.6 and SD [.35, .36): still below. Infeasible.
# Its x axis is labelled "Ratio of n1/n2", but the values are means (docs/book-errata.md, entry 12).
@pytest.mark.parametrize(
    "mean, sd, tier",
    [
        ("0.53", "0.50", Tier.FEASIBLE), ("0.44", "0.50", Tier.FEASIBLE), ("0.77", "0.42", Tier.FEASIBLE),
        ("0.19", "0.35", Tier.INFEASIBLE), ("0.34", "0.47", Tier.FEASIBLE), ("0.93", "0.25", Tier.FEASIBLE),
        ("0.12", "0.33", Tier.FEASIBLE),
    ],
)
def test_book_figure_9_flags_one_point(mean, sd, tier):
    assert debit(mean, sd, 1683).tier is tier


# "An SD of 0.75 is impossible in binary data", whatever the mean: k (n - k) is
# largest at k = n/2, where the sample SD² is n / (4 (n - 1)), at most 1/2 (n = 2:
# SD .7071). Mean .50, n = 2988: SD at most √(2988 / 11948) = .500084.
def test_sd_above_what_any_binary_data_reach_is_infeasible():
    r = debit("0.50", "0.75", 2988)
    assert r.tier is Tier.INFEASIBLE
    assert r.nearest_sd_below == "1494/2988 = 0.5, SD (n - 1) ≈ 0.5001"


# --- Hand examples: which SD formula fits --------------------------------------------
# n = 10, mean "0.5": k/10 in [.45, .55], k = 5 only.
# n - 1: 5 × 5 / (10 × 9) = 25/90, SD = .527046 -> "0.53".
# n:     5 × 5 / 100 = .25,       SD = .5       -> "0.50".
# SD "0.53" [.525, .535]: SD² in [.275625, .286225]: 25/90 = .27778 yes; .25 no.
def test_only_the_sample_formula_fits():
    r = debit("0.5", "0.53", 10)
    assert r.tier is Tier.FEASIBLE
    assert r.formulas == ("n - 1",)
    assert r.witnesses == ("5/10 = 0.5, SD (n - 1) ≈ 0.5270",)
    assert "n - 1" in r.explanation


# SD "0.50" [.495, .505]: SD² in [.245025, .255025]: .25 yes; .27778 no.
def test_only_the_population_formula_fits():
    r = debit("0.5", "0.50", 10)
    assert r.tier is Tier.FEASIBLE
    assert r.formulas == ("n",)
    assert r.witnesses == ("5/10 = 0.5, SD (n) = 0.5",)
    assert "population" in r.explanation


# --- Hand examples: fits only if truncated (tier 2) -----------------------------------
# The SD truncated. n = 10, mean "0.4": k/10 in [.35, .45], k = 4 only.
# n - 1: 4 × 6 / 90 = .266667, SD = .516398 -> rounds to "0.52", truncates to "0.51".
# n:     24 / 100 = .24,       SD = .489898 -> "0.49".
# SD "0.51" rounded [.505, .515]: SD² in [.255025, .265225]: neither.
# Truncated [.51, .52): SD² in [.2601, .2704): .266667 yes (n - 1).
def test_sd_that_fits_only_truncated_is_unusual_rounding():
    r = debit("0.4", "0.51", 10)
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert r.witnesses == ("4/10 = 0.4, SD (n - 1) ≈ 0.5164",)
    assert "truncated" in r.explanation


# The mean truncated. n = 7, mean "0.42": rounded [.415, .425] × 7 = [2.905, 2.975]:
# no k. Truncated [.42, .43) × 7 = [2.94, 3.01): k = 3 (3/7 = .428571, which rounds
# to .43). k = 3: n - 1: 3 × 4 / 42 = .285714, SD = .534522 -> "0.53". Feasible
# once the mean is read truncated.
def test_mean_that_fits_only_truncated_is_unusual_rounding():
    r = debit("0.42", "0.53", 7)
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert r.witnesses == ("3/7 ≈ 0.4286, SD (n - 1) ≈ 0.5345",)


# --- Hand examples: the mean fails GRIM first -----------------------------------------
# n = 7, mean "0.45": [.445, .455] × 7 = [3.115, 3.185]; truncated [.45, .46) × 7 =
# [3.15, 3.22): no whole k either way, so no SD can fit.
def test_mean_that_fails_grim_is_infeasible_whatever_the_sd():
    r = debit("0.45", "0.50", 7)
    assert r.tier is Tier.INFEASIBLE
    assert "fails GRIM" in r.explanation
    assert r.witnesses == ()
    assert r.nearest_sd_below == r.nearest_sd_above == ""


# --- Hand examples: the ends of the scale ---------------------------------------------
# Mean "0" or "1.00": every value the same, so the SD is 0 under both formulas.
# n = 20, mean "1.00": [.995, 1.005] × 20 = [19.9, 20.1]: k = 20; SD 0.
@pytest.mark.parametrize("mean, sd, tier", [("1.00", "0.00", Tier.FEASIBLE), ("1.00", "0.10", Tier.INFEASIBLE),
                                            ("0", "0", Tier.FEASIBLE)])
def test_ends_of_the_scale(mean, sd, tier):
    assert debit(mean, sd, 20).tier is tier


# Exact halves fit whichever way they were rounded. n = 4, k = 1: the mean is
# exactly .25, so "0.2" [.15, .25] and "0.3" [.25, .35] both hold it
# (× 4: [.6, 1.0] and [1.0, 1.4], k = 1 in each). SD (n): 3/16, SD = .433013 -> "0.43".
@pytest.mark.parametrize("mean", ["0.2", "0.3"])
def test_exact_half_mean_fits_either_way(mean):
    assert debit(mean, "0.43", 4).tier is Tier.FEASIBLE


# --- Not checkable ------------------------------------------------------------------
def test_without_the_binary_declaration_nothing_is_tested():
    r = debit("0.01", "0.75", 2988, binary_data=False)
    assert r.tier is Tier.NOT_CHECKABLE
    assert r.inputs_tested == ()
    assert "binary" in r.explanation
    assert "Nothing was tested" in r.explanation
    assert r.experimental


# A large n with coarse precision never makes DEBIT untestable: every mean is
# possible (n × unit >= 1), but the SD is still tested against it. Mean "0.4",
# n = 2988: k = 1046..1344, SD (n - 1) from √(1046 × 1942 / (2988 × 2987)) = .4770 to
# .4999; SD "0.5" [.45, .55] fits, SD "0.3" [.25, .35] does not.
def test_coarse_precision_still_tests_the_sd():
    assert debit("0.4", "0.5", 2988).tier is Tier.FEASIBLE
    r = debit("0.4", "0.3", 2988)
    assert r.tier is Tier.INFEASIBLE
    assert r.inputs_tested == ("mean", "sd", "n")


# --- Input errors -------------------------------------------------------------------
@pytest.mark.parametrize(
    "kwargs, message",
    [
        ({"mean": Reported("0.5"), "sd": Reported("0.5"), "n": 1}, "at least 2"),
        ({"mean": Reported("0.5"), "sd": Reported("-0.5"), "n": 10}, "negative"),
        ({"mean": Reported("1.5"), "sd": Reported("0.5"), "n": 10}, "between 0 and 1"),
        ({"mean": Reported("-0.1"), "sd": Reported("0.5"), "n": 10}, "between 0 and 1"),
        ({"mean": Reported("41%"), "sd": Reported("0.49"), "n": 10}, "percentage"),
        ({"mean": Reported("0.41"), "sd": Reported("49%"), "n": 10}, "percentage"),
        ({"mean": Reported("0.41"), "sd": Reported("0.49"), "n": 10.0}, "whole number"),
    ],
)
def test_input_errors(kwargs, message):
    with pytest.raises(InputError, match=message):
        check_debit(binary_data=True, **kwargs)


# --- Property: honest binary data are never flagged ---------------------------------
# Draw n and k, compute the exact mean and SD (either formula), print them at
# 1-3 decimals, rounded half up or half to even, and check the result is
# FEASIBLE; truncated, never INFEASIBLE.
def _sd_text(sd_squared: Fraction, decimals: int, truncate: bool) -> str:
    """√sd_squared printed to `decimals`, rounded half up (exact through
    integer square roots) or truncated."""
    y = sd_squared * 10 ** (2 * decimals)
    q = isqrt(y.numerator // y.denominator) if truncate else (isqrt(4 * y.numerator // y.denominator) + 1) // 2
    digits = str(q).rjust(decimals + 1, "0")
    return f"{digits[:-decimals]}.{digits[-decimals:]}"


def _truncated(x: Fraction, decimals: int) -> str:
    q = x.numerator * 10**decimals // x.denominator
    digits = str(q).rjust(decimals + 1, "0")
    return f"{digits[:-decimals]}.{digits[-decimals:]}"


def test_honest_binary_data_are_never_flagged():
    rng = random.Random(20261217)
    for _ in range(1500):
        n = rng.choice([rng.randint(2, 12), rng.randint(2, 200), rng.randint(200, 5000)])
        k = rng.randint(0, n)
        sample = rng.random() < 0.7
        sd_squared = Fraction(k * (n - k), n * (n - 1) if sample else n * n)
        dx, dsd = rng.choice([1, 2, 2, 3]), rng.choice([1, 2, 2, 3])
        mode = rng.choice([ROUND_HALF_UP, ROUND_HALF_EVEN])
        mean_text = round_fraction(Fraction(k, n), dx, mode)
        sd_text = _sd_text(sd_squared, dsd, truncate=False)
        r = debit(mean_text, sd_text, n)
        assert r.tier is Tier.FEASIBLE, (mean_text, sd_text, n, k, sample)
        truncated = debit(_truncated(Fraction(k, n), dx), _sd_text(sd_squared, dsd, truncate=True), n)
        assert truncated.tier is not Tier.INFEASIBLE, (n, k, sample)
