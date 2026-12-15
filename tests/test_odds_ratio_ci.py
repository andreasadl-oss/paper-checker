"""Tests for the odds-ratio CI symmetry check (catalogue check #14, second part).

Catalogue #14 cites Heathers (2025) §4.2.6, "Checking regression
statistics" (pp. 19-20). The book does not discuss odds ratios or
confidence intervals there, so this part is an extension and every
example below is worked by hand.

A Wald CI is estimate ± z SE on the scale the model is fitted on. For a
logistic model that is the log scale, so the printed odds ratio is the
geometric midpoint of its CI:

    ln OR = (ln lower + ln upper) / 2,   i.e.  OR = sqrt(lower × upper)

whatever the confidence level. A table may print B (the log odds ratio)
with its CI instead, which is symmetric on the printed scale:

    B = (lower + upper) / 2

Both readings are tried, so a paper that mixes OR and log-OR rows is never
flagged for that. Every printed value stands for its rounding interval.

Only a Wald CI is symmetric: a profile-likelihood CI (R's confint on a
glm), an exact or a mid-p CI is not. So the check runs only when the user
declares the CI is Wald, and is NOT_CHECKABLE otherwise.
"""

from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal
import math

import numpy as np
import pytest
from scipy import stats

from dtacheck.checks.odds_ratio_ci import check_odds_ratio_ci
from dtacheck.errors import InputError
from dtacheck.reported import Reported
from dtacheck.result import Tier

OR = "odds ratio: sqrt(lower × upper)"
LOG = "log scale: (lower + upper) / 2"


def ci(estimate=None, lower=None, upper=None, wald=True):
    return check_odds_ratio_ci(
        estimate=None if estimate is None else Reported(estimate),
        lower=None if lower is None else Reported(lower),
        upper=None if upper is None else Reported(upper),
        wald=wald,
    )


# --- An odds ratio and its Wald CI ------------------------------------------
# B = ln 2.10 = .7419, SE = .31: exp(.7419 ± 1.96 × .31) = 1.1438, 3.8556,
# printed OR 2.10 (95% CI 1.14 to 3.86).
#   sqrt(1.135 × 3.855) = 2.0918 to sqrt(1.145 × 3.865) = 2.1037,
#   and 2.10 claims [2.095, 2.105]: they meet.
#   Log reading: (1.135 + 3.855) / 2 = 2.495 to 2.505: no.
def test_wald_odds_ratio_ci_is_feasible():
    r = ci("2.10", "1.14", "3.86")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (OR,)
    assert [m.method for m in r.methods_tried] == [OR, LOG]
    assert r.reported == "2.10"
    assert r.reported_interval == "2.095 to 2.105"
    assert r.inputs_tested == ("estimate", "lower", "upper", "wald")


# OR 2.10 (1.50 to 3.86): sqrt(1.495 × 3.855) = 2.4007 to sqrt(1.505 × 3.865)
# = 2.4118, and (1.495 + 3.855) / 2 = 2.675 to 2.685: 2.10 is neither.
def test_asymmetric_ci_is_infeasible():
    r = ci("2.10", "1.50", "3.86")
    assert r.tier is Tier.INFEASIBLE
    assert r.matched == ()
    assert "Wald" in r.explanation  # an exact or profile CI is not symmetric


# --- Mixed reporting: B with its CI on the log scale -------------------------
# B = .74 (95% CI .13 to 1.35): (.125 + 1.345) / 2 = .735 to (.135 + 1.355)
# / 2 = .745, and .74 claims [.735, .745]: they meet.
#   OR reading: sqrt(.125 × 1.345) = .410 to sqrt(.135 × 1.355) = .428: no.
def test_log_odds_ratio_with_symmetric_ci_is_feasible():
    r = ci("0.74", "0.13", "1.35")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (LOG,)


# A negative B cannot be an odds ratio: only the log reading is tried.
# -.74 (-1.35 to -.13): (-1.355 - .135) / 2 = -.745 to -.735: meets.
def test_negative_values_are_read_on_the_log_scale_only():
    r = ci("-0.74", "-1.35", "-0.13")
    assert r.tier is Tier.FEASIBLE
    assert [m.method for m in r.methods_tried] == [LOG]


# --- Truncation -------------------------------------------------------------
# OR 2.10 (1.13 to 3.85): rounded, sqrt(1.135 × 3.855) = 2.0918 at most,
# below 2.095. Truncated, the limits reach 1.14 and 3.86, so up to
# sqrt(1.14 × 3.86) = 2.0977, and 2.10 truncated claims [2.10, 2.11) or,
# rounded or truncated, [2.095, 2.11): they meet only if truncated.
def test_fits_only_if_truncated():
    r = ci("2.10", "1.13", "3.85")
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert r.matched == (OR,)


# A limit printed as 0.00 may be any small positive number: the OR
# reading's lower end is 0 (sqrt(0 × upper)).
def test_lower_limit_printed_zero():
    assert ci("0.05", "0.00", "0.90").tier is Tier.FEASIBLE  # sqrt(0.005 × 0.905) = .067 at most; 0 at least


# --- Not declared Wald --------------------------------------------------------
# A profile-likelihood CI for B = .7419 is skewed: e.g. OR 2.10 (1.18 to
# 3.95), geometric midpoint sqrt(1.18 × 3.95) = 2.159, not 2.10. Honest, so
# without the declaration nothing is tested, whatever the numbers.
@pytest.mark.parametrize("values", [("2.10", "1.18", "3.95"), ("2.10", "1.14", "3.86")])
def test_without_wald_declaration_is_not_checkable(values):
    r = ci(*values, wald=False)
    assert r.tier is Tier.NOT_CHECKABLE
    assert r.inputs_tested == ()
    assert "Wald" in r.explanation


# --- Not checkable ----------------------------------------------------------
@pytest.mark.parametrize("values", [
    {},
    {"estimate": "2.10"},
    {"lower": "1.14", "upper": "3.86"},
    {"estimate": "2.10", "lower": "1.14"},
    {"estimate": "2.10", "upper": "3.86"},
])
def test_without_estimate_and_both_limits_is_not_checkable(values):
    r = ci(**values)
    assert r.tier is Tier.NOT_CHECKABLE
    assert r.inputs_tested == ()


@pytest.mark.parametrize("change, message", [
    (dict(lower=Reported("4.00")), "lower"),
    (dict(estimate=Reported("21%")), "percent"),
    (dict(upper=Reported("386%")), "percent"),
])
def test_input_errors(change, message):
    kwargs = dict(estimate=Reported("2.10"), lower=Reported("1.14"), upper=Reported("3.86"))
    kwargs.update(change)
    with pytest.raises(InputError, match=message):
        check_odds_ratio_ci(**kwargs, wald=True)


def test_experimental():
    assert ci("2.10", "1.14", "3.86").experimental is True


# =============================================================================
# Property: honest Wald CIs, OR or B, conventionally rounded, never flag
# =============================================================================
def _rounded(x: float, decimals: int, mode: str) -> str:
    return str(Decimal(x).quantize(Decimal(1).scaleb(-decimals), rounding=mode))


def test_property_honest_cis_never_flag():
    rng = np.random.default_rng(20261215)
    for _ in range(2000):
        b = float(rng.normal(0.0, 1.5))
        se = float(rng.lognormal(-1.0, 1.0))
        z = float(stats.norm.ppf(1 - (1 - float(rng.choice([0.90, 0.95, 0.99]))) / 2))
        values = [b, b - z * se, b + z * se]
        if rng.integers(2):
            values = [math.exp(v) for v in values]
        mode = rng.choice([ROUND_HALF_UP, ROUND_HALF_EVEN])
        decimals = int(rng.integers(1, 4))
        printed = [_rounded(v, decimals, mode) for v in values]
        r = ci(*printed)
        assert r.tier is Tier.FEASIBLE, (printed, b, se, z)
