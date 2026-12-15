"""F-to-p conversion (catalogue check #18).

Question answered: does the reported p-value follow from the reported F
statistic and its degrees of freedom?

Implements Heathers (2025) §4.2.4, "Two-way ANOVAs etc.": an N-way ANOVA
cannot be rebuilt from its summary statistics, but its F-to-p conversion
can be checked, as R's `pf(F, df1, df2, lower.tail = FALSE)`: p is the
upper tail of the F(df1, df2) distribution at F.

The tail falls as F rises, so the printed F's rounding interval [F_lo, F_hi]
gives the p interval [tail(F_hi), tail(F_lo)], which is compared with the
interval the printed p claims (see `dtacheck.reported.ReportedP` for how
"< .001", "= .000" and "n.s." are read, and `dtacheck.recompute` for the
comparison and its tolerance). An F test has one tail, so there is one
method; one- and two-sided p do not apply, and the check takes no
sidedness (`dtacheck.sidedness`).

This module is pure: no I/O, no LLM.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from scipy.stats import f as f_distribution

from dtacheck.errors import InputError
from dtacheck.recompute import Range, Reading, RecomputationResult, compare, monotone_range
from dtacheck.registry import REGISTRY
from dtacheck.reported import Interval, Reported, ReportedP
from dtacheck.result import Tier

__all__ = ["FToPResult", "check_f_to_p"]

NAME = "f-to-p"
METHOD = "F upper tail"


@dataclass(kw_only=True)
class FToPResult(RecomputationResult):
    pass


def _df(name: str, value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise InputError(f"{name} must be a whole number, got {value!r}")
    if value < 1:
        raise InputError(f"{name} is a degrees-of-freedom count and must be at least 1, got {value}")
    return value


def check_f_to_p(
    *, f: Reported, df1: int, df2: int, p: ReportedP | None = None
) -> FToPResult:
    """Does the reported `p` follow from `f` with `df1` and `df2` degrees of
    freedom (numerator and denominator)?

    `f` is read as the interval of true F values it could have been rounded
    from, and `p` as the claim it makes ("= .032", "< .001", "= .000",
    "n.s.", ...). INFEASIBLE only if no F in its interval gives a p within
    the claim under any accepted rounding; UNUSUAL_ROUNDING if one fits
    only when a value was truncated; NOT_CHECKABLE when no p is given or
    the p claim allows every p. A negative or percent F, or a df below 1,
    is an input error.

    Implements Heathers (2025) §4.2.4, Two-way ANOVAs etc.
    """
    experimental = REGISTRY[NAME].experimental
    df1, df2 = _df("df1", df1), _df("df2", df2)
    if f.is_percent:
        raise InputError(f"an F statistic is not a percent (got {f.text!r})")
    if f.conventional().hi < 0:
        raise InputError(f"an F statistic cannot be negative (got {f.text!r})")
    if p is None or p.conventional() == Interval(Fraction(0), Fraction(1)):
        return FToPResult(
            tier=Tier.NOT_CHECKABLE,
            experimental=experimental,
            explanation=(
                "No p-value was given, so nothing is tested."
                if p is None
                else f"The p-value {p.text!r} allows every p from 0 to 1, so nothing is tested."
            ),
        )

    def upper_tail(reading: Reading) -> Range:
        interval = reading(f)
        lo = max(interval.lo, Fraction(0))  # an F below 0 is rounding, not data
        return monotone_range(
            lambda x: float(f_distribution.sf(x, df1, df2)), Interval(lo, interval.hi)
        )

    comparison = compare(p, {METHOD: upper_tail})
    stated = f"F({df1}, {df2}) = {f.text} gives p from {comparison.recomputed}; the reported p {p.text!r} claims {comparison.reported_interval}"
    explanation = {
        Tier.FEASIBLE: f"{stated}: they meet.",
        Tier.UNUSUAL_ROUNDING: f"{stated}: they meet only if F or p was truncated instead of rounded.",
        Tier.INFEASIBLE: f"{stated}: they do not meet under any conventional rounding or truncation.",
    }[comparison.tier]
    return FToPResult(
        tier=comparison.tier,
        inputs_tested=("f", "df1", "df2", "p"),
        experimental=experimental,
        explanation=explanation,
        **comparison.evidence(),
    )
