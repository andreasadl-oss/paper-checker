"""Pieces shared by the t-test checks (independent-t, paired-t; regression
uses some): a reported t compared without its sign, the signed and absolute
difference of two printed means, t ranges, and the t tails over a df
range. Pure: no I/O, no LLM."""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction

from scipy.stats import t as t_distribution

from dtacheck.recompute import Range, Reading
from dtacheck.reported import Interval, Reported
from dtacheck.sidedness import SF

__all__ = [
    "Unsigned",
    "abs_difference",
    "difference",
    "narrowed_signed",
    "signed_t_range",
    "t_range",
    "t_tails",
]


@dataclass(frozen=True)
class Unsigned:
    """A reported t, shown as printed but compared without its sign."""

    text: str
    value: Reported

    def conventional(self) -> Interval:
        return self.value.conventional()

    def rounded_or_truncated(self) -> Interval:
        return self.value.rounded_or_truncated()


def difference(reading: Reading, mean1: Reported, mean2: Reported) -> tuple[Fraction, Fraction]:
    """The smallest and largest mean1 - mean2 the printed means allow."""
    m1, m2 = reading(mean1), reading(mean2)
    return m1.lo - m2.hi, m1.hi - m2.lo


def abs_difference(reading: Reading, mean1: Reported, mean2: Reported) -> tuple[Fraction, Fraction]:
    """The smallest and largest |mean1 - mean2| the printed means allow."""
    m1, m2 = reading(mean1), reading(mean2)
    lo, hi = m1.lo - m2.hi, m1.hi - m2.lo
    if lo <= 0 <= hi:
        return Fraction(0), max(-lo, hi)
    return min(abs(lo), abs(hi)), max(abs(lo), abs(hi))


def t_range(d: tuple[Fraction, Fraction], se2: tuple[Fraction, Fraction]) -> Range:
    """|t| = |d| / se over a |difference| range and a squared-se range."""
    lo = float(d[0]) / math.sqrt(float(se2[1]))  # se2[1] > 0: an SD's interval is never just 0
    hi = math.inf if se2[0] == 0 else float(d[1]) / math.sqrt(float(se2[0]))
    return Range(lo, hi)


def signed_t_range(d: tuple[Fraction, Fraction], se2: tuple[Fraction, Fraction]) -> Range:
    """t = d / se over a signed difference range and a squared-se range:
    each end divides by the se that takes it furthest from 0 (or nearest)."""
    se_lo, se_hi = math.sqrt(float(se2[0])), math.sqrt(float(se2[1]))  # se_hi > 0, as in t_range

    def over(x: Fraction, se: float) -> float:
        if x == 0:
            return 0.0
        return math.copysign(math.inf, x) if se == 0 else float(x) / se

    lo = over(d[0], se_hi if d[0] >= 0 else se_lo)
    hi = over(d[1], se_lo if d[1] >= 0 else se_hi)
    return Range(lo, hi)


def narrowed_signed(recomputed: Range, claimed: Interval) -> list[Range]:
    """The signed t values the inputs allow whose |t| the reported t (read
    without its sign) also allows: up to two pieces, one of each sign. If
    there are none, all the inputs allow (that variant fails on t anyway)."""
    a_lo, a_hi = max(float(claimed.lo), 0.0), float(claimed.hi)
    pieces = []
    for lo, hi in ((a_lo, a_hi), (-a_hi, -a_lo)):
        lo, hi = max(recomputed.lo, lo), min(recomputed.hi, hi)
        if lo <= hi:
            pieces.append(Range(lo, hi))
    return pieces or [recomputed]


def t_tails(df: Range) -> list[SF]:
    """The t upper tail at each end of a df range."""

    def tail(v: float) -> SF:
        return lambda x: float(t_distribution.sf(x, v))

    return [tail(v) for v in {df.lo, df.hi}]
