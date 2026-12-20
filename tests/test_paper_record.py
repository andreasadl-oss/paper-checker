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
            "index_test": {"text": "Test X", "source": {"kind": "cell", "table": "t1", "row": 0, "col": 0}},
            "qualifiers": [
                {"kind": "cutoff", "value": {"text": "≥ 3", "source": {"kind": "text", "paragraph": "p1"}}},
            ],
            "tp": {"text": "43", "source": {"kind": "cell", "table": "t1", "row": 1, "col": 1}},
            "sensitivity": {"text": "86.0%", "source": {"kind": "text", "paragraph": "s2.1.p1"}},
            "sensitivity_ci_lower": {"text": "73.3", "source": {"kind": "footnote", "table": "t1", "footnote": "tf1"}},
        }],
    }


def test_round_trip_through_json():
    record = PaperRecord.model_validate(record_dict())
    again = PaperRecord.model_validate_json(record.model_dump_json())
    assert again == record
    # Only what was given comes back: absent values stay absent.
    assert json.loads(record.model_dump_json(exclude_none=True)) == record_dict()


def test_schema_version():
    assert SCHEMA_VERSION == 1
    assert PaperRecord(document="d", comparisons=[]).schema_version == 1
    with pytest.raises(ValidationError):
        PaperRecord.model_validate({**record_dict(), "schema_version": 2})


def test_unknown_pointer_kind_is_rejected():
    d = record_dict()
    d["comparisons"][0]["tp"]["source"] = {"kind": "figure", "figure": "f1"}
    with pytest.raises(ValidationError):
        PaperRecord.model_validate(d)


@pytest.mark.parametrize("change", [
    lambda c: c.update(sensitivity_derived={"text": "1", "source": {"kind": "text", "paragraph": "p1"}}),
    lambda c: c["tp"].update(value=43),                       # no parsed numbers beside the printed string
    lambda c: c["tp"]["source"].update(row=-1),
    lambda c: c["qualifiers"][0].update(kind="threshold"),    # cutoff | subgroup | reader | other
    lambda c: c["tp"].update(text=""),
    lambda c: c["tp"].update(text=43),                        # counts are strings as printed too
])
def test_invalid_records_are_rejected(change):
    d = record_dict()
    change(d["comparisons"][0])
    with pytest.raises(ValidationError):
        PaperRecord.model_validate(d)


def test_comparison_ids_are_unique():
    d = record_dict()
    d["comparisons"].append({"id": "c1"})
    with pytest.raises(ValidationError):
        PaperRecord.model_validate(d)


# --- Example records --------------------------------------------------------------------
# Invented records on invented documents (tests/fixtures/records/README.md).
# Each is written by hand to verify against its document with no failure.
FIXTURES = Path(__file__).parent / "fixtures"
EXAMPLES = {
    "single_2x2.json": "simple_table.xml",
    "cutoffs.json": "cutoff_subgroup.xml",
    "cutoff_subgroup.json": "cutoff_subgroup.xml",
    "text_only.json": "cutoff_subgroup.xml",
}


def example(name):
    record = PaperRecord.model_validate_json((FIXTURES / "records" / name).read_text(encoding="utf-8"))
    document = parse_jats((FIXTURES / "jats" / EXAMPLES[name]).read_bytes(), source=EXAMPLES[name])
    return record, verify(record, document)


@pytest.mark.parametrize("name", EXAMPLES)
def test_example_records_verify_without_failures(name):
    record, verified = example(name)
    assert verified.failure_counts() == {"absent": 0, "no-such-target": 0, "not-body": 0}
    assert len(verified.comparisons) == len(record.comparisons)
    # The verified record serialises too.
    assert VerifiedRecord.model_validate_json(verified.model_dump_json()) == verified


def qualifiers(c):
    return tuple((q.kind, q.value.text) for q in c.qualifiers)


def test_a_cutoff_split_is_one_comparison_per_cutoff():
    _, verified = example("cutoffs.json")
    assert [qualifiers(c) for c in verified.comparisons] == [
        (("cutoff", "≥2"),), (("cutoff", "≥3"),), (("cutoff", "≥4"),),
    ]
    c = verified.comparisons[2]
    assert (c.tp.text, c.fp.text, c.fn.text, c.tn.text, c.specificity.text) == ("35", "1", "15", "39", "97.5")
    assert c.n_neg is None  # not printed, so absent: never derived (50 + 40 = 90 is the mapper's job)


def test_a_cutoff_by_subgroup_split_is_one_comparison_per_cell():
    _, verified = example("cutoff_subgroup.json")
    assert [qualifiers(c) for c in verified.comparisons] == [
        (("cutoff", "≥3"), ("subgroup", "Adults")),
        (("cutoff", "≥3"), ("subgroup", "Children")),
        (("cutoff", "≥4"), ("subgroup", "Adults")),
        (("cutoff", "≥4"), ("subgroup", "Children")),
    ]
    adults_4 = verified.comparisons[2]
    assert (adults_4.sensitivity.text, adults_4.specificity.text, adults_4.n_total.text) == ("65.0%", "100%", "60")
    # "60" is found inside the header "Adults (n = 60)", at offsets 12-14.
    assert (adults_4.n_total.start, adults_4.n_total.end) == (12, 14)


# r2: "Reader B, reading the images blind, had a sensitivity of 78.6% (95% CI
# 63.2–89.7) against clinical follow-up in the 42 patients with the condition."
def test_values_only_in_the_text_get_their_spans():
    _, verified = example("text_only.json")
    (c,) = verified.comparisons
    assert qualifiers(c) == (("reader", "Reader B"),)
    assert [(v.start, v.end) for v in (c.qualifiers[0].value, c.sensitivity, c.sensitivity_ci_lower,
                                       c.sensitivity_ci_upper)] == [(0, 8), (57, 62), (71, 75), (76, 80)]
