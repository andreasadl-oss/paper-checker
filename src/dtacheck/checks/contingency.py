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

This module is pure: no I/O, no LLM, exact rational arithmetic throughout.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction
from itertools import islice
from math import gcd
from typing import Callable, Iterable, Iterator

from dtacheck.errors import InputError, whole_number
from dtacheck.registry import REGISTRY
from dtacheck.reported import Reported
from dtacheck.result import CheckResult, Tier

__all__ = [
    "CELLS", "Table", "TwoByTwoResult", "cell_conflicts", "check_two_by_two", "fitting_tables",
    "group_sizes", "implied_sizes",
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


def _accepts(rep: Reported, lenient: bool) -> Callable[[Fraction | None], bool]:
    # A metric undefined for a table (x is None) that the paper reports
    # anyway never fits.
    interval = rep.rounded_or_truncated() if lenient else rep.conventional()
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
    n_pos: int, n_neg: int, reported: dict[str, Reported], lenient: bool,
    cells: dict[str, int] | None = None,
) -> Iterator[Table]:
    """Every table with these group sizes that reproduces every reported
    value (`lenient`: rounded or truncated) and has the printed `cells`,
    uncapped, by TP and then TN. `check_two_by_two` keeps only the first
    few as witnesses; checks built on it (a cutoff table) need them all.
    Costs about n_pos steps plus one per table."""
    n = n_pos + n_neg
    return _tables(_conditions(n, n_pos, reported, lenient, cells or {}), n)


def _search(
    sizes: list[tuple[int, int]], reported: dict[str, Reported], lenient: bool,
    cells: dict[str, int] | None = None,
) -> tuple[list[Table], int]:
    """The first few fitting tables and how many there are (counted
    exactly, not listed). `sizes` is one split or every split of n_total."""
    if not sizes:
        return [], 0
    n = sum(sizes[0])
    conditions = _conditions(n, sizes[0][0] if len(sizes) == 1 else None, reported, lenient, cells or {})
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
    n: int, n_pos: int | None, reported: dict[str, Reported], lenient: bool, cells: dict[str, int]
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
        interval = rep.rounded_or_truncated() if lenient else rep.conventional()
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
) -> TwoByTwoResult:
    """Return the tier for a set of reported diagnostic-accuracy values.

    n_pos / n_neg are the numbers with and without the target condition by
    the reference standard. If only n_total is known, every split is tried.
    The tables are counted, not listed, so even a large study with only
    n_total takes well under a second.

    tp, fp, fn, tn are cells the paper prints, if any: only tables with
    exactly those cells are tried, and cells that disagree with the group
    sizes are INFEASIBLE. With all four, no group size need be given.

    Implements Heathers (2025) §4.4.3, "Reconstructing contingency tables".
    """
    for count_name, count in (
        ("n_pos", n_pos), ("n_neg", n_neg), ("n_total", n_total), ("tp", tp), ("fp", fp), ("fn", fn), ("tn", tn),
    ):
        if count is not None:
            whole_number(count, count_name, minimum=0)
    cells = {name: v for name, v in zip(CELLS, (tp, fp, fn, tn)) if v is not None}
    reported = {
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
    names = tuple(cells) + tuple(reported)
    experimental = REGISTRY[NAME].experimental

    def result(tier: Tier, witnesses: list[Table], count: int, explanation: str) -> TwoByTwoResult:
        return TwoByTwoResult(
            tier=tier,
            inputs_tested=names,
            experimental=experimental,
            explanation=explanation,
            given_cells=cells,
            witnesses=witnesses,
            n_witnesses=count,
        )

    conflicts = cell_conflicts(n_pos, n_neg, n_total, cells)
    if conflicts:
        return result(
            Tier.INFEASIBLE, [], 0,
            f"The printed cells disagree with the group sizes: {'; '.join(conflicts)}. No 2x2 table has them all.",
        )
    # Cells are tested against the sizes only where a size was entered,
    # not where the cells themselves give it.
    cells_tested = bool(cells) and any(v is not None for v in (n_pos, n_neg, n_total))
    pos, neg, total = implied_sizes(n_pos, n_neg, n_total, cells)
    if total is None and n_pos is None and pos is not None and neg is None:
        raise InputError("TP + FN give n_pos; give n_neg or n_total")
    if total is None and n_neg is None and neg is not None and pos is None:
        raise InputError("FP + TN give n_neg; give n_pos or n_total")
    sizes = list(group_sizes(pos, neg, total))
    if not reported and sizes and not cells_tested:
        return TwoByTwoResult(
            tier=Tier.NOT_CHECKABLE,
            experimental=experimental,
            given_cells=cells,
            explanation="No metric was reported, so there is nothing to test the sample sizes against.",
        )

    witnesses, count = _search(sizes, reported, lenient=False, cells=cells)
    if count:
        if not reported:
            return result(
                Tier.FEASIBLE, witnesses, count,
                f"The printed cells agree with the group sizes ({count} table(s) have them); no metric was reported.",
            )
        with_cells = " and have the printed cells" if cells else ""
        return result(
            Tier.FEASIBLE, witnesses, count,
            f"{count} whole-number 2x2 table(s) reproduce every reported value "
            f"under conventional rounding{with_cells}.",
        )
    witnesses, count = _search(sizes, reported, lenient=True, cells=cells)
    if count:
        return result(
            Tier.UNUSUAL_ROUNDING, witnesses, count,
            "No table fits under conventional rounding; "
            f"{count} table(s) fit if some value was truncated instead of rounded.",
        )
    undefined = _undefined(sizes, names)
    if not sizes:
        why = "The sample sizes contradict each other, so no 2x2 table exists."
    elif undefined:
        why = (
            f"No 2x2 table reproduces the reported values: {'; '.join(undefined)}, "
            "so no table gives what the paper prints."
        )
    elif cells:
        given = ", ".join(f"{c.upper()} = {v}" for c, v in cells.items())
        why = (
            f"No whole-number 2x2 table with the printed cells ({given}) reproduces every reported value, "
            "under conventional rounding or truncation."
        )
    else:
        why = (
            "No whole-number 2x2 table reproduces every reported value, "
            "under conventional rounding or truncation."
        )
    return result(Tier.INFEASIBLE, [], 0, why)
