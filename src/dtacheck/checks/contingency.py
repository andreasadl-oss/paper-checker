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
    uncapped. `check_two_by_two` keeps only the first few as witnesses;
    checks built on it (a cutoff table) need them all."""
    ok = {name: _accepts(rep, lenient) for name, rep in reported.items()}
    given = cells or {}
    # Sensitivity depends on TP only and specificity on TN only, so
    # filter each margin first; the full product is then small. A
    # printed cell fixes its margin's count.
    tps = [
        tp
        for tp in range(n_pos + 1)
        if given.get("tp", tp) == tp and given.get("fn", n_pos - tp) == n_pos - tp
        and ("sensitivity" not in ok or ok["sensitivity"](_ratio(tp, n_pos)))
    ]
    tns = [
        tn
        for tn in range(n_neg + 1)
        if given.get("tn", tn) == tn and given.get("fp", n_neg - tn) == n_neg - tn
        and ("specificity" not in ok or ok["specificity"](_ratio(tn, n_neg)))
    ]
    for tp in tps:
        for tn in tns:
            t = Table(tp=tp, fp=n_neg - tn, fn=n_pos - tp, tn=tn)
            if all(fn(METRICS[name](t)) for name, fn in ok.items()):
                yield t


def _search(
    sizes: list[tuple[int, int]], reported: dict[str, Reported], lenient: bool,
    cells: dict[str, int] | None = None,
) -> tuple[list[Table], int]:
    witnesses: list[Table] = []
    count = 0
    for n_pos, n_neg in sizes:
        for t in fitting_tables(n_pos, n_neg, reported, lenient, cells):
            count += 1
            if len(witnesses) < _MAX_WITNESSES:
                witnesses.append(t)
    return witnesses, count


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
    Cost is roughly (n_pos * n_neg) per split, fine for typical studies.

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
