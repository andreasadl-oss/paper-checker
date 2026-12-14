"""Reported values: numbers exactly as printed in a paper.

This is the only place that reads printed numbers. Every check takes
`Reported` objects and asks them for the interval of true values they could
have come from, so every check rounds the same way.

A printed number is a claim about precision as well as value: "87" says
"somewhere in [86.5, 87.5]", "87.0" says "somewhere in [86.95, 87.05]".
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from fractions import Fraction

from dtacheck.errors import InputError

__all__ = ["Interval", "Reported", "decimal_text"]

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

    def rounded_or_truncated(self) -> Interval:
        """True values that round *or* truncate to this text.

        The union of `conventional()` and `truncated()`, which is one
        interval: [v - u/2, v + u) for a non-negative value, (v - u, v + u/2]
        for a negative one. A value that fits only here, and not in
        `conventional()`, fits only if it was truncated (tier 2).
        """
        conv, trunc = self.conventional(), self.truncated()
        if self._parse().negative:
            return Interval(trunc.lo, conv.hi, lo_closed=False)
        return Interval(conv.lo, trunc.hi, hi_closed=False)

    def truncated(self) -> Interval:
        """Interval of true values that truncate (towards zero) to this text.

        [v, v + u) for a non-negative value, (v - u, v] for a negative one.
        """
        p = self._parse()
        if p.negative:
            return Interval(p.value - p.unit, p.value, lo_closed=False)
        return Interval(p.value, p.value + p.unit, hi_closed=False)
