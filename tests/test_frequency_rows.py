"""Frequency rows through the pipeline (issue #49, rules 1 and 2):
`grim-percentage`, declaration source rule.

A **frequency row** is one category of one variable in one group, printed
as a count with its percentage ("Women, n (%) | 45 (30.0)"). The invented
paper (tests/fixtures/jats/frequencies.xml, record
tests/fixtures/records/frequencies.json; ADR 0010) holds the examples
agreed on issue #49. Table 1: cases n = 150, controls n = 100, so the
whole sample is 250. Each d below must give the printed percentage as
count/d (worked in tests/test_grim_percentage_count.py):

- f1, f3 Women, Men (cases): 45 (30.0) and 105 (70.9). 45 + 105 = 150:
  nobody is missing (rule 2), so the denominator is 150 (or a total).
  45/150 = 30.0%: FEASIBLE. 105/150 = 70.0%; row total 165: 63.6%; whole
  sample 250: 42%; the controls' 60 and 100 are below 105: INFEASIBLE.
- f2, f4 (controls): 40/100 = 40.0%, 60/100 = 60.0%: FEASIBLE.
- f5 Smoker (cases): 45 (31.2): 45/144 = 31.25%, 6 missing: FEASIBLE.
- f7 Diabetes (cases): 45 (29.0) needs 155: above 150, and neither the
  row total (45 + 30 = 75) nor the whole sample (250): INFEASIBLE. Its
  percentage is printed in the text too, and agrees.
- f9 Fever (cases): 60/150 = 40.0%: FEASIBLE. It is the row that shows the
  column's percentages are of its n (150) for f1; f1 does for the others.
- f11 Family history (cases): 45/144 (31.2), its own denominator printed:
  FEASIBLE.
- f6, f8, f10, f12 (controls): 20, 30, 25 and 12 out of 100: FEASIBLE.
- f13, f14 (Table 2, sites of lesions): 120 (57.1) and 90 (42.9) are
  shares of 210 lesions, not of the 150 cases: not declared.
- f15 Calcified: 28.6% without its count: not declared.
"""

import json
from pathlib import Path

import pytest

from dtacheck.adapters.jats import parse_jats
from dtacheck.schema.provenance import verify
from dtacheck.schema.record import PaperRecord

FIXTURES = Path(__file__).parent / "fixtures"


def raw() -> dict:
    return json.loads((FIXTURES / "records" / "frequencies.json").read_text())


def record(d: dict | None = None) -> PaperRecord:
    return PaperRecord.model_validate(raw() if d is None else d)


def document():
    return parse_jats((FIXTURES / "jats" / "frequencies.xml").read_bytes())


# --- Schema and provenance -------------------------------------------------------------------

def test_frequency_rows_round_trip_and_verify():
    r = record()
    assert PaperRecord.model_validate_json(r.model_dump_json()) == r
    v = verify(r, document())
    assert v.failures == []
    assert [f.id for f in v.frequencies] == [f"f{k}" for k in range(1, 16)]
    assert list(v.frequencies[0].values()) == ["variable", "category", "count", "percentage", "n"]
    assert list(v.frequencies[10].values()) == ["variable", "count", "percentage", "n", "denominator"]


def test_failures_are_counted_as_for_every_field():
    d = raw()
    d["frequencies"][0]["count"][0]["text"] = "54"
    d["frequencies"][0]["percentage_scale"][0]["text"] = "Cases"  # states no percent
    v = verify(record(d), document())
    assert [(f.item, f.field, f.reason) for f in v.failures] == [
        ("f1", "count", "absent"), ("f1", "percentage_scale", "not-a-scale")]


def test_ids_are_unique_across_every_list():
    from pydantic import ValidationError
    d = raw()
    d["tests"] = [{"id": "f1"}]
    with pytest.raises(ValidationError, match="unique"):
        PaperRecord.model_validate(d)


def test_a_verified_cell_keeps_what_the_table_says_around_it():
    # The rules read these words themselves, not the model's account of them.
    v = verify(record(), document())
    women, scale = v.frequencies[0].count[0], v.frequencies[0].percentage_scale[0]
    assert women.context == "45 (30.0)" and scale.context == "Cases (n = 150), n (%)"
    assert women.around.column_headers == ("Cases (n = 150), n (%)",)
    assert women.around.row_labels == ("Women",)
    assert women.around.headings == ((1, "Sex"),)
    assert women.around.notes == ("Characteristics of the participants.",)
    text = v.frequencies[6].percentage[1]
    assert text.context.startswith("Diabetes was") and text.around is None


# --- The mapper (the rules' own tests: tests/test_rules.py) ------------------------------------

from dtacheck.pipeline.mapper import Call, map_record  # noqa: E402


def test_one_call_per_declared_row():
    units = {u.item: u for u in map_record(verify(record(), document())).units}
    assert list(units) == [f"f{k}" for k in range(1, 16)]
    # 85 = 45 + 40, the row total; 250 = 150 + 100, the whole sample.
    assert units["f1"].values == {"percentage": "30.0%", "count": 45, "n": 150, "denominators": [85, 250],
                                  "binary_data": True}
    assert units["f7"].values == {"percentage": "29.0%", "count": 45, "max_n": 150, "denominators": [250],
                                  "binary_data": True}
    assert units["f7"].declaration_source == "rule" and units["f7"].scales == {"percentage": "stated"}
    assert units["f7"].label == ("f7 | percentage: t1[5,1], r1 | percentage_scale: t1[0,1] | count: t1[5,1]"
                                 " | n: t1[0,1]")
    assert {k: units[k].not_declared.blocker for k in units if not isinstance(units[k], Call)} == {
        "f13": "other-denominator", "f14": "other-denominator", "f15": "no-count"}


def test_a_small_percentage_without_its_sign_is_an_input_error_as_everywhere():
    # 1 (0.7) under "n (%)": 0.7% or a proportion, never guessed (#66).
    xml = (FIXTURES / "jats" / "frequencies.xml").read_text().replace("45 (29.0)", "1 (0.7)")
    d = raw()
    d["frequencies"][6].update(count=[{**d["frequencies"][6]["count"][0], "text": "1"}],
                               percentage=[{**d["frequencies"][6]["percentage"][0], "text": "0.7"}])
    (u,) = [u for u in map_record(verify(record(d), parse_jats(xml.encode()))).units if u.item == "f7"]
    assert (u.reason, u.scale) == ("input-error", True)


# --- The runner and the corpus summary ------------------------------------------------------

import shutil  # noqa: E402

from dtacheck.pipeline.runner import run_corpus  # noqa: E402


def units(rows: int):
    return {"papers": 1 if rows else 0, "frequencies": rows, "calls": rows}


@pytest.fixture
def corpus(tmp_path):
    records, papers = tmp_path / "records", tmp_path / "papers"
    records.mkdir()
    papers.mkdir()
    shutil.copy(FIXTURES / "records" / "frequencies.json", records)
    shutil.copy(FIXTURES / "jats" / "frequencies.xml", papers / "PMC0000049.xml")
    return records, papers, tmp_path / "out"


def test_corpus_summary_counts_grim_percentage(corpus):
    s = run_corpus(*corpus)["checks"]["grim-percentage"]
    assert s == {
        "declaration_source": "rule",
        "present": None, "extracted_not_present": None,
        "extraction_failures": {"absent": 0, "no-such-target": 0, "image-table": 0, "duplicate": 0,
                                "not-a-scale": 0},
        "extracted": units(15),
        "not_mapped": {"input-error": units(0), "occurrences-differ": units(0), "not-declared": units(3),
                       "depends-on-occurrence": units(0)},
        "variant_groups": {"agree": units(0), "depends-on-occurrence": units(0)},
        "mapped": units(12),
        "input_errors": units(0),
        "results": units(12),
        "checked": units(12),
        "tiers": {"infeasible": units(2), "unusual_rounding": units(0), "feasible": units(10),
                  "not_checkable": units(0)},
        "notes": {},
        "flags": units(2),
        "rules": {"n-percent": units(8), "n-percent-complete": units(4)},
        "not_declared_by": {"other-denominator": units(2), "no-count": units(1)},
        "scale": {"values": {"sign": 0, "stated": 12, "guess": 0}, "input_errors": units(0),
                  "scale-not-covering": {"papers": 0, "frequencies": 0, "occurrences": 0}},
    }


def test_per_paper_results(corpus):
    _, _, out = corpus
    run_corpus(*corpus)
    doc = json.loads((out / "frequencies.json").read_text())
    assert [r["item"] for r in doc["results"] if r["tier"] == "infeasible"] == ["f3", "f7"]
    f3 = next(r for r in doc["results"] if r["item"] == "f3")
    assert f3["declaration_source"] == "rule"
    assert f3["declaration"] == {
        "rule": "n-percent-complete",
        "places": {"n (%)": ["t1[0,1]"], "cell": ["t1[3,1]"], "n": ["t1[0,1]"],
                   "n confirmed by": ["t1[2,1]", "t1[6,1]"], "categories adding up to n": ["t1[2,1]", "t1[3,1]"]}}
    assert doc["not_mapped"][2] == {
        "item": "f15", "check": "grim-percentage", "metric": None, "reason": "not-declared", "fields": [],
        "detail": "the percentage is printed without its count", "rule": "n-percent", "blocker": "no-count"}
    # f7's and f8's percentages are each printed twice, and agree.
    agreement = doc["occurrence_agreement"]
    assert (agreement["several"], agreement["agree"]) == (2, 2)


def test_present_from_the_inventory(corpus, tmp_path):
    from dtacheck.extract.inventory import QUANTITIES, STATEMENTS
    from dtacheck.pipeline.inventory import Inventory
    inv = Inventory.model_validate({
        "document": "PMC0000049", "tables": {"markup": ["t1", "t2"], "image": []}, "supplements": [], "figures": [],
        "quantities": {q: {"form": "table" if q == "counts_with_percentages" else "absent"} for q in QUANTITIES},
        "statements": {s: [] for s in STATEMENTS},
        "llm": {"key": {"model": "test:fake", "prompt_sha": "p", "document_sha": "d"}, "request": {},
                "model_reported": None, "cached": True}})
    (tmp_path / "inventory").mkdir()
    (tmp_path / "inventory" / "PMC0000049.json").write_text(inv.model_dump_json())
    s = run_corpus(*corpus, inventory=tmp_path / "inventory")
    assert s["checks"]["grim-percentage"]["present"] == {"papers": 1}
