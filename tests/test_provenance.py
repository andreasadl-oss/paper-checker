"""Tests for the provenance check (issue #43; docs/paper-record.md).

A printed value in a paper record is kept only if, after the same
normalisation on both sides, it occurs as a token in exactly the cell, the
paragraph or the table footnote it points to. Otherwise it is dropped as an
extraction failure, never repaired. Fixtures are invented (ADR 0010):
tests/fixtures/jats/provenance.xml. Expected spans are counted by hand
from that file.
"""

from pathlib import Path

import pytest

from dtacheck.adapters.jats import parse_jats
from dtacheck.schema.provenance import normalise, verify
from dtacheck.schema.record import PaperRecord

FIXTURES = Path(__file__).parent / "fixtures" / "jats"


# --- normalise ------------------------------------------------------------------------
@pytest.mark.parametrize("printed, normalised", [
    ("87%", "87%"),
    ("87 %", "87%"),                  # whitespace right before "%" is removed
    ("87\u00a0%", "87%"),             # no-break space
    ("87\u2009%", "87%"),             # thin space
    ("87\u202f%", "87%"),             # narrow no-break space
    ("95 % CI", "95% CI"),            # only the space before "%" goes
    ("  82 \n\t 90  ", "82 90"),       # runs collapse, ends are stripped
    ("\u22120.5", "-0.5"),            # minus sign
    ("\u20120.5", "-0.5"),            # figure dash
    ("\ufe630.5", "-0.5"),            # small hyphen-minus
    ("\uff0d0.5", "-0.5"),            # fullwidth hyphen-minus
    ("\u20130.5", "-0.5"),            # en dash used as a minus sign
    ("82\u201390", "82-90"),          # en dash in a range: the same "-"
    ("0\u00b787", "0.87"),            # middle dot as decimal mark (Lancet style)
    ("0,87", "0.87"),                 # decimal comma
    ("1,234", "1.234"),               # a thousands comma reads the same way, on both sides
    ("45/50, 90%", "45/50, 90%"),     # a comma not between digits stays
    ("0.87", "0.87"),
])
def test_normalise(printed, normalised):
    assert normalise(printed) == normalised


# --- verify ---------------------------------------------------------------------------
# provenance.xml, table t1, rows and columns from 0 with the header row:
#   row 0  Measure          | Estimate    | 95% CI
#   row 1  Sensitivity      | 0.87 [a]    | 0.80 to 0.92
#   row 2  Specificity      | 87% (80–92) | 82–90          (en dashes)
#   row 3  Mean change      | -0.5        | -1.2 to 0.2    (ASCII hyphen-minus)
#   row 4  Score            | 187         | 87.5
#   row 5  Mean difference  | –0.5        | 0.2–0.5        (en dashes)
# footnote t1fa: "Sensitivity at a cutoff of 3 was 0,87."
# paragraph r1 (body): "Of 187 patients, 87 had the condition; sensitivity was 0·87 (95% CI 82–90)."
# paragraph a1 and table ta are in the abstract.
DOC = parse_jats((FIXTURES / "provenance.xml").read_bytes(), source="provenance.xml")


def cell(row, col, table="t1"):
    return {"kind": "cell", "table": table, "row": row, "col": col}


def text(paragraph):
    return {"kind": "text", "paragraph": paragraph}


def footnote(id, table="t1"):
    return {"kind": "footnote", "table": table, "footnote": id}


def check_one(printed, source, field="sensitivity"):
    """Verify a record of one comparison with one value: (kept value or None, failure or None)."""
    record = PaperRecord.model_validate({
        "document": "PMC0000043",
        "comparisons": [{"id": "c1", field: {"text": printed, "source": source}}],
    })
    verified = verify(record, DOC)
    kept = getattr(verified.comparisons[0], field)
    assert (kept is None) != (not verified.failures)  # dropped exactly when it failed
    return kept, (verified.failures[0] if verified.failures else None)


def kept_span(printed, source):
    kept, failure = check_one(printed, source)
    assert failure is None, failure
    assert kept.text == printed  # kept as the extractor gave it, never rewritten
    return kept.start, kept.end, kept.found


def failure_reason(printed, source):
    kept, failure = check_one(printed, source)
    assert kept is None
    assert failure.text == printed
    return failure.reason


def test_match_in_a_cell():
    assert kept_span("0.87", cell(1, 1)) == (0, 4, "0.87")


@pytest.mark.parametrize("printed, source, span", [
    ("\u22120.5", cell(3, 1), (0, 4, "-0.5")),    # minus sign vs the cell's hyphen-minus
    ("0\u00b787", cell(1, 1), (0, 4, "0.87")),    # middle dot vs the cell's point
    ("0.87", footnote("t1fa"), (33, 37, "0,87")),  # point vs the footnote's decimal comma
])
def test_normalised_match(printed, source, span):
    assert kept_span(printed, source) == span


def test_right_string_wrong_cell_is_absent():
    assert failure_reason("0.87", cell(2, 1)) == "absent"


def test_string_nowhere_is_absent():
    assert failure_reason("99%", cell(1, 1)) == "absent"


@pytest.mark.parametrize("source", [
    cell(9, 1),                      # row out of range
    cell(1, 7),                      # column out of range
    cell(0, 0, table="t9"),          # no such table
    text("r9"),                      # no such paragraph
    footnote("t1fz"),                # no such footnote
])
def test_no_such_target(source):
    assert failure_reason("0.87", source) == "no-such-target"


# Spans are counted by hand in r1 (0-based, end exclusive). The first "87"
# is inside "187" (offsets 4-6) and is not a token, so the span is the
# second, at 17-19.
@pytest.mark.parametrize("printed, span", [
    ("87", (17, 19, "87")),
    ("0.87", (55, 59, "0\u00b787")),
    ("82", (68, 70, "82")),
    ("90", (71, 73, "90")),
    ("82-90", (68, 73, "82\u201390")),
])
def test_text_pointer_resolves_the_span(printed, span):
    assert kept_span(printed, text("r1")) == span
    start, end, found = span
    assert DOC.span("r1", start, end) == found


@pytest.mark.parametrize("source", [text("a1"), cell(0, 1, table="ta")])
def test_abstract_is_not_body(source):
    assert failure_reason("87%", source) == "not-body"


@pytest.mark.parametrize("printed, source, span", [
    ("87", cell(2, 1), (0, 2, "87")),        # "87% (80–92)": followed by "%"
    ("87", cell(4, 1), None),                # "187": preceded by a digit
    ("87", cell(4, 2), None),                # "87.5": followed by a decimal mark and a digit
    ("87", cell(1, 1), None),                # "0.87": preceded by a decimal mark
    (".87", cell(1, 1), None),               # "0.87": ".87" is not what is printed
    ("92", cell(2, 1), (8, 10, "92")),       # "87% (80–92)": a range's upper end
])
def test_token_boundary(printed, source, span):
    if span is None:
        assert failure_reason(printed, source) == "absent"
    else:
        assert kept_span(printed, source) == span


# The en dash is read as "-" (docs/paper-record.md, "en dash"). A minus
# sign is never dropped or invented: "-" counts as a minus sign unless a
# digit is right before it (then it joins a range).
@pytest.mark.parametrize("printed, source, span", [
    ("\u20130.5", cell(5, 1), (0, 4, "\u20130.5")),  # en dash as minus, printed as such
    ("\u22120.5", cell(5, 1), (0, 4, "\u20130.5")),  # extracted with a minus sign
    ("0.5", cell(5, 1), None),                       # the minus sign dropped
    ("0.5", cell(5, 2), (4, 7, "0.5")),              # "0.2–0.5": a range's upper end
    ("-0.5", cell(5, 2), None),                      # not a negative value in a range
    ("82", cell(2, 2), (0, 2, "82")),                # "82–90"
    ("90", cell(2, 2), (3, 5, "90")),
    ("-90", cell(2, 2), None),
    ("1.2", cell(3, 2), None),                       # "-1.2 to 0.2": the minus sign dropped
])
def test_en_dash_minus_and_range(printed, source, span):
    if span is None:
        assert failure_reason(printed, source) == "absent"
    else:
        assert kept_span(printed, source) == span


# Two comparisons, eight values: three kept, five dropped (two absent,
# two no-such-target, one not-body), counted per paper and listed per
# comparison and field. A failed qualifier is dropped from its comparison.
def test_failures_are_recorded_and_counted_per_paper():
    v = lambda printed, source: {"text": printed, "source": source}
    record = PaperRecord.model_validate({
        "document": "PMC0000043",
        "comparisons": [
            {
                "id": "c1",
                "qualifiers": [{"kind": "cutoff", "value": v("3", footnote("t1fa"))}],
                "sensitivity": v("0.87", cell(1, 1)),                 # kept
                "sensitivity_ci_lower": v("0.80", cell(1, 2)),        # kept
                "sensitivity_ci_upper": v("0.93", cell(1, 2)),        # absent
            },
            {
                "id": "c2",
                "qualifiers": [{"kind": "subgroup", "value": v("adults", text("r1"))}],  # absent
                "specificity": v("87%", text("a1")),                  # not-body
                "n_total": v("187", cell(9, 1)),                      # no-such-target
                "tp": v("43", cell(0, 0, table="t2")),                # no-such-target
            },
        ],
    })
    verified = verify(record, DOC)
    assert verified.failure_counts() == {"absent": 2, "no-such-target": 2, "not-body": 1}
    assert verified.n_failures == 5
    assert [(f.comparison, f.field, f.reason) for f in verified.failures] == [
        ("c1", "sensitivity_ci_upper", "absent"),
        ("c2", "n_total", "no-such-target"),
        ("c2", "tp", "no-such-target"),
        ("c2", "specificity", "not-body"),
        ("c2", "qualifiers[0]", "absent"),
    ]
    c1, c2 = verified.comparisons
    assert (c1.sensitivity.found, c1.sensitivity_ci_lower.found, c1.sensitivity_ci_upper) == ("0.87", "0.80", None)
    assert [(q.kind, q.value.found) for q in c1.qualifiers] == [("cutoff", "3")]
    assert (c2.qualifiers, c2.specificity, c2.n_total, c2.tp) == ([], None, None, None)


def test_record_for_another_document_is_refused():
    record = PaperRecord(document="PMC0000001", comparisons=[])
    with pytest.raises(ValueError):
        verify(record, DOC)
