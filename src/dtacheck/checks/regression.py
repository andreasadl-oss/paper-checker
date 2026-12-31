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

**What may be a flag** (issue #80, ADR 0023). Some programs print a
likelihood-ratio χ² (Firth's logistic regression among them) in the
statistic column, and its p beside it. It is not (B / SE)², and cannot be
recomputed from the row. So each value is tested only if declared, and else
compared, with a note that says what it fits:

- the statistic against B / SE, if `statistic_name` says that the paper calls
  it t, z or Wald. Else: `fits-b-over-se`, or `fits-no-computed-test`. The name
  does not narrow the readings: t² is tried for each.
- p, if it is declared the ordinary p (`ordinary_p`, `dtacheck.ordinary_p`).
  Else: `fits-ordinary-p`, `fits-non-default-p` (Bonferroni) or
  `fits-no-computed-test`.

Both declared, one reading must give both. Otherwise p may follow from the
printed statistic alone or from the coefficient and SE alone; but beside a named
statistic that fits, an undeclared p is compared under the readings that fit it.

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
from dataclasses import dataclass, replace
from fractions import Fraction
from typing import Callable

from scipy.stats import norm
from scipy.stats import t as t_distribution

from dtacheck.checks._t_tests import Unsigned
from dtacheck.errors import InputError, whole_number
from dtacheck.ordinary_p import FITS_NO_COMPUTED_TEST, RESTS_ON_ORDINARY_P, bonferroni, undeclared
from dtacheck.recompute import (
    ALPHA, STALT_K, Comparison, Method, PSettings, Range, Reading, RecomputationResult, compare_joint,
)
from dtacheck.registry import REGISTRY, STATISTIC_NAMES
from dtacheck.reported import ANY_ROUNDING, Interval, Printed, Reported, ReportedP
from dtacheck.result import Note, Tier
from dtacheck.sidedness import notes_opposite_direction, SF, Tail, check_sidedness, either_sign, narrowed, one_sided_note, p_range, tails

__all__ = ["FITS_B_OVER_SE", "RegressionResult", "check_regression"]

NAME = "regression"
FITS_B_OVER_SE = "fits-b-over-se"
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


def _unnamed(printed: str, matched: tuple[str, ...]) -> Note:
    """The note on a statistic that is not named: whether it fits B / SE."""
    if matched:
        return Note(FITS_B_OVER_SE, f"the reported statistic {printed!r} fits the coefficient and SE ({', '.join(matched)}). "
                    "It was not named t, z or Wald, so this is no pass")
    return Note(FITS_NO_COMPUTED_TEST, f"the coefficient and SE do not give the reported statistic {printed!r}. That is no error "
                "by itself (it may be a likelihood-ratio χ²), but it is worth looking up what the paper calls it")


def _together(comparisons: list[Comparison]) -> Comparison:
    """The evidence of what is tested and what is not, in the order given."""
    first = comparisons[0]

    def joined(field: str) -> str:
        return "; ".join(getattr(c, field) for c in comparisons)

    return replace(
        first, reported=joined("reported"), reported_interval=joined("reported_interval"), recomputed=joined("recomputed"),
        methods_tried=tuple(m for c in comparisons for m in c.methods_tried),
        matched=tuple(m for c in comparisons for m in c.matched),
    )


@notes_opposite_direction
def check_regression(
    *,
    coefficient: Reported | None = None,
    se: Reported | None = None,
    statistic: Reported | None = None,
    p: ReportedP | None = None,
    df: int | None = None,
    sidedness: str | None = None,
    statistic_name: str | None = None,
    ordinary_p: bool = False,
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
    as |t|.

    `statistic_name` is what the paper calls the statistic ("t", "z" or
    "wald"); without it the statistic is not tested against the coefficient
    and SE. `ordinary_p` declares p to be the statistic's ordinary p; without
    it p is not tested. A value that is not tested has a note that says what
    it fits.

    INFEASIBLE only if no variant fits
    every tested value under any accepted rounding; UNUSUAL_ROUNDING if
    one fits only when a value was truncated or rounded twice; NOT_CHECKABLE
    if none is tested: neither is declared, or not enough is given (the
    statistic and p, or the coefficient and SE with the statistic or p). A negative SE, a percent value or a df below 1 is an input
    error.

    Implements Heathers (2025) §4.2.6, Checking regression statistics.
    """
    experimental = REGISTRY[NAME].experimental
    settings = PSettings.checked(stalt_k, alpha)
    p = settings.read(p)
    sidedness = check_sidedness(sidedness)
    if statistic_name is not None and statistic_name not in STATISTIC_NAMES:
        raise InputError(f"statistic_name must be one of {', '.join(STATISTIC_NAMES)} (got {statistic_name!r})")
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

    # One way only: a statistic printed negative keeps its sign.
    claims: dict[str, Printed] = {}
    if statistic is not None and has_ratio:
        claims["statistic"] = statistic if statistic.is_negative else Unsigned(statistic.text, statistic.unsigned())
    if p is not None:
        claims["p"] = p

    signed: dict[str, Method] = {}
    abs_ratio: dict[str, Method] = {}
    if has_ratio:
        assert coefficient is not None and se is not None
        or_possible = coefficient.conventional().hi > 0 and not coefficient.is_negative
        for reading, term in _READINGS.items():
            if reading == READ_B or or_possible:
                abs_ratio[reading] = _ratio_method(term, coefficient, se)
                signed[reading] = _signed_ratio_method(_SIGNED_READINGS[reading], coefficient, se)
    # With df unknown, p at a given t lies between the z tail (df -> infinity)
    # and the t(1) tail: the t tail is monotone in df.
    t_name = DF_NOT_GIVEN if df is None else f"t({df})"
    t_sfs: list[SF] = [_z_tail, _t_tail(1)] if df is None else [_t_tail(df)]
    z_sfs: list[SF] = [_z_tail]
    tail_of: dict[str, Tail] = {}

    def p_methods(label: str, source: _Pieces) -> dict[str, Method]:
        """p from the t values of `source`, from z and t under each tail."""
        methods = {}
        for dist, sfs in (("z", z_sfs), (t_name, t_sfs)):
            for tail in tails(sidedness):
                name = _joined(label, f"{dist} {tail.value}")
                methods[name] = _p_method(source, tail, sfs)
                tail_of[name] = tail
        return methods

    # A statistic printed without a minus sign may be t² (SPSS's Wald χ², an F(1, df)).
    forms = [_AS_T] + ([_AS_SQUARE] if statistic is not None and not statistic.is_negative else [])
    of_statistic: dict[str, Method] = {}  # the statistic, by reading of the coefficient and the statistic
    p_of: dict[str, dict[str, Method]] = {}  # and under each, p from the t values both allow
    if "statistic" in claims:
        assert statistic is not None
        for reading in signed:
            for form in forms:
                name = _joined(reading, form.name)
                of_statistic[name] = signed[reading] if statistic.is_negative else _statistic_method(abs_ratio[reading], form)
                p_of[name] = p_methods(name, _signed_from_ratio(signed[reading], statistic, form))
    # p from the printed statistic alone, and from the coefficient and SE alone.
    p_alone: dict[str, Method] = {}
    if statistic is not None:
        for form in forms:
            p_alone |= p_methods(form.name, _signed_from_statistic(statistic, form))
    for reading in signed:
        p_alone |= p_methods(reading, _signed_from_ratio(signed[reading], None, _AS_T))

    named = statistic_name is not None
    notes: tuple[Note, ...] = ()
    explanation = ""
    untested: list[Comparison] = []
    tested_claims: dict[str, Printed] = {}
    variants: dict[str, dict[str, Method]] = {}
    ordinary = p_alone  # what an ordinary p may be, for what else p fits
    by_statistic = None
    if "statistic" in claims:
        by_statistic = compare_joint({"statistic": claims["statistic"]}, {n: {"statistic": m} for n, m in of_statistic.items()})
        if named:
            tested_claims["statistic"] = claims["statistic"]
            variants = {n: {"statistic": m} for n, m in of_statistic.items()}
            if by_statistic.matched:
                ordinary = {n: m for name in by_statistic.matched for n, m in p_of[name].items()}
        else:
            untested.append(by_statistic)
            notes += (_unnamed(claims["statistic"].text, by_statistic.matched),)
            explanation += (" The statistic was not tested against the coefficient and SE: it was not entered as a t, z or Wald "
                            "statistic (statistic_name), and a correct one may be a likelihood-ratio χ².")
    ordinary = dict(sorted(ordinary.items(), key=lambda m: tail_of[m[0]] is not Tail.TWO_SIDED))  # as `bonferroni` takes them
    if p is not None:
        if ordinary_p:
            tested_claims["p"] = p
            variants = (
                {n: {"statistic": of_statistic[name], "p": m} for name in of_statistic for n, m in p_of[name].items()}
                if "statistic" in tested_claims else {n: {"p": m} for n, m in p_alone.items()}
            )
        else:
            by_p = compare_joint({"p": p}, {n: {"p": m} for n, m in ordinary.items()})
            corrected = () if by_p.matched else tuple(
                replace(m, recomputed=f"p: {m.recomputed}") for m in bonferroni(p, ordinary))
            others = tuple(m.method for m in corrected)
            untested.append(replace(by_p, methods_tried=by_p.methods_tried + corrected, matched=by_p.matched + others))
            notes += (undeclared(p, by_p.matched, others),)
            explanation += (" The p was not tested: it was not entered as the ordinary p of the statistic (ordinary_p), and a "
                            "correct p may be corrected, adjusted or from another test.")
    if not variants:
        shown = _together(untested)
        return RegressionResult(
            tier=Tier.NOT_CHECKABLE, experimental=experimental, notes=notes,
            explanation=f"Recomputed over all variants: {shown.recomputed}; the paper reports {shown.reported}, which claims "
                        f"{shown.reported_interval}.{explanation}",
            **shown.evidence(),
        )
    comparison = compare_joint(tested_claims, variants)
    p_tested = "p" in tested_claims

    tested = (("coefficient", "se") if has_ratio else ()) + (("statistic",) if named and has_ratio and statistic is not None else ())
    if p_tested:
        if statistic is not None and "statistic" not in tested:
            tested += ("statistic",)
        tested += ("p",) + (("df",) if df is not None else ())
    names = ", ".join(m.method for m in comparison.methods_tried)
    source_text = (
        "the reported statistic" if not has_ratio
        else "the coefficient and SE" if statistic is None or not p_tested
        else "the coefficient and SE (p from the t they and the reported statistic both allow)" if named
        else "the reported statistic, or the coefficient and SE"
    )
    stated = (
        f"Recomputed from {source_text}, over all variants: {comparison.recomputed}; "
        f"the paper reports {comparison.reported}, which claims {comparison.reported_interval}"
        + (
            ""
            if "statistic" not in tested_claims or statistic is None
            else " (statistic compared with its sign)"
            if statistic.is_negative
            else " (statistic compared without its sign)"
        )
    )
    what = " and ".join(tested_claims)
    outcome = {
        Tier.FEASIBLE: f"{stated}. Reproduced by: {', '.join(comparison.matched)}.",
        Tier.UNUSUAL_ROUNDING: (
            f"{stated}. Reproduced only if a value was {comparison.how_rounded}, "
            f"by: {', '.join(comparison.matched)}."
        ),
        Tier.INFEASIBLE: (
            f"{stated}. No variant tried ({names}) reproduces the reported {what} "
            f"under {ANY_ROUNDING}."
        ),
    }[comparison.tier]
    if comparison.tier is Tier.INFEASIBLE:
        if "statistic" in tested_claims:
            outcome += f" This rests on the statistic being named {statistic_name}: check that the paper calls it that."
        if p_tested and p is not None and (by_statistic is None or not named or by_statistic.matched):
            fits = ", ".join(m.method for m in bonferroni(p, ordinary))
            outcome += f" {RESTS_ON_ORDINARY_P}" + (f" The p would fit as: {fits}." if fits else "")
    explanation = outcome + explanation
    if not has_ratio and (coefficient is not None or se is not None):
        given = "coefficient" if coefficient is not None else "SE"
        missing = "its SE" if coefficient is not None else "its coefficient"
        explanation += f" The {given} was given without {missing}, so it is not tested."
    gap = ""
    if p_tested:
        gap, p_notes = settings.notes(p, comparison.readings())
        notes += one_sided_note(sidedness, comparison.methods_tried, tail_of) + p_notes
    return RegressionResult(
        tier=comparison.tier,
        inputs_tested=tested,
        experimental=experimental,
        explanation=explanation,
        notes=notes,
        threshold_gap=gap,
        **_together([comparison, *untested]).evidence(),
    )
