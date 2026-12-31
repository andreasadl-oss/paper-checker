"""A value rounded twice (93.846 -> 93.85 -> 93.9) is tier 2, never a flag, in
every check that reads printed numbers (issue #76, ADR 0003).

The interval itself is worked in tests/test_reported.py. Here, for each
check: an invented example worked by hand, in which one printed value is off
by more than half a unit but comes from its true value in two honest
roundings, and which the explanation calls "rounded twice"; and a seeded
property test on honest invented data whose values were rounded twice.
"""

import math
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP
from fractions import Fraction as F

import numpy as np
import pytest
from scipy import stats

from dtacheck.checks.auc_grain import check_auc_grain
from dtacheck.checks.chi_squared import check_chi_squared
from dtacheck.checks.contingency import check_two_by_two
from dtacheck.checks.cutoff_table import check_cutoff_table
from dtacheck.checks.debit import check_debit
from dtacheck.checks.f_to_p import check_f_to_p
from dtacheck.checks.grim import check_grim
from dtacheck.checks.grim_percentage import check_grim_percentage
from dtacheck.checks.grimmer import check_grimmer
from dtacheck.checks.independent_t import check_independent_t
from dtacheck.checks.multiple_testing import check_multiple_testing
from dtacheck.checks.odds_ratio_ci import check_odds_ratio_ci
from dtacheck.checks.one_way_anova import check_one_way_anova
from dtacheck.checks.paired_t import check_paired_t
from dtacheck.checks.regression import check_regression
from dtacheck.checks.roc_curve import check_roc_curve
from dtacheck.checks.scatter_stats import check_scatter_stats
from dtacheck.checks.sd_or_se import check_sd_or_se
from dtacheck.checks.sd_range import check_sd_range
from dtacheck.checks.sens_spec_ci import check_sens_spec_ci
from dtacheck.checks.simple_errors import check_percentage_sum, check_summary_order
from dtacheck.checks.statistic_to_p import check_statistic_to_p
from dtacheck.checks.z_or_q import check_z_or_q
from dtacheck.reported import CutoffRow, Group, Reported, ReportedP
from dtacheck.result import Tier
from rounding import round_twice

R, P = Reported, ReportedP
WALD_CI = dict(method="wald", level_95=True, one_result_per_patient=True)
TWO_GROUPS = [Group(R("10.000"), R("2.000"), 20), Group(R("11.703"), R("3.000"), 20)]
# n = 2 with the values 0 and 2.1: SD 2.1/√2 = 1.4849.
TWO_VALUES = dict(minimum=R("0.00"), maximum=R("2.10"), n=2)

EXAMPLES = {
    # The issue's: TP 61, FP 4, PPV 61/65 = 93.846% -> 93.85 -> 93.9.
    "two-by-two": lambda: check_two_by_two(n_pos=80, n_neg=80, tp=61, fp=4, ppv=R("93.9%"), ppv_npv_from_sample=True),
    # Sensitivity 61/65 again, beside specificity 26/40; at the next cutoff 52/65 = 80% and 30/40.
    "cutoff-table": lambda: check_cutoff_table(n_pos=65, n_neg=40, rows=[
        CutoffRow("5", {"sensitivity": R("93.9%"), "specificity": R("65.0%")}),
        CutoffRow("6", {"sensitivity": R("80.0%"), "specificity": R("75.0%")})]),
    # 103/21 = 4.90476 -> 4.905 -> 4.91.
    "grim": lambda: check_grim(mean=R("4.91"), n=21, integer_data=True),
    # Scores 1, 1, 3, 5: sum 10, sum of squares 36, SD √((36 - 25)/3) = 1.91485 -> 1.915 -> 1.92.
    "grimmer": lambda: check_grimmer(mean=R("2.50"), sd=R("1.92"), n=4, integer_data=True),
    # 3 of 7: mean .42857, SD √(12/42) = .53452 -> .535 -> .54 (over n: .49487).
    "debit": lambda: check_debit(mean=R("0.43"), sd=R("0.54"), n=7, binary_data=True),
    # 22/37 = 59.459% -> 59.5 -> 60.
    "grim-percentage": lambda: check_grim_percentage(percentage=R("60%"), n=37, binary_data=True),
    "grim-percentage, count": lambda: check_grim_percentage(percentage=R("60%"), n=37, count=22, binary_data=True),
    # Over n up to 11 the shares nearest above 45% are 5/11 = 45.4545% -> 45.455 -> 45.46; n = 9 has 44.44%.
    "grim-percentage, max_n": lambda: check_grim_percentage(percentage=R("45.46%"), max_n=11, binary_data=True),
    # 21/22 (n_pos 1, n_neg 11, ties possible) = .954545 -> .955 -> .96.
    "auc-grain": lambda: check_auc_grain(auc=R(".96"), n_pos=1, n_neg=11, empirical_auc=True),
    # Prevalence 5/11 = 45.4545% -> 45.455 -> 45.46; n_pos 5, n_neg 6, AUC 57/60 = .95.
    "auc-grain, prevalence": lambda: check_auc_grain(
        auc=R(".950"), n_total=11, prevalence=R("45.46%"), empirical_auc=True),
    # One corner at FP 1 of 7, TP 5 of 6: area (1 + 5/6 - 1/7)/2 = 71/84 = .84524 -> .85 -> .9.
    "roc-curve": lambda: check_roc_curve(
        corners=[("0.143", "0.833")], tolerance="0.01", n_pos=6, n_neg=7, empirical_curve=True, auc=R("0.9")),
    # The corner is the operating point: TP 22 of 37 (59.459%, above), FP 0.
    "roc-curve, operating point": lambda: check_roc_curve(
        corners=[("0", "0.595")], tolerance="0.01", n_pos=37, n_neg=7, empirical_curve=True,
        sensitivity=R("60%"), specificity=R("100%")),
    # One point, read at 1.46 ± .001: its median, 1.46 -> 1.5 -> 2.
    "scatter-stats": lambda: check_scatter_stats(
        markers=[("1.46", "3")], tolerance_x="0.001", tolerance_y="0.001", n=1, one_sample=True, x_median=R("2")),
    # Wald for 41/50: SE √(.82 × .18 / 50) = .054332, limits .713511 and .926489 -> 92.65 -> 92.7.
    "sens-spec-ci": lambda: check_sens_spec_ci(
        metric="sensitivity", lower=R("71.4%"), upper=R("92.7%"), n_pos=50, n_neg=50, sensitivity=R("82.0%"), **WALD_CI),
    # The CI rounded once, the PPV twice: TP 61 of 80, .7625 ± 1.96 × .04758
    # = .6693 to .8557, and the issue's PPV 61/65.
    "sens-spec-ci, table": lambda: check_sens_spec_ci(
        metric="sensitivity", lower=R("66.9%"), upper=R("85.6%"), n_pos=80, n_neg=80, fp=4,
        sensitivity=R("76.3%"), ppv=R("93.9%"), ppv_npv_from_sample=True, **WALD_CI),
    # Pearson 80 (20 × 33 - 20 × 7)² / (40 × 40 × 27 × 53) = 9.44794 -> 9.45 -> 9.5.
    "chi-squared": lambda: check_chi_squared(table=[[20, 20], [7, 33]], chi2=R("9.5")),
    # Pearson 100 × 150² / (50 × 50 × 17 × 83) = .637845, p = .424492 -> .4245 -> .425.
    "chi-squared, p": lambda: check_chi_squared(table=[[10, 40], [7, 43]], p=P("= .425"), test="chi-squared"),
    # t = 1.983 / √(4/20 + 9/20) = 2.4596 -> 2.5 -> 3 (Student and Welch: equal ns).
    "independent-t": lambda: check_independent_t(
        mean1=R("10.000"), sd1=R("2.000"), n1=20, mean2=R("11.983"), sd2=R("3.000"), n2=20, t=R("-3"), df=R("38")),
    # The largest t is at r = 1: 1.000 √20 / (3 - 2) = 4.4721 -> 4.5 -> 5.
    "paired-t": lambda: check_paired_t(
        mean1=R("11.000"), sd1=R("2.000"), mean2=R("10.000"), sd2=R("3.000"), n=20, t=R("5"), df=R("19")),
    # Two groups: F = t² = 1.703² / .65 = 4.4619 -> 4.5 -> 5.
    "one-way-anova": lambda: check_one_way_anova(groups=TWO_GROUPS, f=R("5"), df1=R("1"), df2=R(str(sum(g.n for g in TWO_GROUPS) - 2))),
    # F(2, 6): p = (6 / (6 + 2 × 5.459))³ = .35465³ = .04460 -> .045 -> .05 (halves up).
    "f-to-p": lambda: check_f_to_p(f=R("5.459"), df1=2, df2=6, p=P("= .05"), ordinary_p=True),
    # The same p as "≥ .05", a rounded number.
    "f-to-p, at least": lambda: check_f_to_p(f=R("5.459"), df1=2, df2=6, p=P(">= .05"), ordinary_p=True),
    # Z = 2.0085: two-sided p = .04459 -> .045 -> .05.
    "z-or-q": lambda: check_z_or_q(z=R("2.0085"), p=P("= .05"), ordinary_p=True),
    # χ²(1) = 2.0085² = 4.0341: the same p.
    "z-or-q, q": lambda: check_z_or_q(q=R("4.0341"), df=1, p=P("= .05"), ordinary_p=True),
    "statistic-to-p": lambda: check_statistic_to_p(chi2=R("4.0341"), df=1, p=P("= .05"), ordinary_p=True),
    # B / SE = 1.000 / 0.407 = 2.4570 -> 2.5 -> 3.
    "regression": lambda: check_regression(coefficient=R("1.000"), se=R("0.407"), statistic=R("3"), statistic_name="t"),
    # B, the midpoint of -1.000 and 5.920: 2.46 -> 2.5 -> 3.
    "odds-ratio-ci": lambda: check_odds_ratio_ci(
        estimate=R("3"), lower=R("-1.000"), upper=R("5.920"), wald=True),
    # Raw .0446 -> .045 -> .05; the adjusted value is .0446 too (Holm's last).
    "multiple-testing": lambda: check_multiple_testing(
        raw=[P("= .010"), P("= .05")], adjusted=[P("= .020"), P("= .0446")]),
    # BH, m = 2: 2 × .0223 = .0446 -> .045 -> .05.
    "multiple-testing, BH": lambda: check_multiple_testing(
        raw=[P("= .0223"), P("= .900")], adjusted=[P("= .05"), P("= .900")], benjamini_hochberg=True),
    # Of 2,000: ten categories of 109 (5.45% -> 5.5 -> 6) and one of 910
    # (45.5% -> 46): 106%, with eleven halves at least 100.5%.
    "percentage-sum": lambda: check_percentage_sum(
        percentages=[R("6%")] * 10 + [R("46%")], mutually_exclusive=True),
    # Median and Q3 both 8.46: 8.46 -> 8.5 -> 9.
    "summary-order": lambda: check_summary_order(median=R("9"), q3=R("8.46")),
    # SD 1.4849 -> 1.5 -> 2; the bounds reach 2.11/√2 = 1.4920 at most.
    "sd-range": lambda: check_sd_range(sd=R("2"), **TWO_VALUES),
    "sd-or-se": lambda: check_sd_or_se(
        mean=R("1.05"), spread=R("2"), labelled="sd", n=2, lower_bound=R("0.00"), upper_bound=R("2.10"), bounds="observed"),
}


@pytest.mark.parametrize("name", EXAMPLES)
def test_rounded_twice_is_tier_two(name):
    r = EXAMPLES[name]()
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert "rounded twice" in r.explanation and "truncated" not in r.explanation


# Two values, one that fits only truncated (2/3 = 66.667%, printed 66.6%)
# and one only rounded twice (61/65 = 93.846%, printed 93.9%): neither
# reading alone does, so both are named.
def test_a_mix_names_both():
    r = check_two_by_two(n_pos=65, n_neg=3, sensitivity=R("93.9%"), specificity=R("66.6%"))
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert "if some value was truncated or rounded twice" in r.explanation


# χ² and p are tried apart, so each has its own reading: the χ² rounded twice
# (above), the p, .00211387 (which rounds to .0021139), truncated to .0021138.
def test_chi_squared_names_each_values_own_reading():
    r = check_chi_squared(table=[[20, 20], [7, 33]], chi2=R("9.5"), p=P("= .0021138"), test="chi-squared")
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert "a value was rounded twice and another truncated instead of rounded" in r.explanation


# --- Properties: honest data, values rounded once or twice, are never flagged ---------

class Printer:
    """Prints a value rounded once or in two steps (one, two or three extra
    decimals, halves up or to even), at random."""

    def __init__(self, seed: int) -> None:
        self.rng = np.random.default_rng([76, seed])

    def __call__(self, x: float | F, decimals: int) -> str:
        extra = int(self.rng.integers(0, 4))
        mode = (ROUND_HALF_UP, ROUND_HALF_EVEN)[self.rng.integers(2)]
        return round_twice(x, decimals, extra, mode)

    def percent(self, x: F, decimals: int) -> Reported:
        return R(self(100 * x, decimals) + "%")

    def int(self, low: int, high: int) -> int:
        """From low to high, both included."""
        return int(self.rng.integers(low, high + 1))


def _cells(say):
    n_pos, n_neg = say.int(5, 150), say.int(5, 150)
    return say.int(1, n_pos), n_pos, say.int(1, n_neg), n_neg  # TP, n_pos, TN, n_neg


def _two_by_two(say):
    tp, n_pos, tn, n_neg = _cells(say)
    d, n = say.int(0, 2), n_pos + n_neg
    return check_two_by_two(
        n_pos=n_pos, n_neg=n_neg, sensitivity=say.percent(F(tp, n_pos), d), specificity=say.percent(F(tn, n_neg), d),
        ppv=say.percent(F(tp, tp + n_neg - tn), d), npv=say.percent(F(tn, tn + n_pos - tp), d),
        accuracy=say.percent(F(tp + tn, n), d), prevalence=say.percent(F(n_pos, n), d),
        ppv_npv_from_sample=bool(say.int(0, 1)))


def _cutoff_table(say):
    n_pos, n_neg = say.int(5, 60), say.int(5, 60)
    tps = sorted((say.int(0, n_pos) for _ in range(3)), reverse=True)
    tns = sorted(say.int(0, n_neg) for _ in range(3))
    return check_cutoff_table(n_pos=n_pos, n_neg=n_neg, rows=[
        CutoffRow(str(i), {"sensitivity": say.percent(F(tp, n_pos), 1), "specificity": say.percent(F(tn, n_neg), 1)})
        for i, (tp, tn) in enumerate(zip(tps, tns))])


def _scores(say):
    n = say.int(2, 40)
    return [say.int(1, 7) for _ in range(n)]


def _variance(xs, over):
    mean = F(sum(xs), len(xs))
    return sum((x - mean) ** 2 for x in xs) / over


def _grim(say):
    xs = _scores(say)
    return check_grim(mean=R(say(F(sum(xs), len(xs)), 2)), n=len(xs), integer_data=True)


def _grimmer(say):
    xs = _scores(say)
    sd = math.sqrt(_variance(xs, len(xs) - 1))
    return check_grimmer(mean=R(say(F(sum(xs), len(xs)), 2)), sd=R(say(sd, 2)), n=len(xs), integer_data=True)


def _debit(say):
    n = say.int(2, 90)
    k = say.int(0, n)
    sd = math.sqrt(k * (n - k) / (n * (n - say.int(0, 1))))
    return check_debit(mean=R(say(F(k, n), 2)), sd=R(say(sd, 2)), n=n, binary_data=True)


def _grim_percentage(say):
    n = say.int(1, 900)
    k = say.int(0, n)
    how = [dict(n=n), dict(n=n, count=k), dict(max_n=n + 5, count=k)][say.int(0, 2)]
    return check_grim_percentage(percentage=say.percent(F(k, n), 1), binary_data=True, **how)


def _auc_grain(say):
    a, b = say.int(1, 15), say.int(1, 15)
    k = say.int(a * b, 2 * a * b)
    sizes = [dict(n_pos=a, n_neg=b), dict(n_total=a + b, prevalence=say.percent(F(a, a + b), 1))][say.int(0, 1)]
    return check_auc_grain(auc=R(say(F(k, 2 * a * b), 3)), empirical_auc=True, **sizes)


def _roc_curve(say):
    a, b = say.int(3, 15), say.int(3, 15)
    tp, fp = say.int(1, a), say.int(0, b - 1)
    area = (1 + F(tp, a) - F(fp, b)) / 2
    return check_roc_curve(
        corners=[(f"{fp / b:.6f}", f"{tp / a:.6f}")], tolerance="0.001", n_pos=a, n_neg=b, empirical_curve=True,
        sensitivity=say.percent(F(tp, a), 1), specificity=say.percent(F(b - fp, b), 1), auc=R(say(area, 2)))


def _scatter_stats(say):
    xs = [round(float(x), 3) for x in say.rng.normal(50, 12, size=9)]
    median, mean = sorted(F(str(x)) for x in xs)[4], sum(F(str(x)) for x in xs) / 9
    return check_scatter_stats(
        markers=[(str(x), str(i)) for i, x in enumerate(xs)], tolerance_x="0.0001", tolerance_y="0.0001", n=9,
        one_sample=True, x_median=R(say(median, 1)), x_mean=R(say(mean, 1)))


def _sens_spec_ci(say):
    n = say.int(20, 200)
    x = say.int(math.ceil(n / 2), n)
    test = stats.binomtest(x, n).proportion_ci(method="exact")
    return check_sens_spec_ci(
        metric="sensitivity", lower=say.percent(F(test.low), 1), upper=say.percent(F(test.high), 1), n_pos=n, n_neg=50,
        sensitivity=say.percent(F(x, n), 1), method="clopper-pearson", level_95=True, one_result_per_patient=True)


def _chi_squared(say):
    table = [[say.int(5, 60), say.int(5, 60)] for _ in range(2)]
    x2, p, _, _ = stats.chi2_contingency(table, correction=bool(say.int(0, 1)))
    return check_chi_squared(table=table, chi2=R(say(x2, 2)), p=P("= " + say(p, 3)))


def _samples(say, groups):
    return [say.rng.normal(50 + say.rng.normal(0, 5), 10, size=say.int(5, 60)) for _ in range(groups)]


def _group(say, xs):
    return Group(R(say(float(np.mean(xs)), 1)), R(say(float(np.std(xs, ddof=1)), 1)), len(xs))


def _independent_t(say):
    a, b = _samples(say, 2)
    student = bool(say.int(0, 1))
    test = stats.ttest_ind(a, b, equal_var=student)
    one, two = _group(say, a), _group(say, b)
    return check_independent_t(
        mean1=one.mean, sd1=one.sd, n1=one.n, mean2=two.mean, sd2=two.sd, n2=two.n,
        t=R(say(test.statistic, 2)), p=P("= " + say(test.pvalue, 3)), ordinary_p=True,
        df=R(str(one.n + two.n - 2) if student else say(test.df, 1)))


def _paired_t(say):
    before = say.rng.normal(50, 10, size=say.int(5, 60))
    after = before * say.rng.uniform(0, 1.2) + say.rng.normal(5, 2, size=len(before))
    test = stats.ttest_rel(before, after)
    one, two = _group(say, before), _group(say, after)
    return check_paired_t(
        mean1=one.mean, sd1=one.sd, mean2=two.mean, sd2=two.sd, n=one.n,
        t=R(say(test.statistic, 2)), df=R(str(one.n - 1)), p=P("= " + say(test.pvalue, 3)), ordinary_p=True)


def _one_way_anova(say):
    samples = _samples(say, 3)
    test = stats.f_oneway(*samples)
    return check_one_way_anova(
        groups=[_group(say, xs) for xs in samples], f=R(say(test.statistic, 2)), p=P("= " + say(test.pvalue, 3)),
        df1=R("2"), df2=R(str(sum(map(len, samples)) - 3)), ordinary_p=True)


def _p(say, p):
    return P(["= ", "≥ ", "≤ "][say.int(0, 2)] + say(p, say.int(2, 3)))


def _f_to_p(say):
    df1, df2, f = say.int(1, 5), say.int(5, 100), say.rng.uniform(0.2, 6)
    return check_f_to_p(f=R(say(f, 2)), df1=df1, df2=df2, p=_p(say, stats.f.sf(f, df1, df2)), ordinary_p=True)


def _z_or_q(say):
    z = say.rng.uniform(-3, 3)
    return check_z_or_q(z=R(say(z, 2)), p=_p(say, 2 * stats.norm.sf(abs(z))), ordinary_p=True)


def _statistic_to_p(say):
    df, t = say.int(3, 100), say.rng.uniform(-3, 3)
    return check_statistic_to_p(t=R(say(t, 2)), df=df, p=_p(say, 2 * stats.t.sf(abs(t), df)), ordinary_p=True)


def _regression(say):
    b, se = say.rng.uniform(-2, 2), say.rng.uniform(0.3, 1)
    return check_regression(
        coefficient=R(say(b, 2)), se=R(say(se, 2)), statistic=R(say(b / se, 2)), p=_p(say, 2 * stats.norm.sf(abs(b / se))),
        statistic_name="z", ordinary_p=True)


def _odds_ratio_ci(say):
    b, h = say.rng.uniform(-1, 2), say.rng.uniform(0.2, 1)
    return check_odds_ratio_ci(
        estimate=R(say(math.exp(b), 2)), lower=R(say(math.exp(b - h), 2)), upper=R(say(math.exp(b + h), 2)), wald=True)


def _multiple_testing(say):
    raw = say.rng.uniform(0.001, 0.2, size=5)
    adjusted = stats.false_discovery_control(raw)
    return check_multiple_testing(
        raw=[P("= " + say(p, 3)) for p in raw], adjusted=[P("= " + say(q, 2)) for q in adjusted], benjamini_hochberg=True)


def _percentage_sum(say):
    counts = [say.int(1, 40) for _ in range(say.int(2, 14))]
    return check_percentage_sum(
        percentages=[say.percent(F(c, sum(counts)), 0) for c in counts], mutually_exclusive=True)


def _summary_order(say):
    q1, median, q3 = sorted(50 + say.rng.exponential(0.4, size=3))
    return check_summary_order(q1=R(say(q1, 1)), median=R(say(median, 0)), q3=R(say(q3, 1)))


def _few_values(say):
    xs = [F(say.int(0, 400), 100) for _ in range(say.int(2, 4))]
    if max(xs) == min(xs):
        xs[0] += 1
    return xs, F(sum(xs), len(xs)), math.sqrt(_variance(xs, len(xs) - 1))


def _sd_range(say):
    xs, mean, sd = _few_values(say)
    return check_sd_range(
        sd=R(say(sd, 1)), minimum=R(say(min(xs), 1)), maximum=R(say(max(xs), 1)), n=len(xs), mean=R(say(mean, 1)))


def _sd_or_se(say):
    xs, mean, sd = _few_values(say)
    return check_sd_or_se(
        mean=R(say(mean, 1)), spread=R(say(sd / math.sqrt(len(xs)), 1)), labelled="se", n=len(xs),
        lower_bound=R(say(min(xs), 1)), upper_bound=R(say(max(xs), 1)), bounds="observed")


# Each with the number of draws.
HONEST = {
    "two-by-two": (_two_by_two, 300), "cutoff-table": (_cutoff_table, 150), "grim": (_grim, 400),
    "grimmer": (_grimmer, 300), "debit": (_debit, 400), "grim-percentage": (_grim_percentage, 400),
    "auc-grain": (_auc_grain, 400), "roc-curve": (_roc_curve, 300), "scatter-stats": (_scatter_stats, 100),
    "sens-spec-ci": (_sens_spec_ci, 150), "chi-squared": (_chi_squared, 200), "independent-t": (_independent_t, 200),
    "paired-t": (_paired_t, 200), "one-way-anova": (_one_way_anova, 100), "f-to-p": (_f_to_p, 300),
    "z-or-q": (_z_or_q, 300), "statistic-to-p": (_statistic_to_p, 300), "regression": (_regression, 200),
    "odds-ratio-ci": (_odds_ratio_ci, 300), "multiple-testing": (_multiple_testing, 200),
    "percentage-sum": (_percentage_sum, 300), "summary-order": (_summary_order, 300), "sd-range": (_sd_range, 300),
    "sd-or-se": (_sd_or_se, 300),
}


@pytest.mark.parametrize("name", HONEST)
def test_property_values_rounded_twice_never_flag(name):
    draw, times = HONEST[name]
    say = Printer(list(HONEST).index(name))
    for i in range(times):
        r = draw(say)
        assert r.tier is not Tier.INFEASIBLE, (i, r.explanation)
