"""The mappers: a verified paper record -> check calls (issue #46).

Which printed values go into which check input is decided here, in code,
never by the LLM (ADR 0002). The unit is a comparison (GLOSSARY.md): each
comparison gets one `two-by-two` call, and one `sens-spec-ci` call per
metric (sensitivity, specificity) with a CI limit extracted. A **unit** is
one such potential call; a unit is *extracted* when at least one of its
values passed the provenance check, and each extracted unit is either
mapped (a `Call`), a variant group (a `VariantGroup`, below) or not
mapped (an `Unmapped`, with its reason).

The record's field names are the checks' input names, so the mapping is
direct: every value field the check takes is passed when present. Nothing
is derived: the checks themselves fill n_pos = TP + FN and n_neg = FP + TN
from printed cells. Per field, each occurrence is `read` (decimal marks and
thousands by field kind), and the occurrences must `agree` (#63): their
rounding intervals overlap ("86.0" in a "%" column and "86%" in the text
agree; "86%" and "87%" do not). When they agree the field uses one value,
the most precise (`most_precise`: most decimals on one scale; ties -> the
first in a table cell, else the first printed), and names every place. A
field whose occurrences disagree, or whose scale is undecidable ("86" and
"0.86", both without `%`), *differs*.

A unit is not mapped when:

- **input-error**: an occurrence cannot be read as its field's kind (a
  count `1,23`), or the call's values printed without `%` are some above 1
  and some at most 1, so no one scale reads them all;
- **occurrences-differ**: two or more fields the call takes each have
  occurrences that differ. The call is not made at all, though
  it could be without those fields, so the number of variants stays
  small: a mapping outcome, not a tier or a flag;
- **missing-group-size**: the checks need n_pos and n_neg (each printed,
  or given by its two cells), or n_total; without them they stop with an
  input error, so the call is not made.

**Variant groups** (decided 2026-12-20). When the occurrences of exactly
one field the call takes differ ("86" in a table, "87%" in the text), the
unit is a `VariantGroup`: one call per distinct value of
that field, in the order first printed, everything else the same. Each
variant's label says so (`c1 | variant 1/2 of sensitivity | ...`) and
names only the places that printed its value. A variant whose values mix
scales is an input error (an `Unmapped` in the group); the runner then
gives the group no result. The runner runs every variant and keeps a
result only if all give the same tier (`runner.py`).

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
from dtacheck.pipeline.read import Kind, agree, most_precise, read
from dtacheck.reported import Reported
from dtacheck.schema.provenance import Verified, VerifiedRecord
from dtacheck.schema.record import COUNT_FIELDS, Comparison, Pointer

__all__ = [
    "CHECKS", "DECLARATION_SOURCE", "Call", "Mapped", "Unmapped", "Variant", "VariantGroup", "map_record", "where",
]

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
class Variant:
    """Which variant of a group a call (or a variant's input error) is: the
    field whose occurrences differ, the value used (as read), the places
    that print it, and the variant's number, from 1, of how many."""

    field: str
    value: str
    places: tuple[Pointer, ...]
    index: int
    of: int

    @property
    def label(self) -> str:
        return f"variant {self.index}/{self.of} of {self.field}"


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
    variant: Variant | None = None  # set for a call in a variant group

    @property
    def label(self) -> str:
        """The comparison id, the variant if any, and every occurrence used,
        field by field."""
        parts = [f"{name}: {', '.join(where(p) for p in places)}" for name, places in self.sources.items()]
        variant = [self.variant.label] if self.variant else []
        return " | ".join([self.comparison, *variant, *parts])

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
    variant: Variant | None = None  # set for a variant of a group that is an input error


@dataclass(frozen=True)
class VariantGroup:
    """An extracted unit one of whose fields has occurrences that
    differ (#63): one variant per distinct value, each a call or, if its
    values cannot be called, an input error."""

    comparison: str
    check: str
    metric: str | None
    field: str
    variants: tuple[Call | Unmapped, ...]


@dataclass(frozen=True)
class Mapped:
    """What the mapper makes of one record: each extracted unit once, as a
    call, a variant group or unmapped, in comparison order."""

    units: tuple[Call | VariantGroup | Unmapped, ...]

    @property
    def calls(self) -> tuple[Call, ...]:
        """The units mapped to one call (variant groups not included)."""
        return tuple(u for u in self.units if isinstance(u, Call))

    @property
    def groups(self) -> tuple[VariantGroup, ...]:
        return tuple(u for u in self.units if isinstance(u, VariantGroup))

    @property
    def unmapped(self) -> tuple[Unmapped, ...]:
        return tuple(u for u in self.units if isinstance(u, Unmapped))

    @property
    def all_calls(self) -> tuple[Call, ...]:
        """Every call to run, in unit order: each mapped unit's call and
        every variant's call (a variant that is an input error has none)."""
        out: list[Call] = []
        for u in self.units:
            if isinstance(u, Call):
                out.append(u)
            elif isinstance(u, VariantGroup):
                out += [v for v in u.variants if isinstance(v, Call)]
        return tuple(out)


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


def _map_unit(
    c: Comparison[Verified], check: str, metric: str | None, inputs: dict[str, str]
) -> Call | VariantGroup | Unmapped:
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
    agreed: dict[str, str | None] = {}
    for f, values in read_values.items():
        if agree(values, _kind(f)) == "agree":
            cells = [o.source.kind == "cell" for o in present[f]]
            agreed[f] = values[most_precise(values, _kind(f), cells)]
        else:
            agreed[f] = None
    differ = tuple(f for f, v in agreed.items() if v is None)
    if len(differ) > 1:
        detail = "; ".join(
            f"{f}: " + ", ".join(f"{o.text!r} at {where(o.source)}" for o in present[f]) for f in differ
        )
        return unmapped("occurrences-differ", differ, detail)
    missing = _missing_group_size(present)
    if missing:
        return unmapped("missing-group-size", missing, "give n_pos and n_neg (or the cells that make them), or n_total")
    places = {f: tuple(o.source for o in occ) for f, occ in present.items()}
    if not differ:
        chosen = {f: v for f, v in agreed.items() if v is not None}
        return _call(c.id, check, metric, inputs, chosen, places, None)
    (field,) = differ
    distinct = list(dict.fromkeys(read_values[field]))  # in the order first printed
    variants: list[Call | Unmapped] = []
    for i, value in enumerate(distinct, 1):
        own_places = tuple(o.source for o, r in zip(present[field], read_values[field]) if r == value)
        variant = Variant(field, value, own_places, i, len(distinct))
        chosen = {f: v or value for f, v in agreed.items()}  # only `field` has no agreed value
        own = {**places, field: own_places}
        variants.append(_call(c.id, check, metric, inputs, chosen, own, variant))
    return VariantGroup(c.id, check, metric, field, tuple(variants))


def _call(
    comparison: str, check: str, metric: str | None, inputs: dict[str, str],
    chosen: dict[str, str], places: dict[str, tuple[Pointer, ...]], variant: Variant | None,
) -> Call | Unmapped:
    """The call with one read value per field, or an input error if its
    values printed without `%` mix scales."""
    reported = {f: v for f, v in chosen.items() if _kind(f) == "proportion"}
    try:
        percent = _percent(reported)
    except InputError as e:
        return Unmapped(comparison, check, metric, "input-error", tuple(reported), str(e), variant)
    values: dict[str, int | str] = {"metric": metric} if metric else {}
    sources: dict[str, tuple[Pointer, ...]] = {}
    for f, name in inputs.items():  # input order
        if f in chosen:
            v = chosen[f]
            values[name] = int(v) if _kind(f) == "count" else v
            sources[f] = places[f]
    return Call(comparison, check, values, percent, sources, metric, variant)


def map_record(record: VerifiedRecord) -> Mapped:
    """The check calls and variant groups for a verified paper record, and
    the extracted units that give none."""
    return Mapped(tuple(
        _map_unit(c, check, metric, inputs) for c in record.comparisons for check, metric, inputs in _units(c)
    ))
