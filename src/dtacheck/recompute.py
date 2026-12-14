"""Shared machinery for checks that recompute a statistic and compare it
with a reported one (F to p now; t, chi-squared, ANOVA, regression, Z/Q,
CI and multiple-testing checks later).

**Rounded inputs as intervals.** Every printed input stands for the
interval of true values it could have been rounded from (`Reported`). A
check recomputes the statistic over those intervals, which gives a `Range`
of recomputed values, and compares that range with the interval the
reported value claims (`Reported` or `ReportedP`). The numbers fit if the
two meet. Each method variant (e.g. Student and Welch t) is a function that
takes a *reading* of the inputs, `Reported.conventional` or
`Reported.rounded_or_truncated`, and returns its range; `compare` tries
every variant under both readings and picks the tier:

- FEASIBLE if some variant fits under conventional rounding of every value;
- UNUSUAL_ROUNDING if one fits only when some value may be truncated;
- INFEASIBLE if none fits either way.

**Floating-point tolerance.** Distribution functions are computed in
floating point, so before two intervals are compared the claimed one is
widened by `REL_TOLERANCE` of its bound (at least `ABS_TOLERANCE`), and
open and closed ends are treated alike. Both errors lean towards
feasibility: a rounding error in the last bits never produces a flag.
Exact rational arithmetic is used wherever no distribution function is
involved.

**Evidence.** A `RecomputationResult` carries the reported text, the
interval it claims, the recomputed range next to it, every method tried
with its own range and fit, and the methods that matched.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from fractions import Fraction
from enum import Enum
from typing import Any, Callable, Mapping, Protocol

from dtacheck.reported import Interval, Reported, decimal_text
from dtacheck.result import CheckResult, Tier

__all__ = [
    "ABS_TOLERANCE",
    "REL_TOLERANCE",
    "Claim",
    "Comparison",
    "Fit",
    "Method",
    "MethodTried",
    "Range",
    "Reading",
    "RecomputationResult",
    "compare",
    "meets",
    "monotone_range",
]

REL_TOLERANCE = 1e-9
ABS_TOLERANCE = 1e-12
_SHOWN_DIGITS = 4  # significant digits of a recomputed value in the evidence

Reading = Callable[[Reported], Interval]


class Claim(Protocol):
    """A reported value: what it says as printed, rounded or truncated."""

    @property
    def text(self) -> str: ...

    def conventional(self) -> Interval: ...

    def rounded_or_truncated(self) -> Interval: ...


def _shown(x: float, rounding: str) -> str:
    if x == 0:
        return "0"
    d = Decimal(x)
    q = d.quantize(Decimal(1).scaleb(d.adjusted() - _SHOWN_DIGITS + 1), rounding=rounding)
    return f"{q:f}" if q.adjusted() >= -4 else f"{q:E}"


@dataclass(frozen=True)
class Range:
    """Recomputed values, from lo to hi (both included)."""

    lo: float
    hi: float

    def __str__(self) -> str:
        """Shown to a few significant digits, rounded outwards, so the shown
        range contains the true one."""
        return f"{_shown(self.lo, ROUND_FLOOR)} to {_shown(self.hi, ROUND_CEILING)}"


def monotone_range(fn: Callable[[float], float], over: Interval) -> Range:
    """The values of a monotone `fn` over an interval of inputs: the
    function at both ends, in order."""
    a, b = fn(float(over.lo)), fn(float(over.hi))
    return Range(min(a, b), max(a, b))


def _slack(bound: Fraction) -> float:
    return max(ABS_TOLERANCE, REL_TOLERANCE * abs(float(bound)))


def meets(recomputed: Range, claimed: Interval) -> bool:
    """Do the recomputed values and the claimed interval share a value, up
    to the floating-point tolerance (which leans towards yes)?"""
    return (
        recomputed.lo <= float(claimed.hi) + _slack(claimed.hi)
        and float(claimed.lo) - _slack(claimed.lo) <= recomputed.hi
    )


Method = Callable[[Reading], Range]

class Fit(Enum):
    """How a method's recomputed values meet the reported value."""

    ROUNDED = "rounded"  # under conventional rounding of every value
    TRUNCATED = "only if truncated"  # only if some value was truncated
    NONE = "no"


@dataclass(frozen=True)
class MethodTried:
    """One method variant: its recomputed range (under conventional rounding
    of the inputs) and whether it fits the reported value."""

    method: str
    recomputed: str
    fit: Fit

    def __str__(self) -> str:
        return f"{self.method}: {self.recomputed} (fits: {self.fit.value})"


@dataclass(kw_only=True)
class RecomputationResult(CheckResult):
    """Evidence shared by every statistic-recomputation check."""

    reported: str = ""  # the reported value, as printed
    reported_interval: str = ""  # the values it claims
    recomputed: str = ""  # recomputed values over all methods, rounded outwards
    methods_tried: tuple[MethodTried, ...] = ()
    matched: tuple[str, ...] = ()  # methods that fit, rounded or truncated


@dataclass(frozen=True)
class Comparison:
    """The outcome of `compare`: a tier and the evidence behind it."""

    tier: Tier
    reported: str
    reported_interval: str
    recomputed: str
    methods_tried: tuple[MethodTried, ...]
    matched: tuple[str, ...]

    def evidence(self) -> dict[str, Any]:
        """The `RecomputationResult` evidence fields, by name."""
        return {f.name: getattr(self, f.name) for f in fields(self) if f.name != "tier"}


def compare(claim: Claim, methods: Mapping[str, Method]) -> Comparison:
    """Try every method under conventional rounding of all values, then with
    truncation allowed, and pick the tier (see the module docstring)."""
    if not methods:
        raise ValueError("compare needs at least one method")
    conventional, lenient = claim.conventional(), claim.rounded_or_truncated()
    tried, ranges = [], []
    for name, method in methods.items():
        rng = method(Reported.conventional)
        ranges.append(rng)
        if meets(rng, conventional):
            fit = Fit.ROUNDED
        elif meets(method(Reported.rounded_or_truncated), lenient):
            fit = Fit.TRUNCATED
        else:
            fit = Fit.NONE
        tried.append(MethodTried(name, str(rng), fit))
    fits = {m.fit for m in tried}
    if Fit.ROUNDED in fits:
        tier = Tier.FEASIBLE
    elif Fit.TRUNCATED in fits:
        tier = Tier.UNUSUAL_ROUNDING
    else:
        tier = Tier.INFEASIBLE
    return Comparison(
        tier=tier,
        reported=claim.text,
        reported_interval=f"{decimal_text(conventional.lo)} to {decimal_text(conventional.hi)}",
        recomputed=str(Range(min(r.lo for r in ranges), max(r.hi for r in ranges))),
        methods_tried=tuple(tried),
        matched=tuple(m.method for m in tried if m.fit is not Fit.NONE),
    )
