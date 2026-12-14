"""Pieces shared by the t-test checks (independent-t, paired-t): a reported
t compared without its sign, the |difference| of two printed means, and the
p-value range of a t range. Pure: no I/O, no LLM."""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction

from scipy.stats import t as t_distribution

from dtacheck.recompute import Range, Reading
from dtacheck.reported import Interval, Reported

__all__ = ["TAILS", "Unsigned", "abs_difference", "narrowed", "p_range", "t_range"]

TAILS = {"two-sided": 2, "one-sided": 1}  # p is this many times the upper tail at |t|


@dataclass(frozen=True)
class Unsigned:
    """A reported t, shown as printed but compared without its sign."""

    text: str
    value: Reported

    @classmethod
    def of(cls, t: Reported) -> Unsigned:
        return cls(t.text, t.unsigned())

    def conventional(self) -> Interval:
        return self.value.conventional()

    def rounded_or_truncated(self) -> Interval:
        return self.value.rounded_or_truncated()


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


def narrowed(recomputed: Range, claimed: Interval) -> Range:
    """The |t| values both the inputs and the reported t allow; if they do
    not meet, all the inputs allow (that variant fails on t anyway)."""
    lo, hi = max(recomputed.lo, float(claimed.lo)), min(recomputed.hi, float(claimed.hi))
    return Range(lo, hi) if lo <= hi else recomputed


def p_range(t: Range, df: Range, tails: int) -> Range:
    """p over |t| and df ranges: the tail falls as |t| and as df rise."""
    lo = tails * float(t_distribution.sf(t.hi, df.hi))
    hi = tails * float(t_distribution.sf(t.lo, df.lo))
    return Range(lo, min(hi, 1.0))
