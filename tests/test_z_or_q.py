"""Tests for the Z and Q statistics against p (catalogue check #12).

Implements Heathers (2025) §4.2.7, "Other recalculable statistics" (p. 20):
"the most popular examples being the Q-value (pFDR) and good old-fashioned
Z scores", read together with §4.3 (p. 20), where StatCheck "recalculates
t, F, χ2, Z and Q values relative to their presented p-values and degrees
of freedom". §4.2.7 has no worked example, so every example below is
hand-worked, with its arithmetic in the comment. The book's "(pFDR)" gloss
is a possible slip: see docs/book-errata.md, entry 10.

    Z: p = 2 * (1 - Phi(|Z|)) two-sided, 1 - Phi(|Z|) one-sided
       (R: 2 * pnorm(abs(z), lower.tail = FALSE))
    Q: p = upper tail of chi-squared(df) at Q, as Cochran's Q
       (R: pchisq(q, df, lower.tail = FALSE)); with df = 2 the tail has the
       closed form exp(-Q / 2), which the Q examples use.

A printed statistic stands for its rounding interval, and both tails fall
as the statistic rises, so the interval of p runs from the tail at the top
of the statistic's interval to the tail at the bottom. Values below were
computed with SciPy (scipy.stats.norm.sf, scipy.stats.chi2.sf).
"""

from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal

import numpy as np
import pytest

from dtacheck.checks.z_or_q import check_z_or_q
from dtacheck.errors import InputError
from dtacheck.recompute import Fit
from dtacheck.reported import Reported, ReportedP
from dtacheck.result import Tier


def z_or_q(*, z: str | None = None, q: str | None = None, df: int | None = None, p: str | None = None):
    return check_z_or_q(
        z=None if z is None else Reported(z),
        q=None if q is None else Reported(q),
        df=df,
        p=None if p is None else ReportedP(p),
    )


# --- Z: two-sided and one-sided ------------------------------------------------
# Z = 2.10 stands for |Z| in [2.095, 2.105]:
#   two-sided p = 2 tail: [2 * .0176457, 2 * .0180855] = [.035291, .036171]
#   one-sided p = tail:   [.017646, .018085]
# "p = .036" claims [.0355, .0365]: only the two-sided reading meets it.
def test_z_two_sided_only():
    r = z_or_q(z="2.10", p="= .036")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == ("Z two-sided",)
    assert [(m.method, m.fit) for m in r.methods_tried] == [
        ("Z two-sided", Fit.ROUNDED),
        ("Z one-sided", Fit.NONE),
    ]
    assert r.methods_tried[0].recomputed == "0.03529 to 0.03618"
    assert r.inputs_tested == ("z", "p")


# "p = .018" claims [.0175, .0185]: only the one-sided reading meets it.
def test_z_one_sided_only():
    r = z_or_q(z="2.10", p="= .018")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == ("Z one-sided",)
    assert r.methods_tried[1].recomputed == "0.01764 to 0.01809"


# The sign of Z only says which AUC (or group) came first: "-2.10" reads as
# 2.10, and the typographic minus is accepted.
@pytest.mark.parametrize("z", ["-2.10", "−2.10", "+2.10"])
def test_z_sign_is_ignored(z):
    r = z_or_q(z=z, p="= .036")
    assert r.tier is Tier.FEASIBLE
    assert r.reported == "= .036"


# Z = 1.96, the textbook value: |Z| in [1.955, 1.965] gives two-sided p in
# [.049414, .050583], so "p = .05" ([.045, .055]) and "p < .05" ([0, .05])
# both fit; one-sided p in [.024707, .025292], so "p = .025" fits too.
@pytest.mark.parametrize("p", ["= .05", "< .05", "= .050", "= .025"])
def test_z_196(p):
    assert z_or_q(z="1.96", p=p).tier is Tier.FEASIBLE


# Z = 3.50: |Z| in [3.495, 3.505], two-sided p in [.000457, .000474]:
# "< .001" fits, "= .000" ([0, .0005]) fits.
@pytest.mark.parametrize("p", ["< .001", "= .000"])
def test_z_tiny_p(p):
    assert z_or_q(z="3.50", p=p).tier is Tier.FEASIBLE


# "p = .010" ([.0095, .0105]) is below both readings; truncated, [.010,
# .011), it is too. Infeasible, with both ranges shown next to the claim.
def test_z_infeasible():
    r = z_or_q(z="2.10", p="= .010")
    assert r.tier is Tier.INFEASIBLE
    assert r.matched == ()
    assert r.reported_interval == "0.0095 to 0.0105"
    assert r.recomputed == "0.01764 to 0.03618"
    # The explanation names each reading's range, not one span over both.
    assert "0.03529 to 0.03618 two-sided, 0.01764 to 0.01809 one-sided" in r.explanation


# "p = .03" claims [.025, .035] rounded: the two-sided low end .035291 is
# just above it, the one-sided range far below. Truncated, "= .03" claims
# [.03, .04), which the two-sided range meets: p = .0353 cut to two
# decimals is .03. Unusual rounding (tier 2), not a flag.
def test_z_truncated_p_is_tier_two():
    r = z_or_q(z="2.10", p="= .03")
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert r.matched == ("Z two-sided",)
    assert r.methods_tried[0].fit is Fit.TRUNCATED


# Z printed "0" stands for [-0.5, 0.5], i.e. |Z| in [0, 0.5]: two-sided p in
# [.617, 1], one-sided [.3085, .5]. "p = .80" fits. "p = .20" fits only if
# truncated: Z = 0.83 truncates to "0" and gives one-sided p = .2033, which
# truncates to ".20" (truncated Z, |Z| in [0, 1), reaches one-sided p down
# to .1587). Tier 2. "p = .10" ([.095, .105], truncated [.10, .11)) is
# below .1587 either way: tier 1.
def test_z_rounded_to_zero():
    assert z_or_q(z="0", p="= .80").tier is Tier.FEASIBLE
    assert z_or_q(z="0", p="= .20").tier is Tier.UNUSUAL_ROUNDING
    assert z_or_q(z="0", p="= .10").tier is Tier.INFEASIBLE


# --- Q: upper tail of chi-squared(df) ---------------------------------------------
# Q(2) = 6.00 stands for [5.995, 6.005]; p = exp(-Q/2) over that interval is
# [exp(-3.0025), exp(-2.9975)] = [.049663, .049912].
#   "= .050" ([.0495, .0505]): fits.  "< .05": fits.
#   "= .049" ([.0485, .0495]): no; truncated [.049, .050): yes -> tier 2.
#   "= .060" ([.0595, .0605]): no; truncated [.060, .061): no -> tier 1.
#   "n.s." ([.05, 1]): no -> tier 1.
@pytest.mark.parametrize("p, tier", [
    ("= .050", Tier.FEASIBLE),
    ("< .05", Tier.FEASIBLE),
    ("= .049", Tier.UNUSUAL_ROUNDING),
    ("= .060", Tier.INFEASIBLE),
    ("n.s.", Tier.INFEASIBLE),
])
def test_q_df_two(p, tier):
    assert z_or_q(q="6.00", df=2, p=p).tier is tier


def test_q_evidence():
    r = z_or_q(q="6.00", df=2, p="= .050")
    assert r.matched == ("Q upper tail",)
    assert r.recomputed == "0.04966 to 0.04992"
    assert r.inputs_tested == ("q", "df", "p")
    assert "Q(2) = 6.00" in r.explanation


# The df matters: Q = 6.00 with df = 5 has p near .31, so ".050" is
# infeasible there. And Q(5) = 11.07 ([11.065, 11.075], p in [.049913,
# .050106]) is the 5% critical value: "= .05" fits.
def test_q_uses_the_given_df():
    assert z_or_q(q="6.00", df=5, p="= .050").tier is Tier.INFEASIBLE
    assert z_or_q(q="11.07", df=5, p="= .05").tier is Tier.FEASIBLE


# With one df, Q = Z^2: Q(1) = 3.841 ([3.8405, 3.8415]) gives p in
# [.049999, .050029], which "= .0500" ([.04995, .05005]) meets.
def test_q_with_one_df_is_z_squared():
    assert z_or_q(q="3.841", df=1, p="= .0500").tier is Tier.FEASIBLE


# --- Not checkable -------------------------------------------------------------------
# No statistic, no p, or a p claim every p meets: nothing is tested.
@pytest.mark.parametrize("kwargs", [
    dict(p="= .05"),
    dict(),
    dict(z="2.10"),
    dict(q="6.00", df=2),
    dict(z="2.10", p="> 0"),
])
def test_not_checkable(kwargs):
    r = z_or_q(**kwargs)
    assert r.tier is Tier.NOT_CHECKABLE
    assert r.inputs_tested == ()
    assert r.explanation


# --- Input errors -----------------------------------------------------------------------
@pytest.mark.parametrize("kwargs, message", [
    (dict(z="2.10", q="6.00", df=2, p="= .05"), "either"),
    (dict(q="6.00", p="= .05"), "df"),
    (dict(z="2.10", df=2, p="= .05"), "df"),
    (dict(q="6.00", df=0, p="= .05"), "at least 1"),
    (dict(q="6.00", df=True, p="= .05"), "whole number"),
    (dict(q="6.00", df=2.0, p="= .05"), "whole number"),
    (dict(q="-1.5", df=2, p="= .05"), "negative"),
    (dict(q="6%", df=2, p="= .05"), "percent"),
    (dict(z="2.1%", p="= .05"), "percent"),
])
def test_input_errors(kwargs, message):
    with pytest.raises(InputError, match=message):
        z_or_q(**kwargs)


def test_experimental():
    assert z_or_q(z="2.10", p="= .036").experimental is True


# =============================================================================
# Property: honest Z / Q and p, conventionally rounded, never flag
# =============================================================================
def _rounded(x: float, decimals: int, mode: str) -> str:
    return str(Decimal(x).quantize(Decimal(1).scaleb(-decimals), rounding=mode))


def _printed_p(p: float, rng: np.random.Generator) -> str:
    """p as a paper might print it, honestly, in one of the accepted forms."""
    rounded = _rounded(p, int(rng.integers(1, 5)), rng.choice([ROUND_HALF_UP, ROUND_HALF_EVEN]))
    forms = [f"= {rounded}", f"p = {rounded}", f"≤ {rounded}", f">= {rounded}"]
    below = [t for t in ("0.001", "0.01", "0.05") if p < float(t)]
    if below:
        forms.append(f"< {below[0]}")
    if p >= 0.05:
        forms += ["n.s.", "> .05"]
    return forms[int(rng.integers(len(forms)))]


def _vacuous(p_text: str) -> bool:
    """The claim allows every p: ">= 0.000" (a tiny p rounded to zero) or
    "≤ 1.0" (a p near 1 rounded up)."""
    return ReportedP(p_text).conventional() == ReportedP("<= 1").conventional()


def test_property_honest_z_and_p_never_flag():
    from scipy import stats

    rng = np.random.default_rng(20261215)
    for _ in range(1500):
        # A Z test from data: a difference in means over its known SE.
        n1, n2 = (int(x) for x in rng.integers(5, 200, size=2))
        effect = rng.choice([0.0, 0.2, 0.5, 1.5])
        a, b = rng.normal(effect, 1.0, size=n1), rng.normal(0.0, 1.0, size=n2)
        z = float((a.mean() - b.mean()) / np.sqrt(1 / n1 + 1 / n2))
        tails = int(rng.choice([1, 2]))
        p = tails * float(stats.norm.sf(abs(z)))
        z_text = _rounded(z, int(rng.integers(0, 4)), rng.choice([ROUND_HALF_UP, ROUND_HALF_EVEN]))
        p_text = _printed_p(p, rng)
        r = check_z_or_q(z=Reported(z_text), p=ReportedP(p_text))
        expected = Tier.NOT_CHECKABLE if _vacuous(p_text) else Tier.FEASIBLE
        assert r.tier is expected, (z, p, z_text, p_text, tails)


def test_property_honest_q_and_p_never_flag():
    from scipy import stats

    rng = np.random.default_rng(20261216)
    for _ in range(1500):
        # Cochran's Q of k study estimates with their SEs: df = k - 1.
        k = int(rng.integers(2, 30))
        se = rng.uniform(0.05, 1.0, size=k)
        tau = rng.choice([0.0, 0.1, 0.5])
        y = rng.normal(0.0, np.sqrt(se**2 + tau**2))
        w = 1 / se**2
        q = float(np.sum(w * (y - np.sum(w * y) / np.sum(w)) ** 2))
        p = float(stats.chi2.sf(q, k - 1))
        q_text = _rounded(q, int(rng.integers(0, 4)), rng.choice([ROUND_HALF_UP, ROUND_HALF_EVEN]))
        p_text = _printed_p(p, rng)
        r = check_z_or_q(q=Reported(q_text), df=k - 1, p=ReportedP(p_text))
        expected = Tier.NOT_CHECKABLE if _vacuous(p_text) else Tier.FEASIBLE
        assert r.tier is expected, (q, p, q_text, p_text, k)
