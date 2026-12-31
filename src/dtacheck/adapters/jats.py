"""JATS XML to a normalised document (ADR 0006; issue #42).

The normalised document is what extraction reads and what provenance
points into, so every piece of it has a stable address:

- **sections** by id, with the offsets of the text they cover (their
  paragraphs and their subsections');
- **paragraphs** by id (the `<p>`'s own id, else `<section id>.p<k>`), with
  their character offsets into `Document.text` (paragraphs joined by a
  blank line); a span is (paragraph id, start, end) within the paragraph;
- **table cells** by (table id, row, column), counted from 0 over the
  whole table, header rows included, after `rowspan` / `colspan` are laid
  out on a grid. A spanning cell is listed once, at its top-left slot, and
  `Table.cell` finds it from any slot it covers. Column headers (several
  header rows, spans) and the row label (column 0) are looked up per slot,
  and `Table.label_columns` says how many leading columns hold labels;
  table footnotes are kept and linked from the cells that cite them.

A table printed only as an image (`<graphic>` in `<table-wrap>`, no
`<table>`) is recorded with `kind = "image"` and its file, not dropped.
Figures and supplementary material are listed, never read. v1 reads the
abstract and the body (#56); the abstract is a section of its own, `part =
"abstract"`.

Text is kept as printed apart from whitespace, which is collapsed; no
other normalisation happens here (provenance does its own, ADR 0008).
This module reads XML only: no network, no LLM.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field, replace
from pathlib import PurePosixPath
from typing import Iterator, Literal

__all__ = ["Cell", "Document", "Figure", "Footnote", "Paragraph", "Section", "Supplement", "Table", "XLINK_HREF", "parse_jats"]

XLINK_HREF = "{http://www.w3.org/1999/xlink}href"
# Elements whose text is not running text of the section they sit in.
_FLOATS = {"table-wrap", "fig", "supplementary-material", "table-wrap-group", "fig-group", "boxed-text"}
_PARAGRAPH_JOIN = "\n\n"
# Elements that start a new block of text: a space separates them from what is around.
_BLOCKS = {"p", "title", "label", "caption", "list-item", "fn", "sec", "td", "th", "tr", "disp-quote"}


@dataclass(frozen=True)
class Section:
    id: str
    title: str
    parent: str | None  # enclosing section's id
    part: Literal["abstract", "body"]
    start: int | None = None  # offsets into Document.text of its paragraphs and its
    end: int | None = None  # subsections'; None when it has no text


@dataclass(frozen=True)
class Paragraph:
    id: str
    section: str  # section id
    text: str
    start: int  # offsets into Document.text
    end: int


@dataclass(frozen=True)
class Cell:
    row: int  # top-left slot
    col: int
    text: str
    rowspan: int = 1
    colspan: int = 1
    header: bool = False  # in <thead> or a <th>
    footnotes: tuple[str, ...] = ()  # ids of the table footnotes it cites


@dataclass(frozen=True)
class Footnote:
    id: str  # its own id, else <table id>.fn<k>
    label: str | None
    text: str


@dataclass(frozen=True)
class Table:
    id: str
    label: str | None
    caption: str
    section: str | None  # where it sits, if in a section
    kind: Literal["xml", "image"]  # image: printed only as a picture, not read
    image: str | None  # the graphic's file, if any
    cells: tuple[Cell, ...] = ()
    n_rows: int = 0
    n_cols: int = 0
    header_rows: int = 0  # the first rows that are headers
    footnotes: tuple[Footnote, ...] = ()
    _grid: tuple[tuple[int, ...], ...] = field(default=(), repr=False)  # slot -> index into cells, -1 if empty

    def cell(self, row: int, col: int) -> Cell:
        """The cell covering slot (row, col)."""
        if not (0 <= row < self.n_rows and 0 <= col < self.n_cols) or self._grid[row][col] < 0:
            raise KeyError(f"{self.id} has no cell at row {row}, column {col}")
        return self.cells[self._grid[row][col]]

    def _check_row(self, row: int) -> None:
        if not 0 <= row < self.n_rows:
            raise KeyError(f"{self.id} has no row {row}")

    def row(self, row: int) -> list[Cell]:
        """The cells covering a row, left to right, each once."""
        self._check_row(row)
        seen: list[Cell] = []
        for col in range(self.n_cols):
            if self._grid[row][col] >= 0 and (c := self.cells[self._grid[row][col]]) not in seen:
                seen.append(c)
        return seen

    def column_headers(self, col: int) -> tuple[str, ...]:
        """The header texts above a column, top to bottom; a header spanning
        several header rows counts once."""
        found: list[str] = []
        last: Cell | None = None
        for row in range(self.header_rows):
            if self._grid[row][col] < 0:
                continue
            c = self.cells[self._grid[row][col]]
            if c is not last and c.text:
                found.append(c.text)
            last = c
        return tuple(found)

    def label_columns(self) -> int:
        """How many leading columns hold row labels (stubs): column 0, and
        each next column none of whose body cells prints a digit ("Site |
        Measure | Test V" has two). At least 1 in a table with columns."""
        k = 0
        for col in range(self.n_cols):
            body = {self._grid[r][col] for r in range(self.header_rows, self.n_rows) if self._grid[r][col] >= 0}
            if col and any(ch.isdigit() for i in body for ch in self.cells[i].text):
                break
            k = col + 1
        return k

    def row_label(self, row: int) -> str:
        """The text in column 0 covering this row, the usual row label."""
        self._check_row(row)
        return self.cell(row, 0).text if self.n_cols and self._grid[row][0] >= 0 else ""

    def footnote(self, id: str) -> Footnote:
        for f in self.footnotes:
            if f.id == id:
                return f
        raise KeyError(f"{self.id} has no footnote {id!r}")


@dataclass(frozen=True)
class Figure:
    id: str
    label: str | None
    caption: str
    image: str | None


@dataclass(frozen=True)
class Supplement:
    id: str
    label: str | None
    caption: str
    href: str | None
    file_type: str | None  # the file's extension, else the MIME subtype


@dataclass(frozen=True)
class Document:
    id: str  # the PMCID if the article gives one, else the source name
    source: str
    title: str
    sections: tuple[Section, ...]
    paragraphs: tuple[Paragraph, ...]
    tables: tuple[Table, ...]
    figures: tuple[Figure, ...]
    supplements: tuple[Supplement, ...]
    text: str  # every paragraph, in order, joined by a blank line

    def paragraph(self, id: str) -> Paragraph:
        for p in self.paragraphs:
            if p.id == id:
                return p
        raise KeyError(f"no paragraph {id!r}")

    def table(self, id: str) -> Table:
        for t in self.tables:
            if t.id == id:
                return t
        raise KeyError(f"no table {id!r}")

    def span(self, paragraph: str, start: int, end: int) -> str:
        return self.paragraph(paragraph).text[start:end]


# --- Text ------------------------------------------------------------------------------------

def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _text(el: ET.Element, skip: set[str] = _FLOATS, drop_table_fn: bool = False) -> str:
    """An element's text with the given descendants left out (their tails kept)."""
    parts: list[str] = []

    def walk(e: ET.Element) -> None:
        if e.text:
            parts.append(e.text)
        for child in e:
            dropped = child.tag in skip or (
                drop_table_fn and child.tag == "xref" and child.get("ref-type") == "table-fn"
            )
            if not dropped:
                if child.tag in _BLOCKS:
                    parts.append(" ")
                walk(child)
                if child.tag in _BLOCKS:
                    parts.append(" ")
            if child.tail:
                parts.append(child.tail)

    walk(el)
    return _clean("".join(parts))


def _caption(el: ET.Element) -> str:
    cap = el.find("caption")
    return "" if cap is None else _text(cap, skip=set())


def _label(el: ET.Element) -> str | None:
    lab = el.find("label")
    return None if lab is None else _text(lab, skip=set()) or None


# --- Tables ----------------------------------------------------------------------------------

def _span(el: ET.Element, name: str) -> int:
    try:
        return max(1, int(el.get(name, "1")))
    except ValueError:
        return 1


def _rows(table: ET.Element) -> Iterator[tuple[ET.Element, bool]]:
    """Each <tr> in order, and whether it is in <thead>."""
    for child in table:
        if child.tag == "tr":
            yield child, False
        elif child.tag in ("thead", "tbody", "tfoot"):
            for tr in child.iter("tr"):
                yield tr, child.tag == "thead"


def _table(wrap: ET.Element, id: str, section: str | None) -> Table:
    graphic = wrap.find(".//graphic")
    image = None if graphic is None else graphic.get(XLINK_HREF)
    footnotes = []
    foot = wrap.find("table-wrap-foot")
    if foot is not None:
        for k, fn in enumerate(foot.iter("fn"), start=1):
            label = _label(fn)
            body = _clean(" ".join(_text(p, skip=set()) for p in fn.findall("p"))) or _text(fn, skip={"label"})
            footnotes.append(Footnote(fn.get("id") or f"{id}.fn{k}", label, body))
    base = dict(id=id, label=_label(wrap), caption=_caption(wrap), section=section, image=image,
                footnotes=tuple(footnotes))
    xml_table = wrap.find(".//table")
    if xml_table is None:
        return Table(kind="image", **base)  # type: ignore[arg-type]

    cells: list[Cell] = []
    occupied: dict[tuple[int, int], int] = {}
    header_rows, n_rows = 0, 0
    for r, (tr, in_head) in enumerate(_rows(xml_table)):
        n_rows = r + 1
        col = 0
        row_is_header = in_head
        for td in tr:
            if td.tag not in ("td", "th"):
                continue
            while (r, col) in occupied:
                col += 1
            rowspan, colspan = _span(td, "rowspan"), _span(td, "colspan")
            refs = tuple(x.get("rid", "") for x in td.iter("xref") if x.get("ref-type") == "table-fn")
            cell = Cell(r, col, _text(td, drop_table_fn=True), rowspan, colspan,
                        header=in_head or td.tag == "th", footnotes=refs)
            for dr in range(rowspan):
                for dc in range(colspan):
                    occupied[(r + dr, col + dc)] = len(cells)
            cells.append(cell)
            col += colspan
        if not in_head and tr.find("td") is None and tr.find("th") is not None and r == header_rows:
            row_is_header = True  # a header row of <th>s without <thead>
        if row_is_header and r == header_rows:
            header_rows += 1
    n_rows = max([n_rows] + [r + 1 for r, _ in occupied])
    n_cols = max([0] + [c + 1 for _, c in occupied])
    grid = tuple(tuple(occupied.get((r, c), -1) for c in range(n_cols)) for r in range(n_rows))
    return Table(kind="xml", cells=tuple(cells), n_rows=n_rows, n_cols=n_cols, header_rows=header_rows,
                 _grid=grid, **base)  # type: ignore[arg-type]


# --- Document --------------------------------------------------------------------------------

class _Builder:
    def __init__(self) -> None:
        self.sections: list[Section] = []
        self.paragraphs: list[Paragraph] = []
        self.tables: list[Table] = []
        self.figures: list[Figure] = []
        self.supplements: list[Supplement] = []
        self.offset = 0
        self.counts: dict[str, int] = {}

    def _next(self, key: str) -> int:
        self.counts[key] = self.counts.get(key, 0) + 1
        return self.counts[key]

    def paragraph(self, p: ET.Element, section: str) -> None:
        text = _text(p)
        if not text:
            return
        pid = p.get("id") or f"{section}.p{self._next('p:' + section)}"
        if self.paragraphs:
            self.offset += len(_PARAGRAPH_JOIN)
        self.paragraphs.append(Paragraph(pid, section, text, self.offset, self.offset + len(text)))
        self.offset += len(text)

    def floats(self, el: ET.Element, section: str | None) -> None:
        """Tables, figures and supplements anywhere inside `el` (not inside another float)."""
        if el.tag == "table-wrap":
            self.tables.append(_table(el, el.get("id") or f"table-{self._next('table')}", section))
            return
        if el.tag == "fig":
            graphic = el.find(".//graphic")
            self.figures.append(Figure(
                el.get("id") or f"figure-{self._next('fig')}", _label(el), _caption(el),
                None if graphic is None else graphic.get(XLINK_HREF),
            ))
            return
        if el.tag == "supplementary-material":
            media = el.find(".//media")
            href = (media if media is not None else el).get(XLINK_HREF)
            ext = PurePosixPath(href).suffix.lstrip(".").lower() if href else ""
            subtype = media.get("mime-subtype") if media is not None else None
            self.supplements.append(Supplement(
                el.get("id") or f"supplement-{self._next('supp')}", _label(el), _caption(el), href,
                ext or subtype,
            ))
            return
        for child in el:
            self.floats(child, section)

    def section(self, sec: ET.Element, id: str, parent: str | None, part: Literal["abstract", "body"],
                title: str | None = None) -> None:
        if title is None:
            t = sec.find("title")
            title = "" if t is None else _text(t, skip=set())
        self.sections.append(Section(id, title, parent, part))
        k = 0
        for child in sec:
            if child.tag == "sec":
                k += 1
                self.section(child, child.get("id") or f"{id}.{k}", id, part)
            elif child.tag in ("title", "label"):
                continue
            else:
                self.running(child, id)

    def running(self, el: ET.Element, section: str) -> None:
        """Running text: a <p> is a paragraph (without the floats inside it,
        which are taken apart); lists, quotes and the like are walked for theirs."""
        if el.tag in _FLOATS:
            self.floats(el, section)
            return
        if el.tag == "p":
            self.paragraph(el, section)
            self.floats(el, section)
            return
        for child in el:
            self.running(child, section)


def _with_offsets(sections: list[Section], paragraphs: list[Paragraph]) -> tuple[Section, ...]:
    """Each section with the span of document text its paragraphs and its
    subsections' paragraphs cover."""
    parent = {s.id: s.parent for s in sections}
    spans: dict[str, tuple[int, int]] = {}
    for p in paragraphs:
        sid: str | None = p.section
        while sid is not None:
            lo, hi = spans.get(sid, (p.start, p.end))
            spans[sid] = (min(lo, p.start), max(hi, p.end))
            sid = parent.get(sid)
    return tuple(replace(s, start=spans[s.id][0], end=spans[s.id][1]) if s.id in spans else s for s in sections)


def parse_jats(xml: bytes, source: str = "") -> Document:
    """The normalised document of a JATS article. `source` names it (a file
    name) when the article gives no PMCID."""
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as e:
        raise ValueError(f"{source or 'the input'} is not well-formed XML: {e}") from e
    meta = root.find("front/article-meta")
    pmcid = None if meta is None else meta.find("article-id[@pub-id-type='pmcid']")
    title_el = None if meta is None else meta.find("title-group/article-title")
    b = _Builder()
    abstract = None if meta is None else meta.find("abstract")
    if abstract is not None:
        b.section(abstract, "abstract", None, "abstract", title="Abstract")
    body = root.find("body")
    if body is not None:
        b.section(body, "body", None, "body", title="")
        b.sections = [s for s in b.sections if s.id != "body" or any(p.section == "body" for p in b.paragraphs)]
        b.sections = [Section(s.id, s.title, None if s.parent == "body" else s.parent, s.part)
                      for s in b.sections]
    for part in ("floats-group", "back"):
        el = root.find(part)
        if el is not None:
            b.floats(el, None)
    sections = _with_offsets(b.sections, b.paragraphs)
    pmcid_text = None if pmcid is None or not pmcid.text else pmcid.text.strip()
    return Document(
        id=pmcid_text or source, source=source,
        title="" if title_el is None else _text(title_el, skip=set()),
        sections=sections, paragraphs=tuple(b.paragraphs), tables=tuple(b.tables),
        figures=tuple(b.figures), supplements=tuple(b.supplements),
        text=_PARAGRAPH_JOIN.join(p.text for p in b.paragraphs),
    )
