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

**Several reported values.** When one test prints more than one value (t
and p), `compare_joint` asks each variant to reproduce all of them: a
variant fits only as well as its worst-fitting value.

**Evidence.** A `RecomputationResult` carries the reported text, the
interval it claims, the recomputed range next to it, every method tried
with its own range and fit, and the methods that matched.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, fields
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from fractions import Fraction
from enum import Enum
from typing import Any, Callable, Mapping, Protocol, Sequence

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
    "compare_joint",
    "explained",
    "meets",
    "monotone_range",
    "untested_p",
    "upper_tail",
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


def _shown(x: float, rounding: str, digits: int = _SHOWN_DIGITS) -> str:
    if x == 0:
        return "0"
    if math.isinf(x):
        return "infinity" if x > 0 else "-infinity"
    d = Decimal(x)
    q = d.quantize(Decimal(1).scaleb(d.adjusted() - digits + 1), rounding=rounding)
    return f"{q:f}" if q.adjusted() >= -4 else f"{q:E}"


@dataclass(frozen=True)
class Range:
    """Recomputed values, from lo to hi (both included).

    When the values are not one interval (a one-sided p when the sign of
    the statistic is open but its size is not), `pieces` holds the
    disjoint parts in order, and lo and hi span them; build it with
    `Range.union`."""

    lo: float
    hi: float
    pieces: tuple[Range, ...] = ()

    @staticmethod
    def union(ranges: Sequence[Range]) -> Range:
        """The values in any of `ranges`, as one range when they overlap."""
        merged: list[Range] = []
        for r in sorted(ranges, key=lambda r: r.lo):
            if merged and r.lo <= merged[-1].hi:
                merged[-1] = Range(merged[-1].lo, max(merged[-1].hi, r.hi))
            else:
                merged.append(Range(r.lo, r.hi))
        if len(merged) == 1:
            return merged[0]
        return Range(merged[0].lo, merged[-1].hi, tuple(merged))

    def __str__(self) -> str:
        """Shown to a few significant digits, rounded outwards, so the shown
        range contains the true one."""
        return self.shown()

    def shown(self, digits: int = _SHOWN_DIGITS) -> str:
        """As `str`, to `digits` significant digits."""
        if self.pieces:
            return " or ".join(piece.shown(digits) for piece in self.pieces)
        return f"{_shown(self.lo, ROUND_FLOOR, digits)} to {_shown(self.hi, ROUND_CEILING, digits)}"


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
    if recomputed.pieces:
        return any(meets(piece, claimed) for piece in recomputed.pieces)
    return (
        recomputed.lo <= float(claimed.hi) + _slack(claimed.hi)
        and float(claimed.lo) - _slack(claimed.lo) <= recomputed.hi
    )


Method = Callable[[Reading], Range]


def upper_tail(printed: Reported, sf: Callable[[float], float]) -> Method:
    """p as the upper tail `sf` of a statistic that cannot be negative (F,
    chi-squared, Q), over the printed statistic's interval. The tail falls
    as the statistic rises, so p runs between the tails at the ends; a
    value below 0 is rounding, not data, and is read as 0."""

    def method(reading: Reading) -> Range:
        interval = reading(printed)
        lo = max(interval.lo, Fraction(0))
        return monotone_range(sf, Interval(lo, max(interval.hi, lo)))

    return method


def untested_p(p: Claim | None) -> str | None:
    """Why a reported p tests nothing (none given, or a claim that allows
    every p), as an explanation; None when it can be tested."""
    if p is None:
        return "No p-value was given, so nothing is tested."
    if p.conventional() == Interval(Fraction(0), Fraction(1)):
        return f"The p-value {p.text!r} allows every p from 0 to 1, so nothing is tested."
    return None


def explained(stated: str, tier: Tier, truncated: str) -> str:
    """The explanation of a recomputation's tier: what was recomputed and
    claimed (`stated`), then whether they meet; `truncated` names the
    values that may have been truncated ("F or p")."""
    return {
        Tier.FEASIBLE: f"{stated}: they meet.",
        Tier.UNUSUAL_ROUNDING: f"{stated}: they meet only if {truncated} was truncated instead of rounded.",
        Tier.INFEASIBLE: f"{stated}: they do not meet under any conventional rounding or truncation.",
    }[tier]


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


def _fit(method: Method, claim: Claim) -> tuple[Range, Fit]:
    """A method's range under conventional rounding of the inputs, and how
    it fits one claim."""
    rng = method(Reported.conventional)
    if meets(rng, claim.conventional()):
        return rng, Fit.ROUNDED
    if meets(method(Reported.rounded_or_truncated), claim.rounded_or_truncated()):
        return rng, Fit.TRUNCATED
    return rng, Fit.NONE


def _interval_text(i: Interval) -> str:
    return f"{decimal_text(i.lo)} to {decimal_text(i.hi)}"


def _compare(
    claims: Mapping[str, Claim], methods: Mapping[str, Mapping[str, Method]], labelled: bool
) -> Comparison:
    if not methods:
        raise ValueError("compare needs at least one method")
    if any(set(per_claim) != set(claims) for per_claim in methods.values()):
        raise ValueError("every method needs one function per claim")

    def joined(texts: Mapping[str, str]) -> str:
        if not labelled:
            [text] = texts.values()
            return text
        return "; ".join(f"{name}: {text}" for name, text in texts.items())

    tried: list[MethodTried] = []
    ranges: dict[str, list[Range]] = {name: [] for name in claims}
    for variant, per_claim in methods.items():
        fits: list[Fit] = []
        shown: dict[str, str] = {}
        for name, claim in claims.items():
            rng, fit = _fit(per_claim[name], claim)
            ranges[name].append(rng)
            fits.append(fit)
            shown[name] = str(rng)
        # A variant fits only as well as its worst-fitting value.
        fit = Fit.NONE if Fit.NONE in fits else Fit.TRUNCATED if Fit.TRUNCATED in fits else Fit.ROUNDED
        tried.append(MethodTried(variant, joined(shown), fit))
    found = {m.fit for m in tried}
    if Fit.ROUNDED in found:
        tier = Tier.FEASIBLE
    elif Fit.TRUNCATED in found:
        tier = Tier.UNUSUAL_ROUNDING
    else:
        tier = Tier.INFEASIBLE
    return Comparison(
        tier=tier,
        reported=joined({name: c.text for name, c in claims.items()}),
        reported_interval=joined({name: _interval_text(c.conventional()) for name, c in claims.items()}),
        recomputed=joined({
            name: str(Range(min(r.lo for r in rs), max(r.hi for r in rs))) for name, rs in ranges.items()
        }),
        methods_tried=tuple(tried),
        matched=tuple(m.method for m in tried if m.fit is not Fit.NONE),
    )


def compare(claim: Claim, methods: Mapping[str, Method]) -> Comparison:
    """Try every method under conventional rounding of all values, then with
    truncation allowed, and pick the tier (see the module docstring)."""
    return _compare({"": claim}, {name: {"": m} for name, m in methods.items()}, labelled=False)


def compare_joint(
    claims: Mapping[str, Claim], methods: Mapping[str, Mapping[str, Method]]
) -> Comparison:
    """As `compare`, for several reported values that one method variant
    must reproduce together (a t and its p). `methods` maps each variant
    to one function per claim name. A variant fits under conventional
    rounding only if every value does, and only if truncated if every value
    fits at least that way. The evidence labels each value with its name:
    "t: 2.10; p: .041"."""
    return _compare(claims, methods, labelled=True)
