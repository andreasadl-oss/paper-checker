"""One-way ANOVA from group summaries (catalogue check #13).

Question answered: does the classic one-way ANOVA, recomputed from each
group's mean, SD and size, reproduce the reported F and/or p?

Implements Heathers (2025) §4.2.3, "One-way ANOVA":

    grand mean = sum(n_i m_i) / N,  N = sum(n_i),  k groups
    MSb = SSB / (k - 1),  SSB = sum(n_i (m_i - grand mean)^2)
    MSw = SSW / (N - k),  SSW = sum((n_i - 1) sd_i^2)
    F = MSb / MSw;  p = upper tail of F(k - 1, N - k) at F

**Rounded inputs.** Every printed mean and SD stands for its rounding
interval (`dtacheck.recompute`). SSW grows with every SD, so its range
comes from the SDs' ends. SSB is N times the weighted variance of the
means, a convex function of them:

- its smallest value over the box of means is min over c of
  sum(n_i dist(c, [lo_i, hi_i])^2) (each mean as close to a common c as
  its interval allows), a convex piecewise quadratic in c, minimised
  exactly piece by piece;
- its largest value is at a corner of the box. Up to `EXACT_GROUPS`
  groups every corner is tried. Above that (2^k corners), it is bounded
  by min over c of sum(n_i (|c - mid_i| + width_i / 2)^2), the same
  spread measured from c with each mean at its farther end. The bound is
  never below the true largest value, so it leans towards feasibility.

F ranges from the smallest SSB over the largest SSW to the largest over
the smallest (unbounded if an SD may be 0), and p, which falls as F rises,
between the tails at those ends. All of this is exact rational arithmetic
up to the F tail.

**F and p together.** When F is given, p is recomputed from the F values
that both the inputs and the reported F allow (or from the inputs alone
if those do not meet, which fails on F anyway), and both must fit
(`compare_joint`).

**One method.** Only the classic (pooled-variance) ANOVA the book
describes is tried. Welch's ANOVA (R's `oneway.test` default) gives a
different F and a fractional df2; it is not tried, so a paper that used it
without saying so can be flagged. A human verifies every flag, and this
check is experimental.

This module is pure: no I/O, no LLM.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass
from fractions import Fraction
from typing import Sequence

from scipy.stats import f as f_distribution

from dtacheck.errors import InputError
from dtacheck.recompute import Claim, Method, Range, Reading, RecomputationResult, compare_joint
from dtacheck.registry import REGISTRY
from dtacheck.reported import Group, Interval, Reported, ReportedP
from dtacheck.result import Tier

__all__ = ["Group", "OneWayAnovaResult", "check_one_way_anova"]

NAME = "one-way-anova"
METHOD = "one-way ANOVA (pooled variance)"
EXACT_GROUPS = 12  # up to this many groups, every corner of the box of means is tried


@dataclass(kw_only=True)
class OneWayAnovaResult(RecomputationResult):
    pass


def _validated(i: int, group: Group) -> Group:
    where = f"group {i}"
    if isinstance(group.n, bool) or not isinstance(group.n, int):
        raise InputError(f"{where}: n must be a whole number, got {group.n!r}")
    if group.n < 2:
        raise InputError(f"{where}: n is a group size and must be at least 2, got {group.n}")
    for name, value in (("mean", group.mean), ("SD", group.sd)):
        if value.is_percent:
            raise InputError(
                f"{where}: the {name} is read as printed, without a percent sign (got {value.text!r}); "
                "enter means and SDs on the scale the paper prints them"
            )
    if group.sd.conventional().hi < 0:
        raise InputError(f"{where}: an SD cannot be negative (got {group.sd.text!r})")
    return group


def _quadratic_min(
    weights: Sequence[int], targets: Sequence[Fraction], lo: Fraction | None, hi: Fraction | None
) -> Fraction:
    """min over c in [lo, hi] of sum(w (t - c)^2); None is unbounded."""
    total = sum(weights)
    if total == 0:
        return Fraction(0)
    c = sum((w * t for w, t in zip(weights, targets)), Fraction(0)) / total
    if lo is not None:
        c = max(c, lo)
    if hi is not None:
        c = min(c, hi)
    return sum((w * (t - c) ** 2 for w, t in zip(weights, targets)), Fraction(0))


def _pieces(breaks: Sequence[Fraction]) -> list[tuple[Fraction | None, Fraction | None]]:
    """The intervals between sorted break points, unbounded at both ends."""
    ends: list[Fraction | None] = [None, *sorted(set(breaks)), None]
    return list(zip(ends, ends[1:]))


def _ssb_min(ns: Sequence[int], means: Sequence[Interval]) -> Fraction:
    """Smallest SSB: min over c of sum(n dist(c, mean interval)^2)."""
    best: Fraction | None = None
    for lo, hi in _pieces([b for m in means for b in (m.lo, m.hi)]):
        # On this piece each interval lies wholly above c, below c, or around it.
        weights, targets = [], []
        for n, m in zip(ns, means):
            if lo is not None and m.hi <= lo:  # interval below the piece
                weights.append(n)
                targets.append(m.hi)
            elif hi is not None and m.lo >= hi:  # interval above the piece
                weights.append(n)
                targets.append(m.lo)
        value = _quadratic_min(weights, targets, lo, hi)
        best = value if best is None else min(best, value)
    assert best is not None
    return best


def _ssb(ns: Sequence[int], means: Sequence[Fraction]) -> Fraction:
    total = sum(ns)
    grand = sum((n * m for n, m in zip(ns, means)), Fraction(0)) / total
    return sum((n * (m - grand) ** 2 for n, m in zip(ns, means)), Fraction(0))


def _ssb_max(ns: Sequence[int], means: Sequence[Interval]) -> Fraction:
    """Largest SSB: exact over every corner for few groups, else bounded."""
    if len(means) <= EXACT_GROUPS:
        return max(_ssb(ns, corner) for corner in itertools.product(*((m.lo, m.hi) for m in means)))
    # Bound: on each piece between midpoints, each mean's farther end from c
    # is fixed (the upper end if c is below its midpoint, else the lower).
    mids = [(m.lo + m.hi) / 2 for m in means]
    best: Fraction | None = None
    for lo, hi in _pieces(mids):
        targets = [m.hi if hi is not None and mid >= hi else m.lo for m, mid in zip(means, mids)]
        value = _quadratic_min(ns, targets, lo, hi)
        best = value if best is None else min(best, value)
    assert best is not None
    return best


@dataclass(frozen=True)
class _Anova:
    """F over the rounding intervals of the inputs, and its df."""

    f: Range
    df1: int
    df2: int


def _anova(reading: Reading, groups: Sequence[Group]) -> _Anova:
    ns = [g.n for g in groups]
    means = [reading(g.mean) for g in groups]
    sds = [reading(g.sd) for g in groups]
    df1, df2 = len(groups) - 1, sum(ns) - len(groups)
    # An SD below 0 is rounding, not data.
    ssw_lo = sum(((n - 1) * max(s.lo, Fraction(0)) ** 2 for n, s in zip(ns, sds)), Fraction(0))
    ssw_hi = sum(((n - 1) * s.hi**2 for n, s in zip(ns, sds)), Fraction(0))  # > 0: an SD's interval is never just 0
    ssb_lo, ssb_hi = _ssb_min(ns, means), _ssb_max(ns, means)
    f_lo = float(ssb_lo / df1 / (ssw_hi / df2))
    f_hi = math.inf if ssw_lo == 0 else float(ssb_hi / df1 / (ssw_lo / df2))
    return _Anova(Range(f_lo, f_hi), df1, df2)


def _narrowed(recomputed: Range, claimed: Interval) -> Range:
    """The F values both the inputs and the reported F allow; if they do
    not meet, all the inputs allow (that fails on F anyway)."""
    lo, hi = max(recomputed.lo, float(claimed.lo)), min(recomputed.hi, float(claimed.hi))
    return Range(lo, hi) if lo <= hi else recomputed


def _f_method(groups: Sequence[Group]) -> Method:
    return lambda reading: _anova(reading, groups).f


def _p_method(groups: Sequence[Group], f: Reported | None) -> Method:
    def method(reading: Reading) -> Range:
        test = _anova(reading, groups)
        values = test.f if f is None else _narrowed(test.f, reading(f))
        tail = f_distribution.sf
        return Range(float(tail(values.hi, test.df1, test.df2)), float(tail(values.lo, test.df1, test.df2)))

    return method


def check_one_way_anova(
    *, groups: Sequence[Group], f: Reported | None = None, p: ReportedP | None = None
) -> OneWayAnovaResult:
    """Does the classic one-way ANOVA, recomputed from each group's mean, SD
    and size, reproduce the reported `f` and/or `p`?

    `groups` is a sequence of `Group(mean, sd, n)`. Means, SDs and F are
    read as the intervals of true values they could have been rounded from.
    INFEASIBLE only if no values within those intervals reproduce every
    reported value under any accepted rounding; UNUSUAL_ROUNDING if they do
    only when a value was truncated; NOT_CHECKABLE with fewer than two
    groups, or when neither F nor a p claim narrower than [0, 1] is given.
    A group size below 2, a negative SD or F, or a percent value is an
    input error.

    Implements Heathers (2025) §4.2.3, One-way ANOVA.
    """
    experimental = REGISTRY[NAME].experimental
    groups = [_validated(i, g) for i, g in enumerate(groups, start=1)]
    if f is not None:
        if f.is_percent:
            raise InputError(f"an F statistic is not a percent (got {f.text!r})")
        if f.conventional().hi < 0:
            raise InputError(f"an F statistic cannot be negative (got {f.text!r})")
    if p is not None and p.conventional() == Interval(Fraction(0), Fraction(1)):
        p = None  # a claim every p meets tests nothing
    if len(groups) < 2 or (f is None and p is None):
        return OneWayAnovaResult(
            tier=Tier.NOT_CHECKABLE,
            experimental=experimental,
            explanation=(
                f"A one-way ANOVA compares at least two groups; {len(groups)} given, so nothing is tested."
                if len(groups) < 2
                else "Neither an F statistic nor a p-value that rules anything out was given, so nothing is tested."
            ),
        )

    claims: dict[str, Claim] = {}
    methods: dict[str, Method] = {}
    if f is not None:
        claims["F"], methods["F"] = f, _f_method(groups)
    if p is not None:
        claims["p"], methods["p"] = p, _p_method(groups, f)
    comparison = compare_joint(claims, {METHOD: methods})

    k, total = len(groups), sum(g.n for g in groups)
    source = f"the {k} groups' means, SDs and ns" + (
        " (p from the F values they and the reported F both allow)" if f is not None and p is not None else ""
    )
    stated = (
        f"Recomputed from {source}, F({k - 1}, {total - k}): {comparison.recomputed}; "
        f"the paper reports {comparison.reported}, which claims {comparison.reported_interval}"
    )
    explanation = {
        Tier.FEASIBLE: f"{stated}. They meet.",
        Tier.UNUSUAL_ROUNDING: f"{stated}. They meet only if a value was truncated instead of rounded.",
        Tier.INFEASIBLE: (
            f"{stated}. They do not meet under any conventional rounding or truncation "
            "(only the classic pooled-variance ANOVA is tried, not Welch's)."
        ),
    }[comparison.tier]
    return OneWayAnovaResult(
        tier=comparison.tier,
        inputs_tested=("groups", *(name.lower() for name in claims)),
        experimental=experimental,
        explanation=explanation,
        **comparison.evidence(),
    )
