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

import invented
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
    "table1": "table1.xml",  # Table 1 summaries (#67): tests/test_summaries.py
    "tests": "tests.xml",  # hypothesis tests (#68): tests/test_hypothesis_tests.py
    "regression": "regression.xml",  # regression rows (#69): tests/test_regression_rows.py
    "frequencies": "frequencies.xml",  # frequency rows (#49): tests/test_frequency_rows.py
}

# Declared for every interval unless the paper says otherwise (ADR 0020;
# tests/test_ci_declarations.py).
BY_DEFAULT = {"level_95": True, "one_result_per_patient": True}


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
        # The three differ only in their cutoff: one cutoff set (#49;
        # tests/test_cutoff_sets.py).
        ("cutoff-table",
         "cutoff-2 + cutoff-3 + cutoff-4 | cutoff-2.sensitivity: t2[1,5] | cutoff-2.specificity: t2[1,6] | "
         "cutoff-2.tp: t2[1,1] | cutoff-2.fp: t2[1,2] | cutoff-2.fn: t2[1,3] | cutoff-2.tn: t2[1,4] | "
         "cutoff-3.sensitivity: t2[2,5] | cutoff-3.specificity: t2[2,6] | "
         "cutoff-3.tp: t2[2,1] | cutoff-3.fp: t2[2,2] | cutoff-3.fn: t2[2,3] | cutoff-3.tn: t2[2,4] | "
         "cutoff-4.sensitivity: t2[3,5] | cutoff-4.specificity: t2[3,6] | "
         "cutoff-4.tp: t2[3,1] | cutoff-4.fp: t2[3,2] | cutoff-4.fn: t2[3,3] | cutoff-4.tn: t2[3,4] | n_pos: m1 | n_total: m1 | "
         "cutoff-2.cutoff: t2[1,0] | cutoff-3.cutoff: t2[2,0], t3[2,0] | cutoff-4.cutoff: t2[3,0], t3[3,0]",
         {"rows": [{"cutoff": "≥2", "sensitivity": "94.0", "specificity": "70.0",
                    "tp": 47, "fp": 12, "fn": 3, "tn": 28},
                   {"cutoff": "≥3", "sensitivity": "86.0", "specificity": "90.0",
                    "tp": 43, "fp": 4, "fn": 7, "tn": 36},
                   {"cutoff": "≥4", "sensitivity": "70.0", "specificity": "97.5",
                    "tp": 35, "fp": 1, "fn": 15, "tn": 39}], "n_pos": 50, "n_total": 90}, True),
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
    assert [(u.item, u.check, u.metric, u.reason, u.fields) for u in mapped.unmapped] == [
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
         {"metric": "sensitivity", "lower": "0.70", "upper": "0.94", **common, **BY_DEFAULT}, False),
        ("sens-spec-ci",
         f"c1 | specificity_ci_lower: t1[2,2], r1 | specificity_ci_upper: t1[2,2], r1 | {sizes} | {metrics}",
         {"metric": "specificity", "lower": "0.84", "upper": "0.96", **common, **BY_DEFAULT}, False),
    ]


def test_occurrences_that_agree_give_one_call_and_those_that_differ_a_variant_group():
    # reader-a: sensitivity "86.0" (t1[1,1]) and "86%" (r1) agree (#63):
    # 86.0 is above 1 without "%", a percentage, [85.95, 86.05], inside
    # 86%'s [85.5, 86.5]. So each unit of reader-a is one call, with the
    # more precise "86.0" and both places. Every value printed without "%"
    # is above 1: percent = true.
    # reader-b: the sensitivity's upper limit "90.0" (t1[2,1], [89.95,
    # 90.05]) vs "90.5" (r1, [90.45, 90.55]) disagree: only the sensitivity
    # CI unit is a variant group; the others are calls.
    mapped = map_record(verified("occurrences_differ"))
    assert mapped.unmapped == ()
    a_sizes = "n_pos: m1 | n_neg: m1 | n_total: m1"
    a_common = {"n_pos": 50, "n_neg": 40, "n_total": 90, "sensitivity": "86.0", "specificity": "90.0"}
    a_metrics = "sensitivity: t1[1,1], r1 | specificity: t1[1,2]"
    a_sens_ci = "sensitivity_ci_lower: t1[1,1] | sensitivity_ci_upper: t1[1,1]"
    a_spec_ci = "specificity_ci_lower: t1[1,2] | specificity_ci_upper: t1[1,2]"
    groups = [(g.item, g.check, g.metric, g.field, [(v.label, v.values, v.percent) for v in g.variants])
              for g in mapped.groups]
    assert groups == [
        ("reader-b", "sens-spec-ci", "sensitivity", "sensitivity_ci_upper", [
            ("reader-b | variant 1/2 of sensitivity_ci_upper | sensitivity_ci_lower: t1[2,1], r1 | "
             f"sensitivity_ci_upper: t1[2,1] | {a_sizes} | sensitivity: t1[2,1] | "
             "specificity: t1[2,2]",
             {"metric": "sensitivity", "lower": "66.3", "upper": "90.0", "n_pos": 50, "n_neg": 40, "n_total": 90,
              "sensitivity": "80.0", "specificity": "85.0", **BY_DEFAULT}, True),
            ("reader-b | variant 2/2 of sensitivity_ci_upper | sensitivity_ci_lower: t1[2,1], r1 | "
             f"sensitivity_ci_upper: r1 | {a_sizes} | sensitivity: t1[2,1] | "
             "specificity: t1[2,2]",
             {"metric": "sensitivity", "lower": "66.3", "upper": "90.5", "n_pos": 50, "n_neg": 40, "n_total": 90,
              "sensitivity": "80.0", "specificity": "85.0", **BY_DEFAULT}, True),
        ]),
    ]
    sizes = "n_pos: m1 | n_neg: m1 | n_total: m1 | sensitivity: t1[2,1] | specificity: t1[2,2]"
    common = {"n_pos": 50, "n_neg": 40, "n_total": 90, "sensitivity": "80.0", "specificity": "85.0"}
    assert [(c.check, c.label, c.values, c.percent) for c in mapped.calls] == [
        ("two-by-two", f"reader-a | {a_sizes} | {a_metrics}", a_common, True),
        ("sens-spec-ci", f"reader-a | {a_sens_ci} | {a_sizes} | {a_metrics}",
         {"metric": "sensitivity", "lower": "73.3", "upper": "94.2", **a_common, **BY_DEFAULT}, True),
        ("sens-spec-ci", f"reader-a | {a_spec_ci} | {a_sizes} | {a_metrics}",
         {"metric": "specificity", "lower": "76.3", "upper": "97.2", **a_common, **BY_DEFAULT}, True),
        ("two-by-two", f"reader-b | {sizes}", common, True),
        ("sens-spec-ci", f"reader-b | specificity_ci_lower: t1[2,2] | specificity_ci_upper: t1[2,2] | {sizes}",
         {"metric": "specificity", "lower": "70.2", "upper": "94.3", **common, **BY_DEFAULT}, True),
    ]
    # Every call to run, in unit order: reader-a's three calls, then
    # reader-b's two-by-two, its sensitivity CI group, its specificity CI.
    assert [(c.item, c.check, c.metric, c.variant and (c.variant.index, c.variant.of))
            for c in mapped.all_calls] == [
        ("reader-a", "two-by-two", None, None),
        ("reader-a", "sens-spec-ci", "sensitivity", None),
        ("reader-a", "sens-spec-ci", "specificity", None),
        ("reader-b", "two-by-two", None, None),
        ("reader-b", "sens-spec-ci", "sensitivity", (1, 2)), ("reader-b", "sens-spec-ci", "sensitivity", (2, 2)),
        ("reader-b", "sens-spec-ci", "specificity", None),
    ]


def test_call_names_its_comparison_and_sources():
    (call,) = map_record(verified("single_2x2")).calls
    assert call.item == "c1" and call.metric is None
    assert [p.model_dump() for p in call.sources["tp"]] == [
        {"kind": "cell", "table": "t1", "row": 1, "col": 1},
        {"kind": "text", "paragraph": "s2.1.p1"},
    ]
    assert call.declaration_source == "none"  # ADR 0015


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
    assert ci.values == {"metric": "sensitivity", "lower": "0.70", "n_total": 90, "sensitivity": "0.85", **BY_DEFAULT}


def test_nothing_extracted_for_a_check_gives_no_unit():
    mapped = map_record(record())
    assert mapped.calls == () and mapped.unmapped == ()


# --- Occurrences that differ (variant rule, decided 2026-12-20) ---------------------------

def test_two_fields_that_differ_are_not_mapped():
    # Sensitivity "86.0" ([85.95, 86.05]) vs "88%" ([87.5, 88.5]) and
    # specificity "90.0" ([89.95, 90.05]) vs "92%" ([91.5, 92.5]): two
    # fields of one call disagree, so no variants are made.
    mapped = map_record(record(n_total=["90"], sensitivity=["86.0", "88%"], specificity=["90.0", "92%"]))
    assert mapped.calls == () and mapped.groups == ()
    ((u),) = mapped.unmapped
    assert (u.check, u.reason, u.fields) == ("two-by-two", "occurrences-differ", ("sensitivity", "specificity"))
    assert u.detail == "sensitivity: '86.0' at x1, '88%' at x2; specificity: '90.0' at x3, '92%' at x4"


def test_fields_whose_occurrences_agree_give_one_call_with_the_most_precise():
    # Sensitivity "86.0" and "86%", specificity "90.0" and "90%": each pair
    # agrees after rounding (#63), so one call. Each field uses its more
    # precise value (86.0, 90.0: a decimal more) and names both places.
    mapped = map_record(record(n_total=["90"], sensitivity=["86%", "86.0"], specificity=["90.0", "90%"]))
    assert mapped.groups == () and mapped.unmapped == ()
    (call,) = mapped.calls
    assert (call.label, call.values, call.percent) == (
        "c1 | n_total: x0 | sensitivity: x1, x2 | specificity: x3, x4",
        {"n_total": 90, "sensitivity": "86.0", "specificity": "90.0"}, True)


def test_equally_precise_occurrences_that_agree_use_the_table_cell():
    # "0.86" (text) and "86%" (a cell) are equally precise ([85.5, 86.5]
    # both): the cell's. Then "86%" carries its own scale and nothing is
    # printed without "%": percent = false.
    occ = [{"text": "0.86", "source": {"kind": "text", "paragraph": "x1"}, "start": 0, "end": 4, "found": "0.86"},
           {"text": "86%", "source": {"kind": "cell", "table": "t1", "row": 1, "col": 1},
            "start": 0, "end": 3, "found": "86%"}]
    total = [{"text": "90", "source": {"kind": "text", "paragraph": "x0"}, "start": 0, "end": 2, "found": "90"}]
    rec = VerifiedRecord.model_validate(
        {"document": "D", "comparisons": [{"id": "c1", "n_total": total, "sensitivity": occ}]})
    (call,) = map_record(rec).calls
    assert (call.label, call.values, call.percent) == (
        "c1 | n_total: x0 | sensitivity: x1, t1[1,1]", {"n_total": 90, "sensitivity": "86%"}, False)


def test_a_variant_with_mixed_scales_is_an_input_error_in_its_group():
    # Sensitivity "86.0" vs "0.86", specificity "90.0". Variant 1 (86.0,
    # 90.0): both above 1, percentages. Variant 2 (0.86, 90.0): one at most
    # 1 and one above: no one scale reads both, an input error. The group
    # keeps both variants; the runner gives it no result.
    mapped = map_record(record(n_total=["90"], sensitivity=["86.0", "0.86"], specificity=["90.0"]))
    assert mapped.calls == () and mapped.unmapped == ()
    ((group),) = mapped.groups
    first, second = group.variants
    assert (first.label, first.values, first.percent) == (
        "c1 | variant 1/2 of sensitivity | n_total: x0 | sensitivity: x1 | specificity: x3",
        {"n_total": 90, "sensitivity": "86.0", "specificity": "90.0"}, True)
    assert isinstance(second, Unmapped)
    assert (second.reason, second.fields, second.variant.index, second.variant.of, second.variant.value) == (
        "input-error", ("sensitivity", "specificity"), 2, 2, "0.86")
    assert mapped.all_calls == (first,)


def test_occurrences_reading_the_same_are_one_variant_place_each():
    # "86%" twice and "87.0" once ([85.5, 86.5] vs [86.95, 87.05]: they
    # disagree): two variants; the first has both places.
    mapped = map_record(record(n_total=["90"], sensitivity=["86%", "87.0", "86%"]))
    ((group),) = mapped.groups
    assert [v.label for v in group.variants] == [
        "c1 | variant 1/2 of sensitivity | n_total: x0 | sensitivity: x1, x3",
        "c1 | variant 2/2 of sensitivity | n_total: x0 | sensitivity: x2",
    ]


def test_a_field_no_item_type_declares_has_no_kind():
    # Kinds are declared per item type: a name (index_test) or a misspelt
    # field is an error, never read as a proportion by default.
    from dtacheck.pipeline.mapper import field_kind

    assert (field_kind("sensitivity_ci_lower"), field_kind("s1.mean"), field_kind("counts[0][1]")) == (
        "proportion", "measure", "count")
    for name in ("index_test", "sensitivty"):
        with pytest.raises(ValueError, match="kind"):
            field_kind(name)


@pytest.mark.parametrize("printed, tier", [
    ("1.00", "input-error"),  # 50 of 50, under a header that is wrong; or 1% (decided 2026-12-31)
    ("1", "input-error"),
    ("100", "feasible"),
    ("1.00%", "infeasible"),  # its own sign: no count of 50 is 1%
])
def test_one_under_a_stated_percent_is_not_guessed(printed, tier):
    doc = invented.document({"Results": "Of 150 patients, 50 had the disease and 100 did not."}, [
        {"rows": [("Test", "Sensitivity (%)"), ("CT", printed)]}])
    r = invented.run(doc, comparisons=[{"n_pos": "50 @ p1", "n_neg": "100 @ p1", "sensitivity": f"{printed} @ t1[1,1]",
                                        "sensitivity_scale": "% @ t1[0,1]"}])
    got = [o.result.tier.value for c, o in r.outcomes] or [u.reason for u in r.mapped.unmapped]
    assert got == [tier]
