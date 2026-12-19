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
              that Pearson does not give is set aside.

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
PEARSON_1 = "Pearson, one-sided (half p)"
PEARSON_OTHER = "Pearson, one-sided, opposite tail (1 - half p)"
YATES_1 = "Yates (continuity-corrected), one-sided (half p)"
YATES_OTHER = "Yates (continuity-corrected), one-sided, opposite tail (1 - half p)"
P_METHODS = [PEARSON, PEARSON_1, YATES, YATES_1, FISHER_2, FISHER_1]  # nothing entered
ALL_P_METHODS = [PEARSON, PEARSON_1, PEARSON_OTHER, YATES, YATES_1, YATES_OTHER, FISHER_2, FISHER_1, FISHER_OTHER]
NOTE = "one-sided-not-stated"


def chi_squared(table, chi2=None, p=None, sidedness=None):
    return check_chi_squared(
        table=table,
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
# does. Feasible, and two-sided readings fit, so no note.
BOOK = [[9, 57], [117, 325]]


def test_book_example_is_feasible():
    r = chi_squared(BOOK, p="0.02")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (PEARSON, YATES_1, FISHER_2)
    assert [m.method for m in r.methods_tried] == P_METHODS
    assert r.reported_interval == "p: 0.015 to 0.025"
    assert r.inputs_tested == ("table", "p")
    assert r.notes == ()


# --- For each method, a p that only it reproduces -------------------------------
# The book's table again, with p printed to three decimals:
#   ".024" claims [.0235, .0245]: Pearson (.02432) only.
#   ".036" claims [.0355, .0365]: Yates (.03580) only.
#   ".022" claims [.0215, .0225]: Fisher two-sided (.02247) only.
#   ".014" claims [.0135, .0145]: Fisher one-sided (.01445) only.
#   ".012" claims [.0115, .0125]: Pearson halved (.02432 / 2 = .01216) only.
#   ".018" claims [.0175, .0185]: Yates halved (.03580 / 2 = .01790) only.
# Every one-sided p, with nothing entered, carries the note.
@pytest.mark.parametrize("p, method", [
    (".024", PEARSON),
    (".012", PEARSON_1),
    (".036", YATES),
    (".018", YATES_1),
    (".022", FISHER_2),
    (".014", FISHER_1),
])
def test_each_method_is_tried(p, method):
    r = chi_squared(BOOK, p=p)
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (method,)
    assert notes(r) == ([] if method in (PEARSON, YATES, FISHER_2) else [NOTE])


# The opposite tails, a one-sided test in the direction against the data,
# are tried only when a one-sided test is stated (with nothing entered a
# p is read as the book reads it: they are flagged):
#   ".988" claims [.9875, .9885]: Pearson, 1 - .01216 = .98784, only.
#   ".982" claims [.9815, .9825]: Yates, 1 - .01790 = .98210, only.
#   ".994" claims [.9935, .9945]: Fisher's larger tail, P(X >= 9) = .99430
#          (R: fisher.test(..., alternative = "greater")), only.
@pytest.mark.parametrize("p, method", [(".988", PEARSON_OTHER), (".982", YATES_OTHER), (".994", FISHER_OTHER)])
def test_opposite_tails_only_when_one_sided_is_stated(p, method):
    assert chi_squared(BOOK, p=p).tier is Tier.INFEASIBLE
    r = chi_squared(BOOK, p=p, sidedness="one-sided")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (method,)
    assert r.notes == ()


# --- Sidedness (ticket 23) ---------------------------------------------------------
# Declared two-sided: only Pearson, Yates and Fisher's two-sided p. A
# one-sided p (".012", Pearson halved) is then flagged. Declared one-sided:
# only the six one-sided readings, and ".024" (Pearson two-sided) is
# flagged. No sidedness note either way; ".994" declared two-sided is
# not significant while every two-sided p (.0225 to .0358) is, so it carries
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
    two_sided = [PEARSON, YATES, FISHER_2]
    expected = two_sided if sidedness == "two-sided" else [m for m in ALL_P_METHODS if m not in two_sided]
    assert [m.method for m in r.methods_tried] == expected


# The note and the tier are independent. Yates halved is .017898: ".0178"
# claims [.01775, .01785], which no reading meets; truncated, [.0178,
# .0179), Yates halved meets it. Tier 2, with the note.
def test_one_sided_truncated_is_tier_two_with_a_note():
    r = chi_squared(BOOK, p="= .0178")
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert r.matched == (YATES_1,)
    assert notes(r) == [NOTE]


# A p no reading gives: flagged, no note (".05" fits none of the nine).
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


# With a χ² alone, Pearson and Yates are tried (Fisher has no χ²):
#   "5.07" claims [5.065, 5.075]: Pearson (5.0715) only.
#   "4.41" claims [4.405, 4.415]: Yates (4.4067) only.
@pytest.mark.parametrize("chi2, method", [("5.07", PEARSON), ("4.41", YATES)])
def test_chi2_alone(chi2, method):
    r = chi_squared(BOOK, chi2=chi2)
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (method,)
    assert [m.method for m in r.methods_tried] == [PEARSON, YATES]
    assert r.inputs_tested == ("table", "chi2")


# --- χ² and p together ------------------------------------------------------------
# The χ² and the p are each matched by any method; the result is the worse
# of the two fits.
# "χ² = 4.41, p = .036": both Yates. Feasible.
# "χ² = 5.07, p = .022": Pearson's χ² with Fisher's two-sided p. Feasible.
# "χ² = 4.41, p = .024": Yates's χ² with Pearson's p, copied from two rows
# of one output table. Feasible.
# "χ² = 5.07, p = .05": the χ² fits (Pearson), no p method gives .05 (above).
# Infeasible. "χ² = 5.17, p = .024": the p fits, but neither 5.0715 nor
# 4.4067 is in [5.165, 5.175]. Infeasible.
def test_chi2_and_p_are_matched_separately():
    yates = chi_squared(BOOK, chi2="4.41", p=".036")
    assert yates.tier is Tier.FEASIBLE
    assert yates.matched == ("chi2: " + YATES, "p: " + YATES)
    assert yates.reported == "chi2: 4.41; p: .036"
    fisher = chi_squared(BOOK, chi2="5.07", p=".022")
    assert fisher.matched == ("chi2: " + PEARSON, "p: " + FISHER_2)
    mixed = chi_squared(BOOK, chi2="4.41", p=".024")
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
# Feasible, by Pearson only. The quote's N = 179 does not match the table's
# 180 (docs/book-errata.md, entry 6); this check takes no N, so the
# slip does not affect it.
def test_book_contingency_example_is_pearson():
    r = chi_squared([[58, 40], [33, 49]], chi2="6.407", p="0.011")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == ("chi2: " + PEARSON, "p: " + PEARSON)
    assert [str(m) for m in r.methods_tried[:3]] == [
        "chi2: Pearson: 6.406 to 6.407 (fits: rounded)",
        "chi2: Yates (continuity-corrected): 5.671 to 5.672 (fits: no)",
        "p: Pearson: 0.01136 to 0.01137 (fits: rounded)",
    ]


# --- Infeasible and fits only if truncated -----------------------------------------
# The book's table with "p = .05" ([.045, .055]): Pearson .0243, Yates .0358,
# Fisher .0225 and .0145, halved Pearson .0122 and Yates .0179 all miss;
# truncated ([.05, .06)) too. Infeasible.
# "p = .03" claims [.025, .035]: every method misses (.0243 and .0358 are
# just outside; the halved and Fisher p are lower still). Truncated, [.03, .04): Yates's .0358 fits. Tier 2.
def test_infeasible_and_unusual_rounding():
    r = chi_squared(BOOK, p="= .05")
    assert r.tier is Tier.INFEASIBLE
    assert r.matched == ()
    assert "No method tried" in r.explanation
    truncated = chi_squared(BOOK, p="= .03")
    assert truncated.tier is Tier.UNUSUAL_ROUNDING
    assert truncated.matched == (YATES,)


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
# Pearson's χ² is tried, and for p Pearson and Fisher's exact test (no
# Yates: 2×2 only), two-sided (with 2 df, no one-sided reading).
RXC = [[10, 20, 30], [20, 20, 10]]


def test_rxc_pearson():
    r = chi_squared(RXC, chi2="12.53", p=".002")
    assert r.tier is Tier.FEASIBLE
    assert [m.method for m in r.methods_tried] == ["chi2: " + PEARSON, "p: " + PEARSON, "p: " + FISHER_RXC]
    assert "p: " + PEARSON in r.matched
    assert "2×2 tables only" in r.explanation
    assert chi_squared(RXC, chi2="12.53", p=".002", sidedness="two-sided").tier is Tier.FEASIBLE


# A χ² that Pearson does not give is flagged: no other test is accepted
# for a χ² ("12.35" claims [12.345, 12.355]).
def test_rxc_wrong_chi2_is_infeasible():
    assert chi_squared(RXC, chi2="12.35").tier is Tier.INFEASIBLE


# Below the size cap Fisher's exact test is tried, so a p that neither
# Pearson (.0019) nor Fisher gives is flagged: ".03" claims [.025, .035]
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
    assert f"{MAX_TABLES:,}" in alone.notes[0].text
    with_chi2 = chi_squared(JOB, chi2="5.9655", p="0.7827")
    assert with_chi2.tier is Tier.FEASIBLE
    assert with_chi2.inputs_tested == ("table", "chi2")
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
    assert [m.method for m in pearson.methods_tried] == ["chi2: " + PEARSON, "p: " + PEARSON]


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
# ".11" ([.105, .115]) Pearson's only.
SMALL_2X3 = [[3, 1, 1], [0, 2, 3]]


@pytest.mark.parametrize("p, method", [(".29", FISHER_RXC), (".2857", FISHER_RXC), (".11", PEARSON)])
def test_rxc_fisher_hand_worked_2x3(p, method):
    r = chi_squared(SMALL_2X3, p=p)
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (method,)
    assert [m.method for m in r.methods_tried] == [PEARSON, FISHER_RXC]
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
# (1/2 - 5/21)² * sum(1/E) = 0.0525. So "0.00" ([0, .005]) is Yates only.
def test_yates_correction_is_capped():
    r = chi_squared([[5, 5], [5, 6]], chi2="0.00")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (YATES,)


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


def _honest(table: list[list[int]], rng: np.random.Generator) -> tuple[float | None, float, bool, bool]:
    """A χ² (or None, for Fisher) and p, computed independently (SciPy, or
    the brute force above for r×c Fisher) by a randomly chosen method that
    applies to the table, and whether that p is two-sided and whether it is
    an opposite tail. A one-sided p may be in either direction: the data's
    (half p, Fisher's smaller tail) or the other (1 - half p, the larger)."""
    methods = ["pearson"]
    if np.shape(table) == (2, 2):
        methods += [
            "pearson halved", "pearson opposite", "yates", "yates halved", "yates opposite",
            "fisher two-sided", "fisher one-sided", "fisher opposite",
        ]
    elif sum(map(sum, table)) <= _BRUTE_FORCE_N:  # well below the size cap
        methods += ["fisher r×c"]
    method = methods[int(rng.integers(len(methods)))]
    two_sided = method in ("pearson", "yates", "fisher two-sided", "fisher r×c")
    opposite = method.endswith("opposite")
    if method == "fisher r×c":
        return None, _fisher_rxc_by_brute_force(table), two_sided, opposite
    if method.startswith(("pearson", "yates")):
        x2, p, _, _ = stats.chi2_contingency(table, correction=method.startswith("yates"))
        p = float(p)
        if method.endswith("halved"):
            p /= 2
        elif method.endswith("opposite"):
            p = 1 - p / 2
        return float(x2), p, two_sided, opposite
    if method == "fisher two-sided":
        return None, float(stats.fisher_exact(table).pvalue), two_sided, opposite
    tails = [stats.fisher_exact(table, alternative=a).pvalue for a in ("less", "greater")]
    return None, float(min(tails) if method == "fisher one-sided" else max(tails)), two_sided, opposite


# Honest values, with the sidedness entered or not, never flag; the note
# appears exactly when nothing was entered and no two-sided p method fits.
# Small r×c tables get Fisher's exact p too (ticket 20), from the brute
# force above, so a p that only Fisher gives is never flagged below the cap.
def test_property_honest_tables_never_flag():
    rng = np.random.default_rng(20261215)
    fisher_rxc_cases = 0
    for _ in range(1500):
        table = _table(rng)
        x2, p, two_sided, opposite = _honest(table, rng)
        fisher_rxc_cases += x2 is None and np.shape(table) != (2, 2)
        statements = [None, "two-sided" if two_sided else "one-sided"]
        entered = statements[int(rng.integers(2))]
        if entered is None and opposite:
            entered = "one-sided"  # a test against the data is tried only when stated (an honest paper says)
        mode = rng.choice([ROUND_HALF_UP, ROUND_HALF_EVEN])
        reported = rng.choice(["chi2", "p", "both"])
        if x2 is None or (np.shape(table) == (2, 2) and rng.random() < 0.3):
            # Fisher's p, printed alone or next to a χ² copied from another
            # row of the same output (Pearson's or Yates's).
            if x2 is None:
                reported = rng.choice(["p", "both"])
            x2 = float(stats.chi2_contingency(table, correction=bool(rng.random() < 0.5))[0])
        chi2_text = round_float(x2, int(rng.integers(0, 4)), mode) if reported != "p" else None
        p_text = _printed_p(p, rng) if reported != "chi2" else None
        r = chi_squared(table, chi2=chi2_text, p=p_text, sidedness=entered)
        # ">= 0.000" (a tiny p rounded to zero) or "≤ 1.0" (p = 1, common for
        # tables with no association) allows every p: nothing to test.
        vacuous_p = p_text is not None and ReportedP(p_text).conventional() == Interval(Fraction(0), Fraction(1))
        expected = Tier.NOT_CHECKABLE if vacuous_p and chi2_text is None else Tier.FEASIBLE
        case = (table, x2, p, chi2_text, p_text, entered, r.explanation)
        assert r.tier is expected, case
        p_tested = p_text is not None and not vacuous_p
        expect_note = p_tested and entered is None and one_sided_note_expected(
            r.methods_tried,
            lambda m: m.removeprefix("p: ") in {PEARSON, YATES, FISHER_2, FISHER_RXC},
            lambda m: chi2_text is None or m.startswith("p: "),
        )
        assert sided_notes(r) == ([NOTE] if expect_note else []), case
    assert fisher_rxc_cases >= 30  # the r×c Fisher p is exercised
