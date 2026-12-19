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

from fractions import Fraction

from dataclasses import dataclass

from scipy.stats import f as f_distribution

from dtacheck.errors import InputError, whole_number
from dtacheck.recompute import ALPHA, STALT_K, decision_error, valid_alpha, RecomputationResult, compare, explained, stalt, untested_p, upper_tail, valid_stalt_k
from dtacheck.registry import REGISTRY
from dtacheck.reported import Reported, ReportedP
from dtacheck.result import Tier

__all__ = ["FToPResult", "check_f_to_p"]

NAME = "f-to-p"
METHOD = "F upper tail"


@dataclass(kw_only=True)
class FToPResult(RecomputationResult):
    pass


def _df(name: str, value: int) -> int:
    return whole_number(value, name, minimum=1, what="a degrees-of-freedom count")


def check_f_to_p(
    *, f: Reported, df1: int, df2: int, p: ReportedP | None = None, stalt_k: int = STALT_K, alpha: Fraction | float | str = ALPHA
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
    stalt_k, alpha = valid_stalt_k(stalt_k), valid_alpha(alpha)
    p = p.at_alpha(alpha) if p is not None else None
    df1, df2 = _df("df1", df1), _df("df2", df2)
    if f.is_percent:
        raise InputError(f"an F statistic is not a percent (got {f.text!r})")
    if f.conventional().hi < 0:
        raise InputError(f"an F statistic cannot be negative (got {f.text!r})")
    missing = untested_p(p)
    if missing is not None:
        return FToPResult(tier=Tier.NOT_CHECKABLE, experimental=experimental, explanation=missing)
    assert p is not None

    comparison = compare(p, {METHOD: upper_tail(f, lambda x: float(f_distribution.sf(x, df1, df2)))})
    stated = f"F({df1}, {df2}) = {f.text} gives p from {comparison.recomputed}; the reported p {p.text!r} claims {comparison.reported_interval}"
    explanation = explained(stated, comparison.tier, "F or p")
    gap, notes = stalt(p, comparison.readings(), stalt_k)
    notes += decision_error(p, comparison.readings(), alpha)
    return FToPResult(
        tier=comparison.tier,
        inputs_tested=("f", "df1", "df2", "p"),
        experimental=experimental,
        explanation=explanation,
        notes=notes,
        threshold_gap=gap,
        **comparison.evidence(),
    )
