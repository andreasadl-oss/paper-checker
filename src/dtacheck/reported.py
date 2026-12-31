"""Reported values: numbers exactly as printed in a paper.

This is the only place that reads printed numbers. Every check takes
`Reported` objects and asks them for the interval of true values they could
have come from, so every check rounds the same way.

A printed number is a claim about precision as well as value: "87" says
"somewhere in [86.5, 87.5]", "87.0" says "somewhere in [86.95, 87.05]".
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from fractions import Fraction
from functools import lru_cache
from typing import Callable, Protocol

from dtacheck.errors import InputError

__all__ = [
    "ANY_ROUNDING",
    "AnyReading",
    "CUTOFF_METRICS",
    "CutoffRow",
    "Group",
    "Interval",
    "Printed",
    "Reading",
    "Reported",
    "ReportedP",
    "TWICE_ROUNDED",
    "decimal_text",
    "unusual_text",
]

# Digits with an optional decimal point, or a leading-dot form (".87").
# Exponents are refused: papers do not print them, and their precision is
# ambiguous.
_NUMBER = re.compile(r"^(?P<sign>[+-]?)(?P<int>\d*)(?:\.(?P<frac>\d*))?(?P<pct>%?)$")
_MINUS_SIGNS = "−‒–﹣－"  # minus, figure/en dash, small/full-width hyphen-minus


def decimal_text(x: Fraction) -> str:
    """Exact decimal text of a fraction whose denominator is 2^a * 5^b
    (any value built from printed numbers by +, - and halving)."""
    sign, x = ("-" if x < 0 else ""), abs(x)
    decimals = 0
    while (x * 10**decimals).denominator != 1:
        decimals += 1
    digits = str(int(x * 10**decimals)).rjust(decimals + 1, "0")
    if decimals:
        digits = f"{digits[:-decimals]}.{digits[-decimals:]}"
    return sign + digits


@dataclass(frozen=True)
class Interval:
    """A set of true values, with each end open or closed."""

    lo: Fraction
    hi: Fraction
    lo_closed: bool = True
    hi_closed: bool = True

    def __contains__(self, x: Fraction) -> bool:
        above = self.lo <= x if self.lo_closed else self.lo < x
        below = x <= self.hi if self.hi_closed else x < self.hi
        return above and below

    def meets(self, lo: Fraction | float, hi: Fraction | float) -> bool:
        """The closed span [lo, hi] shares a value with this interval."""
        above = self.hi > lo or (self.hi == lo and self.hi_closed)
        below = self.lo < hi or (self.lo == hi and self.lo_closed)
        return above and below


# How far rounding twice moves a value, in units of the last printed decimal:
# half a unit, after half of a tenth of one.
TWICE_ROUNDED = Fraction(55, 100)


@dataclass(frozen=True)
class _Parsed:
    value: Fraction  # the printed value, as a proportion if it was a percent
    unit: Fraction  # one unit in the last printed decimal place, same scale
    negative: bool


@dataclass(frozen=True)
class Reported:
    """A value exactly as printed in the paper.

    Keep it as a string: "87.0" and "87" are different claims, because the
    number of decimals sets how precise the authors said they were.

    A value is read as a percentage if `percent` is true or the text ends
    in "%"; it is then compared on the proportion scale (87% -> 0.87).
    Leading-dot (".87") and typographic minus ("−0.5") forms are accepted.
    """

    text: str
    percent: bool = False

    def __post_init__(self) -> None:
        self._parse()  # fail early, with the printed text in the message

    @property
    def is_percent(self) -> bool:
        return self.percent or self.text.strip().endswith("%")

    def _parse(self) -> _Parsed:
        s = self.text.strip()
        for m in _MINUS_SIGNS:
            s = s.replace(m, "-")
        match = _NUMBER.match(s)
        if not match or not (match["int"] or match["frac"]):
            raise InputError(f"{self.text!r} is not a number as a paper would print it")
        decimals = len(match["frac"] or "")
        digits = f"{match['int'] or '0'}.{match['frac'] or '0'}"
        value = Fraction(digits)
        negative = match["sign"] == "-"
        if negative:
            value = -value
        unit = Fraction(1, 10**decimals)
        if self.is_percent:
            value, unit = value / 100, unit / 100
        return _Parsed(value, unit, negative)

    @property
    def decimals(self) -> int:
        """Decimals as printed, trailing zeros included ("1.40" has 2)."""
        s = self.text.strip().rstrip("%")
        return len(s.split(".")[1]) if "." in s else 0

    @property
    def is_negative(self) -> bool:
        """Printed with a minus sign (also "-0.0", whose value is zero)."""
        return self._parse().negative

    def unsigned(self) -> Reported:
        """The same printed number without its sign, at the same precision
        (for a statistic whose sign only reflects which group came first)."""
        s = self.text.strip()
        return Reported(s.lstrip("+-" + _MINUS_SIGNS), percent=self.percent)

    # Both readings are cached: a search over group sizes asks for those of the
    # same few values many thousands of times.
    @lru_cache(maxsize=1024)
    def conventional(self) -> Interval:
        """Closed interval of true values that round to this text.

        Closed at both ends so that exact halves are accepted whichever way
        they were rounded (half-up, half-even, half-away-from-zero): never
        flag an ambiguity.
        """
        p = self._parse()
        return Interval(p.value - p.unit / 2, p.value + p.unit / 2)

    def exact(self) -> Interval:
        """The printed value itself, for numbers that are stated rather than
        rounded (e.g. an eligibility limit such as "BMI > 30")."""
        v = self._parse().value
        return Interval(v, v)

    def rounded_twice(self) -> Interval:
        """Closed interval of true values that round to this text in one step
        or in two (93.846 -> 93.85 -> 93.9).

        With u one unit of the last printed decimal: a first rounding to k
        extra decimals moves the value by at most u/2 × 10^-k, the second by
        at most u/2. k = 1 gives v ± .55u, and more extra decimals give less,
        so this covers any number of them. Both ends are reached (.45 -> .5
        -> 1), so both are closed, as in `conventional()`. Three roundings
        in a row are not accepted.
        """
        p = self._parse()
        reach = p.unit * TWICE_ROUNDED
        return Interval(p.value - reach, p.value + reach)

    def or_truncated(self) -> Interval:
        """True values that round once *or* truncate to this text: the union
        of `conventional()` and `truncated()`, which is one interval."""
        conv, trunc = self.conventional(), self.truncated()
        if self._parse().negative:
            return Interval(trunc.lo, conv.hi, lo_closed=False)
        return Interval(conv.lo, trunc.hi, hi_closed=False)

    @lru_cache(maxsize=1024)
    def unusual(self) -> Interval:
        """True values that give this text rounded, truncated or rounded twice.

        The union of `or_truncated()` and `rounded_twice()`, which is one
        interval: [v - .55u, v + u) for a non-negative value, (v - u, v +
        .55u] for a negative one. It also holds what a rounding followed by
        a truncation, or the reverse, can give. A value that fits only here,
        and not in `conventional()`, is tier 2 (docs/adr/0003);
        `unusual_text` says which of the two explains it.
        """
        truncated, twice = self.or_truncated(), self.rounded_twice()
        if self._parse().negative:
            return Interval(truncated.lo, twice.hi, lo_closed=False)
        return Interval(twice.lo, truncated.hi, hi_closed=False)

    def truncated(self) -> Interval:
        """Interval of true values that truncate (towards zero) to this text.

        [v, v + u) for a non-negative value, (v - u, v] for a negative one.
        """
        p = self._parse()
        if p.negative:
            return Interval(p.value - p.unit, p.value, lo_closed=False)
        return Interval(p.value, p.value + p.unit, hi_closed=False)


# A printed p: an optional "p", an optional comparison, then a number; or
# "n.s." on its own. Comparisons are kept as typed, mapped to <, > or =.
_P_FORM = re.compile(r"^(?:p\s*)?(?P<op><=|>=|[<>=≤≥])?\s*(?P<num>.*)$", re.IGNORECASE)
_NOT_SIGNIFICANT = re.compile(r"^n\.?\s*s\.?$", re.IGNORECASE)
_OPS = {"<": "<", "<=": "<=", "≤": "<=", ">": ">", ">=": ">=", "≥": ">=", "=": "=", None: "="}
_CONVENTIONAL_ALPHA = Fraction(5, 100)


def _clip(i: Interval) -> Interval:
    """`i` limited to [0, 1], the values a p can take."""
    lo, hi = max(i.lo, Fraction(0)), min(i.hi, Fraction(1))
    return Interval(lo, hi, i.lo_closed or lo != i.lo, i.hi_closed or hi != i.hi)


@dataclass(frozen=True)
class ReportedP:
    """A p-value exactly as printed, read as the claim it makes.

    - "= .032", "p = 0.032", ".032": p rounds to .032, like any `Reported`.
    - "= .000": the software convention for p below half a unit: [0, .0005]
      (or, truncated, [0, .001); rounded twice, [0, .00055]).
    - "< .001": p in [0, .001]; "> .05": p in [.05, 1]. The number is read
      exactly, as a stated threshold, and the bound itself is accepted
      (closed ends): a p exactly at a printed threshold is never worth a
      flag. A claim no p can meet ("< 0", "> 1") is an input error.
    - "<= .001", "≤ .001": usually a rounded p ("p ≤ .001" written for a
      printed ".001"), so the number is read as rounded: p in [0, .0015].
      Likewise ">=", "≥": "≥ .05" is p in [.045, 1]. As a rounded number
      it may have been rounded twice: [0, .00155] and [.0445, 1].
    - "n.s.", "ns": not significant at `alpha` (the conventional .05
      unless set), so p in [alpha, 1]. When a paper states another
      threshold, enter that claim instead (e.g. "> .10").

    Every interval is limited to [0, 1].
    """

    text: str
    alpha: Fraction = _CONVENTIONAL_ALPHA

    def at_alpha(self, alpha: Fraction) -> ReportedP:
        """The same printed p, with "n.s." read at `alpha`."""
        return self if alpha == self.alpha else ReportedP(self.text, alpha)

    def __post_init__(self) -> None:
        self._claim()  # fail early, with the printed text in the message

    def _claim(self) -> tuple[str, Reported | None]:
        s = self.text.strip()
        if _NOT_SIGNIFICANT.match(s):
            return "n.s.", None
        match = _P_FORM.match(s)
        assert match is not None  # the pattern matches any text
        error = InputError(
            f"{self.text!r} is not a p-value as a paper would print it "
            '(e.g. "= .032", "< .001", "> .05", "= .000", "n.s.")'
        )
        try:
            number = Reported(match["num"])
        except InputError:
            raise error from None
        signed = match["num"].lstrip()[:1] in f"+-{_MINUS_SIGNS}"
        op, value = _OPS[match["op"]], number.exact().lo
        if signed or number.is_percent or value > 1:
            raise error
        if (op == "<" and value == 0) or (op == ">" and value == 1):
            raise InputError(f"{self.text!r} is a p-value claim no p can meet; check the text")
        return op, number

    def conventional(self) -> Interval:
        """The p-values this text claims, under conventional rounding."""
        op, number = self._claim()
        if number is None:
            return Interval(self.alpha, Fraction(1))
        if op == "<":
            return Interval(Fraction(0), number.exact().hi)
        if op == ">":
            return Interval(number.exact().lo, Fraction(1))
        if op == "<=":
            return _clip(Interval(Fraction(0), number.conventional().hi))
        if op == ">=":
            return _clip(Interval(number.conventional().lo, Fraction(1)))
        return _clip(number.conventional())

    def threshold(self) -> Fraction | None:
        """The threshold a p printed as a threshold claim states, or None for
        any other claim: "< .05" and "<= .05" state .05; "= .000" states
        .0005 (half a unit: p below it printed as zero). Used for the
        `p-far-below-threshold` note (STALT), never for the tier."""
        op, number = self._claim()
        if number is None:
            return None
        if op in ("<", "<=") and number.exact().lo > 0:
            return number.exact().lo
        if op == "=" and number.exact().lo == 0:
            return number.conventional().hi
        return None

    def or_truncated(self) -> Interval:
        """As `conventional()`, but an "=" value may also have been truncated."""
        op, number = self._claim()
        if op == "=" and number is not None:
            return _clip(number.or_truncated())
        return self.conventional()

    def rounded_twice(self) -> Interval:
        """As `conventional()`, but a number read as rounded ("=", "<=",
        ">=") may have been rounded twice."""
        op, number = self._claim()
        if number is None or op in ("<", ">"):
            return self.conventional()
        twice = number.rounded_twice()
        return _clip(Interval(
            Fraction(0) if op == "<=" else twice.lo, Fraction(1) if op == ">=" else twice.hi
        ))

    def unusual(self) -> Interval:
        """As `conventional()`, but the number may also have been truncated
        ("=" only) or rounded twice."""
        op, number = self._claim()
        if op == "=" and number is not None:
            return _clip(number.unusual())
        return self.rounded_twice()


class Printed(Protocol):
    """A reported value of any kind: what it says as printed, and under each
    accepted reading of how it was rounded."""

    @property
    def text(self) -> str: ...

    def conventional(self) -> Interval: ...

    def or_truncated(self) -> Interval: ...

    def rounded_twice(self) -> Interval: ...

    def unusual(self) -> Interval: ...


Reading = Callable[[Reported], Interval]  # `Reported.conventional`, or a wider one
AnyReading = Callable[[Printed], Interval]  # one that reads a value of any kind

# What a check says of values that fit under no accepted reading.
ANY_ROUNDING = "conventional rounding, truncation or rounding twice"


def unusual_text(fits: Callable[[AnyReading], bool]) -> str:
    """How values that fit only under `unusual()` were rounded, to complete
    "only if a value was ...". `fits(reading)` says whether everything fits
    with every value read by `reading`: truncation alone, or rounding twice
    alone, is named if it is the one that suffices; if either does, or only
    the two together, both are."""
    truncated, twice = fits(lambda p: p.or_truncated()), fits(lambda p: p.rounded_twice())
    if truncated == twice:
        return "truncated or rounded twice"
    return "truncated instead of rounded" if truncated else "rounded twice"


@dataclass(frozen=True)
class Group:
    """One group's summary as a paper prints it: mean and SD as printed,
    and the group's size as a true whole number."""

    mean: Reported
    sd: Reported
    n: int


# The metrics a cutoff-table row may give, in the order they are shown.
CUTOFF_METRICS = ("sensitivity", "specificity", "ppv", "npv", "accuracy")


@dataclass(frozen=True)
class CutoffRow:
    """One row of a table of accuracy at several cutoffs: the cutoff as
    printed (a label only, never read as a number) and the row's metrics as
    printed, by name (CUTOFF_METRICS), and any 2x2 cells the paper prints
    at that cutoff, by name (tp, fp, fn, tn)."""

    cutoff: str
    metrics: dict[str, Reported] = field(default_factory=dict)
    cells: dict[str, int] = field(default_factory=dict)

    def __str__(self) -> str:
        shown = ", ".join(
            [f"{name}={rep.text}" for name, rep in self.metrics.items()]
            + [f"{name}={count}" for name, count in self.cells.items()]
        )
        return f"{self.cutoff}: {shown}"
