"""One-way ANOVA from group summaries (catalogue check #13).

Question answered: does a one-way ANOVA, recomputed from each group's
mean, SD and size, reproduce the reported F and/or p?

Implements Heathers (2025) §4.2.3, "One-way ANOVA". Two variants are
tried, and the result is flagged only if neither fits:

    classic (pooled variance), as in the book:
        grand mean = sum(n_i m_i) / N,  N = sum(n_i),  k groups
        F = (SSB / (k - 1)) / (SSW / (N - k)),
        SSB = sum(n_i (m_i - grand mean)^2),  SSW = sum((n_i - 1) sd_i^2)
        p = upper tail of F(k - 1, N - k) at F
    Welch (unequal variances; R's `oneway.test` default), Welch (1951):
        w_i = n_i / sd_i^2,  W = sum(w_i),  m~ = sum(w_i m_i) / W
        A = sum(w_i (m_i - m~)^2) / (k - 1)
        L = sum((1 - w_i / W)^2 / (n_i - 1)),  B = 1 + 2 (k - 2) / (k^2 - 1) L
        F = A / B;  p = upper tail of F(k - 1, (k^2 - 1) / (3 L)) at F

With two groups they are Student's and Welch's two-sided t-tests (F = t^2).

**Rounded inputs.** Every printed mean and SD stands for its rounding
interval (`dtacheck.recompute`). Both F numerators are a weighted spread
of the means, S(m, v) = sum(v_i (m_i - weighted mean)^2) =
min over c of sum(v_i (m_i - c)^2), with weights v = n (classic) or w
(Welch). S never falls when a weight grows, so with the weights at their
ends:

- its smallest value over the box of means is min over c of
  sum(v_i dist(c, [lo_i, hi_i])^2) (each mean as close to a common c as
  its interval allows), a convex piecewise quadratic in c, minimised
  exactly piece by piece;
- its largest value is at a corner of the box (S is convex in m). Up to
  `EXACT_GROUPS` groups every corner is tried. Above that (2^k corners),
  it is bounded by min over c of sum(v_i (|c - mid_i| + width_i / 2)^2),
  the spread from c with each mean at its farther end. The bound is never
  below the true largest value, so it leans towards feasibility, but it
  can be loose (see issue #21), so the
  result carries the note `bound-not-exact` (a flag still holds).

SSW grows with every SD. Welch's weights w_i fall as sd_i grows; each
share w_i / W is bounded by its own weight at one end and the others' at
the other, which bounds L, B and df2 (and L is at least (k - 1)^2 / (N - k),
by Cauchy-Schwarz, so df2 stays finite). F's range comes from the ends of
its numerator and denominator taken separately, which can only widen it.
All of this is exact rational arithmetic.

p falls as F rises, but the F tail is not monotone in df2, so for Welch
its smallest and largest values over df2's range are found numerically
(a grid, then a bounded search near the best grid point) and widened by
`_DF_SLACK`. The classic df2 is a single number.

**F and p together.** When F is given, p is recomputed from the F values
that both the inputs and the reported F allow (or from the inputs alone
if those do not meet, which fails on F anyway), and each variant must fit
both (`compare_joint`).

An F test has one tail, so one- and two-sided p do not apply, and the
check takes no sidedness (`dtacheck.sidedness`).

This module is pure: no I/O, no LLM.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from typing import Callable, Sequence

import numpy as np
from scipy.optimize import minimize_scalar
from scipy.stats import f as f_distribution

from dtacheck.errors import InputError, whole_number
from dtacheck.recompute import (
    ALPHA, STALT_K, decision_error, valid_alpha, Claim, Method, Range, Reading, RecomputationResult, compare_joint, stalt, valid_stalt_k,
)
from dtacheck.registry import REGISTRY
from dtacheck.reported import Group, Interval, Reported, ReportedP
from dtacheck.result import Note, Tier

__all__ = ["Group", "OneWayAnovaResult", "check_one_way_anova"]

NAME = "one-way-anova"
CLASSIC = "classic (pooled variance)"
WELCH = "Welch (unequal variances)"
EXACT_GROUPS = 12  # up to this many groups, every corner of the box of means is tried
BOUND_NOT_EXACT = Note(
    "bound-not-exact",
    f"with more than {EXACT_GROUPS} groups the largest F is bounded, not found exactly, so the check "
    "is weaker: an F that is too large (or a p too small) may pass unflagged (a flag still holds); "
    "recompute the ANOVA from the raw data if a pass matters",
)
_DF_GRID = 33  # grid points over Welch's df2 range
_DF_SLACK = 1e-7  # relative widening of a p found by numerical search over df2


@dataclass(kw_only=True)
class OneWayAnovaResult(RecomputationResult):
    pass


def _validated(i: int, group: Group) -> Group:
    where = f"group {i}"
    whole_number(group.n, f"{where}: n", minimum=2, what="a group size")
    for name, value in (("mean", group.mean), ("SD", group.sd)):
        if value.is_percent:
            raise InputError(
                f"{where}: the {name} is read as printed, without a percent sign (got {value.text!r}); "
                "enter means and SDs on the scale the paper prints them"
            )
    if group.sd.conventional().hi < 0:
        raise InputError(f"{where}: an SD cannot be negative (got {group.sd.text!r})")
    return group


# --- The weighted spread of the means -------------------------------------------


def _quadratic_min(
    weights: Sequence[Fraction], targets: Sequence[Fraction], lo: Fraction | None, hi: Fraction | None
) -> Fraction:
    """min over c in [lo, hi] of sum(w (t - c)^2); None is unbounded."""
    total = sum(weights, Fraction(0))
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


def _spread_min(weights: Sequence[Fraction], means: Sequence[Interval]) -> Fraction:
    """Smallest weighted spread: min over c of sum(w dist(c, mean interval)^2)."""
    best: Fraction | None = None
    for lo, hi in _pieces([b for m in means for b in (m.lo, m.hi)]):
        # On this piece each interval lies wholly above c, below c, or around it.
        ws, targets = [], []
        for w, m in zip(weights, means):
            if lo is not None and m.hi <= lo:  # interval below the piece
                ws.append(w)
                targets.append(m.hi)
            elif hi is not None and m.lo >= hi:  # interval above the piece
                ws.append(w)
                targets.append(m.lo)
        value = _quadratic_min(ws, targets, lo, hi)
        best = value if best is None else min(best, value)
    assert best is not None
    return best


def _corner_max(weights: Sequence[Fraction], means: Sequence[Interval]) -> Fraction:
    """Largest weighted spread over every corner of the box of means.

    The spread is sum(w m^2) - sum(w m)^2 / W. Both sums are scaled to
    integers over a common denominator, so the 2^k corners are compared
    exactly with integer arithmetic."""
    q = [(w * m.lo**2, w * m.hi**2) for w, m in zip(weights, means)]
    r = [(w * m.lo, w * m.hi) for w, m in zip(weights, means)]
    dq = math.lcm(*(x.denominator for pair in q for x in pair))
    dr = math.lcm(*(x.denominator for pair in r for x in pair))
    total = sum(weights, Fraction(0))
    sums = [(0, 0)]
    for (q_lo, q_hi), (r_lo, r_hi) in zip(q, r):
        ends = ((int(q_lo * dq), int(r_lo * dr)), (int(q_hi * dq), int(r_hi * dr)))
        sums = [(a + qi, b + ri) for a, b in sums for qi, ri in ends]

    def key(sums: tuple[int, int]) -> int:
        """The spread times dq * dr^2 * W.numerator: an integer, same order."""
        return sums[0] * dr * dr * total.numerator - sums[1] ** 2 * total.denominator * dq

    best_q, best_r = max(sums, key=key)
    return Fraction(best_q, dq) - Fraction(best_r, dr) ** 2 / total


def _spread_max(weights: Sequence[Fraction], means: Sequence[Interval]) -> Fraction:
    """Largest weighted spread: exact over every corner for few groups, else bounded."""
    if len(means) <= EXACT_GROUPS:
        return _corner_max(weights, means)
    # Bound: on each piece between midpoints, each mean's farther end from c
    # is fixed (the upper end if c is below its midpoint, else the lower).
    mids = [(m.lo + m.hi) / 2 for m in means]
    best: Fraction | None = None
    for lo, hi in _pieces(mids):
        targets = [m.hi if hi is not None and mid >= hi else m.lo for m, mid in zip(means, mids)]
        value = _quadratic_min(weights, targets, lo, hi)
        best = value if best is None else min(best, value)
    assert best is not None
    return best


# --- The two variants ---------------------------------------------------------------


@dataclass(frozen=True)
class _Anova:
    """F and its df over the rounding intervals of the inputs."""

    f: Range
    df1: int
    df2: Range


def _sd_ends(reading: Reading, group: Group) -> tuple[Fraction, Fraction]:
    i = reading(group.sd)
    return max(i.lo, Fraction(0)), i.hi  # an SD below 0 is rounding, not data; hi > 0 always


def _classic(reading: Reading, groups: Sequence[Group]) -> _Anova:
    ns = [Fraction(g.n) for g in groups]
    means = [reading(g.mean) for g in groups]
    sds = [_sd_ends(reading, g) for g in groups]
    df1, df2 = len(groups) - 1, int(sum(ns)) - len(groups)
    ssw_lo = sum(((n - 1) * lo**2 for n, (lo, _) in zip(ns, sds)), Fraction(0))
    ssw_hi = sum(((n - 1) * hi**2 for n, (_, hi) in zip(ns, sds)), Fraction(0))
    f_lo = float(_spread_min(ns, means) / df1 / (ssw_hi / df2))
    f_hi = math.inf if ssw_lo == 0 else float(_spread_max(ns, means) / df1 / (ssw_lo / df2))
    return _Anova(Range(f_lo, f_hi), df1, Range(df2, df2))


def _welch(reading: Reading, groups: Sequence[Group]) -> _Anova:
    k, total = len(groups), sum(g.n for g in groups)
    ns = [g.n for g in groups]
    means = [reading(g.mean) for g in groups]
    sds = [_sd_ends(reading, g) for g in groups]
    w_lo = [n / hi**2 for n, (_, hi) in zip(ns, sds)]
    w_hi: list[Fraction | None] = [None if lo == 0 else n / lo**2 for n, (lo, _) in zip(ns, sds)]  # None: unbounded
    # Each share w_i / W, at its smallest and largest.
    shares = []
    for i in range(k):
        others_lo = sum((w for j, w in enumerate(w_lo) if j != i), Fraction(0))
        others_hi = [w for j, w in enumerate(w_hi) if j != i]
        finite_hi = [w for w in others_hi if w is not None]
        own_hi = w_hi[i]
        lo = Fraction(0) if len(finite_hi) < len(others_hi) else w_lo[i] / (w_lo[i] + sum(finite_hi, Fraction(0)))
        hi = Fraction(1) if own_hi is None else own_hi / (own_hi + others_lo)
        shares.append((lo, hi))
    lam_lo = sum(((1 - hi) ** 2 / (n - 1) for n, (_, hi) in zip(ns, shares)), Fraction(0))
    lam_lo = max(lam_lo, Fraction((k - 1) ** 2, total - k))  # Cauchy-Schwarz: sum(1 - share) = k - 1
    lam_hi = sum(((1 - lo) ** 2 / (n - 1) for n, (lo, _) in zip(ns, shares)), Fraction(0))
    c = Fraction(2 * (k - 2), k * k - 1)
    b_lo, b_hi = 1 + c * lam_lo, 1 + c * lam_hi
    a_lo = _spread_min(w_lo, means) / (k - 1)
    f_lo = float(a_lo / b_hi)
    if None in w_hi:
        f_hi = math.inf
    else:
        f_hi = float(_spread_max([w for w in w_hi if w is not None], means) / (k - 1) / b_lo)
    df2 = Range(float(Fraction(k * k - 1, 3) / lam_hi), float(Fraction(k * k - 1, 3) / lam_lo))
    return _Anova(Range(f_lo, f_hi), k - 1, df2)


_VARIANTS: dict[str, Callable[[Reading, Sequence[Group]], _Anova]] = {CLASSIC: _classic, WELCH: _welch}


# --- p from F --------------------------------------------------------------------------


def _tail_extreme(f: float, df1: int, df2: Range, largest: bool) -> float:
    """The smallest or largest F tail at `f` over df2's range, found by a
    grid and a bounded search (the tail is not monotone in df2), widened by
    `_DF_SLACK` towards the outside."""
    if df2.lo == df2.hi:
        return float(f_distribution.sf(f, df1, df2.lo))
    sign = -1.0 if largest else 1.0

    def objective(d: float) -> float:
        return sign * float(f_distribution.sf(f, df1, d))

    grid = np.geomspace(df2.lo, df2.hi, _DF_GRID)
    values = [objective(float(d)) for d in grid]
    i = int(np.argmin(values))
    best = values[i]
    found = minimize_scalar(
        objective, bounds=(float(grid[max(i - 1, 0)]), float(grid[min(i + 1, _DF_GRID - 1)])), method="bounded"
    )
    best = min(best, float(found.fun))
    tail = sign * best
    return min(1.0, tail * (1 + _DF_SLACK)) if largest else tail * (1 - _DF_SLACK)


def _narrowed(recomputed: Range, claimed: Interval) -> Range:
    """The F values both the inputs and the reported F allow; if they do
    not meet, all the inputs allow (that fails on F anyway)."""
    lo, hi = max(recomputed.lo, float(claimed.lo)), min(recomputed.hi, float(claimed.hi))
    return Range(lo, hi) if lo <= hi else recomputed


def _f_method(variant: str, groups: Sequence[Group]) -> Method:
    return lambda reading: _VARIANTS[variant](reading, groups).f


def _p_method(variant: str, groups: Sequence[Group], f: Reported | None) -> Method:
    def method(reading: Reading) -> Range:
        test = _VARIANTS[variant](reading, groups)
        values = test.f if f is None else _narrowed(test.f, reading(f))
        return Range(
            _tail_extreme(values.hi, test.df1, test.df2, largest=False),
            _tail_extreme(values.lo, test.df1, test.df2, largest=True),
        )

    return method


def check_one_way_anova(
    *, groups: Sequence[Group], f: Reported | None = None, p: ReportedP | None = None, stalt_k: int = STALT_K, alpha: Fraction | float | str = ALPHA
) -> OneWayAnovaResult:
    """Does a one-way ANOVA (classic or Welch), recomputed from each group's
    mean, SD and size, reproduce the reported `f` and/or `p`?

    `groups` is a sequence of `Group(mean, sd, n)`. Means, SDs and F are
    read as the intervals of true values they could have been rounded from.
    INFEASIBLE only if no variant, with values within those intervals,
    reproduces every reported value under any accepted rounding;
    UNUSUAL_ROUNDING if one does only when a value was truncated;
    NOT_CHECKABLE with fewer than two groups, or when neither F nor a p
    claim narrower than [0, 1] is given. A group size below 2, a negative
    SD or F, or a percent value is an input error.

    Implements Heathers (2025) §4.2.3, One-way ANOVA.
    """
    experimental = REGISTRY[NAME].experimental
    stalt_k, alpha = valid_stalt_k(stalt_k), valid_alpha(alpha)
    p = p.at_alpha(alpha) if p is not None else None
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
    if f is not None:
        claims["F"] = f
    if p is not None:
        claims["p"] = p
    variants: dict[str, dict[str, Method]] = {}
    for variant in _VARIANTS:
        methods: dict[str, Method] = {}
        if f is not None:
            methods["F"] = _f_method(variant, groups)
        if p is not None:
            methods["p"] = _p_method(variant, groups, f)
        variants[variant] = methods
    comparison = compare_joint(claims, variants)

    k = len(groups)
    what = " and ".join(claims)
    names = ", ".join(m.method for m in comparison.methods_tried)
    source = f"the {k} groups' means, SDs and ns" + (
        " (p from the F values they and the reported F both allow)" if f is not None and p is not None else ""
    )
    stated = (
        f"Recomputed from {source}, over both variants: {comparison.recomputed}; "
        f"the paper reports {comparison.reported}, which claims {comparison.reported_interval}"
    )
    explanation = {
        Tier.FEASIBLE: f"{stated}. Reproduced by: {', '.join(comparison.matched)}.",
        Tier.UNUSUAL_ROUNDING: (
            f"{stated}. Reproduced only if a value was truncated instead of rounded, "
            f"by: {', '.join(comparison.matched)}."
        ),
        Tier.INFEASIBLE: (
            f"{stated}. No variant tried ({names}) reproduces the reported {what} "
            "under any conventional rounding or truncation."
        ),
    }[comparison.tier]
    gap, p_notes = stalt(p, comparison.readings(), stalt_k)
    p_notes += decision_error(p, comparison.readings(), alpha)
    return OneWayAnovaResult(
        tier=comparison.tier,
        inputs_tested=("groups", *(name.lower() for name in claims)),
        experimental=experimental,
        explanation=explanation,
        notes=((BOUND_NOT_EXACT,) if k > EXACT_GROUPS else ()) + p_notes,
        threshold_gap=gap,
        **comparison.evidence(),
    )
