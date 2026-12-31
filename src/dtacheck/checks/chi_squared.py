"""Chi-squared tests on a table of counts (catalogue check #5).

Question answered: does any test a paper may have meant by "chi squared"
reproduce the reported χ² and/or p from the table of counts?

Implements Heathers (2025) §4.2.5, "Chi-squared": what a paper calls
"chi squared" is one of several tests, and papers often do not say which
(some software even picks for the user). The book names three (Pearson,
Yates, Fisher). The others below are printed next to them, or as "the"
chi-squared test, by common software. All are tried, and a value is
flagged only if none fits.

**The tests**, with E = row total * column total / N. For every table, with
(r - 1)(c - 1) df:

    Pearson:  X² = sum (O - E)² / E
    likelihood ratio:  G² = 2 sum O ln(O / E), an empty cell adding 0
              (a row of its own in SPSS, SAS and Stata)
    N-1:      X² (N - 1) / N. On a 2×2 table MedCalc's "chi-squared", and the
              Mantel-Haenszel or linear-by-linear χ² of SAS, SPSS, Epi Info

For a 2×2 table also:

    Yates:    X² = sum (|O - E| - c)² / E,  c = min(1/2, |O - E|), capped
              at |O - E| as in R's chisq.test and SciPy's chi2_contingency;
              and with c = 1/2 throughout (by hand, Prism)
    Yates * (N - 1) / N: the corrected Mantel-Haenszel χ² of one table
    unpooled z² = (p1 - p2)² / (p1 q1 / n1 + p2 q2 / n2): Minitab's default for
              two proportions; between the rows and between the columns,
              since the groups may be either (undefined if every share is 0 or 1)

and for a larger table, with 1 df and scores 1 to k, r the correlation of the
scores over the N participants:

    trend:    N r² (Cochran-Armitage)
    linear-by-linear:  (N - 1) r² (Mantel-Haenszel in SAS)

    p = upper tail of chi-squared at each statistic, with its df
    Fisher's exact test: p from the hypergeometric distribution of the
              table, every margin fixed (2×2: of the top-left cell; r×c:
              Freeman-Halton, by enumerating every table, `_fisher_rxc`).

**Fisher's p for a 2×2 table.** Two-sided: the total probability of the
tables no more likely than the observed one (R's `fisher.test`), or the
smaller tail doubled; and the mid-p of each, which counts half the
probability of the observed table. R counts a table as "no more likely" up to
a relative 1e-7, SciPy up to 1e-14; the p is the range between them, which
leans towards feasibility. One-sided: the smaller tail (the data's
direction), which SPSS prints next to it, its mid-p, and the opposite tails.
SPSS's exact p of Pearson's χ² (the tables at least as far from E) is tried
too.

**One- and two-sided p (2×2 tables).** With one df, X² = z², so the
χ² p is the two-sided p of a z test, halving it gives the one-sided p
in the direction of the data, and 1 - p/2 the one-sided p of a test in
the other direction (the opposite tail).

**Sidedness** (`dtacheck.sidedness`). A χ² has no sign, so only
"two-sided" or "one-sided" may be entered, not a direction, and only for
a 2×2 table. With nothing entered, the two-sided p methods and the
one-sided ones in the data's direction (half p, Fisher's smaller tail)
are tried, and a p that fits only one-sided carries the note
`one-sided-not-stated`; the opposite tails are tried only when
"one-sided" is entered (then with both tails, and no two-sided method).
"two-sided" tries only the two-sided p methods.

**When a value is tested** (ADR 0017, 0021). The list of tests is never complete,
so "no test here fits" is an impossibility only if the paper says that it
used one of them:

- A printed χ² says so itself: it is tested.
- A p is tested only if the paper names the test (`test`):
  "chi-squared", which covers every test above, Fisher's included, since
  software prints them in one table; or "fisher", Fisher's forms only.
- An unnamed p beside a χ² carries one note (`dtacheck.ordinary_p`): it
  fits the ordinary p, here that of a test that gives the printed χ² (Pearson's
  if none does); only another method (another test here, or Bonferroni); or none.
- An unnamed p alone is NOT_CHECKABLE and carries the note `test-not-named`,
  with `fits-no-computed-test` if none gives it (an adjusted model may).
- The notes that compare a p with the tests here (`one-sided-not-stated`,
  `p-far-below-threshold`, `decision-error`) need a tested p.
- "other" is a test not computed here: neither value is tested.

**Trend χ² with other scores (r×c).** A trend χ² depends on scores a paper
seldom gives, but it is at most N ρ², ρ the largest canonical
correlation (for two rows, exactly Pearson's X²). The same bound holds for
Kruskal-Wallis's χ², a correlation with group scores times N - 1. So unless
the test is named "chi-squared", which here means an ordinary one, a
misfitting χ² up to that bound is NOT_CHECKABLE with the note `may-be-trend`,
whatever the p beside it. A χ² above the bound is flagged. Named "fisher", the
p beside it is tested too, and then must be that χ²'s own tail with the df of
such a test (1, r - 1 or c - 1, below (r - 1)(c - 1)), or half of it.
If there the χ² does fit and only the p does not, a trend test must give exactly
that χ². In a table with two rows (or columns) some scores always do, but
they need not follow the order of the table: for 37%, 62% and 50% they rank
the middle group highest. So there the bound is the largest χ² with scores
in the table's order (`_ordered_trend_bound`), which such a χ² exceeds unless
the shares rise or fall throughout.

**χ² and p are matched separately.** Software prints every test in one
table, and a paper may copy the χ² from one row and the p from another;
Fisher's test has no χ² of its own at all. So a reported χ² is matched by
any statistic, a reported p by any of the p methods, and the result is the
worse of the fits of the values tested. A χ² that no test gives, or a named p
that no test gives, is still flagged.

**Larger tables (r×c).** Fisher's exact test for an r×c table (R's
`fisher.test`, SPSS's exact test) has no sides, and SciPy computes it only
by simulation, which is not deterministic; so it is computed here by
enumerating every table with the observed margins
(`dtacheck.checks._fisher_rxc`), with R's tie tolerance.
That is tried only up to `MAX_TABLES` tables (bounded before enumerating,
so the choice is deterministic). Above the cap, because a paper may have
used Fisher's test, a p that no other test reproduces is never flagged:
it is set aside, and the result rests on the χ² alone (or is
NOT_CHECKABLE if no χ² was given). The result carries the note
`p-set-aside`.

**Exact arithmetic.** Counts are whole numbers, so every statistic but G² is
an exact fraction: (O - E)² / E = (N O - R C)² / (N R C). Only the printed χ²
and p are intervals (`dtacheck.recompute`), and only p goes through a
distribution function.

This module is pure: no I/O, no LLM.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from fractions import Fraction
from typing import Sequence

import numpy as np
from scipy.stats import chi2 as chi2_distribution
from scipy.stats import hypergeom

from dtacheck.checks._fisher_rxc import MAX_TABLES, R_TIE_TOLERANCE, fisher_rxc_p
from dtacheck.errors import InputError, whole_number
from dtacheck.ordinary_p import FITS_NO_COMPUTED_TEST, bonferroni, undeclared
from dtacheck.recompute import (
    ALPHA, STALT_K, Comparison, Fit, Method, MethodTried, PSettings, Range, RecomputationResult, compare, meets,
)
from dtacheck.registry import CHI_SQUARED_TESTS, REGISTRY
from dtacheck.reported import ANY_ROUNDING, Interval, Reported, ReportedP
from dtacheck.result import Note, Tier
from dtacheck.sidedness import ONE_SIDED, TWO_SIDED, Tail, check_sidedness, one_sided_note

__all__ = ["ChiSquaredResult", "check_chi_squared"]

NAME = "chi-squared"
PEARSON = "Pearson"
YATES = "Yates (continuity-corrected)"
YATES_UNCAPPED = "Yates, correction not capped"
G2 = "Likelihood ratio (G²)"
N_1 = "N-1 (Mantel-Haenszel)"
CMH_CORRECTED = "Mantel-Haenszel, continuity-corrected"
Z2_ROWS = "Unpooled z², between rows"
Z2_COLUMNS = "Unpooled z², between columns"
TREND_N = "Trend, scores 1 to k (N r²)"
TREND_N_1 = "Linear-by-linear, scores 1 to k ((N-1) r²)"
HALF_P = ", one-sided (half p)"
OPPOSITE_P = ", one-sided, opposite tail (1 - half p)"
FISHER_TWO_SIDED = "Fisher's exact, two-sided"
FISHER_ONE_SIDED = "Fisher's exact, one-sided"
FISHER_OPPOSITE = "Fisher's exact, one-sided, opposite tail"
FISHER_DOUBLED = "Fisher's exact, two-sided (doubled)"
MID_P = "Fisher's mid-p, two-sided"
MID_P_DOUBLED = "Fisher's mid-p, two-sided (doubled)"
MID_P_ONE_SIDED = "Fisher's mid-p, one-sided"
MID_P_OPPOSITE = "Fisher's mid-p, one-sided, opposite tail"
EXACT_PEARSON = "Exact p of Pearson's χ²"
# Relative tolerances for "no more likely than the observed table" in the
# two-sided Fisher p: SciPy's and R's fisher.test's.
_FISHER_TIE_TOLERANCES = (1e-14, R_TIE_TOLERANCE)
FISHER_RXC = "Fisher's exact"  # r×c: no sides
_ABOVE_CAP = (
    f"Fisher's exact test is tried for a table larger than 2×2 only if at most {MAX_TABLES:,} tables share its "
    "margins (every one is enumerated), which may not hold here"
)
P_SET_ASIDE = Note(
    "p-set-aside",
    f"the reported p is set aside: no other test computed here gives it, and {_ABOVE_CAP}; check which test the "
    "paper used, and whether its p fits that test",
)
FISHER_SET_ASIDE = Note(  # Fisher's test named, so no other was tried
    P_SET_ASIDE.code, f"the reported p is set aside: {_ABOVE_CAP}; check it with software that computes that test"
)
TEST_NOT_NAMED = "test-not-named"
FITS_NO_COMPUTED = Note(
    FITS_NO_COMPUTED_TEST,
    "no test computed here gives the reported p. That is no error by itself (it may come from another test, such "
    "as an adjusted model), but it is worth looking up which test the paper used",
)
MAY_BE_TREND = Note(
    "may-be-trend",
    "no test computed here gives all the reported values, but a test for trend with other scores than 1 to k, or a "
    "Kruskal-Wallis test, could: look up which test the paper used. If it is an ordinary chi-squared test, "
    "enter it as chi-squared, and the values are tested",
)

CHI_SQUARED, FISHER, OTHER = CHI_SQUARED_TESTS  # what `test` may be

_OPPOSITE = None  # the tag of a one-sided p in the direction against the data


@dataclass(kw_only=True)
class ChiSquaredResult(RecomputationResult):
    pass


def _table(table: Sequence[Sequence[int]]) -> tuple[tuple[int, ...], ...]:
    if isinstance(table, (str, bytes)) or not isinstance(table, Sequence):
        raise InputError(f"table must be a list of rows of whole-number counts, got {table!r}")
    rows = []
    for i, row in enumerate(table, start=1):
        if isinstance(row, (str, bytes)) or not isinstance(row, Sequence):
            raise InputError(f"row {i} of the table must be a list of whole-number counts, got {row!r}")
        for x in row:
            whole_number(x, f"a count in row {i} of the table", minimum=0)
        rows.append(tuple(row))
    if len(rows) < 2 or len(rows[0]) < 2:
        raise InputError("a chi-squared test needs a table of at least 2 rows and 2 columns")
    if any(len(row) != len(rows[0]) for row in rows):
        raise InputError("every row of the table must have the same number of counts")
    for i, row in enumerate(rows, start=1):
        if sum(row) == 0:
            raise InputError(f"row {i} has no counts; leave out empty rows (the test is undefined with them)")
    for j in range(len(rows[0])):
        if sum(row[j] for row in rows) == 0:
            raise InputError(
                f"column {j + 1} has no counts; leave out empty columns (the test is undefined with them)"
            )
    return tuple(rows)


def _pearson(table: tuple[tuple[int, ...], ...], correction: Fraction = Fraction(0)) -> Fraction:
    """Pearson's X² as an exact fraction, each |O - E| less `correction`."""
    rows = [sum(row) for row in table]
    cols = [sum(col) for col in zip(*table)]
    n = sum(rows)
    total = Fraction(0)
    for row, r in zip(table, rows):
        for o, c in zip(row, cols):
            dev = abs(Fraction(n * o - r * c, n)) - correction  # |O - E|
            total += dev * dev * n / (r * c)  # dev² / E
    return total


def _g2(table: tuple[tuple[int, ...], ...]) -> float:
    """The likelihood-ratio χ², 2 sum O ln(O / E); an empty cell adds 0."""
    rows = [sum(row) for row in table]
    cols = [sum(col) for col in zip(*table)]
    n = sum(rows)
    terms = (o * math.log(o * n / (r * c)) for row, r in zip(table, rows) for o, c in zip(row, cols) if o)
    return max(0.0, 2 * math.fsum(terms))


def _unpooled_z2(groups: Sequence[tuple[int, ...]]) -> Fraction | None:
    """The square of the z of two proportions, each with its own variance;
    None if both variances are 0."""
    (a, b), (c, d) = groups
    n1, n2 = a + b, c + d
    variance = Fraction(a * b, n1**3) + Fraction(c * d, n2**3)
    return (Fraction(a, n1) - Fraction(c, n2)) ** 2 / variance if variance else None


def _r2(table: tuple[tuple[int, ...], ...]) -> Fraction:
    """The squared correlation of row and column number over the participants."""
    cells = [(i, j, o) for i, row in enumerate(table) for j, o in enumerate(row)]
    n = sum(o for _, _, o in cells)
    si, sj = sum(i * o for i, _, o in cells), sum(j * o for _, j, o in cells)
    cov = n * sum(i * j * o for i, j, o in cells) - si * sj
    return Fraction(
        cov * cov,
        (n * sum(i * i * o for i, _, o in cells) - si * si) * (n * sum(j * j * o for _, j, o in cells) - sj * sj),
    )


def _trend_bound(table: tuple[tuple[int, ...], ...]) -> float:
    """The largest N r² over all row and column scores: N times the largest
    squared canonical correlation, the first singular value of
    (O - E) / sqrt(R C)."""
    counts = np.array(table, dtype=float)
    n = counts.sum()
    outer = np.outer(counts.sum(axis=1), counts.sum(axis=0))
    return float(n * np.linalg.svd((counts - outer / n) / np.sqrt(outer), compute_uv=False)[0] ** 2)


def _ordered_trend_bound(table: tuple[tuple[int, ...], ...]) -> float:
    """`_trend_bound` for scores that rise or fall along the table. With two
    rows the best such scores are the columns' shares, neighbours pooled
    until they are in order (isotonic regression), so it is Pearson's X² of
    the pooled table. Larger tables: `_trend_bound`, which is never lower."""
    if len(table) > 2 and len(table[0]) > 2:
        return _trend_bound(table)
    columns = list(zip(*table)) if len(table) == 2 else list(table)

    def pooled(columns: Sequence[tuple[int, ...]]) -> Fraction:
        pools: list[tuple[int, int]] = []
        for a, b in columns:
            while pools and pools[-1][0] * (a + b) > a * sum(pools[-1]):  # a larger share before a smaller one
                before = pools.pop()
                a, b = a + before[0], b + before[1]
            pools.append((a, b))
        return _pearson(tuple(pools))

    return float(max(pooled(columns), pooled(columns[::-1])))


def _statistics(table: tuple[tuple[int, ...], ...]) -> dict[str, tuple[float, int]]:
    """Every statistic tried for this table, with its df."""
    n = sum(map(sum, table))
    df = (len(table) - 1) * (len(table[0]) - 1)
    pearson = _pearson(table)
    n_1 = Fraction(n - 1, n)
    found: dict[str, tuple[Fraction | float | None, int]] = {PEARSON: (pearson, df)}
    if df == 1:
        (a, b), (c, d) = table
        dev = Fraction(abs(a * d - b * c), n)  # |O - E|, the same in every cell
        half = Fraction(1, 2)
        yates = _pearson(table, min(half, dev))
        found[YATES] = yates, 1
        if dev < half:
            found[YATES_UNCAPPED] = _pearson(table, half), 1
        found[CMH_CORRECTED] = yates * n_1, 1
        found[Z2_ROWS] = _unpooled_z2(table), 1
        found[Z2_COLUMNS] = _unpooled_z2(((a, c), (b, d))), 1
    else:
        r2 = _r2(table)
        found[TREND_N] = n * r2, 1
        found[TREND_N_1] = (n - 1) * r2, 1
    found[G2] = _g2(table), df
    found[N_1] = pearson * n_1, df
    return {name: (float(x2), k) for name, (x2, k) in found.items() if x2 is not None}


def _chi2_p(x2: float, df: int) -> float:
    return float(chi2_distribution.sf(x2, df))


def _exact(table: tuple[tuple[int, ...], ...]) -> dict[str, tuple[Range, Tail | None]]:
    """Every exact p of a 2×2 table (see the module docstring)."""
    (a, b), (c, d) = table
    total, row1, col1 = a + b + c + d, a + b, a + c
    lo_x, hi_x = max(0, row1 + col1 - total), min(row1, col1)
    support = np.arange(lo_x, hi_x + 1)
    pmf = hypergeom.pmf(support, total, row1, col1)
    observed = float(pmf[a - lo_x])
    # Between SciPy's and R's tie tolerances.
    likely = [float(pmf[pmf <= observed * (1 + tol)].sum()) for tol in _FISHER_TIE_TOLERANCES]
    lower, upper = float(hypergeom.cdf(a, total, row1, col1)), float(hypergeom.sf(a - 1, total, row1, col1))
    one, other = min(lower, upper), max(lower, upper)
    mid = one - observed / 2
    far = abs(total * support - row1 * col1) >= abs(total * a - row1 * col1)  # |x - E| >= |O - E|

    def p_range(*values: float) -> Range:
        return Range(min(1.0, min(values)), min(1.0, max(values)))

    return {
        FISHER_TWO_SIDED: (p_range(*likely), Tail.TWO_SIDED),
        FISHER_ONE_SIDED: (p_range(one), Tail.DATA),
        FISHER_OPPOSITE: (p_range(other), _OPPOSITE),
        FISHER_DOUBLED: (p_range(2 * one), Tail.TWO_SIDED),
        MID_P: (p_range(*(x - observed / 2 for x in likely)), Tail.TWO_SIDED),
        MID_P_DOUBLED: (p_range(2 * mid), Tail.TWO_SIDED),
        MID_P_ONE_SIDED: (p_range(mid), Tail.DATA),
        MID_P_OPPOSITE: (p_range(1 - mid), _OPPOSITE),
        EXACT_PEARSON: (p_range(float(pmf[far].sum())), Tail.TWO_SIDED),
    }


def _p_methods(
    table: tuple[tuple[int, ...], ...], statistics: dict[str, tuple[float, int]], fisher_only: bool
) -> tuple[dict[str, tuple[Range, Tail | None]], bool]:
    """Every p tried and its sidedness: two-sided, one-sided in the data's
    direction, or one-sided in the other (the opposite tail; a χ² has no
    sign, so there is no "greater" or "less"). And whether Fisher's test is
    among them (not above the size cap)."""
    two_by_two = len(table) == len(table[0]) == 2
    found: dict[str, tuple[Range, Tail | None]] = {}
    for name, (x2, df) in {} if fisher_only else statistics.items():
        p = _chi2_p(x2, df)
        found[name] = Range(p, p), Tail.TWO_SIDED
        if two_by_two:  # one df: X² = z², and half p is one-sided
            found[name + HALF_P] = Range(p / 2, p / 2), Tail.DATA
            found[name + OPPOSITE_P] = Range(1 - p / 2, 1 - p / 2), _OPPOSITE
    if two_by_two:
        exact = _exact(table)
        if fisher_only:
            del exact[EXACT_PEARSON]
        return {**found, **exact}, True
    fisher = fisher_rxc_p(table)
    if fisher is None:  # above the size cap
        return found, False
    found[FISHER_RXC] = Range(fisher, fisher), Tail.TWO_SIDED  # no sides: read as two-sided
    return found, True


def _may_be_trend(
    table: tuple[tuple[int, ...], ...], bound: float, chi2: Reported, p: ReportedP | None
) -> bool:
    """Whether a trend test, or a Kruskal-Wallis test, whose χ² is at most
    `bound` could give this χ² on an r×c table, and this p with it: its tail
    with the df of such a test, or half of that (one-sided)."""
    printed = chi2.unusual()
    if not meets(Range(0.0, bound), printed):
        return False
    if p is None:
        return True
    lo = max(0.0, float(printed.lo))
    hi = max(lo, min(float(printed.hi), bound))
    r, c = len(table), len(table[0])
    tails = [(_chi2_p(hi, df), _chi2_p(lo, df)) for df in {1, r - 1, c - 1} - {(r - 1) * (c - 1)}]
    claimed = p.unusual()
    return any(meets(Range(a / k, b / k), claimed) for a, b in tails for k in (1, 2))


def _undeclared_p(p: ReportedP, by_p: Comparison, methods: dict[str, Method], given: tuple[str, ...]
                  ) -> tuple[Comparison, Note]:
    """The note on a p beside a χ² whose test is not named, and `by_p` with the
    Bonferroni p that fit. The ordinary p is that of a test in `given`, those
    that give the χ²; with none, Pearson's."""
    own = {name: method for name, method in methods.items()
           if name.removesuffix(HALF_P).removesuffix(OPPOSITE_P) in (given or (PEARSON,))}
    ordinary = [name for name in by_p.matched if name in own]
    others = [name for name in by_p.matched if name not in own]
    if not ordinary:
        times = bonferroni(p, dict(sorted(own.items(), key=lambda m: m[0].endswith((HALF_P, OPPOSITE_P)))))
        others += [m.method for m in times]
        by_p = replace(by_p, methods_tried=by_p.methods_tried + times, matched=by_p.matched + tuple(m.method for m in times))
    return by_p, undeclared(p, ordinary, others)


def _fixed(values: Range) -> Method:
    """A method whose values do not depend on how the inputs are read:
    counts are exact."""
    return lambda reading: values


def _point(x: float) -> Method:
    return _fixed(Range(x, x))


_TIER_ORDER = (Tier.INFEASIBLE, Tier.UNUSUAL_ROUNDING, Tier.FEASIBLE)


def _combined(comparisons: dict[str, Comparison]) -> Comparison:
    """One comparison per reported value ("chi2", "p"), each tried against
    its own methods, joined: the tier is the worse of the two, the evidence
    is labelled by value, and with both values each method is named after
    the value it was tried on ("p: Pearson")."""
    both = len(comparisons) > 1

    def joined(field: str) -> str:
        return "; ".join(f"{name}: {getattr(c, field)}" for name, c in comparisons.items())

    def named(name: str, method: str) -> str:
        return f"{name}: {method}" if both else method

    return Comparison(
        tier=min((c.tier for c in comparisons.values()), key=_TIER_ORDER.index),
        reported=joined("reported"),
        reported_interval=joined("reported_interval"),
        recomputed=joined("recomputed"),
        methods_tried=tuple(
            MethodTried(named(name, m.method), m.recomputed, m.fit)
            for name, c in comparisons.items() for m in c.methods_tried
        ),
        matched=tuple(named(name, m) for name, c in comparisons.items() for m in c.matched),
        how_rounded=" and another ".join(
            dict.fromkeys(c.how_rounded for c in comparisons.values() if c.how_rounded)
        ),
    )


def check_chi_squared(
    *,
    table: Sequence[Sequence[int]],
    chi2: Reported | None = None,
    p: ReportedP | None = None,
    sidedness: str | None = None,
    test: str | None = None,
    stalt_k: int = STALT_K, alpha: Fraction | float | str = ALPHA,
) -> ChiSquaredResult:
    """Does any test a paper may mean by "chi squared" (Pearson, Yates-
    corrected, likelihood ratio, N-1, trend, Fisher's exact, ...; see the
    module docstring) reproduce the reported `chi2` and/or `p` from the
    `table` of counts?

    `table` is a list of rows of whole-number counts, at least 2×2. `chi2`
    is read as the interval of true values it could have been rounded
    from, and `p` as the claim it makes ("= .032", "< .001", "n.s.", ...).
    `test` is the test the paper names: "chi-squared" (any of them, but no
    test for trend), "fisher", or "other" (not computed here: nothing is
    tested). A p is tested only if it is named (ADR 0017, 0021). Without a
    name, beside a χ² it has a note that says what it fits; alone it is
    NOT_CHECKABLE with the note `test-not-named`, and `fits-no-computed-test`
    if none gives it. An unnamed χ² on a table larger than 2×2 that only a
    trend test with other scores could give is NOT_CHECKABLE with the note
    `may-be-trend`.
    Fisher is tried for a table larger than 2×2 only if at most `MAX_TABLES`
    tables share its margins; above that a p that no other test
    reproduces is set aside. `sidedness` is what the paper states: None
    (nothing: two-sided, and one-sided in the data's direction; a p that
    fits only one-sided carries the note `one-sided-not-stated`),
    "two-sided" or "one-sided" (either tail); a χ² has no direction, so
    "greater" and "less" are input errors, and "one-sided" is one for a
    table larger than 2×2. INFEASIBLE only if some tested value fits no
    method under any accepted rounding; UNUSUAL_ROUNDING if one fits only
    when it was truncated or rounded twice; NOT_CHECKABLE also when neither a χ²
    nor a p claim narrower than [0, 1] is given (or, for a table above the cap,
    only a p that is set aside). A negative or percent χ², a negative or
    fractional count, a ragged table or an empty row or column is an input
    error.

    Implements Heathers (2025) §4.2.5, Chi-squared.
    """
    experimental = REGISTRY[NAME].experimental
    settings = PSettings.checked(stalt_k, alpha)
    if test is not None and test not in CHI_SQUARED_TESTS:
        raise InputError(f"test must be one of {', '.join(CHI_SQUARED_TESTS)} (got {test!r})")
    p = settings.read(p)
    counts = _table(table)
    two_by_two = len(counts) == len(counts[0]) == 2
    sidedness = check_sidedness(
        sidedness,
        allowed=(TWO_SIDED, ONE_SIDED) if two_by_two else (TWO_SIDED,),
        why=(
            "a chi-squared statistic has no sign, so a one-sided test has no stated direction here; "
            "enter one-sided"
            if two_by_two
            else "a chi-squared test with more than one df has no one-sided reading"
        ),
    )
    if chi2 is not None:
        if chi2.is_percent:
            raise InputError(f"a chi-squared statistic is not a percent (got {chi2.text!r})")
        if chi2.conventional().hi < 0:
            raise InputError(f"a chi-squared statistic cannot be negative (got {chi2.text!r})")
    if p is not None and p.conventional() == Interval(Fraction(0), Fraction(1)):
        p = None  # a claim every p meets tests nothing

    def not_checkable(why: str, notes: tuple[Note, ...] = (), tried: Comparison | None = None) -> ChiSquaredResult:
        return ChiSquaredResult(
            tier=Tier.NOT_CHECKABLE, experimental=experimental, explanation=why, notes=notes,
            **(tried.evidence() if tried else {}),
        )

    if chi2 is None and p is None:
        return not_checkable(
            "Neither a chi-squared statistic nor a p-value that rules anything out was given, so nothing is tested."
        )
    if test == OTHER:
        return not_checkable(
            "The test was entered as other: one that this check does not compute, so nothing is tested."
        )

    statistics = _statistics(counts)
    if test == CHI_SQUARED:  # an ordinary one: a trend test is `other`
        statistics = {name: s for name, s in statistics.items() if name not in (TREND_N, TREND_N_1)}
    comparisons: dict[str, Comparison] = {}
    if chi2 is not None:
        comparisons["chi2"] = compare(chi2, {name: _point(x2) for name, (x2, _) in statistics.items()})
    set_aside = False
    untested: Comparison | None = None  # a p beside a χ², its test not named
    p_note: tuple[Note, ...] = ()
    tail_of: dict[str, Tail] = {}
    if p is not None:
        # A χ² printed beside a named Fisher's test names a chi-squared test too.
        candidates, fisher_tried = _p_methods(counts, statistics, fisher_only=test == FISHER and chi2 is None)
        by_sidedness: dict[str | None, set[Tail | None]] = {
            None: {Tail.TWO_SIDED, Tail.DATA},
            TWO_SIDED: {Tail.TWO_SIDED},
            ONE_SIDED: {Tail.DATA, _OPPOSITE},
        }
        wanted = by_sidedness[sidedness]
        tried = [name for name, (_, tail) in candidates.items() if tail in wanted]
        if not tried:  # Fisher's test alone, above the size cap
            return not_checkable("Fisher's exact test was not computed, so nothing is tested.", (FISHER_SET_ASIDE,))
        tail_of = {name: candidates[name][1] or Tail.DATA for name in tried}  # for the note: one-sided
        methods = {name: _fixed(candidates[name][0]) for name in tried}
        by_p = compare(p, methods)
        if chi2 is not None and test is None:
            by_p, note = _undeclared_p(p, by_p, methods, comparisons["chi2"].matched)
            untested, p_note = by_p, (note,)
        set_aside = not fisher_tried and not by_p.matched
        if chi2 is None and test is None:
            fitting = ", ".join(by_p.matched)
            named = Note(
                TEST_NOT_NAMED,
                "the p is given without a chi-squared statistic, and no test name was entered: look up which test "
                "the paper names, and enter it" + (f". Tests that would give this p: {fitting}" if fitting else ""),
            )
            missed = () if by_p.matched else (P_SET_ASIDE if set_aside else FITS_NO_COMPUTED,)
            return not_checkable(
                "The p was not tested. Without a chi-squared statistic, that needs the name of the test (test: "
                "chi-squared or fisher), because a correct p of another test, such as an adjusted model, would be "
                f"flagged. The tests computed here give p = {by_p.recomputed}; the reported p {p.text!r} claims "
                f"{by_p.reported_interval}.",
                (named, *missed), by_p,
            )
        if set_aside:
            untested, p_note = None, (P_SET_ASIDE,)
        elif untested is None:
            comparisons["p"] = by_p
        if set_aside and chi2 is None:
            return not_checkable(
                f"The tests computed give p = {by_p.recomputed}; the reported p {p.text!r} claims "
                f"{by_p.reported_interval}. They do not meet, and with no χ² given nothing else is left to test.",
                p_note, by_p,
            )
    comparison = _combined(comparisons)
    shown = comparison if untested is None else _combined({**comparisons, "p": untested})
    notes = p_note
    ordinary = two_by_two or test == CHI_SQUARED
    failed = " and ".join(
        "χ²" if name == "chi2" else name for name, c in comparisons.items() if c.tier is Tier.INFEASIBLE
    )
    if comparison.tier is Tier.INFEASIBLE and not ordinary and chi2 is not None:
        misfit = comparisons["chi2"].tier is Tier.INFEASIBLE
        bound = _trend_bound(counts) if misfit else _ordered_trend_bound(counts)
        if _may_be_trend(counts, bound, chi2, p if test is not None else None):
            if test is None and not set_aside and _may_be_trend(counts, bound, chi2, p):
                notes = ()  # such a test gives the p too
            return not_checkable(
                f"No test computed here gives the {failed} of {comparison.reported} (recomputed: "
                f"{comparison.recomputed}), but no test name was entered that rules out a test for trend, whose χ² "
                f"depends on its scores and is at most {bound:.2f} on this table. So nothing is tested.",
                (*notes, MAY_BE_TREND), shown,
            )

    tested = tuple(comparisons)
    names = ", ".join(m.method for m in comparison.methods_tried if ", one-sided" not in m.method)
    rests = ""
    if test is not None and "p" in failed:
        rests = f" This rests on the paper naming the test ({test}): check that it does."
    if test == CHI_SQUARED and not two_by_two:
        rests = " This rests on the test being an ordinary chi-squared test, not one for trend."
    shape = f"{len(counts)}×{len(counts[0])}"
    stated = (
        f"Recomputed from the {shape} table, over all methods: {comparison.recomputed}; "
        f"the paper reports {comparison.reported}, which claims {comparison.reported_interval}"
    )
    explanation = {
        Tier.FEASIBLE: f"{stated}. Reproduced by: {', '.join(comparison.matched)}.",
        Tier.UNUSUAL_ROUNDING: (
            f"{stated}. Reproduced only if a value was {comparison.how_rounded}, "
            f"by: {', '.join(comparison.matched)}."
        ),
        Tier.INFEASIBLE: (
            f"{stated}. No method tried ({names}) reproduces the reported {failed} "
            f"under {ANY_ROUNDING}.{rests}"
        ),
    }[comparison.tier]
    if not two_by_two:
        explanation += " Yates's correction applies to 2×2 tables only and is not tried."
    if untested is not None:
        explanation += (f" The p beside it was not tested: no test name was entered (test), and a correct p {untested.reported!r} "
                        "may be exact, corrected or adjusted.")
    gap = ""
    if "p" in comparisons:
        notes += one_sided_note(sidedness, comparisons["p"].methods_tried, tail_of)
        gap, p_notes = settings.notes(p, comparisons["p"].readings())
        notes += p_notes
    return ChiSquaredResult(
        tier=comparison.tier,
        inputs_tested=("table",) + tested + (("test",) if test is not None else ()),
        experimental=experimental,
        explanation=explanation,
        notes=notes,
        threshold_gap=gap,
        **shown.evidence(),
    )
