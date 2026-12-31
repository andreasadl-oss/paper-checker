"""The percent scale as an extracted fact (issue #66; docs/paper-record.md,
"The stated scale").

A header "Sensitivity (%)", or a caption "Values are percentages", states
that a field's values are percentages. The paper record lists each such
place under `<field>_scale`, checked by the provenance check like any
value. The mapper then decides each value's scale by (1) its own `%` sign,
(2) a verified stated scale, (3) the old guess from the values. A value
below 1 without its own "%" under a stated percent is an input error: a
proportion or a small percentage, not guessed (decided 2026-12-23).

The fixture is invented (ADR 0010): tests/fixtures/jats/stated_scale.xml.

    t1 (site A)  row 0: Site | TP | FP | FN | TN | Sensitivity (%) | Prevalence (%)
                 row 1: A    | 43 | 248| 7  | 5952| 86.0           | 0.8 (input error)
    t2 (site B)  caption "... Values are percentages."; headers without "%",
                 row 1 the same numbers
    t3 (site C)  no scale stated anywhere; row 1 the same numbers
    t4 (site D)  row 0: Site | Sensitivity (%) | 95% CI
                 row 1: D    | 0.86 (input error) | 73.3–94.2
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
from dtacheck.pipeline.mapper import where
from dtacheck.pipeline.read import agree, decided, most_precise, scale_contradicted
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


# A value printed without its own "%" and at most 1, under a stated percent,
# is an **input error** (#66, decided 2026-12-23; 1 itself 2026-12-31), alone or not: it could be
# a proportion or a small percentage, and is never resolved. A value
# above 1 under "%" is a percentage; a value with its own sign is read by it.
@pytest.mark.parametrize("values, stated, contradicts", [
    (["0.86"], [True], True),                         # "0.86" alone under "Sensitivity (%)"
    (["0.8"], [True], True),                          # "0.8" alone under "Prevalence (%)"
    (["86"], [True], False),                          # 86%
    (["0.86%"], [True], False),                       # its own sign: 0.86%
    (["0.8", "0.8%"], [True, False], True),           # even where another place agrees as stated
    (["0.86", "86%"], [True, False], True),           # or fits it only as a proportion
    (["0.86", "87%"], [True, False], True),
    (["0.86"], [False], False),                       # nothing stated: the guess reads it
    (["86.0", "86%"], [True, False], False),          # above 1: a percentage
    (["1"], [True], True),                            # all of them, or 1%
    (["1.00"], [True], True),
    (["1.1"], [True], False),
])
def test_scale_contradiction(values, stated, contradicts):
    assert scale_contradicted(values, stated) is contradicts


@pytest.mark.parametrize("value, on_scale", [("86", "86%"), ("0.86%", "0.86%")])
def test_a_value_under_a_stated_percent_is_read_as_a_percentage(value, on_scale):
    # "86" under "Sensitivity (%)" -> 86%; "0.86%" keeps its own sign: 0.86%.
    assert decided([value], [True]) == [on_scale]


# --- The mapper -----------------------------------------------------------------------------
# tests/fixtures/pipeline/stated_scale.json: one comparison per site, each
# with its counts (TP 43, FP 248, FN 7, TN 5952) in its table, except D
# (only the sensitivity) and E (counts and sensitivity in r3).

RECORD = Path(__file__).parent / "fixtures" / "pipeline" / "stated_scale.json"


def mapped():
    from dtacheck.pipeline.mapper import map_record

    verified = verify(PaperRecord.model_validate_json(RECORD.read_text()), doc())
    assert verified.failures == []
    return {u.item: u for u in map_record(verified).units}


COUNTS = {"tp": 43, "fp": 248, "fn": 7, "tn": 5952}


def test_a_small_value_under_a_percent_header_is_an_input_error():
    # Site A. Prevalence "0.8" under "Prevalence (%)", alone: 0.8% or a
    # proportion 0.8 (80%)? Not guessed (#66, decided 2026-12-23): an input
    # error on the scale, though the sensitivity ("86.0" under "Sensitivity
    # (%)": 86.0%) and specificity ("96.0%") are read.
    unit = mapped()["site-a"]
    assert (unit.check, unit.reason, unit.fields, unit.scale) == ("two-by-two", "input-error", ("prevalence",), True)
    assert "'0.8' at t1[1,6] (stated %)" in unit.detail


def test_a_lone_small_value_under_a_percent_header_is_an_input_error():
    # Site D's table only: "0.86" under "Sensitivity (%)", printed nowhere
    # else. 0.86% or 86%? Not guessed: an input error on the scale.
    unit, _ = map_one({
        "id": "site-d",
        "sensitivity": at("0.86", cell("t4", 1, 1)),
        "sensitivity_scale": at("%", cell("t4", 0, 1)),
        "n_total": at("6250", text("m1")),
    })
    assert (unit.reason, unit.fields, unit.scale) == ("input-error", ("sensitivity",), True)
    assert "could be a proportion or a small percentage" in unit.detail


def test_a_scale_stated_in_the_caption_covers_the_table():
    # Site B: the same cells, headers without "%", caption "Values are
    # percentages." The record names only the sensitivity: "86.0" -> 86.0%.
    call = mapped()["site-b"]
    assert call.values == {"sensitivity": "86.0%", **COUNTS}
    assert call.percent is False
    assert call.scales == {"sensitivity": "stated"}
    assert call.label == (
        "site-b | sensitivity: t2[1,5] | sensitivity_scale: t2 caption | "
        "tp: t2[1,1] | fp: t2[1,2] | fn: t2[1,3] | tn: t2[1,4]"
    )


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
    # Site D: "0.86" under "Sensitivity (%)" is below 1, so an input error,
    # whatever the text's "86%" says (it fits 0.86 only as a proportion).
    unit = mapped()["site-d"]
    assert (unit.reason, unit.fields, unit.scale) == ("input-error", ("sensitivity",), True)
    assert "'0.86' at t4[1,1] (stated %), '86%' at r2" in unit.detail


# --- Which values a header's scale covers (#66, 2026-12-20) --------------------------------
# A header cell's scale covers a value cell only if the header is above it
# in the same column (spans included) or is the row label (column 0) of
# the same row. A caption's or table footnote's scale covers the whole
# table. A scale that covers none of its field's values is not applied:
# each value falls back to its sign, then the guess, and the mapper lists
# the scale as not covering (`scale-not-covering`), never an extraction
# failure.
#
#   t5 (site F)  row 0: Site | TP | FP | FN | TN | Test positive, n (%) | Sensitivity
#                row 1: F    | 43 | 248| 7  | 5952| 291 (4.7)            | 0.86
#   t6 (site G)  row 0: Site (2 rows) | Accuracy (%) (over cols 1-2)
#                row 1:               | Test V | Test W
#                row 2: G             | 95.2   | 0.9
#   t7           row 0: Measure       | Site H | Site I
#                row 1: Prevalence, % | 0.8    | 1.2
#                row 2: Sensitivity   | 0.86   | 0.90
#   t8 (site J)  row 0: Site | Measure       | Value
#                row 1: J    | Test positive | n (%)      (a body cell, no header)
#                row 2: J    | Sensitivity   | 0.86
#   t9 (site K)  row 0: Site | Measure       | Test V
#                row 1: K    | Prevalence, % | 0.8        (row label in column 1)
#                row 2: K    | Sensitivity   | 0.86
#   m1  "... 6250 patients at each."  (n_total for G to K)

def map_one(comparison: dict):
    from dtacheck.pipeline.mapper import map_record

    verified = verify(record(comparison), doc())
    assert verified.failures == []
    mapped = map_record(verified)
    (unit,) = mapped.units
    return unit, mapped


def test_a_percent_header_over_another_column_does_not_apply():
    # Site F: the "%" of "Test positive, n (%)" (character 18) is named as
    # sensitivity's scale, but that header is over column 5, not the
    # sensitivity's column 6. "0.86" stays bare: the guess reads it as a
    # proportion (at most 1), 86%, not 0.86%.
    unit, mapped = map_one({
        "id": "site-f",
        "sensitivity": at("0.86", cell("t5", 1, 6)),
        "sensitivity_scale": at("%", cell("t5", 0, 5)),
        **{f: at(v, cell("t5", 1, k)) for k, (f, v) in enumerate(
            [("tp", "43"), ("fp", "248"), ("fn", "7"), ("tn", "5952")], 1)},
    })
    assert unit.values == {"sensitivity": "0.86", **COUNTS}
    assert unit.percent is False
    assert unit.scales == {"sensitivity": "guess"}
    assert "sensitivity_scale" not in unit.label
    assert [(c, f, where(p)) for c, f, p in mapped.scale_not_covering] == [("site-f", "sensitivity", "t5[0,5]")]


def test_a_spanning_percent_header_applies_to_both_sub_columns():
    # Site G: "Accuracy (%)" spans columns 1 and 2 of row 0, above the
    # sub-headers "Test V" and "Test W". Under column 1, "95.2" is 95.2% by
    # the header. Under column 2 (the pointer names the header's second slot:
    # the same spanning cell), "0.9" is covered too, so below 1 under "%": an
    # input error on the scale (not 90% by the guess, as if uncovered).
    unit, mapped = map_one({
        "id": "test-v",
        "accuracy": at("95.2", cell("t6", 2, 1)),
        "accuracy_scale": at("%", cell("t6", 0, 1)),
        "n_total": at("6250", text("m1")),
    })
    assert unit.values == {"n_total": 6250, "accuracy": "95.2%"}
    assert unit.scales == {"accuracy": "stated"}
    assert "accuracy_scale: t6[0,1]" in unit.label
    assert mapped.scale_not_covering == ()
    unit, mapped = map_one({
        "id": "test-w",
        "accuracy": at("0.9", cell("t6", 2, 2)),
        "accuracy_scale": at("%", cell("t6", 0, 2)),
        "n_total": at("6250", text("m1")),
    })
    assert (unit.reason, unit.fields, unit.scale) == ("input-error", ("accuracy",), True)
    assert mapped.scale_not_covering == ()


def test_a_row_label_percent_applies_across_its_row():
    # Row label "Prevalence, %" (the "%" is character 12): "1.2" at site I
    # (column 2) is 1.2%, not a guess; "0.8" at site H (column 1) is covered
    # too, so below 1 under "%": an input error (not 80% by the guess).
    unit, mapped = map_one({
        "id": "site-i",
        "prevalence": at("1.2", cell("t7", 1, 2)),
        "prevalence_scale": at("%", cell("t7", 1, 0)),
        "n_total": at("6250", text("m1")),
    })
    assert unit.values == {"n_total": 6250, "prevalence": "1.2%"}
    assert unit.scales == {"prevalence": "stated"}
    assert mapped.scale_not_covering == ()
    unit, mapped = map_one({
        "id": "site-h",
        "prevalence": at("0.8", cell("t7", 1, 1)),
        "prevalence_scale": at("%", cell("t7", 1, 0)),
        "n_total": at("6250", text("m1")),
    })
    assert (unit.reason, unit.fields, unit.scale) == ("input-error", ("prevalence",), True)
    assert mapped.scale_not_covering == ()


def test_a_row_label_percent_does_not_apply_to_another_row():
    # The same "%" named as the scale of the sensitivity "0.90" one row
    # below: not its row label. The guess reads 0.90 as a proportion.
    unit, mapped = map_one({
        "id": "site-i",
        "sensitivity": at("0.90", cell("t7", 2, 2)),
        "sensitivity_scale": at("%", cell("t7", 1, 0)),
        "n_total": at("6250", text("m1")),
    })
    assert unit.values == {"n_total": 6250, "sensitivity": "0.90"}
    assert (unit.percent, unit.scales) == (False, {"sensitivity": "guess"})
    assert [(f, where(p)) for _, f, p in mapped.scale_not_covering] == [("sensitivity", "t7[1,0]")]


def test_a_percent_in_a_body_cell_above_is_no_header_and_does_not_apply():
    # Site J: "n (%)" (the "%" is character 3) sits above the sensitivity in
    # its column, but in the body, not a header. "0.86" stays bare: the
    # guess reads it as a proportion, 86%, not 0.86%.
    unit, mapped = map_one({
        "id": "site-j",
        "sensitivity": at("0.86", cell("t8", 2, 2)),
        "sensitivity_scale": at("%", cell("t8", 1, 2)),
        "n_total": at("6250", text("m1")),
    })
    assert unit.values == {"n_total": 6250, "sensitivity": "0.86"}
    assert (unit.percent, unit.scales) == (False, {"sensitivity": "guess"})
    assert [(f, where(p)) for _, f, p in mapped.scale_not_covering] == [("sensitivity", "t8[1,2]")]


def test_a_row_label_percent_in_a_second_label_column_applies_across_its_row():
    # Site K: columns 0 (Site) and 1 (Measure) both hold labels, no numbers;
    # "Prevalence, %" in column 1 is the row label of the "0.8" beside it,
    # so covers it: below 1 under "%", an input error (not 80% by the guess).
    unit, mapped = map_one({
        "id": "site-k",
        "prevalence": at("0.8", cell("t9", 1, 2)),
        "prevalence_scale": at("%", cell("t9", 1, 1)),
        "n_total": at("6250", text("m1")),
    })
    assert (unit.reason, unit.fields, unit.scale) == ("input-error", ("prevalence",), True)
    assert mapped.scale_not_covering == ()


# --- The corpus summary ---------------------------------------------------------------------
# The record above as a one-paper corpus. two-by-two, every call made:
#   site-b: sensitivity stated
#   site-e: sensitivity guess
# -> sign 0, stated 1, guess 1. Input errors on the scale: site-a ("0.8"
# under "Prevalence (%)"), site-c (the guess cannot read 86.0 and 0.8) and
# site-d ("0.86" under "Sensitivity (%)"): 3 units.
# sens-spec-ci: no CI in the record, nothing. The two calls fit:
# 43/50 = 86.0%: FEASIBLE each.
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
        "values": {"sign": 0, "stated": 1, "guess": 1},
        "input_errors": {"papers": 1, "comparisons": 3, "calls": 3},
        "scale-not-covering": {"papers": 0, "comparisons": 0, "occurrences": 0},
    }
    assert two_by_two["not_mapped"]["input-error"] == {"papers": 1, "comparisons": 3, "calls": 3}
    assert two_by_two["tiers"]["feasible"] == {"papers": 1, "comparisons": 2, "calls": 2}
    assert summary["checks"]["sens-spec-ci"]["scale"] == {
        "values": {"sign": 0, "stated": 0, "guess": 0},
        "input_errors": {"papers": 0, "comparisons": 0, "calls": 0},
        "scale-not-covering": {"papers": 0, "comparisons": 0, "occurrences": 0},
    }
    agreement = summary["occurrence_agreement"]
    assert (agreement["several"], agreement["agree"], agreement["disagree"]) == (2, 1, 1)


def test_summary_counts_a_scale_not_covering_apart_from_extraction_failures(tmp_path):
    # One paper, site F: the "n (%)" header named as the sensitivity's
    # scale, not covering. One scale not covering, in one comparison; it is
    # no extraction failure, and the sensitivity is a guess.
    import json

    from dtacheck.pipeline.runner import run_corpus

    site_f = {
        "id": "site-f",
        "sensitivity": at("0.86", cell("t5", 1, 6)),
        "sensitivity_scale": at("%", cell("t5", 0, 5)),
        **{f: at(v, cell("t5", 1, k)) for k, (f, v) in enumerate(
            [("tp", "43"), ("fp", "248"), ("fn", "7"), ("tn", "5952")], 1)},
    }
    records, papers, out = tmp_path / "records", tmp_path / "papers", tmp_path / "out"
    records.mkdir()
    papers.mkdir()
    (records / "paper.json").write_text(record(site_f).model_dump_json())
    (papers / "PMC0000066.xml").write_bytes(FIXTURE.read_bytes())
    summary = run_corpus(records, papers, out)
    assert summary["extraction_failures"]["occurrences"] == 0
    scale = summary["checks"]["two-by-two"]["scale"]
    assert scale["values"] == {"sign": 0, "stated": 0, "guess": 1}
    assert scale["scale-not-covering"] == {"papers": 1, "comparisons": 1, "occurrences": 1}
    # sens-spec-ci takes the sensitivity too (with its CI).
    assert summary["checks"]["sens-spec-ci"]["scale"]["scale-not-covering"]["occurrences"] == 1
    paper = json.loads((out / "paper.json").read_text())
    assert paper["scale_not_covering"] == [{"item": "site-f", "field": "sensitivity", "place": "t5[0,5]"}]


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


# --- A stated "%" beside the value (#66, decided 2026-12-23) --------------------------------
# A verified "%" for the field in the same row as its value that does not
# cover it: whether it is about the value is not sure, so a value without
# its own "%" is an input error on the scale, not left to the guess. Here
# the "%" stands in column 1, which prints a digit ("CA 19-9") and so is no
# label column:
#
#   row 0: Marker | Measure             | Value  | Again
#   row 1: A      | Sensitivity, %      | 0.86   | 86%
#   row 2: A      | Specificity         | 0.90   |
#   row 3: B      | CA 19-9, %          | 86.0   |

def beside(value, row=1, col=2, scale=(1, 1), **more):
    from dtacheck.pipeline.mapper import map_record

    rows = [("Marker", "Measure", "Value", "Again"), ("A", "Sensitivity, %", "0.86", "86%"),
            ("A", "Specificity", "0.90", ""), ("B", "CA 19-9, %", "86.0", "")]
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows[1:])
    xml = (f"<article><body><sec id='s1'><p id='p1'>100 patients.</p><table-wrap id='t1'><caption><p>Values in percent.</p></caption><table><thead><tr>"
           f"{''.join(f'<th>{c}</th>' for c in rows[0])}</tr></thead><tbody>{body}</tbody></table></table-wrap></sec></body></article>")
    document = parse_jats(xml.encode(), source="b.xml")
    assert document.table("t1").label_columns() == 1
    record = PaperRecord.model_validate({"document": document.id, "comparisons": [{
        "id": "c1", "n_total": [at("100", text("p1"))[0]], "sensitivity": at(value, cell("t1", row, col)),
        "sensitivity_scale": at("%", cell("t1", *scale)), **more}]})  # the caption only where a test names it
    verified = verify(record, document)
    assert verified.failures == []
    (unit,) = map_record(verified).units
    return unit


def test_a_percent_beside_the_value_that_does_not_cover_it_is_an_input_error():
    unit = beside("0.86")
    assert (unit.reason, unit.fields, unit.scale) == ("input-error", ("sensitivity",), True)
    assert "'0.86' at t1[1,2]" in unit.detail and "t1[1,1]" in unit.detail


def test_a_value_with_its_own_percent_is_read_by_it():
    assert beside("86%", col=3).values["sensitivity"] == "86%"


def test_a_percent_in_another_row_still_falls_back_to_the_guess():
    call = beside("0.90", row=2)
    assert (call.values["sensitivity"], call.scales) == ("0.90", {"sensitivity": "guess"})


def test_another_stated_scale_that_covers_the_value_settles_it():
    # The caption states a percent for the whole table: "86.0" is 86.0%.
    call = beside("86.0", row=3, scale=(3, 1), sensitivity_scale=at("%", cell("t1", 3, 1)) + at("percent", caption("t1")))
    assert (call.values["sensitivity"], call.scales) == ("86.0%", {"sensitivity": "stated"})


def test_a_percent_beside_a_frequency_rows_percentage_is_an_input_error_too():
    # The same rule for the other field with a stated scale: "30.0" with "n (%)"
    # in the next column of its row, which no label or header states.
    from dtacheck.pipeline.mapper import map_record

    xml = ("<article><body><sec id='s1'><table-wrap id='t1'><table><thead><tr><th>Sex</th><th>Cases</th><th>Unit</th></tr>"
           "</thead><tbody><tr><td>Women</td><td>45 (30.0)</td><td>n (%)</td></tr></tbody></table></table-wrap></sec></body></article>")
    document = parse_jats(xml.encode(), source="b.xml")
    record = PaperRecord.model_validate({"document": document.id, "comparisons": [], "frequency_tables": [{
        "id": "f1", "table": "t1", "label": at("n (%)", cell("t1", 1, 2)),
        "groups": [{"count_col": 1, "percentage_col": 1}], "variables": [{"rows": [1]}]}]})
    (unit,) = map_record(verify(record, document)).units
    assert (unit.reason, unit.fields, unit.scale) == ("input-error", ("percentage",), True)
