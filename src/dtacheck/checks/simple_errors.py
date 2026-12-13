"""Simple numerical errors (catalogue check #3).

Implements Heathers (2025) §4.1.1–4.1.2, as two checks:

- `check_percentage_sum` (§4.1.1, summation): can the percentages of
  mutually exclusive categories sum to exactly 100%, given how precisely
  each was printed?
- `check_summary_order` (§4.1.2, consistency): can a reported minimum, Q1,
  median, Q3 and maximum (any subset) be in order, and inside any stated
  eligibility limits (e.g. "BMI > 30")?

Every printed value stands for the interval of true values it could have
been rounded from, so the questions are about intervals, not printed
numbers. Intervals are closed: exact halves never flag.

This module is pure: no I/O, no LLM, exact rational arithmetic throughout.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction
from typing import Sequence

from dtacheck.errors import InputError
from dtacheck.registry import REGISTRY
from dtacheck.reported import Interval, Reported
from dtacheck.result import CheckResult, Tier

__all__ = [
    "PercentageSumResult",
    "SummaryOrderResult",
    "check_percentage_sum",
    "check_summary_order",
]

SUM_NAME = "percentage-sum"
ORDER_NAME = "summary-order"


def _decimal(x: Fraction) -> str:
    """Exact decimal text of a fraction whose denominator is 2^a * 5^b."""
    sign, x = ("-" if x < 0 else ""), abs(x)
    decimals = 0
    while (x * 10**decimals).denominator != 1:
        decimals += 1
    digits = str(int(x * 10**decimals)).rjust(decimals + 1, "0")
    if decimals:
        digits = f"{digits[:-decimals]}.{digits[-decimals:]}"
    return sign + digits


def _percent(x: Fraction) -> str:
    return _decimal(x * 100) + "%"


# =============================================================================
# §4.1.1 Percentage sum
# =============================================================================


@dataclass(kw_only=True)
class PercentageSumResult(CheckResult):
    # The true sum, under conventional rounding, lies in [sum_low, sum_high].
    sum_low: str = ""
    sum_high: str = ""
    target: str = "100%"


def _sum(intervals: Sequence[Interval]) -> Interval:
    return Interval(
        sum((i.lo for i in intervals), Fraction(0)),
        sum((i.hi for i in intervals), Fraction(0)),
        lo_closed=all(i.lo_closed for i in intervals),
        hi_closed=all(i.hi_closed for i in intervals),
    )


def _share(i: Interval) -> Interval | None:
    """The part of an interval a share can take: a share lies in [0, 1].

    None if no true share fits (e.g. "101%" needs at least 100.5%).
    """
    lo, lo_closed = (i.lo, i.lo_closed) if i.lo >= 0 else (Fraction(0), True)
    hi, hi_closed = (i.hi, i.hi_closed) if i.hi <= 1 else (Fraction(1), True)
    if lo > hi or (lo == hi and not (lo_closed and hi_closed)):
        return None
    return Interval(lo, hi, lo_closed, hi_closed)


def check_percentage_sum(
    *, percentages: Sequence[Reported], mutually_exclusive: bool = False
) -> PercentageSumResult:
    """Can these category percentages sum to exactly 100%?

    `mutually_exclusive` declares that every participant is in exactly one
    of the listed categories (no overlaps, none missing). Without it the
    check returns NOT_CHECKABLE: a multi-response item can legitimately sum
    to more than 100%, so it never guesses.

    Values are read as percentages if they carry "%" or were built with
    percent=True, otherwise as proportions (so the target is 1).

    Implements Heathers (2025) §4.1.1, summation.
    """
    experimental = REGISTRY[SUM_NAME].experimental
    for rep in percentages:
        p = rep.conventional()
        if p.hi < 0:
            raise InputError(f"a category share cannot be negative (got {rep.text!r})")
        if not rep.is_percent and p.lo > 1:
            raise InputError(
                f"{rep.text!r} is above 1, so it cannot be a proportion; "
                "write it with % or use the percent option"
            )
    if not mutually_exclusive:
        return PercentageSumResult(
            tier=Tier.NOT_CHECKABLE,
            experimental=experimental,
            explanation=(
                "The categories were not declared mutually exclusive. Multi-response "
                "items can legitimately sum to more than 100%, so nothing is tested."
            ),
        )
    if len(percentages) < 2:
        return PercentageSumResult(
            tier=Tier.NOT_CHECKABLE,
            experimental=experimental,
            explanation="At least two categories are needed to test a sum.",
        )

    shares = [_share(rep.conventional()) for rep in percentages]
    lenient_shares = [_share(rep.rounded_or_truncated()) for rep in percentages]
    bounded = [i for i in shares if i is not None]
    if len(bounded) < len(shares):
        # Some printed share needs a true value outside 0-100%: show the
        # unbounded range, which is what the printed values claim.
        conventional = _sum([rep.conventional() for rep in percentages])
    else:
        conventional = _sum(bounded)
    lenient_bounded = [i for i in lenient_shares if i is not None]
    lenient = _sum(lenient_bounded) if len(lenient_bounded) == len(shares) else None
    one = Fraction(1)

    def result(tier: Tier, explanation: str) -> PercentageSumResult:
        return PercentageSumResult(
            tier=tier,
            inputs_tested=("percentages",),
            experimental=experimental,
            explanation=explanation,
            sum_low=_percent(conventional.lo),
            sum_high=_percent(conventional.hi),
        )

    span = f"between {_percent(conventional.lo)} and {_percent(conventional.hi)}"
    if lenient is None:
        return result(
            Tier.INFEASIBLE,
            "At least one printed share needs a true value below 0% or above 100%, "
            "even if values were truncated.",
        )
    if len(bounded) == len(shares) and one in conventional:
        return result(Tier.FEASIBLE, f"Under conventional rounding the true sum is {span}, which includes 100%.")
    if one in lenient:
        return result(
            Tier.UNUSUAL_ROUNDING,
            f"Under conventional rounding the true sum is {span}, which excludes 100%; "
            "it reaches 100% only if some values were truncated instead of rounded.",
        )
    return result(
        Tier.INFEASIBLE,
        f"The true sum is {span} under conventional rounding, and cannot reach 100% "
        "even if values were truncated.",
    )


# =============================================================================
# §4.1.2 Five-number-summary order
# =============================================================================

_SUMMARY = ("minimum", "q1", "median", "q3", "maximum")
_LIMITS = ("lower_bound", "upper_bound")
_ORDER = ("lower_bound", *_SUMMARY, "upper_bound")


@dataclass(kw_only=True)
class SummaryOrderResult(CheckResult):
    # Pairs that are out of order under conventional rounding, e.g.
    # "median 42 > q3 40" or "lower_bound 30 > minimum 23.0".
    out_of_order: list[str] = field(default_factory=list)


def _inversions(values: dict[str, Reported], lenient: bool) -> list[tuple[str, str]]:
    """Pairs (earlier, later) where the earlier value must exceed the later.

    A chain of intervals can be put in order iff no earlier interval lies
    entirely above a later one, so testing every pair is enough.
    """
    interval = {
        name: rep.exact() if name in _LIMITS
        else rep.rounded_or_truncated() if lenient
        else rep.conventional()
        for name, rep in values.items()
    }
    names = list(values)
    bad = []
    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            earlier, later = interval[a], interval[b]
            # Some x in a and y in b with x <= y exists unless a.lo > b.hi,
            # or they meet at one point that one of them excludes.
            if earlier.lo > later.hi or (
                earlier.lo == later.hi and not (earlier.lo_closed and later.hi_closed)
            ):
                bad.append((a, b))
    return bad


def check_summary_order(
    *,
    minimum: Reported | None = None,
    q1: Reported | None = None,
    median: Reported | None = None,
    q3: Reported | None = None,
    maximum: Reported | None = None,
    lower_bound: Reported | None = None,
    upper_bound: Reported | None = None,
) -> SummaryOrderResult:
    """Can lower_bound <= min <= Q1 <= median <= Q3 <= max <= upper_bound hold?

    Only the values supplied are tested; ties are allowed. The summary
    values are rounded; the bounds are stated eligibility limits, read
    exactly. A strict limit ("BMI > 30") is tested as inclusive (>= 30),
    which never flags more than the paper's own wording.

    Implements Heathers (2025) §4.1.2, consistency.
    """
    experimental = REGISTRY[ORDER_NAME].experimental
    given = {
        "lower_bound": lower_bound, "minimum": minimum, "q1": q1, "median": median,
        "q3": q3, "maximum": maximum, "upper_bound": upper_bound,
    }
    reported = {name: rep for name in _ORDER if (rep := given[name]) is not None}
    if lower_bound is not None and upper_bound is not None and lower_bound.exact().lo > upper_bound.exact().lo:
        raise InputError(
            f"lower_bound {lower_bound.text} is above upper_bound {upper_bound.text}"
        )
    if len(reported) < 2 or not any(name in _SUMMARY for name in reported):
        return SummaryOrderResult(
            tier=Tier.NOT_CHECKABLE,
            experimental=experimental,
            explanation=(
                "At least two values are needed, one of them from minimum, q1, median, "
                "q3 and maximum, to test their order."
            ),
        )

    strict = _inversions(reported, lenient=False)
    shown = [f"{a} {reported[a].text} > {b} {reported[b].text}" for a, b in strict]

    def result(tier: Tier, explanation: str) -> SummaryOrderResult:
        return SummaryOrderResult(
            tier=tier,
            inputs_tested=tuple(reported),
            experimental=experimental,
            explanation=explanation,
            out_of_order=shown,
        )

    if not strict:
        return result(Tier.FEASIBLE, "The reported values can be in order under conventional rounding.")
    if not _inversions(reported, lenient=True):
        return result(
            Tier.UNUSUAL_ROUNDING,
            "The reported values are out of order under conventional rounding, "
            "and fit only if some value was truncated instead of rounded.",
        )
    return result(
        Tier.INFEASIBLE,
        "The reported values are out of order under any conventional rounding or truncation.",
    )
