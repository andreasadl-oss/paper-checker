"""The mappers: a verified paper record -> check calls (issue #46).

Which printed values go into which check input is decided here, in code,
never by the LLM (ADR 0002). The unit is a comparison (GLOSSARY.md): each
comparison gets one `two-by-two` call, and one `sens-spec-ci` call per
metric (sensitivity, specificity) with a CI limit extracted. A **unit** is
one such potential call; a unit is *extracted* when at least one of its
values passed the provenance check, and each extracted unit is either
mapped (a `Call`) or not (an `Unmapped`, with its reason).

The record's field names are the checks' input names, so the mapping is
direct: every value field the check takes is passed when present. Nothing
is derived: the checks themselves fill n_pos = TP + FN and n_neg = FP + TN
from printed cells. Per field, each occurrence is `read` (decimal marks and
thousands by field kind), and the occurrences must `agree` (provisional:
the same string; #63 replaces it).

A unit is not mapped when:

- **input-error**: an occurrence cannot be read as its field's kind (a
  count `1,23`), or the call's values printed without `%` are some above 1
  and some at most 1, so no one scale reads them all;
- **occurrences-differ**: a field the call takes has occurrences that read
  differently ("86.0" in a table, "86%" in the text). The call is not
  made at all, though it could be without that field: a mapping outcome,
  not a tier or a flag;
- **missing-group-size**: the checks need n_pos and n_neg (each printed,
  or given by its two cells), or n_total; without them they stop with an
  input error, so the call is not made.

**Scale.** A check call has one `percent` switch for every printed value
without `%`. A value with `%` is a percentage by its sign. Values without
it are read as percentages (percent = true) if they are all above 1, since
a proportion is at most 1 (a table column headed "Sensitivity, %"), and
as proportions if they are all at most 1. A mix is an input error.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Literal, Mapping

from dtacheck.errors import InputError
from dtacheck.pipeline.read import Kind, agree, read
from dtacheck.reported import Reported
from dtacheck.schema.provenance import Verified, VerifiedRecord
from dtacheck.schema.record import COUNT_FIELDS, Comparison, Pointer

__all__ = ["CHECKS", "DECLARATION_SOURCE", "Call", "Mapped", "Unmapped", "map_record", "where"]

CHECKS = ("two-by-two", "sens-spec-ci")
# ADR 0014: neither check takes a declaration.
DECLARATION_SOURCE: Mapping[str, str] = {"two-by-two": "none", "sens-spec-ci": "none"}

_SIZES = ("n_pos", "n_neg", "n_total")
_METRICS = ("sensitivity", "specificity", "ppv", "npv", "accuracy", "prevalence")
_CELLS = ("tp", "fp", "fn", "tn")
# The inputs both checks share, in the registry's order.
_TWO_BY_TWO = _SIZES + _METRICS + _CELLS
CI_METRICS = ("sensitivity", "specificity")  # the metrics sens-spec-ci takes a CI for

Reason = Literal["input-error", "occurrences-differ", "missing-group-size"]


def where(p: Pointer) -> str:
    """A short name for a place: `t1[1,2]` (a cell), `p3` (a paragraph),
    `t1 caption`, `t1 footnote fn1`, `f1 caption` (a figure)."""
    if p.kind == "cell":
        return f"{p.table}[{p.row},{p.col}]"
    if p.kind == "text":
        return p.paragraph
    if p.kind == "caption":
        return f"{p.table} caption"
    if p.kind == "footnote":
        return f"{p.table} footnote {p.footnote}"
    return f"{p.figure} caption"


@dataclass(frozen=True)
class Call:
    """One check call: the inputs, as `dtacheck run` takes them (counts as
    ints, reported values as strings), and for each record field used, the
    occurrences it came from."""

    comparison: str
    check: str
    values: dict[str, int | str]
    percent: bool
    sources: dict[str, tuple[Pointer, ...]]  # record field -> places, in input order
    metric: str | None = None  # sens-spec-ci: the metric whose CI this is

    @property
    def label(self) -> str:
        """The comparison id and every occurrence used, field by field."""
        parts = [f"{name}: {', '.join(where(p) for p in places)}" for name, places in self.sources.items()]
        return " | ".join([self.comparison, *parts])

    @property
    def declaration_source(self) -> str:
        return DECLARATION_SOURCE[self.check]


@dataclass(frozen=True)
class Unmapped:
    """An extracted unit for which no call is made, and why. `fields` names
    the fields at fault (missing ones, for missing-group-size)."""

    comparison: str
    check: str
    metric: str | None
    reason: Reason
    fields: tuple[str, ...]
    detail: str


@dataclass(frozen=True)
class Mapped:
    """What the mapper makes of one record: each extracted unit once, as a
    call or as unmapped, in comparison order."""

    calls: tuple[Call, ...]
    unmapped: tuple[Unmapped, ...]


def _kind(field: str) -> Kind:
    return "count" if field in COUNT_FIELDS else "proportion"


def _units(c: Comparison[Verified]) -> list[tuple[str, str | None, dict[str, str]]]:
    """(check, metric, record field -> input name) for each unit of the
    comparison that has a value extracted, in order."""
    present = c.values()
    units: list[tuple[str, str | None, dict[str, str]]] = []
    if any(f in present for f in _TWO_BY_TWO):
        units.append(("two-by-two", None, {f: f for f in _TWO_BY_TWO}))
    for m in CI_METRICS:
        lower, upper = f"{m}_ci_lower", f"{m}_ci_upper"
        if lower in present or upper in present:
            units.append(("sens-spec-ci", m, {lower: "lower", upper: "upper", **{f: f for f in _TWO_BY_TWO}}))
    return units


def _missing_group_size(present: Mapping[str, object]) -> tuple[str, ...]:
    """The sizes to give when the checks could not tell the group sizes."""
    if "n_total" in present:
        return ()
    pos = "n_pos" in present or ("tp" in present and "fn" in present)
    neg = "n_neg" in present or ("fp" in present and "tn" in present)
    if pos and neg:
        return ()
    return tuple(name for name, known in (("n_pos", pos), ("n_neg", neg)) if not known) + ("n_total",)


def _percent(values: Mapping[str, str]) -> bool:
    """The call's percent switch, from its reported values printed without
    `%`: all above 1, true; all at most 1 (or none), false; else an input
    error."""
    bare = {name: v for name, v in values.items() if not v.endswith("%")}
    above = {name for name, v in bare.items() if Reported(v).exact().lo > Fraction(1)}
    if above and len(above) < len(bare):
        raise InputError(
            "values printed without % are some above 1 and some at most 1, so neither "
            f"proportions nor percentages read them all: {', '.join(f'{k}={v}' for k, v in bare.items())}"
        )
    return bool(above)


def _map_unit(c: Comparison[Verified], check: str, metric: str | None, inputs: dict[str, str]) -> Call | Unmapped:
    present = {f: occ for f, occ in c.values().items() if f in inputs}

    def unmapped(reason: Reason, fields: tuple[str, ...], detail: str) -> Unmapped:
        return Unmapped(c.id, check, metric, reason, fields, detail)

    read_values: dict[str, list[str]] = {}
    errors: dict[str, str] = {}
    for f, occ in present.items():
        try:
            read_values[f] = [read(o.text, _kind(f)) for o in occ]
        except InputError as e:
            errors[f] = str(e)
    if errors:
        return unmapped("input-error", tuple(errors), "; ".join(f"{f}: {e}" for f, e in errors.items()))
    agreed = {f: agree(v) for f, v in read_values.items()}
    differ = tuple(f for f, v in agreed.items() if v is None)
    if differ:
        detail = "; ".join(
            f"{f}: " + ", ".join(f"{o.text!r} at {where(o.source)}" for o in present[f]) for f in differ
        )
        return unmapped("occurrences-differ", differ, detail)
    missing = _missing_group_size(present)
    if missing:
        return unmapped("missing-group-size", missing, "give n_pos and n_neg (or the cells that make them), or n_total")
    reported = {f: v for f, v in agreed.items() if _kind(f) == "proportion" and v is not None}
    try:
        percent = _percent(reported)
    except InputError as e:
        return unmapped("input-error", tuple(reported), str(e))
    values: dict[str, int | str] = {"metric": metric} if metric else {}
    sources: dict[str, tuple[Pointer, ...]] = {}
    for f, name in inputs.items():  # input order
        if f in agreed:
            v = agreed[f]
            assert v is not None
            values[name] = int(v) if _kind(f) == "count" else v
            sources[f] = tuple(o.source for o in present[f])
    return Call(c.id, check, values, percent, sources, metric)


def map_record(record: VerifiedRecord) -> Mapped:
    """The check calls for a verified paper record, and the extracted
    units that give none."""
    calls: list[Call] = []
    unmapped: list[Unmapped] = []
    for c in record.comparisons:
        for check, metric, inputs in _units(c):
            result = _map_unit(c, check, metric, inputs)
            (calls if isinstance(result, Call) else unmapped).append(result)
    return Mapped(tuple(calls), tuple(unmapped))
