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
from enum import Enum
from fractions import Fraction
from typing import Callable, Iterable

__all__ = ["Reported", "Table", "Tier", "Result", "check_two_by_two"]


@dataclass(frozen=True)
class Reported:
    """A value exactly as printed in the paper.

    Keep it as a string: "87.0" and "87" are different claims, because the
    number of decimals sets how precise the authors said they were.
    """

    text: str
    percent: bool = False

    def _value_and_unit(self) -> tuple[Fraction, Fraction]:
        s = self.text.strip()
        decimals = len(s.split(".", 1)[1]) if "." in s else 0
        value = Fraction(s)
        unit = Fraction(1, 10**decimals)
        if self.percent:
            value, unit = value / 100, unit / 100
        return value, unit

    def conventional(self) -> tuple[Fraction, Fraction]:
        """Closed interval of true values that round to this text.

        Closed at both ends so that exact halves are accepted whichever way
        they were rounded (half-up or half-even): never flag an ambiguity.
        """
        v, u = self._value_and_unit()
        return v - u / 2, v + u / 2

    def truncated(self) -> tuple[Fraction, Fraction]:
        """Interval [v, v + u) of true values that truncate to this text."""
        v, u = self._value_and_unit()
        return v, v + u


class Tier(Enum):
    FEASIBLE = "feasible"  # fits under conventional rounding
    UNUSUAL_ROUNDING = "unusual_rounding"  # fits only if some value was truncated
    INFEASIBLE = "infeasible"  # no table fits: the tier-1 flag
    NOT_CHECKABLE = "not_checkable"  # nothing to test against


@dataclass(frozen=True)
class Table:
    tp: int
    fp: int
    fn: int
    tn: int


@dataclass
class Result:
    tier: Tier
    witnesses: list[Table] = field(default_factory=list)  # first few fitting tables
    n_witnesses: int = 0  # total number of fitting tables found
    metrics_checked: tuple[str, ...] = ()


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


def _fits(x: Fraction | None, interval: tuple[Fraction, Fraction], closed_top: bool) -> bool:
    if x is None:  # metric undefined for this table, yet the paper reports it
        return False
    lo, hi = interval
    return lo <= x <= hi if closed_top else lo <= x < hi


def _accepts(rep: Reported, lenient: bool) -> Callable[[Fraction | None], bool]:
    conv = rep.conventional()
    if not lenient:
        return lambda x: _fits(x, conv, True)
    trunc = rep.truncated()
    return lambda x: _fits(x, conv, True) or _fits(x, trunc, False)


def _group_sizes(
    n_pos: int | None, n_neg: int | None, n_total: int | None
) -> Iterable[tuple[int, int]]:
    if n_pos is not None and n_neg is not None:
        if n_total is not None and n_pos + n_neg != n_total:
            return []  # the sizes themselves disagree
        return [(n_pos, n_neg)]
    if n_total is None:
        raise ValueError("need n_pos and n_neg, or n_total")
    if n_pos is not None:
        return [(n_pos, n_total - n_pos)] if 0 <= n_pos <= n_total else []
    if n_neg is not None:
        return [(n_total - n_neg, n_neg)] if 0 <= n_neg <= n_total else []
    return [(p, n_total - p) for p in range(n_total + 1)]


def _search(
    sizes: list[tuple[int, int]], reported: dict[str, Reported], lenient: bool
) -> tuple[list[Table], int]:
    ok = {name: _accepts(rep, lenient) for name, rep in reported.items()}
    witnesses: list[Table] = []
    count = 0
    for n_pos, n_neg in sizes:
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
) -> Result:
    """Return the tier for a set of reported diagnostic-accuracy values.

    n_pos / n_neg are the numbers with and without the target condition by
    the reference standard. If only n_total is known, every split is tried.
    Cost is roughly (n_pos * n_neg) per split, fine for typical studies.
    """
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
    sizes = list(_group_sizes(n_pos, n_neg, n_total))
    if not reported and sizes:
        return Result(Tier.NOT_CHECKABLE)

    witnesses, count = _search(sizes, reported, lenient=False)
    if count:
        return Result(Tier.FEASIBLE, witnesses, count, names)
    witnesses, count = _search(sizes, reported, lenient=True)
    if count:
        return Result(Tier.UNUSUAL_ROUNDING, witnesses, count, names)
    return Result(Tier.INFEASIBLE, [], 0, names)
