"""The arithmetic GRIM checks share: which whole k give k/N that rounds to
a printed value (Heathers 2025, §4.4.1-4.4.2).

`check_grim` (N = n × items, a mean of integer scores) and
`check_grim_percentage` (N = n, a count out of n; or each n up to a bound)
differ in their inputs, declaration and evidence, not in this. GRIMMER and
DEBIT (catalogue #8, #5) should build on it too.

The printed value stands for the closed interval it could have been
rounded from, so exact halves fit whichever way they were rounded. The
tier, in order: NOT_CHECKABLE when the grain 1/N is no coarser than one
unit of the printed precision (every printed value is possible;
docs/adr/0012); FEASIBLE when some k/N rounds to the printed value;
UNUSUAL_ROUNDING when some k/N fits only truncated or rounded twice; else
INFEASIBLE.

Numbers only, no text: each check words its own result. Pure: no I/O, no
LLM, exact rational arithmetic throughout.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from math import ceil, floor

from dtacheck.reported import Interval, Reported
from dtacheck.result import Tier

__all__ = ["GrimFit", "PrintedGrain"]


@dataclass(frozen=True)
class GrimFit:
    """What one N allows for a printed value."""

    tier: Tier
    counts: range  # every k whose k/N rounds to the printed value
    counts_if_unusual: range  # every k whose k/N fits only truncated or rounded twice; empty if `counts` is not
    nearest_below: int  # the k with k/N nearest at or below the printed value
    nearest_above: int  # ... and at or above it


@dataclass(frozen=True)
class PrintedGrain:
    """A printed value read once, to be tested against one N or many.

    With `shares`, k is a count out of N, so only 0..N are tried (and the
    nearest counts are kept in that range); without it, k is a sum of
    integer scores and may be any whole number.
    """

    conventional: Interval
    unusual: Interval  # rounded, truncated or rounded twice
    unit: Fraction  # one unit of the printed precision, on the value's scale
    value: Fraction  # the printed value
    shares: bool = False

    @classmethod
    def of(cls, printed: Reported, *, shares: bool = False) -> PrintedGrain:
        conv = printed.conventional()
        return cls(conv, printed.unusual(), conv.hi - conv.lo, (conv.lo + conv.hi) / 2, shares)

    def fit(self, n_values: int) -> GrimFit:
        """The tier and the fitting counts with N = `n_values` (at least 1)."""
        counts, unusual = self.counts(n_values)
        below, above = floor(self.value * n_values), ceil(self.value * n_values)
        if self.shares:
            below, above = min(max(below, 0), n_values), min(max(above, 0), n_values)
        if n_values * self.unit >= 1:
            tier = Tier.NOT_CHECKABLE
        elif counts:
            tier = Tier.FEASIBLE
        elif unusual:
            tier = Tier.UNUSUAL_ROUNDING
        else:
            tier = Tier.INFEASIBLE
        return GrimFit(tier, counts, unusual, below, above)

    def counts(self, n_values: int) -> tuple[range, range]:
        """`fit(n_values)`'s counts and counts_if_unusual alone: all a
        search over many N needs."""
        counts = self.fitting(self.conventional, n_values)
        return counts, range(0) if counts else self.fitting(self.unusual, n_values)

    def fitting(self, i: Interval, n_values: int) -> range:
        """The whole k with k/N in `i` (in 0..N for a share)."""
        lo, hi = i.lo * n_values, i.hi * n_values
        first = ceil(lo)
        if first == lo and not i.lo_closed:
            first += 1
        last = floor(hi)
        if last == hi and not i.hi_closed:
            last -= 1
        if self.shares:
            first, last = max(first, 0), min(last, n_values)
        return range(first, last + 1)
