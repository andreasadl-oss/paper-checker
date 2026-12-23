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
