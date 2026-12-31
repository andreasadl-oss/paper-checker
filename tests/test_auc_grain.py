"""Tests for the AUC grain (catalogue A3, a DTA addition).

The empirical (trapezoidal) AUC equals the Mann-Whitney U over n_pos × n_neg,
ties counting ½ (Bamber 1975; Hanley and McNeil 1982), so AUC × 2 n_pos n_neg
is a whole number, and AUC × n_pos n_neg one without ties. GRIM's rule
(tests/test_grim.py) then applies with N = 2 n_pos n_neg (or n_pos n_neg):
a printed AUC v with unit u stands for [v - u/2, v + u/2], and fits if some
whole k has k/N in it. If N × u ≥ 1 every printed AUC is possible:
NOT_CHECKABLE (ADR 0012).

The book has no AUC (a DTA addition), so the examples are hand-worked and
invented (ADR 0010).
"""

import random
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP
from fractions import Fraction

import pytest
from scipy.stats import mannwhitneyu

from dtacheck.checks.auc_grain import check_auc_grain
from dtacheck.checks.contingency import check_two_by_two
from dtacheck.errors import InputError
from dtacheck.reported import Reported
from dtacheck.result import Tier
from rounding import round_fraction


def auc(value: str, n_pos=None, n_neg=None, *, empirical=True, no_ties=False, **kwargs):
    return check_auc_grain(
        auc=Reported(value), n_pos=n_pos, n_neg=n_neg, empirical_auc=empirical, no_ties=no_ties, **kwargs
    )


# --- n_pos = n_neg = 10 ------------------------------------------------------------
# Ties possible: N = 2 × 10 × 10 = 200, grain 0.005. ".873" is [0.8725, 0.8735],
# × 200 = [174.5, 174.7]: no whole k (174/200 = 0.870, 175/200 = 0.875).
# Truncated, [0.8725, 0.874) × 200 = [174.5, 174.8): still none. INFEASIBLE.
def test_873_with_ten_and_ten_is_infeasible():
    r = auc(".873", 10, 10)
    assert r.tier is Tier.INFEASIBLE
    assert r.granularity == "1/200"
    assert (r.nearest_below, r.nearest_above) == ("174/200 = 0.87", "175/200 = 0.875")
    assert r.inputs_tested == ("auc", "n_pos", "n_neg")


# ".875" × 200 = [174.9, 175.1] holds 175: FEASIBLE.
def test_875_with_ten_and_ten_is_feasible():
    r = auc(".875", 10, 10)
    assert r.tier is Tier.FEASIBLE
    assert r.nearest_below == r.nearest_above == "175/200 = 0.875"


# ".87" has unit 0.01, and N × u = 200 × 0.01 = 2 ≥ 1: the grain 0.005 is finer
# than the printed precision, so every two-decimal AUC is possible.
# The ticket (issue 34) lists ".87" as FEASIBLE; it holds 174/200, but nothing
# printed to two decimals could have failed, so by ADR 0012 (and the ticket's own
# NOT_CHECKABLE rule) it is NOT_CHECKABLE.
def test_87_with_ten_and_ten_cannot_fail():
    r = auc(".87", 10, 10)
    assert r.tier is Tier.NOT_CHECKABLE
    assert r.inputs_tested == ()


# No ties: N = 100, grain 0.01. ".875" × 100 = [87.45, 87.55]: none (87/100, 88/100);
# truncated [87.45, 87.6): none. INFEASIBLE.
def test_875_without_ties_is_infeasible():
    r = auc(".875", 10, 10, no_ties=True)
    assert r.tier is Tier.INFEASIBLE
    assert r.granularity == "1/100"
    assert "no ties" in r.explanation


# --- Where the power ends ------------------------------------------------------------
# At 3 decimals (u = 0.001) with ties possible the check can fail only when
# 2 n_pos n_neg × 0.001 < 1, i.e. n_pos n_neg < 500.
# 20 × 25 = 500: N = 1000, N × u = 1: NOT_CHECKABLE.
def test_not_checkable_at_500_pairs():
    r = auc(".873", 20, 25)
    assert r.tier is Tier.NOT_CHECKABLE
    assert r.granularity == "1/1000"


# 1 × 499 = 499: N = 998, N × u = 0.998 < 1, so a value can miss.
# "0.250" is [0.2495, 0.2505], × 998 = [249.001, 249.999]: no whole k.
# Truncated, [0.2495, 0.251) × 998 = [249.001, 250.498): 250/998 ≈ 0.2505 truncates
# to 0.250. Tier 2: tested, not NOT_CHECKABLE. Most values fit ("0.251": 250/998).
def test_testable_at_499_pairs():
    assert auc("0.250", 1, 499).tier is Tier.UNUSUAL_ROUNDING
    assert auc("0.251", 1, 499).tier is Tier.FEASIBLE


# Without ties the bound is n_pos n_neg < 1,000: 20 × 50 = 1,000 cannot fail.
def test_not_checkable_without_ties_at_1000_pairs():
    assert auc(".873", 20, 50, no_ties=True).tier is Tier.NOT_CHECKABLE
    assert auc(".873", 20, 25, no_ties=True).tier is not Tier.NOT_CHECKABLE


def test_without_declaration_not_checkable():
    r = auc(".873", 10, 10, empirical=False)
    assert r.tier is Tier.NOT_CHECKABLE
    assert "empirical_auc" in r.explanation
    for off_grid in ("binormal", "partial", "bootstrap", "cross-validated", "imputed", "fewer patients"):
        assert off_grid in r.explanation


# --- n_total and prevalence -----------------------------------------------------------
# n_total = 20, prevalence "0.5" ([0.45, 0.55]; × 20 = [9, 11]): n_pos 9, 10 or 11.
# Ties possible: N = 2 × 9 × 11 = 198 for 9/11 and 11/9, 200 for 10/10.
# ".874" is [0.8735, 0.8745]: × 198 = [172.953, 173.151] holds 173 (173/198 ≈ 0.87374);
# × 200 = [174.7, 174.9] holds none. One split fits and one does not: FEASIBLE.
# Each split shows its grain and the nearest AUCs at or below and at or above .874:
# 173/198 ≈ .87374 and 174/198 ≈ .87879; 174/200 = .870 and 175/200 = .875.
def test_prevalence_one_split_fits_is_feasible():
    r = auc(".874", n_total=20, prevalence=Reported("0.5"))
    assert r.tier is Tier.FEASIBLE
    assert r.splits == (
        "n_pos = 9, n_neg = 11: grain 1/198, nearest 173/198 ≈ 0.87374 and 174/198 ≈ 0.87879, FEASIBLE",
        "n_pos = 10, n_neg = 10: grain 1/200, nearest 174/200 = 0.87 and 175/200 = 0.875, INFEASIBLE",
        "n_pos = 11, n_neg = 9: grain 1/198, nearest 173/198 ≈ 0.87374 and 174/198 ≈ 0.87879, FEASIBLE",
    )
    assert r.inputs_tested == ("auc", "n_total", "prevalence")


# ".801" is [0.8005, 0.8015]: × 198 = [158.499, 158.697], × 200 = [160.1, 160.3]: none.
# Truncated, [0.8005, 0.802) × 198 = [158.499, 158.796) and × 200 = [160.1, 160.4): none.
# No split fits: INFEASIBLE.
def test_prevalence_no_split_fits_is_infeasible():
    r = auc(".801", n_total=20, prevalence=Reported("0.5"))
    assert r.tier is Tier.INFEASIBLE
    assert all(s.endswith("INFEASIBLE") for s in r.splits)


# The splits are those `two-by-two` allows for the prevalence alone, minus the
# ones with an empty group (no AUC).
@pytest.mark.parametrize("prevalence, n_total", [("0.5", 20), ("37.5%", 40), ("0.1", 12), ("50%", 21)])
def test_splits_are_those_two_by_two_allows(prevalence, n_total):
    allowed = {
        k for k in range(1, n_total)
        if check_two_by_two(n_pos=k, n_neg=n_total - k, prevalence=Reported(prevalence)).tier
        in (Tier.FEASIBLE, Tier.UNUSUAL_ROUNDING)
    }
    r = auc(".5", n_total=n_total, prevalence=Reported(prevalence), no_ties=True)
    tried = {int(s.split(",")[0].removeprefix("n_pos = ")) for s in r.splits}
    assert tried == allowed


# When a split's AUC hits the printed value exactly, one nearest value is shown:
# ".875" with n_total = 20 and "0.5": 175/200 = .875 for 10/10.
def test_split_with_exact_auc_shows_one_nearest():
    r = auc(".875", n_total=20, prevalence=Reported("0.5"))
    assert r.splits[1] == "n_pos = 10, n_neg = 10: grain 1/200, nearest 175/200 = 0.875, FEASIBLE"


# n_total = 12, prevalence "0.1": [0.05, 0.15] × 12 = [0.6, 1.8] gives n_pos = 1; truncated,
# [0.05, 0.2) × 12 = [0.6, 2.4) also gives 2. AUC ".02" is [0.015, 0.025]: × 22 (1 × 11)
# = [0.33, 0.55], none, truncated [0.33, 0.66), none; × 40 (2 × 10) = [0.6, 1.0] holds
# 1/40 = 0.025. So it fits only with the prevalence truncated: tier 2.
def test_split_from_truncated_prevalence_is_tier_2():
    r = auc(".02", n_total=12, prevalence=Reported("0.1"))
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert r.splits[1] == (
        "n_pos = 2, n_neg = 10: grain 1/40, nearest 0/40 = 0 and 1/40 = 0.025, "
        "UNUSUAL_ROUNDING (prevalence fits only truncated or rounded twice)"
    )


# "50%" with n_total = 21: [0.495, 0.505] × 21 = [10.395, 10.605], no split (not even
# truncated: [0.495, 0.51) × 21 = [10.395, 10.71)). The flag is two-by-two's.
def test_prevalence_without_split_is_not_checkable():
    r = auc(".873", n_total=21, prevalence=Reported("50%"))
    assert r.tier is Tier.NOT_CHECKABLE
    assert "two-by-two" in r.explanation


# A split whose AUC cannot fail makes the whole result NOT_CHECKABLE: n_total = 100,
# prevalence "0.5" allows 45..55, and 45 × 55 = 2,475 pairs: every 3-decimal AUC fits.
def test_prevalence_with_uncheckable_split_is_not_checkable():
    assert auc(".873", n_total=100, prevalence=Reported("0.5")).tier is Tier.NOT_CHECKABLE


@pytest.mark.parametrize(
    "kwargs, message",
    [
        ({"value": "1.2", "n_pos": 10, "n_neg": 10}, "between 0 and 1"),
        ({"value": "-.5", "n_pos": 10, "n_neg": 10}, "between 0 and 1"),
        ({"value": ".8", "n_pos": 0, "n_neg": 10}, "n_pos must be at least 1"),
        ({"value": ".8", "n_pos": 10}, "give both n_pos and n_neg"),
        ({"value": ".8"}, "give n_pos and n_neg, or n_total"),
        ({"value": ".8", "n_total": 20}, "give n_pos and n_neg, or n_total"),
        ({"value": ".8", "n_pos": 10, "n_neg": 10, "n_total": 20}, "not both"),
    ],
)
def test_input_errors(kwargs, message):
    value = kwargs.pop("value")
    with pytest.raises(InputError, match=message):
        auc(value, **kwargs)


def test_percent_auc_reads_as_proportion():
    assert auc("87.3%", 10, 10).tier is Tier.INFEASIBLE
    assert auc("87.5%", 10, 10).tier is Tier.FEASIBLE


# --- Property test: an honest empirical AUC is never flagged ---------------------------
# Data with many ties (scores 0..4, a crude rating scale) and small groups; the AUC is
# U / (n_pos n_neg) from SciPy's Mann-Whitney U (ties counting ½), computed exactly,
# then rounded to 2 and 3 decimals both ways. Every result must be FEASIBLE or
# NOT_CHECKABLE: never a flag and never tier 2.
def test_property_honest_aucs_never_flag():
    rng = random.Random(20261219)
    for _ in range(1500):
        n_pos, n_neg = rng.randint(1, 25), rng.randint(1, 25)
        levels = rng.choice([3, 5, 50])
        pos = [rng.randrange(levels) + rng.random() * (levels == 50) for _ in range(n_pos)]
        neg = [rng.randrange(levels) for _ in range(n_neg)]
        u = mannwhitneyu(pos, neg, alternative="two-sided").statistic
        exact = Fraction(round(2 * u), 2 * n_pos * n_neg)  # U is a multiple of ½
        assert abs(float(exact) - u / (n_pos * n_neg)) < 1e-12
        for decimals in (2, 3):
            for mode in (ROUND_HALF_UP, ROUND_HALF_EVEN):
                r = auc(round_fraction(exact, decimals, mode), n_pos, n_neg)
                assert r.tier in (Tier.FEASIBLE, Tier.NOT_CHECKABLE), (n_pos, n_neg, exact, r)


# Without ties (every value distinct), U is whole and the finer grain holds.
def test_property_honest_aucs_without_ties_never_flag():
    rng = random.Random(20261220)
    for _ in range(800):
        n_pos, n_neg = rng.randint(1, 30), rng.randint(1, 30)
        values = rng.sample(range(10_000), n_pos + n_neg)
        u = mannwhitneyu(values[:n_pos], values[n_pos:], alternative="two-sided").statistic
        assert u == int(u)
        exact = Fraction(int(u), n_pos * n_neg)
        for decimals in (2, 3):
            r = auc(round_fraction(exact, decimals), n_pos, n_neg, no_ties=True)
            assert r.tier in (Tier.FEASIBLE, Tier.NOT_CHECKABLE), (n_pos, n_neg, exact, r)
