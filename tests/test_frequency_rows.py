"""Frequency rows through the pipeline (issue #49, rules 1 and 2):
`grim-percentage`, declaration source rule.

A **frequency row** is one category of one variable in one group, printed
as a count with its percentage ("Women, n (%) | 45 (30.0)"). The extractor
returns one **frequency table** per table (which columns are groups, which
rows are categories); code reads the cells. The invented paper (tests/fixtures/jats/frequencies.xml, record
tests/fixtures/records/frequencies.json; ADR 0010) holds the examples
agreed on issue #49. Table 1: cases n = 150, controls n = 100, so the
whole sample is 250. Each d below must give the printed percentage as
count/d (worked in tests/test_grim_percentage_count.py). Table 1 is entry
f1, Table 2 f2; F below names each row by its number here:

- f1, f3 Women, Men (cases): 45 (30.0) and 105 (70.9). 45 + 105 = 150:
  nobody is missing (rule 2), so the denominator is 150 (or a total).
  45/150 = 30.0%: FEASIBLE. 105/150 = 70.0%; row total 165: 63.6%; whole
  sample 250: 42%; the controls' 60 and 100 are below 105: INFEASIBLE.
- f2, f4 (controls): 40/100 = 40.0%, 60/100 = 60.0%: FEASIBLE.
- f5 Smoker (cases): 45 (31.2): 45/144 = 31.25%, 6 missing: FEASIBLE.
- f7 Diabetes (cases): 45 (29.0) needs 155: above 150, and neither the
  row total (45 + 30 = 75) nor the whole sample (250): INFEASIBLE.
- f9 Fever (cases): 60/150 = 40.0%: FEASIBLE. It is the row that shows the
  column's percentages are of its n (150) for f1; f1 does for the others.
- f11 Family history (cases): 45/144 (31.2), its own denominator printed:
  FEASIBLE.
- f6, f8, f10, f12 (controls): 20, 30, 25 and 12 out of 100: FEASIBLE.
- f13, f14 (Table 2, sites of lesions): 120 (57.1) and 90 (42.9) are
  shares of 210 lesions, not of the 150 cases: not declared.
- Calcified (Table 2): 28.6% without its count: no row, only counted.
"""

import json
from pathlib import Path

import pytest

from dtacheck.adapters.jats import parse_jats
from dtacheck.schema.provenance import verify
from dtacheck.schema.record import PaperRecord

FIXTURES = Path(__file__).parent / "fixtures"
# "f1" ... "f14" -> the row's id: its table's entry and its count's cell.
F = {f"f{k}": id for k, id in enumerate(
    [*(f"f1[{r},{c}]" for r in range(2, 8) for c in (1, 2)), "f2[1,1]", "f2[2,1]"], 1)}


def raw() -> dict:
    return json.loads((FIXTURES / "records" / "frequencies.json").read_text())


def record(d: dict | None = None) -> PaperRecord:
    return PaperRecord.model_validate(raw() if d is None else d)


def document():
    return parse_jats((FIXTURES / "jats" / "frequencies.xml").read_bytes())


# --- Schema and provenance -------------------------------------------------------------------

def test_a_table_round_trips_and_its_cells_are_read():
    r = record()
    assert PaperRecord.model_validate_json(r.model_dump_json()) == r
    v = verify(r, document())
    assert v.failures == []
    assert [f.id for f in v.frequencies] == list(F.values())
    women, history = v.frequencies[0], v.frequencies[10]
    assert {k: [o.found for o in occ] for k, occ in women.values().items()} == {
        "variable": ["Sex"], "category": ["Women"], "count": ["45"], "percentage": ["30.0"], "n": ["150"]}
    assert [q.value[0].found for q in women.qualifiers] == ["Cases"]
    # A yes/no variable has no category; 45/144 prints its own denominator.
    assert {k: [o.found for o in occ] for k, occ in history.values().items()} == {
        "variable": ["Family history"], "count": ["45"], "percentage": ["31.2"], "n": ["150"], "denominator": ["144"]}
    # Each cell read is a value found at its place, as an extractor's would be.
    cell = document().table("t1").cell(7, 1).text
    assert [cell[o.start:o.end] for o in (*history.count, *history.denominator, *history.percentage)] == ["45", "144", "31.2"]
    assert [(c.item, c.text, c.source.row) for c in v.no_pair] == [("f2", "28.6%", 3)]


def test_failures_are_counted_as_for_every_field():
    d = raw()
    t = d["frequency_tables"][0]
    t["groups"][0]["n"][0]["text"] = "15"
    t["label"][0]["text"] = "Cases"  # states no percent
    t["variables"][0]["name"][0]["text"] = "Gender"
    v = verify(record(d), document())
    assert [(f.item, f.field, f.reason) for f in v.failures] == [
        ("f1", "label", "not-a-scale"), ("f1", "groups[0].n", "absent"), ("f1", "variables[0].name", "absent")]


def test_a_row_or_column_that_does_not_exist_or_is_named_twice_is_a_failure():
    def failures(change):
        d = raw()
        change(d["frequency_tables"][0])
        v = verify(record(d), document())
        return [(f.field, f.reason, f.source.row, f.source.col) for f in v.failures], [f.id for f in v.frequencies]

    def rows(t):
        t["variables"][1]["rows"] = [4, 8, 2]  # t1 has rows 0 to 7; row 2 is "Women"
    assert failures(rows) == ([("variables[1].rows[1]", "no-such-target", 8, 0),
                               ("variables[1].rows[2]", "duplicate", 2, 0)], list(F.values()))

    # Without the controls' column a row total is unknown: nothing is read.
    def column(t):
        t["groups"][1].update(count_col=3, percentage_col=3)
    assert failures(column) == ([("groups[1].count_col", "no-such-target", 0, 3),
                                 ("groups[1].percentage_col", "no-such-target", 0, 3)], ["f2[1,1]", "f2[2,1]"])

    def twice(t):
        t["groups"][1].update(count_col=1, percentage_col=1)
    found, ids = failures(twice)
    assert found == [("groups[1].count_col", "duplicate", 0, 1)] and "f1[2,1]" in ids and "f1[2,2]" not in ids

    def no_table(t):
        t["table"], t["label"], t["groups"], t["variables"] = "t9", [], [], []
    assert failures(no_table)[0] == [("table", "no-such-target", 0, 0)]


def test_a_cell_named_by_two_entries_is_read_once():
    d = raw()
    d["frequency_tables"].append({**d["frequency_tables"][1], "id": "f3"})
    v = verify(record(d), document())
    assert [f.id for f in v.frequencies] == list(F.values())
    assert [(f.item, f.field, f.reason) for f in v.failures] == [
        ("f3", "variables[0].rows[0]", "duplicate"), ("f3", "variables[0].rows[1]", "duplicate")]


def read_cell(text, label="n (%)"):
    """(count, denominator, percentage) of the one row read from a cell, or None."""
    xml = (f"<article><body><sec id='s1'><table-wrap id='t1'><caption><p>{label}</p></caption><table><thead><tr><th>A</th>"
           f"<th>B</th></tr></thead><tbody><tr><td>Fever</td><td>{text}</td></tr></tbody></table></table-wrap></sec></body></article>")
    r = PaperRecord.model_validate({"document": "a.xml", "comparisons": [], "frequency_tables": [{
        "id": "f1", "table": "t1", "label": [{"text": label, "source": {"kind": "caption", "table": "t1"}}],
        "groups": [{"count_col": 1, "percentage_col": 1}], "variables": [{"rows": [1]}]}]})
    v = verify(r, parse_jats(xml.encode(), source="a.xml"))
    assert len(v.no_pair) + len(v.frequencies) == 1 and not v.failures
    return next(((f.count[0].text, *(o.text for o in f.denominator), f.percentage[0].text) for f in v.frequencies), None)


@pytest.mark.parametrize("text, read", [
    ("45 (30.0)", ("45", "30.0")), ("45 (30.0%)", ("45", "30.0%")), ("45 [30 %]", ("45", "30 %")),
    ("45/144 (31.2)", ("45", "144", "31.2")), ("45 of 144 (31.2)", ("45", "144", "31.2")), ("45, 30.0%", ("45", "30.0%")),
    ("1,234 (30,5)", ("1,234", "30,5")), ("45(30·0)", ("45", "30·0")), ("45 (30.0) *", ("45", "30.0")),
    # No count with a percentage: a mean with its SD, a blank, a range, a
    # fraction alone, one number alone, a bound.
    ("12.3 (4.5)", None), ("–", None), ("", None), ("45 (30–40)", None), ("45/144", None), ("45, 50", None),
    ("28.6%", None), ("45", None), ("1 (&lt;1)", None), ("-3 (4.5)", None),
])
def test_what_a_cell_prints(text, read):
    assert read_cell(text) == read


def test_the_label_says_which_comes_first():
    assert read_cell("30.0 (45)", "% (n)") == ("45", "30.0")
    assert read_cell("40 (60)", "% (n)") == ("60", "40")
    assert read_cell("40 (60)", "n (%)") == ("40", "60")
    assert read_cell("30.0 (45)", "n (%)") is None


def test_a_cell_over_two_rows_or_groups_is_of_neither():
    xml = """<article><body><sec id='s1'><table-wrap id='t1'><caption><p>n (%)</p></caption><table>
    <thead><tr><th>Sex</th><th>Level</th><th>Cases</th><th>Controls</th></tr></thead><tbody>
    <tr><td rowspan='2'>Sex</td><td>Women</td><td colspan='2'>45 (30.0)</td></tr>
    <tr><td>Men</td><td>60 (40.0)</td><td>50 (50.0)</td></tr></tbody></table></table-wrap></sec></body></article>"""
    r = PaperRecord.model_validate({"document": "a.xml", "comparisons": [], "frequency_tables": [{
        "id": "f1", "table": "t1", "groups": [{"count_col": c, "percentage_col": c} for c in (2, 3)],
        "variables": [{"name": [{"text": "Sex", "source": {"kind": "cell", "table": "t1", "row": 1, "col": 0}}],
                       "rows": [1, 2]}]}]})
    v = verify(r, parse_jats(xml.encode(), source="a.xml"))
    # The name spans both rows, so "Men" alone is the category.
    assert [(f.id, [o.found for o in f.category]) for f in v.frequencies] == [("f1[2,2]", ["Men"]), ("f1[2,3]", ["Men"])]
    assert [(c.source.row, c.source.col) for c in v.no_pair] == [(1, 2), (1, 3)]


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


# --- The mapper (the rules' own tests: tests/test_rules.py) ------------------------------------

from dtacheck.pipeline.mapper import Call, map_record  # noqa: E402


def test_one_call_per_declared_row():
    units = {u.item: u for u in map_record(verify(record(), document())).units}
    assert list(units) == list(F.values())
    units = {k: units[id] for k, id in F.items()}
    # 85 = 45 + 40, the row total; 250 = 150 + 100, the whole sample.
    assert units["f1"].values == {"percentage": "30.0%", "count": 45, "n": 150, "denominators": [85, 250],
                                  "binary_data": True}
    assert units["f7"].values == {"percentage": "29.0%", "count": 45, "max_n": 150, "denominators": [250],
                                  "binary_data": True}
    assert units["f7"].declaration_source == "rule" and units["f7"].scales == {"percentage": "stated"}
    assert units["f7"].label == ("f1[5,1] | percentage: t1[5,1] | percentage_scale: t1[0,1] | count: t1[5,1]"
                                 " | n: t1[0,1]")
    assert {k: units[k].not_declared.blocker for k in units if not isinstance(units[k], Call)} == {
        "f13": "other-denominator", "f14": "other-denominator"}


def test_a_small_percentage_without_its_sign_that_may_be_a_proportion_is_an_input_error():
    # 2 (0.1) under "n (%)": 2/20 = 0.1, so a proportion is possible (#66).
    xml = (FIXTURES / "jats" / "frequencies.xml").read_text().replace("45 (29.0)", "2 (0.1)")
    (u,) = [u for u in map_record(verify(record(), parse_jats(xml.encode()))).units if u.item == F["f7"]]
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
        "extracted": units(14),
        "not_mapped": {"input-error": units(0), "occurrences-differ": units(0), "not-declared": units(2),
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
        "not_declared_by": {"other-denominator": units(2)},
        "cells_without_pair": {"papers": 1, "cells": 1},
        "scale": {"values": {"sign": 0, "stated": 12, "guess": 0}, "input_errors": units(0),
                  "scale-not-covering": {"papers": 0, "frequency_tables": 0, "occurrences": 0}},
    }


def test_per_paper_results(corpus):
    _, _, out = corpus
    run_corpus(*corpus)
    doc = json.loads((out / "frequencies.json").read_text())
    assert [r["item"] for r in doc["results"] if r["tier"] == "infeasible"] == [F["f3"], F["f7"]]
    f3 = next(r for r in doc["results"] if r["item"] == F["f3"])
    assert f3["declaration_source"] == "rule"
    assert f3["declaration"] == {
        "rule": "n-percent-complete",
        "places": {"n (%)": ["t1[0,1]"], "cell": ["t1[3,1]"], "n": ["t1[0,1]"],
                   "n confirmed by": ["t1[2,1]", "t1[6,1]"], "categories adding up to n": ["t1[2,1]", "t1[3,1]"]}}
    assert {k: doc["not_mapped"][1][k] for k in ("item", "reason", "rule", "blocker")} == {
        "item": "f2[2,1]", "reason": "not-declared", "rule": "n-percent", "blocker": "other-denominator"}
    assert doc["cells_without_pair"] == [{"item": "f2", "text": "28.6%", "place": "t2[3,1]"}]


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
