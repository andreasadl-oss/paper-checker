"""Fisher's exact test for an r×c table of counts, by exact enumeration
(Freeman–Halton; the p of R's `fisher.test` and SPSS's exact test).

With every row and column total fixed, a table of counts n_ij has the
multivariate hypergeometric probability

    P = (prod R_i!)(prod C_j!) / (N! prod n_ij!)

and p is the total probability of the tables with the observed margins
that are no more likely than the observed one. R counts a table as "no
more likely" up to a relative 1e-7, so tables exactly as likely as the
observed one (ties) count despite rounding in the log-probabilities.
(SciPy's 2×2 test uses 1e-14, which floating-point error in sums of
log-factorials can undercut for an r×c table, dropping ties; so only R's
tolerance is used here.)

Every table is enumerated, column by column, so the work grows fast with
the table's size and N. `tables_bound` bounds the number of tables before
enumerating; `MAX_TABLES` is the cap above which the test is not tried
(`fisher_rxc_p` returns None)
(chosen so that the slowest case at the cap takes about a second). The cap
is on a count, never on time, so whether a table is tried is
deterministic.

Pure: no I/O, no LLM.
"""

from __future__ import annotations

import math
from typing import Sequence

import numpy as np
from scipy.special import gammaln

__all__ = ["MAX_TABLES", "R_TIE_TOLERANCE", "fisher_rxc_p", "tables_bound"]

MAX_TABLES = 3_000_000
# R's relative tolerance for "no more likely than the observed table".
R_TIE_TOLERANCE = 1e-7
# Most partial tables expanded at once (bounds memory, not the result).
_CHUNK = 200_000


def _bounded_compositions(total: int, caps: Sequence[int]) -> int:
    """The number of ways to write `total` as x_1 + ... + x_k with
    0 <= x_i <= caps[i]."""
    ways = [1] + [0] * total
    for cap in caps:
        prefix = [0]
        for w in ways:
            prefix.append(prefix[-1] + w)
        ways = [prefix[s + 1] - prefix[max(0, s - cap)] for s in range(total + 1)]
    return ways[total]


def tables_bound(table: Sequence[Sequence[int]]) -> int:
    """An upper bound on the number of tables with the margins of `table`.

    A table is fixed by all its rows but one, and each row is a way of
    splitting its total into cells no larger than the column totals; so
    the product of those counts, over every row but the one with the most,
    bounds the number of tables (exact for two rows). The same holds for
    columns; the smaller bound is taken."""
    rows = [sum(row) for row in table]
    cols = [sum(col) for col in zip(*table)]

    def bound_over(lines: list[int], caps: list[int]) -> int:
        counts = sorted(_bounded_compositions(total, caps) for total in lines)
        return math.prod(counts[:-1])

    return min(bound_over(rows, cols), bound_over(cols, rows))


def _expand(row_left: np.ndarray, column: int) -> tuple[np.ndarray, np.ndarray]:
    """Every way to fill a column of total `column`, for each partial table
    in `row_left` (one row per partial table: what is left of each row
    total), keeping the rest fillable. Returns the parent index and the
    column's cells, one row per child."""
    parent = np.arange(len(row_left))
    left = np.full(len(row_left), column, dtype=np.int64)
    cells: list[np.ndarray] = []
    r = row_left.shape[1]
    for i in range(r - 1):
        rest = row_left[parent, i + 1:].sum(axis=1)  # what the rows below can still take
        lo = np.maximum(0, left - rest)
        hi = np.minimum(row_left[parent, i], left)
        k = hi - lo + 1
        idx = np.repeat(np.arange(len(left)), k)
        x = lo[idx] + np.arange(len(idx)) - np.repeat(np.cumsum(k) - k, k)
        parent, left = parent[idx], left[idx] - x
        cells = [c[idx] for c in cells] + [x]
    cells.append(left)  # the last row takes the rest
    return parent, np.stack(cells, axis=1)


def fisher_rxc_p(table: Sequence[Sequence[int]]) -> float | None:
    """Fisher's exact p for `table` (no sides): the total probability of
    the tables with its margins no more likely than it, up to R's relative
    1e-7. None if `tables_bound` is above `MAX_TABLES` (too many tables to
    enumerate)."""
    if tables_bound(table) > MAX_TABLES:
        return None
    counts = np.array(table, dtype=np.int64)
    if counts.shape[0] > counts.shape[1]:
        counts = counts.T  # fewer rows: shorter partial tables
    counts = counts[:, np.argsort(counts.sum(axis=0), kind="stable")]  # largest column last: it is fixed
    rows, cols = counts.sum(axis=1), counts.sum(axis=0)
    n = int(rows.sum())
    log_fact = gammaln(np.arange(n + 1) + 1.0)
    log_const = float(log_fact[rows].sum() + log_fact[cols].sum() - log_fact[n])
    # P = exp(log_const - S), S = sum of log n_ij! (the log weight); "no
    # more likely" is a larger S, up to the tolerance.
    threshold = float(log_fact[counts].sum()) - math.log1p(R_TIE_TOLERANCE)
    fills_per_partial = [_bounded_compositions(int(c), [int(r) for r in rows]) for c in cols]
    total = 0.0

    def fill_from(j: int, row_left: np.ndarray, log_weight: np.ndarray) -> None:
        """Every completion of these partial tables from column j on."""
        nonlocal total
        if j == len(cols) - 1:  # the last column takes what is left
            log_weight = log_weight + log_fact[row_left].sum(axis=1)
            total += float(np.exp(log_const - log_weight[log_weight >= threshold]).sum())
            return
        step = max(1, _CHUNK // fills_per_partial[j])
        for start in range(0, len(row_left), step):
            parent, cells = _expand(row_left[start:start + step], int(cols[j]))
            fill_from(
                j + 1,
                row_left[start + parent] - cells,
                log_weight[start + parent] + log_fact[cells].sum(axis=1),
            )

    fill_from(0, rows[None, :], np.zeros(1))
    return min(1.0, total)
