"""Where a PPV, NPV or accuracy comes from (issue #77, ADR 0018), and values averaged over
readers or folds (issue #83, ADR 0019).

A PPV or NPV need not be counted in the study's own table: case-control studies often
compute it with Bayes' rule at an outside prevalence. With se, sp and prevalence P:

    PPV = se P / (se P + (1 - sp)(1 - P)),   NPV = sp (1 - P) / (sp (1 - P) + (1 - se) P).

Most examples use one invented study: 100 with and 100 without the condition, sensitivity 90%,
specificity 80%, so TP 90, FP 20, FN 10, TN 80. In its own sample (prevalence 50%) PPV = 90/110 =
81.8% and NPV = 80/90 = 88.9%. At a prevalence of 10%, PPV = .09 / (.09 + .18) = 33.3% and
NPV = .72 / (.72 + .01) = 98.6%.
"""

import random
import time
from fractions import Fraction as F

import pytest

from dtacheck.checks.contingency import METRICS, Table, check_two_by_two
from dtacheck.checks.cutoff_table import check_cutoff_table
from dtacheck.checks.sens_spec_ci import check_sens_spec_ci
from dtacheck.errors import InputError
from dtacheck.reported import CutoffRow, Reported as R
from dtacheck.result import Tier
from rounding import round_fraction

OTHER, INPUTS, SWAP, BALANCED = (
    "fits-other-prevalence", "fits-from-rounded-inputs", "fits-if-swapped", "fits-balanced-accuracy",
)
AVERAGED, UNCLEAR = "averaged-not-tested", "pooled-or-averaged-unclear"
OWN = dict(ppv_npv_from_sample=True)
AT_10 = dict(ppv_npv_prevalence=R("10%"))


def study(sensitivity="90%", specificity="80%", n_pos=100, n_neg=100, **kwargs):
    printed = {k: R(v) if isinstance(v, str) and "averaging" not in k else v for k, v in kwargs.items()}
    if sensitivity:
        printed["sensitivity"] = R(sensitivity)
    if specificity:
        printed["specificity"] = R(specificity)
    return check_two_by_two(n_pos=n_pos, n_neg=n_neg, **printed)


def codes(r):
    return [n.code for n in r.notes]


def text(r, code):
    [note] = [n.text for n in r.notes if n.code == code]
    return note


# --- The issue's table ---------------------------------------------------------------------

def test_own_sample_values_fit_without_a_note():
    r = study(ppv="81.8%", npv="88.9%")
    assert (r.tier, r.notes) == (Tier.FEASIBLE, ())
    assert r.inputs_tested == ("sensitivity", "specificity", "ppv", "npv")
    assert r.witnesses == [Table(90, 20, 10, 80)]


# A PPV alone cannot fail: 33.3% is right at some prevalence. With se in [.895, .905] and sp in
# [.795, .805], the odds of the prevalence are odds(PPV) (1 - sp) / se: from .3325/.6675 x .195/.905
# = .10733 (9.7%) to .3335/.6665 x .205/.895 = .11461 (10.3%).
def test_one_value_alone_is_not_tested_but_noted():
    r = study(ppv="33.3%")
    assert r.tier is Tier.FEASIBLE
    assert r.inputs_tested == ("sensitivity", "specificity")
    assert codes(r) == [OTHER]
    assert "9.7% to 10.3%" in text(r, OTHER) and "50%" in text(r, OTHER)
    # NPV 98.6% alone: odds of the prevalence = (1 - NPV)/NPV x sp/(1 - se), from .0135/.9865 x .795/.105
    # = .1036 (9.4%) to .0145/.9855 x .805/.095 = .1247 (11.1%).
    r = study(npv="98.6%")
    assert r.inputs_tested == ("sensitivity", "specificity") and codes(r) == [OTHER]
    assert "9.4% to 11.1%" in text(r, OTHER)


def test_stated_prevalence():
    r = study(ppv="33.3%", **AT_10)
    assert (r.tier, r.notes) == (Tier.FEASIBLE, ())
    assert r.inputs_tested == ("sensitivity", "specificity", "ppv", "ppv_npv_prevalence")
    assert study(ppv="33.3%", npv="98.6%", **AT_10).tier is Tier.FEASIBLE
    # Largest PPV: se .905, sp .805, P .105: .095025 / (.095025 + .174525) = 35.3%. So neither 71.8% nor
    # the sample's own 81.8% is a PPV at 10%.
    for ppv in ("71.8%", "81.8%"):
        r = study(ppv=ppv, **AT_10)
        assert r.tier is Tier.INFEASIBLE
        assert "10%" in r.explanation and "PPV" in r.explanation
    assert study(ppv="33.3%", npv="95.0%", **AT_10).tier is Tier.INFEASIBLE


# "10%" is 9.5% to 10.5%. PPV 34.5% needs the high end: .9 x .105 / (.0945 + .2 x .895) = 34.6%. NPV 98.7% needs
# the low end: .8 x .905 / (.724 + .1 x .095) = 98.7%. So each fits alone, but not both at one prevalence: the
# odds .345/.655 x .987/.013 = 40.0 are above 36, the odds ratio. Declaring a prevalence must not weaken the check.
def test_stated_prevalence_still_needs_one_prevalence():
    def r(**printed):
        return study("90.0%", "80.0%", **printed)
    assert r(ppv="34.5%", **AT_10).tier is Tier.FEASIBLE
    assert r(npv="98.7%", **AT_10).tier is Tier.FEASIBLE
    assert r(ppv="34.5%", npv="98.7%").tier is Tier.INFEASIBLE
    assert r(ppv="34.5%", npv="98.7%", **AT_10).tier is Tier.INFEASIBLE


def test_own_sample_declared():
    assert study(ppv="81.8%", npv="88.9%", **OWN).tier is Tier.FEASIBLE
    r = study(ppv="33.3%", **OWN)
    assert r.tier is Tier.INFEASIBLE and r.notes == ()
    assert r.inputs_tested == ("sensitivity", "specificity", "ppv")
    assert "own sample" in r.explanation


# The diagnostic odds ratio is .9/.1 x .8/.2 = 36 (33.1 to 39.3 for the rounding intervals).
# odds(71.8%) x odds(88.9%) = 2.546 x 8.009 = 20.4: no prevalence gives both.
def test_a_pair_must_share_one_prevalence():
    assert study(ppv="33.3%", npv="98.6%").tier is Tier.FEASIBLE
    assert codes(study(ppv="33.3%", npv="98.6%")) == [OTHER]
    r = study(ppv="71.8%", npv="88.9%")
    assert r.tier is Tier.INFEASIBLE and r.notes == ()
    assert r.inputs_tested == ("sensitivity", "specificity", "ppv", "npv")
    assert "prevalence" in r.explanation


# Exchanged, the product of the odds stays 36, so a swap can only be noted. The values also fit
# another prevalence, so both notes hold (ADR 0013).
def test_swapped_pair_is_a_note():
    r = study(ppv="88.9%", npv="81.8%")
    assert r.tier is Tier.FEASIBLE
    assert codes(r) == [OTHER, SWAP]
    # One value alone, under the wrong name: 88.9% is the study's NPV.
    assert SWAP in codes(study(ppv="88.9%"))
    assert codes(study(ppv="88.9%", **AT_10)) == []  # a declared value is a flag, not a note


def test_declaring_both_is_an_input_error():
    with pytest.raises(InputError, match="both"):
        study(ppv="33.3%", **OWN, **AT_10)


@pytest.mark.parametrize("prevalence", ["10", "120%", "-5%"])
def test_a_stated_prevalence_must_be_a_proportion(prevalence):
    with pytest.raises(InputError, match="ppv_npv_prevalence"):
        study(ppv="33.3%", ppv_npv_prevalence=prevalence)


# --- Values computed from rounded inputs ------------------------------------------------------
# 59 of 67 = 88.06% and 49 of 61 = 80.33%, printed 88% and 80%. From these, at the study's own
# prevalence 67/128 = 52.34%: PPV = .88 x 67 / (.88 x 67 + .2 x 61) = 58.96/71.16 = 82.9%. The table
# itself gives 59/71 = 83.1%. No other prevalence is needed, so the note does not name one.
def test_value_from_rounded_inputs_at_the_samples_prevalence():
    r = study("88%", "80%", 67, 61, ppv="82.9%")
    assert r.tier is Tier.FEASIBLE and codes(r) == [INPUTS]
    # and NPV = .8 x 61 / (.8 x 61 + .12 x 67) = 48.8/56.84 = 85.9%; the table gives 49/57 = 86.0%.
    r = study("88%", "80%", 67, 61, ppv="82.9%", npv="85.9%")
    assert r.tier is Tier.FEASIBLE and codes(r) == [INPUTS]


# --- Rounding ----------------------------------------------------------------------------------
# PPV 90/110 = 81.818%, printed 81.8182%, truncates to 81.8181%. Alone and undeclared it is not
# tested, so it cannot move the tier; declared from the sample it is tier 2.
def test_truncated_value():
    assert study(ppv="81.8181%", **OWN).tier is Tier.UNUSUAL_ROUNDING
    r = study(ppv="81.8181%")
    assert r.tier is Tier.FEASIBLE and codes(r) == [INPUTS]
    assert "truncated instead of rounded" in text(r, INPUTS)


# Truncated at 10%: PPV .09/.27 = 33.3333...%; se, sp and P to 4 decimals leave it within
# 33.333 +- .0004, so 33.332% is out and "33.33%" fits. NPV .72/.73 = 98.63014%, truncated 98.630%.
def test_tier_2_for_a_pair():
    exact = dict(sensitivity="90.0000%", specificity="80.0000%")
    assert study(**exact, ppv="33.3333%", npv="98.6301%").tier is Tier.FEASIBLE
    # Product of odds: with PPV 2/3 = 66.66667% (P = .3077) printed truncated, 66.6666%, and
    # NPV = 18/19 = 94.73684%, printed 94.7368%. 66.6666% is at most 66.66665%, odds 1.9999985; NPV at
    # most 94.73685%, odds 18.000033; product at most 36.00004; the odds ratio is at least
    # .8999995/.1000005 x .7999995/.2000005 = 35.99971. So it fits conventionally.
    assert study(**exact, ppv="66.6666%", npv="94.7368%").tier is Tier.FEASIBLE
    # Printed 66.66% truncated, odds at most 66.665/33.335 = 1.99985; with NPV to 5 decimals the product is
    # at most 35.9973 rounded, 36.0000 truncated.
    r = study(**exact, ppv="66.66%", npv="94.73684%")
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert "truncated instead of rounded" in r.explanation


# --- Edge cases -------------------------------------------------------------------------------
# Specificity 100%: FP = 0, so PPV = 100% at any prevalence; 40% fits only because "100%" stands for 99.5%
# and more. Sensitivity 0%: PPV 0%.
@pytest.mark.parametrize("printed", [
    dict(specificity="100%", ppv="100%", npv="90.9%"),  # 100 / 110
    dict(specificity="100%", ppv="100%", npv="98.9%"),  # at 10%: .9 / (.9 + .01)
    dict(sensitivity="100%", npv="100%", ppv="83.3%"),  # 100 / 120
    dict(sensitivity="100%", npv="100%", ppv="35.7%"),  # at 10%: .1 / (.1 + .18)
    dict(sensitivity="0%", ppv="0%", npv="44.4%"),  # 80 / 180
    dict(sensitivity="0%", ppv="0%", npv="87.8%"),  # at 10%: .72 / (.72 + .1)
    dict(specificity="0%", npv="0%", ppv="47.4%"),  # 90 / 190
    dict(specificity="0%", npv="0%", ppv="9.1%"),  # at 10%: .09 / (.09 + .9)
    dict(sensitivity="100%", specificity="100%", ppv="100%", npv="100%"),
])
def test_ends_of_the_scale_are_not_flagged(printed):
    assert study(**printed).tier is Tier.FEASIBLE


def test_a_pair_at_the_ends_can_still_fail():
    # Odds ratio at least .995/.005 x .795/.205 = 772; odds(50%) x odds(50%) = 1.
    assert study("100%", ppv="50.0%", npv="50.0%").tier is Tier.INFEASIBLE
    # PPV and NPV of 100% need an odds ratio of at least 199 x 199.
    assert study(ppv="100%", npv="100%").tier is Tier.INFEASIBLE
    assert study(ppv="0%", npv="0%").tier is Tier.INFEASIBLE


# No prevalence gives a PPV of 105%, or 81.8 read as a proportion.
@pytest.mark.parametrize("ppv", ["105%", "81.8", "-3%"])
def test_a_value_outside_0_to_1_is_flagged(ppv):
    r = study(ppv=ppv)
    assert r.tier is Tier.INFEASIBLE and "ppv" in r.inputs_tested


# Without the specificity the false positives are unknown, so PPV and NPV fit some prevalence.
def test_sensitivity_or_specificity_not_printed():
    for printed in (dict(ppv="33.3%", npv="98.6%"), dict(ppv="71.8%", npv="88.9%"), dict(ppv="33.3%")):
        r = study(specificity=None, **printed)
        assert r.tier is Tier.FEASIBLE and r.inputs_tested == ("sensitivity",)
    # At a stated 10% there are bounds, so one value can fail. NPV is highest with specificity 100%:
    # .905 / (.905 + .105 x .095) = 98.9%. PPV is lowest with specificity 0%: .895 x .095 / (.085 + .905) = 8.6%.
    # Without a sensitivity PPV is highest at 100%: .105 / (.105 + .205 x .895) = 36.4% (37.6% with .195).
    assert study(specificity=None, npv="99.5%", **AT_10).tier is Tier.INFEASIBLE
    assert study(specificity=None, npv="98.6%", **AT_10).tier is Tier.FEASIBLE
    assert study(specificity=None, ppv="45.0%", **AT_10).tier is Tier.FEASIBLE
    assert study(specificity=None, ppv="5.0%", **AT_10).tier is Tier.INFEASIBLE
    assert study(sensitivity=None, ppv="45.0%", **AT_10).tier is Tier.INFEASIBLE


# Nothing else to test: the group sizes and a PPV alone (ADR 0012).
def test_ppv_alone_is_not_checkable():
    r = study(None, None, ppv="33.3%")
    assert r.tier is Tier.NOT_CHECKABLE and r.inputs_tested == ()
    # 1 and 1 participant: PPV is 0%, 50% or 100%. Not a flag, but noted.
    r = study(None, None, 1, 1, ppv="33.3%")
    assert r.tier is Tier.NOT_CHECKABLE and codes(r) == [OTHER]


# Printed cells give sensitivity and specificity where these are not printed. The authors may have used them
# rounded, at worst to whole percents, so they stand for that interval: the numbers are those above.
def test_cells_in_place_of_sensitivity_and_specificity():
    cells = dict(tp=90, fp=20, fn=10, tn=80)
    assert study(None, None, ppv="33.3%", npv="98.6%", **cells).tier is Tier.FEASIBLE
    r = study(None, None, ppv="71.8%", npv="88.9%", **cells)
    assert r.tier is Tier.INFEASIBLE
    assert r.inputs_tested == ("tp", "fp", "fn", "tn", "ppv", "npv")
    assert study(None, None, ppv="71.8%", **cells, **OWN).tier is Tier.INFEASIBLE


# With only n_total every split is tried: 200 in all, PPV 33.3% is the table's own with 20 and 180:
# 18 / (18 + 36). No note then.
def test_unknown_split():
    r = study(n_pos=None, n_neg=None, n_total=200, ppv="33.3%")
    assert (r.tier, r.notes) == (Tier.FEASIBLE, ())
    r = study(n_pos=None, n_neg=None, n_total=200, prevalence="50%", ppv="33.3%")
    assert r.tier is Tier.FEASIBLE and codes(r) == [OTHER]


# TP 45 at a sensitivity of 90% needs n_pos = 50 (45/49 = 91.8%, 45/51 = 88.2%), so the sample's prevalence is
# 25% although only the total is entered. The PPV there is 45/(45 + 75) = 37.5%; 94.2% needs far more.
def test_the_samples_prevalence_comes_from_the_splits_that_fit():
    r = study("90%", "50%", None, None, n_total=200, tp=45, ppv="94.2%")
    assert r.tier is Tier.FEASIBLE and codes(r) == [OTHER]
    assert "the prevalence is 25%" in text(r, OTHER)


# --- Balanced accuracy ------------------------------------------------------------------------
# 60 with, 140 without: TP 54, TN 112. Accuracy = 166/200 = 83%; (90 + 80)/2 = 85%. As a count 85% needs
# TP + TN = 169 to 171, but 90% allows only TP 54 and 80% only TN 112.
def test_balanced_accuracy():
    r = study(n_pos=60, n_neg=140, accuracy="83%")
    assert (r.tier, r.notes) == (Tier.FEASIBLE, ())
    r = study(n_pos=60, n_neg=140, accuracy="85%")
    assert r.tier is Tier.FEASIBLE and codes(r) == [BALANCED]
    assert r.witnesses == [Table(54, 28, 6, 112)]
    assert study(n_pos=60, n_neg=140, accuracy="87%").tier is Tier.INFEASIBLE


# Together with a PPV at another prevalence both notes are attached; with a flag on the pair, too.
def test_balanced_accuracy_beside_ppv():
    r = study(n_pos=60, n_neg=140, accuracy="85%", ppv="33.3%")
    assert r.tier is Tier.FEASIBLE and codes(r) == [OTHER, BALANCED]
    r = study(n_pos=60, n_neg=140, accuracy="85%", ppv="71.8%", npv="88.9%")
    assert r.tier is Tier.INFEASIBLE and codes(r) == [BALANCED]


# Specificity not printed: the counts decide. 3 with, 4 without; sensitivity 66.7% (2 of 3). Balanced accuracy is
# (2/3 + k/4)/2 = 33.3, 45.8, 58.3, 70.8 or 83.3%; accuracy is (2 + k)/7 = 28.6, 42.9, 57.1, 71.4 or 85.7%.
def test_balanced_accuracy_from_counts():
    def r(accuracy):
        return study("66.7%", None, 3, 4, accuracy=accuracy)
    assert codes(r("70.8%")) == [BALANCED] and codes(r("71.4%")) == []
    assert r("60.0%").tier is Tier.INFEASIBLE


# Only the total: 87% of 50 is 43.5, no count. But over all group sizes some balanced accuracy is 87%
# (20 and 30: (17/20 + 27/30)/2 = 87.5%, (16/20 + 28/30)/2 = 86.7%, printed 87%), so the accuracy
# itself was not really tested (ADR 0012).
def test_accuracy_alone_with_only_the_total_is_not_checkable():
    r = study(None, None, None, None, n_total=50, accuracy="87%")
    assert r.tier is Tier.NOT_CHECKABLE and r.inputs_tested == () and codes(r) == [BALANCED]
    r = study(None, None, None, None, n_total=50, accuracy="86%")  # 43 of 50
    assert r.tier is Tier.FEASIBLE and r.inputs_tested == ("accuracy",)


# --- Checks that narrow their tables by these values --------------------------------------------
# The PPV is at a prevalence of 10%, .08 / (.08 + .18) = 30.8%, where the study's own is 80 of 100.
CI_80_OF_100 = dict(
    metric="sensitivity", lower=R("72.2%"), upper=R("87.8%"),  # Wald: .8 +- 1.96 sqrt(.16/100) = .0784
    n_pos=100, n_neg=100, sensitivity=R("80%"), specificity=R("80%"),
    method="wald", level_95=True, one_result_per_patient=True,
)


def test_ci_is_not_narrowed_by_an_undeclared_ppv():
    r = check_sens_spec_ci(**CI_80_OF_100, ppv=R("30.8%"))
    assert r.tier is Tier.FEASIBLE and "ppv" not in r.inputs_tested
    r = check_sens_spec_ci(**CI_80_OF_100, ppv=R("30.8%"), ppv_npv_from_sample=True)
    assert r.tier is Tier.NOT_CHECKABLE and "two-by-two" in r.explanation
    r = check_sens_spec_ci(**CI_80_OF_100, ppv=R("80%"), ppv_npv_from_sample=True)
    assert r.tier is Tier.FEASIBLE and "ppv" in r.inputs_tested


# 60 and 140, sensitivity 80% (48), specificity 90% (126): accuracy 174/200 = 87%, balanced 85%.
# Wald for 48/60: .8 +- 1.96 sqrt(.16/60) = .1012: 69.9% to 90.1%.
def test_ci_is_not_narrowed_by_a_balanced_accuracy():
    r = check_sens_spec_ci(
        metric="sensitivity", lower=R("69.9%"), upper=R("90.1%"), n_pos=60, n_neg=140,
        sensitivity=R("80%"), specificity=R("90%"), accuracy=R("85%"),
        method="wald", level_95=True, one_result_per_patient=True,
    )
    assert r.tier is Tier.FEASIBLE and "accuracy" not in r.inputs_tested


# Rows TP 90 / TN 80 and TP 80 / TN 90 of 100 each. PPV at 10%: 33.3% and .08/(.08 + .09) = 47.1%.
def test_cutoff_rows_are_not_narrowed_by_an_undeclared_ppv():
    def rows(**extra):
        return [CutoffRow("1", {"sensitivity": R("90%"), "specificity": R("80%"), "ppv": R("33.3%")} | extra),
                CutoffRow("2", {"sensitivity": R("80%"), "specificity": R("90%"), "ppv": R("47.1%")})]
    assert check_cutoff_table(n_pos=100, n_neg=100, rows=rows()).tier is Tier.FEASIBLE
    r = check_cutoff_table(n_pos=100, n_neg=100, rows=rows(), ppv_npv_from_sample=True)
    assert r.tier is Tier.INFEASIBLE and "own sample" in r.explanation
    # Balanced accuracy 85%, where 60 and 140 participants give (54 + 112)/200 = 83%.
    assert check_cutoff_table(n_pos=60, n_neg=140, rows=rows(accuracy=R("85%"))).tier is Tier.FEASIBLE


def test_cutoff_rows_with_only_an_undeclared_ppv_are_not_checkable():
    rows = [CutoffRow("1", {"ppv": R("33.3%")}), CutoffRow("2", {"ppv": R("47.1%")})]
    r = check_cutoff_table(n_pos=100, n_neg=100, rows=rows)
    assert r.tier is Tier.NOT_CHECKABLE and r.inputs_tested == ()


# A row left with nothing cannot break the order, so it is left out of the search (4 million tables here).
def test_a_row_with_nothing_used_is_left_out():
    rows = [CutoffRow("1", {"sensitivity": R("90.00%"), "specificity": R("80.00%")}),
            CutoffRow("2", {"ppv": R("70.0%"), "npv": R("70.0%")}),
            CutoffRow("3", {"sensitivity": R("95.00%"), "specificity": R("85.00%")})]
    start = time.perf_counter()
    r = check_cutoff_table(n_pos=2000, n_neg=2000, rows=rows)
    assert time.perf_counter() - start < 2
    assert r.tier is Tier.INFEASIBLE
    assert r.conflicts == ("rows 1 (1) and 3 (3): TP 1800 at row 1 but 1900 at row 3; TP cannot rise",)
    assert "row 2 (2)" in r.explanation.lower()
    r = check_cutoff_table(n_pos=2000, n_neg=2000, rows=rows[:2])
    assert r.tier is Tier.FEASIBLE and r.witnesses == ("1: TP=1800 TN=1600",)


# A flag that rests on the PPV being from the sample says so. Sensitivity 80% of 50 allows only TP 40, so the
# printed CI (that of 41/50) fails either way; the declaration is named only when a PPV was used.
def test_ci_flag_names_the_ppv_declaration():
    inputs = dict(metric="sensitivity", lower=R("71.4%"), upper=R("92.6%"), n_pos=50, n_neg=50, sensitivity=R("80%"),
                  specificity=R("80%"), ppv=R("80%"), method="wald", level_95=True, one_result_per_patient=True)
    r = check_sens_spec_ci(**inputs, ppv_npv_from_sample=True)
    assert r.tier is Tier.INFEASIBLE
    assert "own sample" in r.explanation and "ppv_npv_from_sample" in r.inputs_tested
    r = check_sens_spec_ci(**inputs)
    assert r.tier is Tier.INFEASIBLE
    assert "own sample" not in r.explanation and "ppv_npv_from_sample" not in r.inputs_tested


# --- Averaged over readers or folds (#83) -------------------------------------------------------
# The issue's example: 50 with the condition; reader 1 finds 45, reader 2 finds 44. The mean
# sensitivity, 89 of 100 = 89%, is no count out of 50 (88% or 90%). Specificity 90% is 36 of 40.
def readers(**kwargs):
    return study("89%", "90%", 50, 40, **kwargs)


def test_averaged_sensitivity_is_not_tested():
    assert readers().tier is Tier.INFEASIBLE
    assert readers(sensitivity_averaging="pooled").tier is Tier.INFEASIBLE
    r = readers(sensitivity_averaging="averaged")
    assert r.tier is Tier.FEASIBLE
    assert r.inputs_tested == ("specificity",) and codes(r) == [AVERAGED]
    r = readers(sensitivity_averaging="averaged", specificity_averaging="averaged")
    assert r.tier is Tier.NOT_CHECKABLE and r.inputs_tested == () and codes(r) == [AVERAGED]


def test_unclear_is_never_flagged_and_has_its_own_note():
    r = readers(sensitivity_averaging="unclear")
    assert r.tier is Tier.FEASIBLE and codes(r) == [UNCLEAR]
    r = readers(sensitivity_averaging="averaged", specificity_averaging="unclear")
    assert r.tier is Tier.NOT_CHECKABLE and codes(r) == [AVERAGED, UNCLEAR]


# The other value is tested as before: 91% of 40 is no count.
def test_the_other_metric_is_still_tested():
    r = study("89%", "91%", 50, 40, sensitivity_averaging="averaged")
    assert r.tier is Tier.INFEASIBLE and codes(r) == [AVERAGED]


# Readers 45/50 with 36/40 and 44/50 with 36/40: accuracy 81/90 = 90.0% and 80/90 = 88.9%, mean
# 89.4%, no count out of 90 (80/90 = 88.9, 81/90 = 90.0). PPV 45/49 and 44/48: mean 91.75%.
# So everything computed from the averaged value is left out too; the prevalence is not.
def test_values_that_rest_on_the_average_are_left_out():
    r = readers(sensitivity_averaging="averaged", accuracy="89.4%", ppv="91.8%", prevalence="55.6%", **OWN)
    assert r.tier is Tier.FEASIBLE
    assert r.inputs_tested == ("specificity", "prevalence")
    assert "accuracy" in text(r, AVERAGED)
    r = readers(sensitivity_averaging="averaged", specificity_averaging="averaged", prevalence="50%")
    assert r.tier is Tier.INFEASIBLE  # 50 of 90 is 55.6%


# Cells summed over the two readers: TP 89, FN 11, for 50 participants with the condition.
def test_cells_of_the_averaged_group_are_left_out():
    summed = dict(tp=89, fn=11)
    r = readers(sensitivity_averaging="averaged", **summed)
    assert r.tier is Tier.FEASIBLE and r.inputs_tested == ("specificity",)
    # They cannot give n_pos either: 100 of 140 is not the prevalence.
    r = study("89%", "90%", None, 40, sensitivity_averaging="averaged", prevalence="55.6%", **summed)
    assert r.tier is Tier.FEASIBLE and r.inputs_tested == ("specificity",)


# With no size entered the cells left are tested against nothing, as without the sensitivity.
def test_no_size_entered_beside_left_out_cells():
    r = check_two_by_two(tp=89, fn=11, fp=4, tn=36, sensitivity=R("89%"), sensitivity_averaging="averaged")
    assert r.tier is Tier.NOT_CHECKABLE and codes(r) == [AVERAGED]


def test_averaging_takes_fixed_words():
    with pytest.raises(InputError, match="sensitivity_averaging"):
        readers(sensitivity_averaging="mean")


# --- Property: honest values are never flagged ---------------------------------------------------

def pct(x, d):
    return R(round_fraction(100 * x, d) + "%")


def rounded(x, d):
    return F(round_fraction(100 * x, d)) / 100


def bayes(se, sp, p):
    ppv = se * p, se * p + (1 - sp) * (1 - p)
    npv = sp * (1 - p), sp * (1 - p) + (1 - se) * p
    return {k: F(a, b) for k, (a, b) in (("ppv", ppv), ("npv", npv)) if b}


def honest(rng):
    """An invented study with PPV and NPV at any prevalence, and what it prints."""
    n_pos, n_neg = rng.randint(2, 200), rng.randint(2, 200)
    tp = rng.choice([0, n_pos, rng.randint(0, n_pos), rng.randint(0, n_pos), rng.randint(0, n_pos)])
    tn = rng.choice([0, n_neg, rng.randint(0, n_neg), rng.randint(0, n_neg), rng.randint(0, n_neg)])
    se, sp, d = F(tp, n_pos), F(tn, n_neg), rng.choice([0, 1, 2])
    p = rng.choice([F(rng.randint(1, 999), 1000), F(n_pos, n_pos + n_neg)])
    shown_p = rng.choice([1, 2])
    use = (rounded(se, d), rounded(sp, d), rounded(p, shown_p)) if rng.random() < .5 else (se, sp, p)
    values = {k: pct(v, d) for k, v in bayes(*use).items() if rng.random() < .8}
    if rng.random() < .3:
        by_count = F(tp + tn, n_pos + n_neg)
        values["accuracy"] = pct(rng.choice([by_count, (use[0] + use[1]) / 2]), d)
    printed = dict(sensitivity=pct(se, d), specificity=pct(sp, d))
    truth = dict(tp=tp, fn=n_pos - tp, fp=n_neg - tn, tn=tn)
    if rng.random() < .3:
        values |= {k: v for k, v in truth.items() if rng.random() < .7}
    if rng.random() < .3:
        del printed[rng.choice(list(printed))]
    sizes = dict(n_pos=n_pos, n_neg=n_neg) if rng.random() < .8 else dict(n_total=n_pos + n_neg)
    return printed | values | sizes, pct(p, shown_p)


def test_property_any_prevalence_is_never_flagged():
    rng = random.Random(77)
    for _ in range(3000):
        printed, p = honest(rng)
        assert check_two_by_two(**printed).tier in (Tier.FEASIBLE, Tier.NOT_CHECKABLE), printed
        r = check_two_by_two(**printed, ppv_npv_prevalence=p)
        assert r.tier in (Tier.FEASIBLE, Tier.NOT_CHECKABLE), (printed, p)
        assert not {OTHER, INPUTS, SWAP} & set(codes(r)), (printed, p)


def test_property_narrowed_checks_never_flag():
    rng = random.Random(7711)
    for _ in range(300):
        n_pos, n_neg, d, p = rng.randint(5, 80), rng.randint(5, 80), rng.choice([0, 1]), F(rng.randint(1, 99), 100)
        tps = sorted((rng.randint(1, n_pos) for _ in range(3)), reverse=True)
        tns = sorted(rng.randint(1, n_neg) for _ in range(3))
        rows = []
        for i, (tp, tn) in enumerate(zip(tps, tns)):
            se, sp = F(tp, n_pos), F(tn, n_neg)
            used = (rounded(se, d), rounded(sp, d)) if rng.random() < .5 else (se, sp)
            rows.append(CutoffRow(str(i), dict(
                sensitivity=pct(se, d), specificity=pct(sp, d), accuracy=pct(sum(used) / 2, d),
                **{k: pct(v, d) for k, v in bayes(*used, p).items()},
            )))
        assert check_cutoff_table(n_pos=n_pos, n_neg=n_neg, rows=rows).tier is Tier.FEASIBLE, rows
        half = 1.959964 * (float(se * (1 - se)) / n_pos) ** .5
        r = check_sens_spec_ci(
            metric="sensitivity", lower=pct(F(float(se) - half), 1), upper=pct(F(float(se) + half), 1),
            n_pos=n_pos, n_neg=n_neg, **rows[-1].metrics, method="wald", level_95=True, one_result_per_patient=True)
        assert r.tier is Tier.FEASIBLE, rows[-1]


# Means over 2 to 4 readers of the same participants, or over 5 folds, of every value.
def test_property_averages_are_never_flagged_when_declared():
    rng = random.Random(83)
    flagged_undeclared = 0
    for _ in range(600):
        parts, d = rng.randint(2, 5), rng.choice([0, 1, 2])
        n_pos, n_neg = rng.randint(30, 200), rng.randint(30, 200)
        folds = rng.random() < .5
        tables = []
        for i in range(parts):
            p, q = (n_pos // parts + (i < n_pos % parts), n_neg // parts + (i < n_neg % parts)) if folds else (n_pos, n_neg)
            tp, tn = rng.randint(1, p), rng.randint(1, q)
            tables.append(Table(tp=tp, fp=q - tn, fn=p - tp, tn=tn))
        printed = {k: pct(sum(METRICS[k](t) for t in tables) / parts, d)
                   for k in ("sensitivity", "specificity", "ppv", "npv", "accuracy")}
        printed |= dict(prevalence=pct(F(n_pos, n_pos + n_neg), d), n_pos=n_pos, n_neg=n_neg)
        if rng.random() < .3:
            printed |= {c: sum(getattr(t, c) for t in tables) for c in ("tp", "fp", "fn", "tn")}
        flagged_undeclared += check_two_by_two(**printed).tier is Tier.INFEASIBLE
        how = [rng.choice(["averaged", "unclear"]) for _ in range(2)]
        r = check_two_by_two(**printed, sensitivity_averaging=how[0], specificity_averaging=how[1])
        assert r.tier is Tier.FEASIBLE and r.inputs_tested == ("prevalence",), printed
        assert set(codes(r)) == {{"averaged": AVERAGED, "unclear": UNCLEAR}[h] for h in how}
    assert flagged_undeclared > 300  # what the declaration is for


# --- What is still caught -------------------------------------------------------------------------
# 300 invented studies of 30 to 200 per group, values from the study's own table, the PPV then moved by 1 to
# 10 points. Floors only; the exact counts are in docs/check-catalogue.md.
@pytest.mark.parametrize(("decimals", "own", "pair", "stated"), [(1, 295, 285, 260), (0, 260, 180, 205)])
def test_most_planted_errors_are_still_caught(decimals, own, pair, stated):
    caught = planted(decimals)
    assert caught["own"] >= own and caught["pair"] >= pair and caught["stated"] >= stated, caught


def planted(decimals, prevalence=None):
    """How many of 300 altered PPVs are flagged when declared from the sample, undeclared beside the
    NPV, and at a stated prevalence. `prevalence`: Bayes' rule at a random one, not the sample's."""
    rng, done = random.Random(770), 0
    caught = dict(own=0, pair=0, stated=0)
    while done < 300:
        n_pos, n_neg = rng.randint(30, 200), rng.randint(30, 200)
        tp, tn = round(n_pos * rng.uniform(.6, .98)), round(n_neg * rng.uniform(.6, .98))
        se, sp = F(tp, n_pos), F(tn, n_neg)
        p = F(rng.randint(5, 40), 100) if prevalence else F(n_pos, n_pos + n_neg)
        values = bayes(se, sp, p)
        wrong = values["ppv"] + rng.choice([-1, 1]) * F(rng.randint(10, 100), 1000)
        if not 0 < wrong < 1:
            continue
        done += 1
        printed = dict(n_pos=n_pos, n_neg=n_neg, sensitivity=pct(se, decimals), specificity=pct(sp, decimals),
                       ppv=pct(wrong, decimals), npv=pct(values["npv"], decimals))
        for how, declared in (("own", OWN), ("pair", {}), ("stated", dict(ppv_npv_prevalence=pct(p, decimals)))):
            caught[how] += check_two_by_two(**printed, **declared).tier is Tier.INFEASIBLE
    return caught
