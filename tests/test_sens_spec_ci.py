"""Tests for CI recomputation for sensitivity and specificity (catalogue A1).

A DTA addition, not in the book: it builds on Heathers (2025) §4.4.3,
"Reconstructing contingency tables". A sensitivity is TP / n_pos and a
specificity TN / n_neg, so once the 2x2 check has found the tables that
fit the reported metrics, the 95% CI each table implies can be computed
and compared with the printed one. The book has no CI example, so every
example below is worked by hand.

For x out of n, p = x / n, z = 1.959964 (z^2 = 3.841459), the four methods:

    Wald:            p ± z sqrt(p(1 - p) / n), limited to [0, 1]
    Wilson:          (p + z^2/2n ± z sqrt(p(1 - p)/n + z^2/4n^2)) / (1 + z^2/n)
    Wilson with continuity correction (R's prop.test): Wilson with p replaced by
                     p - 1/2n for the lower limit (0 if that is <= 0) and
                     p + 1/2n for the upper (1 if that is >= 1)
    Clopper-Pearson: the Beta(α/2; x, n - x + 1) and Beta(1 - α/2; x + 1,
                     n - x) quantiles, α = .05; 0 if x = 0, 1 if x = n

At x = n the Wilson and Clopper-Pearson lower limits have closed forms:
Wilson 1 / (1 + z^2/n), Clopper-Pearson (α/2)^(1/n). Those examples use
x = n so the arithmetic can be checked by hand.

The CI is flagged only if no method gives both printed limits, under
their rounding, from any table that fits the reported metrics.
"""

from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP
import math

import numpy as np
import pytest
from scipy import stats

from dtacheck.checks.sens_spec_ci import check_sens_spec_ci
from dtacheck.errors import InputError
from dtacheck.reported import Reported
from dtacheck.result import Tier
from rounding import round_float

WALD = "Wald"
WILSON = "Wilson"
WILSON_CC = "Wilson with continuity correction"
CLOPPER_PEARSON = "Clopper-Pearson"


def ci(metric, lower, upper, **inputs):
    reported = {k: Reported(v) if isinstance(v, str) else v for k, v in inputs.items()}
    return check_sens_spec_ci(
        metric=metric,
        lower=None if lower is None else Reported(lower),
        upper=None if upper is None else Reported(upper),
        **reported,
    )


# --- One example per method, where only that method matches -----------------
# Sensitivity 80% with n_pos = 50: x / 50 in [.795, .805] only for x = 40.
# Wald: SE = sqrt(.8 × .2 / 50) = sqrt(.0032) = .056569; z SE = .110873,
#   so .689127 to .910873, printed 68.9% to 91.1%.
# Wilson: z^2/n = .076829, centre (.8 + .038415) / 1.076829 = .778596,
#   half-width 1.959964 × sqrt(.0032 + .000384) / 1.076829 = .108967:
#   .669629 to .887563 (67.0, not 68.9).
# Wilson, continuity-corrected: lower from p = .79: .658562 (65.9).
# Clopper-Pearson: lower .662819 (66.3; R: binom.test(40, 50)).
def test_wald_only():
    r = ci("sensitivity", "68.9%", "91.1%", n_pos=50, n_neg=40, sensitivity="80%")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (f"{WALD}, 40/50",)
    assert r.counts == ("40/50",)
    assert [m.method for m in r.methods_tried] == [
        f"{WALD}, 40/50", f"{WILSON}, 40/50", f"{WILSON_CC}, 40/50", f"{CLOPPER_PEARSON}, 40/50",
    ]
    assert r.reported == "68.9% to 91.1%"
    assert r.metric == "sensitivity"
    assert r.inputs_tested == ("sensitivity", "lower", "upper")
    assert r.recomputed == "lower: 0.6585 to 0.6892; upper: 0.8875 to 0.9109"
    assert r.experimental is True


# Sensitivity 100% with n_pos = 20: x / 20 in [.995, 1.005] only for x = 20.
# Every method's upper limit is 1 (100%). The lower limits:
#   Wald: p = 1, SE = 0, so 1 (100%).
#   Wilson: 1 / (1 + 3.841459 / 20) = 1 / 1.192073 = .838875 (83.9%).
#   Wilson, continuity-corrected: p - 1/2n = .975; z^2/2n = .096036;
#     sqrt(.975 × .025 / 20 + .096036 / 40) = sqrt(.001219 + .002401)
#     = .060164, × z = .117919; (.975 + .096036 - .117919) / 1.192073
#     = .799545 (80.0%).
#   Clopper-Pearson: .025^(1/20) = exp(-3.688879 / 20) = .831566 (83.2%).
@pytest.mark.parametrize("lower, method", [
    ("83.9%", WILSON),
    ("80.0%", WILSON_CC),
    ("83.2%", CLOPPER_PEARSON),
    ("100%", WALD),
])
def test_only_one_method_matches_at_x_equal_n(lower, method):
    r = ci("sensitivity", lower, "100%", n_pos=20, n_neg=20, sensitivity="100%")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (f"{method}, 20/20",)


# The same 40/50 as above, for specificity: TN / n_neg.
def test_specificity_uses_n_neg():
    r = ci("specificity", "68.9%", "91.1%", n_pos=20, n_neg=50, specificity="80%")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (f"{WALD}, 40/50",)
    assert r.metric == "specificity"


# --- Infeasible ---------------------------------------------------------------
# 80% of 50 is only 40/50, whose CIs have lower limits .6891, .6696, .6586,
# .6628 and upper .9109, .8876, .8950, .8997 (above). 60.0% to 95.0% is
# none of them, rounded or truncated.
def test_no_method_matches_is_infeasible():
    r = ci("sensitivity", "60.0%", "95.0%", n_pos=50, n_neg=40, sensitivity="80%")
    assert r.tier is Tier.INFEASIBLE
    assert r.matched == ()
    assert len(r.methods_tried) == 4
    assert "Agresti-Coull" in r.explanation  # names what was not tried


# A CI that fits a different count than the reported sensitivity's is still
# flagged: 68.9% to 91.1% is Wald for 40/50, but 90% of 50 is 45/50.
def test_ci_of_another_count_is_infeasible():
    r = ci("sensitivity", "68.9%", "91.1%", n_pos=50, n_neg=40, sensitivity="90%")
    assert r.tier is Tier.INFEASIBLE
    assert r.counts == ("45/50",)


# Only counts whose whole table fits are tried. Sensitivity ".8" of 50
# claims [.75, .85]: x = 38 to 42 (and, truncated, [.8, .9): 43 and 44). Wald for 41/50: p = .82, SE =
# sqrt(.82 × .18 / 50) = .054332, z SE = .106490: .713510 to .926490,
# printed 71.4% to 92.6% (no other count and method gives it).
# Alone, that fits. With specificity 90% of 40 (TN = 36) and accuracy 84.4%
# ((TP + 36) / 90 in [.8435, .8445] only for TP = 40: 76/90 = .844444;
# 77/90 = .855556), the table with TP = 41 does not fit, so the CI is flagged.
def test_counts_whose_table_does_not_fit_are_not_tried():
    alone = ci("sensitivity", "71.4%", "92.6%", n_pos=50, n_neg=40, sensitivity=".8")
    assert alone.tier is Tier.FEASIBLE
    assert alone.matched == (f"{WALD}, 41/50",)
    assert alone.counts == tuple(f"{x}/50" for x in range(38, 45))
    r = ci(
        "sensitivity", "71.4%", "92.6%", n_pos=50, n_neg=40,
        sensitivity=".8", specificity="90%", accuracy="84.4%",
    )
    assert r.tier is Tier.INFEASIBLE
    assert r.counts == ("40/50",)
    assert r.inputs_tested == ("sensitivity", "specificity", "accuracy", "lower", "upper")


# A search over n lists only the counts whose CI some method gives (every
# split of n_total would otherwise be listed): 60.0% to 95.0% is none.
def test_unknown_split_with_no_matching_ci_is_infeasible():
    r = ci("sensitivity", "60.0%", "95.0%", n_total=90, sensitivity="80%")
    assert r.tier is Tier.INFEASIBLE
    assert r.counts == ()
    assert "split" in r.explanation


# --- Unusual rounding -----------------------------------------------------------
# Wald's upper limit for 40/50 is .910873: it rounds to 91.1% but truncates
# to 91.0%. 91.0% claims [.9095, .9105] rounded, [.9095, .911) truncated.
def test_ci_limit_fits_only_truncated():
    r = ci("sensitivity", "68.9%", "91.0%", n_pos=50, n_neg=40, sensitivity="80%")
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert r.matched == (f"{WALD}, 40/50",)


# The CI fits, but the table only if a metric was truncated: specificity 96%
# of 30 is 29/30 = .966667, outside [.955, .965] but inside [.96, .97).
def test_table_fits_only_truncated():
    r = ci("sensitivity", "68.9%", "91.1%", n_pos=50, n_neg=30, sensitivity="80%", specificity="96%")
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert r.matched == (f"{WALD}, 40/50",)


# --- Group sizes from n_total -----------------------------------------------------
# With only n_total = 90, every split is tried; 40 of n_pos = 50 is among them.
def test_unknown_split_tries_every_n_pos():
    r = ci("sensitivity", "68.9%", "91.1%", n_total=90, sensitivity="80%")
    assert r.tier is Tier.FEASIBLE
    assert f"{WALD}, 40/50" in r.matched
    assert "40/50" in r.counts
    assert r.notes == ()  # 68.9% to 91.1% fits n_pos = 50 only


# A coarse CI fits several group sizes, so a pass says little: the result
# stays FEASIBLE and carries a note naming them. 80% of n_pos claims
# [.795, .805]; 69% to 91% claims [.685, .695] and [.905, .915]. Wald
# (p ± 1.959964 sqrt(p(1 - p) / n)) for the counts that fit 80%:
#   37/46 = .80435: .68971 to .91899 (92%: no; truncated, 91%)
#   39/49 = .79592: .68307 to .90876 (68%: no)
#   40/50 = .8:     .68913 to .91087 (69%, 91%: yes)
#   41/51 = .80392: .69496 to .91289 (69%, 91%: yes)
#   42/52 = .80769: .70057 to .91481 (70%: no)
#   44/55 = .8:     .69429 to .90571 (69%, 91%: yes)
#   45/56 = .80357: .69952 to .90763 (70%: no; truncated, 69%)
# so Wald fits n_pos = 50, 51 and 55 rounded, and 46 and 56 only if
# truncated. A FEASIBLE result's note names the n that fit rounded.
def test_ci_that_fits_several_n_carries_a_note():
    r = ci("sensitivity", "69%", "91%", n_total=110, sensitivity="80%")
    assert r.tier is Tier.FEASIBLE
    assert {f"{WALD}, 40/50", f"{WALD}, 41/51", f"{WALD}, 44/55"} <= set(r.matched)
    [note] = r.notes
    assert note.code == "fits-several-n"
    assert "n_pos = 50, 51, 55," in note.text


# With n_pos known there is one n, so no note.
def test_known_n_has_no_several_n_note():
    r = ci("sensitivity", "69%", "91%", n_pos=50, n_neg=60, sensitivity="80%")
    assert r.tier is Tier.FEASIBLE
    assert r.notes == ()


# --- Printed cells (issue #44) -----------------------------------------------------
# The same coarse CI with TP 40 and FN 10 printed: n_pos = 40 + 10 = 50, so
# only 40/50 is tried (Wald .68913 to .91087: 69%, 91%), and no note.
def test_printed_cells_fix_the_count():
    r = ci("sensitivity", "69%", "91%", n_total=110, tp=40, fn=10, sensitivity="80%")
    assert r.tier is Tier.FEASIBLE
    assert r.counts == ("40/50",)
    assert r.matched == (f"{WALD}, 40/50",)
    assert r.notes == ()
    assert r.inputs_tested == ("tp", "fn", "sensitivity", "lower", "upper")


# All four cells and no group sizes: TN 36 of FP 4 + TN 36 = 40, so the
# specificity CI is that of 36/40 = .9. Wald: SE = sqrt(.9 × .1 / 40) =
# .047434; z SE = .092969: .807031 to .992969, printed 80.7% to 99.3%.
def test_all_four_cells_without_group_sizes():
    r = ci("specificity", "80.7%", "99.3%", tp=43, fp=4, fn=7, tn=36, specificity="90%")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (f"{WALD}, 36/40",)


# The CI 68.9% to 91.1% is Wald for 40/50, but the cells print TP 45 of 50
# (sensitivity 90%): the CI is that of another count, so flagged, as in
# test_ci_of_another_count_is_infeasible.
def test_printed_cells_flag_a_ci_of_another_count():
    r = ci("sensitivity", "68.9%", "91.1%", tp=45, fp=4, fn=5, tn=36, sensitivity="90%")
    assert r.tier is Tier.INFEASIBLE
    assert r.counts == ("45/50",)


# Cells that disagree with the metric (TP 43 of 50 is 86%, not 80%) fit no
# table: the flag is the 2x2 check's, so the CI is NOT_CHECKABLE.
def test_cells_that_contradict_the_metric_make_the_ci_not_checkable():
    r = ci("sensitivity", "68.9%", "91.1%", n_pos=50, n_neg=40, tp=43, sensitivity="80%")
    assert r.tier is Tier.NOT_CHECKABLE
    assert "two-by-two" in r.explanation


# --- Not checkable ---------------------------------------------------------------
# Sensitivity 87% of 50 fits no table (43/50 = 86%, 44/50 = 88%; README
# example): the 2x2 check flags it, so the CI is not flagged again.
def test_infeasible_metrics_make_the_ci_not_checkable():
    r = ci("sensitivity", "75.0%", "95.0%", n_pos=50, n_neg=40, sensitivity="87%")
    assert r.tier is Tier.NOT_CHECKABLE
    assert "two-by-two" in r.explanation
    assert r.inputs_tested == ()


def test_missing_estimate_is_not_checkable():
    r = ci("sensitivity", "68.9%", "91.1%", n_pos=50, n_neg=40, specificity="80%")
    assert r.tier is Tier.NOT_CHECKABLE
    assert "sensitivity" in r.explanation


def test_missing_limit_is_not_checkable():
    r = ci("sensitivity", "68.9%", None, n_pos=50, n_neg=40, sensitivity="80%")
    assert r.tier is Tier.NOT_CHECKABLE
    assert "upper" in r.explanation


# --- Input errors ----------------------------------------------------------------
@pytest.mark.parametrize("metric, lower, upper", [
    ("ppv", "68.9%", "91.1%"),  # only sensitivity and specificity
    ("sensitivity", "91.1%", "68.9%"),  # limits the wrong way round
    ("sensitivity", "68.9", "91.1"),  # percentages without %: above 1
    ("sensitivity", "-4.6%", "91.1%"),  # an unclipped Wald limit: no method tried prints it
])
def test_input_errors(metric, lower, upper):
    with pytest.raises(InputError):
        ci(metric, lower, upper, n_pos=50, n_neg=40, sensitivity="80%")


def test_missing_group_sizes_is_an_input_error():
    with pytest.raises(InputError):
        ci("sensitivity", "68.9%", "91.1%", sensitivity="80%")


# =============================================================================
# Property: an honest CI, by any of the four methods, conventionally rounded,
# never flags. The CIs come from SciPy's binomtest (Wilson, Wilson with
# continuity correction, Clopper-Pearson as "exact"); Wald is its formula.
# =============================================================================
def _honest_ci(x: int, n: int, method: str) -> tuple[float, float]:
    if method == "wald":
        p = x / n
        half = stats.norm.ppf(.975) * math.sqrt(p * (1 - p) / n)
        return max(0.0, p - half), min(1.0, p + half)
    c = stats.binomtest(x, n).proportion_ci(method=method)
    return c.low, c.high


def test_property_honest_cis_never_flag():
    # Random tables, printed as percentages or proportions, with group sizes
    # known or only n_total, and sometimes a PPV that the pinned re-check
    # must also fit.
    rng = np.random.default_rng(20261216)
    for _ in range(400):
        n_pos, n_neg = int(rng.integers(1, 120)), int(rng.integers(1, 120))
        tp, tn = int(rng.integers(0, n_pos + 1)), int(rng.integers(0, n_neg + 1))
        metric = str(rng.choice(["sensitivity", "specificity"]))
        x, n = (tp, n_pos) if metric == "sensitivity" else (tn, n_neg)
        method = str(rng.choice(["wald", "wilson", "wilsoncc", "exact"]))
        mode = str(rng.choice([ROUND_HALF_UP, ROUND_HALF_EVEN]))
        as_percent = bool(rng.integers(2))
        decimals = int(rng.integers(0, 3)) + (0 if as_percent else 2)

        def printed(v: float) -> str:
            return round_float(100 * v, decimals, mode) + "%" if as_percent else round_float(v, decimals, mode)

        lo, hi = _honest_ci(x, n, method)
        inputs = {"sensitivity": printed(tp / n_pos), "specificity": printed(tn / n_neg)}
        if tp + (n_neg - tn) and rng.integers(2):
            inputs["ppv"] = printed(tp / (tp + n_neg - tn))
        truth = {"tp": tp, "fp": n_neg - tn, "fn": n_pos - tp, "tn": tn}
        if rng.integers(3) == 0:  # issue #44: some of the true cells printed as well
            inputs |= {k: v for k, v in truth.items() if rng.integers(2)}
        if rng.integers(4):
            inputs |= {"n_pos": n_pos, "n_neg": n_neg}
        else:
            inputs["n_total"] = n_pos + n_neg
        r = ci(metric, printed(lo), printed(hi), **inputs)
        assert r.tier is not Tier.INFEASIBLE, (metric, x, n, method, inputs, printed(lo), printed(hi))
        assert r.tier is not Tier.NOT_CHECKABLE, (metric, x, n, method, inputs)
