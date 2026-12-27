"""Cutoff tables: sensitivity can only fall and specificity only rise (catalogue A4).

A DTA addition, not in the book. It builds on Heathers (2025) §4.4.3,
"Reconstructing contingency tables" (`dtacheck.checks.contingency`).

Many DTA papers print sensitivity and specificity at several cutoffs of one
index test, on the same patients. Moving the cutoff towards stricter
positivity can only move patients from test-positive to test-negative, so
TP can only fall (or stay) and TN only rise (or stay). Each row is a 2x2
table with the same n_pos and n_neg, so `two-by-two`'s search gives every
(TP, TN) the row allows; the table is flagged only if no choice of one
table per row is monotone (TP never rising, TN never falling, equal counts
allowed).

Rows are entered in order, loosest cutoff first. The cutoffs are labels
only: the check never reads them as numbers or guesses the direction of
positivity. Entered the wrong way round, an honest table looks reversed in
every row and is flagged; when the rows fit in the reversed order, the flag
carries the note `fits-reversed-order` (docs/adr/0013: the tier stands).

**Rounding.** A row's tables are all those its printed values allow, as in
`two-by-two`. FEASIBLE when a monotone choice exists with every value
rounded conventionally; UNUSUAL_ROUNDING when one exists only if some value
was truncated or rounded twice; INFEASIBLE otherwise. A row whose own values
fit no table makes the result INFEASIBLE and is named (`two-by-two`'s test,
reported here because the rows are entered only once); the monotone test still
runs on the other rows and is shown in the evidence.

**Group sizes.** n_pos and n_neg, or n_total with the prevalence (or with
one group size), as `two-by-two` takes them: every split is tried with the
same sizes for every row, and the table is flagged only if no split fits.

**Printed cells.** A row may also give the TP, FP, FN or TN the paper
prints at that cutoff, any subset, as `two-by-two` takes them: the row's
tables are then only those with exactly those cells, and a row of cells
alone (no metric) is fine. Cells that disagree with the group sizes (TP +
FN is not n_pos, a cell larger than its group) leave the row with no
table; it is named, with the arithmetic. The group sizes are still
entered once for the table: the cells do not give them.

Out of scope: the Youden "optimal" cutoff (it needs a declaration that the
table lists every cutoff). PPV, NPV and accuracy are not used for the
ordering. They narrow a row's tables, PPV and NPV only when declared to be
from this sample, and an accuracy only if it cannot be the balanced one
(ADR 0018).

This module is pure: no I/O, no LLM, exact rational arithmetic throughout.
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, field
from typing import Sequence

from dtacheck.checks.contingency import CELLS, cell_conflicts, fitting_tables, group_sizes, narrowing_values
from dtacheck.errors import InputError, whole_number
from dtacheck.registry import REGISTRY
from dtacheck.reported import ANY_ROUNDING, CUTOFF_METRICS, CutoffRow, Reading, Reported, unusual_text
from dtacheck.result import CheckResult, Note, Tier

__all__ = ["Conflict", "CutoffTableResult", "check_cutoff_table", "monotone_chain"]

NAME = "cutoff-table"

Pair = tuple[int, int]  # (TP, TN)


@dataclass(kw_only=True)
class CutoffTableResult(CheckResult):
    # With n_total: the split the witnesses come from (n_pos, n_neg).
    split: str = ""
    # One table per row that is monotone, as "cutoff: TP=.. TN=..": the rows
    # that fit a table, when one or more does not.
    witnesses: tuple[str, ...] = ()
    # Rows whose own values fit no table, under any split tried.
    rows_without_table: tuple[str, ...] = ()
    # For each split where no monotone choice exists: the first pair of rows
    # that cannot be ordered, with their possible TP or TN.
    conflicts: tuple[str, ...] = ()


@dataclass(frozen=True)
class Conflict:
    before: int  # row index (0-based) of the earlier row
    after: int
    reach: frozenset[Pair]  # the earlier row's tables that the rows before it allow
    allowed: frozenset[Pair]  # the later row's tables


def monotone_chain(rows: Sequence[tuple[int, frozenset[Pair]]]) -> list[Pair] | Conflict:
    """A monotone choice of one (TP, TN) per row (TP never rising, TN never
    falling), or the first pair of rows where none exists."""
    first, pairs = rows[0]
    reach: dict[Pair, Pair | None] = {p: None for p in pairs}  # pair -> its predecessor in a chain
    history: list[dict[Pair, Pair | None]] = [reach]
    previous = first
    for index, allowed in rows[1:]:
        # For each candidate p, a reachable q with q.tp >= p.tp and the least
        # q.tn among those; p is reachable if that q.tn <= p.tn.
        by_tp = sorted(reach, key=lambda q: -q[0])
        neg_tps = [-q[0] for q in by_tp]
        best: list[Pair] = []
        for q in by_tp:
            best.append(q if not best or q[1] < best[-1][1] else best[-1])
        step: dict[Pair, Pair | None] = {}
        for p in allowed:
            k = bisect_right(neg_tps, -p[0])  # reach[:k] have tp >= p.tp
            if k and best[k - 1][1] <= p[1]:
                step[p] = best[k - 1]
        if not step:
            return Conflict(previous, index, frozenset(reach), allowed)
        reach, previous = step, index
        history.append(step)
    chain = [min(reach)]
    for step in reversed(history[1:]):
        parent = step[chain[-1]]
        assert parent is not None
        chain.append(parent)
    return chain[::-1]


def _span(values: set[int]) -> str:
    lo, hi = min(values), max(values)
    return str(lo) if lo == hi else f"{lo} to {hi}"


def _row_name(rows: Sequence[CutoffRow], i: int) -> str:
    return f"row {i + 1} ({rows[i].cutoff})"


def _conflict_text(rows: Sequence[CutoffRow], c: Conflict) -> str:
    a, b = c.before + 1, c.after + 1
    head = f"rows {a} ({rows[c.before].cutoff}) and {b} ({rows[c.after].cutoff}): "
    tp_a, tp_b = {p[0] for p in c.reach}, {p[0] for p in c.allowed}
    tn_a, tn_b = {p[1] for p in c.reach}, {p[1] for p in c.allowed}
    if min(tp_b) > max(tp_a):
        return head + f"TP {_span(tp_a)} at row {a} but {_span(tp_b)} at row {b}; TP cannot rise"
    if max(tn_b) < min(tn_a):
        return head + f"TN {_span(tn_a)} at row {a} but {_span(tn_b)} at row {b}; TN cannot fall"
    return head + (
        f"TP {_span(tp_a)} and TN {_span(tn_a)} at row {a}, TP {_span(tp_b)} and TN {_span(tn_b)} "
        f"at row {b}; no table at row {b} has TP no higher and TN no lower than one at row {a}"
    )


@dataclass(frozen=True)
class _SplitOutcome:
    n_pos: int
    n_neg: int
    tier: Tier
    missing: tuple[int, ...]  # rows that fit no table here
    chain: tuple[tuple[int, Pair], ...]  # (row index, pair) when a chain exists
    conflict: Conflict | None
    reversed_fits: bool


def _row_tables(
    n_pos: int, n_neg: int, metrics: list[dict[str, Reported]], cells: list[dict[str, int]], reading: Reading
) -> list[frozenset[Pair]]:
    """The tables that fit each row with every value read by `reading`."""
    return [
        frozenset((t.tp, t.tn) for t in fitting_tables(n_pos, n_neg, m, reading, c)) for m, c in zip(metrics, cells)
    ]


def _chain_exists(rows: list[frozenset[Pair]]) -> bool:
    """Whether some choice of one table per row is monotone."""
    return all(rows) and isinstance(monotone_chain(list(enumerate(rows))), list)


def _try_split(
    n_pos: int, n_neg: int, index: list[int], metrics: list[dict[str, Reported]], cells: list[dict[str, int]]
) -> _SplitOutcome:
    """The outcome for these group sizes. `index` gives each row's place in the
    printed table (rows with nothing to test are not here)."""
    rounded, either = (
        _row_tables(n_pos, n_neg, metrics, cells, reading) for reading in (Reported.conventional, Reported.unusual)
    )
    missing = tuple(i for i, s in zip(index, either) if not s)
    present = [(i, s) for i, s in zip(index, either) if s]

    def found(
        chain: list[Pair] | Conflict, rows: list[tuple[int, frozenset[Pair]]]
    ) -> tuple[tuple[int, Pair], ...]:
        return tuple((i, p) for (i, _), p in zip(rows, chain)) if isinstance(chain, list) else ()

    if not missing and all(rounded):
        chain = monotone_chain(list(zip(index, rounded)))
        if isinstance(chain, list):
            return _SplitOutcome(
                n_pos, n_neg, Tier.FEASIBLE, (), found(chain, list(zip(index, rounded))), None, False
            )
    chain = monotone_chain(present) if present else Conflict(0, 0, frozenset(), frozenset())
    witnesses = found(chain, present)
    conflict = chain if isinstance(chain, Conflict) and len(present) > 1 else None
    if not missing and witnesses:
        return _SplitOutcome(n_pos, n_neg, Tier.UNUSUAL_ROUNDING, (), witnesses, None, False)
    reversed_fits = not missing and isinstance(monotone_chain(present[::-1]), list)
    return _SplitOutcome(n_pos, n_neg, Tier.INFEASIBLE, missing, witnesses, conflict, reversed_fits)


_ORDER = (Tier.FEASIBLE, Tier.UNUSUAL_ROUNDING, Tier.INFEASIBLE)


def check_cutoff_table(
    *,
    rows: Sequence[CutoffRow],
    n_pos: int | None = None,
    n_neg: int | None = None,
    n_total: int | None = None,
    prevalence: Reported | None = None,
    ppv_npv_from_sample: bool = False,
) -> CutoffTableResult:
    """Can a table of accuracy at several cutoffs of one test, on the same
    patients, be true, with TP never rising and TN never falling?

    `rows` are the table's rows in order, loosest cutoff first, each with
    its cutoff as printed (a label) and its sensitivity, specificity and
    any PPV, NPV or accuracy as printed, and any 2x2 cells printed at that
    cutoff (`CutoffRow.cells`), which narrow the row's tables. Give n_pos and n_neg, or n_total
    with the prevalence (every split `two-by-two` allows is tried).
    `ppv_npv_from_sample` declares that every PPV and NPV was counted in this
    sample; without it they are not used.

    INFEASIBLE if a row fits no table, or if no choice of one table per row
    is monotone under any split; the note `fits-reversed-order` is set when
    the rows would fit in the reversed order. Fewer than two rows, a row
    with no metric and no cell, an unknown metric or cell, a cell that is
    not a whole number, or missing group sizes are input errors.

    A DTA addition, building on Heathers (2025) §4.4.3, Reconstructing
    contingency tables.
    """
    for count_name, count in (("n_pos", n_pos), ("n_neg", n_neg), ("n_total", n_total)):
        if count is not None:
            whole_number(count, count_name, minimum=0)
    if len(rows) < 2:
        raise InputError(f"a cutoff table needs at least two rows, got {len(rows)}")
    for i, r in enumerate(rows):
        unknown = sorted(set(r.metrics) - set(CUTOFF_METRICS))
        if unknown:
            raise InputError(
                f"{_row_name(rows, i)} has {', '.join(unknown)}; a row takes {', '.join(CUTOFF_METRICS)} "
                "(give the prevalence once, for the whole table)"
            )
        unknown_cells = sorted(set(r.cells) - set(CELLS))
        if unknown_cells:
            raise InputError(
                f"{_row_name(rows, i)} has cell {', '.join(unknown_cells)}; the cells are {', '.join(CELLS)}"
            )
        for cell, count in r.cells.items():
            whole_number(count, f"{_row_name(rows, i)} {cell}", minimum=0)
        if not r.metrics and not r.cells:
            raise InputError(
                f"{_row_name(rows, i)} has no metric or printed cell; give its sensitivity and specificity"
            )
    sizes = list(group_sizes(n_pos, n_neg, n_total))
    shared = {"prevalence": prevalence} if prevalence is not None else {}
    used = [narrowing_values(r.metrics, r.cells, n_pos, n_neg, ppv_npv_from_sample) for r in rows]
    experimental = REGISTRY[NAME].experimental
    if not sizes:
        return CutoffTableResult(
            tier=Tier.INFEASIBLE,
            inputs_tested=("rows",),
            experimental=experimental,
            explanation="The sample sizes contradict each other, so no 2x2 table exists.",
        )

    if not any(used) and not any(r.cells for r in rows):
        return CutoffTableResult(
            tier=Tier.NOT_CHECKABLE,
            experimental=experimental,
            explanation=(
                "No row prints a value that was tested. PPV and NPV are used only if declared to be from this "
                "sample (ppv_npv_from_sample), and an accuracy only if it cannot be a balanced accuracy."
            ),
        )
    # A row with no value used and no cell cannot break the order; every table would fit it.
    index = [i for i, r in enumerate(rows) if used[i] or r.cells]
    metrics = [{**shared, **used[i]} for i in index]
    cells = [rows[i].cells for i in index]
    left_out = [_row_name(rows, i) for i in range(len(rows)) if i not in index]
    not_used = f" Not used, having no value that could be tested: {'; '.join(left_out)}." if left_out else ""
    outcomes = [_try_split(p, n, index, metrics, cells) for p, n in sizes]
    tier = min((o.tier for o in outcomes), key=_ORDER.index)
    best = next(o for o in outcomes if o.tier is tier)
    several = n_pos is None or n_neg is None
    split = f"n_pos = {best.n_pos}, n_neg = {best.n_neg}" if several else ""
    witnesses = tuple(
        f"{rows[i].cutoff}: TP={tp} TN={tn}" for i, (tp, tn) in best.chain
    )
    notes: tuple[Note, ...] = ()
    if tier is not Tier.INFEASIBLE:
        how = unusual_text(
            lambda reading: any(_chain_exists(_row_tables(p, n, metrics, cells, reading)) for p, n in sizes)
        ) if tier is Tier.UNUSUAL_ROUNDING else ""
        explanation = (
            f"Some choice of one 2x2 table per row has TP never rising and TN never falling"
            + (" under conventional rounding." if tier is Tier.FEASIBLE else
               f", but only if some value was {how}.")
            + not_used
        )
        return CutoffTableResult(
            tier=tier, inputs_tested=("rows",), experimental=experimental, explanation=explanation,
            split=split, witnesses=witnesses,
        )

    missing_everywhere = sorted(set.intersection(*(set(o.missing) for o in outcomes)))
    rows_without_table = tuple(_row_name(rows, i) for i in missing_everywhere)
    conflicts = tuple(
        (f"n_pos = {o.n_pos}, n_neg = {o.n_neg}: " if several else "") + _conflict_text(rows, o.conflict)
        for o in outcomes
        if o.conflict is not None
    )
    parts = []
    if rows_without_table:
        one = len(rows_without_table) == 1
        parts.append(
            f"{'; '.join(rows_without_table)} fit{'s' if one else ''} no 2x2 table "
            f"on {'its' if one else 'their'} own, under {ANY_ROUNDING}"
        )
        disagree = [
            f"{_row_name(rows, i)}: {', '.join(found)}"
            for i in missing_everywhere
            if (found := cell_conflicts(n_pos, n_neg, n_total, rows[i].cells))
        ]
        if disagree:
            parts.append(f"the printed cells disagree with the group sizes at {'; '.join(disagree)}")
    first = next((o.conflict for o in outcomes if o.conflict is not None), None)
    if first is not None:
        where = f"rows {first.before + 1} ({rows[first.before].cutoff}) and {first.after + 1} ({rows[first.after].cutoff})"
        parts.append(
            f"no choice of one table per row has TP never rising and TN never falling ({where} "
            "cannot be ordered" + (", in the first split shown" if several else "") + ")"
        )
    if not parts:  # each split fails for a different reason
        parts.append("no split of the participants fits every row with TP never rising and TN never falling")
    explanation = "; ".join(parts)
    explanation = explanation[0].upper() + explanation[1:] + "."
    if any(name in m for m in used for name in ("ppv", "npv")):
        explanation += " This rests on the declaration that PPV and NPV are from the study's own sample."
    explanation += not_used
    if any(o.reversed_fits for o in outcomes):
        notes = (Note(
            "fits-reversed-order",
            "The rows fit if entered in the reversed order: they may have been entered strictest "
            "cutoff first. Check the table's order before reading this as an error; rows go "
            "loosest cutoff first.",
        ),)
    return CutoffTableResult(
        tier=tier, inputs_tested=("rows",), experimental=experimental, explanation=explanation,
        notes=notes, split=split if witnesses else "", witnesses=witnesses,
        rows_without_table=rows_without_table, conflicts=conflicts,
    )
