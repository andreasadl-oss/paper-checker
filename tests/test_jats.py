"""Tests for the JATS adapter (issue #42): JATS XML to a normalised document.

Fixtures are hand-written, invented articles (tests/fixtures/jats/README.md;
ADR 0010). Rows and columns count from 0 over the whole table, header rows
included, after spans are laid out on a grid.
"""

from pathlib import Path

import pytest

from dtacheck.adapters.jats import parse_jats

FIXTURES = Path(__file__).parent / "fixtures" / "jats"


def doc(name):
    return parse_jats((FIXTURES / name).read_bytes(), source=name)


# --- Sections and paragraphs ----------------------------------------------------------
def test_sections_have_stable_ids_titles_and_nesting():
    d = doc("simple_table.xml")
    assert d.id == "PMC0000001"
    assert d.title == "An invented accuracy study of test X"
    assert [(s.id, s.title, s.parent) for s in d.sections] == [
        ("abstract", "Abstract", None),
        ("s1", "Methods", None),
        ("s2", "Results", None),
        ("s2.1", "Accuracy", "s2"),
    ]
    assert [s.part for s in d.sections] == ["abstract", "body", "body", "body"]


# Whitespace is collapsed; an xref's text stays (it is text); a paragraph's
# own id is kept, others are numbered within their section.
def test_paragraphs_with_ids_and_offsets():
    d = doc("simple_table.xml")
    assert [p.id for p in d.paragraphs] == ["abstract.p1", "p1", "s2.p1", "s2.1.p1"]
    p1 = d.paragraph("p1")
    assert p1.section == "s1"
    assert p1.text == (
        "We enrolled 90 patients; 50 had the target condition by the reference standard [1]."
    )
    # Offsets point into the whole document text, paragraphs joined by a blank line.
    for p in d.paragraphs:
        assert d.text[p.start:p.end] == p.text
    assert d.text.startswith("Test X had a sensitivity of 86.0%")
    assert d.paragraphs[1].start == d.paragraphs[0].end + 2


# A section's offsets cover its paragraphs and its subsections': s2 runs from
# its own paragraph to the end of s2.1's.
def test_sections_have_offsets():
    d = doc("simple_table.xml")
    by_id = {s.id: s for s in d.sections}
    s2, s21 = by_id["s2"], by_id["s2.1"]
    assert (s2.start, s2.end) == (d.paragraph("s2.p1").start, d.paragraph("s2.1.p1").end)
    assert (s21.start, s21.end) == (d.paragraph("s2.1.p1").start, d.paragraph("s2.1.p1").end)
    assert d.text[by_id["s1"].start:by_id["s1"].end] == d.paragraph("p1").text
    # A section with no text of its own or below has no offsets.
    section_only_tables = doc("merged_headers.xml").sections[0]
    assert (section_only_tables.start, section_only_tables.end) == (None, None)


# A span inside a paragraph is addressed by paragraph id and offsets.
def test_span_lookup():
    d = doc("simple_table.xml")
    p = d.paragraph("s2.1.p1")
    start = p.text.index("86.0%")
    assert d.span("s2.1.p1", start, start + 5) == "86.0%"
    with pytest.raises(KeyError):
        d.paragraph("nope")


# A table's caption is the table's, not a paragraph of the section.
def test_table_text_is_not_a_paragraph():
    d = doc("simple_table.xml")
    assert all("Test X against" not in p.text for p in d.paragraphs)


# --- A simple table ----------------------------------------------------------------------
def test_simple_table_cells_and_headers():
    [t] = doc("simple_table.xml").tables
    assert (t.id, t.label, t.caption) == ("t1", "Table 1", "Test X against the reference standard.")
    assert t.section == "s2"
    assert t.kind == "xml" and t.image is None
    assert (t.n_rows, t.n_cols, t.header_rows) == (3, 3, 1)
    assert t.cell(1, 1).text == "43"
    assert t.cell(2, 2).text == "36"
    assert t.cell(0, 1).header and not t.cell(1, 1).header
    assert t.column_headers(1) == ("Reference positive",)
    assert t.row_label(2) == "Negative"
    assert [c.text for c in t.row(1)] == ["Positive", "43", "4"]
    # A slot outside the table is a KeyError, however it is asked for.
    for ask in (lambda: t.cell(3, 0), lambda: t.row(3), lambda: t.row_label(-1)):
        with pytest.raises(KeyError):
            ask()


# --- Merged headers and spans ------------------------------------------------------------
# Header row 0: Reader (2 rows), Cutoff (2 rows), Sensitivity (2 cols), Specificity (2 cols).
# Header row 1: %, 95% CI, %, 95% CI under them. Body: reader A spans both rows.
def test_merged_headers_and_spans():
    [t] = doc("merged_headers.xml").tables
    assert (t.n_rows, t.n_cols, t.header_rows) == (4, 6, 2)
    assert t.column_headers(0) == ("Reader",)
    assert t.column_headers(3) == ("Sensitivity", "95% CI")
    assert t.column_headers(4) == ("Specificity", "%")
    sens = t.cell(0, 2)
    assert (sens.row, sens.col, sens.rowspan, sens.colspan) == (0, 2, 1, 2)
    assert t.cell(0, 3) is sens  # covered by the span
    reader = t.cell(3, 0)
    assert (reader.text, reader.row, reader.rowspan) == ("A", 2, 2)
    assert t.row_label(3) == "A"
    assert t.cell(3, 1).text == "\u22653"
    assert t.cell(3, 3).text == "57.5\u201383.8"
    # Each cell is listed once, at its top-left slot.
    assert len(t.cells) == 4 + 4 + 6 + 5


# --- A footnote with a denominator ---------------------------------------------------------
# The footnote marker is not part of the cell's text ("81.3%", not "81.3%a"),
# but the link to the footnote is kept.
def test_footnote_linked_from_cell():
    [t] = doc("table_footnote.xml").tables
    cell = t.cell(1, 1)
    assert cell.text == "81.3%"
    assert cell.footnotes == ("tf1",)
    assert [(f.id, f.label, f.text) for f in t.footnotes] == [
        ("tf1", "a", "Of the 48 patients with a valid index test result."),
        ("t3.fn2", None, "CI, confidence interval."),
    ]
    assert t.footnote("tf1").text.startswith("Of the 48")


# --- A table printed as an image -------------------------------------------------------------
def test_table_as_image_is_recorded():
    [t] = doc("table_image.xml").tables
    assert t.kind == "image"
    assert t.image == "inv-t4"
    assert t.cells == () and t.n_rows == 0
    assert t.label == "Table 4"


# --- Figures and supplements: listed, not read --------------------------------------------------
def test_figure_listed():
    d = doc("figure.xml")
    [f] = d.figures
    assert (f.id, f.label, f.image) == ("f1", "Figure 1", "inv-f1")
    assert f.caption == "ROC curve of test X. Area under the curve 0.91 (invented)."
    assert all("Area under" not in p.text for p in d.paragraphs)


def test_supplements_listed():
    d = doc("supplement.xml")
    assert [(s.id, s.label, s.href, s.file_type) for s in d.supplements] == [
        ("sup1", "Additional file 1", "inv-s1.xlsx", "xlsx"),
        ("sup2", "Additional file 2", "inv-s2.pdf", "pdf"),
    ]
    assert d.supplements[0].caption == "Per-patient results (invented)."
    assert d.id == "supplement.xml"  # no article-id: the source name


# --- Stability ---------------------------------------------------------------------------------
# Parsing twice gives equal documents, so addresses are stable.
@pytest.mark.parametrize("name", sorted(p.name for p in FIXTURES.glob("*.xml")))
def test_parsing_is_deterministic(name):
    assert doc(name) == doc(name)


def test_not_xml_is_an_error():
    with pytest.raises(ValueError, match="not well-formed"):
        parse_jats(b"<article><body>", source="broken.xml")
