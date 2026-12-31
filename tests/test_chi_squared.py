"""Tests for the chi-squared check (catalogue check #5).

Implements Heathers (2025) §4.2.5, "Chi-squared": a test of a table of
counts described only as "chi squared" (or not described at all) is
usually one of three, and a paper may not say which:

    Pearson:  X² = sum (O - E)² / E,             E = row total * column total / N
    Yates:    X² = sum (|O - E| - 1/2)² / E      (2×2 only; as R and SciPy, the
              correction is never more than |O - E|)
    p = upper tail of chi-squared with (r - 1)(c - 1) df at X²
              (2×2 only: also halved, for a one-sided test, as χ² = z²
              with one df)
    Fisher's exact test (2×2): p from the hypergeometric distribution of
              the top-left cell with every margin fixed; two-sided as R's
              fisher.test (tables no more likely than the observed one),
              or one-sided in the direction of the data. For r×c, exact by
              enumeration (no sides), up to a size cap; above it a p
              that no other test gives is set aside.

Software prints more tests next to these or under the same name, and they
are tried too (issue #74; worked by hand below). A p is tested only if the
paper names the test (docs/adr/0017, 0021).

Counts are whole numbers, so X² is computed exactly; only the printed
X² and p stand for intervals. A result is flagged only if no method
reproduces the reported values. A reported χ² and p are matched
separately: software prints every test in one table (SPSS: Pearson,
continuity correction, Fisher), and a paper may copy a χ² from one row and
a p from another. The values below were computed with R's
chisq.test and fisher.test (as printed by the book) or SciPy
(chi2_contingency, fisher_exact), which agree.
"""

import math
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP
from fractions import Fraction

import numpy as np
import pytest
from scipy import stats

from dtacheck.checks._fisher_rxc import MAX_TABLES, fisher_rxc_p, tables_bound
from dtacheck.checks.chi_squared import check_chi_squared
from dtacheck.errors import InputError
from dtacheck.reported import Interval, Reported, ReportedP
from dtacheck.result import Tier
from honest_p import one_sided_note_expected
from rounding import round_float

PEARSON = "Pearson"
YATES = "Yates (continuity-corrected)"
FISHER_2 = "Fisher's exact, two-sided"
FISHER_1 = "Fisher's exact, one-sided"
FISHER_OTHER = "Fisher's exact, one-sided, opposite tail"
FISHER_RXC = "Fisher's exact"  # r×c tables: no sides
YATES_UNCAPPED = "Yates, correction not capped"
G2 = "Likelihood ratio (G²)"
N_1 = "N-1 (Mantel-Haenszel)"
CMH = "Mantel-Haenszel, continuity-corrected"
Z2_ROWS = "Unpooled z², between rows"
Z2_COLUMNS = "Unpooled z², between columns"
TREND_N = "Trend, scores 1 to k (N r²)"
TREND_N_1 = "Linear-by-linear, scores 1 to k ((N-1) r²)"
FISHER_DOUBLED = "Fisher's exact, two-sided (doubled)"
FISHER_MID = "Fisher's mid-p, two-sided"
FISHER_MID_DOUBLED = "Fisher's mid-p, two-sided (doubled)"
FISHER_MID_1 = "Fisher's mid-p, one-sided"
EXACT_PEARSON = "Exact p of Pearson's χ²"
PEARSON_1 = "Pearson, one-sided (half p)"
PEARSON_OTHER = "Pearson, one-sided, opposite tail (1 - half p)"
YATES_1 = "Yates (continuity-corrected), one-sided (half p)"
YATES_OTHER = "Yates (continuity-corrected), one-sided, opposite tail (1 - half p)"
NOTE = "one-sided-not-stated"


def chi_squared(table, chi2=None, p=None, sidedness=None, test="chi-squared"):
    """The check on printed texts, with the test named unless `test` says
    otherwise: a p alone is tested only then (docs/adr/0017)."""
    return check_chi_squared(
        table=table,
        test=test,
        chi2=None if chi2 is None else Reported(chi2),
        p=None if p is None else ReportedP(p),
        sidedness=sidedness,
    )


def notes(r):
    return [n.code for n in r.notes]


def sided_notes(r):
    """The notes about sidedness alone: an honest tiny p printed as "< .001" or
    "= .000" rightly carries the STALT note too, and a p flagged on the other
    side of .05 the decision-error note (tests/test_stalt.py,
    tests/test_decision_error.py)."""
    return [code for code in notes(r) if code not in ("p-far-below-threshold", "decision-error")]


# --- Book example, §4.2.5 (pp. 18-19) ------------------------------------------
# "a catchment of n=382 people were identified drinking from Water Source A,
# n=57 of which showed symptoms ... Only n=9 citizens who drank bottled
# water became ill (n=126) ... The difference was significant (p=0.02)."
# The book's matrix(c(9,117,57,325), nrow = 2) fills by column, so the
# rows are [9, 57] (ill) and [117, 325] (well); N = 508.
# By hand (Pearson): row totals 66, 442; column totals 126, 382.
#     E = 66*126/508 = 16.370, 66*382/508 = 49.630,
#         442*126/508 = 109.630, 442*382/508 = 332.370
#     |O - E| = 7.370 in every cell, so
#     X² = 7.370² (1/16.370 + 1/49.630 + 1/109.630 + 1/332.370) = 5.0715
# Yates: (7.370 - 0.5)² (same sum) = 4.4067. The book's R output:
#     Yates   X² = 4.4067, p = 0.0358
#     Pearson X² = 5.0715, p = 0.02432
#     Fisher  p = 0.02247   (one-sided, in the direction of the data: 0.01445)
# "p = 0.02" claims [.015, .025]: Pearson (.0243) and Fisher (.0225) fit,
# Yates (.0358) does not, but Yates halved for a one-sided test (.0179)
# does. So do G² (.0173) and both two-sided mid-p (.0181, .0202), below.
# Feasible, and two-sided readings fit, so no note.
BOOK = [[9, 57], [117, 325]]


def test_book_example_is_feasible():
    r = chi_squared(BOOK, p="0.02")
    assert r.tier is Tier.FEASIBLE
    assert {PEARSON, YATES_1, FISHER_2} <= set(r.matched)
    assert not {YATES, FISHER_1} & set(r.matched)
    assert r.reported_interval == "p: 0.015 to 0.025"
    assert r.inputs_tested == ("table", "p", "test")
    assert r.notes == ()


# --- For each method, a p that only it reproduces -------------------------------
# The book's table again, with p printed to four decimals or more: with N = 508
# the N-1 forms (Pearson's .02446, Yates's .03598, halved .01223, .01799)
# are that close.
#   ".0243" claims [.02425, .02435]: Pearson (.02432) only.
#   ".0358" claims [.03575, .03585]: Yates (.03580) only.
#   ".0225" claims [.02245, .02255]: Fisher two-sided (.02247) only.
#   ".0145" claims [.01445, .01455]: Fisher one-sided (.014453) only.
#   ".01216" claims [.012155, .012165]: Pearson halved (.02432 / 2) only.
#   ".01790" claims [.017895, .017905]: Yates halved (.035796 / 2 = .017898) only.
# Every one-sided p, with nothing entered, carries the note.
@pytest.mark.parametrize("p, method", [
    (".0243", PEARSON),
    (".01216", PEARSON_1),
    (".0358", YATES),
    (".01790", YATES_1),
    (".0225", FISHER_2),
    (".0145", FISHER_1),
])
def test_each_method_is_tried(p, method):
    r = chi_squared(BOOK, p=p)
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (method,)
    assert notes(r) == ([] if method in (PEARSON, YATES, FISHER_2) else [NOTE])


# The opposite tails, a one-sided test in the direction against the data,
# are tried only when a one-sided test is stated (with nothing entered a
# p is read as the book reads it: they are flagged):
#   ".98784" claims [.987835, .987845]: Pearson, 1 - .01216 = .98784, only.
#   ".9821" claims [.98205, .98215]: Yates, 1 - .01790 = .98210, only.
#   ".9943" claims [.99425, .99435]: Fisher's larger tail, P(X >= 9) = .99430
#          (R: fisher.test(..., alternative = "greater")), only.
@pytest.mark.parametrize("p, method", [(".98784", PEARSON_OTHER), (".9821", YATES_OTHER), (".9943", FISHER_OTHER)])
def test_opposite_tails_only_when_one_sided_is_stated(p, method):
    assert chi_squared(BOOK, p=p).tier is Tier.INFEASIBLE
    r = chi_squared(BOOK, p=p, sidedness="one-sided")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (method,)
    assert r.notes == ()


# --- Sidedness (ticket 23) ---------------------------------------------------------
# Declared two-sided: only the two-sided p. A one-sided p (".012", Pearson
# halved) is then flagged. Declared one-sided: only the one-sided readings,
# in both directions, and ".024" (Pearson two-sided) is
# flagged. No sidedness note either way; ".994" declared two-sided is
# not significant while every two-sided p (.0065 to .0360) is, so it carries
# the decision-error note (issue 33).
@pytest.mark.parametrize("sidedness, p, tier", [
    ("two-sided", ".024", Tier.FEASIBLE),
    ("two-sided", ".012", Tier.INFEASIBLE),
    ("two-sided", ".994", Tier.INFEASIBLE),
    ("one-sided", ".012", Tier.FEASIBLE),
    ("one-sided", ".994", Tier.FEASIBLE),
    ("one-sided", ".024", Tier.INFEASIBLE),
])
def test_declared_sidedness(sidedness, p, tier):
    r = chi_squared(BOOK, p=p, sidedness=sidedness)
    assert r.tier is tier
    assert notes(r) == (["decision-error"] if (sidedness, p) == ("two-sided", ".994") else [])
    tried = {m.method for m in r.methods_tried}
    two_sided, one_sided = {PEARSON, YATES, FISHER_2}, {PEARSON_1, PEARSON_OTHER, YATES_1, YATES_OTHER, FISHER_1, FISHER_OTHER}
    assert (two_sided if sidedness == "two-sided" else one_sided) <= tried
    assert {", one-sided" in m for m in tried} == {sidedness == "one-sided"}


# The note and the tier are independent. Yates halved is .017898: ".0178"
# claims [.01775, .01785], which no reading meets; truncated, [.0178,
# .0179), Yates halved meets it. Tier 2, with the note.
def test_one_sided_truncated_is_tier_two_with_a_note():
    r = chi_squared(BOOK, p="= .0178")
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert r.matched == (YATES_1,)
    assert notes(r) == [NOTE]


# A p no reading gives: flagged, no note (".05" fits none of them).
# A χ² that fits nothing ("5.17": Pearson 5.07, Yates 4.41) makes the result
# INFEASIBLE, and the p ".012" fits only Pearson halved (.01216): the flag
# keeps the note, since a note follows its condition whatever the tier
# (docs/adr/0013), and both findings are worth seeing.
def test_flag_keeps_the_one_sided_note():
    assert notes(chi_squared(BOOK, p=".05")) == []
    r = chi_squared(BOOK, chi2="5.17", p=".012")
    assert r.tier is Tier.INFEASIBLE
    assert notes(r) == [NOTE]


# With a χ² that fits and a p that fits only one-sided, the note is set.
def test_note_with_chi2_and_one_sided_p():
    r = chi_squared(BOOK, chi2="5.07", p=".012")
    assert r.tier is Tier.FEASIBLE
    assert notes(r) == [NOTE]


# A χ² alone: sidedness is untested; entering one changes nothing.
def test_sidedness_with_chi2_alone_changes_nothing():
    r = chi_squared(BOOK, chi2="5.07", sidedness="one-sided")
    assert r.matched == (PEARSON,)
    assert r.notes == ()


# With a χ² alone, every χ² test is tried (Fisher has no χ²):
#   "5.07" claims [5.065, 5.075]: Pearson (5.0715) only.
#   "4.41" claims [4.405, 4.415]: Yates (4.4067) only.
@pytest.mark.parametrize("chi2, method", [("5.07", PEARSON), ("4.41", YATES)])
def test_chi2_alone(chi2, method):
    r = chi_squared(BOOK, chi2=chi2)
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (method,)
    assert {m.method for m in r.methods_tried} == {PEARSON, YATES, G2, N_1, CMH, Z2_ROWS, Z2_COLUMNS}
    assert r.inputs_tested == ("table", "chi2", "test")


# --- Every other test printed as "chi squared" (issue #74) ---------------------------
# Invented 2×2 table: 12 of 20 against 5 of 20. Row totals 20, 20; column
# totals 17, 23; N = 40; E = 8.5 and 11.5; |O - E| = 3.5 in every cell;
# sum of 1/E = 2/8.5 + 2/11.5 = .409207.
#     Pearson  3.5² × .409207 = 5.0128
#     Yates    3.0² × .409207 = 3.6829
#     G² = 2 (12 ln(12/8.5) + 8 ln(8/11.5) + 5 ln(5/8.5) + 15 ln(15/11.5))
#        = 2 (4.1381 - 2.9032 - 2.6531 + 3.9855) = 5.1345
#     N-1      5.0128 × 39/40 = 4.8875   (MedCalc's "chi-squared"; also
#              Mantel-Haenszel and SPSS's linear-by-linear)
#     CMH, one stratum, corrected   3.6829 × 39/40 = 3.5908
#     unpooled z², rows: .60 and .25; .35² / (.24/20 + .1875/20) = 5.7310
#              columns: 12/17 and 8/23; .35806² / (.20761/17 + .22684/23) = 5.8076
# The tail of chi-squared with 1 df at each: .02516, .05497, .02345, .02705,
# .05810, .01667, .01596. Each printed value below fits one test only.
TWELVE = [[12, 8], [5, 15]]


@pytest.mark.parametrize("chi2, p, method", [
    ("5.01", ".0252", PEARSON),
    ("3.68", ".0550", YATES),
    ("5.13", ".02345", G2),
    ("4.89", ".0271", N_1),
    ("3.59", ".0581", CMH),
    ("5.73", ".0167", Z2_ROWS),
    ("5.81", ".0160", Z2_COLUMNS),
])
def test_each_chi_squared_test_is_tried(chi2, p, method):
    r = chi_squared(TWELVE, chi2=chi2, p=p)
    assert r.tier is Tier.FEASIBLE
    assert r.matched == ("chi2: " + method, "p: " + method)


# G² drops the term of an empty cell (0 ln 0 = 0): [5, 0] / [2, 3], E = 3.5
# and 1.5: 2 (5 ln(5/3.5) + 2 ln(2/3.5) + 3 ln(3/1.5))
# = 2 (1.7834 - 1.1192 + 2.0794) = 5.4872. Pearson 4.29.
def test_g2_with_an_empty_cell():
    assert chi_squared([[5, 0], [2, 3]], chi2="5.49").matched == (G2,)


# [5, 0] / [0, 5]: both shares are 0 or 1, so their unpooled variance is 0
# and that z is undefined: not tried. Pearson is N = 10.
def test_an_undefined_z_is_not_tried():
    r = chi_squared([[5, 0], [0, 5]], chi2="10.0")
    assert r.matched == (PEARSON,)
    assert not {Z2_ROWS, Z2_COLUMNS} & {m.method for m in r.methods_tried}


# Fisher's other two-sided p, on the book's table. One-sided (the smaller
# tail) .014453; P(observed) = .008755; the tables no more likely .022465.
#     doubled           2 × .014453 = .02891
#     mid-p             .022465 - .008755/2 = .01809
#     mid-p, doubled    2 × (.014453 - .008755/2) = .02015
# One-sided mid-p: .014453 - .008755/2 = .01008. SPSS's exact p of Pearson's
# χ² sums the tables at least as far from E = 16.370 as 9 is (7.370): counts
# up to 9 and from 24, .03136.
@pytest.mark.parametrize("p, method", [
    (".0289", FISHER_DOUBLED), (".0181", FISHER_MID), (".0202", FISHER_MID_DOUBLED), (".0314", EXACT_PEARSON),
    (".0101", FISHER_MID_1),
])
def test_each_exact_p_is_tried(p, method):
    r = chi_squared(BOOK, p=p)
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (method,)
    assert notes(r) == ([NOTE] if method == FISHER_MID_1 else [])


# Larger tables. RXC below, [10, 20, 30] / [20, 20, 10], N = 110: Pearson
# 12.528 with 2 df.
#     G² = 2 (10 ln(10/16.364) + 20 ln(20/21.818) + 30 ln(30/21.818)
#        + 20 ln(20/13.636) + 20 ln(20/18.182) + 10 ln(10/18.182))
#        = 2 (-4.9248 - 1.7402 + 9.5536 + 7.6599 + 1.9062 - 5.9784) = 12.953
#     (N-1)/N   12.528 × 109/110 = 12.414
# Trend, scores 1, 2, 3: the mean score is 140/60 = 2.3333 in row 1, 90/50 =
# 1.8 in row 2 and 230/110 = 2.0909 overall; the squared deviations are
# 60 × .24242² + 50 × .29091² = 7.7576 between rows and
# (30 × 1 + 40 × 4 + 40 × 9) - 230²/110 = 69.0909 in all, so r² = .112281:
#     N r² = 12.351 (Cochran-Armitage), (N-1) r² = 12.239 (linear-by-linear),
#     each with 1 df: p = .00044 and .00047.
@pytest.mark.parametrize("chi2, p, method", [
    ("12.95", ".00154", G2),
    ("12.41", ".00202", N_1),
    ("12.35", ".000441", TREND_N),
    ("12.24", ".000468", TREND_N_1),
])
def test_each_rxc_test_is_tried(chi2, p, method):
    r = chi_squared([[10, 20, 30], [20, 20, 10]], chi2=chi2, p=p, test=None)
    assert r.tier is Tier.FEASIBLE
    assert r.matched == ("chi2: " + method, "p: " + method)


# Named "chi-squared", an ordinary test, no trend test is tried (it is
# "other"): in [12, 20, 28] / [21, 20, 19] (N = 120, columns 33, 40, 47) the
# trend p is .042. The mean score is 136/60 = 2.2667 in row 1 and 118/60 =
# 1.9667 in row 2, so 120 × .15² = 2.7 between rows; (33 + 160 + 423) - 254²/120
# = 78.367 in all; N r² = 120 × 2.7 / 78.367 = 4.134, p = .0420. Pearson:
# 4.5²/16.5 × 2 + 0 + 4.5²/23.5 × 2 = 4.178 with 2 df, p = exp(-2.089) = .124.
def test_a_named_chi_squared_is_no_trend_test():
    table = [[12, 20, 28], [21, 20, 19]]
    assert chi_squared(table, p=".042").tier is Tier.INFEASIBLE
    assert chi_squared(table, chi2="4.13").tier is Tier.INFEASIBLE
    assert chi_squared(table, p=".124").tier is Tier.FEASIBLE
    unnamed = chi_squared(table, chi2="4.13", p=".042", test=None)
    assert unnamed.tier is Tier.FEASIBLE and "chi2: " + TREND_N in unnamed.matched


# --- When a value may be flagged (docs/adr/0017) -------------------------------------
# A p alone could come from any test of these data (an adjusted model, say),
# so it is tested only if the paper names the test. ".031" on 12 of 40
# against 4 of 40 is no test's p here (the nearest: mid-p, doubled .0292 and
# not .0387; N-1 .0263): flagged with the test named, else not checkable,
# with two notes. ".025" is Pearson's (.0253): one note.
FORTY = [[12, 28], [4, 36]]
NOT_NAMED, NO_COMPUTED = "test-not-named", "fits-no-computed-test"


def test_a_p_alone_is_flagged_only_when_the_test_is_named():
    named = chi_squared(FORTY, p=".031")
    assert named.tier is Tier.INFEASIBLE
    assert named.inputs_tested == ("table", "p", "test")
    assert "rests on" in named.explanation
    r = chi_squared(FORTY, p=".031", test=None)
    assert r.tier is Tier.NOT_CHECKABLE
    assert r.inputs_tested == ()
    assert notes(r) == [NOT_NAMED, NO_COMPUTED]
    assert "entered" in r.notes[0].text  # not: "the paper does not name it"
    assert r.methods_tried and r.matched == ()


def test_a_p_alone_that_some_test_gives_is_no_pass_without_a_name():
    r = chi_squared(FORTY, p=".025", test=None)
    assert r.tier is Tier.NOT_CHECKABLE
    assert notes(r) == [NOT_NAMED]
    assert PEARSON in r.matched and PEARSON in r.notes[0].text


# A p's other notes compare it with the tests computed here, so they need the
# test to be one of them (ADR 0017). Three examples: every p of [[0, 40], [30,
# 10]] is far below 5e-8 (Fisher's smaller tail is C(50, 40) / C(80, 40) =
# 9.6e-14, Pearson's χ² 80 × 1200² / (40 × 40 × 30 × 50) = 48); every p of BOOK
# is below .05 (above), and the paper says .2; and .0127 is half of FORTY's
# Pearson .0253, so one-sided. Unnamed, none of the three is noted.
@pytest.mark.parametrize("table, p, code", [
    ([[0, 40], [30, 10]], "< .05", "p-far-below-threshold"),
    (BOOK, ".2", "decision-error"),
    (FORTY, ".0127", NOTE),
])
def test_an_unnamed_p_has_no_note_that_rests_on_the_test(table, p, code):
    assert code in notes(chi_squared(table, p=p))
    r = chi_squared(table, p=p, test=None)
    assert set(notes(r)) <= {NOT_NAMED, NO_COMPUTED}


# A printed χ² says itself that the test is a chi-squared test: it is tested
# without a name. The p beside it is not (tests/test_ordinary_p.py).
def test_a_printed_chi2_needs_no_name():
    assert chi_squared(FORTY, chi2="5.00", test=None).tier is Tier.FEASIBLE
    r = chi_squared(FORTY, chi2="4.50", test=None)
    assert r.tier is Tier.INFEASIBLE
    assert r.notes == ()


# "fisher": only Fisher's p, .0482 here, and not Pearson's .0253. With a χ²
# printed as well, that χ² names a chi-squared test beside Fisher's, so both
# families are tried.
def test_fisher_named():
    assert chi_squared(FORTY, p=".048", test="fisher").matched == (FISHER_2, FISHER_DOUBLED)
    r = chi_squared(FORTY, p=".025", test="fisher")
    assert r.tier is Tier.INFEASIBLE
    assert all(m.method.startswith("Fisher") for m in r.methods_tried)
    assert chi_squared(FORTY, chi2="5.00", p=".025", test="fisher").tier is Tier.FEASIBLE


# "other" (McNemar, a trend test, an adjusted model, ...): nothing is tested,
# neither the χ² nor the p, and the test is named, so no note.
@pytest.mark.parametrize("values", [{"p": ".031"}, {"chi2": "4.50"}, {"chi2": "4.50", "p": ".034"}])
def test_other_named(values):
    r = chi_squared(FORTY, **values, test="other")
    assert r.tier is Tier.NOT_CHECKABLE
    assert r.inputs_tested == () and r.notes == ()


def test_an_unknown_test_is_an_input_error():
    with pytest.raises(InputError, match="test must be one of"):
        chi_squared(FORTY, p=".025", test="pearson")


# --- A trend χ² with other scores ---------------------------------------------------
# A trend test on a larger table depends on its scores (0, 1, 3 for a dose),
# which a paper seldom gives. Whatever they are, its χ² is at most N times
# the largest squared canonical correlation. In a table with two rows that is
# Pearson's χ², 12.528 for RXC. In [20, 10, 10] / [10, 20, 10] /
# [10, 10, 20] (E = 13.333; Pearson 3 × 6.667²/13.333 + 6 × 3.333²/13.333 =
# 15.0, G² 14.13, N-1 14.88) it is half of Pearson's, 7.5: (O - E)/E is 1/4
# of (3 × identity - 1), so every canonical correlation is 1/4, and 120/16 = 7.5.
#
# So with no test named, "5.00" may be a trend χ²: not checkable, whatever the p
# beside it, since that may be corrected or another test's (ADR 0021): .025 is
# the tail at 5.00 with 1 df, .082 = exp(-5/2) that with 2 df, .002 Pearson's
# p. "12.80" is above 12.528, so no trend gives it. Named "chi-squared", an
# ordinary test, every one is flagged. Named "fisher", the p is tested, and
# only one that is the trend's own (.025) leaves the χ² excused.
TREND_NOTE = "may-be-trend"
THIRDS = [[20, 10, 10], [10, 20, 10], [10, 10, 20]]


@pytest.mark.parametrize("table, chi2, p, may_be_trend", [
    ([[10, 20, 30], [20, 20, 10]], "5.00", None, True),
    ([[10, 20, 30], [20, 20, 10]], "5.00", ".025", True),
    ([[10, 20, 30], [20, 20, 10]], "5.00", "< .05", True),
    ([[10, 20, 30], [20, 20, 10]], "5.00", ".013", True),  # one-sided
    ([[10, 20, 30], [20, 20, 10]], "5.00", ".082", True),
    ([[10, 20, 30], [20, 20, 10]], "5.00", ".002", True),
    ([[10, 20, 30], [20, 20, 10]], "12.80", None, False),
    (THIRDS, "7.40", None, True),
    (THIRDS, "9.00", None, False),
])
def test_a_chi2_that_a_trend_test_could_give_is_flagged_only_when_named(table, chi2, p, may_be_trend):
    r = chi_squared(table, chi2=chi2, p=p, test=None)
    assert r.tier is (Tier.NOT_CHECKABLE if may_be_trend else Tier.INFEASIBLE)
    assert (TREND_NOTE in notes(r)) == may_be_trend
    named = chi_squared(table, chi2=chi2, p=p)
    assert named.tier is Tier.INFEASIBLE
    assert "trend" in named.explanation
    fisher = chi_squared(table, chi2=chi2, p=p, test="fisher")
    assert (fisher.tier is Tier.NOT_CHECKABLE) == (may_be_trend and p not in (".082", ".002"))


# A χ² that fits with a p of 1 df that is tested, so with "fisher" named (without a
# name the χ² alone is tested, and fits). [15, 25, 20] / [25, 15, 20]: E = 20
# throughout, Pearson 4 × 25/20 = 5.00 with 2 df, p = exp(-2.5) = .082; .025 is
# the tail with 1 df. The shares in row 1 are 3/8, 5/8, 4/8, not in order, so no
# trend test gives 5.00: rising scores do best with the last two pooled
# (15/40 and 45/80: E = 20 and 40, 2 × (25/20 + 25/40) = 3.75), falling ones
# with all three (40/80 = 20/40, so 0). Flagged.
# In the order 3/8, 4/8, 5/8 scores 1, 2, 3 give Pearson's 5.00: feasible.
# [1, 2, 2] / [4, 0, 0]: E = 25/9, 10/9, 10/9 and 20/9, 8/9, 8/9, so Pearson is
# (16/9)² (9/25 + 9/20) + 2 (8/9)² (9/10 + 9/8) = 2.56 + 3.20 = 5.76. The shares
# 1/5, 1, 1 are in order, so scores 0, 1, 1 give 5.76 too, and p = .016 is its
# tail with 1 df: it may be a trend test, not checkable. All the same with
# rows and columns swapped.
@pytest.mark.parametrize("swap", [False, True])
@pytest.mark.parametrize("table, chi2, p, tier", [
    ([[15, 25, 20], [25, 15, 20]], "5.00", ".025", Tier.INFEASIBLE),
    ([[15, 20, 25], [25, 20, 15]], "5.00", ".025", Tier.FEASIBLE),
    ([[1, 2, 2], [4, 0, 0]], "5.76", ".016", Tier.NOT_CHECKABLE),
])
def test_a_fitting_chi2_with_a_p_of_another_df(table, chi2, p, tier, swap):
    table = [list(c) for c in zip(*table)] if swap else table
    assert chi_squared(table, chi2=chi2, p=p, test=None).tier is Tier.FEASIBLE
    r = chi_squared(table, chi2=chi2, p=p, test="fisher")
    assert r.tier is tier
    assert (TREND_NOTE in notes(r)) == (tier is Tier.NOT_CHECKABLE)


# --- χ² and p together ------------------------------------------------------------
# The χ² and the p are each matched by any method; the result is the worse
# of the two fits.
# "χ² = 4.41, p = .0358": both Yates. Feasible.
# "χ² = 5.07, p = .0225": Pearson's χ² with Fisher's two-sided p. Feasible.
# "χ² = 4.41, p = .0243": Yates's χ² with Pearson's p, copied from two rows
# of one output table. Feasible.
# "χ² = 5.07, p = .05": the χ² fits (Pearson), no p method gives .05 (above).
# Infeasible. "χ² = 5.17, p = .024": the p fits, but no test gives a χ² in
# [5.165, 5.175] (Pearson 5.0715, N-1 5.0615, G² 5.665). Infeasible.
def test_chi2_and_p_are_matched_separately():
    yates = chi_squared(BOOK, chi2="4.41", p=".0358")
    assert yates.tier is Tier.FEASIBLE
    assert yates.matched == ("chi2: " + YATES, "p: " + YATES)
    assert yates.reported == "chi2: 4.41; p: .0358"
    fisher = chi_squared(BOOK, chi2="5.07", p=".0225")
    assert fisher.matched == ("chi2: " + PEARSON, "p: " + FISHER_2)
    mixed = chi_squared(BOOK, chi2="4.41", p=".0243")
    assert mixed.tier is Tier.FEASIBLE
    assert mixed.matched == ("chi2: " + YATES, "p: " + PEARSON)
    wrong_p = chi_squared(BOOK, chi2="5.07", p=".05")
    assert wrong_p.tier is Tier.INFEASIBLE
    assert wrong_p.matched == ("chi2: " + PEARSON,)
    assert "the reported p" in wrong_p.explanation
    wrong_chi2 = chi_squared(BOOK, chi2="5.17", p=".024")
    assert wrong_chi2.tier is Tier.INFEASIBLE
    assert "the reported χ²" in wrong_chi2.explanation


# --- Book example, §4.4.3 (p. 24) ---------------------------------------------------
# "(χ2(1,179) = 6.407*, p=0.011)" for the reconstructed table (p. 25)
#     SICK [58, 40], WELL [33, 49]; N = 180.
# Pearson: X² = 6.4066 (rounds to 6.407), p = 0.01137 (rounds to .011).
# Yates 5.6714, p .01724; Fisher two-sided .01640, one-sided .00850.
# The χ² is Pearson's only (N-1: 6.371); the p is Pearson's and also G²'s
# (.0111) and, truncated, N-1's (.0116). Feasible. The quote's N = 179 does not match the table's
# 180 (docs/book-errata.md, entry 6); this check takes no N, so the
# slip does not affect it.
def test_book_contingency_example_is_pearson():
    r = chi_squared([[58, 40], [33, 49]], chi2="6.407", p="0.011")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == ("chi2: " + PEARSON, "p: " + PEARSON, "p: " + G2, "p: " + N_1)
    assert [str(m) for m in r.methods_tried if m.method in ("chi2: " + PEARSON, "chi2: " + YATES, "p: " + PEARSON)] == [
        "chi2: Pearson: 6.406 to 6.407 (fits: rounded)",
        "chi2: Yates (continuity-corrected): 5.671 to 5.672 (fits: no)",
        "p: Pearson: 0.01136 to 0.01137 (fits: rounded)",
    ]


# --- Infeasible and fits only if truncated -----------------------------------------
# The book's table with "p = .05" ([.045, .055]): Pearson .0243, Yates .0358,
# Fisher .0225 and .0145, halved Pearson .0122 and Yates .0179, and every
# other test (at most .0360) all miss; truncated ([.05, .06)) too. Infeasible.
# "p = .035" claims [.0345, .0355]: every method misses (the next below is
# SPSS's exact p, .0314). Truncated, [.035, .036): Yates's .0358 and, times
# N-1 over N, .03598 fit. Tier 2.
def test_infeasible_and_unusual_rounding():
    r = chi_squared(BOOK, p="= .05")
    assert r.tier is Tier.INFEASIBLE
    assert r.matched == ()
    assert "No method tried" in r.explanation
    truncated = chi_squared(BOOK, p="= .035")
    assert truncated.tier is Tier.UNUSUAL_ROUNDING
    assert truncated.matched == (YATES, CMH)


# --- Not checkable --------------------------------------------------------------
@pytest.mark.parametrize("p", [None, "> 0", "<= 1"])
def test_nothing_to_test_is_not_checkable(p):
    r = chi_squared(BOOK, p=p)
    assert r.tier is Tier.NOT_CHECKABLE
    assert r.inputs_tested == ()


# --- Larger tables (r×c) -------------------------------------------------------------
# Invented 2×3 table: [10, 20, 30] and [20, 20, 10]. Row totals 60, 50;
# column totals 30, 40, 40; N = 110.
#     E = 16.364, 21.818, 21.818 / 13.636, 18.182, 18.182
#     X² = 6.364²/16.364 + 1.818²/21.818 + 8.182²/21.818
#        + 6.364²/13.636 + 1.818²/18.182 + 8.182²/18.182 = 12.528
#     df = (2 - 1)(3 - 1) = 2,  p = exp(-12.528/2) = 0.001904
# No Yates (2×2 only) and no one-sided reading (2 df); the other tests are
# worked above.
RXC = [[10, 20, 30], [20, 20, 10]]


def test_rxc_pearson():
    r = chi_squared(RXC, chi2="12.53", p=".002")
    assert r.tier is Tier.FEASIBLE
    statistics = [PEARSON, G2, N_1]
    assert [m.method for m in r.methods_tried] == (
        ["chi2: " + m for m in statistics] + ["p: " + m for m in [*statistics, FISHER_RXC]]
    )
    assert "p: " + PEARSON in r.matched
    assert "2×2 tables only" in r.explanation
    assert chi_squared(RXC, chi2="12.53", p=".002", sidedness="two-sided").tier is Tier.FEASIBLE


# A χ² that no test gives is flagged ("12.80": Pearson 12.53, G² 12.95).
def test_rxc_wrong_chi2_is_infeasible():
    assert chi_squared(RXC, chi2="12.80").tier is Tier.INFEASIBLE


# Below the size cap Fisher's exact test is tried, so a p that neither
# Pearson (.0019) nor any other test gives is flagged: ".03" claims [.025, .035]
# (truncated, [.03, .04)), and Fisher's p is near Pearson's for a table
# this size (.0018; the hand-worked 2×3 above is where they differ).
def test_rxc_p_from_no_test_is_flagged():
    r = chi_squared(RXC, p=".03")
    assert r.tier is Tier.INFEASIBLE
    assert r.matched == ()
    assert r.notes == ()


# --- Above the size cap: the p is set aside -----------------------------------------
# R's ?fisher.test example `Job` (Agresti's income × job satisfaction
# data), stored here (no R at test time). R fills matrix(c(1,2,1,0,
# 3,3,6,1, 10,10,14,9, 6,7,12,11), 4, 4) by column, so the rows (income)
# are [1, 3, 10, 6], [2, 3, 10, 7], [1, 6, 14, 12], [0, 1, 9, 11]; N = 96.
# R: fisher.test(Job) p = 0.7827; chisq.test(Job) X² = 5.9655, df = 9,
# p = 0.7434. Too many tables share its margins to enumerate (the bound
# is 138,630,800, against a cap of 3,000,000), so Fisher's test is not
# tried, and R's p, which Pearson does not give, is set aside, never
# flagged: with no χ² there is nothing left to test; with a χ², the χ²
# alone is tested. Either way the result carries the note `p-set-aside`,
# so the count of set-aside ps is not lost in the explanation.
JOB = [[1, 3, 10, 6], [2, 3, 10, 7], [1, 6, 14, 12], [0, 1, 9, 11]]


def test_rxc_above_the_cap_p_is_set_aside():
    alone = chi_squared(JOB, p="0.7827")
    assert alone.tier is Tier.NOT_CHECKABLE
    assert [n.code for n in alone.notes] == ["p-set-aside"]
    assert "Fisher" in alone.notes[0].text and "Fisher" not in alone.explanation  # said once
    unnamed = chi_squared(JOB, p="0.7827", test=None)
    assert [n.code for n in unnamed.notes] == [NOT_NAMED, "p-set-aside"]  # Fisher's test might give it
    fisher = chi_squared(JOB, p="0.7434", test="fisher")  # the one test named is not computed
    assert fisher.tier is Tier.NOT_CHECKABLE
    assert [n.code for n in fisher.notes] == ["p-set-aside"]
    assert "no other test" not in fisher.notes[0].text and "Fisher" in fisher.notes[0].text  # none was tried
    assert f"{MAX_TABLES:,}" in alone.notes[0].text
    with_chi2 = chi_squared(JOB, chi2="5.9655", p="0.7827")
    assert with_chi2.tier is Tier.FEASIBLE
    assert with_chi2.inputs_tested == ("table", "chi2", "test")
    assert [n.code for n in with_chi2.notes] == ["p-set-aside"]
    assert "set aside" in with_chi2.notes[0].text and "Fisher" in with_chi2.notes[0].text
    assert "set aside" not in with_chi2.explanation  # said once, in the note
    both_wrong = chi_squared(JOB, chi2="5.17", p="0.7827")
    assert both_wrong.tier is Tier.INFEASIBLE
    assert [n.code for n in both_wrong.notes] == ["p-set-aside"]
    # A p that Pearson gives is tested, not set aside.
    pearson = chi_squared(JOB, chi2="5.9655", p="0.7434")
    assert pearson.tier is Tier.FEASIBLE
    assert pearson.notes == ()
    assert "p: " + FISHER_RXC not in {m.method for m in pearson.methods_tried}


# --- Fisher's exact test for r×c tables (ticket 20) ---------------------------------
# Fisher's exact test generalises to r×c (Freeman–Halton; R's fisher.test,
# SPSS's exact test): with every margin fixed, a table has probability
#     P = (prod of row totals!)(prod of column totals!) / (N! prod of cells!)
# and p sums P over every table with the observed margins that is no more
# likely than the observed one (R: up to a relative 1e-7, so exact ties
# count). An r×c test has no sides.
#
# Hand-worked 2×3: [3, 1, 1] / [0, 2, 3]. Row totals 5, 5; columns 3, 3, 4;
# N = 10. The constant is 5!5!3!3!4!/10! = 24/7, so P = (24/7) / D with
# D = prod of cells!. A table is fixed by its first row (a, b, c), a + b + c
# = 5, a <= 3, b <= 3, c <= 4: 14 tables, with D (first row; second row):
#     (0,1,4) 24·12 = 288   (0,2,3) 12·6 = 72    (0,3,2) 12·12 = 144
#     (1,0,4) 24·12 = 288   (1,1,3)  6·4 = 24    (1,2,2)  4·4  = 16
#     (1,3,1)  6·12 = 72    (2,0,3) 12·6 = 72    (2,1,2)  4·4  = 16
#     (2,2,1)  4·6  = 24    (2,3,0) 12·24 = 288  (3,0,2) 12·12 = 144
#     (3,1,1)  6·12 = 72    (3,2,0) 12·24 = 288
# (sum of 1/D = 7/24, so the P sum to 1). Observed (3,1,1): D = 72, P = 1/21.
# No more likely: D >= 72, that is 4/288 + 2/144 + 4/72 (three exact ties
# besides the observed table) = 1/12, so p = (24/7)/12 = 2/7 = 0.2857.
# Pearson: E = 1.5, 1.5, 2 in both rows; X² = 2(1.5 + 1/6 + 1/2) = 4.333,
# 2 df, p = exp(-4.333/2) = 0.1146. ".29" ([.285, .295]) is Fisher's only,
# ".11" ([.105, .115]) Pearson's only (N-1: .142; G² .0625).
SMALL_2X3 = [[3, 1, 1], [0, 2, 3]]


@pytest.mark.parametrize("p, method", [(".29", FISHER_RXC), (".2857", FISHER_RXC), (".11", PEARSON)])
def test_rxc_fisher_hand_worked_2x3(p, method):
    r = chi_squared(SMALL_2X3, p=p)
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (method,)
    assert r.notes == ()


# Hand-worked 3×3: 2s on the diagonal, 0s elsewhere. Every margin is 2;
# N = 6; the constant is (2!)^6/6! = 64/720 = 4/45. The 21 tables with
# these margins:
#     6 with a 2 in each row and column (the permutations):  D = 2·2·2 = 8
#     9 with one 2 and four 1s (the 2 in any of the 9 cells):  D = 2
#     6 with six 1s (all 1s less a permutation):               D = 1
# (6/8 + 9/2 + 6 = 45/4, so the P sum to 1.) The observed table is one of
# the six with D = 8, the least likely: p = 6 × (4/45)/8 = 1/15 = 0.0667.
# Pearson: E = 2/3 in every cell; X² = 3 (4/3)²/(2/3) + 6 (2/3)²/(2/3)
# = 8 + 4 = 12, 4 df, p = exp(-6)(1 + 6) = 0.01735.
SMALL_3X3 = [[2, 0, 0], [0, 2, 0], [0, 0, 2]]


@pytest.mark.parametrize("p, method", [(".067", FISHER_RXC), (".0667", FISHER_RXC), (".017", PEARSON)])
def test_rxc_fisher_hand_worked_3x3(p, method):
    r = chi_squared(SMALL_3X3, p=p)
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (method,)


# Fisher's r×c test has no sides: "two-sided" tries it (and the result has
# no note); "one-sided" stays an input error (below).
def test_rxc_fisher_is_two_sided():
    r = chi_squared(SMALL_2X3, p=".29", sidedness="two-sided")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (FISHER_RXC,)
    assert r.notes == ()


# Matched separately, as for 2×2: Pearson's χ² (4.333) next to Fisher's p
# (copied from two rows of one output table) fits; a p no test gives
# (".20": Pearson .1146, Fisher .2857) is flagged.
def test_rxc_pearson_chi2_with_fisher_p():
    r = chi_squared(SMALL_2X3, chi2="4.33", p=".29")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == ("chi2: " + PEARSON, "p: " + FISHER_RXC)
    wrong = chi_squared(SMALL_2X3, chi2="4.33", p=".20")
    assert wrong.tier is Tier.INFEASIBLE
    assert "the reported p" in wrong.explanation


# The size cap rests on a bound counted before enumerating (a count, never
# a time limit, so the choice is deterministic). It must never be below the
# true number of tables, and is exact for two rows: the hand-worked 2×3
# has 14 tables, the 3×3 has 21 (both counted above). R's `Job` is above
# the cap, so no p is computed for it.
def test_rxc_size_bound():
    assert tables_bound(SMALL_2X3) == 14
    assert tables_bound(SMALL_3X3) >= 21
    assert tables_bound(JOB) > MAX_TABLES
    assert fisher_rxc_p(JOB) is None
    assert fisher_rxc_p(SMALL_2X3) == pytest.approx(2 / 7, rel=1e-12)


# --- Input errors ---------------------------------------------------------------------
@pytest.mark.parametrize("table, chi2, message", [
    ([[1, 2]], None, "at least 2 rows"),
    ([[1], [2]], None, "at least 2 rows"),
    ([[1, 2], [3]], None, "same number"),
    ([[1, -2], [3, 4]], None, "negative"),
    ([[1, 2.0], [3, 4]], None, "whole number"),
    ([[1, True], [3, 4]], None, "whole number"),
    ([[0, 0], [3, 4]], None, "row 1 has no counts"),
    ([[0, 2], [0, 4]], None, "column 1 has no counts"),
    ("1 2 3 4", None, "list of rows"),
    (BOOK, "-1.2", "negative"),
    (BOOK, "5%", "percent"),
])
def test_input_errors(table, chi2, message):
    with pytest.raises(InputError, match=message):
        chi_squared(table, chi2=chi2, p=".02")


# A χ² has no sign: no direction can be stated. And with more than one df
# there is no one-sided reading at all.
@pytest.mark.parametrize("table, sidedness, message", [
    (BOOK, "greater", "no sign"),
    (BOOK, "less", "no sign"),
    (BOOK, "sideways", "sidedness must be one of"),
    (RXC, "one-sided", "more than one df"),
    (RXC, "greater", "more than one df"),
])
def test_sidedness_input_errors(table, sidedness, message):
    with pytest.raises(InputError, match=message):
        chi_squared(table, p=".02", sidedness=sidedness)


def test_experimental():
    assert chi_squared(BOOK, p=".02").experimental is True


# --- Yates's correction is capped at |O - E| ---------------------------------------
# [5, 5] / [5, 6]: row and column totals 10, 11; N = 21; E = 100/21 = 4.762
# in the top-left cell, so |O - E| = 5/21 = 0.238 in every cell, below 1/2.
# R and SciPy then subtract only 0.238, so Yates's X² = 0 exactly (p = 1).
# Pearson: X² = 0.0434. An uncapped correction would give
# (1/2 - 5/21)² * sum(1/E) = 0.0525, which hand calculation and Prism give, so
# "0.05" is accepted too. "0.00" ([0, .005]) is Yates, or that times 20/21.
def test_yates_correction_is_capped():
    r = chi_squared([[5, 5], [5, 6]], chi2="0.00")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (YATES, CMH)
    assert chi_squared([[5, 5], [5, 6]], chi2="0.05").matched == (YATES_UNCAPPED,)


# =============================================================================
# Property: honest tables, any method, conventionally rounded, never flag
# =============================================================================
def _printed_p(p: float, rng: np.random.Generator) -> str:
    """p as a paper might print it, honestly, in one of the accepted forms."""
    rounded = round_float(p, int(rng.integers(1, 5)), str(rng.choice([ROUND_HALF_UP, ROUND_HALF_EVEN])))
    forms = [f"= {rounded}", f"p = {rounded}", f"≤ {rounded}", f">= {rounded}"]
    below = [t for t in ("0.001", "0.01", "0.05") if p < float(t)]
    if below:
        forms.append(f"< {below[0]}")
    if p >= 0.05:
        forms += ["n.s.", "> .05"]
    return forms[int(rng.integers(len(forms)))]


def _table(rng: np.random.Generator) -> list[list[int]]:
    """Counts from two to four groups over two to four categories, some
    small (cells of 0 and expected counts below 5 included), with no empty
    row or column."""
    while True:
        rows, cols = (2, 2) if rng.random() < 0.6 else tuple(rng.integers(2, 5, size=2))
        sizes = rng.integers(1, rng.choice([8, 40, 400]), size=rows)
        shift = rng.choice([0.0, 0.5, 2.0])
        table = []
        for i, n in enumerate(sizes):
            weights = np.exp(shift * i * np.arange(cols) / cols + rng.normal(0, 0.3, size=cols))
            table.append([int(x) for x in rng.multinomial(n, weights / weights.sum())])
        if all(sum(r) for r in table) and all(sum(c) for c in zip(*table)):
            return table


def _compositions(total: int, caps: list[int]):
    """Every way to split `total` into len(caps) counts, each within its cap."""
    if len(caps) == 1:
        if total <= caps[0]:
            yield (total,)
        return
    for x in range(min(total, caps[0]) + 1):
        for rest in _compositions(total - x, caps[1:]):
            yield (x,) + rest


def _tables(rows: list[int], cols: list[int]):
    """Every table with these row and column totals, row by row."""
    if len(rows) == 1:
        yield [tuple(cols)]
        return
    for first in _compositions(rows[0], cols):
        for rest in _tables(rows[1:], [c - x for c, x in zip(cols, first)]):
            yield [first] + rest


def _fisher_rxc_by_brute_force(table: list[list[int]]) -> float:
    """Fisher's exact p for an r×c table, independently of the check: every
    table with the observed margins, in exact integers. P is proportional
    to 1 / (product of cells!), so p is the share of that weight carried by
    the tables no more likely than the observed one (exact ties included)."""
    def weight(t) -> int:
        return math.prod(math.factorial(x) for row in t for x in row)

    observed = weight(table)
    total, kept = Fraction(0), Fraction(0)
    for t in _tables([sum(r) for r in table], [sum(c) for c in zip(*table)]):
        w = weight(t)
        total += Fraction(1, w)
        if w >= observed:
            kept += Fraction(1, w)
    return float(kept / total)


_BRUTE_FORCE_N = 16  # the brute force above is quick up to about this N


def _correlation2(table: list[list[int]], rows, cols) -> float:
    """r² of row and column scores, over the participants one by one."""
    counts = np.ravel(table)
    x, y = np.repeat(np.repeat(rows, len(cols)), counts), np.repeat(np.tile(cols, len(rows)), counts)
    return float(np.corrcoef(x, y)[0, 1] ** 2)


def _exact_2x2(table: list[list[int]]) -> dict[str, float]:
    """Every exact p of a 2×2 table, in exact integers: the number of ways to
    each count x in the top-left cell."""
    (a, b), (c, d) = table
    n, row, col = a + b + c + d, a + b, a + c
    ways = {x: math.comb(col, x) * math.comb(n - col, row - x) for x in range(max(0, row + col - n), min(row, col) + 1)}

    def share(keep) -> Fraction:
        return Fraction(sum(w for x, w in ways.items() if keep(x, w)), sum(ways.values()))

    half = share(lambda x, _: x == a) / 2
    below, above = share(lambda x, _: x <= a), share(lambda x, _: x >= a)
    likely, tail = share(lambda _, w: w <= ways[a]), min(below, above)
    return {name: float(p) for name, p in {
        "fisher two-sided": likely,
        "fisher doubled": min(Fraction(1), 2 * tail),
        "fisher mid-p": likely - half,
        "fisher mid-p doubled": 2 * (tail - half),
        "exact pearson": share(lambda x, _: abs(n * x - row * col) >= abs(n * a - row * col)),
        "fisher halved": tail,
        "fisher opposite": max(below, above),
        "fisher mid-p halved": tail - half,
        "fisher mid-p opposite": 1 - (tail - half),
    }.items()}


def _honest_statistics(table: list[list[int]]) -> dict[str, tuple[float, int]]:
    """Every χ² (and its df) a paper may print as "chi squared", computed
    independently of the check: SciPy, or a definition on the participants."""
    n = sum(map(sum, table))
    ones = range(len(table)), range(len(table[0]))
    pearson, _, df, _ = stats.chi2_contingency(table, correction=False)
    found = {
        "pearson": (pearson, df),
        "g2": (stats.chi2_contingency(table, correction=False, lambda_="log-likelihood")[0], df),
        "n-1": (pearson * (n - 1) / n, df),
    }
    if df > 1:
        r2 = _correlation2(table, *ones)
        return found | {"trend": (n * r2, 1), "linear-by-linear": ((n - 1) * r2, 1)}
    yates, _, _, expected = stats.chi2_contingency(table, correction=True)
    found |= {"yates": (yates, 1), "corrected mantel-haenszel": (yates * (n - 1) / n, 1),
              "uncapped yates": (float(((abs(table - expected) - 0.5) ** 2 / expected).sum()), 1)}
    if (abs(table - expected) >= 0.5).all():
        del found["uncapped yates"]  # the same as Yates
    for name, groups in ("z² rows", np.array(table)), ("z² columns", np.array(table).T):
        size = groups.sum(axis=1)
        share = groups[:, 0] / size
        variance = (share * (1 - share) / size).sum()
        if variance > 0:
            found[name] = ((share[0] - share[1]) ** 2 / variance, 1)
    return found


def _honest(table: list[list[int]], rng: np.random.Generator) -> tuple[str, float | None, float]:
    """A test that applies to the table, drawn at random, its χ² (None for an
    exact test) and its p. A one-sided p may be in either direction: the
    data's ("halved") or the other ("opposite")."""
    statistics = _honest_statistics(table)
    methods = {name: (x2, float(stats.chi2.sf(x2, df))) for name, (x2, df) in statistics.items()}
    if np.shape(table) == (2, 2):
        methods |= {f"{name} halved": (x2, p / 2) for name, (x2, p) in list(methods.items())} | {
            f"{name} opposite": (x2, 1 - p / 2) for name, (x2, p) in methods.items()}
        if rng.random() < 0.3:
            methods = {name: (None, p) for name, p in _exact_2x2(table).items()}
    elif sum(map(sum, table)) <= _BRUTE_FORCE_N:  # well below the size cap
        fisher = None, _fisher_rxc_by_brute_force(table)
        methods |= {name: fisher for name in ("fisher r×c", "fisher r×c, again", "fisher r×c, once more")}  # drawn often
    name = str(rng.choice(list(methods)))
    x2, p = methods[name]
    return name, None if x2 is None else float(x2), p


# Honest values, with the sidedness entered or not, never flag; the note
# appears exactly when nothing was entered and no two-sided p method fits.
# Small r×c tables get Fisher's exact p too (ticket 20), from the brute
# force above, so a p that only Fisher gives is never flagged below the cap.
def test_property_honest_tables_never_flag():
    rng = np.random.default_rng(20261215)
    drawn: dict[str, int] = {}
    unnamed = 0
    for _ in range(2500):
        table = _table(rng)
        name, x2, p = _honest(table, rng)
        x2_name = name
        drawn[name] = drawn.get(name, 0) + 1
        two_sided = not name.endswith(("halved", "opposite"))
        entered = [None, "two-sided" if two_sided else "one-sided"][int(rng.integers(2))]
        if entered is None and name.endswith("opposite"):
            entered = "one-sided"  # a test against the data is tried only when stated (an honest paper says)
        mode = rng.choice([ROUND_HALF_UP, ROUND_HALF_EVEN])
        reported = rng.choice(["chi2", "p", "both"])
        if x2 is None or rng.random() < 0.3:
            # An exact p, printed alone or next to a χ² copied from another
            # row of the same output, or any p next to another row's χ².
            if x2 is None:
                reported = rng.choice(["p", "both"])
            others = _honest_statistics(table)
            x2_name = str(rng.choice(list(others)))
            x2 = float(others[x2_name][0])
        chi2_text = round_float(x2, int(rng.integers(0, 4)), mode) if reported != "p" else None
        p_text = _printed_p(p, rng) if reported != "chi2" else None
        test = [None, "chi-squared", "fisher" if name.startswith("fisher") else "chi-squared"][int(rng.integers(3))]
        if test == "chi-squared" and {name, x2_name} & {"trend", "linear-by-linear"}:
            test = None  # a trend test is not entered as an ordinary one
        r = chi_squared(table, chi2=chi2_text, p=p_text, sidedness=entered, test=test)
        # ">= 0.000" (a tiny p rounded to zero) or "≤ 1.0" (p = 1, common for
        # tables with no association) allows every p: nothing to test.
        vacuous_p = p_text is not None and ReportedP(p_text).conventional() == Interval(Fraction(0), Fraction(1))
        case = (table, name, x2, p, chi2_text, p_text, entered, test, r.explanation)
        if chi2_text is None and (vacuous_p or test is None):
            assert r.tier is Tier.NOT_CHECKABLE, case
            assert notes(r) == ([] if vacuous_p else [NOT_NAMED]), case  # never: no computed test gives it
            unnamed += not vacuous_p
            continue
        assert r.tier is Tier.FEASIBLE, case
        if test is None and p_text is not None and not vacuous_p:  # its p is not tested: one note says what it fits
            (code,) = notes(r)
            assert code in ("fits-ordinary-p", "fits-non-default-p"), case
            unnamed += 1
            continue
        p_tested = p_text is not None and not vacuous_p
        expect_note = p_tested and entered is None and one_sided_note_expected(
            r.methods_tried,
            lambda m: ", one-sided" not in m,
            lambda m: chi2_text is None or m.startswith("p: "),
        )
        assert sided_notes(r) == ([NOTE] if expect_note else []), case
    assert len(drawn) == 38 and min(drawn.values()) >= 5, drawn  # every test tried is exercised
    assert unnamed >= 200


# An altered or an adjusted p, or anything else, with no χ² and no test
# named: never a flag, and always countable.
def test_property_an_unnamed_p_alone_is_never_flagged():
    rng = np.random.default_rng(20261226)
    for _ in range(300):
        r = chi_squared(_table(rng), p=round_float(float(rng.random()), 3), test=None)
        assert r.tier is Tier.NOT_CHECKABLE
        assert notes(r)[0] == NOT_NAMED
        assert (NO_COMPUTED in notes(r)) == (r.matched == () and "p-set-aside" not in notes(r))


# A trend χ² with any row and column scores, uncorrected or times (N-1)/N, and
# Kruskal-Wallis's χ² (SciPy, tie-corrected; a paper's groups may be the rows
# or the columns), alone or with its p: never flagged while the test is not
# named as an ordinary chi-squared test.
def test_property_a_trend_with_unknown_scores_is_never_flagged():
    rng = np.random.default_rng(74)
    may_be = 0
    for _ in range(1000):
        table = _table(rng)
        if np.shape(table) == (2, 2):
            continue
        n = sum(map(sum, table))
        if rng.random() < 0.3:
            groups = table if rng.random() < 0.5 else [list(c) for c in zip(*table)]
            x2, p = stats.kruskal(*[np.repeat(np.arange(len(g)), g) for g in groups])
        else:
            scores = [np.cumsum(rng.choice([0.5, 1, 2, 5], size=k)) for k in np.shape(table)]
            x2 = (n - int(rng.integers(2))) * _correlation2(table, *scores)
            p = stats.chi2.sf(x2, 1) / int(rng.choice([1, 1, 2]))  # sometimes one-sided
        chi2_text = round_float(float(x2), int(rng.integers(0, 4)))
        p_text = _printed_p(float(p), rng) if rng.random() < 0.6 else None
        r = chi_squared(table, chi2=chi2_text, p=p_text, test=None)
        assert r.tier in (Tier.FEASIBLE, Tier.NOT_CHECKABLE, Tier.UNUSUAL_ROUNDING), (table, x2, p, chi2_text, p_text)
        may_be += TREND_NOTE in notes(r)
    assert may_be >= 100
