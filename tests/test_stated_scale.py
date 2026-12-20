"""The percent scale as an extracted fact (issue #66; docs/paper-record.md,
"The stated scale").

A header "Sensitivity (%)", or a caption "Values are percentages", states
that a field's values are percentages. The paper record lists each such
place under `<field>_scale`, checked by the provenance check like any
value. The mapper then decides each value's scale by (1) its own `%` sign,
(2) a verified stated scale, (3) the old guess from the values.

The fixture is invented (ADR 0010): tests/fixtures/jats/stated_scale.xml.

    t1 (site A)  row 0: Site | TP | FP | FN | TN | Sensitivity (%) | Prevalence (%)
                 row 1: A    | 43 | 248| 7  | 5952| 86.0           | 0.8
    t2 (site B)  caption "... Values are percentages."; headers without "%",
                 row 1 the same numbers
    t3 (site C)  no scale stated anywhere; row 1 the same numbers
    t4 (site D)  row 0: Site | Sensitivity (%) | 95% CI
                 row 1: D    | 0.86            | 73.3–94.2
    r1  "At site A the sensitivity was 0.86 and the specificity 96.0%."
    r2  "At site D the sensitivity was 86%."
    r3  "At site E, test V found 43 of 50 patients with the condition
         (sensitivity 86.0) and 5952 of 6200 without."

Each site: n_pos 43 + 7 = 50, n_neg 248 + 5952 = 6200, n 6250;
prevalence 50/6250 = 0.8%, sensitivity 43/50 = 86.0%, specificity
5952/6200 = 96.0%. Every expected value below is worked out by hand.
"""

from pathlib import Path

import pytest

from dtacheck.adapters.jats import parse_jats
from dtacheck.pipeline.read import agree, most_precise, scale_contradicted
from dtacheck.schema.provenance import verify
from dtacheck.schema.record import PaperRecord

FIXTURE = Path(__file__).parent / "fixtures" / "jats" / "stated_scale.xml"


def doc():
    return parse_jats(FIXTURE.read_bytes(), source=FIXTURE.name)


def cell(table: str, row: int, col: int) -> dict:
    return {"kind": "cell", "table": table, "row": row, "col": col}


def text(paragraph: str) -> dict:
    return {"kind": "text", "paragraph": paragraph}


def caption(table: str) -> dict:
    return {"kind": "caption", "table": table}


def at(printed: str, source: dict) -> list[dict]:
    return [{"text": printed, "source": source}]


def record(*comparisons: dict) -> PaperRecord:
    return PaperRecord.model_validate({"document": "PMC0000066", "comparisons": list(comparisons)})


# --- The provenance check on a stated scale -------------------------------------------------

def test_a_scale_in_the_header_cell_is_kept_with_its_span():
    # "Sensitivity (%)": the "%" is character 13 (S=0 ... space=11, "("=12).
    verified = verify(record({"id": "c1", "sensitivity_scale": at("%", cell("t1", 0, 5))}), doc())
    assert verified.failures == []
    (scale,) = verified.comparisons[0].sensitivity_scale
    assert (scale.start, scale.end, scale.found) == (13, 14, "%")


def test_a_scale_in_the_caption_is_kept():
    # t2's caption: "Test V against culture at site B. Values are percentages."
    verified = verify(record({"id": "c1", "prevalence_scale": at("percentages", caption("t2"))}), doc())
    assert verified.failures == []
    assert verified.comparisons[0].prevalence_scale[0].found == "percentages"


@pytest.mark.parametrize("printed, source, reason", [
    ("%", cell("t1", 0, 1), "absent"),           # the "TP" header: the wrong cell
    ("%", cell("t4", 0, 2), "absent"),           # "95% CI": a "%" right after a digit is a value's sign
    ("Sensitivity", cell("t1", 0, 5), "not-a-scale"),  # printed there, but states no scale
    ("%", cell("t9", 0, 5), "no-such-target"),
])
def test_a_scale_not_where_it_points_or_not_a_scale_is_dropped(printed, source, reason):
    verified = verify(record({"id": "c1", "sensitivity_scale": at(printed, source)}), doc())
    assert verified.comparisons[0].sensitivity_scale == []
    assert [(f.field, f.reason) for f in verified.failures] == [("sensitivity_scale", reason)]


# --- Agreement on the decided scale ---------------------------------------------------------
# `stated[k]`: occurrence k is covered by a verified stated percent. It is
# then read as a percentage, as if printed with "%"; the guess (all above 1
# -> percentages, all at most 1 -> proportions) reads only the values with
# neither a sign nor a stated scale.

@pytest.mark.parametrize("values, stated, verdict", [
    # "86" under a "%" header is [85.5, 86.5]%; "0.86" alone in the text is a
    # proportion, [0.855, 0.865] = [85.5, 86.5]%: the same interval, agree.
    (["86", "0.86"], [True, False], "agree"),
    (["86", "0.86"], [False, False], "undecidable"),  # nothing stated: the old rule
    # "0.86" under "%" is [0.855, 0.865]%; "86%" is [85.5, 86.5]%: disagree.
    (["0.86", "86%"], [True, False], "disagree"),
    # "0.8" under "Prevalence (%)" and "0.8%" in the text: both [0.75, 0.85]%.
    (["0.8", "0.8%"], [True, False], "agree"),
])
def test_agree_on_the_stated_scale(values, stated, verdict):
    assert agree(values, "proportion", stated) == verdict


def test_most_precise_on_the_stated_scale():
    # "86.0" under "%": [85.95, 86.05]%, width 0.1 points; "0.86" a
    # proportion, [85.5, 86.5]%, width 1 point: the header cell's is narrower.
    assert most_precise(["0.86", "86.0"], "proportion", [False, True], stated=[False, True]) == 1
    # "86" under "%" (width 1 point) and "0.861" (width 0.1 points): the text's.
    assert most_precise(["86", "0.861"], "proportion", [True, False], stated=[True, False]) == 1


# A stated percent **contradicts** the other places when reading it as a
# percentage makes the field's occurrences disagree, while reading its value
# (at most 1) as a proportion would make them agree: the "%" fits the value
# only as a proportion. A lone value under "%" never contradicts: "0.8" under
# "Prevalence (%)" is 0.8%.
@pytest.mark.parametrize("values, stated, contradicts", [
    (["0.8"], [True], False),                         # a lone small percentage
    (["0.8", "0.8%"], [True, False], False),          # agrees as stated
    (["0.86", "86.0"], [True, True], True),           # 0.86% vs 86.0%; as a proportion 0.86 fits 86.0%
    (["0.86", "86%"], [True, False], True),           # the same against a sign
    # As a proportion "0.86" is [85.5, 86.5]%, "87%" [86.5, 87.5]%: they only
    # touch, so they disagree either way: a plain disagreement (variants), not
    # a contradiction.
    (["0.86", "87%"], [True, False], False),
    (["86.0", "86%"], [True, False], False),          # above 1: no proportion reading
])
def test_scale_contradiction(values, stated, contradicts):
    assert scale_contradicted(values, stated) is contradicts


# --- The mapper -----------------------------------------------------------------------------
# tests/fixtures/pipeline/stated_scale.json: one comparison per site, each
# with its counts (TP 43, FP 248, FN 7, TN 5952) in its table, except D
# (only the sensitivity) and E (counts and sensitivity in r3).

RECORD = Path(__file__).parent / "fixtures" / "pipeline" / "stated_scale.json"


def mapped():
    from dtacheck.pipeline.mapper import map_record

    verified = verify(PaperRecord.model_validate_json(RECORD.read_text()), doc())
    assert verified.failures == []
    return {u.comparison: u for u in map_record(verified).units}


COUNTS = {"tp": 43, "fp": 248, "fn": 7, "tn": 5952}


def test_a_small_value_under_a_percent_header_is_a_percentage():
    # Site A. Sensitivity: "86.0" under "Sensitivity (%)" is 86.0%, [85.95,
    # 86.05]; "0.86" in r1 has no stated scale and is alone, so a proportion,
    # [85.5, 86.5]%: they agree, and 86.0 is the more precise. Specificity
    # "96.0%" has its sign. Prevalence "0.8" under "Prevalence (%)": 0.8%,
    # not 80%. Every proportion is a percentage by its sign or the header, so
    # none is left for the guess: percent = false.
    call = mapped()["site-a"]
    assert call.check == "two-by-two"
    assert call.values == {"sensitivity": "86.0%", "specificity": "96.0%", "prevalence": "0.8%", **COUNTS}
    assert call.percent is False
    assert call.scales == {"sensitivity": "stated", "specificity": "sign", "prevalence": "stated"}
    assert call.label == (
        "site-a | sensitivity: t1[1,5], r1 | sensitivity_scale: t1[0,5] | specificity: r1 | "
        "prevalence: t1[1,6] | prevalence_scale: t1[0,6] | tp: t1[1,1] | fp: t1[1,2] | fn: t1[1,3] | tn: t1[1,4]"
    )


def test_a_scale_stated_in_the_caption_covers_the_table():
    # Site B: the same cells, headers without "%", caption "Values are percentages."
    call = mapped()["site-b"]
    assert call.values == {"sensitivity": "86.0%", "prevalence": "0.8%", **COUNTS}
    assert call.percent is False
    assert call.scales == {"sensitivity": "stated", "prevalence": "stated"}
    assert "sensitivity_scale: t2 caption" in call.label


def test_with_no_stated_scale_the_guess_still_applies():
    # Site C: "86.0" is above 1 and "0.8" at most 1, both bare and stated
    # nowhere: no one scale reads them, an input error, on the scale.
    unit = mapped()["site-c"]
    assert (unit.reason, unit.fields, unit.scale) == ("input-error", ("sensitivity", "prevalence"), True)
    # Site E: "86.0" alone, bare, above 1: a percentage by the guess.
    call = mapped()["site-e"]
    assert call.values == {"n_pos": 50, "n_neg": 6200, "sensitivity": "86.0", "tp": 43, "tn": 5952}
    assert call.percent is True
    assert call.scales == {"sensitivity": "guess"}


def test_a_stated_percent_that_contradicts_is_an_input_error():
    # Site D: "0.86" under "Sensitivity (%)" (0.86%) and "86%" in r2 disagree,
    # but 0.86 as a proportion is 86%: the "%" contradicts. Never resolved.
    unit = mapped()["site-d"]
    assert (unit.reason, unit.fields, unit.scale) == ("input-error", ("sensitivity",), True)
    assert "contradicts" in unit.detail


# --- The corpus summary ---------------------------------------------------------------------
# The record above as a one-paper corpus. two-by-two, every call made:
#   site-a: sensitivity stated, specificity sign, prevalence stated
#   site-b: sensitivity stated, prevalence stated
#   site-e: sensitivity guess
# -> sign 1, stated 4, guess 1. Input errors on the scale: site-c (the guess
# cannot read 86.0 and 0.8) and site-d (a contradiction): 2 units.
# sens-spec-ci: no CI in the record, nothing. The three calls fit:
# 43/50 = 86.0%, 5952/6200 = 96.0%, 50/6250 = 0.8%: FEASIBLE each.
# Agreement (experimental): sensitivity printed twice at site-a (86.0% and
# 0.86: agree) and at site-d (0.86% and 86%: disagree).

def test_summary_counts_how_the_scale_was_decided(tmp_path):
    import shutil

    from dtacheck.pipeline.runner import run_corpus

    records, papers = tmp_path / "records", tmp_path / "papers"
    records.mkdir()
    papers.mkdir()
    shutil.copy(RECORD, records)
    shutil.copy(FIXTURE, papers / "PMC0000066.xml")
    summary = run_corpus(records, papers, tmp_path / "out")
    two_by_two = summary["checks"]["two-by-two"]
    assert two_by_two["scale"] == {
        "values": {"sign": 1, "stated": 4, "guess": 1},
        "input_errors": {"papers": 1, "comparisons": 2, "calls": 2},
    }
    assert two_by_two["not_mapped"]["input-error"] == {"papers": 1, "comparisons": 2, "calls": 2}
    assert two_by_two["tiers"]["feasible"] == {"papers": 1, "comparisons": 3, "calls": 3}
    assert summary["checks"]["sens-spec-ci"]["scale"] == {
        "values": {"sign": 0, "stated": 0, "guess": 0},
        "input_errors": {"papers": 0, "comparisons": 0, "calls": 0},
    }
    agreement = summary["occurrence_agreement"]
    assert (agreement["several"], agreement["agree"], agreement["disagree"]) == (2, 1, 1)


# --- What the model is shown and asked ------------------------------------------------------

def test_render_shows_the_percent_header_where_the_pointer_expects_it():
    from dtacheck.extract import render

    shown = render(doc())
    # t1[0,5] is the cell a sensitivity_scale pointer names: row 0, col 5.
    assert ("row 0 (header): [col 0] Site | [col 1] TP | [col 2] FP | [col 3] FN | [col 4] TN | "
            "[col 5] Sensitivity (%) | [col 6] Prevalence (%)") in shown
    assert "CAPTION: Test V against culture at site B. Values are percentages." in shown


def test_the_prompt_asks_for_a_stated_scale_with_its_place():
    from dtacheck.extract.prompt import INSTRUCTIONS, ExtractionOutput

    comparison = ExtractionOutput.model_json_schema()["$defs"]["Comparison_Printed_"]["properties"]
    assert "sensitivity_scale" in comparison and "prevalence_ci_upper_scale" in comparison
    assert "sensitivity_scale" in INSTRUCTIONS
