"""Tests for the independent-samples t-test check (catalogue check #6).

Implements Heathers (2025) §4.2.1, "Independent-sample t-tests": the t
statistic and its p-value can be recomputed from the two groups' means, SDs
and sizes. The book's R code (p. 12):

    t_stat <- (mean1 - mean2) / sqrt((sd1^2 / n1) + (sd2^2 / n2))
    df <- n1 + n2 - 2
    p_value <- 2 * pt(-abs(t_stat), df)

and its note (p. 13): a paper may use Student's or Welch's t-test without
saying which, so test both. We also try one- and two-sided p (one-sided
in either direction of mean1 - mean2). The six variants:

    Student: se = sqrt(sp^2 (1/n1 + 1/n2)),
             sp^2 = ((n1-1) sd1^2 + (n2-1) sd2^2) / (n1 + n2 - 2),
             df = n1 + n2 - 2
    Welch:   se = sqrt(sd1^2/n1 + sd2^2/n2),
             df = (a + b)^2 / (a^2/(n1-1) + b^2/(n2-1)), a = sd1^2/n1, b = sd2^2/n2
    t = (mean1 - mean2) / se;  two-sided p = 2 * tail(|t|, df);
    one-sided p = tail(t, df) (greater: mean1 > mean2) or tail(-t, df) (less)

Printed means and SDs stand for their rounding intervals, so t and p are
ranges; a result is flagged only if no variant's range meets the reported
values. The sign of a reported t is ignored (which group comes first is
arbitrary); the direction of a one-sided test comes from the means.

Tails were computed with SciPy (scipy.stats.t.sf, as R's pt(..., lower.tail
= FALSE)) and are given to enough digits to verify each tier by eye.
"""

from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP

import numpy as np
import pytest
from scipy import stats

from dtacheck.checks.independent_t import check_independent_t
from dtacheck.errors import InputError
from dtacheck.recompute import Fit
from dtacheck.reported import Reported, ReportedP
from dtacheck.result import Tier
from honest_p import one_sided_note_expected
from rounding import round_float

FOUR = ("Student two-sided", "Student one-sided", "Welch two-sided", "Welch one-sided")
SIX = (
    "Student two-sided", "Student one-sided (greater)", "Student one-sided (less)",
    "Welch two-sided", "Welch one-sided (greater)", "Welch one-sided (less)",
)
NOTE = "one-sided-not-stated"


def ttest(g1, g2, t=None, p=None, sidedness=None, df=None):
    """g1, g2: (mean, sd, n) as printed, n a whole number. The paper is taken to
    name a t test, whose own p it prints; without `df`, the t has Student's.
    When a value is tested at all: test_by_df.py."""
    (m1, s1, n1), (m2, s2, n2) = g1, g2
    return check_independent_t(
        mean1=Reported(m1), sd1=Reported(s1), n1=n1,
        mean2=Reported(m2), sd2=Reported(s2), n2=n2,
        t=None if t is None else Reported(t),
        p=None if p is None else ReportedP(p),
        sidedness=sidedness, df=Reported(df or str(n1 + n2 - 2)), test="student", ordinary_p=True,
    )


def notes(r):
    return [n.code for n in r.notes]


def sided_notes(r):
    """The notes about sidedness alone: an honest tiny p printed as "< .001" or
    "= .000" rightly carries the STALT note too, and a p flagged on the other
    side of .05 the decision-error note (tests/test_stalt.py,
    tests/test_decision_error.py)."""
    return [code for code in notes(r) if code not in ("p-far-below-threshold", "decision-error")]


# --- Book example, §4.2.1 (pp. 11-13) ----------------------------------------
# Afsharpour et al. (2019), Table 2, energy at baseline: propolis
# 2060.10 ± 411.40 (n = 30), placebo 2115.03 ± 457.96 (n = 30), P1 = 0.311.
# The book's calculator gives t = 0.4887, df = 58, two-sided p = 0.6269
# (R: 0.6268801). The book's R code pairs Welch's se with Student's df
# (docs/book-errata.md, entry 8); that is harmless here, because equal ns
# make Student and Welch t identical:
#     se = sqrt(411.40^2/30 + 457.96^2/30) = 112.395, t = -54.93/112.395 = -0.48872
# Two-sided p is 0.62688 (Student) or 0.62690 (Welch, df 57.35); one-sided
# p is half that, 0.31344 / 0.31345, in the direction of the data (mean1 <
# mean2: "less"); a test stated one-sided in the other direction
# ("greater") would give 1 - .31344 = .68656. Means and SDs are printed to
# 0.01, so these ranges are only about ±0.0001 wide.
# "0.311" claims [.3105, .3115] (truncated: [.311, .312)). The one-sided p
# comes close but does not meet: no variant reproduces 0.311. Infeasible,
# as the book concludes.
BOOK = (("2060.10", "411.40", 30), ("2115.03", "457.96", 30))


def test_book_example_afsharpour_is_infeasible():
    r = ttest(*BOOK, p="0.311")
    assert r.tier is Tier.INFEASIBLE
    assert r.matched == ()
    assert tuple(m.method for m in r.methods_tried) == FOUR
    assert all(m.fit is Fit.NONE for m in r.methods_tried)
    assert r.reported == "p: 0.311"
    assert r.reported_interval == "p: 0.3105 to 0.3115"
    # Shown to 4 significant digits, rounded outwards: one-sided to two-sided.
    assert r.recomputed == "p: 0.3134 to 0.6270"
    assert "0.3134 to 0.6270" in r.explanation
    assert r.notes == ()
    assert r.inputs_tested == ("mean1", "sd1", "n1", "mean2", "sd2", "n2", "p", "test")


# The book's own recomputed values fit, and so does its t, either sign.
@pytest.mark.parametrize("p, matched", [
    ("= .6269", ("Student two-sided", "Welch two-sided")),  # [.62685, .62695]
    ("0.627", ("Student two-sided", "Welch two-sided")),
    (".313", ("Student one-sided", "Welch one-sided")),  # [.3125, .3135]
])
def test_book_example_recomputed_p_fits(p, matched):
    r = ttest(*BOOK, p=p)
    assert r.tier is Tier.FEASIBLE
    assert r.matched == matched
    # Only the two-sided p fits without the note.
    assert notes(r) == ([] if "two-sided" in matched[0] else [NOTE])


@pytest.mark.parametrize("t", ["0.4887", "-0.4887", "−0.489"])
def test_book_example_t_fits_either_sign(t):
    r = ttest(*BOOK, t=t)
    assert r.tier is Tier.FEASIBLE
    assert r.matched == ("Student", "Welch")  # p not given: sidedness untested


# --- Rounded means never cause a false flag ---------------------------------------
# Invented numbers (docs/adr/0010): groups of n = 180 and n = 360, means
# and SDs printed as whole numbers, as in many baseline tables.
#
# 64 ± 11 vs 64 ± 10, p = 0.86. Taken as exact, t = 0 and p = 1.000,
# and a check that ignored rounding would flag 0.86. But each mean stands
# for [63.5, 64.5], so the difference ranges over [-1, 1]; with SDs at
# their lowest (10.5, 9.5) the Welch se is sqrt(10.5^2/180 + 9.5^2/360)
# = 0.9275 and |t| reaches 1.078, two-sided p down to 0.28. 0.86 (|t| near
# 0.18) is inside. Feasible.
def test_rounded_means_cover_the_reported_p():
    r = ttest(("64", "11", 180), ("64", "10", 360), p="0.86")
    assert r.tier is Tier.FEASIBLE
    assert {"Student two-sided", "Welch two-sided"} <= set(r.matched)
    assert r.notes == ()


# t and p are matched apart (ADR 0022). The groups above allow |t| from 0 to
# 1.11, so "p = .50" (|t| near 0.68) fits them, and so does "t = 0.18". That .50
# is not the p of t(538) = 0.18 (.857) is for statistic-to-p to say.
def test_whether_p_follows_from_t_is_not_asked():
    assert ttest(("64", "11", 180), ("64", "10", 360), t="0.18", p=".50").tier is Tier.FEASIBLE


# 150 ± 5 vs 155 ± 6, p = 0.01. The difference is at least 4 (|149.5..150.5
# - 154.5..155.5|); with SDs at their highest (5.5, 6.5) the Welch se is
# sqrt(5.5^2/180 + 6.5^2/360) = 0.534 and the Student se is larger only a
# little (0.574), so |t| >= 6.97 and every p is below 1e-10. "0.01" claims
# [.005, .015] (truncated: [.01, .02)). Infeasible.
def test_large_difference_small_p_is_infeasible():
    assert ttest(("150", "5", 180), ("155", "6", 360), p="0.01").tier is Tier.INFEASIBLE


# 58 ± 29 vs 55 ± 27, p = 0.06. At the printed values the two-sided p
# is 0.236 (Student) or 0.247 (Welch). The difference reaches 4 (58.5 -
# 54.5), and with SDs at 28.5 and 26.5 Welch's |t| reaches 4/2.542 = 1.574:
# two-sided p down to 0.117, one-sided down to 0.058. So "0.06" ([.055,
# .065]) fits only as a one-sided p: not a flag, but the output shows it.
# (Truncated and rounded twice together, the difference reaches 59 - 54.45 =
# 4.55 and Student's se 2.477: two-sided p down to .067, below the .07 that
# ".06" then claims. A worse fit, so the note stands.)
def test_fits_only_one_sided():
    r = ttest(("58", "29", 180), ("55", "27", 360), p="0.06")
    assert r.tier is Tier.FEASIBLE
    assert {m.method: m.fit for m in r.methods_tried} == {
        "Student two-sided": Fit.UNUSUAL, "Student one-sided": Fit.ROUNDED,
        "Welch two-sided": Fit.NONE, "Welch one-sided": Fit.ROUNDED,
    }
    assert notes(r) == [NOTE]


# --- One example per variant: only that variant matches ---------------------------
# Group 1: 10.00 ± 2.00, n = 10. Group 2: 12.00 ± 6.00, n = 40. Unequal ns
# and SDs pull Student and Welch apart:
#   Student: sp^2 = (9*4 + 39*36)/48 = 30, se = sqrt(30 * (1/10 + 1/40)) = 1.93649,
#            t = -2/1.93649 = -1.03280, df 48: two-sided .30688,
#            one-sided in the data's direction (less: tail(-t)) .15344;
#            stated "greater" (tail(t)), the opposite tail, .84656
#   Welch:   se = sqrt(4/10 + 36/40) = 1.14018, t = -1.75412,
#            df = 1.3^2 / (0.4^2/9 + 0.9^2/39) = 43.843: two-sided .08640,
#            one-sided .04320, opposite tail .95680
# Printed to 0.01, the inputs widen each p into a range (computed by the
# check): Student two-sided .3040-.3097, one-sided .1520-.1549, opposite
# .8451-.8480; Welch two-sided .08446-.08836, one-sided .04223-.04418,
# opposite .9558-.9578. They do not overlap, so a p printed to three
# decimals inside one of them matches one variant. With nothing entered,
# the four variants of the book's reading are tried (no opposite tail).
SPLIT = (("10.00", "2.00", 10), ("12.00", "6.00", 40))


@pytest.mark.parametrize("p, only", [
    (".307", "Student two-sided"),
    (".153", "Student one-sided"),
    (".086", "Welch two-sided"),
    (".043", "Welch one-sided"),
])
def test_only_one_variant_matches(p, only):
    r = ttest(*SPLIT, p=p)
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (only,)
    fits = {m.method: m.fit for m in r.methods_tried}
    assert fits == {name: Fit.ROUNDED if name == only else Fit.NONE for name in FOUR}


# Stated one-sided, both tails are tried, so the opposite tail of each
# family is reproduced too.
@pytest.mark.parametrize("p, only", [
    (".153", "Student one-sided (less)"),
    (".847", "Student one-sided (greater)"),
    (".043", "Welch one-sided (less)"),
    (".957", "Welch one-sided (greater)"),
])
def test_stated_one_sided_tries_both_tails(p, only):
    r = ttest(*SPLIT, p=p, sidedness="one-sided")
    assert r.matched == (only,)
    assert [m.method for m in r.methods_tried] == [m for m in SIX if "one-sided" in m]


# --- Sidedness (ticket 23) -------------------------------------------------------
# (a) Nothing entered, a two-sided reading fits: no note.
# (b) Nothing entered, only a one-sided reading fits: the tier stands, with
#     the note. (c) The opposite tail (p above .5) is not tried with nothing
#     entered: a paper that ran such a test has to say it was one-sided, and
#     the book reads p this way. Flagged, no note.
# (f) A p no reading fits: INFEASIBLE, no note (sidedness decided nothing).
@pytest.mark.parametrize("p, tier, note", [
    (".307", Tier.FEASIBLE, []),
    (".153", Tier.FEASIBLE, [NOTE]),
    (".847", Tier.INFEASIBLE, []),
    (".600", Tier.INFEASIBLE, []),
])
def test_sidedness_not_given(p, tier, note):
    r = ttest(*SPLIT, p=p)
    assert r.tier is tier
    assert notes(r) == note


# (d) Declared two-sided: a p that fits only one-sided is flagged.
@pytest.mark.parametrize("p, tier", [(".307", Tier.FEASIBLE), (".153", Tier.INFEASIBLE), (".847", Tier.INFEASIBLE)])
def test_declared_two_sided(p, tier):
    r = ttest(*SPLIT, p=p, sidedness="two-sided")
    assert r.tier is tier
    assert [m.method for m in r.methods_tried] == ["Student two-sided", "Welch two-sided"]
    assert r.notes == ()


# Declared one-sided, no direction: both tails, and a two-sided p no longer fits.
@pytest.mark.parametrize("p, tier", [(".153", Tier.FEASIBLE), (".847", Tier.FEASIBLE), (".307", Tier.INFEASIBLE)])
def test_declared_one_sided(p, tier):
    r = ttest(*SPLIT, p=p, sidedness="one-sided")
    assert r.tier is tier
    assert r.notes == ()


# (e) A stated direction, of mean1 - mean2. Here mean1 < mean2, so "less"
# is the data's direction (.153) and "greater" gives the opposite tail
# (.847): entering the direction against the paper's ordering flags.
@pytest.mark.parametrize("sidedness, p, tier", [
    ("less", ".153", Tier.FEASIBLE),
    ("less", ".847", Tier.INFEASIBLE),
    ("greater", ".847", Tier.FEASIBLE),
    ("greater", ".153", Tier.INFEASIBLE),
])
def test_declared_direction(sidedness, p, tier):
    r = ttest(*SPLIT, p=p, sidedness=sidedness)
    assert r.tier is tier
    assert [m.method for m in r.methods_tried] == [f"Student one-sided ({sidedness})", f"Welch one-sided ({sidedness})"]
    assert notes(r) == (["fits-opposite-direction"] if tier is Tier.INFEASIBLE and sidedness in ("greater", "less") else [])


# When the printed means let the difference take either sign, both tails
# are honest readings of a stated direction: 5 ± 1.0 vs 5 ± 1.0 (n = 20
# each) allow t from about -3.3 to 3.3, so "greater" reaches p from .001
# to .999.
@pytest.mark.parametrize("p", ["= .30", "= .70"])
def test_direction_open_when_means_allow_either_sign(p):
    assert ttest(("5", "1.0", 20), ("5", "1.0", 20), p=p, sidedness="greater").tier is Tier.FEASIBLE


# With t alone, sidedness is untested: entering one changes nothing.
def test_sidedness_with_t_alone_changes_nothing():
    r = ttest(*SPLIT, t="1.03", sidedness="greater")
    assert r.matched == ("Student",)
    assert r.notes == ()


# A reported t alone tells Student from Welch, not one- from two-sided.
@pytest.mark.parametrize("t, only", [("1.03", "Student"), ("-1.75", "Welch")])
def test_t_alone_tells_student_from_welch(t, only):
    r = ttest(*SPLIT, t=t)
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (only,)
    assert r.inputs_tested == ("mean1", "sd1", "n1", "mean2", "sd2", "n2", "t", "df", "test")


# t and p may come from different variants: "t = 1.03" fits only Student,
# "p = .086" only Welch two-sided, and SPSS prints both rows. Each must fit one.
def test_t_and_p_are_matched_apart():
    r = ttest(*SPLIT, t="1.03", p=".086")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == ("t: Student", "p: Welch two-sided")
    assert r.reported == "t: 1.03; p: .086"
    assert ttest(*SPLIT, t="1.40", p=".086").tier is Tier.INFEASIBLE
    assert ttest(*SPLIT, t="1.03", p=".200").tier is Tier.INFEASIBLE


# --- Fits only if truncated: tier 2 -------------------------------------------
# The same groups printed to 0.001 narrow the ranges: Student .3065-.3072
# and .1532-.1536, Welch .08620-.08660 and .04310-.04330. "p = .08"
# claims [.075, .085]: no variant. Truncated it claims [.08, .09): Welch
# two-sided fits (.0864 cut to two decimals is .08). Unusual rounding, not
# a flag. (Printed to 0.01, Welch two-sided reaches .08446, so ".08" fits
# conventionally there.)
def test_truncated_p_is_tier_two():
    r = ttest(("10.000", "2.000", 10), ("12.000", "6.000", 40), p="= .08")
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert r.matched == ("Welch two-sided",)
    fits = {m.method: m.fit for m in r.methods_tried}
    assert fits["Welch two-sided"] is Fit.UNUSUAL


# --- p-value forms ---------------------------------------------------------------
# Welch two-sided .0864, one-sided .0432: "< .05" fits (one-sided), "n.s."
# fits (Student, Welch two-sided, and both opposite tails), "< .01" fits
# nothing.
@pytest.mark.parametrize("p, tier", [
    ("< .05", Tier.FEASIBLE),
    ("n.s.", Tier.FEASIBLE),
    ("< .01", Tier.INFEASIBLE),
    ("= .000", Tier.INFEASIBLE),
])
def test_p_forms(p, tier):
    assert ttest(*SPLIT, p=p).tier is tier


# --- Not checkable ----------------------------------------------------------------
# Neither t nor p, or a p claim every p meets with no t: nothing is tested.
@pytest.mark.parametrize("t, p", [(None, None), (None, "> 0"), (None, "<= 1")])
def test_nothing_to_test_is_not_checkable(t, p):
    r = ttest(*SPLIT, t=t, p=p)
    assert r.tier is Tier.NOT_CHECKABLE
    assert r.inputs_tested == ()


# A vacuous p next to a real t: the t is still tested.
def test_vacuous_p_with_t_tests_t():
    r = ttest(*SPLIT, t="9.99", p="> 0")
    assert r.tier is Tier.INFEASIBLE
    assert r.inputs_tested == ("mean1", "sd1", "n1", "mean2", "sd2", "n2", "t", "df", "test")


# --- Edge cases -----------------------------------------------------------------
# SDs printed "0" stand for [0, 0.5]: the se can be (nearly) zero, so |t|
# has no upper bound and any small p fits. Never a crash, never a flag.
def test_sd_printed_zero_allows_any_large_t():
    assert ttest(("5", "0", 10), ("6", "0", 10), p="< .001").tier is Tier.FEASIBLE
    assert ttest(("5", "0", 10), ("6", "0", 10), t="250").tier is Tier.FEASIBLE


# Means whose intervals overlap allow t = 0 and p = 1.
def test_overlapping_means_allow_p_one():
    assert ttest(("5", "1.0", 20), ("5", "1.0", 20), p="= 1.000").tier is Tier.FEASIBLE


# --- Input errors -----------------------------------------------------------------
@pytest.mark.parametrize("change, message", [
    (dict(n1=1), "n1"),
    (dict(n2=0), "n2"),
    (dict(n1=True), "whole number"),
    (dict(n2=10.0), "whole number"),
    (dict(sd1=Reported("-2.0")), "negative"),
    (dict(mean1=Reported("10%")), "percent"),
    (dict(sd2=Reported("6%")), "percent"),
    (dict(t=Reported("1.03%")), "percent"),
    (dict(sidedness="right"), "sidedness must be one of"),
])
def test_input_errors(change, message):
    kwargs = dict(
        mean1=Reported("10.00"), sd1=Reported("2.00"), n1=10,
        mean2=Reported("12.00"), sd2=Reported("6.00"), n2=40, p=ReportedP(".307"),
    )
    kwargs.update(change)
    with pytest.raises(InputError, match=message):
        check_independent_t(**kwargs)


def test_experimental():
    assert ttest(*SPLIT, p=".307").experimental is True


# =============================================================================
# Property: two samples, honest t and p (two-sided or one-sided in either
# direction, sidedness entered or not; a test whose data went against it,
# p above .5, always stated), conventionally rounded, never flag;
# the note appears exactly when nothing was entered and no two-sided
# reading fits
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


def _sidedness(rng: np.random.Generator) -> tuple[str, str | None]:
    """The test the authors ran (two-sided, greater or less) and what the
    researcher enters: nothing, or a statement true of that test."""
    truth = str(rng.choice(["two-sided", "greater", "less"]))
    statements = [None, "two-sided"] if truth == "two-sided" else [None, "one-sided", truth]
    return truth, statements[int(rng.integers(len(statements)))]


def test_property_honest_t_and_p_never_flag():
    rng = np.random.default_rng(20261214)
    for _ in range(1500):
        n1, n2 = (int(x) for x in rng.integers(2, 80, size=2))
        scale = float(rng.choice([0.1, 1.0, 10.0, 500.0]))
        effect = float(rng.choice([0.0, 0.3, 1.0, 3.0]))
        g1 = rng.normal(0.0, scale, size=n1)
        g2 = rng.normal(effect * scale, scale * float(rng.choice([0.5, 1.0, 3.0])), size=n2)
        welch = bool(rng.integers(2))
        truth, entered = _sidedness(rng)
        t_value, p_value = stats.ttest_ind(g1, g2, equal_var=not welch, alternative=truth)
        p_value = float(p_value)
        if entered is None and truth != "two-sided" and p_value > 0.5:
            entered = truth  # a test against the data is tried only when stated (an honest paper says)
        mode = rng.choice([ROUND_HALF_UP, ROUND_HALF_EVEN])
        decimals = int(rng.integers(0, 4))
        groups = [
            (round_float(float(g.mean()), decimals, mode), round_float(float(g.std(ddof=1)), decimals, mode), len(g))
            for g in (g1, g2)
        ]
        t_text = round_float(float(t_value), int(rng.integers(0, 4)), mode)
        test_df = stats.ttest_ind(g1, g2, equal_var=False).df
        df_text = round_float(float(test_df), int(rng.integers(1, 3)), mode) if welch else None
        p_text = _printed_p(p_value, int(rng.integers(1, 5)), mode, rng)
        give = int(rng.integers(3))  # t only, p only, or both
        r = ttest(
            *groups,
            t=t_text if give != 1 else None,
            p=p_text if give != 0 else None,
            sidedness=entered, df=df_text,
        )
        case = (groups, t_text, p_text, give, welch, truth, entered)
        # A p claim that allows every p ("≤ 1.0", ">= 0.000") tests nothing: with no t, not checkable.
        vacuous_p = ReportedP(p_text).conventional() == ReportedP("<= 1").conventional()
        expected = Tier.NOT_CHECKABLE if give == 1 and vacuous_p else Tier.FEASIBLE
        assert r.tier is expected, case
        expect_note = (
            give != 0 and not vacuous_p and entered is None
            and one_sided_note_expected(r.methods_tried, lambda m: m.endswith("two-sided"), lambda m: "sided" in m)
        )
        assert sided_notes(r) == ([NOTE] if expect_note else []), case
        # Entered the wrong way round: flagged only with the note
        # that the other direction fits.
        if truth != "two-sided":
            wrong = "less" if truth == "greater" else "greater"
            flipped = ttest(*groups, t=t_text if give != 1 else None, p=p_text if give != 0 else None, sidedness=wrong, df=df_text)
            assert flipped.tier is not Tier.INFEASIBLE or sided_notes(flipped) == ["fits-opposite-direction"], case


# --- A stated direction against the data -----------------------------------
# SPLIT has mean1 < mean2, so t < 0. "p = .043" fits Welch one-sided (less)
# ([.04223, .04418]); entered as "greater" (the tail is .956) it is flagged,
# with a note that the groups the other way round fit. "p = .06" fits
# neither direction: flagged, no note. ".043" against a recomputed .956 is
# also on the other side of .05: decision-error (issue 33).
@pytest.mark.parametrize("p, sidedness, note", [
    (".043", "greater", ["decision-error", "fits-opposite-direction"]),
    (".043", "less", []),
    (".06", "greater", []),
    (".06", "less", []),
])
def test_stated_direction_against_the_data(p, sidedness, note):
    r = ttest(*SPLIT, p=p, sidedness=sidedness)
    assert r.tier is (Tier.FEASIBLE if (p, sidedness) == (".043", "less") else Tier.INFEASIBLE)
    assert notes(r) == note
