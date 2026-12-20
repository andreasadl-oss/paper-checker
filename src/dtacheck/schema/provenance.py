"""The provenance check: is each occurrence printed where its pointer says?
(issue #43; docs/paper-record.md)

An occurrence is kept only if its printed string, normalised, occurs as a
token in exactly the cell, paragraph, table footnote or caption it points
to, normalised the same way. Otherwise it is dropped as an **extraction
failure**, with a reason, and counted; the field's other occurrences stay.
It is never repaired and never looked for elsewhere. Only the JATS body is
read (spec #54): a pointer into the abstract fails, and so does a pointer
into a cell of a table printed only as an image.

A stated scale (`<field>_scale`, issue #66) is checked the same way, and
must also state a percent ("%" not right after a digit, or "percent"):
otherwise it is dropped as `not-a-scale`. An occurrence in a cell keeps
the slots the cell covers (`slots`, spans included) and whether it is a
header or a row label (`header`, `row_label`), so the mapper can tell
which values a header's scale covers.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import Field, model_validator

from dtacheck.adapters.jats import Document
from dtacheck.schema.record import (
    FIELDS,
    SCALE_FIELDS,
    SUMMARY_FIELDS,
    REGRESSION_FIELDS,
    TEST_FIELDS,
    CaptionPointer,
    CellPointer,
    Comparison,
    FigureCaptionPointer,
    HypothesisTest,
    PaperRecord,
    Pointer,
    Printed,
    RegressionRow,
    Qualifier,
    Summary,
    TextPointer,
    _Model,
    _unique_ids,
)

__all__ = [
    "REASONS", "Failure", "Reason", "Verified", "VerifiedRecord", "check_occurrence", "normalise", "place",
    "states_percent", "verify",
]

# --- Normalisation ---------------------------------------------------------------------------

# Whitespace, including the no-break, thin and narrow spaces typesetters use.
_SPACE_CHARS = " \t\n\r\f\v\u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u202f\u205f\u3000"
_SPACE = re.compile(f"[{_SPACE_CHARS}]+")
# Minus-sign variants, and the en dash (as a minus sign or in a range; see
# docs/paper-record.md, "The en dash"), all read as ASCII "-".
_MINUS = dict.fromkeys(map(ord, "\u2212\u2012\u2013\ufe63\uff0d"), "-")
_MIDDLE_DOT = "\u00b7"


def _normalise(text: str) -> tuple[str, list[int]]:
    """The normalised text, and for each of its characters the index in
    `text` it comes from, plus one last entry: the end of the kept text."""
    out: list[str] = []
    where: list[int] = []
    pos = len(text) - len(text.lstrip(_SPACE_CHARS))
    end = len(text.rstrip(_SPACE_CHARS))
    while pos < end:
        if m := _SPACE.match(text, pos):
            if text[m.end():m.end() + 1] != "%":  # "87 %" reads as "87%"
                out.append(" ")
                where.append(pos)
            pos = m.end()
            continue
        ch = text[pos].translate(_MINUS)
        if ch == _MIDDLE_DOT or (ch == "," and out and out[-1].isdigit() and text[pos + 1:pos + 2].isdigit()):
            ch = "."
        out.append(ch)
        where.append(pos)
        pos += 1
    where.append(end)
    return "".join(out), where


def normalise(text: str) -> str:
    """Whitespace runs to one space (ends stripped), and none right before
    "%"; minus-sign variants and the en dash to "-"; a middle dot, and a
    comma between digits, to "."."""
    return _normalise(text)[0]


def _is_token(target: str, start: int, end: int, printed: str) -> bool:
    """Whether target[start:end] (normalised) stands alone as printed: no
    digit or decimal mark right before it, no digit or decimal mark plus
    digit right after it, and no minus sign right before it that the printed
    value leaves out. A "-" right after a digit joins a range ("82-90")."""
    before = target[start - 1] if start else ""
    if before.isdigit() or before == ".":
        return False
    if before == "-" and not printed.startswith("-") and not (start >= 2 and target[start - 2].isdigit()):
        return False
    after = target[end:end + 2]
    return not (after[:1].isdigit() or (after[:1] == "." and after[1:2].isdigit()))


def _find(printed: str, target: str) -> tuple[int, int] | None:
    """The first token match of `printed` in `target`, as offsets into the
    target as given (not normalised); None if there is none."""
    needle = normalise(printed)
    hay, where = _normalise(target)
    start = hay.find(needle) if needle else -1
    while start >= 0:
        end = start + len(needle)
        if _is_token(hay, start, end, needle):
            return where[start], where[end - 1] + 1
        start = hay.find(needle, start + 1)
    return None


def place(o: Printed) -> tuple[Pointer, str]:
    """What tells an occurrence's place from the field's others: its pointer
    and its printed text, normalised. A text pointer names a whole
    paragraph, so two different prints in one paragraph ("86% ... (87%)")
    are two places (#65); the same print at the same pointer is one."""
    return o.source, normalise(o.text)


# --- Results ---------------------------------------------------------------------------------

Reason = Literal["absent", "no-such-target", "not-body", "image-table", "duplicate", "not-a-scale"]
REASONS: tuple[Reason, ...] = ("absent", "no-such-target", "not-body", "image-table", "duplicate", "not-a-scale")

# What states a percent scale (issue #66): "percent" in any case
# ("percentages", "Percent"), or a "%" not right after a digit ("(%)", ", %";
# the "%" of "95%" is a value's sign, not a statement about a column).
_STATES_PERCENT = re.compile(r"(?i)percent|(?<![\d.])%")


def states_percent(printed: str) -> bool:
    """Whether a printed scale marker states a percent scale."""
    return bool(_STATES_PERCENT.search(normalise(printed)))


class Verified(Printed):
    """An occurrence found where its pointer says: `found` is exactly what
    the target has at [start, end), offsets into the text of the cell,
    paragraph, footnote or caption."""
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    found: str
    # For a cell: the slots the cell covers, as (row, col, rowspan, colspan)
    # of its top-left slot, so a header's span is known without the
    # document (which values a header's scale covers, #66).
    slots: tuple[int, int, int, int] | None = None
    # For a cell: whether it is a header (in <thead> or a <th>), and whether
    # it lies within the table's leading label columns (a row label, a
    # stub; `Table.label_columns`). Only these carry a scale to other cells.
    header: bool = False
    row_label: bool = False


class Failure(_Model):
    """An extraction failure: an occurrence dropped because it is not where
    its pointer says. `field` names it in its item ("sensitivity",
    "qualifiers[0]"); `source` tells it from the field's other occurrences.
    `item` is the id of its item (GLOSSARY.md): a comparison, summary (#67), test (#68) or
    regression row (#69; ids are unique across all four). A cell of a test's table of
    counts is named `counts[i][j]`."""
    item: str
    field: str
    text: str
    source: Pointer
    reason: Reason


class VerifiedRecord(_Model):
    """A paper record after the provenance check: only verified occurrences,
    and every occurrence dropped, with its reason."""
    schema_version: Literal[1] = 1  # SCHEMA_VERSION
    document: str
    comparisons: list[Comparison[Verified]]
    summaries: list[Summary[Verified]] = []  # Table 1 rows (issue #67)
    tests: list[HypothesisTest[Verified]] = []  # hypothesis tests (issue #68)
    regressions: list[RegressionRow[Verified]] = []  # regression rows (issue #69)
    failures: list[Failure] = []

    @property
    def groups(self) -> list[Comparison[Verified] | Summary[Verified] | HypothesisTest[Verified]
                             | RegressionRow[Verified]]:
        """The comparisons, summaries, tests and regression rows, in that order."""
        return [*self.comparisons, *self.summaries, *self.tests, *self.regressions]

    @model_validator(mode="after")
    def _distinct(self) -> VerifiedRecord:
        groups = self.groups
        _unique_ids(groups)
        # `verify` drops a print repeated at one pointer; a verified record
        # never has one.
        for c in groups:
            lists = [(name, getattr(c, name)) for name in _names(c)]
            lists += [(f"qualifiers[{k}]", q.value) for k, q in enumerate(c.qualifiers)]
            if isinstance(c, HypothesisTest):
                lists += list(c.cells().items())
            for name, occurrences in lists:
                places = [place(o) for o in occurrences]
                if len(set(places)) < len(places):
                    raise ValueError(f"{c.id} {name}: occurrences must be distinct places (pointer and print)")
        return self

    def failure_counts(self) -> dict[str, int]:
        """Extraction failures in this paper, per reason (every reason listed)."""
        return {r: sum(f.reason == r for f in self.failures) for r in REASONS}

    @property
    def n_failures(self) -> int:
        return len(self.failures)

    def values(self) -> dict[str, dict[str, list[Verified]]]:
        """The verified occurrences per item id (a comparison's, summary's,
        test's or regression row's) and field
        (fields with none left out; qualifiers aside). For the mappers (#46)
        and for comparing a value's occurrences with each other."""
        return {c.id: c.values() for c in self.groups}


def _names(c: Comparison | Summary | HypothesisTest | RegressionRow) -> tuple[str, ...]:
    """The fields of a comparison, summary, test or regression row that
    list occurrences (qualifiers and a test's counts aside)."""
    if isinstance(c, Comparison):
        return FIELDS + SCALE_FIELDS
    if isinstance(c, RegressionRow):
        return REGRESSION_FIELDS
    return SUMMARY_FIELDS if isinstance(c, Summary) else TEST_FIELDS


# --- The check -------------------------------------------------------------------------------

def _target(source: Pointer, doc: Document) -> str | Reason:
    """The text a pointer points to, or why there is none to read."""
    parts = {s.id: s.part for s in doc.sections}
    try:
        if isinstance(source, TextPointer):
            p = doc.paragraph(source.paragraph)
            return p.text if parts.get(p.section) == "body" else "not-body"
        if isinstance(source, FigureCaptionPointer):
            # The adapter gives a figure no section: its caption counts as body.
            return next(f.caption for f in doc.figures if f.id == source.figure)
        table = doc.table(source.table)
        # A table outside any section (floats-group, back) counts as body.
        if table.section is not None and parts.get(table.section) != "body":
            return "not-body"
        if isinstance(source, CaptionPointer):
            return table.caption
        if isinstance(source, CellPointer):
            if table.kind == "image":
                return "image-table"
            return table.cell(source.row, source.col).text
        return table.footnote(source.footnote).text
    except (KeyError, StopIteration):
        return "no-such-target"


def _check(occurrence: Printed, doc: Document, scale: bool = False) -> Verified | Reason:
    target = _target(occurrence.source, doc)
    if target in REASONS:
        return target  # type: ignore[return-value]
    span = _find(occurrence.text, target)
    if span is None:
        return "absent"
    if scale and not states_percent(occurrence.text):
        return "not-a-scale"
    start, end = span
    slots, header, row_label = None, False, False
    if isinstance(src := occurrence.source, CellPointer):
        table = doc.table(src.table)
        c = table.cell(src.row, src.col)
        slots = (c.row, c.col, c.rowspan, c.colspan)
        header = c.header or c.row < table.header_rows
        row_label = c.row >= table.header_rows and c.col + c.colspan <= table.label_columns()
    return Verified(text=occurrence.text, source=occurrence.source, start=start, end=end,
                    found=target[start:end], slots=slots, header=header, row_label=row_label)


def check_occurrence(occurrence: Printed, document: Document) -> Verified | Reason:
    """One occurrence checked on its own, as `verify` checks each: the
    verified occurrence, or why it fails. For anything else that points
    into a document the same way (the inventory, #47)."""
    return _check(occurrence, document)


def verify(record: PaperRecord, document: Document) -> VerifiedRecord:
    """Check every occurrence in a paper record against its normalised
    document. An occurrence that is not where it points is dropped and
    recorded as an extraction failure; the field keeps its other
    occurrences. Nothing is repaired or searched for elsewhere.

    A print repeated at one pointer within one field or qualifier is
    checked once: the first occurrence is checked, each later one with the
    same pointer and the same printed text (normalised) is dropped
    unchecked as a `duplicate` failure (issue #65). Different prints at
    one pointer (two values in one paragraph) are two places, each
    checked."""
    if record.document != document.id:
        raise ValueError(f"the record is for {record.document!r}, the document is {document.id!r}")
    failures: list[Failure] = []

    def check(c: Comparison | Summary | HypothesisTest | RegressionRow, name: str, occurrences: list[Printed]) -> list[Verified]:
        kept: list[Verified] = []
        seen: set[tuple[Pointer, str]] = set()
        for o in occurrences:
            result: Verified | Reason = (
                "duplicate" if place(o) in seen else _check(o, document, scale=name in SCALE_FIELDS))
            seen.add(place(o))
            if isinstance(result, Verified):
                kept.append(result)
            else:
                failures.append(Failure(item=c.id, field=name, text=o.text, source=o.source, reason=result))
        return kept

    def checked(c: Comparison[Printed] | Summary[Printed] | HypothesisTest[Printed] | RegressionRow[Printed]
                ) -> dict[str, object]:
        kept: dict[str, object] = {"id": c.id}
        for name in _names(c):
            kept[name] = check(c, name, getattr(c, name))
        if isinstance(c, HypothesisTest):
            # A cell whose occurrences all fail is left empty: the table
            # keeps its shape.
            kept["groups"] = list(c.groups)
            kept["counts"] = [[check(c, f"counts[{i}][{j}]", cell) for j, cell in enumerate(row)]
                              for i, row in enumerate(c.counts)]
        # A qualifier none of whose occurrences passes is dropped from the
        # list; its failures keep the item id, so a mapper can tell the
        # item is incomplete.
        kept["qualifiers"] = [
            Qualifier[Verified](kind=q.kind, value=v)
            for k, q in enumerate(c.qualifiers)
            if (v := check(c, f"qualifiers[{k}]", q.value))
        ]
        return kept

    comparisons = [Comparison[Verified].model_validate(checked(c)) for c in record.comparisons]
    summaries = [Summary[Verified].model_validate(checked(s)) for s in record.summaries]
    tests = [HypothesisTest[Verified].model_validate(checked(h)) for h in record.tests]
    regressions = [RegressionRow[Verified].model_validate(checked(b)) for b in record.regressions]
    return VerifiedRecord(document=record.document, comparisons=comparisons, summaries=summaries, tests=tests,
                          regressions=regressions, failures=failures)
