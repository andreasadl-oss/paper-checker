"""Hand labels against an extraction (issue #51), on the practice paper.

Its answers (src/dtacheck/validation/practice/) hold 118 values, counted by
hand. Numbers: 14 + 12 + 4 for the three test results (2 group sizes, TP FN TN
FP, 2 metrics with 2 CI limits each, and the first a PPV and its prevalence; the third n, sensitivity, 2 limits),
3 + 3 + 4 + 3 for the descriptive rows, 9 for the table with percentages (2 groups
of n and 2 columns, 3 rows), 3 + 1 + 1 + 1 for the tests, 5 + 5 for the
regression rows: 68. Words: 8 + 7 + 7, 2 + 2 + 2 + 4, 5, 2 x 4 + 1, 2 x 2: 50.
Each test spoils a copy of the answers in one way and counts what it costs.
"""

import copy
import json
from pathlib import Path

import pytest

from dtacheck.adapters.jats import parse_jats
from dtacheck.schema.record import PaperRecord
from dtacheck.validation.__main__ import main
from dtacheck.validation.compare import Tally, compare_paper, practice_report, tally
from dtacheck.validation.draw import ITEM_KINDS, LabelDraw, drawn
from dtacheck.validation.labels import Labels
from dtacheck.validation.practice import ANSWERS, PAPER, SEED

FIXTURES = Path(__file__).parent / "fixtures"
DOC = parse_jats(PAPER.read_bytes())
RAW = json.loads(ANSWERS.read_text())


def cell(table, row, col, text):
    return {"text": text, "source": {"kind": "cell", "table": table, "row": row, "col": col}}


def para(p, text):
    return {"text": text, "source": {"kind": "text", "paragraph": p}}


def score(spoil=lambda r: None, labels=None, document=DOC):
    """The answers against a copy of them changed by `spoil` (given as
    {item id: item}, and the record)."""
    record = copy.deepcopy((labels or RAW)["record"])
    items = {i["id"]: i for k in ITEM_KINDS for i in record.get(k, [])}
    spoil(items)
    for k in ITEM_KINDS:
        record[k] = [i for i in record.get(k, []) if i["id"] in items]
    return compare_paper(Labels.model_validate(labels or RAW), PaperRecord.model_validate(record), document)


def bad(s):
    return {(o.item, o.field): o.result for o in s.outcomes if o.result != "correct"}


def test_a_perfect_extraction():
    s = score()
    assert tally(s.outcomes) == Tally(correct=118)
    assert tally(o for o in s.outcomes if o.number) == Tally(correct=68)
    assert (tally(s.outcomes).accuracy, tally(s.outcomes).found) == (1, 1)
    assert not s.extra


def test_no_extraction_misses_everything():
    s = compare_paper(Labels.model_validate(RAW), None, DOC)
    assert tally(s.outcomes) == Tally(missed=118)
    assert (tally(s.outcomes).accuracy, tally(s.outcomes).found) == (None, 0)


def test_two_fields_of_one_item_swapped():
    # TP and FN: 35 as FN, 5 as TP. 116 / 118 right.
    def spoil(i):
        i["c1"]["tp"], i["c1"]["fn"] = i["c1"]["fn"], i["c1"]["tp"]
    s = score(spoil)
    assert bad(s) == {("c1", "tp"): "wrong", ("c1", "fn"): "wrong"}
    assert tally(s.outcomes) == Tally(correct=116, wrong=2)
    assert tally(s.outcomes).accuracy == 116 / 118


def test_a_value_in_another_item():
    def spoil(i):
        i["c1"]["sensitivity"], i["c2"]["sensitivity"] = i["c2"]["sensitivity"], i["c1"]["sensitivity"]
    assert bad(score(spoil)) == {("c1", "sensitivity"): "wrong", ("c2", "sensitivity"): "wrong"}


def test_names_do_not_match_items():
    # The same record with other ids, in another order.
    def spoil(i):
        i["c1"]["id"], i["c2"]["id"] = "c2", "c1"
        i["s1"]["id"], i["s4"]["id"] = "s4", "s1"
    assert bad(score(spoil)) == {}


def test_a_missing_value_and_a_missing_item():
    # s1's n stands in the column header, where s1's group in the table with
    # percentages has it too: it is missed, not misplaced.
    def spoil(i):
        del i["s1"]["n"], i["b2"]
    s = score(spoil)
    assert {o.item for o in s.outcomes if o.result == "missed"} == {"s1", "b2"}
    assert tally(s.outcomes) == Tally(correct=110, missed=8)  # n; 5 numbers and 2 names of b2
    assert tally(s.outcomes).accuracy == 1 and tally(s.outcomes).found == 110 / 118


def test_a_missing_item_is_not_matched_to_its_neighbour():
    # Row 3 (the marker in cases) shares its header with row 1 (age in
    # cases), row 2 (age in controls) its label. Neither is row 1.
    def spoil(i):
        i["s1"].update(variable=[cell("t1", 2, 0, "Marker")], mean=[], sd=[], median=[cell("t1", 2, 1, "8.1")])
    s = score(spoil)
    assert {(o.field, o.result) for o in s.outcomes if o.item == "s1"} == {
        (f, "missed") for f in ("variable", "group", "n", "mean", "sd")}


@pytest.mark.parametrize("places, result, place_missed", [
    ([cell("t2", 2, 5, "87.5"), para("r2", "87.5%")], "correct", False),  # both places
    ([para("r2", "87.5%")], "correct", True),
    ([para("a1", "88%")], "correct", True),  # 87.5 rounds to 88
    ([para("r2", "83%")], "wrong", False),  # another value
    ([cell("t2", 2, 5, "88")], "missed", False),  # not printed there: the provenance check drops it
])
def test_the_place(places, result, place_missed):
    def spoil(i):
        i["c1"]["sensitivity"] = places
    s = score(spoil)
    (o,) = [o for o in s.outcomes if (o.item, o.field) == ("c1", "sensitivity")]
    assert (o.result, o.place_missed) == (result, place_missed)


def test_the_print_counts():
    def spoil(i):
        i["h2"]["p"] = [cell("t1", 2, 3, ".001")]  # printed "< .001"
        i["h1"]["p"] = [para("r1", "p = .23")]  # its sign in the text: the same p
    s = score(spoil)
    assert bad(s) == {("h2", "p"): "wrong"}


def test_a_name_quoted_longer_or_shorter_is_the_same_name():
    def spoil(i):
        i["s1"]["variable"] = [cell("t1", 1, 0, "Age, years, mean (SD)")]
        i["h1"]["sidedness"] = [para("m1", "All tests were two-sided")]
        i["c1"]["qualifiers"][0]["value"] = [cell("t2", 2, 0, "5")]
    assert bad(score(spoil)) == {}


def test_the_columns_of_two_groups_swapped():
    # Found by their columns, the groups have each other's n and name.
    def spoil(i):
        for g in i["f1"]["groups"]:
            g["count_col"] = g["percentage_col"] = 3 - g["count_col"]
    s = score(spoil)
    assert bad(s) == {(f"f1.groups[{k}]", f): "wrong" for k in (0, 1) for f in ("n", "group")}


def test_a_category_under_another_variable():
    def spoil(i):
        i["f1"]["variables"][0]["rows"], i["f1"]["variables"][1]["rows"] = [5], [6, 7]
    s = score(spoil)
    assert [(o.item, o.field, o.result) for o in s.outcomes if o.result != "correct"] == [("f1.variables[0]", "rows", "wrong")]


def test_what_the_labeller_is_not_sure_of_is_left_out_and_counted():
    labels = {**RAW, "not_sure": [{"item": "c1", "field": "tp", "note": ""}, {"item": "b1", "field": None, "note": "?"},
                                  {"item": "f1", "field": "groups[0].n", "note": ""}]}
    def spoil(i):
        del i["c1"]["tp"], i["b1"]
    s = score(spoil, labels)
    assert s.not_sure == 3
    assert tally(s.outcomes) == Tally(correct=118 - 1 - 7 - 1)


# --- A table of counts -------------------------------------------------------------------------

def counts_labels(document):
    """The 2x2 table of counts of tests.json, labelled."""
    record = json.loads((FIXTURES / "records" / "tests.json").read_text())
    (test,) = [t for t in record["tests"] if t.get("counts")]
    test = {"id": "h1", "p": test["p"][:1], "counts": [[c[:1] for c in row] for row in test["counts"]]}
    counts = {**dict.fromkeys(ITEM_KINDS, 0), "tests": 1}
    return {"format": 1, "seed": 1, "full": False, "saved_at": "", "counts": counts,
            "drawn": {k: drawn(1, document.id, k, counts[k], False) for k in ITEM_KINDS},
            "record": {"document": document.id, "comparisons": [], "tests": [test]}}


def test_a_table_of_counts_may_be_turned_but_not_shuffled():
    document = parse_jats((FIXTURES / "jats" / "tests.xml").read_bytes())
    labels = counts_labels(document)

    def turned(i):
        i["h1"]["counts"] = [list(c) for c in zip(*i["h1"]["counts"])]

    def shuffled(i):  # a b / c d as a b / d c: a's column is now another
        i["h1"]["counts"][1].reverse()
    assert tally(score(turned, labels, document).outcomes) == Tally(correct=5)
    assert tally(score(shuffled, labels, document).outcomes) == Tally(correct=1, wrong=4)


# --- Faults that favoured the wrong model (issue #85) -------------------------------------------

XML = PAPER.read_text(encoding="utf-8")


def paper(*swaps):
    """The practice paper with some of its text replaced."""
    text = XML
    for old, new in swaps:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    return parse_jats(text.encode())


def relabelled(change):
    """The answers, changed: `change` is given {item id: item}."""
    labels = copy.deepcopy(RAW)
    change({i["id"]: i for k in ITEM_KINDS for i in labels["record"].get(k, [])})
    return labels


def test_every_count_in_every_cell_is_not_right():  # fault 1
    def spoil(i):
        everything = [i["c1"][f][0] for f in ("tp", "fn", "tn", "fp")]
        for f in ("tp", "fn", "tn", "fp"):
            i["c1"][f] = everything
    s = score(spoil)
    assert bad(s) == {("c1", f): "wrong" for f in ("tp", "fn", "tn", "fp")}
    assert tally(s.outcomes) == Tally(correct=114, wrong=4)


def test_a_right_value_beside_a_wrong_one_is_wrong():  # fault 1
    def spoil(i):
        i["c1"]["sensitivity"].append(para("r2", "83%"))  # the younger cases'
        i["c2"]["specificity"].append(para("a1", "80%"))  # the other cutoff's
    s = score(spoil)
    assert bad(s) == {("c1", "sensitivity"): "wrong", ("c2", "specificity"): "wrong"}
    (o,) = [o for o in s.outcomes if (o.item, o.field) == ("c1", "sensitivity")]
    assert "83%" in o.pipeline


def test_two_prints_of_the_paper_that_differ_are_right_if_both_are_labelled():  # fault 1
    labels = relabelled(lambda i: i["c1"]["sensitivity"].append(para("r2", "83%")))
    assert bad(score(labels=labels)) == {}


def test_the_names_of_two_groups_in_one_item_are_wrong():  # fault 1
    def spoil(i):
        i["s1"]["qualifiers"][0]["value"].append(cell("t1", 0, 2, "Controls"))
    assert bad(score(spoil)) == {("s1", "group"): "wrong"}


def test_every_row_under_every_variable_is_not_right():  # fault 1
    # Rows 5 and 6 are Sex, row 7 is Smoker. A row's second listing is dropped
    # by the provenance check, so Smoker has none left.
    def spoil(i):
        for v in i["f1"]["variables"]:
            v["rows"] = [5, 6, 7]
    assert bad(score(spoil)) == {("f1.variables[1]", "rows"): "wrong"}


def from_the_abstract(i):
    # Read from the abstract only: 4 numbers and 2 names are there. The
    # reference standard and the readers' two quotes stay: 9 of 22 values.
    become(i, "c1", {
        "id": "c1", "qualifiers": [{"kind": "cutoff", "value": [para("a1", "5")]}],
        "index_test": [para("a1", "test K")], "n_pos": [para("a1", "40")], "n_neg": [para("a1", "60")],
        "sensitivity": [para("a1", "88%")], "specificity": [para("a1", "80%")],
        **{f: i["c1"][f] for f in ("reference_standard", "readers_folds", "combined")}})


def become(items, old, item):
    """Put `item` in the place of the item `old`, in the extraction."""
    items[old].clear()
    items[old].update(item)
    items[item["id"]] = items[old]


def test_an_item_read_at_other_places_only_keeps_its_right_values():  # fault 2
    s = score(from_the_abstract)
    # found was 96/118 = 81.4% with the item lost
    assert tally(s.outcomes) == Tally(correct=105, missed=13, place_missed=6)
    assert round(100 * tally(s.outcomes).found, 1) == 89.0


def test_an_item_with_wrong_results_only_shows_them():  # fault 2
    # Age in cases, read from the controls' column.
    def spoil(i):
        i["s1"]["mean"], i["s1"]["sd"] = i["s2"]["mean"], i["s2"]["sd"]
    assert bad(score(spoil)) == {("s1", "mean"): "wrong", ("s1", "sd"): "wrong"}


def test_a_missing_item_is_not_its_neighbour_in_the_same_paragraph():  # fault 3
    document = paper(("p = .23; Table 1).", "p = .23; Table 1). The marker (p &lt; .001) and smoking (p &lt; .001) did."))
    labels = relabelled(lambda i: i["h2"].update(p=[para("r1", "p < .001")]))
    # The fifth test, on smoking, is not among those drawn.
    smoking = {"id": "h5", "variable": [para("r1", "smoking")], "p": [para("r1", "p < .001")]}

    def spoil(i):
        become(i, "h2", smoking)
    s = score(spoil, labels, document)
    assert bad(s) == {("h2", f): "missed" for f in ("variable", "p", "sidedness")}
    assert bad(score(labels=labels, document=document)) == {}  # and the item itself is found


def missed_as_a_whole(s, item):
    return {o.result for o in s.outcomes if o.item == item} == {"missed"}


def test_a_missing_item_is_not_another_with_the_same_results():  # fault 3
    # Cutoff 10 is missing; a cutoff of 15, not labelled, has its sensitivity and specificity.
    document = paper(("it was 83%", "it was 70.0% and 95.0% at a cutoff of 15. It was 83%"))

    def spoil(i):
        become(i, "c2", {"id": "c4", "index_test": i["c2"]["index_test"],
                         "qualifiers": [{"kind": "cutoff", "value": [para("r2", "15")]}],
                         "sensitivity": [para("r2", "70.0%")], "specificity": [para("r2", "95.0%")]})
    assert missed_as_a_whole(score(spoil, document=document), "c2")


def test_a_missing_item_is_not_one_without_a_name():  # fault 3
    # Age in cases is missing; the marker in cases lacks its name.
    def spoil(i):
        become(i, "s1", {"id": "s3", "qualifiers": i["s1"]["qualifiers"], "n": i["s1"]["n"], "median": [cell("t1", 2, 1, "8.1")]})
    assert missed_as_a_whole(score(spoil), "s1")


def test_one_quote_may_hold_two_qualifiers():
    document = paper(("and 60 without", "(cases younger than 50 years too) and 60 without"))
    labels = relabelled(lambda i: i["c3"]["qualifiers"].append({"kind": "other", "value": [para("r2", "cases")]}))

    def spoil(i):
        i["c3"]["qualifiers"][1:] = [{"kind": "subgroup", "value": [para("a1", "cases younger than 50 years")]}]
    assert bad(score(spoil, labels, document)) == {}


def test_a_second_qualifier_of_another_item_is_wrong():  # fault 1
    def spoil(i):
        i["s1"]["qualifiers"].append({"kind": "other", "value": [cell("t1", 0, 2, "Controls")]})
    assert bad(score(spoil)) == {("s1", "group"): "wrong"}


def test_a_space_after_a_sign_makes_no_other_cutoff():
    document = paper(("At the cutoff of 5 the", "At the cutoff of 5 (≥5) the"))

    def spoil(i):
        i["c1"]["qualifiers"][0]["value"] = [para("r2", "≥5")]
    assert bad(score(spoil, document=document)) == {}


@pytest.mark.parametrize("one, other", [("Male", "Female"), ("Symptomatic", "Asymptomatic"), ("Smokers", "Non-smokers"),
                                        ("Diseased", "Not diseased"), ("Age 5", "Age 50"), ("Disease", "Without the disease"),
                                        ("Disease", "No history of disease"), ("Disease", "Disease-free"), ("HIV", "HIV-negative"),
                                        ("Smokers", "Former smokers"), ("Score 1", "Score -1"), ("1", "-1")])
def test_a_name_inside_another_word_is_another_name(one, other):  # fault 4
    document = paper(("Cases (n = 40)", f"{one} / {other} / Cases (n = 40)"))
    labels = relabelled(lambda i: i["s1"]["qualifiers"][0].update(value=[cell("t1", 0, 1, one)]))

    def spoil(i):
        i["s1"]["qualifiers"][0]["value"] = [cell("t1", 0, 1, other)]
    assert bad(score(spoil, labels, document)) == {("s1", "group"): "wrong"}


@pytest.mark.parametrize("printed", ["patients with disease D", "In 40 patients", "patient"])
def test_a_name_with_more_words_or_in_the_plural_is_the_same_name(printed):  # fault 4
    document = paper(("Cases (n = 40)", "Patient / Cases (n = 40)"), ("60 without", "60 without, each a patient"))
    labels = relabelled(lambda i: i["s1"]["qualifiers"][0].update(value=[cell("t1", 0, 1, "Patient")]))

    def spoil(i):
        i["s1"]["qualifiers"][0]["value"] = [para("a1", printed)]
    assert bad(score(spoil, labels, document)) == {}


def test_a_row_left_out_is_missed():  # fault 5
    s = score(lambda i: i["f1"]["variables"][0].update(rows=[5]))
    assert bad(s) == {("f1.variables[0]", "rows"): "missed"}


def test_a_qualifier_left_out_is_missed_and_another_in_its_place_wrong():  # fault 5
    reader = {"kind": "reader", "value": [para("m1", "Two readers")]}
    labels = relabelled(lambda i: i["c3"]["qualifiers"].append(reader))
    assert bad(score(lambda i: i["c3"]["qualifiers"].pop(1), labels)) == {("c3", "group"): "missed"}

    def spoil(i):
        i["c3"]["qualifiers"][1]["value"] = [para("a1", "without")]
    assert bad(score(spoil, labels)) == {("c3", "group"): "wrong"}


def test_a_count_left_out_is_missed():  # fault 5
    document = parse_jats((FIXTURES / "jats" / "tests.xml").read_bytes())

    def spoil(i):
        i["h1"]["counts"][1][1] = []
    assert tally(score(spoil, counts_labels(document), document).outcomes) == Tally(correct=4, missed=1)


def test_a_value_missed_here_and_right_in_an_item_not_drawn():  # fault 6
    document = paper(("p = .23; Table 1).", "p = .23; Table 1), nor did smoking (p = .23)."))
    labels = relabelled(lambda i: i["h1"].update(p=[para("r1", "p = .23")]))

    def spoil(i):
        # The fifth test is not drawn; h4 makes room for it.
        i["h1"]["p"] = []
        become(i, "h4", {"id": "h5", "variable": [para("r1", "smoking")], "p": [para("r1", "p = .23")]})
    s = score(spoil, labels, document)
    assert bad(s)[("h1", "p")] == "missed"


def test_a_value_in_the_wrong_item_where_every_item_is_labelled():  # fault 6
    def spoil(i):
        i["c1"]["tp"], i["c3"]["fp"] = [], i["c1"]["tp"]
    assert bad(score(spoil)) == {("c1", "tp"): "wrong"}


def test_two_results_in_one_cell_in_the_other_order():  # fault 7
    document = paper(("54.2 (9.8)", "50.1/52.2"))

    def change(i):
        for item, mean in (("s1", "50.1"), ("s2", "52.2")):
            i[item].update(qualifiers=[], n=[], sd=[], mean=[cell("t1", 1, 1, mean)])

    def spoil(i):
        i["s1"]["mean"], i["s2"]["mean"] = i["s2"]["mean"], i["s1"]["mean"]
    assert bad(score(spoil, relabelled(change), document)) == {}


# --- Full papers -------------------------------------------------------------------------------

def test_what_the_labels_of_a_full_paper_lack():
    def spoil(i):
        i["c1"]["sensitivity"].append(para("r2", "87.5%"))  # a place not labelled
        i["c3"]["specificity"] = [para("a1", "80%")]  # a value the paper does not give for this group
        i["s9"] = i["s1"]
    s = score(spoil)
    assert [(e.item, e.field, e.what) for e in s.extra] == [("c1", "sensitivity", "place"), ("c3", "specificity", "value")]
    assert (s.places, s.places_found) == (118, 118)


# --- The command -------------------------------------------------------------------------------

def test_two_models_side_by_side(tmp_path, capsys):
    corpus, root = tmp_path / "corpus", tmp_path / "labelling"
    (corpus / "papers").mkdir(parents=True)
    (corpus / "papers" / "PRACTICE.xml").write_bytes(PAPER.read_bytes())
    LabelDraw("pilot", SEED, 50, ["PMC2", "PRACTICE"], []).save(root / "pilot" / "draw.json")
    (root / "pilot" / "labels").mkdir()
    (root / "pilot" / "labels" / "a.json").write_text(json.dumps(RAW))
    good, poor = tmp_path / "good", tmp_path / "poor"
    for d in (good, poor):
        d.mkdir()
    (good / "PRACTICE.json").write_text(json.dumps(RAW["record"]))
    spoilt = copy.deepcopy(RAW["record"])
    c1 = spoilt["comparisons"][0]
    c1["tp"], c1["fn"] = c1["fn"], c1["tp"]
    spoilt["regressions"].pop()
    (poor / "PRACTICE.json").write_text(json.dumps(spoilt))
    args = ["--corpus", str(corpus), "--root", str(root), "compare", "pilot", f"A={good}", f"B={poor}"]
    assert main(args) == 0
    text = capsys.readouterr().out
    out = json.loads((root / "pilot" / "comparison.json").read_text())
    assert out["not_labelled_yet"] == ["PMC2"]
    a, b = out["models"]["A"], out["models"]["B"]
    assert a["overall"]["accuracy"] == a["overall"]["found"] == 1
    # B: 118 - 2 swapped - 7 of b2 = 109 right, 2 wrong, 7 missed.
    assert b["overall"] == {"correct": 109, "wrong": 2, "missed": 7, "place_missed": 0, "accuracy": 109 / 111, "found": 111 / 118}
    assert b["by_field"]["comparisons"]["tp"]["wrong"] == 1
    assert b["by_kind"]["regressions"] == {"correct": 7, "wrong": 0, "missed": 7, "place_missed": 0, "accuracy": 1, "found": 0.5}
    # two-by-two takes 2 + 4 + 2 values of c1 and of c2, and n_pos and the
    # sensitivity of c3: 18; the PPV of c1 with its prevalence and source, and
    # the words on readers of all three: 3 + 6. Two are swapped.
    assert b["by_check"]["two-by-two"]["all"]["correct"] == 25 and b["by_check"]["two-by-two"]["inputs"]["fn"]["wrong"] == 1
    assert out["items"]["summaries"] == {"counted": 6, "A": 4, "B": 4}
    assert "98.2% (109/111)" in text and "100.0% (118/118)" in text and "unweighted" in text.lower()


def test_an_extraction_that_failed_counts_as_missed(tmp_path, capsys):
    root = tmp_path / "labelling"
    (tmp_path / "papers").mkdir()
    (tmp_path / "papers" / "PRACTICE.xml").write_bytes(PAPER.read_bytes())
    LabelDraw("pilot", SEED, 50, ["PRACTICE"], []).save(root / "pilot" / "draw.json")
    (root / "pilot" / "labels").mkdir()
    (root / "pilot" / "labels" / "a.json").write_text(json.dumps(RAW))
    (tmp_path / "none").mkdir()
    assert main(["--corpus", str(tmp_path), "--root", str(root), "compare", "pilot", f"A={tmp_path / 'none'}"]) == 0
    out = json.loads((root / "pilot" / "comparison.json").read_text())
    assert out["models"]["A"]["no_record"] == ["PRACTICE"] and out["models"]["A"]["overall"]["missed"] == 118


# --- Practice ----------------------------------------------------------------------------------

def test_the_practice_report_is_in_plain_words():
    answers = Labels.model_validate(RAW)
    assert "Everything matches" in practice_report(answers, answers, DOC)
    mine = copy.deepcopy(RAW)
    del mine["record"]["summaries"][0]["sd"]
    mine["record"]["comparisons"][0]["tp"] = [cell("t2", 2, 2, "5")]
    text = practice_report(answers, Labels.model_validate(mine), DOC)
    assert "Descriptive row 1, SD: 9.8 (Table 1) is not in your file" in text
    assert "Test result 1, True positives: the answer is 35 (Table 2)" in text
    counts = {**RAW["counts"], "tests": 4}
    wrong = practice_report(answers, Labels.model_validate({**RAW, "counts": counts}), DOC)
    assert "Statistical tests: you counted 4, the answer is 5" in wrong
