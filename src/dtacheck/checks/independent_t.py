"""Independent-samples t-test (catalogue check #6).

Question answered: does any standard reading of an independent-samples
t-test reproduce the reported t and/or p from the two groups' means, SDs
and sizes?

Implements Heathers (2025) §4.2.1, "Independent-sample t-tests": t is the
difference in means over the standard error of the difference, and p
follows from t and the degrees of freedom. A paper may use Student's or
Welch's test without saying which (the book's note, p. 13), and may print
a one- or two-sided p, so Student and Welch are each tried two-sided and
one-sided, and the result is flagged only if none fits:

    Student: se^2 = sp^2 (1/n1 + 1/n2),
             sp^2 = ((n1 - 1) sd1^2 + (n2 - 1) sd2^2) / (n1 + n2 - 2),
             df = n1 + n2 - 2
    Welch:   se^2 = a + b,  a = sd1^2 / n1,  b = sd2^2 / n2,
             df = (a + b)^2 / (a^2 / (n1 - 1) + b^2 / (n2 - 1))
    t = (mean1 - mean2) / se;  p = 2 tail(|t|, df) two-sided,
                               tail(t, df) one-sided (greater), tail(-t, df) one-sided (less)

**Rounded inputs.** Every printed mean and SD stands for its rounding
interval (`dtacheck.recompute`). The difference in means is an interval
and both standard errors grow with each SD, so |t| ranges from the
smallest |difference| over the largest se to the largest over the
smallest. Welch's df depends only on r = a / b and rises to its peak
n1 + n2 - 2 at r = (n1 - 1) / (n2 - 1), falling on either side, so its
range is found from the ends of r's interval and that peak. The t tail
falls as |t| rises and as df rises, so p ranges between the corners.

**Sidedness** (`dtacheck.sidedness`). The direction is that of
mean1 - mean2 ("greater": the alternative mean1 > mean2). With nothing
entered, a one-sided p is read in the direction of the data (at most .5),
as the book does, and a p that fits only one-sided carries the note
`one-sided-not-stated`. An entered sidedness sets the variants:
`two-sided`, `one-sided` (both tails, the opposite one included),
`greater` or `less` (that tail only, so p may be above .5). If the printed means let the difference take both signs, both
tails are honest readings of either direction, and the p range says so.
A stated direction that is flagged while the other one fits keeps
the flag and carries the note `fits-opposite-direction`.

**When a value is tested** (`dtacheck.checks._by_df`, ADR 0022). A t only if
its printed df (`df`) is Student's (n1 + n2 - 2), or Welch's, printed with
decimals or with Welch's test named; else it may be the t of an ANCOVA, a
paired or a post hoc test. A p only if it is declared the ordinary one
(`ordinary_p`), and the test is known by that df or, for a p alone, by name
(`test`).

**t and p are matched apart**, each by any of these tests: a paper may print
Student's t beside Welch's p (SPSS shows both). Whether p follows from the
printed t is `statistic-to-p`'s question. The sign of a reported t is
ignored: which group comes first is arbitrary, and the direction comes from
the means. Treating df and t as independent ranges widens p slightly;
that leans towards feasibility.

This module is pure: no I/O, no LLM.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from typing import Callable

from dtacheck.checks._t_tests import (
    Unsigned,
    abs_difference,
    difference,
    signed_t_range,
    t_range,
    t_tails,
)
from dtacheck.checks._by_df import checked_test, judged_by_df, printed_df
from dtacheck.errors import InputError, whole_number
from dtacheck.recompute import (
    ALPHA, STALT_K, Method, PSettings, Range, Reading, RecomputationResult, compare,
)
from dtacheck.registry import INDEPENDENT_T_TESTS, REGISTRY
from dtacheck.reported import Interval, Reported, ReportedP
from dtacheck.result import Tier
from dtacheck.sidedness import notes_opposite_direction, Tail, check_sidedness, p_range, tails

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
class _TAndDf:
    """|t|, signed t (mean1 - mean2 over se) and df over the rounding
    intervals of the inputs."""

    t: Range
    signed: Range
    df: Range


def _n(name: str, value: int) -> int:
    return whole_number(value, name, minimum=2, what="a group size", why="for a t-test")


def _not_percent(name: str, value: Reported) -> Reported:
    if value.is_percent:
        raise InputError(
            f"{name} is read as printed, without a percent sign (got {value.text!r}); "
            "enter means and SDs on the scale the paper prints them"
        )
    return value


def _t_and_df(
    reading: Reading, one: _Group, two: _Group, se2: tuple[Fraction, Fraction], df: Range
) -> _TAndDf:
    return _TAndDf(
        t_range(abs_difference(reading, one.mean, two.mean), se2),
        signed_t_range(difference(reading, one.mean, two.mean), se2),
        df,
    )


def _student(reading: Reading, one: _Group, two: _Group) -> _TAndDf:
    df = one.n + two.n - 2
    (a_lo, a_hi), (b_lo, b_hi) = one.sd_squared(reading), two.sd_squared(reading)
    k = Fraction(1, one.n) + Fraction(1, two.n)
    se2 = (
        ((one.n - 1) * a_lo + (two.n - 1) * b_lo) / df * k,
        ((one.n - 1) * a_hi + (two.n - 1) * b_hi) / df * k,
    )
    return _t_and_df(reading, one, two, se2, Range(df, df))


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
    return _t_and_df(reading, one, two, se2, Range(min(ends), df_hi))


_FAMILIES: dict[str, Callable[[Reading, _Group, _Group], _TAndDf]] = {"Student": _student, "Welch": _welch}


def _t_method(family: str, one: _Group, two: _Group) -> Method:
    return lambda reading: _FAMILIES[family](reading, one, two).t


def _p_method(family: str, tail: Tail, one: _Group, two: _Group) -> Method:
    def method(reading: Reading) -> Range:
        test = _FAMILIES[family](reading, one, two)
        return p_range(tail, [test.signed], t_tails(test.df))

    return method


@notes_opposite_direction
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
    sidedness: str | None = None,
    df: Reported | None = None,
    test: str | None = None,
    ordinary_p: bool = False,
    stalt_k: int = STALT_K, alpha: Fraction | float | str = ALPHA,
) -> IndependentTResult:
    """Does any standard independent-samples t-test (Student or Welch, one-
    or two-sided) reproduce the reported `t` and/or `p` from each group's
    mean, SD and size?

    `sidedness` is what the paper states: None (nothing: two-sided and
    one-sided in the data's direction are tried, and a p that fits only
    one-sided carries the note `one-sided-not-stated`), "two-sided",
    "one-sided" (either direction), "greater" or "less" (the direction of
    mean1 - mean2).

    `df` is the t's printed degrees of freedom ("58", "57.4"), `test` the
    test the paper names: "student", "welch" or "other" (not computed
    here: nothing is tested). `ordinary_p` declares that p is the ordinary p
    of its test, not corrected or adjusted. t is tested only if `df` is that
    of Student's test, or of Welch's (printed with decimals, or named); p
    only if it is declared, and the test known by the df or, without a t, its name.

    Means, SDs and t are read as the intervals of true values they could
    have been rounded from; the sign of t is ignored. INFEASIBLE only if some
    tested value fits no variant under any accepted rounding;
    UNUSUAL_ROUNDING if one fits only when a value was truncated or rounded twice;
    NOT_CHECKABLE when nothing is tested. A group size below 2, a negative SD or a percent value is an
    input error.

    Implements Heathers (2025) §4.2.1, Independent-sample t-tests.
    """
    experimental = REGISTRY[NAME].experimental
    settings = PSettings.checked(stalt_k, alpha)
    p = settings.read(p)
    sidedness = check_sidedness(sidedness)
    test = checked_test(test, INDEPENDENT_T_TESTS)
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

    tail_of: dict[str, Tail] = {}
    family_of: dict[str, str] = {}
    methods: dict[str, Method] = {}
    for family in _FAMILIES:
        for tail in tails(sidedness):
            name = f"{family} {tail.value}"
            methods[name], tail_of[name], family_of[name] = _p_method(family, tail, one, two), tail, family
    return IndependentTResult(experimental=experimental, **judged_by_df(
        statistic="t",
        printed=compare(Unsigned(t.text, t.unsigned()), {f: _t_method(f, one, two) for f in _FAMILIES}) if t is not None else None,
        p=p, methods=methods, family=family_of, default="Student",
        df=printed_df({"df": df}, exact={"Student": n1 + n2 - 2},
                      approximate={"Welch": ("welch", lambda reading: _welch(reading, one, two).df)}, test=test),
        df_inputs=("df",), test=test, ordinary_p=ordinary_p, settings=settings, inputs=GROUP_INPUTS,
        source="the group means, SDs and ns", misfit="", sidedness=sidedness, tail_of=tail_of,
    ))
