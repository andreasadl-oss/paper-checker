"""The inventory (issue #47): what each paper contains, apart from
extraction and from whether anything is checked.

Mechanical where the JATS structure tells (tables as images, supplements,
figures by label and caption: a ROC curve with no LLM call and no image);
the quantities and statements from a separate LLM call with its own
prompt, faked here with pydantic-ai's `FunctionModel`. Every document is
invented (tests/fixtures/jats/, ADR 0010).

inventory.xml (PMC0000470), by hand: Table 1 (t1) is markup, Table 2 (t2)
only an image; one supplement (sup1, .xlsx); Figure 1 (f2) a STARD flow
diagram, Figure 2 (f1) a "Receiver operating characteristic curve",
Figure 3 (f3) a scatter plot, Figure 4 (f4) a Bland–Altman plot (other).
Sensitivity and specificity are printed only in paragraph r1; the Q
score's range "ranges from 0 to 20" in m1.
"""

import json
import shutil
from pathlib import Path

import pytest

from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

import invented
from dtacheck.adapters.jats import parse_jats
from dtacheck.pipeline.inventory import Inventory, run_inventory, take_inventory
from dtacheck.pipeline.runner import summarise as summarise_runs

FIXTURES = Path(__file__).parent / "fixtures"


def document(name: str):
    path = FIXTURES / "jats" / name
    return parse_jats(path.read_bytes(), source=path.name)


class Canned:
    """A fake model answering every request with `output`, counting the
    calls and keeping the last prompt."""

    def __init__(self, output: dict, name: str = "canned"):
        self.output = output
        self.calls = 0
        self.prompt = ""
        self.model = FunctionModel(self.answer, model_name=name)

    def answer(self, messages, info: AgentInfo) -> ModelResponse:
        self.calls += 1
        self.prompt = "\n".join([str(getattr(m, "instructions", "") or "") for m in messages]
                                + [str(getattr(p, "content", "")) for m in messages for p in m.parts])
        if info.output_tools:
            return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, self.output)])
        return ModelResponse(parts=[TextPart(json.dumps(self.output))])


NOTHING: dict = {}


def test_tables_supplements_and_figures_are_listed_from_the_structure(tmp_path):
    inv = take_inventory(document("inventory.xml"), model=Canned(NOTHING).model, cache_dir=tmp_path)

    assert inv.document == "PMC0000470"
    assert inv.tables.markup == ["t1"]
    assert inv.tables.image == ["t2"]
    assert [(s.id, s.file_type) for s in inv.supplements] == [("sup1", "xlsx")]
    assert [(f.id, f.kinds) for f in inv.figures] == [
        ("f2", ["flow-diagram"]), ("f1", ["roc"]), ("f3", ["scatter"]), ("f4", ["other"]),
    ]
    assert inv.roc_curve


def text(paragraph: str, printed: str) -> dict:
    return {"text": printed, "source": {"kind": "text", "paragraph": paragraph}}


ANSWER = {
    "sens_spec": [text("r1", "86%"), text("r1", "90%")],
    "group_sizes": [text("r1", "50")],
    "two_by_two": [text("r1", "43")],  # not printed in r1: dropped
    "scale_range": [text("m1", "ranges from 0 to 20")],
    "integer_scoring": [text("m1", "each scored 0, 1 or 2")],
    "image_tables": [{"id": "t2", "quantities": ["sens_spec", "sens_spec_ci"]},
                     {"id": "t1", "quantities": ["two_by_two"]}],  # t1 is markup: dropped
    "supplements": [{"id": "sup1", "quantities": ["two_by_two"]}],
}


def test_the_form_of_each_quantity_is_decided_in_code_from_the_places_that_pass(tmp_path):
    inv = take_inventory(document("inventory.xml"), model=Canned(ANSWER).model, cache_dir=tmp_path)

    forms = {q: e.form for q, e in inv.quantities.items()}
    # sens_spec: printed in r1 (text), and named by the image table t2: text comes first.
    # sens_spec_ci: only in t2's caption: image. two_by_two: its r1 place fails, so only
    # the supplement: supplement. auc: the model named nothing (the figure caption's
    # "0.91" is not asked of the inventory unless the model points to it): absent.
    assert forms == {"two_by_two": "supplement", "sens_spec": "text", "sens_spec_ci": "image",
                     "group_sizes": "text", "auc": "absent", "summary_order": "absent", "sd_range": "absent",
                     **dict.fromkeys(TEST_QUANTITIES, "absent"), "regression": "absent",
                     "counts_with_percentages": "absent", "mean_sd": "absent",
                     "cutoff_tables": "absent"}
    assert [p.found for p in inv.quantities["sens_spec"].places] == ["86%", "90%"]
    assert inv.quantities["sens_spec"].image_tables == ["t2"]
    assert inv.quantities["two_by_two"].supplements == ["sup1"]
    assert [(f.item, f.text, f.reason) for f in inv.failures] == [
        ("image_tables", "t1", "not-an-image-table"), ("two_by_two", "43", "absent"),
    ]
    assert {s: [p.found for p in ps] for s, ps in inv.statements.items()} == {
        "scale_range": ["ranges from 0 to 20"], "integer_scoring": ["each scored 0, 1 or 2"],
        "eligibility_limits": [],
    }


def test_a_place_in_a_cell_is_table_form(tmp_path):
    answer = {"group_sizes": [text("r1", "50")],
              "two_by_two": [{"text": "54", "source": {"kind": "cell", "table": "t1", "row": 1, "col": 1}}]}
    inv = take_inventory(document("inventory.xml"), model=Canned(answer).model, cache_dir=tmp_path)

    assert inv.quantities["two_by_two"].form == "table"
    assert inv.quantities["group_sizes"].form == "text"


def test_table_1_summaries_are_quantities_of_their_own(tmp_path):
    # Issue #67: a five-number summary (any two of min, Q1, median, Q3, max)
    # for summary-order, and an SD printed with its range for sd-range. In
    # table1.xml, "34.0 (28.0–40.0)" is a median (IQR); "15.0 (6.5)" a mean
    # (SD) whose range "10–20" is printed in the row below and in r2.
    def cell(row: int, col: int, printed: str) -> dict:
        return {"text": printed, "source": {"kind": "cell", "table": "t1", "row": row, "col": col}}

    answer = {"summary_order": [cell(1, 1, "34.0")],
              "sd_range": [cell(3, 1, "6.5"), text("r2", "the SD among cases was 6.6")]}
    inv = take_inventory(document("table1.xml"), model=Canned(answer).model, cache_dir=tmp_path)
    assert inv.quantities["summary_order"].form == "table"
    assert [p.found for p in inv.quantities["sd_range"].places] == ["6.5", "the SD among cases was 6.6"]
    assert inv.printed("sd_range") is True and inv.printed("auc") is False


# The test statistics' quantities (#68), one per check, as the check is named.
TEST_QUANTITIES = ("independent_t", "paired_t", "one_way_anova", "chi_squared", "f_to_p", "z_or_q", "statistic_to_p")


def test_test_statistics_are_quantities_of_their_own(tmp_path):
    # Issue #68: in tests.xml, Table 1 prints both groups' mean (SD) and a
    # p, with t(58) in r1 (independent_t); r3 prints F(2, 57) and its p
    # (f_to_p); r5 a Z and its p (z_or_q).
    answer = {"independent_t": [{"text": "2060.10", "source": {"kind": "cell", "table": "t1", "row": 1, "col": 1}}],
              "f_to_p": [text("r3", "F(2, 57) = 0.3716")], "z_or_q": [text("r5", "Z = 1.80")]}
    inv = take_inventory(document("tests.xml"), model=Canned(answer).model, cache_dir=tmp_path)
    assert {q: inv.quantities[q].form for q in TEST_QUANTITIES} == {
        "independent_t": "table", "paired_t": "absent", "one_way_anova": "absent", "chi_squared": "absent",
        "f_to_p": "text", "z_or_q": "text", "statistic_to_p": "absent"}


def test_regression_rows_are_a_quantity_of_their_own(tmp_path):
    # Issue #69: in regression.xml, Table 1 prints B, SE, t and p per row;
    # r2 prints a B with its SE, Wald and p.
    answer = {"regression": [text("r2", "B = 0.693"),
                             {"text": "0.52", "source": {"kind": "cell", "table": "t1", "row": 1, "col": 1}}]}
    inv = take_inventory(document("regression.xml"), model=Canned(answer).model, cache_dir=tmp_path)
    assert inv.quantities["regression"].form == "table"
    assert [p.found for p in inv.quantities["regression"].places] == ["B = 0.693", "0.52"]
    assert inv.printed("regression") is True


def test_counts_with_percentages_are_a_quantity_of_their_own(tmp_path):
    # Issue #49: frequencies.xml prints "45 (30.0)" under "Cases (n = 150), n (%)".
    answer = {"counts_with_percentages": [{"text": "45 (30.0)", "source": {"kind": "cell", "table": "t1", "row": 2, "col": 1}}]}
    inv = take_inventory(document("frequencies.xml"), model=Canned(answer).model, cache_dir=tmp_path)
    assert inv.quantities["counts_with_percentages"].form == "table"
    # What only the rules read is not stored with an inventory's places.
    (place,) = inv.quantities["counts_with_percentages"].places
    assert place.context is None and place.around is None


def test_cutoff_tables_and_eligibility_limits(tmp_path):
    # Issue #47: cutoff_subgroup.xml's Table 2 prints a sensitivity per
    # cutoff; "each scored 0, 1 or 2" stands in for any statement's place.
    doc = document("cutoff_subgroup.xml")
    cell = doc.table("t2").cell(1, 1)
    answer = {"cutoff_tables": [{"text": cell.text, "source": {"kind": "cell", "table": "t2", "row": 1, "col": 1}}]}
    inv = take_inventory(doc, model=Canned(answer).model, cache_dir=tmp_path)
    assert inv.quantities["cutoff_tables"].form == "table"
    stated = {"eligibility_limits": [text("m1", "each scored 0, 1 or 2")]}
    inv = take_inventory(document("inventory.xml"), model=Canned(stated).model, cache_dir=tmp_path)
    assert [p.found for p in inv.statements["eligibility_limits"]] == ["each scored 0, 1 or 2"]


def test_a_quantity_printed_only_in_the_abstract_is_present(tmp_path):
    # Issue #56: render.xml's abstract (a1) prints "90%", the body does not.
    inv = take_inventory(document("render.xml"), model=Canned({"sens_spec": [text("a1", "90%")]}).model, cache_dir=tmp_path)
    assert inv.quantities["sens_spec"].form == "text" and inv.printed("sens_spec")
    assert inv.quantities["sens_spec"].places[0].abstract


def test_a_roc_curve_without_printed_values_is_counted_only_without_2x2_cells_and_sens_spec(tmp_path):
    doc = document("inventory.xml")
    without = take_inventory(doc, model=Canned({"auc": [text("r1", "90")]}, name="a").model, cache_dir=tmp_path)
    with_sens = take_inventory(doc, model=Canned(ANSWER, name="b").model, cache_dir=tmp_path)
    only_image = take_inventory(doc, model=Canned({"image_tables": [{"id": "t2", "quantities": ["sens_spec"]}]},
                                                  name="c").model, cache_dir=tmp_path)

    assert without.roc_without_printed_values is True
    assert with_sens.roc_without_printed_values is False
    assert only_image.roc_without_printed_values is True  # an image table is not printed values
    no_roc = take_inventory(document("table_image.xml"), model=Canned(NOTHING).model, cache_dir=tmp_path)
    assert no_roc.roc_curve is False and no_roc.roc_without_printed_values is False


def test_a_schema_invalid_answer_leaves_quantities_unknown_not_absent(tmp_path):
    fake = Canned({"sens_spec": [{"text": "86%", "source": {"kind": "row", "paragraph": "r1"}}]})
    inv = take_inventory(document("inventory.xml"), model=fake.model, cache_dir=tmp_path)

    assert inv.quantities is None and inv.statements is None
    assert "sens_spec" in inv.llm.schema_error
    assert inv.roc_curve and inv.roc_without_printed_values is None  # the figures are still known
    again = take_inventory(document("inventory.xml"), model=fake.model, cache_dir=tmp_path)
    assert fake.calls == 1 and again.llm.cached


def test_the_inventory_call_is_its_own_prompt_cached_apart_from_extraction(tmp_path):
    from dtacheck.extract import cache_key as extraction_key
    from dtacheck.extract.inventory import INSTRUCTIONS

    fake = Canned(ANSWER)
    doc = document("inventory.xml")
    first = take_inventory(doc, model=fake.model, cache_dir=tmp_path)
    second = take_inventory(doc, model=fake.model, cache_dir=tmp_path)

    assert fake.calls == 1 and (first.llm.cached, second.llm.cached) == (False, True)
    assert second == first.model_copy(update={"llm": first.llm.model_copy(update={"cached": True})})
    assert first.llm.key.prompt_sha != extraction_key(doc, fake.model).prompt_sha
    assert INSTRUCTIONS in fake.prompt
    assert "SUPPLEMENT sup1 (Additional file 1), file type xlsx" in fake.prompt  # shown its caption
    assert "inv-f1" not in fake.prompt  # no figure image


def test_figure_kinds_from_label_and_caption():
    from dtacheck.adapters.jats import Figure
    from dtacheck.pipeline.inventory import figure_kinds

    def kinds(caption: str, label: str | None = None):
        return figure_kinds(Figure("f", label, caption, None))

    assert kinds("Summary ROC (SROC) curve of the pooled estimates") == ["roc"]
    assert kinds("SROC plot") == ["roc"]
    assert kinds("Receiver-operating characteristic curves") == ["roc"]
    assert kinds("Receiver operator characteristic analysis") == ["roc"]
    assert kinds("Patients in the Rochester cohort") == ["other"]  # no "ROC" word
    assert kinds("(A) ROC curve. (B) Scatter plot of score against age.") == ["roc", "scatter"]
    assert kinds("Flowchart of patient recruitment") == ["flow-diagram"]
    assert kinds("Study flow chart") == ["flow-diagram"]
    assert kinds("Box plot of the score", label="Figure 2") == ["other"]


# --- A corpus --------------------------------------------------------------------------------
#
# Three invented papers, one answer each (keyed on the document's title in the prompt):
# - inventory.xml (PMC0000470): ANSWER above. ROC figure, sens/spec in the text: a ROC
#   curve with printed values. One image table (t2), one supplement, failures 2.
# - figure.xml ("figure.xml", no PMCID): a "ROC curve" figure and nothing else printed: a
#   ROC curve without printed values.
# - table_image.xml: its answer fails the schema: quantities unknown; no ROC figure.

class ByDocument(Canned):
    def __init__(self, answers: dict[str, dict]):
        super().__init__({})
        self.answers = answers

    def answer(self, messages, info: AgentInfo) -> ModelResponse:
        prompt = "\n".join(str(getattr(p, "content", "")) for m in messages for p in m.parts)
        self.output = next(a for marker, a in self.answers.items() if marker in prompt)
        return super().answer(messages, info)


CORPUS_ANSWERS = {
    "An invented study of test Q": ANSWER,
    "Figure 1 shows the ROC curve": {},
    "The results are in Table 4": {"sens_spec": [{"text": "x", "source": {"kind": "nowhere"}}]},
}


@pytest.fixture
def papers(tmp_path):
    papers = tmp_path / "papers"
    papers.mkdir()
    shutil.copy(FIXTURES / "jats" / "inventory.xml", papers / "PMC0000470.xml")
    shutil.copy(FIXTURES / "jats" / "figure.xml", papers / "PMC0000471.xml")
    shutil.copy(FIXTURES / "jats" / "table_image.xml", papers / "PMC0000472.xml")
    return papers


def test_a_corpus_inventory_writes_one_file_per_paper_and_counts_them(papers, tmp_path):
    out = tmp_path / "inventory"
    summary = run_inventory(papers, out, model=ByDocument(CORPUS_ANSWERS).model, cache_dir=tmp_path / "cache")

    assert sorted(p.name for p in out.iterdir()) == ["PMC0000470.json", "PMC0000471.json",
                                                    "PMC0000472.json", "summary.json"]
    stored = Inventory.model_validate_json((out / "PMC0000470.json").read_text())
    assert stored.quantities["sens_spec"].form == "text"
    assert json.loads((out / "summary.json").read_text()) == summary
    assert summary == {
        "papers": 3,
        "unknown": 1,  # PMC0000472: the answer failed the schema
        "quantities": {  # papers per form, of the 2 known
            "two_by_two": {"table": 0, "text": 0, "image": 0, "supplement": 1, "absent": 1},
            "sens_spec": {"table": 0, "text": 1, "image": 0, "supplement": 0, "absent": 1},
            "sens_spec_ci": {"table": 0, "text": 0, "image": 1, "supplement": 0, "absent": 1},
            "group_sizes": {"table": 0, "text": 1, "image": 0, "supplement": 0, "absent": 1},
            "auc": {"table": 0, "text": 0, "image": 0, "supplement": 0, "absent": 2},
            "summary_order": {"table": 0, "text": 0, "image": 0, "supplement": 0, "absent": 2},
            "sd_range": {"table": 0, "text": 0, "image": 0, "supplement": 0, "absent": 2},
            **{q: {"table": 0, "text": 0, "image": 0, "supplement": 0, "absent": 2}
               for q in TEST_QUANTITIES + ("regression", "counts_with_percentages", "mean_sd", "cutoff_tables")},
        },
        "statements": {"scale_range": 1, "integer_scoring": 1, "eligibility_limits": 0},
        "figures": {"roc": 2, "scatter": 1, "flow-diagram": 1, "other": 1},
        "tables_as_images": 2,  # PMC0000470's t2, PMC0000472's t4
        "supplements": 1,
        "roc_curve": 2,
        "roc_without_printed_values": {"papers": 1, "unknown": 0},
        "failures": {"papers": 1, "places": 2,
                     "by_reason": {"absent": 1, "no-such-target": 0, "image-table": 0,
                                   "duplicate": 0, "not-a-scale": 0, "not-an-image-table": 1,
                                   "not-a-supplement": 0}},
    }


def test_the_inventory_entry_point(papers, tmp_path, capsys, monkeypatch):
    from dtacheck.pipeline import inventory

    fake = ByDocument(CORPUS_ANSWERS)
    monkeypatch.setattr(inventory, "_model", lambda name: fake.model)
    out = tmp_path / "inventory"
    assert inventory.main([str(papers), "--model", "test:fake", "--out", str(out),
                           "--cache", str(tmp_path / "cache")]) == 0
    assert (out / "summary.json").exists()
    printed = capsys.readouterr().out
    assert "3 papers" in printed and "ROC curve without printed values: 1" in printed


# --- Found in review (2026-12-31) -----------------------------------------------------------------

def test_a_statement_may_differ_in_capitals_a_value_may_not(tmp_path):
    # As in extraction: a quote of words is found whatever its capitals.
    doc = invented.document({"Methods": "Each item was scored 0 to 3. P was .05."})
    answer = {"integer_scoring": [text("p1", "each item was scored 0 to 3")], "statistic_to_p": [text("p1", "p was .05")]}
    inv = take_inventory(doc, model=Canned(answer).model, cache_dir=tmp_path)
    assert [p.found for p in inv.statements["integer_scoring"]] == ["Each item was scored 0 to 3"]
    assert [(f.item, f.reason) for f in inv.failures] == [("statistic_to_p", "absent")]


def test_an_inventory_stored_before_a_quantity_was_asked_is_refused_clearly(tmp_path):
    inv = take_inventory(document("inventory.xml"), model=Canned(NOTHING).model, cache_dir=tmp_path)
    old = inv.model_dump(mode="json")
    del old["quantities"]["cutoff_tables"]
    with pytest.raises(ValueError, match="cutoff_tables.*take the inventory again"):
        Inventory.model_validate(old)


def test_a_lone_median_is_no_miss_of_the_inventory(tmp_path):
    # The inventory asks for at least two of the five numbers.
    doc = invented.document({"Results": "Ages."}, [{"rows": [("", "Median"), ("Age", "34")]}])
    inv = take_inventory(doc, model=Canned(NOTHING).model, cache_dir=tmp_path)

    def missed(**values):
        s = summarise_runs([invented.run(doc2, summaries=[{"variable": "Age", **values}])], [], [inv])
        return s["checks"]["summary-order"]["extracted_not_present"]["papers"]

    doc2 = doc
    assert missed(median="34") == 0
    doc2 = invented.document({"Results": "Ages."}, [{"rows": [("", "Median", "Max"), ("Age", "34", "50")]}])
    assert missed(median="34", maximum="50") == 1
