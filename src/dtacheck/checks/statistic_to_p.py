"""t, chi-squared and r against p (catalogue check #16, StatCheck's
recalculation).

Question answered: does the reported p-value follow from a test statistic
and its degrees of freedom, as a paper prints them without the underlying
data: "t(28) = 2.20, p = .036", "χ²(2) = 7.81, p = .020",
"r(48) = .31, p = .03"?

Implements Heathers (2025) §4.3, "StatCheck": StatCheck "recalculates t,
F, χ2, Z and Q values relative to their presented p-values and degrees of
freedom", and the R package `statcheck` also reads r(df). F is `f-to-p`
and Z, Q are `z-or-q`; this check takes the rest. It does not parse APA
text (a later ticket, if ever: the pipeline extracts with an LLM, ADR
0002): the statistic, df and p are entered as values.

    t(df):   p = 2 tail(|t|) two-sided, tail(|t|) one-sided (t distribution)
    χ²(df):  p = upper tail of chi-squared(df)
    r(df):   t = r √df / √(1 − r²), then as t(df); df = n − 2

**Sidedness** (`dtacheck.sidedness`), as in `z-or-q`. t and r: with
nothing entered, two-sided and one-sided in the data's direction (at most
.5); when only the one-sided reading fits, the result keeps its tier and
carries the note `one-sided-not-stated`. An entered sidedness sets the
readings: `two-sided`, `one-sided` (both tails), `greater` or `less` (that
tail only, so p may be above .5). The direction is the sign of the
statistic:

- a t printed without a minus sign may be |t| (which group came first is
  arbitrary, and APA-style reports often print |t|), so it leaves the
  direction open, as a Z does; a minus sign sets it;
- a correlation is printed with its sign, so an r without a minus is
  positive, and "greater" means a positive correlation.

A stated direction that is flagged while the other one fits keeps the flag
and carries the note `fits-opposite-direction`. χ² is an upper tail with
no direction: only `two-sided` (which changes nothing) may be entered.

**Rounded inputs.** Each tail is monotone in the statistic, and t is
increasing in r, so the printed statistic's rounding interval gives a p
interval between its ends, compared with the claim the printed p makes
(`dtacheck.reported.ReportedP`, `dtacheck.recompute`). A χ² below 0 is
rounding and is read as 0; an r interval that reaches ±1 (".99"
truncated) reaches t = ±infinity, p = 0. A printed |r| ≥ 1 is an input
error.

**Where it differs from `statcheck`** (each difference only ever means
fewer flags; see tests/test_statistic_to_p_statcheck.py): rounding
intervals are closed (an exact half is never flagged); a p that fits only
if truncated or rounded twice is tier 2, not an error; with nothing entered a one-sided
reading is tried, with the note, where statcheck needs "one-tailed" in the
text; "= .000" is read as p below .0005, where statcheck counts it an
error by default.

**When the p is tested** (`dtacheck.ordinary_p`, ADR 0021). Only if it is
declared the ordinary p of the statistic (`ordinary_p`). Otherwise the result
is NOT_CHECKABLE, and a note says whether p fits the ordinary p, only another
method (Bonferroni; Fisher's or an exact p cannot be recomputed
from the statistic), or none.

This module is pure: no I/O, no LLM.
"""

from __future__ import annotations

from fractions import Fraction

import math
from dataclasses import dataclass
from typing import Callable

from scipy.stats import chi2 as chi2_distribution
from scipy.stats import t as t_distribution

from dtacheck.errors import InputError, whole_number
from dtacheck.ordinary_p import judged
from dtacheck.recompute import (
    ALPHA, STALT_K, Method, PSettings, Range, RecomputationResult, compare, untested_p,
    upper_tail,
)
from dtacheck.registry import REGISTRY
from dtacheck.reported import Reported, ReportedP
from dtacheck.result import Tier
from dtacheck.sidedness import (
    SIDEDNESS,
    TWO_SIDED,
    check_sidedness,
    notes_opposite_direction,
    one_sided_note,
    printed_p_method,
    readings_text,
    tails,
)

__all__ = ["StatisticToPResult", "check_statistic_to_p"]

NAME = "statistic-to-p"
CHI2_METHOD = "χ² upper tail"


@dataclass(kw_only=True)
class StatisticToPResult(RecomputationResult):
    pass


def _r_to_t(df: int) -> Callable[[float], float]:
    """t = r √df / √(1 − r²), increasing in r; ±infinity at r = ±1."""

    def to_t(r: float) -> float:
        if abs(r) >= 1:
            return math.copysign(math.inf, r)
        return r * math.sqrt(df) / math.sqrt(1 - r * r)

    return to_t


@notes_opposite_direction
def check_statistic_to_p(
    *,
    t: Reported | None = None,
    chi2: Reported | None = None,
    r: Reported | None = None,
    df: int | None = None,
    p: ReportedP | None = None,
    sidedness: str | None = None,
    ordinary_p: bool = False,
    stalt_k: int = STALT_K, alpha: Fraction | float | str = ALPHA,
) -> StatisticToPResult:
    """Does the reported `p` follow from `t`, `chi2` or `r` with `df`
    degrees of freedom (for r, df = n − 2)?

    Give one statistic, as printed, and its `df`. t and r are tried
    two-sided and one-sided in the data's direction, unless `sidedness`
    ("two-sided", "one-sided", "greater", "less") says which: the direction
    is the sign of r as printed, and of t only when printed with a minus
    sign (an unsigned t may be |t|); with nothing entered, a p that fits
    only one-sided carries the note `one-sided-not-stated`. χ² is read as
    the upper tail of chi-squared(df). Each printed value is read as the
    interval it could have been rounded from, and `p` as the claim it makes
    ("= .032", "< .001", "= .000", "n.s.", ...). INFEASIBLE only if no
    reading fits under any accepted rounding; UNUSUAL_ROUNDING if one fits
    only when a value was truncated or rounded twice; NOT_CHECKABLE when no
    statistic or no p is given, or the p claim allows every p. More than one
    statistic, a statistic without `df`, a df below 1, a negative χ², a printed
    |r| of 1 or more, a percent statistic, or a sidedness other than "two-sided"
    with χ² is an input error.

    `ordinary_p` declares that p is the statistic's ordinary p (not exact,
    corrected or adjusted). Without it p is not tested: NOT_CHECKABLE, with a
    note that says what p fits (`dtacheck.ordinary_p`).

    Implements Heathers (2025) §4.3, StatCheck.
    """
    experimental = REGISTRY[NAME].experimental
    settings = PSettings.checked(stalt_k, alpha)
    p = settings.read(p)
    given = {name: value for name, value in (("t", t), ("chi2", chi2), ("r", r)) if value is not None}
    if len(given) > 1:
        raise InputError(f"give only one statistic (t, chi2 or r), not {' and '.join(given)}")
    for name, value in given.items():
        if value.is_percent:
            raise InputError(f"a {name} statistic is not a percent (got {value.text!r})")
        if df is None:
            raise InputError(f"a {name} statistic needs its df (degrees of freedom)")
    sidedness = check_sidedness(
        sidedness,
        allowed=(TWO_SIDED,) if chi2 is not None else SIDEDNESS,
        why="chi-squared is read as its upper tail, which has no direction",
    )
    if chi2 is not None and chi2.conventional().hi < 0:
        raise InputError(f"a chi-squared statistic cannot be negative (got {chi2.text!r})")
    if r is not None and abs(r.exact().lo) >= 1:
        raise InputError(f"a correlation r must lie between -1 and 1, exclusive (got {r.text!r})")
    if df is not None:
        whole_number(df, "df", minimum=1, what="a degrees-of-freedom count")

    missing = "No t, chi2 or r statistic was given, so nothing is tested." if not given else untested_p(p)
    if missing is not None:
        return StatisticToPResult(tier=Tier.NOT_CHECKABLE, experimental=experimental, explanation=missing)
    assert p is not None and df is not None
    [(name, printed)] = given.items()

    methods: dict[str, Method]
    tail_of = {}
    shown = {"t": "t", "chi2": "χ²", "r": "r"}[name]
    statistic = f"{shown}({df}) = {printed.text}"
    if chi2 is not None:
        methods = {CHI2_METHOD: upper_tail(chi2, lambda x: float(chi2_distribution.sf(x, df)))}
    else:
        def t_tail(x: float) -> float:
            return float(t_distribution.sf(x, df))

        to_t = _r_to_t(df) if r is not None else None
        tail_of = {f"{name} {tail.value}": tail for tail in tails(sidedness)}
        methods = {
            method: printed_p_method(printed, tail, [t_tail], to_statistic=to_t, sign_as_printed=r is not None)
            for method, tail in tail_of.items()
        }
        if to_t is not None:
            i = printed.conventional()
            statistic += f" (t from {Range(to_t(float(i.lo)), to_t(float(i.hi))).shown(digits=4)})"

    comparison = compare(p, methods)
    gives = readings_text(comparison.methods_tried, tail_of) if tail_of else comparison.recomputed
    stated = f"{statistic} gives p from {gives}; the reported p {p.text!r} claims {comparison.reported_interval}"
    return StatisticToPResult(experimental=experimental, **judged(
        p=p, methods=methods, comparison=comparison, declared=ordinary_p, inputs=(name, "df", "p"), stated=stated,
        values="the statistic or p", settings=settings, notes=one_sided_note(sidedness, comparison.methods_tried, tail_of),
    ))
