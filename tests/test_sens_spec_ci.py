"""Tests for CI recomputation for sensitivity and specificity (catalogue A1).

A DTA addition, not in the book: it builds on Heathers (2025) §4.4.3,
"Reconstructing contingency tables". A sensitivity is TP / n_pos and a
specificity TN / n_neg, so once the 2x2 check has found the tables that
fit the reported metrics, the 95% CI each table implies can be computed
and compared with the printed one. The book has no CI example, so every
example below is worked by hand.

An interval is tested only when three things are declared: the method the
paper names, that the level is 95%, and one result per patient (ADR 0016).
Otherwise the result is NOT_CHECKABLE, with a note on whether any method
computed here gives it.

For x out of n, p = x / n, z = 1.959964 (z^2 = 3.841459), t = the .975
quantile of t with n - 1 df (t(49) = 2.009575), α = .05:

    Wald:            p ± z sqrt(p(1 - p) / n); with continuity correction
                     another ± 1/2n; with t for z; with t for z and n - 1
                     for n (the mean of a 0/1 variable). As it comes, or
                     limited to [0, 1]
    Wilson:          (p + z^2/2n ± z sqrt(p(1 - p)/n + z^2/4n^2)) / (1 + z^2/n)
    Wilson with continuity correction (R's prop.test): Wilson with p replaced by
                     p - 1/2n for the lower limit (0 if that is <= 0) and
                     p + 1/2n for the upper (1 if that is >= 1)
    Clopper-Pearson: the lower limit solves P(X >= x) = α/2, the upper
                     P(X <= x) = α/2; 0 if x = 0, 1 if x = n
    Mid-p:           the same with half of P(X = x): P(X > x) + P(X = x)/2 = α/2
    Jeffreys:        the α/2 and 1 - α/2 quantiles of Beta(x + 1/2, n - x + 1/2);
                     or its 95% of highest density
    Likelihood ratio: the p0 with 2 (ln L(p) - ln L(p0)) = z^2
    Agresti-Coull:   Wald on x + z^2/2 out of n + z^2, or on x + 2 out of n + 4
    Logit:           expit(ln(x / (n - x)) ± z sqrt(n / (x(n - x))))
    Blaker:          the p0 whose acceptability exceeds α: the smaller of
                     P(X <= x) and P(X >= x), plus the largest opposite
                     tail that is no larger

At x = n many lower limits have closed forms (P(X >= n) = p^n), so many
examples use x = n; x = 0 is its mirror image.
"""

from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP
import math

import numpy as np
import pytest
from scipy import stats
from scipy.optimize import brentq

from dtacheck.checks.sens_spec_ci import check_sens_spec_ci
from dtacheck.errors import InputError
from dtacheck.registry import REGISTRY
from dtacheck.reported import Reported
from dtacheck.result import Tier
from rounding import round_float

WALD = "Wald"


FITS = "fits-computed-method"
FITS_NONE = "fits-no-computed-method"


def ci(metric, lower, upper, **inputs):
    reported = {k: Reported(v) if isinstance(v, str) and k != "method" else v for k, v in inputs.items()}
    return check_sens_spec_ci(
        metric=metric,
        lower=None if lower is None else Reported(lower),
        upper=None if upper is None else Reported(upper),
        **reported,
    )


def declared(method, metric, lower, upper, **inputs):
    """The CI with all three declarations: the paper names `method`, the
    level is 95%, one result per patient."""
    return ci(metric, lower, upper, method=method, level_95=True, one_result_per_patient=True, **inputs)


# --- Wald ------------------------------------------------------------------------
# Sensitivity 80% with n_pos = 50: x / 50 in [.795, .805] only for x = 40.
# SE = sqrt(.8 × .2 / 50) = sqrt(.0032) = .056569. Half-widths:
#   z SE = .110873: .689127 to .910873, printed 68.9% to 91.1%;
#   with the correction 1/2n = .01, .120873: .679127 to .920873;
#   t SE = 2.009575 × .056569 = .113679: .686321 to .913679;
#   n - 1 for n, SE = sqrt(.16 / 49) = .057143, × t = .114833: .685167 to .914833.
@pytest.mark.parametrize("lower, upper, variant", [
    ("68.9%", "91.1%", "Wald"),
    ("67.9%", "92.1%", "Wald with continuity correction"),
    ("68.6%", "91.4%", "Wald with t(n - 1)"),
    ("68.5%", "91.5%", "Wald with t(n - 1), SE over n - 1"),
])
def test_wald_variants(lower, upper, variant):
    r = declared("wald", "sensitivity", lower, upper, n_pos=50, n_neg=40, sensitivity="80%")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (f"{variant}, 40/50",)
    assert r.counts == ("40/50",)
    assert [m.method for m in r.methods_tried] == [
        "Wald, 40/50", "Wald with continuity correction, 40/50", "Wald with t(n - 1), 40/50",
        "Wald with t(n - 1), SE over n - 1, 40/50",
    ]
    assert r.reported == f"{lower} to {upper}"
    assert r.metric == "sensitivity"
    assert r.inputs_tested == ("sensitivity", "lower", "upper", "method", "level_95", "one_result_per_patient")
    assert r.recomputed == "lower: 0.6791 to 0.6892; upper: 0.9108 to 0.9209"
    assert r.notes == ()
    assert r.experimental is True


# Near the ends a Wald limit leaves [0, 1]; software prints it as it comes
# (R's binom, epiR) or limited. 1/20: p = .05, SE = sqrt(.05 × .95 / 20) =
# .048734, z SE = .095517: -.045517 to .145517. 20/20 with the correction:
# 1 ± 1/40: .975 to 1.025.
@pytest.mark.parametrize("lower, upper, estimate, count", [
    ("-4.6%", "14.6%", "5%", "1/20"),
    ("0%", "14.6%", "5%", "1/20"),
    ("97.5%", "102.5%", "100%", "20/20"),
    ("97.5%", "100%", "100%", "20/20"),
    ("100%", "100%", "100%", "20/20"),
    ("0%", "0%", "0%", "0/20"),
])
def test_wald_limits_outside_0_to_1(lower, upper, estimate, count):
    r = declared("wald", "sensitivity", lower, upper, n_pos=20, n_neg=20, sensitivity=estimate)
    assert r.tier is Tier.FEASIBLE
    assert r.counts == (count,)


# --- Methods with a closed form at x = n ---------------------------------------------
# Sensitivity 100% with n_pos = 20: x / 20 in [.995, 1.005] only for x = 20.
# Every upper limit is 1 unless said otherwise. The lower limits:
#   Wilson: 1 / (1 + 3.841459 / 20) = 1 / 1.192073 = .838875 (83.9%).
#   Wilson, continuity-corrected: p - 1/2n = .975; z^2/2n = .096036;
#     sqrt(.975 × .025 / 20 + .096036 / 40) = sqrt(.001219 + .002401)
#     = .060164, × z = .117919; (.975 + .096036 - .117919) / 1.192073
#     = .799545 (80.0%).
#   Clopper-Pearson: p^20 = .025: exp(-3.688879 / 20) = .831566 (83.2%). All
#     5% in the one tail there is: p^20 = .05: exp(-2.995732 / 20) =
#     .860892 (86.1%).
#   Mid-p: p^20 / 2 = .025, so .860892 again.
#   Likelihood ratio: -2 × 20 ln p0 = 3.841459: exp(-.096036) = .908431 (90.8%).
#   Agresti-Coull: 21.920729 / 23.841459 = .919437; z sqrt(.919437 ×
#     .080563 / 23.841459) = .109247: .810190 to 1.028684. Plus four: 22 / 24 =
#     .916667; z sqrt(.916667 × .083333 / 24) = .110575: .806092 to 1.027242.
#   Logit: undefined, so Clopper-Pearson's; or 0.5 added to both cells:
#     ln(20.5 / .5) = 3.713572 ± z sqrt(1/20.5 + 1/.5) = 2.805407:
#     expit(.908165) = .712625, expit(6.518979) = .998527.
#   Jeffreys, modified: Clopper-Pearson's.
@pytest.mark.parametrize("method, lower, upper, variant", [
    ("wilson", "83.9%", "100%", "Wilson"),
    ("wilson", "80.0%", "100%", "Wilson with continuity correction"),
    ("clopper-pearson", "83.2%", "100%", "Clopper-Pearson"),
    ("clopper-pearson", "86.1%", "100%", "Clopper-Pearson, one-sided at x = 0 or n"),
    ("mid-p", "86.1%", "100%", "Mid-p"),
    ("likelihood-ratio", "90.8%", "100%", "Likelihood ratio"),
    ("agresti-coull", "81.0%", "100%", "Agresti-Coull"),
    ("agresti-coull", "81.0%", "102.9%", "Agresti-Coull, not limited to 0 to 1"),
    ("agresti-coull", "80.6%", "100%", "Agresti-Coull, plus four"),
    ("agresti-coull", "80.6%", "102.7%", "Agresti-Coull, plus four, not limited to 0 to 1"),
    ("logit", "83.2%", "100.0%", "Logit"),
    ("logit", "71.3%", "99.9%", "Logit, 0.5 added at x = 0 or n"),
    ("jeffreys", "83.2%", "100.0%", "Jeffreys, modified near the ends"),
])
def test_x_equal_n(method, lower, upper, variant):
    r = declared(method, "sensitivity", lower, upper, n_pos=20, n_neg=20, sensitivity="100%")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (f"{variant}, 20/20",)


# x = 0 mirrors x = n: each limit is 1 minus the other end's, above.
@pytest.mark.parametrize("method, lower, upper", [
    ("wilson", "0%", "16.1%"),
    ("wilson", "0%", "20.0%"),
    ("clopper-pearson", "0%", "16.8%"),
    ("clopper-pearson", "0%", "13.9%"),
    ("exact", "0%", "13.9%"),
    ("mid-p", "0%", "13.9%"),
    ("likelihood-ratio", "0%", "9.2%"),
    ("agresti-coull", "-2.9%", "19.0%"),
    ("agresti-coull", "0%", "19.4%"),
    ("logit", "0%", "16.8%"),
    ("logit", "0.1%", "28.7%"),
    ("jeffreys", "0%", "16.8%"),
])
def test_x_equal_0(method, lower, upper):
    r = declared(method, "sensitivity", lower, upper, n_pos=20, n_neg=20, sensitivity="0%")
    assert r.tier is Tier.FEASIBLE
    assert r.counts == ("0/20",)


# --- Wilson near the ends -------------------------------------------------------------
# GraphPad Prism's "Wilson/Brown" (Brown, Cai and DasGupta 2001) replaces the
# lower limit at x = 1 and 2, and at 3 if n > 50, by λ / n, where a Poisson
# mean λ gives P(X < x) = .95: exp(-λ) = .95, λ = .051293 for x = 1; exp(-λ)(1 +
# λ) = .95, λ = .355362 for x = 2; λ = .817691 for x = 3. R's Hmisc does so at
# x = 1 only. The upper limit stays plain Wilson's.
#   1/20: .002565 (0.3%), not .008881 (0.9%); upper .236131.
#   2/20: .017768 (1.8%), not .027866 (2.8%); upper .301034.
#   3/60: .013628 (1.4%), not .017150 (1.7%); upper .137005.
#   3/50: n is not above 50, so .020615 (2.1%), not .016354 (1.6%); upper .162171.
@pytest.mark.parametrize("n_pos, estimate, lower, upper, fits", [
    (20, "5%", "0.3%", "23.6%", True),
    (20, "10%", "1.8%", "30.1%", True),
    (20, "10%", "2.8%", "30.1%", True),  # plain
    (60, "5%", "1.4%", "13.7%", True),
    (50, "6%", "2.1%", "16.2%", True),  # plain
    (50, "6%", "1.6%", "16.2%", False),
    (20, "95%", "76.4%", "99.7%", True),  # 19/20 mirrors 1/20
])
def test_wilson_near_the_ends(n_pos, estimate, lower, upper, fits):
    r = declared("wilson", "sensitivity", lower, upper, n_pos=n_pos, n_neg=20, sensitivity=estimate)
    assert r.tier is (Tier.FEASIBLE if fits else Tier.INFEASIBLE)


# --- Jeffreys ----------------------------------------------------------------------------
# 45/50 (issue #73): Beta(45.5, 5.5), .794645 to .960806 (R: qbeta).
def test_jeffreys():
    r = declared("jeffreys", "sensitivity", "79.5%", "96.1%", n_pos=50, n_neg=40, sensitivity="90.0%")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == ("Jeffreys, 45/50",)


# 1/1: Beta(3/2, 1/2) has a closed form. With p = sin²θ its distribution
# function is (2/π)(θ - sin θ cos θ). At .025, θ - sin θ cos θ = .039270: θ =
# .393119 (sin θ cos θ = .353849), p = .146746 (14.67%). At .975, with φ = π/2 -
# θ: φ + sin φ cos φ = .039270, φ = .019636, p = 1 - sin²φ = .999614 (99.96%).
# SAS, DescTools and new statsmodels print 1 at x = n in its place, epiR and
# old statsmodels the quantile. Modified (Brown, Cai and DasGupta): .025^(1/1) to 1.
@pytest.mark.parametrize("lower, upper, variant", [
    ("14.67%", "99.96%", "Jeffreys"),
    ("14.67%", "100.00%", "Jeffreys, 0 at x = 0 and 1 at x = n"),
    ("2.50%", "100.00%", "Jeffreys, modified near the ends"),
])
def test_jeffreys_at_x_equal_n(lower, upper, variant):
    r = declared("jeffreys", "sensitivity", lower, upper, n_pos=1, n_neg=20, sensitivity="100%")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (f"{variant}, 1/1",)


# The modified form has 0 below x = 1 (1/20) and 1 above x = n - 1 (19/20).
# 19/20: Beta(19.5, 1.5), .789181 (78.9%) to .994551.
def test_jeffreys_modified_next_to_the_end():
    r = declared("jeffreys", "sensitivity", "78.9%", "100.0%", n_pos=20, n_neg=20, sensitivity="95%")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == ("Jeffreys, modified near the ends, 19/20",)


# R's binom.confint(methods = "bayes") takes the 95% of highest density of the
# same Beta: equal densities at both limits, 95% between them.
#   0/20: the density of Beta(.5, 20.5) only falls, so 0 to its .95 quantile,
#     .090476 (SciPy: beta.ppf(.95, .5, 20.5)): not .975, as the 5% is all on one side. 20/20
#     mirrors it: .909524 to 1.
#   45/50: .806933 to .968113. The density of Beta(45.5, 5.5) goes as p^44.5 (1 -
#     p)^4.5: 44.5 ln .806933 + 4.5 ln .193067 = -9.545878 - 7.401241 =
#     -16.947119, and 44.5 ln .968113 + 4.5 ln .031887 = -1.442075 -
#     15.505043 = -16.947119. Below them lie .039443 and .989443 (SciPy: beta.cdf), so
#     .95 between. The quantiles are .794645 to .960806 (above).
@pytest.mark.parametrize("n_pos, estimate, lower, upper, count", [
    (20, "0%", "0.0%", "9.0%", "0/20"),
    (20, "0%", "0.00%", "9.05%", "0/20"),
    (20, "100%", "91.0%", "100.0%", "20/20"),
    (50, "90%", "80.7%", "96.8%", "45/50"),
])
def test_jeffreys_highest_density(n_pos, estimate, lower, upper, count):
    r = declared("jeffreys", "sensitivity", lower, upper, n_pos=n_pos, n_neg=20, sensitivity=estimate)
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (f"Jeffreys, highest density, {count}",)


# --- Mid-p, likelihood ratio, logit away from the ends -------------------------------------
# 1/2 by hand. Mid-p: P(X > 1) + P(X = 1)/2 = p² + p(1 - p) = p = .025, and the
# upper limit is 1 - .025. R's PropCIs takes the next point inwards of the
# grid .0001, .0006, ...: .0251 and .9746 (from .9751).
# Likelihood ratio: 2 (ln(.5 / p) + ln(.5 / (1 - p))) = 3.841459, so p(1 - p) =
# .25 exp(-1.920729) = .036625, p = (1 - sqrt(1 - .146500)) / 2 = .038075.
@pytest.mark.parametrize("method, lower, upper", [
    ("mid-p", ".0250", ".9750"),
    ("mid-p", ".0251", ".9746"),
    ("exact", ".0250", ".9750"),
    ("likelihood-ratio", ".0381", ".9619"),
])
def test_one_of_two(method, lower, upper):
    r = declared(method, "sensitivity", lower, upper, n_pos=2, n_neg=20, sensitivity=".50")
    assert r.tier is Tier.FEASIBLE
    assert r.counts == ("1/2",)


# PropCIs' grid only moves a limit inwards: .0245 to .9755 is outside.
def test_mid_p_tolerance_is_not_outwards():
    r = declared("mid-p", "sensitivity", ".0245", ".9755", n_pos=2, n_neg=20, sensitivity=".50")
    assert r.tier is Tier.INFEASIBLE


# 40/50: ln(40/10) = 1.386294, SE = sqrt(50 / 400) = .353553.
#   z: ± .692952: expit(.693342) = .666710, expit(2.079246) = .888870.
#   t: ± .710492: .662801, .890590.
#   t, SE over n - 1: ± .717705: .661187, .891291.
@pytest.mark.parametrize("lower, upper, variant", [
    ("66.7%", "88.9%", "Logit"),
    ("66.3%", "89.1%", "Logit with t(n - 1)"),
    ("66.1%", "89.1%", "Logit with t(n - 1), SE over n - 1"),
])
def test_logit(lower, upper, variant):
    r = declared("logit", "sensitivity", lower, upper, n_pos=50, n_neg=40, sensitivity="80%")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (f"{variant}, 40/50",)


# --- Blaker, which Minitab prints as "exact" --------------------------------------------------
# x = n: the acceptability of p is p^n = P(X >= n), plus the largest lower
# tail that is no larger; for small p there is none.
#   1/1: 1 - p <= p only from p = .5, so p > .05: 5% to 100%.
#   5/5: P(X = 0) = (1 - p)^5 <= p^5 from p = .5, where the acceptability is
#     2 × .03125 = .0625 > .05; below .5 it is p^5 < .05. So 50.0% to 100%,
#     while Clopper-Pearson's is .025^(1/5) = .478176 and mid-p's .549280.
#   1/2: P(X >= 1) = 1 - (1 - p)² = .05 at p = 1 - sqrt(.95) = .025321 (P(X = 0) is
#     no larger only from .292893): 2.53% to 97.47%; Clopper-Pearson 1.26%.
@pytest.mark.parametrize("n_pos, estimate, lower, upper, count", [
    (1, "100%", "5.00%", "100%", "1/1"),
    (5, "100%", "50.00%", "100%", "5/5"),
    (5, "0%", "0%", "50.00%", "0/5"),
    (2, "50%", "2.53%", "97.47%", "1/2"),
])
def test_blaker_is_accepted_as_exact(n_pos, estimate, lower, upper, count):
    r = declared("exact", "sensitivity", lower, upper, n_pos=n_pos, n_neg=20, sensitivity=estimate)
    assert r.tier is Tier.FEASIBLE
    assert f"Blaker, {count}" in r.matched
    r = declared("clopper-pearson", "sensitivity", lower, upper, n_pos=n_pos, n_neg=20, sensitivity=estimate)
    assert r.tier is (Tier.FEASIBLE if n_pos == 1 else Tier.INFEASIBLE)  # 1/1: .05^(1/1), one-sided


# The same 40/50 as above, for specificity: TN / n_neg.
def test_specificity_uses_n_neg():
    r = declared("wald", "specificity", "68.9%", "91.1%", n_pos=20, n_neg=50, specificity="80%")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (f"{WALD}, 40/50",)
    assert r.metric == "specificity"


# --- Infeasible ---------------------------------------------------------------
# 80% of 50 is only 40/50, whose Wald lower limits are .6891, .6791, .6863 and
# .6852 (above). 60.0% to 95.0% is none of them, rounded or truncated. The
# flag names the three declarations it rests on.
def test_no_method_matches_is_infeasible():
    r = declared("wald", "sensitivity", "60.0%", "95.0%", n_pos=50, n_neg=40, sensitivity="80%")
    assert r.tier is Tier.INFEASIBLE
    assert r.matched == ()
    assert len(r.methods_tried) == 4
    for words in ("Wald", "95%", "one result per patient"):
        assert words in r.explanation


# Only the named method is tried: 69% to 91% is Wald's for 40/50 (.689127 to
# .910873), and Wilson's is .669629 to .887563 (.658562 to .895003 with the
# continuity correction).
def test_another_methods_interval_is_infeasible():
    r = declared("wilson", "sensitivity", "69%", "91%", n_pos=50, n_neg=40, sensitivity="80%")
    assert r.tier is Tier.INFEASIBLE
    assert "Wilson" in r.explanation


# A CI that fits a different count than the reported sensitivity's is still
# flagged: 68.9% to 91.1% is Wald for 40/50, but 90% of 50 is 45/50.
def test_ci_of_another_count_is_infeasible():
    r = declared("wald", "sensitivity", "68.9%", "91.1%", n_pos=50, n_neg=40, sensitivity="90%")
    assert r.tier is Tier.INFEASIBLE
    assert r.counts == ("45/50",)


# Only counts whose whole table fits are tried. Sensitivity ".8" of 50
# claims [.75, .85]: x = 38 to 42 (and, truncated, [.8, .9): 43 and 44). Wald for 41/50: p = .82, SE =
# sqrt(.82 × .18 / 50) = .054332, z SE = .106490: .713510 to .926490,
# printed 71.4% to 92.6% (no other count and Wald variant gives it: 40/50's
# largest lower limit is .6891, 42/50's smallest .7284, and 41/50's others
# are .7035, .7108 and .7097).
# Alone, that fits. With specificity 97.50% of 400 (TN = 390) and accuracy 95.6%
# ((TP + 390) / 450 in [.9555, .9565] only for TP = 40: 430/450 = .9556;
# 431/450 = .9578), the table with TP = 41 does not fit, so the CI is flagged. It is no
# balanced accuracy, which is at most (.9 + .975) / 2 = .9375 (.8 truncated).
def test_counts_whose_table_does_not_fit_are_not_tried():
    alone = declared("wald", "sensitivity", "71.4%", "92.6%", n_pos=50, n_neg=40, sensitivity=".8")
    assert alone.tier is Tier.FEASIBLE
    assert alone.matched == (f"{WALD}, 41/50",)
    assert alone.counts == tuple(f"{x}/50" for x in range(38, 45))
    r = declared("wald", 
        "sensitivity", "71.4%", "92.6%", n_pos=50, n_neg=400,
        sensitivity=".8", specificity="97.50%", accuracy="95.6%",
    )
    assert r.tier is Tier.INFEASIBLE
    assert r.counts == ("40/50",)
    assert r.inputs_tested[:5] == ("sensitivity", "specificity", "accuracy", "lower", "upper")


# A search over n lists only the counts whose CI some method gives (every
# split of n_total would otherwise be listed): 60.0% to 95.0% is none.
def test_unknown_split_with_no_matching_ci_is_infeasible():
    r = declared("wald", "sensitivity", "60.0%", "95.0%", n_total=90, sensitivity="80%")
    assert r.tier is Tier.INFEASIBLE
    assert r.counts == ()
    assert "split" in r.explanation


# --- Unusual rounding -----------------------------------------------------------
# Wald's upper limit for 40/50 is .910873: it rounds to 91.1% but truncates
# to 91.0%. 91.0% claims [.9095, .9105] rounded, [.9095, .911) truncated.
def test_ci_limit_fits_only_truncated():
    r = declared("wald", "sensitivity", "68.9%", "91.0%", n_pos=50, n_neg=40, sensitivity="80%")
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert r.matched == (f"{WALD}, 40/50",)


# The CI fits, but the table only if a metric was truncated: specificity 96%
# of 30 is 29/30 = .966667, outside [.955, .965] but inside [.96, .97).
def test_table_fits_only_truncated():
    r = declared("wald", "sensitivity", "68.9%", "91.1%", n_pos=50, n_neg=30, sensitivity="80%", specificity="96%")
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert r.matched == (f"{WALD}, 40/50",)


# --- Group sizes from n_total -----------------------------------------------------
# With only n_total = 90, every split is tried; 40 of n_pos = 50 is among them.
def test_unknown_split_tries_every_n_pos():
    r = declared("wald", "sensitivity", "68.9%", "91.1%", n_total=90, sensitivity="80%")
    assert r.tier is Tier.FEASIBLE
    assert f"{WALD}, 40/50" in r.matched
    assert "40/50" in r.counts
    assert r.notes == ()  # 68.9% to 91.1% fits n_pos = 50 only


# A coarse CI fits several group sizes, so a pass says little: the result
# stays FEASIBLE and carries a note naming them. 80% of n_pos claims
# [.795, .805]; 69% to 91% claims [.685, .695] and [.905, .915]. The counts
# that fit both (others miss a limit, e.g. Wald 39/49: .68307, 45/56: .69952,
# or fit only if truncated):
#   40/50 = .8:     Wald .68913 to .91087; t .68632 to .91368
#   41/51 = .80392: Wald .69496 to .91289
#   43/54 = .79630: t .68637 to .90623
#   44/55 = .8:     Wald .69429 to .90571
#   47/59 = .79661: continuity-corrected .68543 to .90779
#   48/60 = .8:     continuity-corrected .69045 to .90955
# A FEASIBLE result's note names the n that fit rounded.
def test_ci_that_fits_several_n_carries_a_note():
    r = declared("wald", "sensitivity", "69%", "91%", n_total=110, sensitivity="80%")
    assert r.tier is Tier.FEASIBLE
    assert {f"{WALD}, 40/50", f"{WALD}, 41/51", f"{WALD}, 44/55"} <= set(r.matched)
    [note] = r.notes
    assert note.code == "fits-several-n"
    assert "n_pos = 50, 51, 54, 55, 59, 60," in note.text


# With n_pos known there is one n, so no note.
def test_known_n_has_no_several_n_note():
    r = declared("wald", "sensitivity", "69%", "91%", n_pos=50, n_neg=60, sensitivity="80%")
    assert r.tier is Tier.FEASIBLE
    assert r.notes == ()


# --- Printed cells (issue #44) -----------------------------------------------------
# The same coarse CI with TP 40 and FN 10 printed: n_pos = 40 + 10 = 50, so
# only 40/50 is tried (Wald .68913 to .91087, t .68632 to .91368: 69%, 91%),
# and no note.
def test_printed_cells_fix_the_count():
    r = declared("wald", "sensitivity", "69%", "91%", n_total=110, tp=40, fn=10, sensitivity="80%")
    assert r.tier is Tier.FEASIBLE
    assert r.counts == ("40/50",)
    assert f"{WALD}, 40/50" in r.matched
    assert r.notes == ()
    assert r.inputs_tested == (
        "tp", "fn", "sensitivity", "lower", "upper", "method", "level_95", "one_result_per_patient",
    )


# All four cells and no group sizes: TN 36 of FP 4 + TN 36 = 40, so the
# specificity CI is that of 36/40 = .9. Wald: SE = sqrt(.9 × .1 / 40) =
# .047434; z SE = .092969: .807031 to .992969, printed 80.7% to 99.3%.
def test_all_four_cells_without_group_sizes():
    r = declared("wald", "specificity", "80.7%", "99.3%", tp=43, fp=4, fn=7, tn=36, specificity="90%")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (f"{WALD}, 36/40",)


# The CI 68.9% to 91.1% is Wald for 40/50, but the cells print TP 45 of 50
# (sensitivity 90%): the CI is that of another count, so flagged, as in
# test_ci_of_another_count_is_infeasible.
def test_printed_cells_flag_a_ci_of_another_count():
    r = declared("wald", "sensitivity", "68.9%", "91.1%", tp=45, fp=4, fn=5, tn=36, sensitivity="90%")
    assert r.tier is Tier.INFEASIBLE
    assert r.counts == ("45/50",)


# Cells that disagree with the metric (TP 43 of 50 is 86%, not 80%) fit no
# table: the flag is the 2x2 check's, so the CI is NOT_CHECKABLE.
def test_cells_that_contradict_the_metric_make_the_ci_not_checkable():
    r = declared("wald", "sensitivity", "68.9%", "91.1%", n_pos=50, n_neg=40, tp=43, sensitivity="80%")
    assert r.tier is Tier.NOT_CHECKABLE
    assert "two-by-two" in r.explanation


# --- Not declared ------------------------------------------------------------------
# The Jeffreys interval of 45/50, without the declarations: never a pass,
# never a flag, whichever is missing, and the note names what fits.
@pytest.mark.parametrize("given, missing", [
    ({}, ("method", "level_95", "one_result_per_patient")),
    ({"level_95": True, "one_result_per_patient": True}, ("method",)),
    ({"method": "jeffreys", "one_result_per_patient": True}, ("level_95",)),
    ({"method": "jeffreys", "level_95": True}, ("one_result_per_patient",)),
])
def test_undeclared_is_not_checkable(given, missing):
    r = ci("sensitivity", "79.5%", "96.1%", n_pos=50, n_neg=40, sensitivity="90.0%", **given)
    assert r.tier is Tier.NOT_CHECKABLE
    assert r.inputs_tested == ()
    for name in ("method", "level_95", "one_result_per_patient"):
        assert (f"({name})" in r.explanation) is (name in missing)
    [note] = r.notes
    assert note.code == FITS
    assert "Jeffreys" in note.text and "Wald" not in note.text
    assert r.matched == ("Jeffreys, 45/50",)
    assert [m.method for m in r.methods_tried] == ["Jeffreys, 45/50"]  # only what fits is listed


# 60.0% to 95.0% for 40/50 fits no method: the widest is the continuity-
# corrected Wilson, .658562 to .895003, or t, .685167 to .914833.
@pytest.mark.parametrize("sizes", [{"n_pos": 50, "n_neg": 40}, {"n_total": 90}])
def test_undeclared_that_fits_none_is_not_checkable(sizes):
    r = ci("sensitivity", "60.0%", "95.0%", sensitivity="80%", **sizes)
    assert r.tier is Tier.NOT_CHECKABLE
    assert [n.code for n in r.notes] == [FITS_NONE]
    assert r.matched == ()


# A named method that is not computed (bootstrap, Bayesian, GEE, ...).
@pytest.mark.parametrize("lower, upper, code", [("68.9%", "91.1%", FITS), ("60.0%", "95.0%", FITS_NONE)])
def test_other_method_is_not_checkable(lower, upper, code):
    r = declared("other", "sensitivity", lower, upper, n_pos=50, n_neg=40, sensitivity="80%")
    assert r.tier is Tier.NOT_CHECKABLE
    assert "does not compute" in r.explanation
    assert [n.code for n in r.notes] == [code]


# Wald's upper limit for 40/50, .910873, truncated: 91.0% (above). A tier-2
# fit is a fit, and the note says so.
def test_undeclared_fit_only_if_truncated():
    r = ci("sensitivity", "68.9%", "91.0%", n_pos=50, n_neg=40, sensitivity="80%")
    assert r.tier is Tier.NOT_CHECKABLE
    [note] = r.notes
    assert note.code == FITS and "Wald" in note.text and "truncated" in note.text


# Undeclared with only n_total, both notes: what fits, and that it does so
# for several group sizes (the six above are among them).
def test_undeclared_that_fits_several_n():
    r = ci("sensitivity", "69%", "91%", n_total=110, sensitivity="80%")
    assert r.tier is Tier.NOT_CHECKABLE
    assert [n.code for n in r.notes] == [FITS, "fits-several-n"]
    assert {f"{WALD}, 40/50", f"{WALD}, 41/51", f"{WALD}, 44/55"} <= set(r.matched)


# A coarse CI in a large study fits hundreds of group sizes. The search stops
# listing them, so the evidence stays readable, and the notes say that there
# are more. 80% of n_pos: Wald's half-width .03 needs n = z² × .16 / .0009 = 683.
@pytest.mark.parametrize("given", [{}, {"method": "wald", "level_95": True, "one_result_per_patient": True}])
def test_a_large_search_keeps_the_evidence_short(given):
    r = ci("sensitivity", "77%", "83%", n_total=900, sensitivity="80%", **given)
    assert r.tier is (Tier.FEASIBLE if given else Tier.NOT_CHECKABLE)
    assert 10 < len(r.counts) < 100
    assert len(r.explanation) < 1000 and all(len(n.text) < 500 for n in r.notes)
    assert "there may be more" in r.notes[-1].text and r.notes[-1].code == "fits-several-n"


# The note does not depend on where the search stops. 94% to 99% with 98% of at
# most 250 fits 50 smaller groups, but only if a value was truncated or rounded
# twice. Rounded, the least is 118/121 = .9752 ([.975, .985]), then 119/122 =
# .9754: Beta(118.5, 3.5) and Beta(119.5, 3.5) give .9353 to .9930 and .9358 to
# .9930 (SciPy: beta.ppf), both 94% to 99%.
@pytest.mark.parametrize("given", [{}, {"method": "jeffreys", "level_95": True, "one_result_per_patient": True}])
def test_a_large_search_that_fits_several_n_says_so(given):
    r = ci("sensitivity", "94%", "99%", n_total=250, sensitivity="98%", **given)
    assert r.tier is (Tier.FEASIBLE if given else Tier.NOT_CHECKABLE)
    assert len(r.counts) < 100
    assert r.notes[-1].code == "fits-several-n"
    if given:
        assert "n_pos = 121, 122 (there may be more)" in r.notes[-1].text


# The search grows with the square of n_total: sensitivity 87% with n_total =
# 50,000 allows millions of counts, which used up the memory. Above a cap
# nothing is tried, declared or not.
@pytest.mark.parametrize("given", [{}, {"method": "wald", "level_95": True, "one_result_per_patient": True}])
def test_a_search_above_the_cap_is_not_made(given):
    r = ci("sensitivity", "85%", "89%", n_total=50_000, sensitivity="87%", **given)
    assert r.tier is Tier.NOT_CHECKABLE
    assert [n.code for n in r.notes] == ["search-too-large"]
    assert r.counts == () and "n_pos" in r.notes[0].text


# A printed prevalence leaves few group sizes, so such a study is searched. A
# prevalence of 0.10% of 50,000 allows, rounded, n_pos 47.5 to 52.5: 48 to 52;
# 40/50 gives Wald's 68.9% to 91.1% (above). For the specificity the same with
# a prevalence of 99.90%, n_neg 48 to 52.
@pytest.mark.parametrize("metric, prevalence", [("sensitivity", "0.10%"), ("specificity", "99.90%")])
def test_the_prevalence_limits_the_search(metric, prevalence):
    r = ci(metric, "68.9%", "91.1%", n_total=50_000, prevalence=prevalence, **{metric: "80%"},
           method="wald", level_95=True, one_result_per_patient=True)
    assert r.tier is Tier.FEASIBLE
    assert f"{WALD}, 40/50" in r.matched
    wrong = ci(metric, "60.0%", "95.0%", n_total=50_000, prevalence=prevalence, **{metric: "80%"},
               method="wald", level_95=True, one_result_per_patient=True)
    assert wrong.tier is Tier.INFEASIBLE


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
# The farthest a printed limit can lie from 0 to 1 is Wald with t for 1/2 (t(1) =
# 12.706205, SE sqrt(.25 / 1) = .5): .5 ± 6.353102, -585.3% to 685.3%.
@pytest.mark.parametrize("metric, lower, upper, estimate", [
    ("ppv", "68.9%", "91.1%", "80%"),  # only sensitivity and specificity
    ("sensitivity", "91.1%", "68.9%", "80%"),  # limits the wrong way round
    ("sensitivity", "68.9", "91.1", "80%"),  # percentages without %: above 1
    ("sensitivity", "1.2", "6.5", "3"),  # the same: no lower limit is above 1
    ("sensitivity", "0.5", "6.5", "3%"),  # the same: the metric is a percentage
    ("sensitivity", "-4.6", "91.1", "80"),
    ("sensitivity", "-9.0%", "-4.6%", "80%"),  # no upper limit is below 0
    ("sensitivity", "68.9%", "911%", "80%"),
    ("sensitivity", "-689%", "91.1%", "80%"),
])
def test_input_errors(metric, lower, upper, estimate):
    with pytest.raises(InputError):
        ci(metric, lower, upper, n_pos=50, n_neg=40, sensitivity=estimate)


def test_unknown_method_is_an_input_error():
    with pytest.raises(InputError):
        declared("bootstrap", "sensitivity", "68.9%", "91.1%", n_pos=50, n_neg=40, sensitivity="80%")


def test_the_widest_wald_interval_is_no_input_error():
    r = declared("wald", "sensitivity", "-585.3%", "685.3%", n_pos=2, n_neg=40, sensitivity="50%")
    assert r.tier is Tier.FEASIBLE


def test_missing_group_sizes_is_an_input_error():
    with pytest.raises(InputError):
        ci("sensitivity", "68.9%", "91.1%", sensitivity="80%")


# =============================================================================
# Property: an honest CI, by any variant of any method, conventionally rounded,
# is never flagged when its true method is declared; undeclared, it is always
# NOT_CHECKABLE with the note that a method fits; and no undeclared CI, altered
# or not, is ever a flag.
#
# The honest limits are computed apart from the module: SciPy's binomtest
# (Wilson, with and without continuity correction, Clopper-Pearson), root
# finding on binomial tails and likelihoods, or the formula in the literature.
# =============================================================================
T = stats.t.ppf
Z = stats.norm.ppf(.975)


def _wald(p, n, quantile=Z, n_se=None, cc=0.0, limited=False):
    half = quantile * math.sqrt(p * (1 - p) / (n_se or n)) + cc
    return (max(0.0, p - half), min(1.0, p + half)) if limited else (p - half, p + half)


def _wilson(x, n, corrected=False):
    c = stats.binomtest(x, n).proportion_ci(method="wilsoncc" if corrected else "wilson")
    return c.low, c.high


def _clopper_pearson(x, n):
    c = stats.binomtest(x, n).proportion_ci(method="exact")
    return c.low, c.high


def _both(x, n, lower):
    """A symmetric method from its lower limit: the upper is 1 minus the
    lower limit of the non-events."""
    return lower(x, n), 1 - lower(n - x, n)


def _wilson_poisson(x, n, last):
    """Wilson with the exact one-sided Poisson limit up to x = last."""
    def lower(x, n):
        if 1 <= x <= last:
            return brentq(lambda lam: stats.poisson.cdf(x - 1, lam) - .95, 1e-9, x) / n
        return _wilson(x, n)[0]
    return _both(x, n, lower)


def _mid_p(x, n, xtol=1e-13):
    def lower(x, n):
        if x == 0:
            return 0.0
        return brentq(lambda p: stats.binom.sf(x, n, p) + stats.binom.pmf(x, n, p) / 2 - .025, 0, 1, xtol=xtol)
    return _both(x, n, lower)


def _mid_p_grid(x, n):
    """R's PropCIs: the grid .0001, .0006, ... (its source, midPci.R)."""
    if x in (0, n):
        return _mid_p(x, n)
    grid = np.arange(.0001, 1, .0005)
    tail = (stats.binom.cdf(x - 1, n, grid) + stats.binom.cdf(x, n, grid)) / 2
    return grid[tail < .975].min(), grid[tail > .025].max()


def _blaker(x, n):
    """As R's PropCIs finds it (its source, blakerci.R and acceptbin.R): from
    Clopper-Pearson inwards in steps of 1e-5 until the acceptability is .05."""
    def lower(x, n):
        if x == 0:
            return 0.0
        start = _clopper_pearson(x, n)[0]
        p = np.arange(start, x / n, 1e-5)
        at_least, at_most = stats.binom.sf(x - 1, n, p), stats.binom.cdf(x, n, p)
        below = at_least + stats.binom.cdf(stats.binom.ppf(at_least, n, p) - 1, n, p)
        above = at_most + stats.binom.sf(stats.binom.ppf(1 - at_most, n, p), n, p)
        return start + 1e-5 * (np.argmax(np.minimum(below, above)[1:] >= .05))
    return _both(x, n, lower)


def _jeffreys(x, n, ends):
    low, high = stats.beta.ppf([.025, .975], x + .5, n - x + .5)
    if ends == "modified":
        low = .025 ** (1 / n) if x == n else 0.0 if x <= 1 else low
        high = 1 - .025 ** (1 / n) if x == 0 else 1.0 if x >= n - 1 else high
    elif ends == "replaced":
        low, high = 0.0 if x == 0 else low, 1.0 if x == n else high
    return low, high


def _jeffreys_highest_density(x, n):
    """The shortest interval with 95% of the Beta."""
    beta = stats.beta(x + .5, n - x + .5)
    if x in (0, n):
        return (0.0, beta.ppf(.95)) if x == 0 else (beta.ppf(.05), 1.0)
    below = brentq(lambda t: beta.logpdf(beta.ppf(t)) - beta.logpdf(beta.ppf(t + .95)), 1e-13, .05 - 1e-13, xtol=1e-14)
    return beta.ppf(below), beta.ppf(below + .95)


def _likelihood_ratio(x, n, xtol=1e-13):
    def lower(x, n):
        if x == 0:
            return 0.0
        top = stats.binom.logpmf(x, n, x / n)
        drop = stats.chi2.ppf(.95, 1) / 2
        return brentq(lambda p: top - stats.binom.logpmf(x, n, p) - drop, 1e-12, x / n - 1e-15, xtol=xtol)
    return _both(x, n, lower)


def _logit(x, n, quantile=Z, n_se=None):
    if x in (0, n):
        return _clopper_pearson(x, n)
    p = x / n
    half = quantile * math.sqrt(1 / (p * (1 - p) * (n_se or n)))
    return tuple(1 / (1 + math.exp(-(math.log(p / (1 - p)) + s * half))) for s in (-1, 1))


# (method declared, how the limits were computed). R's uniroot stops within
# 1.22e-4 of the root, so its tolerance is given to the root finder here.
HONEST = [
    *(("wald", lambda x, n, l=limited: _wald(x / n, n, limited=l)) for limited in (True, False)),
    *(("wald", lambda x, n, l=limited: _wald(x / n, n, cc=.5 / n, limited=l)) for limited in (True, False)),
    *(("wald", lambda x, n, l=limited: _wald(x / n, n, T(.975, n - 1), limited=l)) for limited in (True, False)),
    *(("wald", lambda x, n, l=limited: _wald(x / n, n, T(.975, n - 1), n - 1, limited=l)) for limited in (True, False)),
    ("wilson", _wilson),
    ("wilson", lambda x, n: _wilson(x, n, corrected=True)),
    ("wilson", lambda x, n: _wilson_poisson(x, n, 3 if n > 50 else 2)),
    ("wilson", lambda x, n: _wilson_poisson(x, n, 1)),
    ("clopper-pearson", _clopper_pearson),
    ("clopper-pearson", lambda x, n: (0.0, 1 - .05 ** (1 / n)) if x == 0 else _clopper_pearson(x, n)),
    ("exact", _clopper_pearson),
    ("exact", _mid_p),
    ("exact", _blaker),
    *(("jeffreys", lambda x, n, e=ends: _jeffreys(x, n, e)) for ends in ("plain", "replaced", "modified")),
    ("jeffreys", _jeffreys_highest_density),
    ("mid-p", _mid_p),
    ("mid-p", lambda x, n: _mid_p(x, n, xtol=1.22e-4)),
    ("mid-p", _mid_p_grid),
    ("likelihood-ratio", _likelihood_ratio),
    ("likelihood-ratio", lambda x, n: _likelihood_ratio(x, n, xtol=1.22e-4)),
    *(("agresti-coull", lambda x, n, l=limited: _wald((x + Z**2 / 2) / (n + Z**2), n + Z**2, limited=l))
      for limited in (True, False)),
    *(("agresti-coull", lambda x, n, l=limited: _wald((x + 2) / (n + 4), n + 4, limited=l)) for limited in (True, False)),
    ("logit", _logit),
    ("logit", lambda x, n: _logit(x, n, T(.975, n - 1))),
    ("logit", lambda x, n: _logit(x, n, T(.975, n - 1), n - 1)),
    ("logit", lambda x, n: _logit(x + .5, n + 1) if x in (0, n) else _logit(x, n)),
]


def test_the_property_covers_every_method():
    [choice] = [i for i in REGISTRY["sens-spec-ci"].inputs if i.name == "method"]
    assert {m for m, _ in HONEST} | {"other"} == set(choice.choices)


@pytest.mark.parametrize("which", range(len(HONEST)))
def test_property_honest_cis_never_flag(which):
    # Random tables, printed as percentages or proportions, with group sizes
    # known or only n_total, and sometimes a PPV that the pinned re-check
    # must also fit. One in three counts lies at or next to an end.
    method, limits = HONEST[which]
    rng = np.random.default_rng([20261226, which])
    for _ in range(40):
        n_pos, n_neg = int(rng.integers(2, 120)), int(rng.integers(2, 120))
        tp, tn = int(rng.integers(0, n_pos + 1)), int(rng.integers(0, n_neg + 1))
        metric = str(rng.choice(["sensitivity", "specificity"]))
        if rng.integers(3) == 0:
            k = int(rng.integers(0, 4))
            tp, tn = max(0, n_pos - k), min(n_neg, k)
        x, n = (tp, n_pos) if metric == "sensitivity" else (tn, n_neg)
        mode = str(rng.choice([ROUND_HALF_UP, ROUND_HALF_EVEN]))
        as_percent = bool(rng.integers(2))
        decimals = int(rng.integers(0, 3)) + (0 if as_percent else 2)

        def printed(v: float) -> str:
            return round_float(100 * v, decimals, mode) + "%" if as_percent else round_float(v, decimals, mode)

        lo, hi = (float(v) for v in limits(x, n))
        inputs = {"sensitivity": printed(tp / n_pos), "specificity": printed(tn / n_neg)}
        if tp + (n_neg - tn) and rng.integers(2):
            inputs |= {"ppv": printed(tp / (tp + n_neg - tn)), "ppv_npv_from_sample": bool(rng.integers(4))}
        truth = {"tp": tp, "fp": n_neg - tn, "fn": n_pos - tp, "tn": tn}
        if rng.integers(3) == 0:  # issue #44: some of the true cells printed as well
            inputs |= {k: v for k, v in truth.items() if rng.integers(2)}
        if rng.integers(4):
            inputs |= {"n_pos": n_pos, "n_neg": n_neg}
        else:
            inputs["n_total"] = n_pos + n_neg
        case = (metric, x, n, method, inputs, printed(lo), printed(hi))
        r = declared(method, metric, printed(lo), printed(hi), **inputs)
        assert r.tier in (Tier.FEASIBLE, Tier.UNUSUAL_ROUNDING), case
        r = ci(metric, printed(lo), printed(hi), **inputs)
        assert r.tier is Tier.NOT_CHECKABLE, case
        assert r.notes[0].code == FITS and "truncated" not in r.notes[0].text, case
        # An altered CI: the lower limit moved down by up to 10 points.
        r = ci(metric, printed(lo - float(rng.uniform(0, .1))), printed(hi), **inputs)
        assert r.tier is Tier.NOT_CHECKABLE, case
        assert r.notes[0].code in (FITS, FITS_NONE), case
