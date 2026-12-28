"""Table 1 summaries through the pipeline (issue #67): `summary-order` and
`sd-range`, declaration source none.

A **summary** is one row of descriptive statistics in a paper record: one
variable, in one group (a subgroup qualifier), with every place each of its
statistics is printed (n, mean, sd, median, q1, q3, minimum, maximum).
Verified like a comparison's values, mapped in code to the two checks.

The invented paper (tests/fixtures/jats/table1.xml, record
tests/fixtures/records/table1.json; ADR 0010), worked by hand:

- s1, s2 (age, cases n = 20 / controls n = 40): median (IQR) and range in
  order: summary-order FEASIBLE. s1's median, min and max are printed again
  in the text ("34", "23", "45"), agreeing with "34.0", "23.0", "45.0", so
  the more precise table values are used. No SD: no sd-range unit.
- s3 (symptom score, cases, n = 20): mean 15.0, SD "6.5" in the table and
  "6.6" in the text, range 10-20. The book's sample (Heathers 2025 §4.1.5:
  n = 20 in [10, 20]): the largest SD at the widest range [9.5, 20.5] is
  sqrt(5/19) * 11 = 5.643, and 6.45 (the least 6.5 can be) is above it:
  INFEASIBLE, and 6.6 too. The SD differs, so sd-range is a variant group
  whose two variants give the same tier: one result, the table cell's.
  summary-order on min 10, max 20 alone: FEASIBLE.
- s4 (symptom score, controls, n = 40): SD "5.13", mean "14.0", range 10-20.
  With mean m in [9.5, 20.5], the largest variance is about
  (m - a)(b - m) n / (n - 1) = 4.55 * 6.55 * 40/39 = 30.6 at m = 14.05,
  SD 5.53 > 5.135: FEASIBLE.
- s5 (duration, cases): "6 (8–24)", median 6 below its minimum 8 ([5.5, 6.5]
  against [7.5, 8.5]), even if truncated ([6, 7) against [8, 9)): summary-order
  INFEASIBLE.
- s6 (duration, controls): 3 <= 12 <= 30: FEASIBLE.
"""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from dtacheck.adapters.jats import parse_jats
from dtacheck.schema.provenance import verify
from dtacheck.schema.record import PaperRecord

FIXTURES = Path(__file__).parent / "fixtures"


def record() -> PaperRecord:
    return PaperRecord.model_validate_json((FIXTURES / "records" / "table1.json").read_text())


def document():
    return parse_jats((FIXTURES / "jats" / "table1.xml").read_bytes())


# --- Schema and provenance -------------------------------------------------------------------

def test_summaries_round_trip_and_verify():
    r = record()
    assert PaperRecord.model_validate_json(r.model_dump_json()) == r
    assert [s.id for s in r.summaries] == ["s1", "s2", "s3", "s4", "s5", "s6"]
    v = verify(r, document())
    assert v.failures == []
    s1 = v.summaries[0]
    assert [(o.text, o.found) for o in s1.median] == [("34.0", "34.0"), ("34", "34")]
    assert [q.kind for q in s1.qualifiers] == ["subgroup"]
    assert list(s1.values()) == ["variable", "n", "median", "q1", "q3", "minimum", "maximum"]


def test_a_summary_value_not_where_it_points_is_an_extraction_failure():
    d = json.loads((FIXTURES / "records" / "table1.json").read_text())
    d["summaries"][2]["mean"].append({"text": "15.0", "source": {"kind": "text", "paragraph": "r2"}})
    v = verify(PaperRecord.model_validate(d), document())
    assert [(f.item, f.field, f.text, f.reason) for f in v.failures] == [("s3", "mean", "15.0", "absent")]
    assert [o.text for o in v.summaries[2].mean] == ["15.0"]


def test_ids_are_unique_across_comparisons_and_summaries():
    d = json.loads((FIXTURES / "records" / "table1.json").read_text())
    d["comparisons"] = [{"id": "s1"}]
    with pytest.raises(ValidationError, match="unique"):
        PaperRecord.model_validate(d)


# --- The mapper ------------------------------------------------------------------------------

from dtacheck.pipeline.mapper import Call, Unmapped, VariantGroup, map_record  # noqa: E402


def mapped(d: dict | None = None):
    r = record() if d is None else PaperRecord.model_validate(d)
    return map_record(verify(r, document()))


def raw() -> dict:
    return json.loads((FIXTURES / "records" / "table1.json").read_text())


def test_calls_per_summary():
    units = mapped().units
    plain = [(u.item, u.check, u.label, u.values, u.percent) for u in units if isinstance(u, Call)]
    assert plain == [
        ("s1", "summary-order",
         "s1 | minimum: t1[2,1], r1 | q1: t1[1,1] | median: t1[1,1], r1 | q3: t1[1,1] | maximum: t1[2,1], r1",
         {"minimum": "23.0", "q1": "28.0", "median": "34.0", "q3": "40.0", "maximum": "45.0"}, False),
        ("s2", "summary-order",
         "s2 | minimum: t1[2,2] | q1: t1[1,2] | median: t1[1,2] | q3: t1[1,2] | maximum: t1[2,2]",
         {"minimum": "30.0", "q1": "35.5", "median": "41.0", "q3": "47.0", "maximum": "52.0"}, False),
        ("s3", "summary-order", "s3 | minimum: t1[4,1], r2 | maximum: t1[4,1], r2",
         {"minimum": "10", "maximum": "20"}, False),
        ("s4", "summary-order", "s4 | minimum: t1[4,2], r2 | maximum: t1[4,2], r2",
         {"minimum": "10", "maximum": "20"}, False),
        ("s4", "sd-range", "s4 | sd: t1[3,2] | minimum: t1[4,2], r2 | maximum: t1[4,2], r2 | n: t1[0,2] | mean: t1[3,2]",
         {"sd": "5.13", "minimum": "10", "maximum": "20", "n": 40, "mean": "14.0"}, False),
        ("s5", "summary-order", "s5 | minimum: t1[5,1] | median: t1[5,1] | maximum: t1[5,1]",
         {"minimum": "8", "median": "6", "maximum": "24"}, False),
        ("s6", "summary-order", "s6 | minimum: t1[5,2] | median: t1[5,2] | maximum: t1[5,2]",
         {"minimum": "3", "median": "12", "maximum": "30"}, False),
    ]
    assert all(c.declaration_source == "none" and c.scales == {} for c in mapped().calls)


def test_an_sd_printed_differently_is_a_variant_group():
    (group,) = mapped().groups
    assert (group.item, group.check, group.metric, group.field) == ("s3", "sd-range", None, "sd")
    assert [(v.label, v.values) for v in group.variants] == [
        ("s3 | variant 1/2 of sd | sd: t1[3,1] | minimum: t1[4,1], r2 | maximum: t1[4,1], r2 | n: t1[0,1] | mean: t1[3,1]",
         {"sd": "6.5", "minimum": "10", "maximum": "20", "n": 20, "mean": "15.0"}),
        ("s3 | variant 2/2 of sd | sd: r2 | minimum: t1[4,1], r2 | maximum: t1[4,1], r2 | n: t1[0,1] | mean: t1[3,1]",
         {"sd": "6.6", "minimum": "10", "maximum": "20", "n": 20, "mean": "15.0"}),
    ]


def test_units_in_record_order():
    assert [(u.item, u.check) for u in mapped().units] == [
        ("s1", "summary-order"), ("s2", "summary-order"),
        ("s3", "summary-order"), ("s3", "sd-range"), ("s3", "sd-or-se"), ("s3", "grim"), ("s3", "grimmer"),
        ("s4", "summary-order"), ("s4", "sd-range"), ("s4", "sd-or-se"), ("s4", "grim"), ("s4", "grimmer"),
        ("s5", "summary-order"), ("s6", "summary-order"),
    ]


def test_a_summary_with_only_a_mean_and_sd_is_no_order_or_range_unit():
    # Neither check has anything to test: a mean (SD) row without a median,
    # quartile, minimum or maximum. sd-or-se, grim and grimmer need a stated
    # range or scoring, by a rule (tests/test_summary_rules.py): not declared.
    d = raw()
    for f in ("minimum", "maximum"):
        d["summaries"][3][f] = []
    assert [(u.check, u.reason, u.not_declared.blocker) for u in mapped(d).units if u.item == "s4"] == [
        (check, "not-declared", "not-stated") for check in ("sd-or-se", "grim", "grimmer")]


def test_a_lone_median_is_called_and_left_to_the_check():
    # summary-order is NOT_CHECKABLE with fewer than two values: the call is
    # made and the check says nothing could be tested.
    d = raw()
    d["summaries"][4]["minimum"] = d["summaries"][4]["maximum"] = []
    (call,) = [u for u in mapped(d).units if u.item == "s5"]
    assert (call.check, call.values) == ("summary-order", {"median": "6"})


@pytest.mark.parametrize("drop, missing", [(("n",), ("n",)), (("maximum",), ("maximum",)),
                                           (("n", "minimum"), ("minimum", "n"))])
def test_sd_range_without_its_required_inputs_is_not_mapped(drop, missing):
    # sd-range needs sd, minimum, maximum and n; it is a unit once an SD is
    # printed with a minimum or maximum.
    d = raw()
    for f in drop:
        d["summaries"][3][f] = []
    (unit,) = [u for u in mapped(d).units if u.item == "s4" and u.check == "sd-range"]
    assert isinstance(unit, Unmapped)
    assert (unit.reason, unit.fields) == ("missing-input", missing)


def test_a_measure_that_cannot_be_read_is_an_input_error():
    # "1,234" alone may be a thousands separator or a decimal comma: never
    # guessed. The document is table1.xml with s6's maximum printed so.
    xml = (FIXTURES / "jats" / "table1.xml").read_text().replace("12 (3–30)", "12 (3–1,234)")
    d = raw()
    d["summaries"][5]["maximum"][0]["text"] = "1,234"
    (unit,) = map_record(verify(PaperRecord.model_validate(d), parse_jats(xml.encode()))).units[-1:]
    assert isinstance(unit, Unmapped)
    assert (unit.item, unit.check, unit.reason, unit.fields) == ("s6", "summary-order", "input-error", ("maximum",))


# --- The runner and the corpus summary ------------------------------------------------------

import shutil  # noqa: E402

from dtacheck.pipeline.runner import run_corpus  # noqa: E402


def zero():
    return {"papers": 0, "summaries": 0, "calls": 0}


def units(n: int):
    return {"papers": 1, "summaries": n, "calls": n}


@pytest.fixture
def corpus(tmp_path):
    records, papers = tmp_path / "records", tmp_path / "papers"
    records.mkdir()
    papers.mkdir()
    shutil.copy(FIXTURES / "records" / "table1.json", records)
    shutil.copy(FIXTURES / "jats" / "table1.xml", papers / "PMC0000067.xml")
    return records, papers, tmp_path / "out"


def test_corpus_summary_counts_summary_order(corpus):
    s = run_corpus(*corpus)["checks"]["summary-order"]
    no_tier = {"infeasible": zero(), "unusual_rounding": zero(), "feasible": zero(), "not_checkable": zero()}
    assert s == {
        "declaration_source": "none or rule",
        "present": None, "extracted_not_present": None,
        "extraction_failures": {"absent": 0, "no-such-target": 0, "image-table": 0, "duplicate": 0,
                                "not-a-scale": 0},
        "extracted": units(6),
        "not_mapped": {"input-error": zero(), "occurrences-differ": zero(),
                       "depends-on-occurrence": zero()},
        "variant_groups": {"agree": zero(), "depends-on-occurrence": zero()},
        "mapped": units(6),
        "input_errors": zero(),
        "results": units(6),
        "checked": units(6),
        "tiers": {**no_tier, "feasible": units(5), "infeasible": units(1)},  # s5: median 6 below min 8
        "notes": {},
        "flags": units(1),
        "rules": {}, "not_declared_by": {"not-stated": units(6)},  # no limit is stated for any
    }


def test_corpus_summary_counts_sd_range(corpus):
    s = run_corpus(*corpus)["checks"]["sd-range"]
    assert s["extracted"] == units(2)
    assert s["variant_groups"] == {"agree": units(1), "depends-on-occurrence": zero()}  # s3: 6.5 / 6.6
    assert s["mapped"] == units(2)
    assert s["tiers"]["infeasible"] == units(1) and s["tiers"]["feasible"] == units(1)
    assert s["flags"] == units(1)
    assert "scale" not in s  # no proportion field: nothing to count


def test_per_paper_results(corpus):
    _, _, out = corpus
    run_corpus(*corpus)
    doc = json.loads((out / "table1.json").read_text())
    assert [(r["item"], r["check"], r["tier"]) for r in doc["results"]] == [
        ("s1", "summary-order", "feasible"),
        ("s2", "summary-order", "feasible"),
        ("s3", "summary-order", "feasible"),
        ("s3", "sd-range", "infeasible"),
        ("s4", "summary-order", "feasible"),
        ("s4", "sd-range", "feasible"),
        ("s5", "summary-order", "infeasible"),
        ("s6", "summary-order", "feasible"),
    ]
    s3 = doc["results"][3]
    assert s3["inputs"]["sd"] == "6.5" and s3["declaration_source"] == "none"
    differ = s3["occurrences_differ"]
    assert (differ["field"], differ["reported"], differ["reported_because"]) == ("sd", 1, "table cell")
    assert [(v["value"], v["tier"]) for v in differ["variants"]] == [("6.5", "infeasible"), ("6.6", "infeasible")]
    assert doc["results"][6]["sources"] == {"minimum": ["t1[5,1]"], "median": ["t1[5,1]"], "maximum": ["t1[5,1]"]}
    assert "framing" in doc
    # s1's median, min and max are each printed twice and agree; s3's SD disagrees.
    agreement = doc["occurrence_agreement"]
    assert (agreement["several"], agreement["agree"], agreement["disagree"]) == (8, 7, 1)
    assert [(d["item"], d["field"]) for d in agreement["disagreements"]] == [("s3", "sd")]


def test_present_from_the_inventory(corpus, tmp_path):
    # An invented stored inventory: Table 1 prints a five-number summary
    # (table form), and no SD with its range.
    from dtacheck.extract.inventory import QUANTITIES, STATEMENTS
    from dtacheck.pipeline.inventory import Inventory

    forms = {"summary_order": "table"}
    inv = Inventory.model_validate({
        "document": "PMC0000067", "tables": {"markup": ["t1"], "image": []}, "supplements": [], "figures": [],
        "quantities": {q: {"form": forms.get(q, "absent")} for q in QUANTITIES},
        "statements": {s: [] for s in STATEMENTS},
        "llm": {"key": {"model": "test:fake", "prompt_sha": "p", "document_sha": "d"}, "request": {},
                "model_reported": None, "cached": True},
    })
    stored = tmp_path / "inventory"
    stored.mkdir()
    (stored / "PMC0000067.json").write_text(inv.model_dump_json())
    checks = run_corpus(*corpus, inventory=stored)["checks"]
    assert checks["sd-or-se"]["present"] == checks["grim"]["present"] == {"papers": 0}
    assert checks["summary-order"]["present"] == {"papers": 1}
    assert checks["sd-range"]["present"] == {"papers": 0}
