"""Independent-samples t-test (catalogue check #6).

Question answered: does any standard reading of an independent-samples
t-test reproduce the reported t and/or p from the two groups' means, SDs
and sizes?

Implements Heathers (2025) §4.2.1, "Independent-sample t-tests": t is the
difference in means over the standard error of the difference, and p
follows from t and the degrees of freedom. A paper may use Student's or
Welch's test without saying which (the book's note, p. 13), and may print
a one- or two-sided p, so four variants are tried and the result is
flagged only if none fits:

    Student: se^2 = sp^2 (1/n1 + 1/n2),
             sp^2 = ((n1 - 1) sd1^2 + (n2 - 1) sd2^2) / (n1 + n2 - 2),
             df = n1 + n2 - 2
    Welch:   se^2 = a + b,  a = sd1^2 / n1,  b = sd2^2 / n2,
             df = (a + b)^2 / (a^2 / (n1 - 1) + b^2 / (n2 - 1))
    t = (mean1 - mean2) / se;  p = 2 tail(|t|, df) two-sided, tail(|t|, df) one-sided

**Rounded inputs.** Every printed mean and SD stands for its rounding
interval (`dtacheck.recompute`). The difference in means is an interval
and both standard errors grow with each SD, so |t| ranges from the
smallest |difference| over the largest se to the largest over the
smallest. Welch's df depends only on r = a / b and rises to its peak
n1 + n2 - 2 at r = (n1 - 1) / (n2 - 1), falling on either side, so its
range is found from the ends of r's interval and that peak. The t tail
falls as |t| rises and as df rises, so p ranges between the corners.

**t and p together.** The sign of a reported t is ignored: which group
comes first is arbitrary. When t is given, p is recomputed from the |t|
values that both the inputs and the reported t allow (or from the inputs
alone if those do not meet, which fails that variant on t anyway), and each
variant must fit both values (`compare_joint`). With t alone, sidedness
is untested and only Student and Welch are tried. A one-sided p is read
as the tail in the direction of the data, so it is at most .5; a
one-sided test in the opposite direction (p = 1 - tail, above .5) is not
one of the four variants and is flagged. Treating df and |t| as
independent ranges widens p slightly; that leans towards feasibility.

This module is pure: no I/O, no LLM.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from typing import Callable

from scipy.stats import t as t_distribution

from dtacheck.errors import InputError
from dtacheck.recompute import Claim, Method, Range, Reading, RecomputationResult, compare_joint
from dtacheck.registry import REGISTRY
from dtacheck.reported import Interval, Reported, ReportedP
from dtacheck.result import Tier

__all__ = ["IndependentTResult", "check_independent_t"]

NAME = "independent-t"
GROUP_INPUTS = ("mean1", "sd1", "n1", "mean2", "sd2", "n2")


@dataclass(kw_only=True)
class IndependentTResult(RecomputationResult):
    pass


@dataclass(frozen=True)
class _Group:
    """One group's printed mean and SD, and its size."""

    mean: Reported
    sd: Reported
    n: int

    def sd_squared(self, reading: Reading) -> tuple[Fraction, Fraction]:
        i = reading(self.sd)
        lo = max(i.lo, Fraction(0))  # an SD below 0 is rounding, not data
        return lo * lo, i.hi * i.hi


@dataclass(frozen=True)
class _Unsigned:
    """A reported t, shown as printed but compared without its sign."""

    text: str
    value: Reported

    def conventional(self) -> Interval:
        return self.value.conventional()

    def rounded_or_truncated(self) -> Interval:
        return self.value.rounded_or_truncated()


@dataclass(frozen=True)
class _TAndDf:
    """|t| and df over the rounding intervals of the inputs."""

    t: Range
    df: Range


def _n(name: str, value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise InputError(f"{name} must be a whole number, got {value!r}")
    if value < 2:
        raise InputError(f"{name} is a group size and must be at least 2 for a t-test, got {value}")
    return value


def _not_percent(name: str, value: Reported) -> Reported:
    if value.is_percent:
        raise InputError(
            f"{name} is read as printed, without a percent sign (got {value.text!r}); "
            "enter means and SDs on the scale the paper prints them"
        )
    return value


def _abs_difference(reading: Reading, one: _Group, two: _Group) -> tuple[Fraction, Fraction]:
    m1, m2 = reading(one.mean), reading(two.mean)
    lo, hi = m1.lo - m2.hi, m1.hi - m2.lo
    if lo <= 0 <= hi:
        return Fraction(0), max(-lo, hi)
    return min(abs(lo), abs(hi)), max(abs(lo), abs(hi))


def _t_range(d: tuple[Fraction, Fraction], se2: tuple[Fraction, Fraction]) -> Range:
    lo = float(d[0]) / math.sqrt(float(se2[1]))  # se2[1] > 0: an SD's interval is never just 0
    hi = math.inf if se2[0] == 0 else float(d[1]) / math.sqrt(float(se2[0]))
    return Range(lo, hi)


def _student(reading: Reading, one: _Group, two: _Group) -> _TAndDf:
    df = one.n + two.n - 2
    (a_lo, a_hi), (b_lo, b_hi) = one.sd_squared(reading), two.sd_squared(reading)
    k = Fraction(1, one.n) + Fraction(1, two.n)
    se2 = (
        ((one.n - 1) * a_lo + (two.n - 1) * b_lo) / df * k,
        ((one.n - 1) * a_hi + (two.n - 1) * b_hi) / df * k,
    )
    return _TAndDf(_t_range(_abs_difference(reading, one, two), se2), Range(df, df))


def _welch_df(r: float, n1: int, n2: int) -> float:
    """Welch's df as a function of r = (sd1^2/n1) / (sd2^2/n2)."""
    if math.isinf(r):
        return float(n1 - 1)
    return (1 + r) ** 2 / (r * r / (n1 - 1) + 1 / (n2 - 1))


def _welch(reading: Reading, one: _Group, two: _Group) -> _TAndDf:
    (s1_lo, s1_hi), (s2_lo, s2_hi) = one.sd_squared(reading), two.sd_squared(reading)
    a = (s1_lo / one.n, s1_hi / one.n)
    b = (s2_lo / two.n, s2_hi / two.n)
    se2 = (a[0] + b[0], a[1] + b[1])
    r_lo = float(a[0] / b[1])  # b[1] > 0, as above
    r_hi = math.inf if b[0] == 0 else float(a[1] / b[0])
    ends = (_welch_df(r_lo, one.n, two.n), _welch_df(r_hi, one.n, two.n))
    peak = (one.n - 1) / (two.n - 1)
    df_hi = float(one.n + two.n - 2) if r_lo <= peak <= r_hi else max(ends)
    return _TAndDf(_t_range(_abs_difference(reading, one, two), se2), Range(min(ends), df_hi))


_FAMILIES: dict[str, Callable[[Reading, _Group, _Group], _TAndDf]] = {"Student": _student, "Welch": _welch}
_TAILS = {"two-sided": 2, "one-sided": 1}  # p is this many times the upper tail at |t|


def _narrowed(recomputed: Range, claimed: Interval) -> Range:
    """The |t| values both the inputs and the reported t allow; if they do
    not meet, all the inputs allow (that variant fails on t anyway)."""
    lo, hi = max(recomputed.lo, float(claimed.lo)), min(recomputed.hi, float(claimed.hi))
    return Range(lo, hi) if lo <= hi else recomputed


def _p_range(t: Range, df: Range, tails: int) -> Range:
    lo = tails * float(t_distribution.sf(t.hi, df.hi))
    hi = tails * float(t_distribution.sf(t.lo, df.lo))
    return Range(lo, min(hi, 1.0))


def _t_method(family: str, one: _Group, two: _Group) -> Method:
    return lambda reading: _FAMILIES[family](reading, one, two).t


def _p_method(family: str, tails: int, one: _Group, two: _Group, t: Reported | None) -> Method:
    def method(reading: Reading) -> Range:
        test = _FAMILIES[family](reading, one, two)
        t_values = test.t if t is None else _narrowed(test.t, reading(t))
        return _p_range(t_values, test.df, tails)

    return method


def check_independent_t(
    *,
    mean1: Reported,
    sd1: Reported,
    n1: int,
    mean2: Reported,
    sd2: Reported,
    n2: int,
    t: Reported | None = None,
    p: ReportedP | None = None,
) -> IndependentTResult:
    """Does any standard independent-samples t-test (Student or Welch, one-
    or two-sided) reproduce the reported `t` and/or `p` from each group's
    mean, SD and size?

    Means, SDs and t are read as the intervals of true values they could
    have been rounded from; the sign of t is ignored. INFEASIBLE only if no
    variant fits every reported value under any accepted rounding;
    UNUSUAL_ROUNDING if one fits only when a value was truncated;
    NOT_CHECKABLE when neither t nor a p claim narrower than [0, 1] is
    given. A group size below 2, a negative SD or a percent value is an
    input error.

    Implements Heathers (2025) §4.2.1, Independent-sample t-tests.
    """
    experimental = REGISTRY[NAME].experimental
    one = _Group(_not_percent("mean1", mean1), _not_percent("sd1", sd1), _n("n1", n1))
    two = _Group(_not_percent("mean2", mean2), _not_percent("sd2", sd2), _n("n2", n2))
    for name, sd in (("sd1", sd1), ("sd2", sd2)):
        if sd.conventional().hi < 0:
            raise InputError(f"{name} is an SD and cannot be negative (got {sd.text!r})")
    if t is not None:
        _not_percent("t", t)
    if p is not None and p.conventional() == Interval(Fraction(0), Fraction(1)):
        p = None  # a claim every p meets tests nothing
    if t is None and p is None:
        return IndependentTResult(
            tier=Tier.NOT_CHECKABLE,
            experimental=experimental,
            explanation="Neither a t statistic nor a p-value that rules anything out was given, so nothing is tested.",
        )

    unsigned_t: Reported | None = None
    claims: dict[str, Claim] = {}
    if t is not None:
        unsigned_t = t.unsigned()
        claims["t"] = _Unsigned(t.text, unsigned_t)
    if p is not None:
        claims["p"] = p
    variants: dict[str, dict[str, Method]] = {}
    for family in _FAMILIES:
        if p is None:  # t alone: sidedness is untested
            variants[family] = {"t": _t_method(family, one, two)}
            continue
        for side, tails in _TAILS.items():
            methods = {"p": _p_method(family, tails, one, two, unsigned_t)}
            if unsigned_t is not None:
                methods = {"t": _t_method(family, one, two), **methods}
            variants[f"{family} {side}"] = methods
    comparison = compare_joint(claims, variants)
    tested = tuple(claims)

    what = " and ".join(tested)
    names = ", ".join(m.method for m in comparison.methods_tried)
    source = "the group means, SDs and ns" + (" (p from the |t| they and the reported t both allow)" if t is not None and p is not None else "")
    stated = (
        f"Recomputed from {source}, over all variants: {comparison.recomputed}; "
        f"the paper reports {comparison.reported}, which claims {comparison.reported_interval}"
        + (" (t compared without its sign)" if t is not None else "")
    )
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
    return IndependentTResult(
        tier=comparison.tier,
        inputs_tested=GROUP_INPUTS + tested,
        experimental=experimental,
        explanation=explanation,
        **comparison.evidence(),
    )
