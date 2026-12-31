"""Tests for the one-way ANOVA check (catalogue check #13).

Implements Heathers (2025) §4.2.3, "One-way ANOVA": F and its p can be
recomputed from each group's mean, SD and size. The book's R code (pp.
16-17):

    o.mean  <- sum(n * means) / sum(n)
    dfb     <- k - 1;  dfw <- sum(n) - k
    MSb     <- sum(n * (means - o.mean)^2) / (k - 1)
    MSw     <- sum((n - 1) * SDs^2) / dfw
    F_value <- MSb / MSw
    p_value <- pf(F_value, dfb, dfw, lower.tail = FALSE)

Printed means and SDs stand for their rounding intervals, so F and p are
ranges. MSw grows with every SD, so its range comes from the SDs' ends.
MSb (the weighted spread of the means) is smallest where the means' intervals
come closest together, and largest at a corner of the box of means. p is the
upper tail of F(k - 1, N - k), falling as F rises. A result is flagged only
if the ranges miss the reported values under every reading.

The expected ranges below were computed independently of the check, by
enumerating every corner of the box of means (for the largest MSb) and
minimising numerically (for the smallest), with SciPy's F tail (R's pf).
"""

from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP

import numpy as np
import pytest
from scipy import stats

from dtacheck.checks.one_way_anova import Group, check_one_way_anova
from dtacheck.errors import InputError
from dtacheck.recompute import Fit
from dtacheck.reported import Reported, ReportedP
from dtacheck.result import Tier
from rounding import round_float

CLASSIC = "classic (pooled variance)"
WELCH = "Welch (unequal variances)"
BROWN_FORSYTHE = "Brown-Forsythe (F*)"


def anova(groups, f=None, p=None, df2=None):
    """groups: (mean, sd, n) as printed, n a whole number. The paper is taken to
    name an ANOVA, whose own p it prints; without `df2`, the F has the classic
    df. When a value is tested at all: test_by_df.py."""
    df1, classic = max(len(groups) - 1, 1), max(sum(n for *_, n in groups) - len(groups), 1)
    return check_one_way_anova(
        groups=[Group(mean=Reported(m), sd=Reported(s), n=n) for m, s, n in groups],
        f=None if f is None else Reported(f),
        p=None if p is None else ReportedP(p),
        df1=Reported(str(df1)), df2=Reported(df2 or str(classic)), test="anova", ordinary_p=True,
    )


# --- Book example, §4.2.3 (pp. 16-17) -------------------------------------------
# An online calculator, then R: means 1.52, 1.86, 1.33; SDs 2.5, 2.1, 0.94;
# n 20, 21, 19. The calculator's table: SS between 2.9058 (df 2), SS within
# 222.8548 (df 57), F 0.3716, p 0.6913; R prints F = 0.3716134 and
# p = 0.6912792. By hand:
#     grand mean = (20*1.52 + 21*1.86 + 19*1.33) / 60 = 94.73/60 = 1.578833
#     SSB = 20*0.058833^2 + 21*0.281167^2 + 19*0.248833^2 = 2.905818
#     SSW = 19*6.25 + 20*4.41 + 18*0.8836 = 222.8548
#     F = (2.905818/2) / (222.8548/57) = 1.452909 / 3.909733 = 0.371613
# Over the rounding box (means ±.005, SDs 2.5 and 2.1 ±.05, 0.94 ±.005) F
# ranges 0.34252 to 0.40321 and p 0.67006 to 0.71143. Feasible.
BOOK = (("1.52", "2.5", 20), ("1.86", "2.1", 21), ("1.33", "0.94", 19))


def test_book_example_is_feasible():
    r = anova(BOOK, f="0.3716", p="0.6913")
    assert r.tier is Tier.FEASIBLE
    assert r.matched[0] == f"F: {CLASSIC}" and f"p: {CLASSIC}" in r.matched
    assert r.reported == "F: 0.3716; p: 0.6913"
    # Shown to 4 significant digits, rounded outwards.
    classic = r.methods_tried[0]
    assert (classic.method, classic.recomputed) == (f"F: {CLASSIC}", "0.3425 to 0.4033")
    assert r.inputs_tested == ("groups", "f", "p", "df1", "df2", "test")


def test_book_example_p_alone_ranges_over_the_box():
    r = anova(BOOK, p="0.6913")
    assert r.tier is Tier.FEASIBLE
    assert r.methods_tried[0].recomputed == "0.6700 to 0.7115"
    assert r.inputs_tested == ("groups", "p", "test")


# R's unrounded output fits too, alone or together.
@pytest.mark.parametrize("f, p", [("0.3716134", None), (None, "= 0.6912792"), ("0.3716134", "0.6912792")])
def test_book_example_r_output_fits(f, p):
    assert anova(BOOK, f=f, p=p).tier is Tier.FEASIBLE


# The same groups with p = .021 (an invented misprint): the classic p cannot
# drop below .67006 anywhere in the box. Welch's ANOVA weights the tight
# third group heavily (w = 20/6.25, 21/4.41, 19/0.8836 = 3.2, 4.762, 21.503):
# F = 0.54901, df2 = 32.913, p = 0.58272, ranging 0.5572 to 0.6074 over the
# box. Neither comes near .021. Infeasible.
def test_book_groups_with_small_p_are_infeasible():
    r = anova(BOOK, p="= .021")
    assert r.tier is Tier.INFEASIBLE
    assert r.matched == ()
    assert [m.fit for m in r.methods_tried] == [Fit.NONE] * 3
    assert "p: 0.5572 to 0.7115" in r.explanation  # over both variants


# F = 3.72 (a slipped decimal point): F reaches only 0.40321. Infeasible.
def test_book_groups_with_slipped_f_are_infeasible():
    assert anova(BOOK, f="3.72").tier is Tier.INFEASIBLE


# --- Book example, §4.7.2 (pp. 32-33) -------------------------------------------
# Fujii and Shiga (2005), Table 1 (a retracted paper, reproduced by the book;
# four groups of n = 30). The book recomputes each row's one-way ANOVA from
# the printed values (its code: overall mean sum(means)/k, the same as the
# weighted mean with equal ns) and lists the p-values in its Table 3:
#     age     41(12) 41(12) 41(12) 42(12):  SSB = 22.5, SSW = 16704,
#             F = (22.5/3)/(16704/116) = 0.052083 (book: 0.0521), p = 0.98424
#     height  161(8) 161(8) 163(8) 162(10): F = 0.37671, p = 0.76996
#     weight  57(10) 58(10) 59(9) 59(10):   F = 0.28871, p = 0.83347
#     dosage  29(4) 29(5) 30(5) 30(5):      F = 0.43956, p = 0.72513
# Printed to whole numbers, each row's means overlap or nearly so: p ranges
# (age) 0.8776 to 1, (height) 0.3766 to 0.9699, (weight) 0.5034 to 0.9791,
# (dosage) 0.0927 to 1. The book's values all fit.
FUJII = {
    "age": ((("41", "12"), ("41", "12"), ("41", "12"), ("42", "12")), "p=0.9842"),
    "height": ((("161", "8"), ("161", "8"), ("163", "8"), ("162", "10")), "p=0.77"),
    "weight": ((("57", "10"), ("58", "10"), ("59", "9"), ("59", "10")), "p=0.8335"),
    "dosage": ((("29", "4"), ("29", "5"), ("30", "5"), ("30", "5")), "p=0.7251"),
}


@pytest.mark.parametrize("row", FUJII)
def test_book_example_fujii_rows_fit(row):
    printed, p = FUJII[row]
    assert anova([(m, s, 30) for m, s in printed], p=p).tier is Tier.FEASIBLE


def test_book_example_fujii_age_f_fits():
    printed, _ = FUJII["age"]
    assert anova([(m, s, 30) for m, s in printed], f="0.0521", p="0.9842").tier is Tier.FEASIBLE


# --- Rounded means never cause a false flag (book §10.6, p. 56) ------------------
# Cheng et al. (2009), as shown by the book: height 1.60 ± 0.08, 1.60 ± 0.07,
# 1.60 ± 0.04, p = 0.687. Taken as exact the means are equal, F = 0 and
# p = 1. The book's point: each "1.60" stands for [1.595, 1.605], so other
# p-values are possible, and this is not necessarily an error. The book does
# not print the group sizes; we invent n = 100 each. At the corner the book
# uses (1.605 vs 1.595 vs 1.595, SDs 0.075, 0.065, 0.035):
#     grand mean = 1.598333, SSB = 100*(0.006667^2 + 2*0.003333^2) = 0.0066667
#     SSW = 99*(0.075^2 + 0.065^2 + 0.035^2) = 1.0989
#     F = (0.0066667/2)/(1.0989/297) = 0.90293, p = 0.40649
# so p ranges 0.4065 to 1, and 0.687 fits. (With about 300 per group the
# same corner gives p = .067, the book's "p = 0.07".) Welch's ANOVA gives
# the tight third group more weight and reaches lower: at the same corner
# p = 0.47030; at its lowest over the box, about 0.2570 (a brute-force grid
# over the SDs finds 0.25698; the check's bound is 0.2565).
CHENG = (("1.60", "0.08", 100), ("1.60", "0.07", 100), ("1.60", "0.04", 100))


def test_identical_printed_means_allow_a_p_below_one():
    r = anova(CHENG, p="0.687")
    assert r.tier is Tier.FEASIBLE
    assert r.methods_tried[0].recomputed == "0.4064 to 1.000"


# The same groups cannot give p = .02: the lowest is .2570 (Welch).
# Infeasible. ".10" fits only if the inputs were truncated (truncated
# means may sit a full unit higher, so they can move further apart).
@pytest.mark.parametrize("p, tier", [("= .02", Tier.INFEASIBLE), ("= .10", Tier.UNUSUAL_ROUNDING)])
def test_identical_printed_means_cannot_give_a_small_p(p, tier):
    assert anova(CHENG, p=p).tier is tier


# --- F and p together ---------------------------------------------------------------
# They are matched apart (ADR 0022). Fujii's height row allows F from 0.0815 to
# 1.0425 and p from 0.3766 to 0.9699, so "F = 0.38" fits, and "p = .50" (F near
# 0.79) does too. That F(3, 116) = 0.38 has p = .77 is for f-to-p to say.
HEIGHT = [(m, s, 30) for m, s in FUJII["height"][0]]


@pytest.mark.parametrize("p, tier", [(".77", Tier.FEASIBLE), (".50", Tier.FEASIBLE), (".05", Tier.INFEASIBLE)])
def test_f_and_p_are_matched_apart(p, tier):
    r = anova(HEIGHT, f="0.38", p=p)
    assert r.tier is tier
    assert r.reported == f"F: 0.38; p: {p}"


# --- Fits only if truncated: tier 2 ------------------------------------------------
# The book's groups with F alone. The largest F of the box is Brown-Forsythe's:
# F* = 2.905818 / (40/60 × 6.25 + 39/60 × 4.41 + 41/60 × 0.8836) = 0.38049,
# 0.3509 to 0.4127 over the box (Welch's F starts at 0.5064). "F = 0.41"
# ([0.405, 0.415]) fits; "0.42" ([0.415, 0.425]) only if the inputs were cut,
# which lets the means move further apart; "0.43" does not.
@pytest.mark.parametrize("f, tier", [
    ("0.41", Tier.FEASIBLE), ("0.42", Tier.UNUSUAL_ROUNDING), ("0.43", Tier.INFEASIBLE)])
def test_truncated_values_are_tier_two(f, tier):
    assert anova(BOOK, f=f).tier is tier


# --- Two variants: classic and Welch ------------------------------------------
# Welch's ANOVA (R's oneway.test default) weights each group by w = n/sd^2:
#     m~ = sum(w m)/W, W = sum(w);  A = sum(w (m - m~)^2)/(k - 1)
#     L = sum((1 - w/W)^2/(n - 1));  B = 1 + 2(k - 2)/(k^2 - 1) L
#     F = A/B,  df = (k - 1, (k^2 - 1)/(3 L))
# Groups 10.00 ± 1.00 (n 10), 11.00 ± 3.00 (n 20), 12.00 ± 6.00 (n 30):
#   classic: grand mean 680/60 = 11.3333, SSB = 10*1.3333^2 + 20*0.3333^2
#            + 30*0.6667^2 = 33.333, SSW = 9*1 + 19*9 + 29*36 = 1224,
#            F = (33.333/2)/(1224/57) = 0.77614, F(2, 57) tail p = 0.46498
#   Welch:   w = 10, 2.2222, 0.8333; W = 13.0556; m~ = 134.444/13.0556 = 10.2979,
#            A = (10*0.2979^2 + 2.2222*0.7021^2 + 0.8333*1.7021^2)/2 = 2.19858,
#            L = 0.006086 + 0.036239 + 0.030221 = 0.072547, B = 1 + 0.25 L = 1.018137,
#            F = 2.15942, df2 = 8/(3 L) = 36.758, p = 0.12981
# Printed to 0.01 the ranges stay apart, so a reported F or p printed
# near one of them matches that variant only.
SPLIT = (("10.00", "1.00", 10), ("11.00", "3.00", 20), ("12.00", "6.00", 30))


@pytest.mark.parametrize("f, p, only", [
    ("0.78", None, CLASSIC),
    (None, ".130", WELCH),
    (None, ".465", CLASSIC),
    ("2.16", None, WELCH),
])
def test_only_one_variant_matches(f, p, only):
    r = anova(SPLIT, f=f, p=p)
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (only,)
    assert [m.method for m in r.methods_tried] == [CLASSIC, WELCH, BROWN_FORSYTHE]


# With two groups, Welch's ANOVA is Welch's t-test: B = 1 and F = t^2. The
# split example of test_independent_t.py (10.00 ± 2.00, n 10 vs 12.00 ±
# 6.00, n 40): Student t = 1.03280, two-sided p .30688; Welch t = 1.75412,
# df 43.843, two-sided p .08640. So F = 1.0667 (classic) or 3.0769 (Welch).
@pytest.mark.parametrize("f, p, only", [("1.07", ".307", (CLASSIC,)), ("3.08", ".086", (WELCH, BROWN_FORSYTHE))])
def test_two_groups_match_the_t_tests(f, p, only):
    r = anova((("10.00", "2.00", 10), ("12.00", "6.00", 40)), f=f, p=p)
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (*(f"F: {v}" for v in only), *(f"p: {v}" for v in only))


# --- p-value forms -------------------------------------------------------------------
# Book groups: p from 0.67006 to 0.71143.
@pytest.mark.parametrize("p, tier", [
    ("n.s.", Tier.FEASIBLE),
    ("> .05", Tier.FEASIBLE),
    ("< .05", Tier.INFEASIBLE),
    ("= .000", Tier.INFEASIBLE),
])
def test_p_forms(p, tier):
    assert anova(BOOK, p=p).tier is tier


# --- Not checkable --------------------------------------------------------------------
# Neither F nor p, a p claim every p meets, or fewer than two groups.
@pytest.mark.parametrize("groups, f, p", [
    (BOOK, None, None),
    (BOOK, None, "> 0"),
    (BOOK, None, "<= 1"),
    (BOOK[:1], "0.3716", "0.6913"),
    ((), None, "0.6913"),
])
def test_nothing_to_test_is_not_checkable(groups, f, p):
    r = anova(groups, f=f, p=p)
    assert r.tier is Tier.NOT_CHECKABLE
    assert r.inputs_tested == ()


# A vacuous p next to a real F: the F is still tested.
def test_vacuous_p_with_f_tests_f():
    r = anova(BOOK, f="3.72", p="> 0")
    assert r.tier is Tier.INFEASIBLE
    assert r.inputs_tested == ("groups", "f", "df1", "df2", "test")


# --- Edge cases ---------------------------------------------------------------------
# SDs printed "0" stand for [0, 0.5]: MSW can be (nearly) zero, so F has no
# upper bound and any small p fits. Never a crash, never a flag.
def test_sd_printed_zero_allows_any_large_f():
    groups = (("5", "0", 10), ("6", "0", 10), ("7", "0", 10))
    assert anova(groups, f="900", p="< .001").tier is Tier.FEASIBLE


# Many groups: 13 groups of 12, means 10.0 to 11.2 in steps of 0.1, SD 2.0.
# Taken as exact: SSB = 12 * sum((0.1 * (i - 6))^2, i = 0..12) = 12 * 1.82
# = 21.84, SSW = 13 * 11 * 4 = 572, F = (21.84/12)/(572/143) = 0.455, p =
# 0.9373 (F(12, 143) tail). Above 12 groups the largest MSb is bounded rather than found
# exactly (the bound leans towards feasibility); the exact value still fits.
MANY = tuple((f"{10 + i / 10:.1f}", "2.0", 12) for i in range(13))


def test_many_groups():
    r = anova(MANY, f="0.455", p="0.937")
    assert r.tier is Tier.FEASIBLE
    assert anova(MANY, p="< .001").tier is Tier.INFEASIBLE


# Above 12 groups the result carries the note `bound-not-exact`: the check is
# weaker, since a value that is really too large may pass. A flag carries
# it too (a note follows its condition, whatever the tier: docs/adr/0013);
# at 12 or fewer groups there is none.
def test_many_groups_note_that_the_check_is_weaker():
    passed = anova(MANY, p="0.937")
    assert [n.code for n in passed.notes] == ["bound-not-exact"]
    assert "more than 12 groups" in passed.notes[0].text
    assert "more than 12 groups" not in passed.explanation  # said once, in the note
    flagged = anova(MANY, p="< .001")  # recomputed p ≈ .937: across .05 too (issue 33)
    assert flagged.tier is Tier.INFEASIBLE
    assert [n.code for n in flagged.notes] == ["bound-not-exact", "decision-error"]
    assert anova(MANY[:12], p="0.937").notes == ()


# --- Input errors -------------------------------------------------------------------
@pytest.mark.parametrize("change, message", [
    (dict(n=1), "at least 2"),
    (dict(n=True), "whole number"),
    (dict(n=20.0), "whole number"),
    (dict(sd=Reported("-2.5")), "negative"),
    (dict(mean=Reported("1.52%")), "percent"),
    (dict(sd=Reported("2.5%")), "percent"),
])
def test_group_input_errors(change, message):
    first = dict(mean=Reported("1.52"), sd=Reported("2.5"), n=20)
    first.update(change)
    groups = [Group(**first), Group(Reported("1.86"), Reported("2.1"), 21)]
    with pytest.raises(InputError, match=message):
        check_one_way_anova(groups=groups, p=ReportedP("0.6913"))


@pytest.mark.parametrize("f, message", [("0.37%", "percent"), ("-0.37", "negative")])
def test_f_input_errors(f, message):
    with pytest.raises(InputError, match=message):
        anova(BOOK, f=f)


def test_experimental():
    assert anova(BOOK, p="0.6913").experimental is True


# =============================================================================
# Property: generated groups, honest F and p, conventionally rounded, never flag
# =============================================================================
def _printed_p(p: float, decimals: int, mode: str, rng: np.random.Generator) -> str:
    rounded = round_float(p, decimals, mode)
    forms = [f"= {rounded}", f"p = {rounded}", f"≤ {rounded}"]
    below = [b for b in ("0.001", "0.01", "0.05") if p < float(b)]
    if below:
        forms.append(f"< {below[0]}")
    if p >= 0.05:
        forms.append("n.s.")
    return forms[int(rng.integers(len(forms)))]


def _welch_df2(samples) -> float:
    w = np.array([len(s) / s.var(ddof=1) for s in samples])
    k = len(samples)
    return float((k * k - 1) / 3 / sum((1 - w / w.sum()) ** 2 / np.array([len(s) - 1 for s in samples])))


def test_property_honest_f_and_p_never_flag():
    rng = np.random.default_rng(20261214)
    for _ in range(800):
        # Mostly few groups; sometimes 12 (every corner tried) or more (the bound).
        u = rng.random()
        k = int(rng.integers(2, 7)) if u < 0.9 else 12 if u < 0.93 else int(rng.integers(13, 16))
        scale = float(rng.choice([0.1, 0.3, 1.0, 10.0, 500.0]))
        effect = float(rng.choice([0.0, 0.3, 1.0]))
        # A small scale with 0 decimals prints some SDs as "0".
        samples = [
            rng.normal(effect * scale * i, scale * float(rng.choice([0.5, 1.0, 3.0])), size=int(rng.integers(2, 60)))
            for i in range(k)
        ]
        welch = bool(rng.integers(2))  # the paper used Welch's ANOVA, or the classic one
        f_value, p_value = stats.f_oneway(*samples, equal_var=not welch)
        mode = rng.choice([ROUND_HALF_UP, ROUND_HALF_EVEN])
        decimals = int(rng.integers(0, 4))
        groups = [
            (round_float(float(s.mean()), decimals, mode), round_float(float(s.std(ddof=1)), decimals, mode), len(s))
            for s in samples
        ]
        f_text = round_float(float(f_value), int(rng.integers(0, 4)), mode)
        p_text = _printed_p(float(p_value), int(rng.integers(1, 5)), mode, rng)
        give = int(rng.integers(3))  # F only, p only, or both
        df2 = round_float(_welch_df2(samples), 1, mode) if welch else None
        r = anova(groups, f=f_text if give != 1 else None, p=p_text if give != 0 else None, df2=df2)
        # "≤ 1.0" (a p near 1, rounded) allows every p: with no F, nothing is tested.
        vacuous = give == 1 and p_text.startswith("≤") and float(p_text[1:]) == 1
        expected = Tier.NOT_CHECKABLE if vacuous else Tier.FEASIBLE
        assert r.tier is expected, (groups, f_text, p_text, give, welch)
