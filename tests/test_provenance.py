"""Tests for the provenance check (issue #43; docs/paper-record.md).

Each field of a paper record lists every place its value is printed (its
occurrences). An occurrence is kept only if, after the same normalisation
on both sides, its printed string occurs as a token in exactly the cell,
paragraph, table footnote or caption it points to. Otherwise it is dropped
as an extraction failure, never repaired; the field's other occurrences
stay. Fixtures are invented (ADR 0010):
tests/fixtures/jats/provenance.xml. Expected spans are counted by hand
from that file.
"""

from pathlib import Path

import pytest

import invented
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
# t1's caption: "Invented estimates at a cutoff of 3."
# table ti is printed only as an image; its caption:
#   "Invented results, printed as an image: sensitivity 87 %."
# figure f1's caption: "Invented ROC curve; AUC 0.91."
DOC = parse_jats((FIXTURES / "provenance.xml").read_bytes(), source="provenance.xml")


def cell(row, col, table="t1"):
    return {"kind": "cell", "table": table, "row": row, "col": col}


def text(paragraph):
    return {"kind": "text", "paragraph": paragraph}


def footnote(id, table="t1"):
    return {"kind": "footnote", "table": table, "footnote": id}


def caption(table):
    return {"kind": "caption", "table": table}


def figure_caption(figure):
    return {"kind": "figure-caption", "figure": figure}


def at(printed, source):
    """One occurrence: a printed string and where it is printed."""
    return {"text": printed, "source": source}


def check_one(printed, source, field="sensitivity"):
    """Verify a record of one comparison with one occurrence of one value:
    (kept occurrence or None, failure or None)."""
    record = PaperRecord.model_validate({
        "document": "PMC0000043",
        "comparisons": [{"id": "c1", field: [at(printed, source)]}],
    })
    verified = verify(record, DOC)
    kept = getattr(verified.comparisons[0], field)
    assert len(kept) + len(verified.failures) == 1  # dropped exactly when it failed
    return (kept[0] if kept else None), (verified.failures[0] if verified.failures else None)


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


# The abstract is read too (issue #56), and an occurrence there is marked.
# a1: "Sensitivity was 87% at the lower cutoff."; ta's caption: "An invented
# table in the abstract."; ta row 0: "Sensitivity | 87%".
@pytest.mark.parametrize("printed, source, abstract", [
    ("87%", text("a1"), True),
    ("87%", cell(0, 1, table="ta"), True),
    ("invented", caption("ta"), True),
    ("0.87", text("r1"), False),
    ("0.87", cell(1, 1), False),
    ("0.91", figure_caption("f1"), False),
])
def test_an_occurrence_in_the_abstract_is_kept_and_marked(printed, source, abstract):
    kept, _ = check_one(printed, source)
    assert kept.abstract is abstract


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


# Captions are pointer targets: a table's caption, and a figure's.
@pytest.mark.parametrize("printed, source, span", [
    ("3", caption("t1"), (34, 35, "3")),
    ("87%", caption("ti"), (51, 55, "87 %")),         # an image-only table's caption is text
    ("0.91", figure_caption("f1"), (24, 28, "0.91")),
])
def test_caption_pointer_matches(printed, source, span):
    assert kept_span(printed, source) == span


@pytest.mark.parametrize("printed, source, reason", [
    ("4", caption("t1"), "absent"),
    ("0.87", figure_caption("f1"), "absent"),
    ("3", caption("t9"), "no-such-target"),
    ("0.91", figure_caption("f9"), "no-such-target"),
    ("87%", caption("ta"), "absent"),
])
def test_caption_pointer_fails(printed, source, reason):
    assert failure_reason(printed, source) == reason


def test_a_cell_of_a_table_printed_only_as_an_image_is_image_table():
    assert failure_reason("87%", cell(1, 1, table="ti")) == "image-table"


# --- every occurrence -----------------------------------------------------------------
def verify_one(comparison):
    return verify(PaperRecord.model_validate({"document": "PMC0000043", "comparisons": [comparison]}), DOC)


# "0.87" is printed in t1 row 1 column 1 and, as "0·87", in r1 at 55-59.
def test_a_value_printed_in_a_cell_and_a_paragraph_keeps_both_occurrences():
    verified = verify_one({"id": "c1", "sensitivity": [at("0.87", cell(1, 1)), at("0.87", text("r1"))]})
    assert verified.failures == []
    (c,) = verified.comparisons
    assert [(o.source.kind, o.start, o.end, o.found) for o in c.sensitivity] == [
        ("cell", 0, 4, "0.87"),
        ("text", 55, 59, "0\u00b787"),
    ]


def test_a_failed_occurrence_is_dropped_and_the_others_stay():
    verified = verify_one({"id": "c1", "sensitivity": [at("0.87", cell(2, 1)), at("0.87", cell(1, 1))]})
    (c,) = verified.comparisons
    assert [(o.source.row, o.found) for o in c.sensitivity] == [(1, "0.87")]
    assert [(f.item, f.field, f.source.row, f.reason) for f in verified.failures] == [
        ("c1", "sensitivity", 2, "absent"),
    ]
    assert verified.n_failures == 1


def test_a_field_whose_occurrences_all_fail_is_absent():
    verified = verify_one({"id": "c1", "sensitivity": [at("0.87", cell(2, 1)), at("0.87", cell(9, 1))]})
    assert verified.comparisons[0].sensitivity == []
    assert [f.reason for f in verified.failures] == ["absent", "no-such-target"]


def test_values_gives_the_occurrences_per_comparison_and_field():
    verified = verify(PaperRecord.model_validate({"document": "PMC0000043", "comparisons": [
        {"id": "c1", "sensitivity": [at("0.87", cell(1, 1)), at("0.87", text("r1"))],
         "specificity": [at("88%", text("a1"))]},                      # fails: absent
        {"id": "c2", "n_total": [at("187", cell(4, 1))]},
    ]}), DOC)
    values = verified.values()
    assert list(values) == ["c1", "c2"]
    assert {f: [o.found for o in occ] for f, occ in values["c1"].items()} == {"sensitivity": ["0.87", "0\u00b787"]}
    assert {f: [o.found for o in occ] for f, occ in values["c2"].items()} == {"n_total": ["187"]}


# Two comparisons, eleven occurrences: four kept, seven dropped (four
# absent, two no-such-target, one image-table), counted per
# paper and listed per
# comparison and field. A qualifier keeps the occurrences that pass, and is
# dropped when none does.
def test_failures_are_recorded_and_counted_per_paper():
    record = PaperRecord.model_validate({
        "document": "PMC0000043",
        "comparisons": [
            {
                "id": "c1",
                "qualifiers": [{"kind": "cutoff", "value": [
                    at("3", footnote("t1fa")),                          # kept
                    at("3", caption("t1")),                             # kept
                ]}],
                "sensitivity": [at("0.87", cell(1, 1)),                 # kept
                                at("0.87", cell(1, 2))],                # absent
                "sensitivity_ci_lower": [at("0.80", cell(1, 2))],       # kept
                "sensitivity_ci_upper": [at("0.93", cell(1, 2))],       # absent
            },
            {
                "id": "c2",
                "qualifiers": [{"kind": "subgroup", "value": [at("adults", text("r1"))]}],  # absent
                "specificity": [at("88%", text("a1"))],                 # absent
                "n_total": [at("187", cell(9, 1)),                      # no-such-target
                            at("187", cell(0, 0, table="t2"))],         # no-such-target
                "tp": [at("43", cell(0, 0, table="ti"))],               # image-table
            },
        ],
    })
    verified = verify(record, DOC)
    assert verified.failure_counts() == {
        "absent": 4, "no-such-target": 2, "image-table": 1, "duplicate": 0, "not-a-scale": 0,
    }
    assert verified.n_failures == 7
    assert [(f.item, f.field, f.reason) for f in verified.failures] == [
        ("c1", "sensitivity", "absent"),
        ("c1", "sensitivity_ci_upper", "absent"),
        ("c2", "n_total", "no-such-target"),
        ("c2", "n_total", "no-such-target"),
        ("c2", "tp", "image-table"),
        ("c2", "specificity", "absent"),
        ("c2", "qualifiers[0]", "absent"),
    ]
    c1, c2 = verified.comparisons
    assert [o.found for o in c1.sensitivity] == ["0.87"]
    assert [o.found for o in c1.sensitivity_ci_lower] == ["0.80"]
    assert c1.sensitivity_ci_upper == []
    assert [(q.kind, [o.source.kind for o in q.value]) for q in c1.qualifiers] == [("cutoff", ["footnote", "caption"])]
    assert (c2.qualifiers, c2.specificity, c2.n_total, c2.tp) == ([], [], [], [])


# A print listed twice at one pointer in one field (or qualifier) is one
# place: the first is checked and kept, each later one is dropped as a
# `duplicate` failure, unchecked (issue #65). Dropping it changes no value.
def test_a_pointer_repeated_in_one_field_keeps_the_first_and_counts_a_duplicate():
    verified = verify_one({"id": "c1", "sensitivity": [
        at("0.87", cell(1, 1)),       # kept
        at("0.87", text("r1")),       # kept
        at("0.87", cell(1, 1)),       # duplicate of the first
    ], "n_total": [at("187", cell(4, 1))]})  # kept; same text elsewhere is no duplicate
    (c,) = verified.comparisons
    assert [(o.source.kind, o.found) for o in c.sensitivity] == [("cell", "0.87"), ("text", "0\u00b787")]
    assert [o.found for o in c.n_total] == ["187"]
    assert [(f.item, f.field, f.text, f.source.kind, f.reason) for f in verified.failures] == [
        ("c1", "sensitivity", "0.87", "cell", "duplicate"),
    ]
    assert verified.failure_counts() == {
        "absent": 0, "no-such-target": 0, "image-table": 0, "duplicate": 1, "not-a-scale": 0,
    }


def test_a_pointer_repeated_in_one_qualifier_keeps_the_first_and_counts_a_duplicate():
    verified = verify_one({"id": "c1", "qualifiers": [{"kind": "cutoff", "value": [
        at("3", footnote("t1fa")),    # kept
        at("3", footnote("t1fa")),    # duplicate
        at("3", caption("t1")),       # kept
        at("3", footnote("t1fa")),    # duplicate
    ]}], "sensitivity": [at("0.87", footnote("t1fa"))]})  # kept: another field may share the place
    (c,) = verified.comparisons
    assert [[o.source.kind for o in q.value] for q in c.qualifiers] == [["footnote", "caption"]]
    assert [o.found for o in c.sensitivity] == ["0,87"]
    assert [(f.field, f.reason) for f in verified.failures] == [
        ("qualifiers[0]", "duplicate"), ("qualifiers[0]", "duplicate"),
    ]
    assert verified.failure_counts()["duplicate"] == 2
    assert verified.n_failures == 2


# A text pointer names a whole paragraph, so two different prints in one
# paragraph share a pointer: they are two places, not a duplicate (#65). r1
# prints "187" and "87"; an extractor listing both for one field (here
# n_pos, so they disagree) keeps both, and nothing is a failure.
def test_two_different_prints_in_one_paragraph_are_both_kept():
    verified = verify_one({"id": "c1", "n_pos": [at("187", text("r1")), at("87", text("r1"))]})
    (c,) = verified.comparisons
    assert [o.found for o in c.n_pos] == ["187", "87"]
    assert verified.failures == []


# The first print in the paragraph fails ("188" is not in r1): the later,
# correct print is still checked and kept, and the one failure is `absent`,
# not a duplicate.
def test_a_correct_print_after_a_failed_one_in_the_same_paragraph_is_kept():
    verified = verify_one({"id": "c1", "n_pos": [at("188", text("r1")), at("187", text("r1"))]})
    (c,) = verified.comparisons
    assert [o.found for o in c.n_pos] == ["187"]
    assert [(f.text, f.reason) for f in verified.failures] == [("188", "absent")]
    assert verified.failure_counts()["duplicate"] == 0


# The same print at the same pointer is still one place: "0.87" and "0·87"
# normalise alike, so the second is a duplicate.
def test_the_same_print_twice_in_one_paragraph_is_a_duplicate():
    verified = verify_one({"id": "c1", "sensitivity": [at("0.87", text("r1")), at("0\u00b787", text("r1"))]})
    (c,) = verified.comparisons
    assert [o.found for o in c.sensitivity] == ["0\u00b787"]
    assert [f.reason for f in verified.failures] == ["duplicate"]


def test_record_for_another_document_is_refused():
    record = PaperRecord(document="PMC0000001", comparisons=[])
    with pytest.raises(ValueError):
        verify(record, DOC)


@pytest.mark.parametrize("printed, target, kept", [
    ("0.7", "0.7%", False),  # copied without its sign it would be read as 70%
    (".7", ".7 %", False),
    ("1", "1%", False),
    ("0.7%", "0.7%", True),
    ("94.0", "94.0%", True),  # read as 94% either way
    ("0.7", "0.7 (0.6%)", True),
])
def test_a_small_percentage_copied_without_its_sign_fails(printed, target, kept):
    # Found in review (2026-12-31).
    doc = invented.document({"Results": f"The value was {target}."})
    rec = PaperRecord.model_validate({"document": "P1", "comparisons": [{"id": "c1", "prevalence": [at(printed, text("p1"))]}]})
    failures = verify(rec, doc).failures
    assert [f.reason for f in failures] == ([] if kept else ["absent"])
