"""Tests for the STALT note, `p-far-below-threshold` (catalogue no. 11).

Heathers (2025) §4.7.1, "Assessing p-values with STALT" (Smaller Than A
Lowest Threshold), pp. 30-31: a p printed as a threshold ("p < 0.05") may
hide a recomputed p far smaller. That is true, not impossible, so it is a
note, never a tier (docs/adr/0003, 0013).

The criterion is this project's convention, not the book's ("a good deal of
subjective judgment", p. 30): the note fires when the p is printed as a
threshold claim ("<", "<=", or "= .000", read as below .0005) and every
reading that fits the reported p has its whole recomputed p range below
threshold × 10^-k, k = 6 by default (issue 30). The evidence carries the gap,
`threshold_gap`, whenever the p is a threshold claim and a reading fits.

Every check that recomputes p carries it: independent-t, paired-t,
one-way-anova, chi-squared, f-to-p, z-or-q, regression, statistic-to-p.
Except for the book's, the examples are hand-worked (ADR 0010).
"""

import pytest

from dtacheck.checks.chi_squared import check_chi_squared
from dtacheck.checks.f_to_p import check_f_to_p
from dtacheck.checks.independent_t import check_independent_t
from dtacheck.checks.one_way_anova import check_one_way_anova
from dtacheck.checks.paired_t import check_paired_t
from dtacheck.checks.regression import check_regression
from dtacheck.checks.statistic_to_p import check_statistic_to_p
from dtacheck.checks.z_or_q import check_z_or_q
from dtacheck.errors import InputError
from dtacheck.reported import Group, Reported, ReportedP
from dtacheck.result import Tier

STALT = "p-far-below-threshold"
R, P = Reported, ReportedP


def notes(result):
    return [n.code for n in result.notes]


# --- Book example 1, §4.7.1 p. 30 (invented by the book) ---------------------------
# Group A 5.5 (2.1), n = 125; Group B 10.1 (1.9), n = 131; "p<0.05".
# Student: s²p = (124 × 4.41 + 130 × 3.61) / 254 = 4.0006, t = 4.6 / sqrt(4.0006 ×
# (1/125 + 1/131)) = 4.6 / 0.25009 = 18.39, df 254, two-sided p = 1.3e-48; Welch
# t = 18.35, p = 3.9e-48. The book prints t = 18.79, p ≈ 3e-50: no reading gives
# that (docs/book-errata.md, entry 13). Over the printed values' rounding intervals
# the largest p of any reading is 4.6e-45, about 43 orders of magnitude below .05,
# far below the cut .05 × 10^-6 = 5e-8. FEASIBLE, with the note.
def test_book_example_1_hides_a_p_of_1e_48():
    r = check_independent_t(
        mean1=R("5.5"), sd1=R("2.1"), n1=125, mean2=R("10.1"), sd2=R("1.9"), n2=131, p=P("p<0.05"), test="student", ordinary_p=True,
    )
    assert r.tier is Tier.FEASIBLE
    assert notes(r) == [STALT]
    assert "43.0 orders of magnitude below the threshold 0.05" in r.threshold_gap
    assert "5.00e-08" in r.notes[0].text


# --- Book example 2, §4.7.1 p. 31: Mohammadi et al. (2021) via Manouchehri et al. (2024)
# 16.17 (5.14) against 9.98 (3.50), both n = 66, "p < 0.001". The book's code (Welch's
# SE with Student's df, erratum 8; equal n, so Student's SE is the same) gives
# t = 8.09, p = 3.734256e-13. Welch (df ≈ 115) gives 7.1e-13. Every reading fits
# "< 0.001". Over the rounding intervals the largest Welch two-sided p is 7.92e-13;
# the check bounds it at 7.99e-13, as it takes t and Welch's df as independent
# ranges (independent_t.py), which errs towards no note: 9.1 orders of magnitude
# below .001, below the cut 1e-9. Note.
MOHAMMADI = dict(mean1=R("16.17"), sd1=R("5.14"), n1=66, mean2=R("9.98"), sd2=R("3.50"), n2=66, p=P("< 0.001"), test="student",
                 ordinary_p=True)


def test_book_example_2_hides_a_p_of_4e_13():
    r = check_independent_t(**MOHAMMADI)
    assert r.tier is Tier.FEASIBLE
    assert notes(r) == [STALT]
    assert r.threshold_gap.startswith("every fitting reading recomputes p at most 7.99e-13, 9.1 orders")


# k is settable: with k = 10 the cut is 1e-13, and 7.99e-13 is above it: no note,
# though the evidence still shows the gap.
def test_k_settable():
    r = check_independent_t(**MOHAMMADI, stalt_k=10)
    assert notes(r) == []
    assert "9.1 orders of magnitude" in r.threshold_gap
    assert "10^-10 = 1.00e-13" in r.threshold_gap


@pytest.mark.parametrize("k", [0, -1, 2.5, True])
def test_k_must_be_a_whole_number_of_at_least_one(k):
    with pytest.raises(InputError, match="stalt_k"):
        check_independent_t(**MOHAMMADI, stalt_k=k)


# --- One test per check that carries the note -----------------------------------------
# paired-t: 20.0 (2.0) and 10.0 (2.0), n = 50, "< .001". The SD of the differences is at
# most 2 + 2 = 4 (r = -1), so t ≥ 10 / (4 / √50) = 17.7 with df 49: p ≤ 1e-22 for every
# correlation.
def test_paired_t():
    r = check_paired_t(mean1=R("20.0"), sd1=R("2.0"), mean2=R("10.0"), sd2=R("2.0"), n=50, p=P("< .001"), test="paired-t",
                       ordinary_p=True)
    assert r.tier is Tier.FEASIBLE
    assert notes(r) == [STALT]


# one-way-anova: three groups of 30 with means 10, 15, 20 and SD 2: F ≈ 208, p ≈ 1e-33.
def test_one_way_anova():
    groups = [Group(R(m), R("2.0"), 30) for m in ("10.0", "15.0", "20.0")]
    r = check_one_way_anova(groups=groups, p=P("< .001"), test="anova", ordinary_p=True)
    assert r.tier is Tier.FEASIBLE
    assert notes(r) == [STALT]


# chi-squared: [[90, 10], [10, 90]]: Pearson χ² = 128, p ≈ 1e-29; Yates and Fisher
# likewise tiny. "< .001" fits every method; all are below 1e-9.
def test_chi_squared():
    r = check_chi_squared(table=[[90, 10], [10, 90]], p=P("< .001"), test="chi-squared")
    assert r.tier is Tier.FEASIBLE
    assert notes(r) == [STALT]


# A flag that rests on the χ² while the p's methods fit keeps the note (ADR 0013):
# a χ² of 5.00 fits no method (Pearson gives 128), so the result is INFEASIBLE, but
# "< .001" fits, and the recomputed p lies far below it.
def test_chi_squared_flag_on_the_statistic_keeps_the_note():
    r = check_chi_squared(table=[[90, 10], [10, 90]], chi2=R("5.00"), p=P("< .001"), test="chi-squared")
    assert r.tier is Tier.INFEASIBLE
    assert notes(r) == [STALT]


# f-to-p: F(1, 100) = 120.5: p ≈ 2e-18.
def test_f_to_p():
    r = check_f_to_p(f=R("120.5"), df1=1, df2=100, p=P("< .001"), ordinary_p=True)
    assert r.tier is Tier.FEASIBLE
    assert notes(r) == [STALT]


# z-or-q: Z = 8.50, two-sided p = 1.9e-17; Q(2) = 80.0, p = e^-40 ≈ 4e-18.
def test_z_and_q():
    assert notes(check_z_or_q(z=R("8.50"), p=P("< .001"), ordinary_p=True)) == [STALT]
    assert notes(check_z_or_q(q=R("80.0"), df=2, p=P("< .001"), ordinary_p=True)) == [STALT]


# "= .000" is read as below .0005, a threshold: Z = 8.50 is far below it too
# (cut .0005 × 10^-6 = 5e-10).
def test_printed_zero_is_a_threshold():
    r = check_z_or_q(z=R("8.50"), p=P("= .000"), ordinary_p=True)
    assert notes(r) == [STALT]
    assert "threshold 0.0005" in r.threshold_gap


# regression: B = 1.20, SE = 0.10, t = 12.0 with df 200: p ≈ 1e-25.
def test_regression():
    r = check_regression(coefficient=R("1.20"), se=R("0.10"), statistic=R("12.0"), p=P("< .001"), df=200,
                         statistic_name="t", ordinary_p=True)
    assert r.tier is Tier.FEASIBLE
    assert notes(r) == [STALT]


# statistic-to-p: r = .80 with df 100: t = .8 × 10 / .6 = 13.3, p ≈ 1e-23.
def test_statistic_to_p():
    r = check_statistic_to_p(r=R(".80"), df=100, p=P("< .001"), ordinary_p=True)
    assert r.tier is Tier.FEASIBLE
    assert notes(r) == [STALT]


# --- When the note does not fire ----------------------------------------------------------
# A threshold p near its recomputed value: F(1, 23) = 12.5 gives p ≈ .0018, under "< .01"
# but only 0.7 orders of magnitude below. No note; the gap is still in the evidence.
def test_threshold_near_its_recomputed_p_gets_no_note():
    r = check_f_to_p(f=R("12.5"), df1=1, df2=23, p=P("< .01"), ordinary_p=True)
    assert r.tier is Tier.FEASIBLE
    assert notes(r) == []
    assert "0.7 orders of magnitude below the threshold 0.01" in r.threshold_gap


# No reading fits the p: no recomputed p to compare, so no STALT note and no
# gap. F(1, 100) = 1.00 gives p ≈ .32, not "< .001" (and across .05: the
# decision-error note, issue 33).
def test_no_fitting_reading_gets_no_note():
    r = check_f_to_p(f=R("1.00"), df1=1, df2=100, p=P("< .001"), ordinary_p=True)
    assert r.tier is Tier.INFEASIBLE
    assert STALT not in notes(r)
    assert r.threshold_gap == ""


# A recomputed p below the smallest double (t = 100 with df 1000) underflows to 0:
# the gap says so instead of counting orders of magnitude, and the note fires.
def test_underflowing_p_is_far_below():
    r = check_statistic_to_p(t=R("100.0"), df=1000, p=P("< .05"), ordinary_p=True)
    assert notes(r) == [STALT]
    assert r.threshold_gap.startswith(
        "every fitting reading recomputes p too small to compute (it underflows to 0), "
        "far below the threshold 0.05 that '< .05' states;"
    )


# A p printed as a value, not a threshold, makes no STALT claim: no gap.
def test_exact_p_is_not_a_threshold():
    r = check_f_to_p(f=R("6.193"), df1=1, df2=23, p=P("= .021"), ordinary_p=True)
    assert r.threshold_gap == ""
    assert notes(r) == []


# "≤ .001" states the threshold .001 too.
def test_less_or_equal_is_a_threshold():
    assert notes(check_f_to_p(f=R("120.5"), df1=1, df2=100, p=P("≤ .001"), ordinary_p=True)) == [STALT]


# If one fitting reading is not far below, there is no note: Z = 3.30 two-sided gives
# p ≈ .00097 under "< .001", and no reading is below 1e-9.
def test_every_fitting_reading_must_be_far_below():
    r = check_z_or_q(z=R("3.30"), p=P("< .001"), ordinary_p=True)
    assert r.tier is Tier.FEASIBLE
    assert notes(r) == []
