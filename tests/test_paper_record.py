"""Tests for the paper record schema (issue #43; docs/paper-record.md).

A paper record is a flat list of comparisons; every value is a printed
string with a provenance pointer. Example records are invented (ADR 0010)
and point into invented JATS fixtures: tests/fixtures/records/README.md.
"""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from dtacheck.adapters.jats import parse_jats
from dtacheck.schema.provenance import VerifiedRecord, verify
from dtacheck.schema.record import SCHEMA_VERSION, PaperRecord


def record_dict():
    return {
        "schema_version": 1,
        "document": "PMC0000001",
        "comparisons": [{
            "id": "c1",
            "index_test": [
                {"text": "Test X", "source": {"kind": "cell", "table": "t1", "row": 0, "col": 0}},
                {"text": "Test X", "source": {"kind": "caption", "table": "t1"}},
            ],
            "qualifiers": [
                {"kind": "cutoff", "value": [{"text": "≥ 3", "source": {"kind": "text", "paragraph": "p1"}}]},
            ],
            "tp": [
                {"text": "43", "source": {"kind": "cell", "table": "t1", "row": 1, "col": 1}},
                {"text": "43", "source": {"kind": "text", "paragraph": "s2.1.p1"}},
            ],
            "sensitivity": [{"text": "86.0%", "source": {"kind": "text", "paragraph": "s2.1.p1"}}],
            "sensitivity_ci_lower": [{"text": "73.3", "source": {"kind": "footnote", "table": "t1", "footnote": "tf1"}}],
            "specificity": [{"text": "0.90", "source": {"kind": "figure-caption", "figure": "f1"}}],
        }],
    }


def without_empty_lists(d):
    """A dumped record as given: an empty list is an absent field."""
    if isinstance(d, dict):
        return {k: without_empty_lists(v) for k, v in d.items() if v != []}
    if isinstance(d, list):
        return [without_empty_lists(v) for v in d]
    return d


def test_round_trip_through_json():
    record = PaperRecord.model_validate(record_dict())
    again = PaperRecord.model_validate_json(record.model_dump_json())
    assert again == record
    # Only what was given comes back: an absent field is an empty list.
    assert without_empty_lists(json.loads(record.model_dump_json())) == record_dict()
    assert again.comparisons[0].fn == []


def test_schema_version():
    assert SCHEMA_VERSION == 1
    assert PaperRecord(document="d", comparisons=[]).schema_version == 1
    with pytest.raises(ValidationError):
        PaperRecord.model_validate({**record_dict(), "schema_version": 2})


def test_unknown_pointer_kind_is_rejected():
    d = record_dict()
    d["comparisons"][0]["tp"][0]["source"] = {"kind": "figure", "figure": "f1"}
    with pytest.raises(ValidationError):
        PaperRecord.model_validate(d)


@pytest.mark.parametrize("change", [
    lambda c: c.update(sensitivity_derived=[{"text": "1", "source": {"kind": "text", "paragraph": "p1"}}]),
    lambda c: c["tp"][0].update(value=43),                    # no parsed numbers beside the printed string
    lambda c: c["tp"][0]["source"].update(row=-1),
    lambda c: c["qualifiers"][0].update(kind="threshold"),    # cutoff | subgroup | reader | other
    lambda c: c["tp"][0].update(text=""),
    lambda c: c["tp"][0].update(text=43),                     # counts are strings as printed too
    lambda c: c.update(tp=c["tp"][0]),                        # one occurrence is still a list
    lambda c: c["qualifiers"][0].update(value=[]),            # a qualifier is printed somewhere
])
def test_invalid_records_are_rejected(change):
    d = record_dict()
    change(d["comparisons"][0])
    with pytest.raises(ValidationError):
        PaperRecord.model_validate(d)


# A repeated pointer is not a schema error: the record parses, and the
# provenance check keeps the first and counts the others as `duplicate`
# failures (issue #65; tests/test_provenance.py).
@pytest.mark.parametrize("field", ["tp", "index_test"])
def test_a_pointer_repeated_in_one_field_still_parses(field):
    d = record_dict()
    c = d["comparisons"][0]
    c[field].append(dict(c[field][0]))
    record = PaperRecord.model_validate(d)
    assert len(getattr(record.comparisons[0], field)) == 3


def test_a_pointer_repeated_in_one_qualifier_still_parses():
    d = record_dict()
    q = d["comparisons"][0]["qualifiers"][0]
    q["value"].append(dict(q["value"][0]))
    record = PaperRecord.model_validate(d)
    assert len(record.comparisons[0].qualifiers[0].value) == 2


def test_one_pointer_may_serve_several_fields():
    d = record_dict()
    c = d["comparisons"][0]
    c["sensitivity_ci_upper"] = [{"text": "94.2", "source": c["sensitivity_ci_lower"][0]["source"]}]
    PaperRecord.model_validate(d)


def test_comparison_ids_are_unique():
    d = record_dict()
    d["comparisons"].append({"id": "c1"})
    with pytest.raises(ValidationError):
        PaperRecord.model_validate(d)


# --- Example records --------------------------------------------------------------------
# Invented records on invented documents (tests/fixtures/records/README.md).
# Each is written by hand, lists every place in the body where a value is
# printed, and verifies against its document with no failure.
FIXTURES = Path(__file__).parent / "fixtures"
EXAMPLES = {
    "single_2x2.json": "simple_table.xml",
    "cutoffs.json": "cutoff_subgroup.xml",
    "cutoff_subgroup.json": "cutoff_subgroup.xml",
    "text_only.json": "cutoff_subgroup.xml",
    "table_and_text.json": "table_and_text.xml",
    "occurrences_differ.json": "occurrences_differ.xml",
}


def example(name):
    record = PaperRecord.model_validate_json((FIXTURES / "records" / name).read_text(encoding="utf-8"))
    document = parse_jats((FIXTURES / "jats" / EXAMPLES[name]).read_bytes(), source=EXAMPLES[name])
    return record, verify(record, document)


@pytest.mark.parametrize("name", EXAMPLES)
def test_example_records_verify_without_failures(name):
    record, verified = example(name)
    assert verified.failures == []
    # Nothing dropped: every occurrence of every field is kept.
    assert [{f: len(o) for f, o in c.values().items()} for c in verified.comparisons] == [
        {f: len(o) for f, o in c.values().items()} for c in record.comparisons]
    # The verified record serialises too.
    assert VerifiedRecord.model_validate_json(verified.model_dump_json()) == verified


def texts(occurrences):
    return [o.text for o in occurrences]


def qualifiers(c):
    return tuple((q.kind, q.value[0].text) for q in c.qualifiers)


def test_a_cutoff_split_is_one_comparison_per_cutoff():
    _, verified = example("cutoffs.json")
    assert [qualifiers(c) for c in verified.comparisons] == [
        (("cutoff", "≥2"),), (("cutoff", "≥3"),), (("cutoff", "≥4"),),
    ]
    c = verified.comparisons[2]
    assert [texts(o) for o in (c.tp, c.fp, c.fn, c.tn, c.specificity)] == [["35"], ["1"], ["15"], ["39"], ["97.5"]]
    assert c.n_neg == []  # not printed, so absent: never derived (90 - 50 = 40 is the mapper's job)
    # "≥2" is printed in Table 2 only; "≥4" in Tables 2 and 3.
    assert [o.source.table for o in verified.comparisons[0].qualifiers[0].value] == ["t2"]
    assert [o.source.table for o in c.qualifiers[0].value] == ["t2", "t3"]


def test_a_cutoff_by_subgroup_split_is_one_comparison_per_cell():
    _, verified = example("cutoff_subgroup.json")
    assert [qualifiers(c) for c in verified.comparisons] == [
        (("cutoff", "≥3"), ("subgroup", "Adults")),
        (("cutoff", "≥3"), ("subgroup", "Children")),
        (("cutoff", "≥4"), ("subgroup", "Adults")),
        (("cutoff", "≥4"), ("subgroup", "Children")),
    ]
    adults_4 = verified.comparisons[2]
    assert [texts(o) for o in (adults_4.sensitivity, adults_4.specificity, adults_4.n_total)] == [
        ["65.0%"], ["100%"], ["60"]]
    # "60" is found inside the header "Adults (n = 60)", at offsets 12-14.
    (n_total,) = adults_4.n_total
    assert (n_total.start, n_total.end) == (12, 14)
    # The index test is named in m1 ("test Z") and in both captions ("Test Z").
    assert [(o.source.kind, o.found) for o in adults_4.index_test] == [
        ("text", "test Z"), ("caption", "Test Z"), ("caption", "Test Z")]


# r2: "Reader B, reading the images blind, had a sensitivity of 78.6% (95% CI
# 63.2–89.7) against clinical follow-up in the 42 patients with the condition."
def test_values_only_in_the_text_get_their_spans():
    _, verified = example("text_only.json")
    (c,) = verified.comparisons
    assert qualifiers(c) == (("reader", "Reader B"),)
    assert [(o.start, o.end) for o in (c.qualifiers[0].value + c.sensitivity + c.sensitivity_ci_lower
                                       + c.sensitivity_ci_upper)] == [(0, 8), (57, 62), (71, 75), (76, 80)]


# table_and_text.xml, r1: "Test Y had a sensitivity of 0·85 (95% CI 0·70–0·94)
# and a specificity of 0·91 (0·84–0·96); see Table 1."; t1 row 1:
# "Sensitivity | 0.85 | 0.70 to 0.94".
def test_a_value_in_a_table_and_the_text_has_both_occurrences():
    _, verified = example("table_and_text.json")
    (c,) = verified.comparisons
    spans = lambda occurrences: [(o.source.kind, o.start, o.end, o.found) for o in occurrences]
    assert spans(c.sensitivity) == [("cell", 0, 4, "0.85"), ("text", 28, 32, "0\u00b785")]
    assert spans(c.sensitivity_ci_lower) == [("cell", 0, 4, "0.70"), ("text", 41, 45, "0\u00b770")]
    assert spans(c.sensitivity_ci_upper) == [("cell", 8, 12, "0.94"), ("text", 46, 50, "0\u00b794")]
    assert set(verified.values()["c1"]) == {
        "index_test", "reference_standard", "n_pos", "n_total", "tp", "tn",
        "sensitivity", "sensitivity_ci_lower", "sensitivity_ci_upper",
        "specificity", "specificity_ci_lower", "specificity_ci_upper",
    }
