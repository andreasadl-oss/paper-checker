"""The sets of comparisons a `cutoff-table` call runs on (issue #49, round 4).

A paper that prints one test's accuracy at several
cutoffs has one comparison per cutoff (docs/paper-record.md), so this
check's unit is no single item but a **cutoff set**: two or more
comparisons that differ only in their cutoff. No declaration is needed
(ADR 0015, source none): that they are the same patients is read from what
is printed. A comparison joins a set if:

- it prints a sensitivity, a specificity or a cell of its 2x2 table (TP, FP,
  FN, TN; a cell alone is enough), and names an index test and a
  reference standard, both the same as the others' (every print,
  normalised, in any letter case);
- it has one cutoff, a number with an optional sign and unit ("≥ 5",
  "> 7.5 ng/mL", "30%"), the same at every place printed; and the sign of
  the others (≥ and > point one way, ≤ and < the other) and their unit
  exactly;
- its other qualifiers are exactly the others', none of them lost in the
  provenance check;
- both group sizes are known (n_pos and n_neg, or one of them and n_total)
  and are the others': printed in the row or column of its own values, or
  at one place that every comparison of the set names.

A group size with two values among them gives no set. Two comparisons at one
cutoff (">= 5" and "> 5" too) are perhaps two analyses: the set is not
mapped (`same-cutoff`), and neither is chosen. Leaving a comparison out can
never cause a flag: it only takes a row away from the order tested.

Only sensitivity, specificity and the printed cells are used: a PPV or NPV may be for another
prevalence, and is `two-by-two`'s to test.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

from dtacheck.errors import InputError
from dtacheck.pipeline.read import read
from dtacheck.reported import Reported
from dtacheck.schema.provenance import Verified, VerifiedRecord, normalise, place
from dtacheck.schema.record import Comparison

__all__ = ["VALUES", "CutoffSet", "cutoff_sets"]

VALUES = ("sensitivity", "specificity", "tp", "fp", "fn", "tn")  # what a row gives the check
_SIZES = ("n_pos", "n_neg", "n_total")
_SIZE_PAIRS = (("n_pos", "n_neg"), ("n_pos", "n_total"), ("n_neg", "n_total"))

_CUTOFF = re.compile(
    r"^\s*(?P<sign>>=|<=|[≥≤><⩾⩽])?\s*(?P<number>[+\-\u2212\u2013]?[\d.,\u00b7]*\d)\s*(?P<unit>%|[^\W\d_]\S*)?\s*$")
_SIGNS: dict[str | None, str | None] = {
    None: None, **dict.fromkeys((">=", "≥", "⩾", ">"), "up"), **dict.fromkeys(("<=", "≤", "⩽", "<"), "down")}


@dataclass(frozen=True)
class CutoffSet:
    """Two or more comparisons that differ only in their cutoff, loosest
    first as their sign says (a cutoff with no sign: a high value is
    positive). The runner tries the other direction too. `sizes`: the two
    group sizes used, each with its places. `problem`: why it is not mapped."""

    rows: tuple[Comparison[Verified], ...]
    sizes: dict[str, list[Verified]]
    problem: tuple[Literal["same-cutoff", "missing-group-size"], tuple[str, ...], str] | None = None

    @property
    def id(self) -> str:
        """The ids of its comparisons: the set is no item of the record."""
        return " + ".join(c.id for c in self.rows)


def cutoff_places(c: Comparison[Verified]) -> list[Verified]:
    return [o for q in c.qualifiers if q.kind == "cutoff" for o in q.value]


def _cutoff(c: Comparison[Verified]) -> tuple[str | None, Fraction, str | None] | None:
    """The cutoff's direction ("up" for ≥, "down" for ≤), number and unit;
    None if there is not exactly one, or a place cannot be read or differs.
    A sign or unit printed at only some places holds for all."""
    if sum(q.kind == "cutoff" for q in c.qualifiers) != 1:
        return None
    signs, numbers, units = set(), set(), set()
    for o in cutoff_places(c):
        m = _CUTOFF.match(o.text)
        if m is None:
            return None
        try:
            # "1,000" may be 1 or 1000: an input error, so no cutoff.
            numbers.add(Reported(read(m["number"], "measure")).exact().lo)
        except InputError:
            return None
        signs.add(_SIGNS[m["sign"]])
        units.add(m["unit"])
    if len(numbers) != 1 or len(signs - {None}) > 1 or len(units - {None}) > 1:
        return None
    return next(iter(signs - {None}), None), numbers.pop(), next(iter(units - {None}), None)


def _names(occurrences: list[Verified]) -> frozenset[str]:
    return frozenset(normalise(o.text).casefold() for o in occurrences)


def _in_own_row(size: Verified, c: Comparison[Verified]) -> bool:
    """Whether a group size is printed in the table row or column of one of
    the comparison's own values."""
    a = size.source
    return a.kind == "cell" and any(
        b.kind == "cell" and b.table == a.table and (b.row == a.row or b.col == a.col)
        for m in VALUES for o in getattr(c, m) for b in [o.source])


def _size(o: Verified) -> str:
    try:
        return read(o.text, "count")
    except InputError:
        return o.text  # an input error of the call, if the set is mapped


def _set(rows: list[tuple[Fraction, Comparison[Verified]]]) -> CutoffSet | None:
    """The cutoff set of comparisons alike in all but their cutoff, sorted;
    None if their group sizes make them no set."""
    all_rows = tuple(c for _, c in rows)
    if any(len({_size(o) for c in all_rows for o in getattr(c, s)}) > 1 for s in _SIZES):
        return None
    if len({cutoff for cutoff, _ in rows}) < len(rows):
        same = tuple(c.id for cutoff, c in rows if sum(cutoff == other for other, _ in rows) > 1)
        return CutoffSet(all_rows, {}, ("same-cutoff", same, "two comparisons at one cutoff; neither is chosen"))
    known: dict[str, list[str]] = {}  # size -> the comparisons it is known for
    for s in _SIZES:
        shared = set.intersection(*({place(o) for o in getattr(c, s)} for c in all_rows))
        known[s] = [c.id for c in all_rows if any(place(o) in shared or _in_own_row(o, c) for o in getattr(c, s))]
    for a, b in _SIZE_PAIRS:
        used = tuple(c for c in all_rows if c.id in known[a] and c.id in known[b])
        if len(used) > 1:
            return CutoffSet(used, {
                s: list({place(o): o for c in used for o in getattr(c, s)}.values()) for s in (a, b)})
    missing = tuple(s for s in _SIZES if len(known[s]) < 2)
    return CutoffSet(all_rows, {}, (
        "missing-group-size", missing, "both group sizes must be printed with each row, or at one place for all"))


def cutoff_sets(record: VerifiedRecord) -> list[CutoffSet]:
    """The record's cutoff sets, in the order of their first comparisons."""
    incomplete = {f.item for f in record.failures if f.field.startswith("qualifiers[")}
    alike: dict[object, list[tuple[Fraction, Comparison[Verified]]]] = {}
    for c in record.comparisons:
        cutoff = _cutoff(c)
        if (cutoff is None or c.id in incomplete or not c.index_test or not c.reference_standard
                or not any(getattr(c, m) for m in VALUES)):
            continue
        direction, number, unit = cutoff
        others = tuple(sorted((q.kind, tuple(sorted(_names(q.value)))) for q in c.qualifiers if q.kind != "cutoff"))
        key = (_names(c.index_test), _names(c.reference_standard), others, direction, unit)
        alike.setdefault(key, []).append((number, c))
    sets = [_set(sorted(rows, key=lambda r: r[0], reverse=key[3] == "down"))  # type: ignore[index]
            for key, rows in alike.items() if len(rows) > 1]
    return [s for s in sets if s is not None]
