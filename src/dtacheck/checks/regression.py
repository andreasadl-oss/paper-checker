"""Regression statistics (catalogue check #14, first part).

Question answered: do a regression row's coefficient, standard error,
test statistic and p-value agree with one another?

Implements Heathers (2025) §4.2.6, "Checking regression statistics": "the
unstandardised regression coefficient (B) divided by the standard error
(SE) equals the t-value, (t) and the p-value shown should be congruent
with that t-value". The null value B0 is taken as 0, as in every regression
table.

**Readings of the coefficient.** A logistic model's row is often printed
with the odds ratio exp(B) in the coefficient column, next to the SE of
B, or next to the delta-method SE of the odds ratio (Stata's `logistic`
prints SE(OR) = OR SE(B)); papers mix these, even within one table. So
three readings are tried, and the row is flagged only if none fits:

    coefficient = B:                     |t| = |B| / SE
    coefficient = OR, SE of ln OR:       |t| = |ln OR| / SE
    coefficient = OR, delta-method SE:   |t| = OR |ln OR| / SE

The odds-ratio readings are tried only for a coefficient printed
non-negative. A linear model's B is tried under them as well; that only
ever removes a flag.

**Readings of the statistic.** The printed statistic is read as |t| (or
|z|), and, when printed without a minus sign, also as t²: SPSS's logistic
table prints "Wald" = (B / SE)², a χ² with 1 df, and a single coefficient
is sometimes tested with F(1, df) = t². Each t² variant is named with
"statistic = t² (Wald χ², F)"; p is then read from |t| = sqrt(statistic).
Trying t² costs power: a wrong statistic can happen to match some
reading squared.

**p.** p is the tail of the statistic: z (normal) and t, each two-sided
(2 tail(|t|)) and one-sided in the data's direction (tail(|t|)), unless
an entered sidedness says otherwise (`dtacheck.sidedness`): `one-sided`
tries both tails, `greater` tail(t) and `less` tail(-t), so p may then be
above .5. The direction is the sign of the coefficient
(B > 0, or OR > 1): t has the sign of B, or of ln OR under the odds-ratio
readings. Without a coefficient and SE, it is the sign of a statistic
printed negative; one printed without a sign may be |t|, so both signs
are honest. A stated direction that is flagged while the other one fits keeps
the flag and carries the note `fits-opposite-direction`. With nothing entered, a p that fits only one-sided carries
the note `one-sided-not-stated`. t uses the residual df when it is given. Tables often leave df out; then any df is possible, and since
the t tail falls as df rises, p at a given |t| may be anywhere from the z
tail to the t(1) tail ("t, df not given"). That is a wide span, so
without df a p is flagged only when it is beyond both ends. When the
statistic is printed, p is recomputed from the t values that both the
coefficient and SE and the printed statistic allow (or from the
coefficient and SE alone if those do not meet, which fails that variant
on the statistic anyway), and each variant must fit both
(`compare_joint`).

**The sign of the statistic, one way only.** t has the sign of B, or of
ln OR under the odds-ratio readings. Some tables print |t|, so a
statistic printed without a minus sign is compared as |t| and never by
sign. One printed with a minus sign is compared with its sign: it fits
only a reading that is negative there (B < 0, or OR < 1).

**Which values are needed.** The values are related only in these ways:
the statistic and p (p from the statistic), and the coefficient and SE
with the statistic or p. Any other set (a coefficient and SE alone; a
coefficient without its SE) rules nothing out: NOT_CHECKABLE.

**Rounded inputs.** Every printed value stands for its rounding interval
(`dtacheck.recompute`). |t| ranges from the smallest |coefficient| term
over the largest SE to the largest over the smallest; an SE that rounds to
0 allows any |t|. The tail falls as |t| rises, so p ranges between the
ends.

This module is pure: no I/O, no LLM.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from typing import Callable

from scipy.stats import norm
from scipy.stats import t as t_distribution

from dtacheck.checks._t_tests import Unsigned
from dtacheck.errors import InputError, whole_number
from dtacheck.recompute import (
    ALPHA, STALT_K, decision_error, valid_alpha, Claim, Method, Range, Reading, RecomputationResult, compare_joint, stalt, valid_stalt_k,
)
from dtacheck.registry import REGISTRY
from dtacheck.reported import Interval, Reported, ReportedP
from dtacheck.result import Tier
from dtacheck.sidedness import notes_opposite_direction, SF, Tail, check_sidedness, either_sign, narrowed, one_sided_note, p_range, tails

__all__ = ["RegressionResult", "check_regression"]

NAME = "regression"
READ_B = "coefficient = B"
READ_OR = "coefficient = OR (SE of ln OR)"
READ_DELTA = "coefficient = OR (delta-method SE)"

# The coefficient term whose ratio to the SE is |t|: low and high ends
# over an interval of coefficients.
_Term = Callable[[Fraction, Fraction], tuple[float, float]]
DF_NOT_GIVEN = "t, df not given"
SQUARED = "statistic = t² (Wald χ², F)"


@dataclass(frozen=True)
class _Form:
    """How the printed statistic relates to |t|: as |t| itself, or as t²."""

    name: str  # "" for |t|: the default, left out of variant names
    from_abs_t: Callable[[float], float]  # increasing on [0, infinity)
    to_abs_t: Callable[[float], float]

    def statistic(self, abs_t: Range) -> Range:
        return Range(self.from_abs_t(abs_t.lo), self.from_abs_t(abs_t.hi))

    def abs_t(self, printed: Interval) -> Range:
        return Range(self.to_abs_t(float(max(printed.lo, Fraction(0)))), self.to_abs_t(float(printed.hi)))


_AS_T = _Form("", lambda x: x, lambda x: x)
_AS_SQUARE = _Form(SQUARED, lambda x: x * x, math.sqrt)


@dataclass(kw_only=True)
class RegressionResult(RecomputationResult):
    pass


def _abs_b(lo: Fraction, hi: Fraction) -> tuple[float, float]:
    if lo <= 0 <= hi:
        return 0.0, float(max(-lo, hi))
    return float(min(abs(lo), abs(hi))), float(max(abs(lo), abs(hi)))


def _abs_ln(lo: Fraction, hi: Fraction) -> tuple[float, float]:
    """|ln OR| over [lo, hi], OR > 0: zero at 1, rising on either side."""
    lo = max(lo, Fraction(0))
    at = [math.inf if lo == 0 else abs(math.log(lo)), abs(math.log(hi))]
    return (0.0 if lo <= 1 <= hi else min(at)), max(at)


def _or_abs_ln(lo: Fraction, hi: Fraction) -> tuple[float, float]:
    """OR |ln OR| over [lo, hi], OR > 0: 0 at 0 and 1, peak 1/e at 1/e,
    rising above 1."""
    lo = max(lo, Fraction(0))

    def g(x: Fraction) -> float:
        return 0.0 if x == 0 else float(x) * abs(math.log(x))

    at = [g(lo), g(hi)]
    low = 0.0 if lo <= 1 <= hi else min(at)
    high = max(at + ([1 / math.e] if lo <= 1 / math.e <= hi else []))
    return low, high


_READINGS: dict[str, _Term] = {READ_B: _abs_b, READ_OR: _abs_ln, READ_DELTA: _or_abs_ln}


def _signed_b(lo: Fraction, hi: Fraction) -> tuple[float, float]:
    return float(lo), float(hi)


def _ln(lo: Fraction, hi: Fraction) -> tuple[float, float]:
    """ln OR over [lo, hi], OR > 0: rising."""
    lo = max(lo, Fraction(0))
    return (-math.inf if lo == 0 else math.log(lo)), math.log(hi)


def _or_ln(lo: Fraction, hi: Fraction) -> tuple[float, float]:
    """OR ln OR over [lo, hi], OR > 0: 0 at 0, lowest (-1/e) at 1/e, then rising."""
    lo = max(lo, Fraction(0))

    def g(x: Fraction) -> float:
        return 0.0 if x == 0 else float(x) * math.log(x)

    low = -1 / math.e if lo <= 1 / math.e <= hi else min(g(lo), g(hi))
    return low, max(g(lo), g(hi))


_SIGNED_READINGS: dict[str, _Term] = {READ_B: _signed_b, READ_OR: _ln, READ_DELTA: _or_ln}


def _signed_ratio_method(term: _Term, coefficient: Reported, se: Reported) -> Method:
    """t = term(coefficient) / SE, with its sign, over the inputs' intervals
    (SE > 0, so t has the sign of the term)."""

    def method(reading: Reading) -> Range:
        c, s = reading(coefficient), reading(se)
        lo, hi = term(c.lo, c.hi)
        s_lo, s_hi = float(max(s.lo, Fraction(0))), float(s.hi)

        def over(x: float, se: float) -> float:
            if x == 0:
                return 0.0
            return math.copysign(math.inf, x) if se == 0 else x / se

        # The smallest t divides the lowest term by the SE that makes it
        # smallest: the largest SE if the term is positive, the smallest if negative.
        return Range(over(lo, s_hi if lo >= 0 else s_lo), over(hi, s_lo if hi >= 0 else s_hi))

    return method


def _ratio_method(term: _Term, coefficient: Reported, se: Reported) -> Method:
    """|t| = term(coefficient) / SE over the inputs' intervals."""

    def method(reading: Reading) -> Range:
        c, s = reading(coefficient), reading(se)
        lo, hi = term(c.lo, c.hi)
        s_lo, s_hi = float(max(s.lo, Fraction(0))), float(s.hi)  # s.hi > 0: an SE printed without a minus sign rounds from above 0
        return Range(lo / s_hi, math.inf if s_lo == 0 or math.isinf(hi) else hi / s_lo)

    return method


_Pieces = Callable[[Reading], list[Range]]  # signed t values, in up to two pieces


def _p_method(t_values: _Pieces, tail: Tail, sfs: list[SF]) -> Method:
    """p under one reading over signed t values and the distribution's
    tails (one per end of the df range)."""
    return lambda reading: p_range(tail, t_values(reading), sfs)


def _z_tail(x: float) -> float:
    return float(norm.sf(x))


def _t_tail(df: int) -> SF:
    return lambda x: float(t_distribution.sf(x, df))


def _signed_from_ratio(signed: Method, statistic: Reported | None, form: _Form) -> _Pieces:
    """The signed t values the coefficient and SE allow, narrowed by the
    printed statistic if any: with its sign if printed negative, else by
    |t|. If they do not meet, all the coefficient and SE allow (that variant
    then fails on the statistic anyway)."""

    def method(reading: Reading) -> list[Range]:
        t = signed(reading)
        if statistic is None:
            return [t]
        printed = reading(statistic)
        if statistic.is_negative:
            lo, hi = max(t.lo, float(printed.lo)), min(t.hi, float(printed.hi))
            return [Range(lo, hi)] if lo <= hi else [t]
        return narrowed(t, form.abs_t(printed))

    return method


def _signed_from_statistic(statistic: Reported, form: _Form) -> _Pieces:
    """The signed t values a printed statistic allows on its own: its own
    interval if printed negative, else |t| of either sign (it may be |t|)."""

    def method(reading: Reading) -> list[Range]:
        printed = reading(statistic)
        if statistic.is_negative:
            return [Range(float(printed.lo), float(printed.hi))]
        return either_sign(form.abs_t(printed))

    return method


def _statistic_method(ratio: Method, form: _Form) -> Method:
    return lambda reading: form.statistic(ratio(reading))


def _joined(*parts: str) -> str:
    return ", ".join(part for part in parts if part)


def _not_percent(name: str, r: Reported | None) -> None:
    if r is not None and r.is_percent:
        raise InputError(f"{name} is not a percent (got {r.text!r})")


@notes_opposite_direction
def check_regression(
    *,
    coefficient: Reported | None = None,
    se: Reported | None = None,
    statistic: Reported | None = None,
    p: ReportedP | None = None,
    df: int | None = None,
    sidedness: str | None = None,
    stalt_k: int = STALT_K, alpha: Fraction | float | str = ALPHA,
) -> RegressionResult:
    """Do a regression row's `coefficient`, `se`, test `statistic` (t or z)
    and `p` agree?

    The coefficient is read as B and as an odds ratio (with the SE of
    ln OR, or the delta-method SE of the OR); the statistic as |t| and,
    unless printed negative, as t² (SPSS's Wald χ², F(1, df)); p as the z
    tail and the t tail (at `df` when given, else at any df), each one-
    and two-sided (one-sided in the data's direction), unless `sidedness` says which
    ("two-sided", "one-sided", or "greater"/"less": the direction is the
    sign of the coefficient, B > 0 or OR > 1); with nothing entered, a p
    that fits only one-sided carries the note `one-sided-not-stated`. Every
    printed value is read as the interval it could have been rounded from. A statistic printed negative must fit a
    reading that is negative there; one printed without a sign is compared
    as |t|. INFEASIBLE only if no variant fits
    every reported value under any accepted rounding; UNUSUAL_ROUNDING if
    one fits only when a value was truncated; NOT_CHECKABLE unless the
    statistic and p, or the coefficient and SE with the statistic or p,
    are given. A negative SE, a percent value or a df below 1 is an input
    error.

    Implements Heathers (2025) §4.2.6, Checking regression statistics.
    """
    experimental = REGISTRY[NAME].experimental
    stalt_k, alpha = valid_stalt_k(stalt_k), valid_alpha(alpha)
    p = p.at_alpha(alpha) if p is not None else None
    sidedness = check_sidedness(sidedness)
    for name, value in (("coefficient", coefficient), ("se", se), ("statistic", statistic)):
        _not_percent(name, value)
    if se is not None and se.is_negative:
        raise InputError(f"an SE cannot be negative (got {se.text!r})")
    if df is not None:
        whole_number(df, "df", minimum=1, what="a degrees-of-freedom count")
    if p is not None and p.conventional() == Interval(Fraction(0), Fraction(1)):
        p = None  # a claim every p meets tests nothing

    has_ratio = coefficient is not None and se is not None
    if not ((has_ratio and (statistic is not None or p is not None)) or (statistic is not None and p is not None)):
        return RegressionResult(
            tier=Tier.NOT_CHECKABLE,
            experimental=experimental,
            explanation=(
                "Nothing to test: the values agree or disagree only as the statistic and p, "
                "or the coefficient and SE with the statistic or p (a p claim that allows every p tests nothing)."
            ),
        )

    unsigned = None if statistic is None else statistic.unsigned()
    claims: dict[str, Claim] = {}
    if unsigned is not None and statistic is not None:
        # One way only: a statistic printed negative keeps its sign.
        claims["statistic"] = statistic if statistic.is_negative else Unsigned(statistic.text, unsigned)
    if p is not None:
        claims["p"] = p

    readings: dict[str, Method] = {}
    if has_ratio and coefficient is not None and se is not None:
        or_possible = coefficient.conventional().hi > 0 and not coefficient.is_negative
        readings = {
            name: _ratio_method(term, coefficient, se)
            for name, term in _READINGS.items()
            if name == READ_B or or_possible
        }
    # With df unknown, p at a given t lies between the z tail (df -> infinity)
    # and the t(1) tail: the t tail is monotone in df.
    t_name = DF_NOT_GIVEN if df is None else f"t({df})"
    t_sfs: list[SF] = [_z_tail, _t_tail(1)] if df is None else [_t_tail(df)]
    tails_of: dict[str, tuple[list[SF], Tail]] = {}
    z_sfs: list[SF] = [_z_tail]
    for name, sfs in (("z", z_sfs), (t_name, t_sfs)):
        for tail in tails(sidedness):
            tails_of[f"{name} {tail.value}"] = (sfs, tail)
    tail_of: dict[str, Tail] = {}

    # A statistic printed without a minus sign may be t² (SPSS's Wald χ², an F(1, df)).
    forms = [_AS_T] + ([_AS_SQUARE] if statistic is not None and not statistic.is_negative else [])
    variants: dict[str, dict[str, Method]] = {}
    if readings:
        for reading, ratio in readings.items():
            assert coefficient is not None and se is not None
            signed = _signed_ratio_method(_SIGNED_READINGS[reading], coefficient, se)
            for form in forms if unsigned is not None else [_AS_T]:
                methods: dict[str, Method] = {}
                if statistic is not None and statistic.is_negative:
                    methods["statistic"] = signed
                elif unsigned is not None:
                    methods["statistic"] = _statistic_method(ratio, form)
                if p is None:
                    variants[_joined(reading, form.name)] = methods
                    continue
                source = _signed_from_ratio(signed, statistic, form)
                for dist, (sfs, tail) in tails_of.items():
                    name = _joined(reading, form.name, dist)
                    variants[name] = {**methods, "p": _p_method(source, tail, sfs)}
                    tail_of[name] = tail
    else:
        assert statistic is not None
        claims.pop("statistic")
        for form in forms:
            for dist, (sfs, tail) in tails_of.items():
                name = _joined(form.name, dist)
                variants[name] = {"p": _p_method(_signed_from_statistic(statistic, form), tail, sfs)}
                tail_of[name] = tail
    comparison = compare_joint(claims, variants)

    tested = (("coefficient", "se") if readings else ()) + (("statistic",) if statistic is not None else ())
    if p is not None:
        tested += ("p",) + (("df",) if df is not None else ())
    names = ", ".join(m.method for m in comparison.methods_tried)
    source_text = (
        "the coefficient and SE" + (" (p from the t they and the reported statistic both allow)" if unsigned is not None and p is not None else "")
        if readings
        else "the reported statistic"
    )
    stated = (
        f"Recomputed from {source_text}, over all variants: {comparison.recomputed}; "
        f"the paper reports {comparison.reported}, which claims {comparison.reported_interval}"
        + (
            ""
            if not readings or statistic is None
            else " (statistic compared with its sign)"
            if statistic.is_negative
            else " (statistic compared without its sign)"
        )
    )
    what = " and ".join(claims)
    explanation = {
        Tier.FEASIBLE: f"{stated}. Reproduced by: {', '.join(comparison.matched)}.",
        Tier.UNUSUAL_ROUNDING: (
            f"{stated}. Reproduced only if a value was truncated instead of rounded, "
            f"by: {', '.join(comparison.matched)}."
        ),
        Tier.INFEASIBLE: (
            f"{stated}. No variant tried ({names}) reproduces the reported {what} "
            "under any conventional rounding or truncation."
        ),
    }[comparison.tier]
    if not readings and (coefficient is not None or se is not None):
        given = "coefficient" if coefficient is not None else "SE"
        missing = "its SE" if coefficient is not None else "its coefficient"
        explanation += f" The {given} was given without {missing}, so it is not tested."
    gap, p_notes = stalt(p, comparison.readings(), stalt_k)
    p_notes += decision_error(p, comparison.readings(), alpha)
    return RegressionResult(
        tier=comparison.tier,
        inputs_tested=tested,
        experimental=experimental,
        explanation=explanation,
        notes=one_sided_note(sidedness, comparison.methods_tried, tail_of) + p_notes,
        threshold_gap=gap,
        **comparison.evidence(),
    )
