"""The mappers: a verified paper record -> check calls (issue #46).

Which values go into which check input is decided here, in code, never by
the LLM (ADR 0002). One set of calls per comparison: a `two-by-two` call,
and a `sens-spec-ci` call per metric (sensitivity, specificity) with a CI.
Each call's label points back to the comparison and the occurrences used.

Every expected call below is written out by hand from the invented records
in tests/fixtures/records/ and their JATS documents (ADR 0010).
"""

import json
from pathlib import Path

import pytest

from dtacheck.adapters.jats import parse_jats
from dtacheck.pipeline.mapper import Call, Unmapped, map_record
from dtacheck.schema.provenance import Verified, VerifiedRecord, verify
from dtacheck.schema.record import PaperRecord

FIXTURES = Path(__file__).parent / "fixtures"
DOCUMENTS = {
    "single_2x2": "simple_table.xml",
    "cutoffs": "cutoff_subgroup.xml",
    "cutoff_subgroup": "cutoff_subgroup.xml",
    "text_only": "cutoff_subgroup.xml",
    "table_and_text": "table_and_text.xml",
    "occurrences_differ": "occurrences_differ.xml",
}


def verified(name: str) -> VerifiedRecord:
    record = PaperRecord.model_validate_json((FIXTURES / "records" / f"{name}.json").read_text())
    document = parse_jats((FIXTURES / "jats" / DOCUMENTS[name]).read_bytes())
    result = verify(record, document)
    assert result.failures == []  # the example records verify (fixtures/records/README.md)
    return result


def calls(name: str) -> list[tuple[str, str, dict, bool]]:
    """(check, label, values, percent) of each call, in order."""
    return [(c.check, c.label, c.values, c.percent) for c in map_record(verified(name)).calls]


def test_single_2x2():
    assert calls("single_2x2") == [
        ("two-by-two",
         "c1 | n_pos: p1, s2.1.p1 | n_neg: s2.1.p1 | n_total: p1 | sensitivity: s2.1.p1 | "
         "specificity: s2.1.p1 | tp: t1[1,1], s2.1.p1 | fp: t1[1,2] | fn: t1[2,1] | tn: t1[2,2], s2.1.p1",
         {"n_pos": 50, "n_neg": 40, "n_total": 90, "sensitivity": "86.0%", "specificity": "90.0%",
          "tp": 43, "fp": 4, "fn": 7, "tn": 36},
         False),
    ]
    assert map_record(verified("single_2x2")).unmapped == ()


def test_cutoffs_one_call_per_cutoff_read_as_percent():
    # "94.0" etc. are printed without "%" and above 1: percentages
    # (the column header says "%"), so percent = true.
    def label(r: int) -> str:
        return (f"cutoff-{r + 1} | n_pos: m1 | n_total: m1 | sensitivity: t2[{r},5] | specificity: t2[{r},6] | "
                f"tp: t2[{r},1] | fp: t2[{r},2] | fn: t2[{r},3] | tn: t2[{r},4]")
    assert calls("cutoffs") == [
        ("two-by-two", label(1),
         {"n_pos": 50, "n_total": 90, "sensitivity": "94.0", "specificity": "70.0",
          "tp": 47, "fp": 12, "fn": 3, "tn": 28}, True),
        ("two-by-two", label(2),
         {"n_pos": 50, "n_total": 90, "sensitivity": "86.0", "specificity": "90.0",
          "tp": 43, "fp": 4, "fn": 7, "tn": 36}, True),
        ("two-by-two", label(3),
         {"n_pos": 50, "n_total": 90, "sensitivity": "70.0", "specificity": "97.5",
          "tp": 35, "fp": 1, "fn": 15, "tn": 39}, True),
    ]


def test_cutoff_subgroup_one_call_per_cell_of_the_split():
    assert calls("cutoff_subgroup") == [
        ("two-by-two", "cutoff-3-adults | n_total: t3[0,1] | sensitivity: t3[2,1] | specificity: t3[2,2]",
         {"n_total": 60, "sensitivity": "85.0%", "specificity": "90.0%"}, False),
        ("two-by-two", "cutoff-3-children | n_total: t3[0,3] | sensitivity: t3[2,3] | specificity: t3[2,4]",
         {"n_total": 30, "sensitivity": "80.0%", "specificity": "95.0%"}, False),
        ("two-by-two", "cutoff-4-adults | n_total: t3[0,1] | sensitivity: t3[3,1] | specificity: t3[3,2]",
         {"n_total": 60, "sensitivity": "65.0%", "specificity": "100%"}, False),
        ("two-by-two", "cutoff-4-children | n_total: t3[0,3] | sensitivity: t3[3,3] | specificity: t3[3,4]",
         {"n_total": 30, "sensitivity": "60.0%", "specificity": "95.0%"}, False),
    ]


def test_text_only_has_no_group_size_so_no_call():
    # n_pos only: the checks need n_pos and n_neg, or n_total (or cells
    # that give them). Both units are extracted but not mapped.
    mapped = map_record(verified("text_only"))
    assert mapped.calls == ()
    assert [(u.comparison, u.check, u.metric, u.reason, u.fields) for u in mapped.unmapped] == [
        ("reader-b", "two-by-two", None, "missing-group-size", ("n_neg", "n_total")),
        ("reader-b", "sens-spec-ci", "sensitivity", "missing-group-size", ("n_neg", "n_total")),
    ]


def test_table_and_text_middle_dot_occurrences_agree():
    # "0.85" in the table and "0·85" in the text both read 0.85.
    common = {"n_pos": 40, "n_total": 120, "sensitivity": "0.85", "specificity": "0.91", "tp": 34, "tn": 73}
    sizes = "n_pos: m1 | n_total: m1, t1 caption"
    metrics = "sensitivity: t1[1,1], r1 | specificity: t1[2,1], r1 | tp: t1[3,1] | tn: t1[4,1]"
    assert calls("table_and_text") == [
        ("two-by-two", f"c1 | {sizes} | {metrics}", common, False),
        ("sens-spec-ci",
         f"c1 | sensitivity_ci_lower: t1[1,2], r1 | sensitivity_ci_upper: t1[1,2], r1 | {sizes} | {metrics}",
         {"metric": "sensitivity", "lower": "0.70", "upper": "0.94", **common}, False),
        ("sens-spec-ci",
         f"c1 | specificity_ci_lower: t1[2,2], r1 | specificity_ci_upper: t1[2,2], r1 | {sizes} | {metrics}",
         {"metric": "specificity", "lower": "0.84", "upper": "0.96", **common}, False),
    ]


def test_occurrences_differ():
    # reader-a: sensitivity "86.0" (table) vs "86%" (text). Every call of
    # reader-a takes the sensitivity, so none is made.
    # reader-b: the sensitivity's upper limit "90.0" vs "90.5": only the
    # sensitivity CI call is not made.
    mapped = map_record(verified("occurrences_differ"))
    assert [(u.comparison, u.check, u.metric, u.reason, u.fields) for u in mapped.unmapped] == [
        ("reader-a", "two-by-two", None, "occurrences-differ", ("sensitivity",)),
        ("reader-a", "sens-spec-ci", "sensitivity", "occurrences-differ", ("sensitivity",)),
        ("reader-a", "sens-spec-ci", "specificity", "occurrences-differ", ("sensitivity",)),
        ("reader-b", "sens-spec-ci", "sensitivity", "occurrences-differ", ("sensitivity_ci_upper",)),
    ]
    sizes = "n_pos: m1 | n_neg: m1 | n_total: m1 | sensitivity: t1[2,1] | specificity: t1[2,2]"
    common = {"n_pos": 50, "n_neg": 40, "n_total": 90, "sensitivity": "80.0", "specificity": "85.0"}
    assert [(c.check, c.label, c.values, c.percent) for c in mapped.calls] == [
        ("two-by-two", f"reader-b | {sizes}", common, True),
        ("sens-spec-ci", f"reader-b | specificity_ci_lower: t1[2,2] | specificity_ci_upper: t1[2,2] | {sizes}",
         {"metric": "specificity", "lower": "70.2", "upper": "94.3", **common}, True),
    ]


def test_call_names_its_comparison_and_sources():
    (call,) = map_record(verified("single_2x2")).calls
    assert call.comparison == "c1" and call.metric is None
    assert [p.model_dump() for p in call.sources["tp"]] == [
        {"kind": "cell", "table": "t1", "row": 1, "col": 1},
        {"kind": "text", "paragraph": "s2.1.p1"},
    ]
    assert call.declaration_source == "none"  # ADR 0014


# --- Records built in place (each occurrence in its own invented paragraph) -------------

def record(**fields: list[str]) -> VerifiedRecord:
    n = iter(range(100))

    def occ(text: str) -> dict:
        return {"text": text, "source": {"kind": "text", "paragraph": f"x{next(n)}"},
                "start": 0, "end": len(text), "found": text}
    comparison = {"id": "c1", **{k: [occ(t) for t in v] for k, v in fields.items()}}
    return VerifiedRecord.model_validate({"document": "D", "comparisons": [comparison]})


def test_comma_decimal_and_thousands_by_field_kind():
    (call,) = map_record(record(n_total=["1,234"], sensitivity=["0,87"], specificity=["87·5%"])).calls
    assert call.values == {"n_total": 1234, "sensitivity": "0.87", "specificity": "87.5%"}


def test_a_count_comma_that_is_no_thousands_separator_is_an_input_error():
    mapped = map_record(record(n_total=["1,23"], sensitivity=["0.87"]))
    assert mapped.calls == ()
    ((u),) = mapped.unmapped
    assert (u.check, u.reason, u.fields) == ("two-by-two", "input-error", ("n_total",))
    assert "1,23" in u.detail


def test_values_without_percent_above_and_below_one_are_an_input_error():
    # "0.85" and "90.0" in one call: no single scale reads both.
    ((u),) = map_record(record(n_total=["90"], sensitivity=["0.85"], specificity=["90.0"])).unmapped
    assert (u.reason, u.fields) == ("input-error", ("sensitivity", "specificity"))


def test_a_value_with_percent_does_not_set_the_scale_of_the_others():
    # "86.0%" reads as a percentage by its sign; "0.90" without one is at
    # most 1: proportions, percent = false.
    (call,) = map_record(record(n_total=["90"], sensitivity=["86.0%"], specificity=["0.90"])).calls
    assert call.percent is False


def test_cells_give_the_group_sizes():
    # tp + fn and fp + tn give both groups (the check adds them; the mapper
    # derives nothing).
    (call,) = map_record(record(tp=["43"], fp=["4"], fn=["7"], tn=["36"])).calls
    assert call.values == {"tp": 43, "fp": 4, "fn": 7, "tn": 36}


def test_one_group_from_cells_and_none_for_the_other_is_missing_group_size():
    ((u),) = map_record(record(tp=["43"], fn=["7"], sensitivity=["86.0%"])).unmapped
    assert (u.reason, u.fields) == ("missing-group-size", ("n_neg", "n_total"))


def test_a_ci_of_another_metric_is_not_mapped():
    # sens-spec-ci takes sensitivity and specificity CIs only.
    mapped = map_record(record(n_total=["90"], ppv=["0.91"], ppv_ci_lower=["0.80"], ppv_ci_upper=["0.97"]))
    assert [(c.check, c.metric) for c in mapped.calls] == [("two-by-two", None)]


def test_a_ci_with_one_limit_is_still_mapped():
    # The check says what is missing (NOT_CHECKABLE); the mapper does not.
    (_, ci) = map_record(record(n_total=["90"], sensitivity=["0.85"], sensitivity_ci_lower=["0.70"])).calls
    assert ci.values == {"metric": "sensitivity", "lower": "0.70", "n_total": 90, "sensitivity": "0.85"}


def test_nothing_extracted_for_a_check_gives_no_unit():
    mapped = map_record(record())
    assert mapped.calls == () and mapped.unmapped == ()
