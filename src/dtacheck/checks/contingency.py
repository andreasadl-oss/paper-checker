"""2x2 contingency-table reconstruction (catalogue check #1).

Question answered: is there any whole-number table (TP, FP, FN, TN) that
reproduces every reported diagnostic-accuracy metric, given the reported
sample sizes and the precision the values were printed with?

If no table fits, the reported numbers are arithmetically impossible. That is
a fact about the numbers, not a judgement about the authors: a typo, a wrong
denominator or a mislabelled metric produces the same result.

**Printed cells** (issue #44). A paper that prints TP, FP, FN or TN gives
the strongest data there is. Any subset may be given; the search then
keeps only the tables with exactly those cells, so with all four the table
is fixed. TP + FN and FP + TN give n_pos and n_neg when those are not
entered. Cells that disagree with the group sizes (TP + FN is not n_pos, a
cell larger than its group, all four not summing to n_total) are a
reported inconsistency: INFEASIBLE, with the arithmetic in the
explanation, not an input error.

**PPV and NPV** (issue #77, ADR 0018) need not come from this table: they can
be computed by Bayes' rule at another prevalence. So they are tested against
the table only when declared to be from the study's own sample, and against
Bayes' rule at a prevalence the paper states. With neither declared, a pair
must share one prevalence, and one value alone cannot fail and is not tested.
An accuracy may be the balanced one, (sensitivity + specificity) / 2. Notes
say when a value fits only in one of these other ways.

**Averages** (issue #83, ADR 0019). A sensitivity or specificity averaged over
readers or folds is no count out of the group, so when declared averaged, or
when it is unclear whether it is, it is not tested, nor is anything computed
from it.

This module is pure: no I/O, no LLM, exact rational arithmetic throughout.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from fractions import Fraction
from itertools import islice
from math import gcd
from typing import Callable, Iterable, Iterator, Mapping

from dtacheck.checks import _bayes
from dtacheck.errors import InputError, whole_number
from dtacheck.registry import AVERAGING, REGISTRY
from dtacheck.reported import ANY_ROUNDING, Interval, Reading, Reported, unusual_text
from dtacheck.result import CheckResult, Note, Tier

__all__ = [
    "CELLS", "Table", "TwoByTwoResult", "cell_conflicts", "check_two_by_two", "fitting_tables",
    "group_sizes", "implied_sizes", "narrowing_values",
]

NAME = "two-by-two"


@dataclass(frozen=True)
class Table:
    tp: int
    fp: int
    fn: int
    tn: int


CELLS = ("tp", "fp", "fn", "tn")


@dataclass(kw_only=True)
class TwoByTwoResult(CheckResult):
    given_cells: dict[str, int] = field(default_factory=dict)  # the printed cells entered, by name
    witnesses: list[Table] = field(default_factory=list)  # first few fitting tables
    n_witnesses: int = 0  # total number of fitting tables found


def _ratio(num: int, den: int) -> Fraction | None:
    return None if den == 0 else Fraction(num, den)


METRICS: dict[str, Callable[[Table], Fraction | None]] = {
    "sensitivity": lambda t: _ratio(t.tp, t.tp + t.fn),
    "specificity": lambda t: _ratio(t.tn, t.tn + t.fp),
    "ppv": lambda t: _ratio(t.tp, t.tp + t.fp),
    "npv": lambda t: _ratio(t.tn, t.tn + t.fn),
    "accuracy": lambda t: _ratio(t.tp + t.tn, t.tp + t.fp + t.fn + t.tn),
    "prevalence": lambda t: _ratio(t.tp + t.fn, t.tp + t.fp + t.fn + t.tn),
}

_MAX_WITNESSES = 20


def _accepts(rep: Reported, reading: Reading) -> Callable[[Fraction | None], bool]:
    # A metric undefined for a table (x is None) that the paper reports
    # anyway never fits.
    interval = reading(rep)
    return lambda x: x is not None and x in interval


def group_sizes(
    n_pos: int | None, n_neg: int | None, n_total: int | None
) -> Iterable[tuple[int, int]]:
    """The (n_pos, n_neg) splits to try: the one given, those n_total
    allows with one group size, or every split of n_total. Empty when the
    sizes contradict each other; an input error when none is given."""
    if n_pos is not None and n_neg is not None:
        if n_total is not None and n_pos + n_neg != n_total:
            return []  # the sizes themselves disagree
        return [(n_pos, n_neg)]
    if n_total is None:
        raise InputError("give n_pos and n_neg, or n_total")
    if n_pos is not None:
        return [(n_pos, n_total - n_pos)] if 0 <= n_pos <= n_total else []
    if n_neg is not None:
        return [(n_total - n_neg, n_neg)] if 0 <= n_neg <= n_total else []
    return [(p, n_total - p) for p in range(n_total + 1)]


def _undefined(sizes: list[tuple[int, int]], names: Iterable[str]) -> list[str]:
    """For group sizes that are fixed (one split), each reported metric whose
    denominator is 0 there, and why. PPV and NPV are left out: their
    denominators depend on the table."""
    if len(sizes) != 1:
        return []
    n_pos, n_neg = sizes[0]
    zero = {
        "sensitivity": "n_pos = 0" if n_pos == 0 else None,
        "specificity": "n_neg = 0" if n_neg == 0 else None,
        "accuracy": "no participants" if n_pos + n_neg == 0 else None,
        "prevalence": "no participants" if n_pos + n_neg == 0 else None,
    }
    return [
        f"{name} is undefined {'with ' + why}" for name in names if (why := zero.get(name)) is not None
    ]


def implied_sizes(
    n_pos: int | None, n_neg: int | None, n_total: int | None, cells: dict[str, int]
) -> tuple[int | None, int | None, int | None]:
    """The group sizes, with any the printed cells give filled in: n_pos =
    TP + FN, n_neg = FP + TN, n_total = all four. Entered sizes are kept as
    they are, even when the cells disagree (`cell_conflicts` says so)."""
    if n_pos is None and "tp" in cells and "fn" in cells:
        n_pos = cells["tp"] + cells["fn"]
    if n_neg is None and "fp" in cells and "tn" in cells:
        n_neg = cells["fp"] + cells["tn"]
    if n_total is None and len(cells) == 4:
        n_total = sum(cells.values())
    return n_pos, n_neg, n_total


_GROUPS = (("n_pos", ("tp", "fn")), ("n_neg", ("fp", "tn")))


def cell_conflicts(
    n_pos: int | None, n_neg: int | None, n_total: int | None, cells: dict[str, int]
) -> list[str]:
    """Each way the printed cells disagree with the group sizes, with the
    arithmetic. A size is the one entered, else the one its pair of cells
    gives, else n_total minus the other group."""
    found: list[str] = []
    # size name -> (value, how it is known, whether the cells give it)
    known: dict[str, tuple[int, str, bool]] = {}
    entered = {"n_pos": n_pos, "n_neg": n_neg}
    for size_name, (a, b) in _GROUPS:
        size = entered[size_name]
        if a in cells and b in cells:
            total = cells[a] + cells[b]
            sum_text = f"{a.upper()} + {b.upper()} = {cells[a]} + {cells[b]} = {total}"
            if size is None:
                known[size_name] = (total, sum_text, True)
            elif total != size:
                found.append(f"{sum_text}, but {size_name} = {size}")
        if size is not None:
            known.setdefault(size_name, (size, f"{size_name} = {size}", False))
    if n_total is not None:
        if len(cells) == 4:
            total = sum(cells.values())
            if total != n_total:
                terms = " + ".join(str(cells[c]) for c in CELLS)
                found.append(f"TP + FP + FN + TN = {terms} = {total}, but n_total = {n_total}")
        elif sum(cells.values()) > n_total:
            names = " + ".join(c.upper() for c in CELLS if c in cells)
            found.append(f"{names} = {sum(cells.values())} is more than n_total = {n_total}")
        elif len(known) == 2:
            # One group from the cells (both would be all four), the other
            # entered: do they make n_total? (Two entered sizes that miss
            # n_total are not about the cells.)
            (pos, pos_how, pos_cells), (neg, neg_how, neg_cells) = known["n_pos"], known["n_neg"]
            if (pos_cells or neg_cells) and pos + neg != n_total:
                found.append(f"{pos_how} and {neg_how}, which make {pos + neg}, but n_total = {n_total}")
        elif len(known) == 1:
            ((size_name, (value, _, from_cells)),) = known.items()
            other = "n_neg" if size_name == "n_pos" else "n_pos"
            pair_sum = " + ".join(c.upper() for c in dict(_GROUPS)[size_name])
            subtracted = f"({pair_sum})" if from_cells else size_name
            if 0 <= value <= n_total:
                known[other] = (
                    n_total - value,
                    f"{other} = n_total - {subtracted} = {n_total} - {value} = {n_total - value}",
                    from_cells,
                )
    for size_name, pair in _GROUPS:
        if size_name in known and not all(c in cells for c in pair):
            value, how, _ = known[size_name]
            found += [f"{c.upper()} = {cells[c]} is more than {how}" for c in pair if c in cells and cells[c] > value]
    return found


def fitting_tables(
    n_pos: int, n_neg: int, reported: dict[str, Reported], reading: Reading,
    cells: dict[str, int] | None = None,
) -> Iterator[Table]:
    """Every table with these group sizes that reproduces every reported
    value (each read by `reading`) and has the printed `cells`,
    uncapped, by TP and then TN. `check_two_by_two` keeps only the first
    few as witnesses; checks built on it (a cutoff table) need them all.
    Costs about n_pos steps plus one per table."""
    n = n_pos + n_neg
    return _tables(_conditions(n, n_pos, reported, reading, cells or {}), n)


def _search(
    sizes: list[tuple[int, int]], reported: dict[str, Reported], reading: Reading,
    cells: dict[str, int] | None = None,
) -> tuple[list[Table], int]:
    """The first few fitting tables and how many there are (counted
    exactly, not listed). `sizes` is one split or every split of n_total."""
    if not sizes:
        return [], 0
    n = sum(sizes[0])
    conditions = _conditions(n, sizes[0][0] if len(sizes) == 1 else None, reported, reading, cells or {})
    count = _count(conditions, n)
    return (list(islice(_tables(conditions, n), _MAX_WITNESSES)) if count else []), count


# --- The search ------------------------------------------------------------
#
# Every reported value is a linear condition on the cells: x / d in
# [lo, hi] is d >= 1, num(lo) d <= den(lo) x and den(hi) x <= num(hi) d
# (">= 1" in place of "> 0" where the interval is open, since the cells
# are whole numbers). The tables that fit are the whole-number points of
# a polytope. They are counted, not listed: in three coordinates (X, Y,
# Z), X runs over the range the conditions allow, each X leaves a polygon
# in (Y, Z), and a polygon's points are summed column by column in closed
# form (`_floor_sum`). A study of n participants then costs about n
# polygons at worst, where trying every table costs about n^3 / 6.

_TP, _FP, _FN, _TN = range(4)
# metric -> (cells summed in the numerator, cells summed in the denominator)
_PARTS: dict[str, tuple[tuple[int, ...], tuple[int, ...]]] = {
    "sensitivity": ((_TP,), (_TP, _FN)),
    "specificity": ((_TN,), (_TN, _FP)),
    "ppv": ((_TP,), (_TP, _FP)),
    "npv": ((_TN,), (_TN, _FN)),
    "accuracy": ((_TP, _TN), (_TP, _FP, _FN, _TN)),
    "prevalence": ((_TP, _FN), (_TP, _FP, _FN, _TN)),
}

# sum(coef * cell) >= bound, over (tp, fp, fn, tn)
_Linear = tuple[tuple[int, ...], int]


def _sum_of(cells: Iterable[int], weight: int = 1) -> list[int]:
    v = [0, 0, 0, 0]
    for c in cells:
        v[c] += weight
    return v


def _conditions(
    n: int, n_pos: int | None, reported: dict[str, Reported], reading: Reading, cells: dict[str, int]
) -> list[_Linear]:
    """The linear conditions on the cells, besides their sum being n."""
    out: list[_Linear] = [(tuple(1 if i == c else 0 for i in range(4)), 0) for c in range(4)]

    def equal(coefs: list[int], value: int) -> None:
        out.append((tuple(coefs), value))
        out.append((tuple(-c for c in coefs), -value))

    if n_pos is not None:
        equal(_sum_of((_TP, _FN)), n_pos)
    for name, value in cells.items():
        equal(_sum_of((CELLS.index(name),)), value)
    for name, rep in reported.items():
        interval = reading(rep)
        num, den = _PARTS[name]
        a, d = _sum_of(num), _sum_of(den)
        out.append((tuple(d), 1))  # the metric is defined: d >= 1
        lo, hi = interval.lo, interval.hi
        # lo.denominator * a - lo.numerator * d >= 0 (or 1 if open)
        out.append((
            tuple(lo.denominator * x - lo.numerator * y for x, y in zip(a, d)),
            0 if interval.lo_closed else 1,
        ))
        out.append((
            tuple(hi.numerator * y - hi.denominator * x for x, y in zip(a, d)),
            0 if interval.hi_closed else 1,
        ))
    return out


# Coordinates: each cell as (x, y, z, n) coefficients. All are unimodular,
# so whole-number (X, Y, Z) are exactly the whole-number tables.
_COORDS: dict[str, tuple[tuple[int, int, int, int], ...]] = {
    # X = n_pos, Y = TP, Z = TN: the order witnesses are listed in
    "n_pos": ((0, 1, 0, 0), (-1, 0, -1, 1), (1, -1, 0, 0), (0, 0, 1, 0)),
    # X = TP + FP (test positives), Y = TP, Z = TN
    "test_pos": ((0, 1, 0, 0), (1, -1, 0, 0), (-1, 0, -1, 1), (0, 0, 1, 0)),
    # X = TP + TN (correct), Y = TP, Z = FP
    "correct": ((0, 1, 0, 0), (0, 0, 1, 0), (-1, 0, -1, 1), (1, -1, 0, 0)),
    # X = one cell; Y, Z two others
    "tp": ((1, 0, 0, 0), (0, 0, 1, 0), (0, 1, 0, 0), (-1, -1, -1, 1)),
    "fp": ((0, 1, 0, 0), (1, 0, 0, 0), (-1, -1, -1, 1), (0, 0, 1, 0)),
    "fn": ((0, 1, 0, 0), (-1, -1, -1, 1), (1, 0, 0, 0), (0, 0, 1, 0)),
    "tn": ((-1, -1, -1, 1), (0, 0, 1, 0), (0, 1, 0, 0), (1, 0, 0, 0)),
}

_Cond3 = tuple[int, int, int, int]  # a X + b Y + c Z >= k


def _in_coords(conditions: list[_Linear], n: int, coords: tuple[tuple[int, int, int, int], ...]) -> list[_Cond3]:
    out = []
    for coefs, bound in conditions:
        a = b = c = const = 0
        for w, (x, y, z, k) in zip(coefs, coords):
            a, b, c, const = a + w * x, b + w * y, c + w * z, const + w * k * n
        out.append((a, b, c, bound - const))
    return out


def _tighten(coefs: tuple[int, ...], bound: int) -> tuple[tuple[int, ...], int] | None:
    """Divide by the coefficients' gcd, rounding the bound up (whole-number
    points only). None if the condition holds everywhere."""
    g = 0
    for c in coefs:
        g = gcd(g, c)
    if g == 0:
        return None if bound <= 0 else (coefs, bound)
    return tuple(c // g for c in coefs), -((-bound) // g)


def _eliminate(conds: Iterable[tuple[tuple[int, ...], int]], i: int) -> list[tuple[tuple[int, ...], int]]:
    """Fourier-Motzkin: the conditions on the other coordinates that some
    real value of coordinate i meets (a superset of the whole-number ones)."""
    keep, pos, neg = set(), [], []
    for coefs, bound in conds:
        if coefs[i] > 0:
            pos.append((coefs, bound))
        elif coefs[i] < 0:
            neg.append((coefs, bound))
        else:
            keep.add((coefs, bound))
    for (p, kp) in pos:
        for (q, kq) in neg:
            u, v = -q[i], p[i]
            t = _tighten(tuple(u * x + v * y for x, y in zip(p, q)), u * kp + v * kq)
            if t is not None:
                keep.add(t)
    out = []
    for coefs, bound in keep:
        t = _tighten(tuple(c for j, c in enumerate(coefs) if j != i), bound)
        if t is not None:
            out.append(t)
    return out


def _range(conds: Iterable[tuple[tuple[int, ...], int]]) -> tuple[int, int]:
    """The whole-number range one-coordinate conditions a x >= k allow
    (empty if lo > hi)."""
    lo, hi = None, None
    for (a,), k in conds:
        if a > 0:
            v = -((-k) // a)
            lo = v if lo is None or v > lo else lo
        elif a < 0:
            v = k // a
            hi = v if hi is None or v < hi else hi
        elif k > 0:
            return 1, 0
    assert lo is not None and hi is not None, "the cells are bounded"
    return lo, hi


def _x_range(conds: list[_Cond3]) -> tuple[int, int]:
    t = [x for x in (_tighten((a, b, c), k) for a, b, c, k in conds) if x is not None]
    if any(coefs == (0, 0, 0) for coefs, _ in t):
        return 1, 0
    return _range(_eliminate(_eliminate(t, 2), 1))


def _floor_sum(m: int, d: int, a: int, b: int) -> int:
    """sum(floor((a i + b) / d) for i in range(m)), d > 0, in O(log)."""
    total = 0
    if a < 0 or a >= d:
        total += m * (m - 1) // 2 * (a // d)
        a %= d
    if b < 0 or b >= d:
        total += m * (b // d)
        b %= d
    while True:
        if a >= d:
            total += m * (m - 1) // 2 * (a // d)
            a %= d
        if b >= d:
            total += m * (b // d)
            b %= d
        y_max = a * m + b
        if y_max < d:
            return total
        m, b = divmod(y_max, d)
        d, a = a, d


@dataclass(frozen=True)
class _Polygon:
    """The (Y, Z) points with Y in [ylo, yhi] and, for each Y, Z from
    ceil(max lower(Y)) to floor(min upper(Y)), every line (B Y - K) / D
    with D > 0. Empty when ylo > yhi."""

    ylo: int
    yhi: int
    lowers: list[tuple[int, int, int]]
    uppers: list[tuple[int, int, int]]

    def bounds(self, y: int) -> tuple[int, int]:
        lo = max(-((K - B * y) // D) for B, D, K in self.lowers)
        hi = min((B * y - K) // D for B, D, K in self.uppers)
        return lo, hi

    def points(self, ylo: int | None = None, yhi: int | None = None) -> Iterator[tuple[int, int]]:
        """The points by Y, then Z. A thin polygon can have long runs of
        columns with no whole-number point, so runs are counted first and
        skipped when empty."""
        ylo = self.ylo if ylo is None else ylo
        yhi = self.yhi if yhi is None else yhi
        if yhi - ylo < 32:
            for y in range(ylo, yhi + 1):
                lo, hi = self.bounds(y)
                for z in range(lo, hi + 1):
                    yield y, z
        elif self.count(ylo, yhi):
            mid = (ylo + yhi) // 2
            yield from self.points(ylo, mid)
            yield from self.points(mid + 1, yhi)

    def count(self, ylo: int | None = None, yhi: int | None = None) -> int:
        """How many points, in closed form; with ylo and yhi, how many in
        those columns."""
        ylo = self.ylo if ylo is None else max(ylo, self.ylo)
        yhi = self.yhi if yhi is None else min(yhi, self.yhi)
        if ylo > yhi:
            return 0
        lowers = _envelope(self.lowers, ylo, yhi, 1)
        uppers = _envelope(self.uppers, ylo, yhi, -1)
        cuts = set()
        for lines in (lowers, uppers):
            for i, (B1, D1, K1) in enumerate(lines):
                for B2, D2, K2 in lines[i + 1:]:
                    den, num = B1 * D2 - B2 * D1, K1 * D2 - K2 * D1
                    if den:
                        cut = num // den if den > 0 else (-num) // (-den)
                        if ylo <= cut < yhi:
                            cuts.add(cut)
        total, start = 0, ylo
        for end in [*sorted(cuts), yhi]:
            m = end - start + 1
            B, D, K = _extreme(lowers, start, 1)
            lo_sum = -_floor_sum(m, D, -B, K - B * start)
            B, D, K = _extreme(uppers, start, -1)
            hi_sum = _floor_sum(m, D, B, B * start - K)
            total += hi_sum - lo_sum + m
            start = end + 1
        return total


def _above(l1: tuple[int, int, int], l2: tuple[int, int, int], y: int) -> int:
    """Sign of line l1 - line l2 at y."""
    (B1, D1, K1), (B2, D2, K2) = l1, l2
    v = (B1 * y - K1) * D2 - (B2 * y - K2) * D1
    return (v > 0) - (v < 0)


def _extreme(lines: list[tuple[int, int, int]], y: int, sign: int) -> tuple[int, int, int]:
    """The highest line at y (sign 1) or the lowest (sign -1)."""
    best = lines[0]
    for line in lines[1:]:
        if _above(line, best, y) * sign > 0:
            best = line
    return best


def _envelope(lines: list[tuple[int, int, int]], ylo: int, yhi: int, sign: int) -> list[tuple[int, int, int]]:
    """The lines that are the highest (sign 1) or lowest (-1) somewhere
    in [ylo, yhi]; a line beaten at both ends is beaten throughout."""
    kept: list[tuple[int, int, int]] = []
    for i, line in enumerate(lines):
        beaten = any(
            _above(other, line, ylo) * sign >= 0 and _above(other, line, yhi) * sign >= 0
            and (j < i or _above(other, line, ylo) or _above(other, line, yhi))
            for j, other in enumerate(lines) if j != i
        )
        if not beaten:
            kept.append(line)
    return kept


def _polygon(conds: list[_Cond3], x: int) -> _Polygon:
    lowers, uppers, pairs = [], [], []
    for a, b, c, k in conds:
        k -= a * x
        if c > 0:  # Z >= (k - b Y) / c
            lowers.append((-b, c, -k))
        elif c < 0:  # Z <= (b Y - k) / -c
            uppers.append((b, -c, k))
        else:
            pairs.append(((b,), k))
    for B1, D1, K1 in lowers:
        for B2, D2, K2 in uppers:
            # (B1 Y - K1) / D1 <= (B2 Y - K2) / D2
            pairs.append(((B2 * D1 - B1 * D2,), K2 * D1 - K1 * D2))
    ylo, yhi = _range(pairs)
    return _Polygon(ylo, yhi, lowers, uppers)


def _count(conditions: list[_Linear], n: int) -> int:
    """How many tables meet the conditions, in the coordinates with the
    fewest values of X to go through."""
    best = None
    for coords in _COORDS.values():
        conds = _in_coords(conditions, n, coords)
        lo, hi = _x_range(conds)
        if best is None or hi - lo < best[1] - best[0]:
            best = (lo, hi, conds)
        if hi <= lo:
            break  # one value or none: no coordinates have fewer
    assert best is not None
    lo, hi, conds = best
    return sum(_polygon(conds, x).count() for x in range(lo, hi + 1))


def _tables(conditions: list[_Linear], n: int) -> Iterator[Table]:
    """The tables that meet the conditions, by n_pos, then TP, then TN."""
    conds = _in_coords(conditions, n, _COORDS["n_pos"])
    lo, hi = _x_range(conds)
    for p in range(lo, hi + 1):
        for tp, tn in _polygon(conds, p).points():
            yield Table(tp=tp, fp=n - p - tn, fn=p - tp, tn=tn)


def _by_split(
    sizes: list[tuple[int, int]], reported: dict[str, Reported], reading: Reading, cells: dict[str, int],
    balanced: Interval | None = None,
) -> Iterator[tuple[int, _Polygon]]:
    """For each split with a fitting table: n_pos and its tables, as points
    (TP, TN). `balanced`: a closed range that (sensitivity + specificity) / 2
    must lie in (neither group is then empty)."""
    if not sizes:
        return
    n = sum(sizes[0])
    conds = _in_coords(_conditions(n, None, reported, reading, cells), n, _COORDS["n_pos"])
    lo, hi = _x_range(conds)
    for p, q in sizes:
        if not lo <= p <= hi or (balanced is not None and not (p and q)):
            continue
        extra: list[_Cond3] = []
        if balanced is not None:  # TP / p + TN / q in [2 lo, 2 hi], times p q
            least, most = math.ceil(2 * p * q * balanced.lo), math.floor(2 * p * q * balanced.hi)
            extra = [(0, q, p, least), (0, -q, -p, -most)]
        polygon = _polygon(conds + extra, p)
        if polygon.count():
            yield p, polygon


# --- Where a PPV, NPV or accuracy comes from (ADR 0018) -----------------------

OTHER_PREVALENCE = "fits-other-prevalence"
ROUNDED_INPUTS = "fits-from-rounded-inputs"
SWAPPED = "fits-if-swapped"
BALANCED = "fits-balanced-accuracy"
_BALANCED_NOTE = Note(
    BALANCED,
    "The accuracy fits only as balanced accuracy, (sensitivity + specificity) / 2, not as the share of "
    "participants classified correctly. Check which one the paper means.",
)
_PREDICTIVE = ("ppv", "npv")
_LABEL = {"ppv": "PPV", "npv": "NPV"}

Metrics = Mapping[str, Reported]


def _rate(
    printed: Reported | None, hits: int | None, misses: int | None, n: int | None, reading: Reading
) -> tuple[_bayes.Span, bool]:
    """The values a sensitivity or specificity can have, and whether anything
    is known about it. If it is not printed but the cells give it, the authors
    may have used it rounded, at worst to a whole percent, so it stands for that."""
    if printed is not None:
        return _bayes.within_scale(reading(printed)) or _bayes.WHOLE, True
    if hits is None and misses is not None and n is not None:
        hits = n - misses
    if hits is None or not n or not 0 <= hits <= n:
        return _bayes.WHOLE, False
    x = Fraction(hits, n)
    # Read backwards: a value v printed for x lies as far from x as x from v.
    around = reading(Reported("50%"))
    middle = Fraction(1, 2)
    return (max(Fraction(0), x - (around.hi - middle)), min(Fraction(1), x + (middle - around.lo))), True


def _rates(
    metrics: Metrics, cells: Mapping[str, int], n_pos: int | None, n_neg: int | None, reading: Reading
) -> tuple[_bayes.Span, _bayes.Span, bool]:
    """Sensitivity and specificity (`_rate`), and whether both are known."""
    se, se_known = _rate(metrics.get("sensitivity"), cells.get("tp"), cells.get("fn"), n_pos, reading)
    sp, sp_known = _rate(metrics.get("specificity"), cells.get("tn"), cells.get("fp"), n_neg, reading)
    return se, sp, se_known and sp_known


def _may_be_balanced(accuracy: Reported, se: _bayes.Span, sp: _bayes.Span, reading: Reading) -> bool:
    return reading(accuracy).meets((se[0] + sp[0]) / 2, (se[1] + sp[1]) / 2)


def narrowing_values(
    metrics: Metrics, cells: Mapping[str, int], n_pos: int | None, n_neg: int | None, ppv_npv_from_sample: bool
) -> dict[str, Reported]:
    """The metrics that may narrow the 2x2 tables of a check built on this
    one: not a PPV or NPV unless declared to be from the study's own sample,
    and not an accuracy that may be the balanced one (it could then pick a
    wrong table, and a correct paper would be flagged)."""
    se, sp, _ = _rates(metrics, cells, n_pos, n_neg, Reported.unusual)
    return {
        name: rep for name, rep in metrics.items()
        if (name not in _PREDICTIVE or ppv_npv_from_sample)
        and not (name == "accuracy" and _may_be_balanced(rep, se, sp, Reported.unusual))
    }


def _bayes_fits(
    values: Metrics, se: _bayes.Span, sp: _bayes.Span, prevalence: _bayes.Span | None, reading: Reading
) -> bool:
    """Whether the PPV and NPV follow by Bayes' rule at one prevalence: a
    given one, or else any."""
    spans = {name: _bayes.within_scale(reading(rep)) for name, rep in values.items()}
    if prevalence is not None:
        ranges = {"ppv": _bayes.ppv_range, "npv": _bayes.npv_range}
        if not all(reading(rep).meets(*ranges[name](se, sp, prevalence)) for name, rep in values.items()):
            return False
    ppv, npv = spans.get("ppv"), spans.get("npv")
    if any(span is None for span in spans.values()):
        return False
    return ppv is None or npv is None or _bayes.share_a_prevalence(ppv, npv, se, sp)


def _end_of_scale(rep: Reported, end: int) -> Reported:
    """0 or 1 printed as `rep` is (0.0% or 100.0% for 81.8%)."""
    return Reported(f"{end * (100 if rep.is_percent else 1)}.{'0' * rep.decimals}", percent=rep.is_percent)


def _bayes_tested(
    values: Metrics, se: _bayes.Span, sp: _bayes.Span, prevalence: _bayes.Span | None
) -> tuple[str, ...]:
    """The values that could have failed `_bayes_fits` at their printed
    precision (ADR 0012), or that did, being outside 0 to 1."""
    def fails(names: Iterable[str], end: int) -> bool:
        ends = {n: _end_of_scale(values[n], end) for n in names}
        return not _bayes_fits(ends, se, sp, prevalence, Reported.unusual)

    # The values that fit form a range, so if any fails, one at an end does.
    if len(values) == 2 and any(fails(values, end) for end in (0, 1)):
        return tuple(values)
    return tuple(
        n for n, rep in values.items()
        if any(fails((n,), end) for end in (0, 1)) or _bayes.within_scale(rep.unusual()) is None
    )


def _percent(span: _bayes.Span) -> str:
    lo, hi = (f"{float(100 * x):.1f}".removesuffix(".0") for x in span)
    return f"{lo}%" if lo == hi else f"{lo}% to {hi}%"


@dataclass(frozen=True)
class _Fit:
    """How the values fit under one reading."""

    witnesses: list[Table]
    count: int
    reading: Reading
    balanced: bool = False  # the accuracy only as the balanced one
    by_chance: bool = False  # ... which with so little known nearly any accuracy could be
    own_table: bool = True  # the PPV and NPV, if not declared, in the study's own table


@dataclass(frozen=True)
class _Values:
    """What a paper prints, sorted by how it is tested."""

    sizes: list[tuple[int, int]]
    n_pos: int | None
    n_neg: int | None
    cells: dict[str, int]
    in_table: dict[str, Reported]  # tested against the whole-number table
    by_bayes: dict[str, Reported]  # PPV and NPV not declared to be from the sample
    stated: Reported | None  # the prevalence the paper states for them
    found: dict[object, tuple[list[Table], int]] = field(default_factory=dict)  # `tables`, by question

    def rates(self, reading: Reading) -> tuple[_bayes.Span, _bayes.Span, bool]:
        return _rates(self.in_table, self.cells, self.n_pos, self.n_neg, reading)

    def stated_span(self, reading: Reading) -> _bayes.Span | None:
        return None if self.stated is None else _bayes.within_scale(reading(self.stated))

    def tables(self, extra: Metrics, reading: Reading, balanced: bool) -> tuple[list[Table], int]:
        """`_tables_for`, each question answered once."""
        key = (tuple(extra.items()), reading, balanced)
        if key not in self.found:
            self.found[key] = self._tables_for(extra, reading, balanced)
        return self.found[key]

    def _tables_for(self, extra: Metrics, reading: Reading, balanced: bool) -> tuple[list[Table], int]:
        """`_search`, with `extra` values also tested against the table and
        the accuracy read as the balanced one or not."""
        values = {**self.in_table, **extra}
        if not balanced:
            return _search(self.sizes, values, reading, self.cells)
        accuracy = values.pop("accuracy", None)
        if accuracy is None:
            return [], 0
        se, sp, known = self.rates(reading)
        if not _may_be_balanced(accuracy, se, sp, reading):
            return [], 0
        if known:
            return _search(self.sizes, values, reading, self.cells)
        # One of the two is not known, so the counts must give the average, which the
        # authors may have taken of rounded values, at worst to the coarsest decimal printed.
        printed = [accuracy, *(values[m] for m in ("sensitivity", "specificity") if m in values)]
        below = max(rep.exact().lo - reading(rep).lo for rep in printed)
        above = max(reading(rep).hi - rep.exact().hi for rep in printed)
        near = Interval(reading(accuracy).lo - below, reading(accuracy).hi + above)
        n = sum(self.sizes[0]) if self.sizes else 0
        witnesses: list[Table] = []
        count = 0
        for p, polygon in _by_split(self.sizes, values, reading, self.cells, near):
            points = islice(polygon.points(), _MAX_WITNESSES - len(witnesses))
            witnesses += [Table(tp=tp, fp=n - p - tn, fn=p - tp, tn=tn) for tp, tn in points]
            count += polygon.count()
        return witnesses, count

    def fit(self, reading: Reading) -> _Fit | None:
        """The first way everything fits: the PPV and NPV in the study's own
        table before another prevalence, and a plain accuracy before a
        balanced one."""
        se, sp, known = self.rates(reading)
        for balanced in (False, True):
            by_chance = balanced and not known and len(self.sizes) > 1
            if self.by_bayes and self.stated is None:
                witnesses, count = self.tables(self.by_bayes, reading, balanced)
                if count:
                    return _Fit(witnesses, count, reading, balanced, by_chance)
            if not _bayes_fits(self.by_bayes, se, sp, self.stated_span(reading), reading):
                continue
            witnesses, count = self.tables({}, reading, balanced)
            if count:
                return _Fit(witnesses, count, reading, balanced, by_chance, own_table=not self.by_bayes)
        return None

    def sample_prevalence(self, fit: _Fit) -> _bayes.Span:
        """From the lowest to the highest share with the condition among the
        splits that have a table for the values tested against it."""
        values = dict(self.in_table)
        if fit.balanced:
            values.pop("accuracy")

        def first(sizes: list[tuple[int, int]]) -> int | None:
            return next((p for p, _ in _by_split(sizes, values, fit.reading, self.cells)), None)

        lowest, highest = first(self.sizes), first(self.sizes[::-1])
        n = sum(self.sizes[0])
        if not n or lowest is None or highest is None:
            return _bayes.WHOLE
        return Fraction(lowest, n), Fraction(highest, n)

    def predictive_notes(self, fit: _Fit) -> tuple[Note, ...]:
        """For an undeclared PPV or NPV that the study's own table does not give."""
        reading, values = fit.reading, self.by_bayes
        se, sp, known = self.rates(reading)
        names = " and ".join(_LABEL[n] for n in values)
        them = "it" if len(values) == 1 else "them"
        sample = self.sample_prevalence(fit)
        if self.tables(values, Reported.unusual, fit.balanced)[1]:
            how = unusual_text(lambda r: self.tables(values, r, fit.balanced)[1] > 0)
            own = f"The study's own 2x2 table gives the {names} only if a value was {how}"
        else:
            own = f"The study's own 2x2 table does not give the {names}"
        source = "Look up where the paper takes it from, and declare it" if len(values) == 1 else (
            "Look up where the paper takes them from, and declare it"
        )
        if known and _bayes_fits(values, se, sp, sample, reading):
            notes = [Note(
                ROUNDED_INPUTS,
                f"{own}. Bayes' rule at the sample's prevalence ({_percent(sample)}) does, from the rounded "
                f"sensitivity and specificity. A small error looks the same. {source}.",
            )]
        else:
            spans = [
                _bayes.implied_prevalence(n, span, se, sp)
                for n, rep in values.items() if (span := _bayes.within_scale(reading(rep))) is not None
            ]
            implied = max(lo for lo, _ in spans), min(hi for _, hi in spans)
            at = "a prevalence that cannot be worked out" if implied == _bayes.WHOLE else (
                f"a prevalence of {_percent(implied)}"
            )
            notes = [Note(
                OTHER_PREVALENCE,
                f"{own}, where the prevalence is {_percent(sample)}. Bayes' rule gives {them} at {at}. That is right "
                f"if the paper uses another prevalence, and an error if not. {source}.",
            )]
        exchanged = {("npv" if n == "ppv" else "ppv"): rep for n, rep in values.items()}
        if not self.tables(values, Reported.unusual, fit.balanced)[1] and (
            self.tables(exchanged, Reported.unusual, fit.balanced)[1]
        ):
            what = "with PPV and NPV exchanged" if len(values) == 2 else (
                f"if the {names} is really the {_LABEL[next(iter(exchanged))]}"
            )
            notes.append(Note(SWAPPED, f"The study's own 2x2 table fits {what}. Check that they are not swapped."))
        return tuple(notes)


def _bayes_misfit(values: _Values) -> str:
    """Why the PPV and NPV do not fit, when a table gives the rest."""
    reading = Reported.unusual
    se, sp, _ = values.rates(reading)
    spans = {n: _bayes.within_scale(reading(rep)) for n, rep in values.by_bayes.items()}
    outside = [_LABEL[n] for n, span in spans.items() if span is None]
    if outside:
        return f"The {' and '.join(outside)} is outside 0 to 1, which no prevalence gives."
    if values.stated is not None:
        at = values.stated_span(reading)
        assert at is not None  # the stated prevalence is between 0 and 1
        ranges = {"ppv": _bayes.ppv_range(se, sp, at), "npv": _bayes.npv_range(se, sp, at)}
        could = "; ".join(f"{_LABEL[n]} {_percent(ranges[n])} (printed: {rep.text})" for n, rep in values.by_bayes.items())
        return (
            f"At the stated prevalence of {values.stated.text} the sensitivity and specificity do not give the printed "
            f"values by Bayes' rule, under {ANY_ROUNDING}. Each could be: {could}"
            + (", and both must come from one prevalence." if len(spans) == 2 else ".")
        )
    implied = " and ".join(
        f"the {_LABEL[n]} a prevalence of {_percent(_bayes.implied_prevalence(n, span, se, sp))}"
        for n, span in spans.items() if span is not None
    )
    return (
        f"No prevalence gives both the PPV and the NPV with this sensitivity and specificity, under {ANY_ROUNDING}: "
        f"{implied}, and the same sensitivity and specificity must give both."
    )


# --- Values averaged over readers or folds (ADR 0019) -----------------------------

AVERAGED = "averaged-not-tested"
UNCLEAR = "pooled-or-averaged-unclear"
_AVERAGING_NOTES = (
    ("averaged", AVERAGED, "averaged over readers or folds, so it is no count out of the group"),
    ("unclear", UNCLEAR, "from several readers or folds, and it is unclear whether counts were pooled or values averaged"),
)
_OF_GROUP = {"sensitivity": ("tp", "fn"), "specificity": ("fp", "tn")}


def _leave_out_averages(
    averaging: Mapping[str, str | None], reported: dict[str, Reported], cells: dict[str, int]
) -> tuple[dict[str, Reported], dict[str, int], tuple[Note, ...]]:
    """The values and cells without those that rest on a sensitivity or
    specificity that was, or may have been, averaged, and the notes. With
    it go its own cells (they may be sums over readers) and the accuracy, PPV
    and NPV (averages too, or computed from one)."""
    notes = []
    dropped: set[str] = set()
    for state, code, why in _AVERAGING_NOTES:
        metrics = [m for m, how in averaging.items() if how == state]
        rests_on = {c for m in metrics for c in _OF_GROUP[m]} | {"accuracy", *_PREDICTIVE} if metrics else set()
        left_out = [n for n in (*CELLS, *METRICS) if n in {*metrics, *rests_on} and (n in cells or n in reported)]
        if left_out:
            notes.append(Note(
                code,
                f"Not tested: {', '.join(left_out)}. The {' and the '.join(metrics)} is {why}; "
                "what rests on it is left out too.",
            ))
            dropped |= set(left_out)
    return (
        {n: rep for n, rep in reported.items() if n not in dropped},
        {n: v for n, v in cells.items() if n not in dropped},
        tuple(notes),
    )


def check_two_by_two(
    *,
    n_pos: int | None = None,
    n_neg: int | None = None,
    n_total: int | None = None,
    sensitivity: Reported | None = None,
    specificity: Reported | None = None,
    ppv: Reported | None = None,
    npv: Reported | None = None,
    accuracy: Reported | None = None,
    prevalence: Reported | None = None,
    tp: int | None = None,
    fp: int | None = None,
    fn: int | None = None,
    tn: int | None = None,
    ppv_npv_from_sample: bool = False,
    ppv_npv_prevalence: Reported | None = None,
    sensitivity_averaging: str | None = None,
    specificity_averaging: str | None = None,
) -> TwoByTwoResult:
    """Return the tier for a set of reported diagnostic-accuracy values.

    n_pos / n_neg are the numbers with and without the target condition by
    the reference standard. If only n_total is known, every split is tried.
    The tables are counted, not listed, so even a large study with only
    n_total takes well under a second.

    tp, fp, fn, tn are cells the paper prints, if any: only tables with
    exactly those cells are tried, and cells that disagree with the group
    sizes are INFEASIBLE. With all four, no group size need be given.

    `ppv_npv_from_sample` declares that PPV and NPV were counted in this
    sample; `ppv_npv_prevalence` is the prevalence the paper states for them,
    as printed. Without either, a PPV and NPV need only share some
    prevalence, and one of them alone is not tested (ADR 0018).

    `sensitivity_averaging` and `specificity_averaging` say how a value from
    several readers or folds was made: "pooled" (counts summed; tested as
    any other), "averaged" or "unclear" (not tested; ADR 0019).

    Implements Heathers (2025) §4.4.3, "Reconstructing contingency tables".
    """
    for count_name, count in (
        ("n_pos", n_pos), ("n_neg", n_neg), ("n_total", n_total), ("tp", tp), ("fp", fp), ("fn", fn), ("tn", tn),
    ):
        if count is not None:
            whole_number(count, count_name, minimum=0)
    averaging = {"sensitivity": sensitivity_averaging, "specificity": specificity_averaging}
    for metric, how in averaging.items():
        if how is not None and how not in AVERAGING:
            raise InputError(f"{metric}_averaging must be one of {', '.join(AVERAGING)} (got {how!r})")
    if ppv_npv_prevalence is not None:
        if ppv_npv_from_sample:
            raise InputError("give ppv_npv_from_sample or ppv_npv_prevalence, not both")
        if not 0 <= ppv_npv_prevalence.exact().lo <= 1:
            raise InputError(
                f"ppv_npv_prevalence {ppv_npv_prevalence.text!r} is not between 0 and 1; for a percentage, write it with %"
            )
    given = {name: v for name, v in zip(CELLS, (tp, fp, fn, tn)) if v is not None}
    printed = {
        name: rep
        for name, rep in {
            "sensitivity": sensitivity,
            "specificity": specificity,
            "ppv": ppv,
            "npv": npv,
            "accuracy": accuracy,
            "prevalence": prevalence,
        }.items()
        if rep is not None
    }
    reported, cells, notes = _leave_out_averages(averaging, printed, given)
    # Cells are tested against the sizes only where a size was entered,
    # not where the cells themselves give it.
    cells_tested = bool(cells) and any(v is not None for v in (n_pos, n_neg, n_total))
    if n_total is None:
        # A group size known only from cells that were left out: any table
        # needs one, but nothing may be tested against it.
        for size, metric in (("n_pos", "sensitivity"), ("n_neg", "specificity")):
            a, b = _OF_GROUP[metric]
            if (n_pos if size == "n_pos" else n_neg) is None and a in given and b in given and a not in cells:
                reported.pop("prevalence", None)
                if size == "n_pos":
                    n_pos = given[a] + given[b]
                else:
                    n_neg = given[a] + given[b]
    pos, neg, total = implied_sizes(n_pos, n_neg, n_total, cells)
    if total is None and n_pos is None and pos is not None and neg is None:
        raise InputError("TP + FN give n_pos; give n_neg or n_total")
    if total is None and n_neg is None and neg is not None and pos is None:
        raise InputError("FP + TN give n_neg; give n_pos or n_total")
    by_bayes = {} if ppv_npv_from_sample else {n: r for n, r in reported.items() if n in _PREDICTIVE}
    in_table = {n: r for n, r in reported.items() if n not in by_bayes}
    conflicts = cell_conflicts(n_pos, n_neg, n_total, cells)
    sizes = [] if conflicts else list(group_sizes(pos, neg, total))
    if total is not None and len(sizes) == 1:
        pos, neg = sizes[0]
    values = _Values(sizes, pos, neg, cells, in_table, by_bayes, ppv_npv_prevalence)
    se, sp, _ = values.rates(Reported.unusual)
    bayes_tested = _bayes_tested(by_bayes, se, sp, values.stated_span(Reported.unusual))
    names = tuple(cells) + tuple(n for n in reported if n in in_table or n in bayes_tested)
    if bayes_tested and ppv_npv_prevalence is not None:
        names += ("ppv_npv_prevalence",)
    untested = [_LABEL[n] for n in by_bayes if n not in bayes_tested]
    experimental = REGISTRY[NAME].experimental

    def result(tier: Tier, witnesses: list[Table], count: int, explanation: str) -> TwoByTwoResult:
        if untested:
            explanation += (
                f" {' and '.join(untested)} {'was' if len(untested) == 1 else 'were'} not tested: "
                + ("with what is known, any value fits." if ppv_npv_prevalence is not None else
                   "no source was declared, and some prevalence always fits.")
            )
        return TwoByTwoResult(
            tier=tier,
            inputs_tested=() if tier is Tier.NOT_CHECKABLE else names,
            experimental=experimental,
            explanation=explanation,
            notes=notes,
            given_cells=given,
            witnesses=witnesses,
            n_witnesses=count,
        )

    if conflicts:
        return result(
            Tier.INFEASIBLE, [], 0,
            f"The printed cells disagree with the group sizes: {'; '.join(conflicts)}. No 2x2 table has them all.",
        )
    fit = (values.fit(Reported.conventional) or values.fit(Reported.unusual)) if sizes else None
    in_table_tested = set(in_table)
    if fit is not None and fit.by_chance:  # sensitivity or specificity, and the group sizes, not known
        in_table_tested.discard("accuracy")
        names = tuple(n for n in names if n != "accuracy")
    nothing_tested = not in_table_tested and not bayes_tested and not cells_tested
    if fit is not None:
        if fit.balanced:
            notes = (_BALANCED_NOTE, *notes)
        if not fit.own_table and ppv_npv_prevalence is None:
            notes = values.predictive_notes(fit) + notes
    if nothing_tested and sizes:
        what = "No value that could fail" if printed else "No metric"
        return result(
            Tier.NOT_CHECKABLE, [], 0, f"{what} was reported, so there is nothing to test the sample sizes against.",
        )
    if fit is not None:
        witnesses, count = fit.witnesses, fit.count
        if not reported:
            return result(
                Tier.FEASIBLE, witnesses, count,
                f"The printed cells agree with the group sizes ({count} table(s) have them); no metric was tested.",
            )
        with_cells = " and have the printed cells" if cells else ""
        what = "every reported value"
        beside = ""
        if not fit.own_table:
            what = "every other reported value" if in_table else "the group sizes"
            tested = " and ".join(_LABEL[n] for n in bayes_tested)
            if ppv_npv_prevalence is not None and tested:
                beside = f" {tested} follow{'s' if len(bayes_tested) == 1 else ''} at the stated prevalence."
            elif tested:
                beside = f" {tested} share one prevalence."
        elif notes and not fit.balanced:
            what = "every value tested"
        if fit.reading is Reported.conventional:
            return result(
                Tier.FEASIBLE, witnesses, count,
                f"{count} whole-number 2x2 table(s) reproduce {what} "
                f"under conventional rounding{with_cells}.{beside}",
            )
        how = unusual_text(lambda reading: values.fit(reading) is not None)
        return result(
            Tier.UNUSUAL_ROUNDING, witnesses, count,
            "The values do not all fit under conventional rounding; "
            f"{count} table(s) fit if some value was {how}.{beside}" if beside else
            "No table fits under conventional rounding; "
            f"{count} table(s) fit if some value was {how}.",
        )

    # No fit. Is it the PPV and NPV, while a table gives the rest?
    without = next(
        (b for b in (False, True) if values.tables({}, Reported.unusual, b)[1]), None
    ) if sizes and by_bayes else None
    undefined = _undefined(sizes, names)
    if not sizes:
        why = "The sample sizes contradict each other, so no 2x2 table exists."
    elif without is not None:
        if without:
            notes = (_BALANCED_NOTE, *notes)
        why = _bayes_misfit(values)
    elif undefined:
        why = (
            f"No 2x2 table reproduces the reported values: {'; '.join(undefined)}, "
            "so no table gives what the paper prints."
        )
    elif cells:
        shown = ", ".join(f"{c.upper()} = {v}" for c, v in cells.items())
        why = (
            f"No whole-number 2x2 table with the printed cells ({shown}) reproduces every reported value, "
            f"under {ANY_ROUNDING}."
        )
    else:
        why = (
            "No whole-number 2x2 table reproduces every reported value, "
            f"under {ANY_ROUNDING}."
        )
    if ppv_npv_from_sample and any(n in in_table for n in _PREDICTIVE):
        why += " This rests on the declaration that PPV and NPV are from the study's own sample; check it in the paper."
    return result(Tier.INFEASIBLE, [], 0, why)
