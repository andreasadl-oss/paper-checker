"""Chi-squared tests on a table of counts (catalogue check #5).

Question answered: does any test a paper may have meant by "chi squared"
reproduce the reported χ² and/or p from the table of counts?

Implements Heathers (2025) §4.2.5, "Chi-squared": what a paper calls
"chi squared", or does not name at all, is usually one of three tests,
and papers often do not say which (some software even picks for the
user). So all three are tried, and the result is flagged only if none
fits:

    Pearson:  X² = sum (O - E)² / E,  E = row total * column total / N
    Yates:    X² = sum (|O - E| - c)² / E,  c = min(1/2, |O - E|)
              (2×2 tables only; c is capped at |O - E| as in R's
              chisq.test and SciPy's chi2_contingency)
    p = upper tail of chi-squared with (r - 1)(c - 1) df at X²
    Fisher's exact test: p from the hypergeometric distribution of the
              table, every margin fixed (2×2: of the top-left cell; r×c:
              Freeman–Halton, by enumerating every table, `_fisher_rxc`).

**One- and two-sided p (2×2 tables).** With one df, X² = z², so the
χ² p is the two-sided p of a z test, halving it gives the one-sided p
in the direction of the data, and 1 - p/2 the one-sided p of a test in
the other direction (the opposite tail). Fisher's test is tried two-sided, as R's `fisher.test` (the
total probability of the tables no more likely than the observed one),
and one-sided: the smaller tail (the data's direction), which SPSS prints
next to it, and the larger (the opposite tail).

**Sidedness** (`dtacheck.sidedness`). A χ² has no sign, so only
"two-sided" or "one-sided" may be entered, not a direction, and only for
a 2×2 table. With nothing entered, the two-sided p methods and the
one-sided ones in the data's direction (half p, Fisher's smaller tail)
are tried, and a p that fits only one-sided carries the note
`one-sided-not-stated`; the opposite tails are tried only when
"one-sided" is entered (then with both tails, and no two-sided method).
"two-sided" tries only the two-sided p methods. R counts a table as "no more likely" up to a relative
1e-7, SciPy up to 1e-14; both are computed and the two-sided p is the
range between them, which leans towards feasibility. With more than one
df, a χ² test has no one-sided reading.

**χ² and p are matched separately.** Software prints every test in one
table (SPSS: Pearson, continuity correction, likelihood ratio, Fisher),
and a paper may copy the χ² from one row and the p from another; Fisher's
test has no χ² of its own at all. So a reported χ² is matched by Pearson
or Yates, a reported p by any of the p methods, and the result is the
worse of the two fits. A χ² that no test gives, or a p that no test
gives, is still flagged.

**Larger tables (r×c).** Yates's correction applies only to 2×2 tables.
Fisher's exact test for an r×c table (R's `fisher.test`, SPSS's exact
test) has no sides, and SciPy computes it only by simulation, which is not
deterministic; so it is computed here by enumerating every table with the
observed margins (`dtacheck.checks._fisher_rxc`), with R's tie tolerance.
That is tried only up to `MAX_TABLES` tables (bounded before enumerating,
so the choice is deterministic). Above the cap, because a paper may have
used Fisher's test, a p that Pearson does not reproduce is never flagged:
it is set aside, and the result rests on the χ² alone (or is
NOT_CHECKABLE if no χ² was given). The result carries the note
`p-set-aside`.

**Exact arithmetic.** Counts are whole numbers, so X² is an exact
fraction: (O - E)² / E = (N O - R C)² / (N R C). Only the printed χ² and p
are intervals (`dtacheck.recompute`), and only p goes through a
distribution function.

This module is pure: no I/O, no LLM.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Sequence

import numpy as np
from scipy.stats import chi2 as chi2_distribution
from scipy.stats import hypergeom

from dtacheck.checks._fisher_rxc import MAX_TABLES, R_TIE_TOLERANCE, fisher_rxc_p
from dtacheck.errors import InputError, whole_number
from dtacheck.recompute import (
    ALPHA, STALT_K, decision_error, valid_alpha, Comparison, Method, MethodTried, Range, RecomputationResult, compare, stalt, valid_stalt_k,
)
from dtacheck.registry import REGISTRY
from dtacheck.reported import Interval, Reported, ReportedP
from dtacheck.result import Note, Tier
from dtacheck.sidedness import ONE_SIDED, TWO_SIDED, Tail, check_sidedness, one_sided_note

__all__ = ["ChiSquaredResult", "check_chi_squared"]

NAME = "chi-squared"
PEARSON = "Pearson"
YATES = "Yates (continuity-corrected)"
HALF_P = ", one-sided (half p)"
OPPOSITE_P = ", one-sided, opposite tail (1 - half p)"
FISHER_TWO_SIDED = "Fisher's exact, two-sided"
FISHER_ONE_SIDED = "Fisher's exact, one-sided"
FISHER_OPPOSITE = "Fisher's exact, one-sided, opposite tail"
# Relative tolerances for "no more likely than the observed table" in the
# two-sided Fisher p: SciPy's and R's fisher.test's.
_FISHER_TIE_TOLERANCES = (1e-14, R_TIE_TOLERANCE)
FISHER_RXC = "Fisher's exact"  # r×c: no sides
_RXC_FISHER_NOTE = (
    "Fisher's exact test is tried for a table larger than 2×2 only if at most "
    f"{MAX_TABLES:,} tables share its margins (every one is enumerated), and this "
    "one may have more, so a p that Pearson does not reproduce is not flagged"
)
P_SET_ASIDE = Note(
    "p-set-aside",
    f"the reported p is not reproduced by Pearson and is set aside: {_RXC_FISHER_NOTE}; "
    "check which test the paper used, and whether its p fits that test",
)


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


def _x2(table: tuple[tuple[int, ...], ...], yates: bool) -> Fraction:
    """Pearson's X², with Yates's correction if asked, as an exact fraction."""
    rows = [sum(row) for row in table]
    cols = [sum(col) for col in zip(*table)]
    n = sum(rows)
    total = Fraction(0)
    for row, r in zip(table, rows):
        for o, c in zip(row, cols):
            dev = abs(Fraction(n * o - r * c, n))  # |O - E|
            if yates:
                dev -= min(Fraction(1, 2), dev)
            total += dev * dev * n / (r * c)  # dev² / E
    return total


def _chi2_p(x2: Fraction, df: int) -> float:
    return float(chi2_distribution.sf(float(x2), df))


def _fisher(table: tuple[tuple[int, ...], ...]) -> tuple[Range, Range, Range]:
    """Fisher's exact p for a 2×2 table: two-sided (between SciPy's and R's
    tie tolerances), one-sided in the direction of the data (the smaller
    tail) and in the other (the larger)."""
    (a, b), (c, d) = table
    total, row1, col1 = a + b + c + d, a + b, a + c
    lo_x, hi_x = max(0, row1 + col1 - total), min(row1, col1)
    support = np.arange(lo_x, hi_x + 1)
    pmf = hypergeom.pmf(support, total, row1, col1)
    observed = pmf[a - lo_x]
    two = [min(1.0, float(pmf[pmf <= observed * (1 + tol)].sum())) for tol in _FISHER_TIE_TOLERANCES]
    lower, upper = float(hypergeom.cdf(a, total, row1, col1)), float(hypergeom.sf(a - 1, total, row1, col1))
    one, other = min(lower, upper), min(1.0, max(lower, upper))
    return Range(min(two), max(two)), Range(one, one), Range(other, other)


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
    )


def check_chi_squared(
    *,
    table: Sequence[Sequence[int]],
    chi2: Reported | None = None,
    p: ReportedP | None = None,
    sidedness: str | None = None,
    stalt_k: int = STALT_K, alpha: Fraction | float | str = ALPHA,
) -> ChiSquaredResult:
    """Does any test a paper may mean by "chi squared" (Pearson, Yates-
    corrected, or Fisher's exact test, one- or two-sided) reproduce the
    reported `chi2` and/or `p` from the `table` of counts?

    `table` is a list of rows of whole-number counts, at least 2×2. `chi2`
    is read as the interval of true values it could have been rounded
    from, and `p` as the claim it makes ("= .032", "< .001", "n.s.", ...).
    Yates is tried for 2×2 tables only; Fisher for a larger table only if
    at most `MAX_TABLES` tables share its margins, and above that a p that
    Pearson does not reproduce is set aside. `sidedness` is what the paper states: None
    (nothing: two-sided, and one-sided in the data's direction; a p that
    fits only one-sided carries the note `one-sided-not-stated`),
    "two-sided" or "one-sided" (either tail); a χ² has no direction, so "greater" and "less" are input
    errors, and "one-sided" is one for a table larger than 2×2. INFEASIBLE only if no method fits every reported
    value under any accepted rounding; UNUSUAL_ROUNDING if one fits only
    when a value was truncated; NOT_CHECKABLE when neither a χ² nor a p
    claim narrower than [0, 1] is given (or, for a table above the cap,
    only a p that Pearson does not reproduce). A negative or percent χ², a negative
    or fractional count, a ragged table or an empty row or column is an
    input error.

    Implements Heathers (2025) §4.2.5, Chi-squared.
    """
    experimental = REGISTRY[NAME].experimental
    stalt_k, alpha = valid_stalt_k(stalt_k), valid_alpha(alpha)
    p = p.at_alpha(alpha) if p is not None else None
    counts = _table(table)
    two_by_two = len(counts) == 2 and len(counts[0]) == 2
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
    if chi2 is None and p is None:
        return ChiSquaredResult(
            tier=Tier.NOT_CHECKABLE,
            experimental=experimental,
            explanation="Neither a chi-squared statistic nor a p-value that rules anything out was given, so nothing is tested.",
        )

    df = (len(counts) - 1) * (len(counts[0]) - 1)
    statistics = {PEARSON: _x2(counts, yates=False)}
    if two_by_two:
        statistics[YATES] = _x2(counts, yates=True)

    comparisons: dict[str, Comparison] = {}
    if chi2 is not None:
        comparisons["chi2"] = compare(chi2, {name: _point(float(x2)) for name, x2 in statistics.items()})
    set_aside = False
    tail_of: dict[str, Tail] = {}
    if p is not None:
        # The p methods and their sidedness: two-sided, one-sided in the data's
        # direction, or one-sided in the other (the opposite tail; a χ² has no
        # sign, so there is no "greater" or "less").
        candidates: dict[str, tuple[Range, Tail | None]] = {}
        fisher_tried = two_by_two
        for name, x2 in statistics.items():
            p_value = _chi2_p(x2, df)
            candidates[name] = Range(p_value, p_value), Tail.TWO_SIDED
            if two_by_two:  # one df: X² = z², and half p is one-sided
                candidates[name + HALF_P] = Range(p_value / 2, p_value / 2), Tail.DATA
                candidates[name + OPPOSITE_P] = Range(1 - p_value / 2, 1 - p_value / 2), _OPPOSITE
        if two_by_two:
            two_sided, one_sided, other = _fisher(counts)
            candidates[FISHER_TWO_SIDED] = two_sided, Tail.TWO_SIDED
            candidates[FISHER_ONE_SIDED] = one_sided, Tail.DATA
            candidates[FISHER_OPPOSITE] = other, _OPPOSITE
        elif (fisher := fisher_rxc_p(counts)) is not None:  # None: above the size cap
            fisher_tried = True
            candidates[FISHER_RXC] = Range(fisher, fisher), Tail.TWO_SIDED  # no sides: read as two-sided
        by_sidedness: dict[str | None, set[Tail | None]] = {
            None: {Tail.TWO_SIDED, Tail.DATA},
            TWO_SIDED: {Tail.TWO_SIDED},
            ONE_SIDED: {Tail.DATA, _OPPOSITE},
        }
        wanted = by_sidedness[sidedness]
        tried = [name for name, (_, tail) in candidates.items() if tail in wanted]
        tail_of = {name: candidates[name][1] or Tail.DATA for name in tried}  # for the note: one-sided
        by_p = compare(p, {name: _fixed(candidates[name][0]) for name in tried})
        if fisher_tried or by_p.tier is not Tier.INFEASIBLE:
            comparisons["p"] = by_p
        elif chi2 is None:
            return ChiSquaredResult(
                tier=Tier.NOT_CHECKABLE,
                inputs_tested=("table", "p"),
                experimental=experimental,
                explanation=(
                    f"Pearson's chi-squared test gives p = {by_p.recomputed}; the reported p "
                    f"{p.text!r} claims {by_p.reported_interval}. They do not meet, and with no "
                    "χ² given nothing else is left to test."
                ),
                notes=(P_SET_ASIDE,),
                **_combined({"p": by_p}).evidence(),
            )
        else:
            set_aside = True
    comparison = _combined(comparisons)

    tested = tuple(comparisons)
    failed = " and ".join(
        "χ²" if name == "chi2" else name for name, c in comparisons.items() if c.tier is Tier.INFEASIBLE
    )
    names = ", ".join(m.method for m in comparison.methods_tried)
    shape = f"{len(counts)}×{len(counts[0])}"
    stated = (
        f"Recomputed from the {shape} table, over all methods: {comparison.recomputed}; "
        f"the paper reports {comparison.reported}, which claims {comparison.reported_interval}"
    )
    explanation = {
        Tier.FEASIBLE: f"{stated}. Reproduced by: {', '.join(comparison.matched)}.",
        Tier.UNUSUAL_ROUNDING: (
            f"{stated}. Reproduced only if a value was truncated instead of rounded, "
            f"by: {', '.join(comparison.matched)}."
        ),
        Tier.INFEASIBLE: (
            f"{stated}. No method tried ({names}) reproduces the reported {failed} "
            "under any conventional rounding or truncation."
        ),
    }[comparison.tier]
    if not two_by_two:
        explanation += " Yates's correction applies to 2×2 tables only and is not tried."
    notes: tuple[Note, ...] = (P_SET_ASIDE,) if set_aside else ()
    gap = ""
    if "p" in comparisons:
        notes += one_sided_note(sidedness, comparisons["p"].methods_tried, tail_of)
        gap, p_notes = stalt(p, comparisons["p"].readings(), stalt_k)
        notes += p_notes + decision_error(p, comparisons["p"].readings(), alpha)
    return ChiSquaredResult(
        tier=comparison.tier,
        inputs_tested=("table",) + tested,
        experimental=experimental,
        explanation=explanation,
        notes=notes,
        threshold_gap=gap,
        **comparison.evidence(),
    )
