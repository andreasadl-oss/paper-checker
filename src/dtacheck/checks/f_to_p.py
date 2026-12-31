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

**When the p is tested** (`dtacheck.ordinary_p`, ADR 0021). Only if it is
declared the ordinary p of the statistic (`ordinary_p`). Otherwise the result
is NOT_CHECKABLE, and a note says whether p fits the ordinary p, only another
method (Bonferroni, or Greenhouse-Geisser: F read with ε df1 and
ε df2, for any epsilon from 1 / df1 to 1, which holds Huynh-Feldt's), or none.

This module is pure: no I/O, no LLM.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

import numpy as np
from scipy.stats import f as f_distribution

from dtacheck.errors import InputError, whole_number
from dtacheck.ordinary_p import judged
from dtacheck.recompute import (
    ALPHA, STALT_K, Method, PSettings, Range, Reading, RecomputationResult, compare, untested_p, upper_tail,
)
from dtacheck.registry import REGISTRY
from dtacheck.reported import Reported, ReportedP
from dtacheck.result import Tier

__all__ = ["FToPResult", "check_f_to_p"]

NAME = "f-to-p"
METHOD = "F upper tail"
GREENHOUSE_GEISSER = "Greenhouse-Geisser (an epsilon from 1/df1 to 1)"
_EPSILONS = 200  # tried between the ends; p changes smoothly with epsilon


@dataclass(kw_only=True)
class FToPResult(RecomputationResult):
    pass


def _df(name: str, value: int) -> int:
    return whole_number(value, name, minimum=1, what="a degrees-of-freedom count")


def _greenhouse_geisser(f: Reported, df1: int, df2: int) -> Method:
    epsilon = np.linspace(1 / df1, 1, _EPSILONS)

    def method(reading: Reading) -> Range:
        interval = reading(f)
        low, high = (f_distribution.sf(max(0.0, float(x)), epsilon * df1, epsilon * df2) for x in (interval.hi, interval.lo))
        return Range(float(low.min()), float(high.max()))

    return method


def check_f_to_p(
    *, f: Reported, df1: int, df2: int, p: ReportedP | None = None, ordinary_p: bool = False,
    stalt_k: int = STALT_K, alpha: Fraction | float | str = ALPHA,
) -> FToPResult:
    """Does the reported `p` follow from `f` with `df1` and `df2` degrees of
    freedom (numerator and denominator)?

    `f` is read as the interval of true F values it could have been rounded
    from, and `p` as the claim it makes ("= .032", "< .001", "= .000",
    "n.s.", ...). INFEASIBLE only if no F in its interval gives a p within
    the claim under any accepted rounding; UNUSUAL_ROUNDING if one fits
    only when a value was truncated or rounded twice; NOT_CHECKABLE when no p is
    given or the p claim allows every p. A negative or percent F, or a df below
    1, is an input error.

    `ordinary_p` declares that p is the statistic's ordinary p (not exact,
    corrected or adjusted). Without it p is not tested: NOT_CHECKABLE, with a
    note that says what p fits (`dtacheck.ordinary_p`).

    Implements Heathers (2025) §4.2.4, Two-way ANOVAs etc.
    """
    experimental = REGISTRY[NAME].experimental
    settings = PSettings.checked(stalt_k, alpha)
    p = settings.read(p)
    df1, df2 = _df("df1", df1), _df("df2", df2)
    if f.is_percent:
        raise InputError(f"an F statistic is not a percent (got {f.text!r})")
    if f.conventional().hi < 0:
        raise InputError(f"an F statistic cannot be negative (got {f.text!r})")
    missing = untested_p(p)
    if missing is not None:
        return FToPResult(tier=Tier.NOT_CHECKABLE, experimental=experimental, explanation=missing)
    assert p is not None

    methods = {METHOD: upper_tail(f, lambda x: float(f_distribution.sf(x, df1, df2)))}
    comparison = compare(p, methods)
    stated = f"F({df1}, {df2}) = {f.text} gives p from {comparison.recomputed}; the reported p {p.text!r} claims {comparison.reported_interval}"
    return FToPResult(experimental=experimental, **judged(
        p=p, methods=methods, others={GREENHOUSE_GEISSER: _greenhouse_geisser(f, df1, df2)} if df1 > 1 else None,
        comparison=comparison, declared=ordinary_p, inputs=("f", "df1", "df2", "p"), stated=stated, values="F or p",
        settings=settings,
    ))
