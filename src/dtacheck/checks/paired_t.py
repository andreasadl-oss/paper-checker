"""Paired (within-subjects) t-test with implied correlation (catalogue check #17).

Question answered: is there a correlation between the two measurements,
between -1 and 1, that makes the reported means, SDs and n give the
reported t and/or p?

Implements Heathers (2025) §4.2.2, "Within-subjects t-tests", adapted from
Jané et al. (2024). For n participants measured twice, the mean of the
differences is the difference in means, d = mean2 - mean1, and

    sd_diff^2 = sd1^2 + sd2^2 - 2 r sd1 sd2,   t = d / (sd_diff / sqrt(n)),   df = n - 1

where r is the correlation between the measurements, which papers rarely
print. A reported t (or the t a reported p implies) fixes r:

    r = (t^2 (sd1^2 + sd2^2) - n d^2) / (2 t^2 sd1 sd2)

and a correlation outside [-1, 1] is impossible.

**Variants.** A p is read two-sided and one-sided; with t alone sidedness is
untested and one variant ("paired t") is tried. As in independent-t, a
one-sided p is the tail in the data's direction, so at most .5, and the
sign of t is ignored.

**Tier.** Every printed value stands for its rounding interval
(`dtacheck.recompute`). Over r in [-1, 1], sd_diff runs from |sd1 - sd2|
to sd1 + sd2, so the inputs allow |t| from the smallest |d| over the largest
sd1 + sd2 to the largest |d| over the smallest |sd1 - sd2|, and p follows
(`compare_joint`, with p recomputed from the |t| that both the inputs and
a reported t allow). A variant fits exactly when the correlations it implies
meet [-1, 1], so the result is INFEASIBLE only if, for every variant, the
whole implied range lies outside [-1, 1].

**Evidence.** For each variant, the range of r implied by the reported t
and/or p and the inputs under conventional rounding. r falls as |d| rises
and as |t| falls. Over the SDs it peaks at a corner of their box and
bottoms out at a corner or where sd2^2 = sd1^2 - n d^2 / t^2 (or the same
with the SDs swapped) on an edge: there are no interior critical points
while n d^2 / t^2 > 0.

This module is pure: no I/O, no LLM.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from itertools import product

from scipy.stats import t as t_distribution

from dtacheck.checks._t_tests import TAILS, Unsigned, abs_difference, narrowed, p_range, t_range
from dtacheck.errors import InputError
from dtacheck.recompute import Claim, Method, Range, Reading, RecomputationResult, compare_joint
from dtacheck.registry import REGISTRY
from dtacheck.reported import Interval, Reported, ReportedP
from dtacheck.result import Tier

__all__ = ["ImpliedCorrelation", "PairedTResult", "check_paired_t"]

NAME = "paired-t"
SUMMARY_INPUTS = ("mean1", "sd1", "mean2", "sd2", "n")
T_ALONE = "paired t"  # the one variant tried when no p is given
NO_T = "none"  # a variant under which no |t| gives the reported values


@dataclass(frozen=True)
class ImpliedCorrelation:
    """The correlations between the two measurements that one variant of
    the reported t and/or p implies, under conventional rounding."""

    variant: str
    r: str  # "lo to hi", rounded outwards, or "none"

    def __str__(self) -> str:
        return f"{self.variant}: r {self.r}"


@dataclass(kw_only=True)
class PairedTResult(RecomputationResult):
    implied_correlation: tuple[ImpliedCorrelation, ...] = ()


@dataclass(frozen=True)
class _Pair:
    """The two measurements' printed means and SDs, and n."""

    mean1: Reported
    sd1: Reported
    mean2: Reported
    sd2: Reported
    n: int

    def sds(self, reading: Reading) -> tuple[tuple[Fraction, Fraction], tuple[Fraction, Fraction]]:
        def one(sd: Reported) -> tuple[Fraction, Fraction]:
            i = reading(sd)
            return max(i.lo, Fraction(0)), i.hi  # an SD below 0 is rounding, not data

        return one(self.sd1), one(self.sd2)

    def t_values(self, reading: Reading) -> Range:
        """|t| over the inputs' intervals and every r in [-1, 1]."""
        (a1, b1), (a2, b2) = self.sds(reading)
        gap = max(Fraction(0), a1 - b2, a2 - b1)  # the smallest |sd1 - sd2|
        se2 = (gap * gap / self.n, (b1 + b2) ** 2 / self.n)
        return t_range(abs_difference(reading, self.mean1, self.mean2), se2)


def _n(value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise InputError(f"n must be a whole number, got {value!r}")
    if value < 2:
        raise InputError(f"n is the number of pairs and must be at least 2 for a t-test, got {value}")
    return value


def _not_percent(name: str, value: Reported) -> Reported:
    if value.is_percent:
        raise InputError(
            f"{name} is read as printed, without a percent sign (got {value.text!r}); "
            "enter means and SDs on the scale the paper prints them"
        )
    return value


def _p_method(pair: _Pair, tails: int, t: Reported | None) -> Method:
    df = Range(pair.n - 1, pair.n - 1)

    def method(reading: Reading) -> Range:
        t_values = pair.t_values(reading)
        if t is not None:
            t_values = narrowed(t_values, reading(t))
        return p_range(t_values, df, tails)

    return method


# --- Implied correlation (evidence) -------------------------------------------------
def _claimed_t(t: Reported | None, p: ReportedP | None, tails: int | None, df: int) -> Range | None:
    """The |t| values the reported t and p allow together under one variant,
    or None if there are none."""
    lo, hi = 0.0, math.inf
    if t is not None:
        i = t.conventional()
        lo, hi = max(lo, float(i.lo)), float(i.hi)
    if p is not None and tails is not None:
        i = p.conventional()
        tail_lo, tail_hi = float(i.lo) / tails, min(float(i.hi) / tails, 0.5)
        if tail_lo > tail_hi:
            return None  # a one-sided p above .5
        lo = max(lo, float(t_distribution.isf(tail_hi, df)))
        hi = min(hi, float(t_distribution.isf(tail_lo, df)))  # isf(0) is infinity
    return Range(lo, hi) if lo <= hi else None


def _r(s1: float, s2: float, k: float, at_pole: float) -> float:
    """r = (s1^2 + s2^2 - k) / (2 s1 s2), with k = n d^2 / t^2. Where an SD is
    0 the value is unbounded; `at_pole` is used if its sign is not decided."""
    if math.isinf(k):
        return -math.inf
    num, den = s1 * s1 + s2 * s2 - k, 2 * s1 * s2
    if den == 0:
        return math.copysign(math.inf, num) if num != 0 else at_pole
    return num / den


def _implied_r(pair: _Pair, t: Range) -> Range:
    """The correlations the |t| values imply over the inputs' conventional
    rounding intervals (see the module docstring)."""
    d = abs_difference(Reported.conventional, pair.mean1, pair.mean2)
    d_lo, d_hi = float(d[0]), float(d[1])
    (a1, b1), (a2, b2) = ((float(lo), float(hi)) for lo, hi in pair.sds(Reported.conventional))
    n = pair.n
    k_lo = 0.0 if math.isinf(t.hi) else n * d_lo * d_lo / (t.hi * t.hi)
    k_hi = n * d_hi * d_hi / (t.lo * t.lo) if t.lo > 0 else (math.inf if d_hi > 0 else 0.0)
    corners = list(product((a1, b1), (a2, b2)))
    hi = max(_r(s1, s2, k_lo, math.inf) for s1, s2 in corners)
    candidates = [_r(s1, s2, k_hi, -math.inf) for s1, s2 in corners]
    if not math.isinf(k_hi):
        for fixed, (other_lo, other_hi) in ((a1, (a2, b2)), (b1, (a2, b2)), (a2, (a1, b1)), (b2, (a1, b1))):
            if fixed * fixed > k_hi:
                other = math.sqrt(fixed * fixed - k_hi)
                if other_lo <= other <= other_hi:
                    candidates.append(_r(fixed, other, k_hi, -math.inf))
    return Range(min(candidates), hi)


def _r_text(r: Range) -> str:
    """The range rounded outwards, with more digits where 4 would put an
    impossible bound on the possible side of -1 or 1 ("1.000" for 1.0004)."""
    for digits in range(4, 16):
        text = r.shown(digits)
        lo, hi = (float(x) for x in text.split(" to "))
        if not (r.lo > 1 >= lo or r.hi < -1 <= hi):
            return text
    return text


def _implied(
    pair: _Pair, variant: str, tails: int | None, t: Reported | None, p: ReportedP | None
) -> ImpliedCorrelation:
    t_values = _claimed_t(t, p, tails, pair.n - 1)
    return ImpliedCorrelation(variant, NO_T if t_values is None else _r_text(_implied_r(pair, t_values)))


def check_paired_t(
    *,
    mean1: Reported,
    sd1: Reported,
    mean2: Reported,
    sd2: Reported,
    n: int,
    t: Reported | None = None,
    p: ReportedP | None = None,
) -> PairedTResult:
    """Is there a correlation between the two measurements, in [-1, 1],
    that makes a paired t-test on these means, SDs and n give the reported
    `t` and/or `p`, read one- or two-sided?

    Means, SDs and t are read as the intervals of true values they could
    have been rounded from; the sign of t is ignored. INFEASIBLE only if
    every variant implies a correlation outside [-1, 1] under any accepted
    rounding; UNUSUAL_ROUNDING if one fits only when a value was truncated;
    NOT_CHECKABLE when neither t nor a p claim narrower than [0, 1] is
    given. The evidence gives the implied correlation range of each
    variant. n below 2, a negative SD or a percent value is an input error.

    Implements Heathers (2025) §4.2.2, Within-subjects t-tests.
    """
    experimental = REGISTRY[NAME].experimental
    pair = _Pair(
        _not_percent("mean1", mean1), _not_percent("sd1", sd1),
        _not_percent("mean2", mean2), _not_percent("sd2", sd2), _n(n),
    )
    for name, sd in (("sd1", sd1), ("sd2", sd2)):
        if sd.conventional().hi < 0:
            raise InputError(f"{name} is an SD and cannot be negative (got {sd.text!r})")
    if t is not None:
        _not_percent("t", t)
    if p is not None and p.conventional() == Interval(Fraction(0), Fraction(1)):
        p = None  # a claim every p meets tests nothing
    if t is None and p is None:
        return PairedTResult(
            tier=Tier.NOT_CHECKABLE,
            experimental=experimental,
            explanation="Neither a t statistic nor a p-value that rules anything out was given, so nothing is tested.",
        )

    unsigned_t: Reported | None = None
    claims: dict[str, Claim] = {}
    if t is not None:
        unsigned_t = t.unsigned()
        claims["t"] = Unsigned(t.text, unsigned_t)
    if p is not None:
        claims["p"] = p
    sides: dict[str, int | None] = {T_ALONE: None} if p is None else dict(TAILS)  # t alone: sidedness untested
    variants: dict[str, dict[str, Method]] = {}
    for side, tails in sides.items():
        methods: dict[str, Method] = {}
        if t is not None:
            methods["t"] = pair.t_values
        if tails is not None:
            methods["p"] = _p_method(pair, tails, unsigned_t)
        variants[side] = methods
    comparison = compare_joint(claims, variants)
    implied = tuple(_implied(pair, side, tails, unsigned_t, p) for side, tails in sides.items())
    tested = tuple(claims)

    what = " and ".join(tested)
    names = ", ".join(m.method for m in comparison.methods_tried)
    stated = (
        f"Recomputed from the means, SDs and n, over every correlation from -1 to 1 between the "
        f"two measurements: {comparison.recomputed}; the paper reports {comparison.reported}, "
        f"which claims {comparison.reported_interval}"
        + (" (t compared without its sign)" if t is not None else "")
        + ". Implied correlation: "
        + "; ".join(map(str, implied))
        + (f' ("{NO_T}": no t gives the reported values in that variant)' if any(i.r == NO_T for i in implied) else "")
    )
    explanation = {
        Tier.FEASIBLE: f"{stated}. Reproduced by: {', '.join(comparison.matched)}.",
        Tier.UNUSUAL_ROUNDING: (
            f"{stated}. A correlation in [-1, 1] fits only if a value was truncated instead of "
            f"rounded, by: {', '.join(comparison.matched)}."
        ),
        Tier.INFEASIBLE: (
            f"{stated}. Every variant tried ({names}) needs a correlation outside [-1, 1] to "
            f"reproduce the reported {what}, under any conventional rounding or truncation."
        ),
    }[comparison.tier]
    return PairedTResult(
        tier=comparison.tier,
        inputs_tested=SUMMARY_INPUTS + tested,
        experimental=experimental,
        explanation=explanation,
        implied_correlation=implied,
        **comparison.evidence(),
    )
