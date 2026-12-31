"""Tests for the 2x2 contingency-table reconstruction check.

Each hand example is worked out in the comment above it, so a reader can
verify the expected answer without running any code. Examples from
Heathers (2025), "An Introduction to Forensic Metascience", should be added
here as they are worked through (see docs/check-catalogue.md, check #1).
"""

import random

import pytest
from fractions import Fraction

from dtacheck.checks.contingency import check_two_by_two
from dtacheck.errors import InputError
from dtacheck.reported import Reported
from dtacheck.result import Tier
from rounding import round_fraction


# --- Hand example 1: the motivating case -----------------------------------
# 50 diseased, 40 healthy. Sensitivity = TP/50 can only be 0%, 2%, 4%, ...
# so 87% is impossible (86% or 88% are the neighbours). Specificity = TN/40
# moves in steps of 2.5%: 90.0% or 92.5%, never 91%.
def test_impossible_sens_and_spec():
    r = check_two_by_two(
        n_pos=50,
        n_neg=40,
        sensitivity=Reported("87", percent=True),
        specificity=Reported("91", percent=True),
    )
    assert r.tier is Tier.INFEASIBLE
    assert r.witnesses == []


# --- Hand example 2: the same study, honestly reported ---------------------
# TP = 43 -> 43/50 = 86%. TN = 36 -> 36/40 = 90%. Exactly one table fits.
def test_feasible_has_unique_witness():
    r = check_two_by_two(
        n_pos=50,
        n_neg=40,
        sensitivity=Reported("86", percent=True),
        specificity=Reported("90", percent=True),
    )
    assert r.tier is Tier.FEASIBLE
    assert [(w.tp, w.fp, w.fn, w.tn) for w in r.witnesses] == [(43, 4, 7, 36)]


# --- Hand example 3: only truncation explains it ---------------------------
# n_pos = 3, TP = 2 -> 66.67%. Rounded to whole percent that is 67%.
# A paper reporting "66%" is only consistent if it truncated instead of
# rounding. That is unusual but not an error, so it is tier 2, not tier 1.
def test_truncation_only_is_tier_two():
    r = check_two_by_two(
        n_pos=3, n_neg=10, sensitivity=Reported("66", percent=True)
    )
    assert r.tier is Tier.UNUSUAL_ROUNDING


# --- Hand example 4: exact half is ambiguous, so never flag it --------------
# n_pos = 8, TP = 1 -> 12.5%. Round-half-up gives 13%, round-half-even
# gives 12%. Both are conventional, so "12%" and "13%" are both feasible.
def test_half_boundary_both_directions_feasible():
    for shown in ("12", "13"):
        r = check_two_by_two(
            n_pos=8, n_neg=8, sensitivity=Reported(shown, percent=True)
        )
        assert r.tier is Tier.FEASIBLE, shown


# --- Hand example 5: each metric fine alone, impossible together ------------
# 10 diseased, 10 healthy. Sens 50% -> TP = 5. Spec 50% -> TN = 5, FP = 5.
# PPV = TP/(TP+FP) = 5/10 = 50%. A reported PPV of 60% cannot coexist with
# the other two values, even though 60% alone is a possible PPV. (It could be right
# at another prevalence, so this needs the declaration: tests/test_ppv_npv_source.py.)
def test_metrics_jointly_infeasible():
    r = check_two_by_two(
        n_pos=10,
        n_neg=10,
        sensitivity=Reported("50", percent=True),
        specificity=Reported("50", percent=True),
        ppv=Reported("60", percent=True),
        ppv_npv_from_sample=True,
    )
    assert r.tier is Tier.INFEASIBLE


# --- Hand example 6: proportions and percentages are the same check --------
def test_proportion_notation_equivalent():
    r = check_two_by_two(
        n_pos=50, n_neg=40, sensitivity=Reported("0.87"), specificity=Reported("0.91")
    )
    assert r.tier is Tier.INFEASIBLE


# --- Hand example 6b: printed forms of the same claim ------------------------
# ".87" (leading dot) is the proportion 0.87, and "87%" carries its own
# percent sign. Both are the same impossible claim as example 1.
def test_leading_dot_and_percent_sign_forms():
    for sens, spec in ((".87", ".91"), ("87%", "91%")):
        r = check_two_by_two(
            n_pos=50, n_neg=40, sensitivity=Reported(sens), specificity=Reported(spec)
        )
        assert r.tier is Tier.INFEASIBLE, (sens, spec)


# --- Hand example 7: only the total is known --------------------------------
# N = 20, prevalence 50% -> n_pos = 10. Sensitivity 85% needs TP/10 = 0.85,
# impossible (80% or 90%). With prevalence unknown, n_pos = 20 gives 17/20
# = 85%, so the same sensitivity becomes feasible.
def test_total_only():
    assert check_two_by_two(
        n_total=20,
        prevalence=Reported("50", percent=True),
        sensitivity=Reported("85", percent=True),
    ).tier is Tier.INFEASIBLE
    assert check_two_by_two(
        n_total=20, sensitivity=Reported("85", percent=True)
    ).tier is Tier.FEASIBLE


# --- Hand example 8: a reported metric with a zero denominator --------------
# No diseased participants means sensitivity is undefined, so reporting one
# is inconsistent.
def test_undefined_metric_reported():
    r = check_two_by_two(n_pos=0, n_neg=10, sensitivity=Reported("0", percent=True))
    assert r.tier is Tier.INFEASIBLE
    assert "sensitivity is undefined with n_pos = 0" in r.explanation


# The same with specificity, and with no participants at all, where every
# metric is undefined. With only n_total known, a split with n_pos = 0 is
# just one split that fails; the others are tried as usual.
def test_undefined_metric_named():
    r = check_two_by_two(n_pos=10, n_neg=0, specificity=Reported("90", percent=True))
    assert r.tier is Tier.INFEASIBLE
    assert "specificity is undefined with n_neg = 0" in r.explanation
    r = check_two_by_two(n_total=0, accuracy=Reported("90", percent=True))
    assert r.tier is Tier.INFEASIBLE
    assert "accuracy is undefined with no participants" in r.explanation
    assert check_two_by_two(n_total=10, sensitivity=Reported("50", percent=True)).tier is Tier.FEASIBLE


# --- Book example: Heathers (2025) §4.4.3, pp. 24-25 --------------------------
# "63.7% of participants in the intervention were well, compared to 44.9% in
# the control group", 180 participants in all. Read as a 2x2 with
# intervention as the "positive" group and "well" as the positive result:
#   sensitivity = well/intervention = 63.7%
#   specificity = sick/control = 100% - 44.9% = 55.1%
# (one decimal on both sides, so [44.85, 44.95] maps exactly to
# [55.05, 55.15]; nothing is lost by taking the complement).
#
# GRIM on 63.7% (interval [0.6365, 0.6375]) admits intervention sizes
#   80, 91, 102, 113, 124, 135, 146, 157, 160, 168, 171, 179
# the same list the book prints. (At n = 80, 51/80 = 0.6375 exactly. The book
# says it "would typically round to 0.638"; this check treats an exact half
# as conventional either way, see hand example 4.)
# The control group is 180 - n, and 44.9% must fit it too:
#   n = 91, control 89:  58/91 = 0.63736 -> 63.7%;  40/89 = 0.44944 -> 44.9%
#   n = 102, control 78: 65/102 = 0.63725 -> 63.7%; 35/78 = 0.44872 -> 44.9%
#   every other n: no whole count in the control group gives 44.9%
#     (e.g. n = 80, control 100: 44/100 = 44.0%, 45/100 = 45.0%).
# So two tables fit. The book keeps 91/89 because the groups were randomised,
# and names 102 as the next, rejected, solution (it prints the control group
# as 79; 180 - 102 = 78, errata entry 4). The check makes no balance assumption, so it
# reports both, 91/89 first.
# Given the group sizes, the table is unique and matches the book's:
#   intervention 58 well, 33 sick; control 40 well, 49 sick.
# The book's text and table disagree here and elsewhere in this example; this
# test follows the quoted sentence (63.7% "well"). See docs/book-errata.md,
# entries 2-4 and 6.
BOOK_SENS = Reported("63.7", percent=True)
BOOK_SPEC = Reported("55.1", percent=True)  # 100% - 44.9%


def test_book_4_4_3_group_sizes_known():
    r = check_two_by_two(n_pos=91, n_neg=89, sensitivity=BOOK_SENS, specificity=BOOK_SPEC)
    assert r.tier is Tier.FEASIBLE
    assert [(w.tp, w.fp, w.fn, w.tn) for w in r.witnesses] == [(58, 40, 33, 49)]


def test_book_4_4_3_total_only():
    r = check_two_by_two(n_total=180, sensitivity=BOOK_SENS, specificity=BOOK_SPEC)
    assert r.tier is Tier.FEASIBLE
    assert r.n_witnesses == 2
    assert [(w.tp, w.fp, w.fn, w.tn) for w in r.witnesses] == [
        (58, 40, 33, 49),  # 91 / 89, the book's answer
        (65, 35, 37, 43),  # 102 / 78, the book's "next solution"
    ]


def test_nothing_reported_is_not_checkable():
    r = check_two_by_two(n_pos=10, n_neg=10)
    assert r.tier is Tier.NOT_CHECKABLE


# --- The common result part -------------------------------------------------
# The 2x2 check is thesis core, so it is never labelled experimental, and it
# names exactly the metrics it tested, in argument order.
def test_common_result_part():
    r = check_two_by_two(
        n_pos=50, n_neg=40,
        specificity=Reported("90", percent=True),
        sensitivity=Reported("86", percent=True),
    )
    assert r.experimental is False
    assert r.inputs_tested == ("sensitivity", "specificity")
    assert r.explanation


# --- Input errors are not findings -------------------------------------------
# Without group sizes or a total there is nothing to build a table from, and a
# negative or fractional count is a typing mistake, not a property of the paper.
@pytest.mark.parametrize(
    "kwargs",
    [
        dict(sensitivity=Reported("86", percent=True)),
        dict(n_pos=-1, n_neg=10, sensitivity=Reported("86", percent=True)),
        # Ticket 27: a count is a whole number. A float crashed with a
        # TypeError; True was read as 1 and flagged.
        dict(n_pos=50.0, n_neg=40, sensitivity=Reported("86", percent=True)),
        dict(n_pos=True, n_neg=40, sensitivity=Reported("86", percent=True)),
        dict(n_total=90.5, sensitivity=Reported("86", percent=True)),
    ],
)
def test_bad_input_raises(kwargs):
    with pytest.raises(InputError):
        check_two_by_two(**kwargs)


# A value that is not a number as a paper would print it is refused before
# any table is searched.
@pytest.mark.parametrize("text", ["", "abc", "1e3", "8 7", "."])
def test_unprintable_value_raises(text):
    with pytest.raises(InputError):
        check_two_by_two(n_pos=50, n_neg=40, sensitivity=Reported(text))


# --- Property: the check never flags an honestly computed set ---------------
# Draw random true tables, compute every metric exactly, round it the
# conventional way at a random number of decimals, and feed it back. The
# result must always be FEASIBLE. This is the guarantee that matters most:
# a tier-1 flag must never come from the code itself.
def test_property_no_false_flags():
    rng = random.Random(20261209)
    for _ in range(500):
        n_pos, n_neg = rng.randint(1, 120), rng.randint(1, 120)
        tp, tn = rng.randint(0, n_pos), rng.randint(0, n_neg)
        fp, fn = n_neg - tn, n_pos - tp
        d = rng.choice([0, 1, 2])
        pct = lambda num, den: Reported(round_fraction(Fraction(100 * num, den), d), percent=True)  # noqa: E731
        kwargs = dict(
            n_pos=n_pos,
            n_neg=n_neg,
            sensitivity=pct(tp, n_pos),
            specificity=pct(tn, n_neg),
            accuracy=pct(tp + tn, n_pos + n_neg),
            prevalence=pct(n_pos, n_pos + n_neg),
        )
        if tp + fp:
            kwargs["ppv"] = pct(tp, tp + fp)
        if tn + fn:
            kwargs["npv"] = pct(tn, tn + fn)
        for declared in (True, False):
            r = check_two_by_two(**kwargs, ppv_npv_from_sample=declared)
            assert (r.tier, r.notes) == (Tier.FEASIBLE, ()), (n_pos, n_neg, tp, tn, d, kwargs)


# =============================================================================
# Printed cells (TP, FP, FN, TN): issue #44. Many DTA papers print the 2x2
# table itself. Any subset of the cells may be given; with all four the
# table is fixed. Cells must agree with the group sizes, and the metrics are
# then tested against the tables that have exactly those cells.
# =============================================================================
def cells(r):
    return [(w.tp, w.fp, w.fn, w.tn) for w in r.witnesses]


# --- All four cells, fitting -------------------------------------------------
# Hand example 2's table, printed: TP 43, FP 4, FN 7, TN 36.
#   n_pos = TP + FN = 43 + 7 = 50; n_neg = FP + TN = 4 + 36 = 40.
#   sensitivity 43/50 = 86%; specificity 36/40 = 90%;
#   PPV 43/47 = .914894 -> 91.5%.
def test_all_four_cells_fit():
    r = check_two_by_two(
        n_pos=50, n_neg=40, tp=43, fp=4, fn=7, tn=36,
        sensitivity=Reported("86%"), specificity=Reported("90%"), ppv=Reported("91.5%"),
        ppv_npv_from_sample=True,
    )
    assert r.tier is Tier.FEASIBLE
    assert cells(r) == [(43, 4, 7, 36)]
    assert r.given_cells == {"tp": 43, "fp": 4, "fn": 7, "tn": 36}
    assert r.inputs_tested == ("tp", "fp", "fn", "tn", "sensitivity", "specificity", "ppv")


# The four cells fix the group sizes, so none need be entered.
def test_all_four_cells_without_group_sizes():
    r = check_two_by_two(tp=43, fp=4, fn=7, tn=36, sensitivity=Reported("86%"))
    assert r.tier is Tier.FEASIBLE
    assert cells(r) == [(43, 4, 7, 36)]


# --- A sensitivity that does not match TP / (TP + FN) --------------------------
# TP 43, FN 7: 43/50 = 86%. A printed sensitivity of 88% is 44/50, a table
# that exists, so without the cells it passes; with them it is flagged.
def test_sensitivity_not_matching_cells():
    assert check_two_by_two(n_pos=50, n_neg=40, sensitivity=Reported("88%")).tier is Tier.FEASIBLE
    r = check_two_by_two(n_pos=50, n_neg=40, tp=43, fp=4, fn=7, tn=36, sensitivity=Reported("88%"))
    assert r.tier is Tier.INFEASIBLE
    assert r.witnesses == []
    assert r.given_cells == {"tp": 43, "fp": 4, "fn": 7, "tn": 36}


# --- Cells that do not sum to n_pos ---------------------------------------------
# TP 43 + FN 8 = 51 participants with the condition, but n_pos = 50. A
# reported inconsistency, not a typing mistake: INFEASIBLE, with the sum.
def test_cells_not_summing_to_n_pos():
    r = check_two_by_two(n_pos=50, n_neg=40, tp=43, fp=4, fn=8, tn=36, sensitivity=Reported("86%"))
    assert r.tier is Tier.INFEASIBLE
    assert "TP + FN = 43 + 8 = 51, but n_pos = 50" in r.explanation


def test_cells_not_summing_to_n_neg():
    r = check_two_by_two(n_pos=50, n_neg=40, fp=5, tn=36)
    assert r.tier is Tier.INFEASIBLE
    assert "FP + TN = 5 + 36 = 41, but n_neg = 40" in r.explanation


# All four sum to 43 + 4 + 7 + 36 = 90, but the paper says 91 took part.
def test_cells_not_summing_to_n_total():
    r = check_two_by_two(n_total=91, tp=43, fp=4, fn=7, tn=36, sensitivity=Reported("86%"))
    assert r.tier is Tier.INFEASIBLE
    assert "TP + FP + FN + TN = 43 + 4 + 7 + 36 = 90, but n_total = 91" in r.explanation


# One cell larger than its group: FN would be 50 - 51 = -1.
def test_one_cell_larger_than_its_group():
    r = check_two_by_two(n_pos=50, n_neg=40, tp=51)
    assert r.tier is Tier.INFEASIBLE
    assert "TP = 51 is more than n_pos = 50" in r.explanation


# The cells give n_pos = 43 + 7 = 50; with n_neg = 40 that is 90, not 95.
def test_cells_and_other_size_against_n_total():
    r = check_two_by_two(n_neg=40, n_total=95, tp=43, fn=7)
    assert r.tier is Tier.INFEASIBLE
    assert "TP + FN = 43 + 7 = 50 and n_neg = 40, which make 90, but n_total = 95" in r.explanation


# A cell larger than a group size that n_total gives: n_neg = 60 - 50 = 10,
# so FP = 15 cannot fit. The sum is shown, not a generic "no table".
def test_cell_larger_than_size_from_n_total():
    r = check_two_by_two(n_pos=50, n_total=60, fp=15)
    assert r.tier is Tier.INFEASIBLE
    assert "FP = 15 is more than n_neg = n_total - n_pos = 60 - 50 = 10" in r.explanation
    r = check_two_by_two(n_pos=50, n_total=60, fp=15, specificity=Reported("90%"))
    assert "FP = 15 is more than n_neg = n_total - n_pos = 60 - 50 = 10" in r.explanation


# --- Some of the cells -----------------------------------------------------------
# Only TP = 40 printed, n_pos 50, n_neg 40: sensitivity must be 40/50 = 80%,
# and any TN still fits the specificity: 90% is 36/40.
def test_some_cells_narrow_the_tables():
    r = check_two_by_two(n_pos=50, n_neg=40, tp=40, sensitivity=Reported("80%"), specificity=Reported("90%"))
    assert r.tier is Tier.FEASIBLE
    assert cells(r) == [(40, 4, 10, 36)]
    assert r.given_cells == {"tp": 40}
    r = check_two_by_two(n_pos=50, n_neg=40, tp=41, sensitivity=Reported("80%"))
    assert r.tier is Tier.INFEASIBLE  # 41/50 = 82%


# With only n_total, the cells narrow the splits too. Hand example 7: N = 20,
# sensitivity 85%. With TP = 17 printed, 17/n_pos in [.845, .855] only for
# n_pos = 20 (17/20 = .85; 17/19 = .895, 17/21 = .810). With prevalence 50%
# as well, n_pos = 10 < TP: no table.
def test_cells_with_total_only():
    r = check_two_by_two(n_total=20, tp=17, sensitivity=Reported("85%"))
    assert r.tier is Tier.FEASIBLE
    assert cells(r) == [(17, 0, 3, 0)]
    r = check_two_by_two(n_total=20, tp=17, sensitivity=Reported("85%"), prevalence=Reported("50%"))
    assert r.tier is Tier.INFEASIBLE


# --- Cells and sizes without a metric ----------------------------------------------
# Cells that agree with the sizes were tested (they could have disagreed), so
# FEASIBLE. Cells alone are not tested against anything: NOT_CHECKABLE.
def test_cells_and_sizes_without_metrics():
    r = check_two_by_two(n_pos=50, n_neg=40, tp=43, fp=4, fn=7, tn=36)
    assert r.tier is Tier.FEASIBLE
    assert r.inputs_tested == ("tp", "fp", "fn", "tn")
    assert check_two_by_two(tp=43, fp=4, fn=7, tn=36).tier is Tier.NOT_CHECKABLE


# --- Cells as input ----------------------------------------------------------------
@pytest.mark.parametrize("kwargs", [
    dict(tp=-1),
    dict(tn=3.0),
    dict(fp=True),
])
def test_bad_cell_raises(kwargs):
    with pytest.raises(InputError):
        check_two_by_two(n_pos=50, n_neg=40, sensitivity=Reported("86%"), **kwargs)


# Two cells of one group are not enough for the sizes of the other.
def test_cells_of_one_group_need_the_other_size():
    with pytest.raises(InputError, match=r"TP \+ FN give n_pos; give n_neg or n_total"):
        check_two_by_two(tp=43, fn=7, sensitivity=Reported("86%"))
    with pytest.raises(InputError, match=r"FP \+ TN give n_neg; give n_pos or n_total"):
        check_two_by_two(fp=4, tn=36, specificity=Reported("90%"))


# --- Property: honest cells never flag -----------------------------------------------
# As above, with a random subset of the true cells printed as well, and the
# group sizes sometimes left for the cells to give.
def test_property_honest_cells_no_false_flags():
    rng = random.Random(20261219)
    for _ in range(500):
        n_pos, n_neg = rng.randint(1, 80), rng.randint(1, 80)
        tp, tn = rng.randint(0, n_pos), rng.randint(0, n_neg)
        truth = {"tp": tp, "fp": n_neg - tn, "fn": n_pos - tp, "tn": tn}
        d = rng.choice([0, 1, 2])
        pct = lambda num, den: Reported(round_fraction(Fraction(100 * num, den), d), percent=True)  # noqa: E731
        kwargs = {k: v for k, v in truth.items() if rng.random() < 0.5}
        sizes = rng.choice(["both", "total", "none"])
        if sizes == "both" or len(kwargs) < 4 and sizes == "none":
            kwargs |= dict(n_pos=n_pos, n_neg=n_neg)
        elif sizes == "total":
            kwargs["n_total"] = n_pos + n_neg
        kwargs |= dict(sensitivity=pct(tp, n_pos), specificity=pct(tn, n_neg))
        if tp + truth["fp"]:
            kwargs["ppv"] = pct(tp, tp + truth["fp"])
        r = check_two_by_two(**kwargs, ppv_npv_from_sample=rng.random() < 0.5)
        assert r.tier is Tier.FEASIBLE, kwargs
        assert (tp, truth["fp"], truth["fn"], tn) in cells(r) or r.n_witnesses > len(r.witnesses), kwargs
