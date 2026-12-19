"""2x2 contingency-table reconstruction (catalogue check #1).

Question answered: is there any whole-number table (TP, FP, FN, TN) that
reproduces every reported diagnostic-accuracy metric, given the reported
sample sizes and the precision the values were printed with?

If no table fits, the reported numbers are arithmetically impossible. That is
a fact about the numbers, not a judgement about the authors: a typo, a wrong
denominator or a mislabelled metric produces the same result.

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

__all__ = ["Table", "TwoByTwoResult", "check_two_by_two", "fitting_tables", "group_sizes"]

NAME = "two-by-two"


@dataclass(frozen=True)
class Table:
    tp: int
    fp: int
    fn: int
    tn: int


@dataclass(kw_only=True)
class TwoByTwoResult(CheckResult):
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


def fitting_tables(n_pos: int, n_neg: int, reported: dict[str, Reported], lenient: bool) -> Iterator[Table]:
    """Every table with these group sizes that reproduces every reported
    value (`lenient`: rounded or truncated), uncapped. `check_two_by_two`
    keeps only the first few as witnesses; checks built on it (a cutoff
    table) need them all."""
    ok = {name: _accepts(rep, lenient) for name, rep in reported.items()}
    # Sensitivity depends on TP only and specificity on TN only, so
    # filter each margin first; the full product is then small.
    tps = [
        tp
        for tp in range(n_pos + 1)
        if "sensitivity" not in ok or ok["sensitivity"](_ratio(tp, n_pos))
    ]
    tns = [
        tn
        for tn in range(n_neg + 1)
        if "specificity" not in ok or ok["specificity"](_ratio(tn, n_neg))
    ]
    for tp in tps:
        for tn in tns:
            t = Table(tp=tp, fp=n_neg - tn, fn=n_pos - tp, tn=tn)
            if all(fn(METRICS[name](t)) for name, fn in ok.items()):
                yield t


def _search(
    sizes: list[tuple[int, int]], reported: dict[str, Reported], lenient: bool
) -> tuple[list[Table], int]:
    witnesses: list[Table] = []
    count = 0
    for n_pos, n_neg in sizes:
        for t in fitting_tables(n_pos, n_neg, reported, lenient):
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
) -> TwoByTwoResult:
    """Return the tier for a set of reported diagnostic-accuracy values.

    n_pos / n_neg are the numbers with and without the target condition by
    the reference standard. If only n_total is known, every split is tried.
    Cost is roughly (n_pos * n_neg) per split, fine for typical studies.

    Implements Heathers (2025) §4.4.3, "Reconstructing contingency tables".
    """
    for count_name, count in (("n_pos", n_pos), ("n_neg", n_neg), ("n_total", n_total)):
        if count is not None:
            whole_number(count, count_name, minimum=0)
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
    names = tuple(reported)
    sizes = list(group_sizes(n_pos, n_neg, n_total))
    experimental = REGISTRY[NAME].experimental
    if not reported and sizes:
        return TwoByTwoResult(
            tier=Tier.NOT_CHECKABLE,
            experimental=experimental,
            explanation="No metric was reported, so there is nothing to test the sample sizes against.",
        )

    def result(tier: Tier, witnesses: list[Table], count: int, explanation: str) -> TwoByTwoResult:
        return TwoByTwoResult(
            tier=tier,
            inputs_tested=names,
            experimental=experimental,
            explanation=explanation,
            witnesses=witnesses,
            n_witnesses=count,
        )

    witnesses, count = _search(sizes, reported, lenient=False)
    if count:
        return result(
            Tier.FEASIBLE, witnesses, count,
            f"{count} whole-number 2x2 table(s) reproduce every reported value "
            "under conventional rounding.",
        )
    witnesses, count = _search(sizes, reported, lenient=True)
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
    else:
        why = (
            "No whole-number 2x2 table reproduces every reported value, "
            "under conventional rounding or truncation."
        )
    return result(Tier.INFEASIBLE, [], 0, why)
