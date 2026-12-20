"""How extraction shows a normalised document to the model (issue #45).

The model points into the document by paragraph id, table cell (table,
row, column; from 0, header rows included), table footnote id, table
caption and figure caption (docs/paper-record.md), so the rendering must
show exactly those addresses. Only the JATS body is shown: a pointer into
the abstract fails the provenance check (`not-body`), so the model is not
offered one. The fixture is invented (ADR 0010):
tests/fixtures/jats/render.xml. The expected text is written by hand from
that file.
"""

from pathlib import Path

from dtacheck.adapters.jats import parse_jats
from dtacheck.extract import render

FIXTURE = Path(__file__).parent / "fixtures" / "jats" / "render.xml"

EXPECTED = """\
TITLE: An invented study of test Z

PARAGRAPH m1 (section: Methods):
Test Z was read by two readers against culture.

PARAGRAPH r1 (section: Results):
Table 1 gives the counts; Figure 1 the ROC curve.

TABLE t1 (Table 1)
CAPTION: Counts for test Z by reader.
row 0 (header): [col 0] Reader | [cols 1-2] Culture
row 1 (header): [col 0] Reader | [col 1] Positive | [col 2] Negative
row 2: [col 0] A | [col 1, footnote t1fa] 18 | [col 2] 3
row 3: [col 0] B | [col 1] 17 | [col 2]
FOOTNOTE t1fa (a): Two samples were not cultured.

TABLE t2 (Table 2): printed only as an image, no cells
CAPTION: Counts for test Z by site.

FIGURE f1 (Figure 1)
CAPTION: ROC curve of test Z.
"""


def test_render_shows_every_pointer_target_of_the_body():
    doc = parse_jats(FIXTURE.read_bytes(), source=FIXTURE.name)
    assert render(doc) == EXPECTED


def test_render_leaves_the_abstract_out():
    doc = parse_jats(FIXTURE.read_bytes(), source=FIXTURE.name)
    assert "a1" not in render(doc)
    assert "90%" not in render(doc)
