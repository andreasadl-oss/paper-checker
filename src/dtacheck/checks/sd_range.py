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

With a mean (optional), the bound is the exact largest sample SD of n
values in [min, max] with that mean (k values at max, n - k - 1 at min and
one in between), largest over the mean's rounding interval; it is never
above the bound without one. The bound is shared with `sd-or-se`
(`_sd_bounds`, ticket 29).

Out of scope here: an SD that is too *small* for the range.

This module is pure: no I/O, no LLM, exact rational arithmetic throughout.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from dtacheck.checks._sd_bounds import largest_variance, least_largest_variance, sqrt_text
from dtacheck.display import shown_decimals
from dtacheck.errors import InputError, whole_number
from dtacheck.registry import REGISTRY
from dtacheck.reported import Interval, Reported, decimal_text
from dtacheck.result import CheckResult, Tier

__all__ = ["SdRangeResult", "check_sd_range"]

NAME = "sd-range"


@dataclass(kw_only=True)
class SdRangeResult(CheckResult):
    reported_sd: str = ""
    # The smallest true SD that rounds to the reported one.
    smallest_sd: str = ""
    # The widest true range: top of the max's interval - bottom of the min's.
    widest_range: str = ""
    # The largest achievable SD lies in [max_sd_low, max_sd_high] as the true
    # min and max (and mean, if given) vary within their rounding intervals;
    # shown rounded outwards.
    max_sd_low: str = ""
    max_sd_high: str = ""


def _fits(sd: Interval, variance: Fraction, *, bound_closed: bool) -> bool:
    """Is some SD in `sd` at most sqrt(variance), the largest variance?"""
    lo = max(sd.lo, Fraction(0))
    lo_closed = sd.lo_closed or sd.lo < 0
    if lo * lo != variance:
        return lo * lo < variance
    return lo_closed and bound_closed


def check_sd_range(
    *, sd: Reported, minimum: Reported, maximum: Reported, n: int, mean: Reported | None = None
) -> SdRangeResult:
    """Can n values between `minimum` and `maximum` have a sample SD of `sd`?

    `sd` is a sample SD (n - 1 in the denominator). With `mean`, the bound
    is the largest SD of n values in the range with that mean, which is
    tighter the nearer the mean is to an end. The reported values must be
    on one scale: all with a percent sign (or percent=True) or none.

    INFEASIBLE if even the smallest SD that rounds to the reported one
    exceeds the largest SD any sample could have at the widest range that
    rounds to the reported min and max; UNUSUAL_ROUNDING if it fits only
    when some value was truncated; NOT_CHECKABLE for n = 1, where a sample
    SD does not exist. n < 1, a negative SD, a printed minimum above the
    printed maximum, or a mean outside them are input errors.

    Implements Heathers (2025) §4.1.5, the "quick" SD check, with the exact
    bound in place of "half the range".
    """
    experimental = REGISTRY[NAME].experimental
    whole_number(n, "n", minimum=1, what="a sample size")
    printed = (sd, minimum, maximum) + ((mean,) if mean is not None else ())
    if len({rep.is_percent for rep in printed}) > 1:
        raise InputError(
            "sd, minimum and maximum (and mean) must be on the same scale: give all "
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
    # Refused only if no reading, truncation included, puts the mean in range.
    if mean is not None and (
        mean.rounded_or_truncated().hi < minimum.rounded_or_truncated().lo
        or mean.rounded_or_truncated().lo > maximum.rounded_or_truncated().hi
    ):
        raise InputError(f"mean {mean.text} lies outside the minimum {minimum.text} and maximum {maximum.text}")
    if n == 1:
        return SdRangeResult(
            tier=Tier.NOT_CHECKABLE,
            experimental=experimental,
            explanation="With n = 1 a sample SD (n - 1 in the denominator) does not exist, so nothing is tested.",
        )

    mean_conv = None if mean is None else mean.conventional()
    mean_lenient = None if mean is None else mean.rounded_or_truncated()
    widest = maximum.conventional().hi - minimum.conventional().lo
    largest = largest_variance(n, minimum.conventional().lo, maximum.conventional().hi, mean_conv)
    narrow_lo, narrow_hi = minimum.conventional().hi, maximum.conventional().lo
    narrowest = (
        largest_variance(n, narrow_lo, narrow_hi)
        if mean_conv is None
        else least_largest_variance(n, narrow_lo, narrow_hi, mean_conv)
    )
    lenient_min, lenient_max = minimum.rounded_or_truncated(), maximum.rounded_or_truncated()
    largest_lenient = largest_variance(n, lenient_min.lo, lenient_max.hi, mean_lenient)
    lenient_closed = lenient_max.hi_closed and lenient_min.lo_closed

    # Show values on the scale they were printed on.
    scale = 100 if sd.is_percent else 1
    decimals = shown_decimals(sd)  # on the printed scale, percent or not
    suffix = "%" if sd.is_percent else ""

    def shown(x: Fraction) -> str:
        return decimal_text(x * scale) + suffix

    def bound(variance: Fraction, up: bool) -> str:
        return sqrt_text(variance * scale * scale, decimals, up) + suffix

    smallest = max(Fraction(0), sd.conventional().lo)

    def result(tier: Tier, explanation: str) -> SdRangeResult:
        return SdRangeResult(
            tier=tier,
            inputs_tested=("sd", "mean", "minimum", "maximum", "n") if mean is not None else ("sd", "minimum", "maximum", "n"),
            experimental=experimental,
            explanation=explanation,
            reported_sd=sd.text,
            smallest_sd=shown(smallest),
            widest_range=shown(widest),
            max_sd_low=bound(narrowest, up=False),
            max_sd_high=bound(largest, up=True),
        )

    span = f"between {bound(narrowest, up=False)} and {bound(largest, up=True)}"
    values = f"{n} values in the reported range" + (f" with mean {mean.text}" if mean else "")
    if _fits(sd.conventional(), largest, bound_closed=True):
        return result(
            Tier.FEASIBLE,
            f"The largest SD of {values} is {span}; "
            f"the reported SD, at least {shown(smallest)}, fits.",
        )
    if _fits(sd.rounded_or_truncated(), largest_lenient, bound_closed=lenient_closed):
        return result(
            Tier.UNUSUAL_ROUNDING,
            f"The largest SD of {values} is {span}, below the "
            f"reported SD (at least {shown(smallest)}); it fits only if the min or max "
            "was truncated instead of rounded.",
        )
    return result(
        Tier.INFEASIBLE,
        f"The largest SD of {values} is {span}, below the "
        f"reported SD (at least {shown(smallest)}), under any conventional rounding or truncation.",
    )
