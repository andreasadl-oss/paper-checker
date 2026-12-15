"""Z and Q statistics against p (catalogue check #12).

Question answered: does the reported p-value follow from the reported Z
statistic (e.g. a DeLong comparison of two AUCs), or from the reported Q
statistic and its degrees of freedom (e.g. Cochran's Q for heterogeneity)?

Implements Heathers (2025) §4.2.7, "Other recalculable statistics": Z and Q
values are "trivial to re-calculate" from where they are cited. §4.3 names
what StatCheck does with them: it "recalculates t, F, χ2, Z and Q values
relative to their presented p-values and degrees of freedom". So Q here is
a test statistic with df, compared as χ²(df), as StatCheck does. The
book's gloss "Q-value (pFDR)" names a different thing, a false-discovery
q-value, which cannot be recomputed from one value and needs every p in
the family; that is catalogue check A2 (see docs/book-errata.md, entry 10).

    Z: p = 2 tail(|Z|) two-sided, tail(|Z|) one-sided, tail = 1 - Phi
    Q: p = upper tail of chi-squared(df) at Q (one method)

The sign of Z is ignored: it only says which AUC or group came first. A
one-sided p is read as the tail in the direction of the data, so it is at
most .5, as in the t-test checks. Both tails fall as the statistic rises,
so the printed statistic's rounding interval [lo, hi] gives the p interval
[tail(hi), tail(lo)], which is compared with the claim the printed p makes
(`dtacheck.reported.ReportedP`, `dtacheck.recompute`). Z is flagged only if
neither the two- nor the one-sided reading fits.

This module is pure: no I/O, no LLM.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Callable

from scipy.stats import chi2 as chi2_distribution
from scipy.stats import norm

from dtacheck.errors import InputError
from dtacheck.recompute import Method, Range, Reading, RecomputationResult, compare, monotone_range
from dtacheck.registry import REGISTRY
from dtacheck.reported import Interval, Reported, ReportedP
from dtacheck.result import Tier

__all__ = ["ZOrQResult", "check_z_or_q"]

NAME = "z-or-q"
Z_SIDES = {"two-sided": 2, "one-sided": 1}  # p is this many times the upper tail at |Z|
Q_METHOD = "Q upper tail"


@dataclass(kw_only=True)
class ZOrQResult(RecomputationResult):
    pass


def _not_percent(name: str, value: Reported) -> None:
    if value.is_percent:
        raise InputError(f"a {name} statistic is not a percent (got {value.text!r})")


def _tail_range(value: Reported, tail: Callable[[float], float]) -> Method:
    """p over the printed statistic's interval (below 0 is rounding, not data)."""

    def method(reading: Reading) -> Range:
        interval = reading(value)
        lo = max(interval.lo, Fraction(0))
        return monotone_range(tail, Interval(lo, max(interval.hi, lo)))

    return method


def check_z_or_q(
    *,
    z: Reported | None = None,
    q: Reported | None = None,
    df: int | None = None,
    p: ReportedP | None = None,
) -> ZOrQResult:
    """Does the reported `p` follow from `z`, or from `q` with `df` degrees
    of freedom?

    Give either `z` or `q` (with `df`), as printed. Z is tried two- and
    one-sided, and its sign is ignored; Q is read as the upper tail of
    chi-squared(df). Each printed value is read as the interval it could
    have been rounded from, and `p` as the claim it makes ("= .032",
    "< .001", "= .000", "n.s.", ...). INFEASIBLE only if no reading fits
    under any accepted rounding; UNUSUAL_ROUNDING if one fits only when a
    value was truncated; NOT_CHECKABLE when no statistic or no p is given,
    or the p claim allows every p. Both `z` and `q`, `q` without `df`,
    `df` with `z`, a df below 1, a negative Q or a percent statistic is an
    input error.

    Implements Heathers (2025) §4.2.7, Other recalculable statistics.
    """
    experimental = REGISTRY[NAME].experimental
    if z is not None and q is not None:
        raise InputError("give either a Z or a Q statistic, not both")
    if z is not None:
        if df is not None:
            raise InputError("a Z statistic has no df; give df only with Q")
        _not_percent("Z", z)
    if q is not None:
        if df is None:
            raise InputError("a Q statistic needs its df (degrees of freedom)")
        _not_percent("Q", q)
        if q.conventional().hi < 0:
            raise InputError(f"a Q statistic cannot be negative (got {q.text!r})")
    if df is not None:
        if isinstance(df, bool) or not isinstance(df, int):
            raise InputError(f"df must be a whole number, got {df!r}")
        if df < 1:
            raise InputError(f"df is a degrees-of-freedom count and must be at least 1, got {df}")

    missing = None
    if z is None and q is None:
        missing = "No Z or Q statistic was given, so nothing is tested."
    elif p is None:
        missing = "No p-value was given, so nothing is tested."
    elif p.conventional() == Interval(Fraction(0), Fraction(1)):
        missing = f"The p-value {p.text!r} allows every p from 0 to 1, so nothing is tested."
    if missing is not None:
        return ZOrQResult(tier=Tier.NOT_CHECKABLE, experimental=experimental, explanation=missing)
    assert p is not None

    methods: dict[str, Method]
    inputs: tuple[str, ...]
    if z is not None:
        unsigned = z.unsigned()

        def z_tail(tails: int) -> Callable[[float], float]:
            return lambda x: tails * float(norm.sf(x))

        methods = {f"Z {side}": _tail_range(unsigned, z_tail(tails)) for side, tails in Z_SIDES.items()}
        statistic, inputs = f"Z = {z.text}", ("z", "p")
    else:
        assert q is not None and df is not None
        methods = {Q_METHOD: _tail_range(q, lambda x: float(chi2_distribution.sf(x, df)))}
        statistic, inputs = f"Q({df}) = {q.text}", ("q", "df", "p")

    comparison = compare(p, methods)
    # Each reading's own range: the two Z ranges do not touch, so one span
    # over both would show p values that neither reading gives.
    if z is not None:
        gives = ", ".join(f"{m.recomputed} {side}" for m, side in zip(comparison.methods_tried, Z_SIDES))
    else:
        gives = comparison.recomputed
    stated = (
        f"{statistic} gives p from {gives}; "
        f"the reported p {p.text!r} claims {comparison.reported_interval}"
    )
    explanation = {
        Tier.FEASIBLE: f"{stated}: they meet.",
        Tier.UNUSUAL_ROUNDING: f"{stated}: they meet only if the statistic or p was truncated instead of rounded.",
        Tier.INFEASIBLE: f"{stated}: they do not meet under any conventional rounding or truncation.",
    }[comparison.tier]
    return ZOrQResult(
        tier=comparison.tier,
        inputs_tested=inputs,
        experimental=experimental,
        explanation=explanation,
        **comparison.evidence(),
    )
