"""The provenance check: is each occurrence printed where its pointer says?
(issue #43; docs/paper-record.md)

An occurrence is kept only if its printed string, normalised, occurs as a
token in exactly the cell, paragraph, table footnote or caption it points
to, normalised the same way. A quote of words (`WORD_FIELDS`) may differ in
capitals: "assuming ..." for a sentence that begins "Assuming". Otherwise it is dropped as an **extraction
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

The verified record also keeps the paper's text whole (`said`): every
paragraph, caption, footnote and table cell with its section's titles. The
rules on comparisons and tests (ADR 0020) search it for words that stop
them, since a paper may say "per lesion" far from the value.

**Frequency tables** (issue #49). An extractor names a table's columns and
rows; once its places are checked, code reads the cells and makes a
**frequency row** of each that prints a count with its percentage (`_rows`):

- "45 (30.0)", "45/144 (31.2%)", "45 [30.0]", "45, 30.0%"; the percentage
  first ("30.0 (45)") if the places labelling the table say "% (n)"; or the
  count in one column and the percentage in another, joined. More in the cell
  ("45 (30.0) *") is still read, and stops the rule (`cell-format`);
- any other cell makes no row and is listed (`no_pair`): "-", "12.3 (4.5)",
  "28.6%" without a count, and a cell shared by two rows or groups;
- a row or column the table does not have, or one named twice, is an
  extraction failure. Without one of its columns a table gives no rows at
  all: a total over the groups would then be wrong.

A category's name is its row's label, read here too.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Literal

from pydantic import Field, model_validator

from dtacheck.adapters.jats import Cell, Document, Table
from dtacheck.schema.record import (
    SCALE_FIELDS,
    WORD_FIELDS,
    CaptionPointer,
    CellPointer,
    Comparison,
    FigureCaptionPointer,
    FootnotePointer,
    FrequencyGroup,
    FrequencyRow,
    FrequencyTable,
    FrequencyVariable,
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
    "PERCENT_FIRST", "REASONS", "Failure", "NoPair", "Passage", "Reason", "TableContext", "Verified", "VerifiedRecord", "check_occurrence", "normalise", "place",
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


# "0.7" and "0.7%" are both read, as 70% and 0.7%; "94.0" only as 94%.
_SMALL = re.compile(r"[<>=~\u2264\u2265 ]*(?:0?\.\d+|0|1(?:\.0*)?)")


def _is_token(target: str, start: int, end: int, printed: str) -> bool:
    """Whether target[start:end] (normalised) stands alone as printed: no
    digit or decimal mark right before it, no digit or decimal mark plus
    digit right after it, and no minus sign right before it that the printed
    value leaves out, nor, for a value up to 1, a "%" right after it. A "-" right after a digit joins a range ("82-90")."""
    before = target[start - 1] if start else ""
    if before.isdigit() or before == ".":
        return False
    if before == "-" and not printed.startswith("-") and not (start >= 2 and target[start - 2].isdigit()):
        return False
    after = target[end:end + 2]
    if after[:1] == "%" and _SMALL.fullmatch(printed):
        return False
    return not (after[:1].isdigit() or (after[:1] == "." and after[1:2].isdigit()))


def _find(printed: str, target: str, any_case: bool = False) -> tuple[int, int] | None:
    """The first token match of `printed` in `target`, as offsets into the
    target as given (not normalised); None if there is none. `any_case`:
    capitals may differ."""
    needle = normalise(printed)
    hay, where = _normalise(target)
    if any_case and len(hay.lower()) == len(hay):
        needle, hay = needle.lower(), hay.lower()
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
    # Ids of those cited, but by no cell that is this one, labels its row or
    # stands over it (a header, a heading): about other values.
    footnotes_elsewhere: tuple[str, ...] = ()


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


class Passage(Verified):
    """One whole place of the paper: a paragraph, caption, footnote or table
    cell, with the titles of the sections it is in, outermost first."""
    sections: tuple[str, ...] = ()


class Failure(_Model):
    """An extraction failure: an occurrence dropped because it is not where
    its pointer says. `field` names it in its item ("sensitivity",
    "qualifiers[0]"); `source` tells it from the field's other occurrences.
    `item` is the id of its item (GLOSSARY.md): a comparison, summary (#67), test (#68),
    regression row (#69) or frequency table (#49; ids are unique across all five). A cell of a test's table of
    counts is named `counts[i][j]`; a frequency table's row or column that
    the table does not have ("variables[0].rows[1]", "groups[0].count_col")
    has no text, and its source is the first cell it would have."""
    item: str
    field: str
    text: str
    source: Pointer
    reason: Reason


class NoPair(_Model):
    """A cell a frequency table names (`item`) that prints no count with a
    percentage, so gives no frequency row: its text and place."""
    item: str
    text: str
    source: CellPointer


class VerifiedRecord(_Model):
    """A paper record after the provenance check: only verified occurrences,
    and every occurrence dropped, with its reason. `frequencies` are the
    frequency rows code read from the cells of `frequency_tables`, and
    `no_pair` the cells that gave none. `said` is every place of the paper
    that prints a letter, for the rules."""
    schema_version: Literal[1] = 1  # SCHEMA_VERSION
    document: str
    comparisons: list[Comparison[Verified]]
    summaries: list[Summary[Verified]] = []  # Table 1 rows (issue #67)
    tests: list[HypothesisTest[Verified]] = []  # hypothesis tests (issue #68)
    regressions: list[RegressionRow[Verified]] = []  # regression rows (issue #69)
    frequency_tables: list[FrequencyTable[Verified]] = []  # counts with percentages, per table (issue #49)
    frequencies: list[FrequencyRow[Verified]] = []  # read from their cells
    no_pair: list[NoPair] = []
    said: list[Passage] = Field(default=[], repr=False)
    failures: list[Failure] = []
    # The items with a qualifier none of whose places passed, so that is no longer listed.
    lost_qualifiers: list[str] = []

    @property
    def groups(self) -> list[Item]:
        """The comparisons, summaries, tests, regression rows and frequency
        rows, in that order."""
        return [*self.comparisons, *self.summaries, *self.tests, *self.regressions, *self.frequencies]

    @model_validator(mode="after")
    def _distinct(self) -> VerifiedRecord:
        groups = self.groups
        _unique_ids([*groups, *self.frequency_tables])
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
    over = [c for c in table.cells if c.row < cell.row and (
        c.row < table.header_rows and c.col < cell.col + cell.colspan and cell.col < c.col + c.colspan
        or c.row >= table.header_rows and (c.header and c.col <= cell.col < c.col + c.colspan or heading(c.row)))]
    here = {f for c in (*own, *over, cell) for f in c.footnotes}
    return TableContext(
        column_headers=tuple(dict.fromkeys(headers)), row_labels=tuple(c.text for c in own if c.text),
        headings=tuple(headings), notes=tuple(t for t in (table.caption, *(f.text for f in table.footnotes)) if t),
        footnotes=tuple(dict.fromkeys(f for c in (*own, cell) for f in c.footnotes)),
        footnotes_elsewhere=tuple(dict.fromkeys(f for c in table.cells for f in c.footnotes if f not in here)))


def _check(occurrence: Printed, doc: Document, scale: bool = False, words: bool = False) -> Verified | Reason:
    target = _target(occurrence.source, doc)
    if target in REASONS:
        return target  # type: ignore[return-value]
    span = _find(occurrence.text, target, any_case=words)
    if span is None:
        return "absent"
    if scale and not states_percent(occurrence.text):
        return "not-a-scale"
    return _verified(occurrence, doc, target, *span)


def _verified(occurrence: Printed, doc: Document, target: str, start: int, end: int,
              surroundings: bool = True) -> Verified:
    slots, header, row_label, around = None, False, False, None
    if isinstance(src := occurrence.source, CellPointer):
        table = doc.table(src.table)
        c = table.cell(src.row, src.col)
        slots = (c.row, c.col, c.rowspan, c.colspan)
        header = c.header or c.row < table.header_rows
        row_label = c.row >= table.header_rows and c.col + c.colspan <= table.label_columns()
        around = _around(table, c.row, c.col) if surroundings else None
    return Verified(text=occurrence.text, source=occurrence.source, start=start, end=end,
                    found=target[start:end], slots=slots, header=header, row_label=row_label,
                    abstract=_in_abstract(src, doc), context=target, around=around)


def _said(doc: Document) -> list[Passage]:
    """Every paragraph, caption, footnote and table cell that prints a
    letter, in that order. A table's or figure's caption, footnotes and cells
    have the titles of the section the table is in."""
    by_id = {s.id: s for s in doc.sections}

    def titles(section: str | None) -> tuple[str, ...]:
        out: list[str] = []
        while section is not None and (s := by_id.get(section)) is not None:
            out.insert(0, s.title)
            section = s.parent
        return tuple(t for t in out if t)

    out: list[Passage] = []

    def add(source: Pointer, text: str, section: str | None) -> None:
        if any(ch.isalpha() for ch in text):
            whole = _verified(Printed(text=text, source=source), doc, text, 0, len(text), surroundings=False)
            out.append(Passage(**dict(whole), sections=titles(section)))

    for p in doc.paragraphs:
        add(TextPointer(paragraph=p.id), p.text, p.section)
    for t in doc.tables:
        add(CaptionPointer(table=t.id), t.caption, t.section)
        for f in t.footnotes:
            add(FootnotePointer(table=t.id, footnote=f.id), f.text, t.section)
        for c in t.cells:
            add(CellPointer(table=t.id, row=c.row, col=c.col), c.text, t.section)
    for g in doc.figures:
        add(FigureCaptionPointer(figure=g.id), g.caption, None)
    return out


def check_occurrence(occurrence: Printed, document: Document, words: bool = False) -> Verified | Reason:
    """One occurrence checked on its own, as `verify` checks each: the
    verified occurrence, or why it fails. `words`: a quote of words, which
    may differ in capitals. For anything else that points
    into a document the same way (the inventory, #47). Its surroundings
    (`context`, `around`), which only the rules read, are left out."""
    result = _check(occurrence, document, words=words)
    return result.model_copy(update={"context": None, "around": None}) if isinstance(result, Verified) else result


# --- Frequency tables (issue #49) --------------------------------------------------------------

# A label that says the percentage comes first: "% (n)", "percentage (number)".
PERCENT_FIRST = r"(?:%|percent(?:ages?)?\b|per cent\b)\s?[(\[,;/]\s?(?:n|nos?\.?|numbers?|counts?)(?![\w=])"
_PERCENT_FIRST = re.compile(f"(?i){PERCENT_FIRST}")

_NO_MORE = r"(?![.,\u00b7]?\d)"  # the number does not go on
_WHOLE = rf"\d+(?:[,\s]\d{{3}})*{_NO_MORE}"
_COUNT = rf"(?P<count>{_WHOLE})(?:\s*(?:/|of|out of)\s*(?P<of>{_WHOLE}))?"
_NUMBER = rf"(?:\d+(?:[.,\u00b7]\d+)?|[.\u00b7]\d+){_NO_MORE}"
_PERCENTAGE = rf"(?P<percentage>{_NUMBER}(?:\s*%)?)"
_SIGNED = rf"(?P<signed>{_NUMBER}\s*%)"
# In brackets, or beside the count with its own "%": "45/144" or "45, 50" is
# no count with a percentage.
_COUNT_THEN_PERCENTAGE = re.compile(rf"\s*{_COUNT}(?:\s*[(\[]\s*{_PERCENTAGE}\s*[)\]]|(?:\s*[,;/]\s*|\s+){_SIGNED})")
_PERCENTAGE_THEN_COUNT = re.compile(rf"\s*(?:{_PERCENTAGE}\s*[(\[]\s*{_COUNT}\s*[)\]])")
_COUNT_ALONE = re.compile(rf"\s*{_COUNT}")
_PERCENTAGE_ALONE = re.compile(rf"\s*[(\[]?\s*{_PERCENTAGE}")


def _rows(entry: FrequencyTable[Verified], doc: Document, taken: set[CellPointer],
          failures: list[Failure]) -> tuple[list[FrequencyRow[Verified]], list[NoPair]]:
    """The frequency rows a table's cells print, group by group within each
    row, and the cells that print none (the module docstring). `taken`: the
    counts' cells already read for this paper. A row or column that fails
    is added to `failures`."""
    def fail(field: str, source: CellPointer, reason: Reason) -> None:
        failures.append(Failure(item=entry.id, field=field, text="", source=source, reason=reason))

    try:
        table = doc.table(entry.table)
    except KeyError:
        fail("table", CellPointer(table=entry.table, row=0, col=0), "no-such-target")
        return [], []
    if table.kind == "image":
        fail("table", CellPointer(table=entry.table, row=0, col=0), "image-table")
        return [], []

    def at(row: int, col: int) -> CellPointer:
        return CellPointer(table=table.id, row=row, col=col)

    columns_known = True
    groups: list[FrequencyGroup[Verified]] = []
    for k, g in enumerate(entry.groups):
        missing = [f for f in ("count_col", "percentage_col") if getattr(g, f) >= table.n_cols]
        for f in missing:
            fail(f"groups[{k}].{f}", at(0, getattr(g, f)), "no-such-target")
        columns_known &= not missing
        if any(g.count_col == other.count_col for other in groups):
            fail(f"groups[{k}].count_col", at(0, g.count_col), "duplicate")
        else:
            groups.append(g)
    rows: list[tuple[int, int]] = []  # (variable, table row)
    for k, v in enumerate(entry.variables):
        for i, r in enumerate(v.rows):
            if r >= table.n_rows:
                fail(f"variables[{k}].rows[{i}]", at(r, 0), "no-such-target")
            elif any(r == other for _, other in rows):
                fail(f"variables[{k}].rows[{i}]", at(r, 0), "duplicate")
            else:
                rows.append((k, r))
    if not columns_known:
        return [], []

    def cell(row: int, col: int) -> Cell | None:
        try:
            return table.cell(row, col)
        except KeyError:  # a short row
            return None

    # A cell over two rows or two groups is of neither.
    uses = Counter(c for _, r in rows for g in groups
                   for c in {cell(r, g.count_col), cell(r, g.percentage_col)} if c)
    percent_first = {bool(_PERCENT_FIRST.search(normalise(o.text))) for o in entry.label} or {False}
    out: list[FrequencyRow[Verified]] = []
    no_pair: list[NoPair] = []
    for k, r in rows:
        for g in groups:
            a, b = cell(r, g.count_col), cell(r, g.percentage_col)
            count = percentage = None
            if a and b and uses[a] == uses[b] == 1:
                if a is not b:
                    count, percentage = _COUNT_ALONE.match(a.text), _PERCENTAGE_ALONE.match(b.text)
                elif len(percent_first) == 1:  # else which goes first is not known
                    pattern = _PERCENTAGE_THEN_COUNT if True in percent_first else _COUNT_THEN_PERCENTAGE
                    count = percentage = pattern.match(a.text)
            if a is None or b is None or count is None or percentage is None:
                no_pair += [NoPair(item=entry.id, text=c.text if c else "", source=at(r, col))
                            for c, col in dict.fromkeys(((a, g.count_col), (b, g.percentage_col)))]
                continue
            if at(a.row, a.col) in taken:
                fail(f"variables[{k}].rows[{entry.variables[k].rows.index(r)}]", at(a.row, a.col), "duplicate")
                continue
            taken.add(at(a.row, a.col))
            share = "signed" if percentage.groupdict().get("signed") else "percentage"
            out.append(FrequencyRow[Verified](
                id=f"{entry.id}[{a.row},{a.col}]", of=f"{entry.id}.variables[{k}]",
                **_labels(entry.variables[k], table, r, doc), qualifiers=g.qualifiers, n=g.n,
                count=[_part(a, count, "count", table, doc)], percentage=[_part(b, percentage, share, table, doc)],
                denominator=[_part(a, count, "of", table, doc)] if count["of"] else [],
                percentage_scale=[s for s in entry.label if _near(s, a, b, table, entry.variables[k])]))
    return out, no_pair


def _part(c: Cell, m: re.Match[str], name: str, table: Table, doc: Document) -> Verified:
    source = CellPointer(table=table.id, row=c.row, col=c.col)
    return _verified(Printed(text=m[name], source=source), doc, c.text, *m.span(name))


def _labels(variable: FrequencyVariable[Verified], table: Table, row: int, doc: Document) -> dict[str, list[Verified]]:
    """A row's variable and category: its label cells, those that print the
    variable's name aside. A yes/no variable's row has no other."""
    names = {(o.source.table, *o.slots[:2]) for o in variable.name if isinstance(o.source, CellPointer) and o.slots}
    category = []
    for c in table.row(row):
        if c.text and c.col + c.colspan <= table.label_columns() and (table.id, c.row, c.col) not in names:
            source = CellPointer(table=table.id, row=c.row, col=c.col)
            category.append(_verified(Printed(text=c.text, source=source), doc, c.text, 0, len(c.text)))
    return {"variable": variable.name, "category": category}


def _near(s: Verified, count: Cell, percentage: Cell, table: Table, variable: FrequencyVariable[Verified]) -> bool:
    """Whether a place stating "n (%)" is over or beside a row's cells: the
    table's caption or footnote, a header of their columns, a cell of their
    row, or the variable's own name. The others are of other rows."""
    if s.source.kind in ("caption", "footnote"):
        return s.source.table == table.id
    if not isinstance(s.source, CellPointer) or s.source.table != table.id or s.slots is None:
        return False
    row, col, rowspan, colspan = s.slots
    return (row <= count.row < row + rowspan or any(o.source == s.source for o in variable.name)
            or s.header and any(col < c.col + c.colspan and c.col < col + colspan for c in (count, percentage)))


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
    lost: list[str] = []  # items that lost a qualifier

    def check(c: Item | FrequencyTable, name: str, occurrences: list[Printed]) -> list[Verified]:
        kept: list[Verified] = []
        seen: set[tuple[Pointer, str]] = set()
        for o in occurrences:
            result: Verified | Reason = (
                "duplicate" if place(o) in seen else _check(o, document, scale=name in SCALE_FIELDS, words=name in WORD_FIELDS))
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
        kept["qualifiers"] = qualifiers(c, "", c.qualifiers)
        return kept

    def qualifiers(c: Item | FrequencyTable, of: str, given: list[Qualifier[Printed]]) -> list[Qualifier[Verified]]:
        # A qualifier none of whose occurrences passes is dropped from the
        # list, and the item named, so a mapper can tell it is incomplete.
        kept = []
        for k, q in enumerate(given):
            if v := check(c, f"{of}qualifiers[{k}]", q.value):
                kept.append(Qualifier[Verified](kind=q.kind, value=v))
            elif c.id not in lost:
                lost.append(c.id)
        return kept

    def checked_table(t: FrequencyTable[Printed]) -> FrequencyTable[Verified]:
        return FrequencyTable[Verified](
            id=t.id, table=t.table, label=check(t, "label", t.label),
            groups=[FrequencyGroup[Verified](
                qualifiers=qualifiers(t, f"groups[{k}].", g.qualifiers), n=check(t, f"groups[{k}].n", g.n),
                count_col=g.count_col, percentage_col=g.percentage_col) for k, g in enumerate(t.groups)],
            variables=[FrequencyVariable[Verified](name=check(t, f"variables[{k}].name", v.name), rows=v.rows)
                       for k, v in enumerate(t.variables)])

    comparisons = [Comparison[Verified].model_validate(checked(c)) for c in record.comparisons]
    summaries = [Summary[Verified].model_validate(checked(s)) for s in record.summaries]
    tests = [HypothesisTest[Verified].model_validate(checked(h)) for h in record.tests]
    regressions = [RegressionRow[Verified].model_validate(checked(b)) for b in record.regressions]
    tables: list[FrequencyTable[Verified]] = []
    frequencies: list[FrequencyRow[Verified]] = []
    no_pair: list[NoPair] = []
    taken: set[CellPointer] = set()
    for t in record.frequency_tables:
        tables.append(checked_table(t))
        read, unread = _rows(tables[-1], document, taken, failures)
        frequencies += read
        no_pair += unread
    return VerifiedRecord(document=record.document, comparisons=comparisons, summaries=summaries, tests=tests,
                          regressions=regressions, frequency_tables=tables, frequencies=frequencies, no_pair=no_pair,
                          failures=failures, lost_qualifiers=lost, said=_said(document))
