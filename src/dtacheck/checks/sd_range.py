"""SD bounded by range (catalogue check #9).

Question answered: can a sample with this minimum, maximum and size n have
a standard deviation as large as the one reported?

Implements Heathers (2025) §4.1.5, "The 'quick' SD check". The book's rule
of thumb is that a sample SD is at most "just over half the range". This
check uses the exact bound instead. With n values in [a, b], the sum of
squared deviations is largest when every value sits at an end, k at a and
n - k at b, which gives k(n - k)/n * R^2 (R = b - a), largest at
k = floor(n/2). So the largest sample variance (with the n - 1 correction) is

    c(n) * R^2,   c(n) = floor(n/2) * ceil(n/2) / (n * (n - 1)),

and the largest SD is sqrt(c(n)) * R. Both ends are taken by real values, so
the reported min and max are attained, as they must be.

Every printed value stands for the interval it could have been rounded
from. The SD is tested at the bottom of its interval, against the bound at
the widest range: (top of max's interval) - (bottom of min's interval).
Comparisons are made between squares, in exact rational arithmetic; the
square root is only taken to show the bound.

Out of scope here: an SD that is too *small* for the range.

This module is pure: no I/O, no LLM, exact rational arithmetic throughout.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from math import isqrt

from dtacheck.errors import InputError
from dtacheck.registry import REGISTRY
from dtacheck.reported import Interval, Reported, decimal_text
from dtacheck.result import CheckResult, Tier

__all__ = ["SdRangeResult", "check_sd_range"]

NAME = "sd-range"
_EXTRA_DECIMALS = 2  # the bound is shown this many decimals past the SD's


@dataclass(kw_only=True)
class SdRangeResult(CheckResult):
    reported_sd: str = ""
    # The smallest true SD that rounds to the reported one.
    smallest_sd: str = ""
    # The widest true range: top of the max's interval - bottom of the min's.
    widest_range: str = ""
    # The largest achievable SD lies in [max_sd_low, max_sd_high] as the true
    # min and max vary within their rounding intervals; shown rounded outwards.
    max_sd_low: str = ""
    max_sd_high: str = ""


def _variance_per_unit_range(n: int) -> Fraction:
    """Largest sample variance of n values in a range of width 1."""
    return Fraction((n // 2) * ((n + 1) // 2), n * (n - 1))


def _sqrt_text(y: Fraction, decimals: int, up: bool) -> str:
    """sqrt(y) to `decimals` places, rounded down (or up), as text."""
    scaled = y * 10 ** (2 * decimals)
    q = isqrt(scaled.numerator // scaled.denominator)  # floor(sqrt(scaled))
    if up and q * q != scaled:
        q += 1
    digits = str(q).rjust(decimals + 1, "0")
    return f"{digits[:-decimals]}.{digits[-decimals:]}" if decimals else digits


def _fits(sd: Interval, range_hi: Fraction, *, range_closed: bool, c: Fraction) -> bool:
    """Is some SD in `sd` at most sqrt(c) * some range up to `range_hi`?"""
    lo = max(sd.lo, Fraction(0))
    lo_closed = sd.lo_closed or sd.lo < 0
    if lo * lo != c * range_hi * range_hi:
        return lo * lo < c * range_hi * range_hi
    return lo_closed and range_closed


def check_sd_range(*, sd: Reported, minimum: Reported, maximum: Reported, n: int) -> SdRangeResult:
    """Can n values between `minimum` and `maximum` have a sample SD of `sd`?

    `sd` is a sample SD (n - 1 in the denominator). The three reported values
    must be on one scale: all with a percent sign (or percent=True) or none.

    INFEASIBLE if even the smallest SD that rounds to the reported one
    exceeds the largest SD any sample could have at the widest range that
    rounds to the reported min and max; UNUSUAL_ROUNDING if it fits only
    when some value was truncated; NOT_CHECKABLE for n = 1, where a sample
    SD does not exist. n < 1, a negative SD, or a printed minimum above the
    printed maximum are input errors.

    Implements Heathers (2025) §4.1.5, the "quick" SD check, with the exact
    bound in place of "half the range".
    """
    experimental = REGISTRY[NAME].experimental
    if isinstance(n, bool) or not isinstance(n, int):
        raise InputError(f"n must be a whole number, got {n!r}")
    if n < 1:
        raise InputError(f"n is a sample size and must be at least 1, got {n}")
    if len({rep.is_percent for rep in (sd, minimum, maximum)}) > 1:
        raise InputError(
            "sd, minimum and maximum must be on the same scale: give all three "
            "with a percent sign, or none"
        )
    if sd.conventional().hi < 0:
        raise InputError(f"an SD cannot be negative (got {sd.text!r})")
    # Refused only if no true min can be at or below a true max: "10.0" and
    # "9.97" (true min 9.96, true max 9.97) is honest and is checked.
    if minimum.conventional().lo > maximum.conventional().hi:
        raise InputError(
            f"minimum {minimum.text} is above maximum {maximum.text}; if the paper "
            "really prints them so, the summary-order check is the one that tests it"
        )
    if n == 1:
        return SdRangeResult(
            tier=Tier.NOT_CHECKABLE,
            experimental=experimental,
            explanation="With n = 1 a sample SD (n - 1 in the denominator) does not exist, so nothing is tested.",
        )

    c = _variance_per_unit_range(n)
    widest = maximum.conventional().hi - minimum.conventional().lo
    narrowest = max(Fraction(0), maximum.conventional().lo - minimum.conventional().hi)
    lenient_min, lenient_max = minimum.rounded_or_truncated(), maximum.rounded_or_truncated()
    widest_lenient = lenient_max.hi - lenient_min.lo
    widest_lenient_closed = lenient_max.hi_closed and lenient_min.lo_closed

    # Show values on the scale they were printed on.
    scale = 100 if sd.is_percent else 1
    unit = (sd.conventional().hi - sd.conventional().lo) * scale
    decimals = len(str(unit.denominator)) - 1 + _EXTRA_DECIMALS
    suffix = "%" if sd.is_percent else ""

    def shown(x: Fraction) -> str:
        return decimal_text(x * scale) + suffix

    def bound(r: Fraction, up: bool) -> str:
        return _sqrt_text(c * (r * scale) ** 2, decimals, up) + suffix

    smallest = max(Fraction(0), sd.conventional().lo)

    def result(tier: Tier, explanation: str) -> SdRangeResult:
        return SdRangeResult(
            tier=tier,
            inputs_tested=("sd", "minimum", "maximum", "n"),
            experimental=experimental,
            explanation=explanation,
            reported_sd=sd.text,
            smallest_sd=shown(smallest),
            widest_range=shown(widest),
            max_sd_low=bound(narrowest, up=False),
            max_sd_high=bound(widest, up=True),
        )

    span = f"between {bound(narrowest, up=False)} and {bound(widest, up=True)}"
    if _fits(sd.conventional(), widest, range_closed=True, c=c):
        return result(
            Tier.FEASIBLE,
            f"The largest SD of {n} values in the reported range is {span}; "
            f"the reported SD, at least {shown(smallest)}, fits.",
        )
    if _fits(sd.rounded_or_truncated(), widest_lenient, range_closed=widest_lenient_closed, c=c):
        return result(
            Tier.UNUSUAL_ROUNDING,
            f"The largest SD of {n} values in the reported range is {span}, below the "
            f"reported SD (at least {shown(smallest)}); it fits only if the min or max "
            "was truncated instead of rounded.",
        )
    return result(
        Tier.INFEASIBLE,
        f"The largest SD of {n} values in the reported range is {span}, below the "
        f"reported SD (at least {shown(smallest)}), under any conventional rounding or truncation.",
    )
