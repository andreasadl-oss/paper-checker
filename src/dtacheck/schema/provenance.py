"""The provenance check: is each occurrence printed where its pointer says?
(issue #43; docs/paper-record.md)

An occurrence is kept only if its printed string, normalised, occurs as a
token in exactly the cell, paragraph, table footnote or caption it points
to, normalised the same way. Otherwise it is dropped as an **extraction
failure**, with a reason, and counted; the field's other occurrences stay.
It is never repaired and never looked for elsewhere. The abstract and the
body are read (#56); an occurrence in the abstract is marked (`abstract`),
since the body's value goes before it (pipeline/abstract.py). A pointer into
a cell of a table printed only as an image fails.

A stated scale (`<field>_scale`, issue #66) is checked the same way, and
must also state a percent ("%" not right after a digit, or "percent"):
otherwise it is dropped as `not-a-scale`. An occurrence in a cell keeps
the slots the cell covers (`slots`, spans included) and whether it is a
header or a row label (`header`, `row_label`), so the mapper can tell
which values a header's scale covers.

Every occurrence also keeps the whole text it was found in (`context`),
and one in a cell what the table says around that cell (`around`): the
headers above it, its row's labels, the headings above its row, the table's
caption and footnotes. The rules that derive a declaration (issue #49,
pipeline/rules.py) read these words themselves, so a word that stops a rule
is seen whether or not the extractor copied it.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import Field, model_validator

from dtacheck.adapters.jats import Document, Table
from dtacheck.schema.record import (
    SCALE_FIELDS,
    CaptionPointer,
    CellPointer,
    Comparison,
    FigureCaptionPointer,
    FrequencyRow,
    HypothesisTest,
    Item,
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
    "REASONS", "Failure", "Reason", "TableContext", "Verified", "VerifiedRecord", "check_occurrence", "normalise", "place",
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

Reason = Literal["absent", "no-such-target", "image-table", "duplicate", "not-a-scale"]
REASONS: tuple[Reason, ...] = ("absent", "no-such-target", "image-table", "duplicate", "not-a-scale")

# What states a percent scale (issue #66): "percent" in any case
# ("percentages", "Percent"), or a "%" not right after a digit ("(%)", ", %";
# the "%" of "95%" is a value's sign, not a statement about a column).
_STATES_PERCENT = re.compile(r"(?i)percent|(?<![\d.])%")


def states_percent(printed: str) -> bool:
    """Whether a printed scale marker states a percent scale."""
    return bool(_STATES_PERCENT.search(normalise(printed)))


class TableContext(_Model):
    """What a table says around one of its body cells, read from the
    document, not from the extractor."""
    # The headers above the cell's columns, top to bottom; a cell above it in
    # the body that is a header or prints "n =" is one too.
    column_headers: tuple[str, ...] = ()
    row_labels: tuple[str, ...] = ()  # the leading label cells of its row
    # Each heading above its row: a body row with nothing outside its label
    # columns ("Sex" above "Women" and "Men"), as (row, text), top to bottom.
    headings: tuple[tuple[int, str], ...] = ()
    notes: tuple[str, ...] = ()  # the caption and the footnotes, empty ones left out
    footnotes: tuple[str, ...] = ()  # ids of the footnotes the cell or its row's labels cite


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
    abstract: bool = False  # printed in the abstract, not the body (#56)
    # The whole text of the cell, paragraph, footnote or caption, and for a
    # body cell what the table says around it: for the rules (issue #49).
    context: str | None = None
    around: TableContext | None = None


class Failure(_Model):
    """An extraction failure: an occurrence dropped because it is not where
    its pointer says. `field` names it in its item ("sensitivity",
    "qualifiers[0]"); `source` tells it from the field's other occurrences.
    `item` is the id of its item (GLOSSARY.md): a comparison, summary (#67), test (#68),
    regression row (#69) or frequency row (#49; ids are unique across all five). A cell of a test's table of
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
    frequencies: list[FrequencyRow[Verified]] = []  # frequency rows (issue #49)
    failures: list[Failure] = []

    @property
    def groups(self) -> list[Item]:
        """The comparisons, summaries, tests, regression rows and frequency
        rows, in that order."""
        return [*self.comparisons, *self.summaries, *self.tests, *self.regressions, *self.frequencies]

    @model_validator(mode="after")
    def _distinct(self) -> VerifiedRecord:
        groups = self.groups
        _unique_ids(groups)
        # `verify` drops a print repeated at one pointer; a verified record
        # never has one.
        for c in groups:
            lists = [(name, getattr(c, name)) for name in c.OCCURRENCE_FIELDS]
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
        test's, regression row's or frequency row's) and field
        (fields with none left out; qualifiers aside). For the mappers (#46)
        and for comparing a value's occurrences with each other."""
        return {c.id: c.values() for c in self.groups}


# --- The check -------------------------------------------------------------------------------

def _target(source: Pointer, doc: Document) -> str | Reason:
    """The text a pointer points to, or why there is none to read."""
    try:
        if isinstance(source, TextPointer):
            return doc.paragraph(source.paragraph).text
        if isinstance(source, FigureCaptionPointer):
            return next(f.caption for f in doc.figures if f.id == source.figure)
        table = doc.table(source.table)
        if isinstance(source, CaptionPointer):
            return table.caption
        if isinstance(source, CellPointer):
            if table.kind == "image":
                return "image-table"
            return table.cell(source.row, source.col).text
        return table.footnote(source.footnote).text
    except (KeyError, StopIteration):
        return "no-such-target"


def _in_abstract(source: Pointer, doc: Document) -> bool:
    """Whether a place (one that exists) is in the abstract. A figure, and a
    table outside any section (floats-group, back), count as body."""
    if isinstance(source, FigureCaptionPointer):
        return False
    section = doc.paragraph(source.paragraph).section if isinstance(source, TextPointer) else doc.table(source.table).section
    return any(s.id == section and s.part == "abstract" for s in doc.sections)


_N_EQUALS = re.compile(r"\b[nN]\s*=\s*\d")


def _around(table: Table, row: int, col: int) -> TableContext | None:
    """What the table says around a body cell (None for a header)."""
    if row < table.header_rows:
        return None
    labels = table.label_columns()

    def heading(r: int) -> str:
        # Empty unless the row prints only labels, or one cell across it.
        cells = [c for c in table.row(r) if c.text]
        if cells and (len(cells) == 1 or all(c.col < labels for c in cells)) and cells[0].col == 0:
            return " ".join(c.text for c in cells)
        return ""

    cell = table.cell(row, col)
    columns = range(cell.col, cell.col + cell.colspan)
    headers = [h for c in columns for h in table.column_headers(c)]
    headings = [(r, text) for r in range(table.header_rows, cell.row) if (text := heading(r))]
    for r in range(table.header_rows, cell.row):
        headers += [c.text for c in table.row(r) if c.col + c.colspan > cell.col >= max(c.col, labels)
                    and (c.header or _N_EQUALS.search(c.text)) and not heading(r)]
    own = [c for c in table.row(row) if c.col + c.colspan <= labels and c.col < cell.col]
    return TableContext(
        column_headers=tuple(dict.fromkeys(headers)), row_labels=tuple(c.text for c in own if c.text),
        headings=tuple(headings), notes=tuple(t for t in (table.caption, *(f.text for f in table.footnotes)) if t),
        footnotes=tuple(dict.fromkeys(f for c in (*own, cell) for f in c.footnotes)))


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
    slots, header, row_label, around = None, False, False, None
    if isinstance(src := occurrence.source, CellPointer):
        table = doc.table(src.table)
        c = table.cell(src.row, src.col)
        slots = (c.row, c.col, c.rowspan, c.colspan)
        header = c.header or c.row < table.header_rows
        row_label = c.row >= table.header_rows and c.col + c.colspan <= table.label_columns()
        around = _around(table, c.row, c.col)
    return Verified(text=occurrence.text, source=occurrence.source, start=start, end=end,
                    found=target[start:end], slots=slots, header=header, row_label=row_label,
                    abstract=_in_abstract(src, doc), context=target, around=around)


def check_occurrence(occurrence: Printed, document: Document) -> Verified | Reason:
    """One occurrence checked on its own, as `verify` checks each: the
    verified occurrence, or why it fails. For anything else that points
    into a document the same way (the inventory, #47). Its surroundings
    (`context`, `around`), which only the rules read, are left out."""
    result = _check(occurrence, document)
    return result.model_copy(update={"context": None, "around": None}) if isinstance(result, Verified) else result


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

    def check(c: Item, name: str, occurrences: list[Printed]) -> list[Verified]:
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

    def checked(c: Item) -> dict[str, object]:
        kept: dict[str, object] = {"id": c.id}
        for name in c.OCCURRENCE_FIELDS:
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
    frequencies = [FrequencyRow[Verified].model_validate(checked(f)) for f in record.frequencies]
    return VerifiedRecord(document=record.document, comparisons=comparisons, summaries=summaries, tests=tests,
                          regressions=regressions, frequencies=frequencies, failures=failures)
