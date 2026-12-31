"""Cutoff sets: the pipeline's `cutoff-table` calls (issue #49, round 4).

A set is two or more comparisons that differ only in their cutoff. Every
paper here is invented (ADR 0010): one table, a row per cutoff, with 100
patients with and 100 without the condition, so a percentage printed whole
is its own count (90% -> [89.5, 90.5] of 100: TP 90) and the hand-worked
outcomes can be read off the values. A stricter cutoff may not raise TP nor
lower TN; the runner tries both directions.
"""

import json
import tomllib

import pytest

import invented
from dtacheck.adapters.jats import parse_jats
from dtacheck.pipeline.cutoff_sets import cutoff_sets
from dtacheck.pipeline.export import to_toml
from dtacheck.pipeline.runner import run_paper, summarise
from dtacheck.schema.record import PaperRecord

SIZES = {"n_pos": "100", "n_neg": "100"}
# The issue's examples: sensitivity 90, 80, 85 goes down, then up, in either
# direction; 90, 85, 80 only goes down.
FLAGGED = [("≥1", "90%", "60%"), ("≥2", "80%", "70%"), ("≥3", "85%", "80%")]
FITS = [("≥1", "90%", "60%"), ("≥2", "85%", "70%"), ("≥3", "80%", "80%")]


def paper(rows, sizes=SIZES, more=None, text=(), name="PMC1"):
    """Run an invented paper. Table t1 prints `rows` (cutoff, sensitivity,
    specificity), one comparison each ("c1", ...). The group sizes are
    printed at one place for all (paragraph m1). `more[k]` changes row k:
    `own` group sizes, printed in the row; `qualifiers` added, as (kind,
    text, paragraph); `also`, more places of a value, as (field, text,
    paragraph); any other field's places instead, as (text, paragraph).
    `text`: extra paragraphs p0, p1, ..."""
    more = more or {}
    own = {k: m.pop("own") for k, m in more.items() if "own" in m}
    body = "".join(
        f"<tr>{''.join(f'<td>{v}</td>' for v in (*(x.replace('<', '&lt;') for x in row), *own.get(k, {}).values()))}</tr>"
        for k, row in enumerate(rows))
    paragraphs = "".join(f'<p id="p{i}">{t.replace("<", "&lt;")}</p>' for i, t in enumerate(text))
    xml = f"""<article><front><article-meta><article-id pub-id-type="pmcid">{name}</article-id></article-meta></front>
    <body><sec id="s1"><title>Results</title>
    <p id="m1">Test Z against histology in {sizes.get('n_pos', 'some')} cases, {sizes.get('n_neg', 'some')} controls.</p>
    {paragraphs}
    <table-wrap id="t1"><caption><p>Test Z.</p></caption><table><thead><tr><th>Cutoff</th><th>Se</th><th>Sp</th></tr></thead>
    <tbody>{body}</tbody></table></table-wrap></sec></body></article>"""

    def at(paragraph, value):
        return [{"text": value, "source": {"kind": "text", "paragraph": paragraph}}]

    def cell(k, col, value):
        return [{"text": value, "source": {"kind": "cell", "table": "t1", "row": k + 1, "col": col}}]

    comparisons = []
    for k, (cutoff, sens, spec) in enumerate(rows):
        c = {"id": f"c{k + 1}", "index_test": at("m1", "Test Z"), "reference_standard": at("m1", "histology"),
             "qualifiers": [{"kind": "cutoff", "value": cell(k, 0, cutoff)}],
             "sensitivity": cell(k, 1, sens), "specificity": cell(k, 2, spec),
             **{f: at("m1", v) for f, v in sizes.items()}}
        for j, (f, v) in enumerate(own.get(k, {}).items()):
            c[f] = cell(k, 3 + j, v)
        for f, v in more.get(k, {}).items():
            if f == "qualifiers":
                c[f] = c[f] + [{"kind": kind, "value": at(p, t)} for kind, t, p in v]
            elif f == "also":  # further places of a field
                for field, t, p in v:
                    c[field] = c[field] + at(p, t)
            else:
                c[f] = [o for t, p in v for o in at(p, t)]
        comparisons.append(c)
    record = PaperRecord.model_validate({"document": name, "comparisons": comparisons})
    return run_paper(name, record, parse_jats(xml.encode()))


def results(run):
    return [(c.item, o.result.tier.value) for c, o in run.outcomes if c.check == "cutoff-table"]


def not_mapped(run):
    return [(u.item, u.reason, u.fields) for u in run.mapped.unmapped if u.check == "cutoff-table"]


def no_set(run):
    return not results(run) and not not_mapped(run)


# --- The hand-worked examples ---------------------------------------------------------------

def test_sensitivity_that_falls_then_rises_is_flagged_in_either_direction():
    # TP 90, 80, 85: 80 -> 85 rises; reversed 85, 80, 90: 80 -> 90 rises.
    run = paper(FLAGGED)
    assert results(run) == [("c1 + c2 + c3", "infeasible")]
    (call,) = [c for c in run.mapped.calls if c.check == "cutoff-table"]
    assert call.values == {"rows": [
        {"cutoff": "≥1", "sensitivity": "90%", "specificity": "60%"},
        {"cutoff": "≥2", "sensitivity": "80%", "specificity": "70%"},
        {"cutoff": "≥3", "sensitivity": "85%", "specificity": "80%"}], "n_pos": 100, "n_neg": 100}
    assert call.declaration_source == "none"
    assert call.label == (
        "c1 + c2 + c3 | c1.sensitivity: t1[1,1] | c1.specificity: t1[1,2] | c2.sensitivity: t1[2,1] | "
        "c2.specificity: t1[2,2] | c3.sensitivity: t1[3,1] | c3.specificity: t1[3,2] | n_pos: m1 | n_neg: m1 | "
        "c1.cutoff: t1[1,0] | c2.cutoff: t1[2,0] | c3.cutoff: t1[3,0]")


def test_monotone_set_fits():
    assert results(paper(FITS)) == [("c1 + c2 + c3", "feasible")]


def test_rows_are_sorted_by_the_number_not_as_printed_or_as_text():
    # 9 before 10 (as text "10" < "9"), printed strictest first.
    run = paper([("≥10", "80%", "80%"), ("≥9", "85%", "70%"), ("≥8.5", "90%", "60%")])
    assert results(run) == [("c3 + c2 + c1", "feasible")]


def test_a_low_value_can_be_the_abnormal_one():
    # A cutoff with no sign: higher cutoffs catch more, as for a test where
    # low is abnormal. TP 80, 85, 90 rises from 5 to 7, but reversed it falls.
    run = paper([("5", "80%", "80%"), ("6", "85%", "70%"), ("7", "90%", "60%")])
    assert results(run) == [("c1 + c2 + c3", "feasible")]
    (row, *_) = [o.entry.values["rows"][0] for c, o in run.outcomes if c.check == "cutoff-table"]
    assert row["cutoff"] == "7"


def test_a_less_than_sign_puts_the_highest_cutoff_first():
    run = paper([("<5", "80%", "80%"), ("<6", "85%", "70%")])
    assert results(run) == [("c2 + c1", "feasible")]


# --- What is a set ---------------------------------------------------------------------------

@pytest.mark.parametrize("cutoffs", [
    ("≥1", "≤2", "3"),  # signs that point different ways, or none
    ("≥1 ng/mL", "≥2 µg/L", "≥3"),  # different units, or none
    ("optimal", "Youden index", "≥3"),  # unreadable
    ("≥500", "≥1,000", "≥1,500 "),  # "1,000" may be 1 or 1000
    ("1-2", "3-4", "5 to 6"),  # ranges, not cutoffs
    ("≥1", "2 + 3", "1:40"),
])
def test_cutoffs_that_make_no_set(cutoffs):
    assert no_set(paper([(c, *v) for c, (_, *v) in zip(cutoffs, FLAGGED)]))


@pytest.mark.parametrize("cutoffs", [
    (">1", "≥2", ">= 3"), ("≥ 1 ng/mL", "≥2 ng/mL", ">3.0 ng/mL"), ("10%", "20%", "30%"), ("0·5", ".6", "0.75")])
def test_cutoffs_that_make_a_set(cutoffs):
    assert results(paper([(c, *v) for c, (_, *v) in zip(cutoffs, FLAGGED)])) == [("c1 + c2 + c3", "infeasible")]


def test_an_unreadable_cutoff_only_leaves_its_own_row_out():
    # Without c3, TP 90, 80 and TN 60, 70 are in order.
    rows = [*FLAGGED[:2], ("optimal", "85%", "80%")]
    assert results(paper(rows)) == [("c1 + c2", "feasible")]


def test_a_cutoff_printed_in_two_ways_is_one_cutoff():
    # "≥3" in the table, "3 points" in the text: the unit then differs from
    # the others'. "≥ 3" in the text: the same. "4": two cutoffs, no row.
    record = paper(FLAGGED).record
    (cutoff,) = record.comparisons[2].qualifiers
    (cell,) = cutoff.value
    for print_, joins in (("≥ 3", True), ("3", True), ("3 points", False), ("4", False)):
        cutoff.value[:] = [cell, cell.model_copy(update={"text": print_})]
        assert [s.id for s in cutoff_sets(record)] == [("c1 + c2 + c3" if joins else "c1 + c2")]


def test_other_qualifiers_must_match_exactly():
    # c3 is about a subgroup: only c1 and c2 are left.
    run = paper(FLAGGED, more={2: {"qualifiers": [("subgroup", "women", "p0")]}}, text=["In women."])
    assert results(run) == [("c1 + c2", "feasible")]
    # All three about women (once in capitals): one set.
    women = {k: {"qualifiers": [("subgroup", w, "p0")]} for k, w in enumerate(("women", "Women", "women"))}
    assert results(paper(FLAGGED, more=women, text=["Women; in women."])) == [("c1 + c2 + c3", "infeasible")]


def test_a_qualifier_lost_in_the_provenance_check_leaves_the_comparison_out():
    # "men" is not printed in p0: an extraction failure, so c3 may be about
    # other patients.
    run = paper(FLAGGED, more={2: {"qualifiers": [("subgroup", "adults", "p0")]}}, text=["In women."])
    assert len(run.record.failures) == 1
    assert results(run) == [("c1 + c2", "feasible")]


def test_another_index_test_or_none_is_no_row():
    text = ["Test Y was also run."]
    assert results(paper(FLAGGED, more={2: {"index_test": [("Test Y", "p0")]}}, text=text)) == [("c1 + c2", "feasible")]
    assert results(paper(FLAGGED, more={2: {"index_test": []}})) == [("c1 + c2", "feasible")]


def test_two_comparisons_at_one_cutoff_are_not_mapped():
    # "≥2" and "≥2.0" (two analyses?): neither is chosen.
    run = paper([*FLAGGED, ("≥2.0", "82%", "75%")])
    assert results(run) == []
    assert not_mapped(run) == [("c1 + c2 + c4 + c3", "same-cutoff", ("c2", "c4"))]


# --- Group sizes -----------------------------------------------------------------------------

def test_different_group_sizes_are_no_set():
    own = {k: {"own": {"n_pos": n, "n_neg": "100"}} for k, n in enumerate(("100", "100", "98"))}
    assert no_set(paper(FLAGGED, sizes={}, more=own))


def test_sizes_printed_in_each_row():
    own = {k: {"own": {"n_pos": "100", "n_neg": "100"}} for k in range(3)}
    assert results(paper(FLAGGED, sizes={}, more=own)) == [("c1 + c2 + c3", "infeasible")]


def test_a_row_without_its_own_size_needs_one_place_for_the_whole_set():
    # c1 and c2 print 100 in their rows; c3's 100 is in a sentence that the
    # others do not name: it may be about other patients.
    more = {k: {"own": {"n_pos": "100", "n_neg": "100"}} for k in range(2)}
    more[2] = {"n_pos": [("100", "p0")], "n_neg": [("100", "p0")]}
    assert results(paper(FLAGGED, sizes={}, more=more, text=["100 cases."])) == [("c1 + c2", "feasible")]


def test_unknown_group_sizes_are_not_mapped():
    run = paper(FLAGGED, sizes={"n_pos": "100"})
    assert not_mapped(run) == [("c1 + c2 + c3", "missing-group-size", ("n_neg", "n_total"))]


def test_the_total_gives_the_other_group_size():
    run = paper(FLAGGED, sizes={"n_pos": "100"}, text=["200 patients."],
                more={k: {"n_total": [("200", "p0")]} for k in range(3)})
    (call,) = [c for c in run.mapped.calls if c.check == "cutoff-table"]
    assert (call.values["n_pos"], call.values["n_total"]) == (100, 200) and "n_neg" not in call.values
    assert results(run) == [("c1 + c2 + c3", "infeasible")]


# --- Printed cells ---------------------------------------------------------------------------
#
# With 30 cases, a sensitivity printed "0.9" is TP 26 to 28 (0.85 to 0.95 of
# 30: 25.5 to 28.5).
THIRTY = {"n_pos": "30", "n_neg": "100"}


def test_the_cells_printed_at_a_cutoff_narrow_its_row():
    # TP 26 to 28 at every cutoff: they fit. With TP 26 printed at >= 1 and 27
    # at >= 2, and TN 60, 70: TP rises at the stricter cutoff. In the other
    # direction TN 70, 60 falls. A flag, though each row fits a table.
    rows = [("≥1", "0.9", "0.60"), ("≥2", "0.9", "0.70")]
    assert results(paper(rows, sizes=THIRTY)) == [("c1 + c2", "feasible")]
    cells = {0: {"tp": [("26", "p0")]}, 1: {"tp": [("27", "p0")]}}
    run = paper(rows, sizes=THIRTY, more=cells, text=["TP was 26 and 27."])
    assert results(run) == [("c1 + c2", "infeasible")]
    (call,) = [c for c in run.mapped.calls if c.check == "cutoff-table"]
    assert call.values["rows"] == [{"cutoff": "≥1", "sensitivity": "0.9", "specificity": "0.60", "tp": 26},
                                   {"cutoff": "≥2", "sensitivity": "0.9", "specificity": "0.70", "tp": 27}]
    assert run.to_json()["flagged_items"] == ["c1 + c2"]


def test_a_row_of_cells_alone_joins_a_set():
    # c3 prints TP 85 and TN 80, no metric: 90, 80, 85 as in the first example.
    alone = {2: {"sensitivity": [], "specificity": [], "tp": [("85", "p0")], "tn": [("80", "p0")]}}
    run = paper(FLAGGED, more=alone, text=["At ≥3: TP 85, TN 80."])
    assert results(run) == [("c1 + c2 + c3", "infeasible")]
    fits = {2: {"sensitivity": [], "specificity": [], "tp": [("75", "p0")], "tn": [("80", "p0")]}}
    assert results(paper(FLAGGED, more=fits, text=["At ≥3: TP 75, TN 80."])) == [("c1 + c2 + c3", "feasible")]


def test_group_sizes_in_the_row_of_the_cells_count_as_the_rows_own():
    # c3's only values are cells, printed in the table beside its group sizes.
    own = {k: {"own": {"n_pos": "100", "n_neg": "100"}} for k in range(2)}
    own[2] = {"own": {"n_pos": "100", "n_neg": "100", "tp": "85", "tn": "80"}, "sensitivity": [], "specificity": []}
    assert results(paper(FLAGGED, sizes={}, more=own)) == [("c1 + c2 + c3", "infeasible")]


# --- Variants and scale, as in the other units -----------------------------------------------

def test_one_value_printed_differently_gives_a_variant_group():
    # c3's sensitivity: 85% in the table (rises: flagged), 75% in the text
    # (90, 80, 75: fits): it depends on the occurrence, so no result.
    run = paper(FLAGGED, more={2: {"also": [("sensitivity", "75%", "p0")]}}, text=["It was 75%, or 86%."])
    assert results(run) == [] and not_mapped(run) == []
    (group,) = [g for g in run.groups if g.group.check == "cutoff-table"]
    assert (group.group.field, group.agree) == ("c3.sensitivity", False)
    # 86% in the text rises too: one flag.
    run = paper(FLAGGED, more={2: {"also": [("sensitivity", "86%", "p0")]}}, text=["It was 75%, or 86%."])
    assert results(run) == [("c1 + c2 + c3", "infeasible")]


def test_values_on_two_scales_are_an_input_error():
    run = paper([("≥1", "0.90", "0.60"), ("≥2", "80", "70")])
    assert [(i, r) for i, r, _ in not_mapped(run)] == [("c1 + c2", "input-error")]


# --- Export and counts -----------------------------------------------------------------------

def test_export_writes_the_rows():
    doc = tomllib.loads(to_toml(paper(FLAGGED).record))
    (entry,) = [e for e in doc["check"] if e["kind"] == "cutoff-table"]
    assert entry["rows"][0] == {"cutoff": "≥1", "sensitivity": "90%", "specificity": "60%"}


def test_corpus_summary_counts_sets():
    checks = summarise([paper(FLAGGED), paper([*FLAGGED, ("≥2", "82%", "75%")], name="PMC2")], [])["checks"]
    one = {"papers": 1, "cutoff_sets": 1, "calls": 1}
    s = checks["cutoff-table"]
    assert (s["declaration_source"], s["flags"], s["not_mapped"]["same-cutoff"]) == ("none", one, one)
    assert s["extracted"] == {"papers": 2, "cutoff_sets": 2, "calls": 2}


# --- Counting flags (#49 round 4, #68) --------------------------------------------------------
#
# With 50 cases and 100 controls a sensitivity steps by 2 points: no TP
# gives 87% (43/50 = 86%, 44/50 = 88%), rounded or truncated.
FIFTY = {"n_pos": "50", "n_neg": "100"}


def flags(*runs):
    s = summarise(list(runs), [])
    return {c: v["flags"]["calls"] for c, v in s["checks"].items() if v["flags"]["calls"]}, s["flags"]


def test_a_set_that_cannot_be_ordered_is_one_flagged_item():
    # Each row fits a table by itself: only the set is flagged.
    run = paper(FLAGGED)
    assert flags(run) == ({"cutoff-table": 1}, {"papers": 1, "items": 1})
    assert run.to_json()["flagged_items"] == ["c1 + c2 + c3"]


def test_a_row_that_fits_no_table_is_one_flagged_item_not_two():
    # c2's 87% fits no table: two-by-two flags c2, and cutoff-table names
    # that row; 90%, 80% of 50 (TP 45, 40) are in order. Two flags, one item.
    run = paper([("≥1", "90%", "60%"), ("≥2", "87%", "70%"), ("≥3", "80%", "80%")], sizes=FIFTY)
    assert flags(run) == ({"two-by-two": 1, "cutoff-table": 1}, {"papers": 1, "items": 1})
    assert run.to_json()["flagged_items"] == ["c2"]


def test_such_a_row_and_other_rows_out_of_order_are_two_flagged_items():
    # Besides c2, the others' TP 45, 40, 42 (90, 80, 84%) fit neither direction.
    run = paper([("≥1", "90%", "60%"), ("≥2", "87%", "65%"), ("≥3", "80%", "70%"), ("≥4", "84%", "80%")], sizes=FIFTY)
    assert flags(run) == ({"two-by-two": 1, "cutoff-table": 1}, {"papers": 1, "items": 2})


def test_such_a_row_in_a_low_is_abnormal_table_adds_no_item():
    # 80, 87, 90% rises, but is in order reversed: only c2 is wrong.
    run = paper([("1", "80%", "80%"), ("2", "87%", "70%"), ("3", "90%", "60%")], sizes=FIFTY)
    assert flags(run) == ({"two-by-two": 1, "cutoff-table": 1}, {"papers": 1, "items": 1})


def test_such_a_row_not_flagged_by_itself_counts_as_the_set():
    # c2 also prints two PPVs and two NPVs, so two-by-two is not run on it
    # (occurrences-differ): the set's flag is then the only one.
    differ = {1: {"ppv": [("70%", "p0"), ("50%", "p0")], "npv": [("91%", "p0"), ("95%", "p0")]}}
    run = paper([("≥1", "90%", "60%"), ("≥2", "87%", "70%"), ("≥3", "80%", "80%")], sizes=FIFTY, more=differ,
                text=["70% or 50%, 91% or 95%."])
    assert flags(run) == ({"cutoff-table": 1}, {"papers": 1, "items": 1})
    assert run.to_json()["flagged_items"] == ["c2"]


@pytest.mark.parametrize("rows, wrong", [
    ([("≥1", "91%", "60%"), ("≥2", "87%", "70%"), ("≥3", "80%", "80%")], ["c1", "c2"]),
    # A low value is abnormal: only the reversed order fits the other rows.
    ([("1", "80%", "80%"), ("2", "87%", "70%"), ("3", "91%", "65%"), ("4", "92%", "60%")], ["c3", "c2"]),
])
def test_every_row_that_fits_no_table_is_a_flagged_item(rows, wrong):
    # 91% and 87% are no count of 50. c2 is not run by two-by-two, as above (decided 2026-12-31).
    differ = {1: {"ppv": [("70%", "p0"), ("50%", "p0")], "npv": [("91%", "p0"), ("95%", "p0")]}}
    run = paper(rows, sizes=FIFTY, more=differ, text=["70% or 50%, 91% or 95%."])
    assert run.to_json()["flagged_items"] == wrong


def test_a_paper_counts_once_however_many_flags_it_has():
    # Paper 1: c1 (87%) and c2 (89%) fit no table; paper 2: nothing; paper 3: one set.
    two = paper([("≥1", "87%", "60%"), ("≥2", "89%", "70%")], sizes=FIFTY)
    per_check, headline = flags(two, paper(FITS, name="PMC2"), paper(FLAGGED, name="PMC3"))
    assert per_check == {"two-by-two": 2, "cutoff-table": 2}
    assert headline == {"papers": 2, "items": 3}


# --- Found in review (2026-12-31) -----------------------------------------------------------------

def averaged(rows, averages):
    """The paper with the rows numbered in `averages` labelled as means over readers."""
    doc = invented.document({"Results": "Test Z against histology in 100 cases, 100 controls."}, [
        {"rows": [("Cutoff", "Se", "Sp"), *((f"{c} (mean of 3 readers)" if k in averages else c, a, b)
                                            for k, (c, a, b) in enumerate(rows, 1))]}])
    return invented.run(doc, comparisons=[
        {"index_test": "Test Z @ p1", "reference_standard": "histology @ p1", "n_pos": "100 @ p1", "n_neg": "100 @ p1",
         "qualifiers": [("cutoff", f"{c} @ t1[{k},0]")], "sensitivity": f"{a} @ t1[{k},1]", "specificity": f"{b} @ t1[{k},2]",
         **({"combined": f"mean @ t1[{k},0]", "readers_folds": f"3 readers @ t1[{k},0]"} if k in averages else {})}
        for k, (c, a, b) in enumerate(rows, 1)])


def counts(run):
    s = summarise([run], [])["checks"]["cutoff-table"]
    return (s["extracted"]["cutoff_sets"], s["mapped"]["cutoff_sets"],
            {k: v["cutoff_sets"] for k, v in s["not_mapped"].items() if v["cutoff_sets"]})


def test_a_set_with_an_averaged_row_is_one_set():
    run = averaged(FITS, {3})
    assert results(run) == [("c1 + c2", "feasible")] and not not_mapped(run)
    assert counts(run) == (1, 1, {})
    (call,) = [c for c in run.mapped.calls if c.check == "cutoff-table"]
    assert [(w.rule, w.blocker) for w in call.withheld] == [("averaging", "averaged")] and "c3" in call.withheld[0].detail


@pytest.mark.parametrize("averages, ids", [({1, 2, 3}, "c1 + c2 + c3"), ({2, 3}, "c2 + c3")])
def test_a_set_with_too_few_rows_left_is_counted_as_not_declared(averages, ids):
    run = averaged(FITS, averages)
    assert not results(run) and not_mapped(run) == [(ids, "not-declared", ())]
    assert counts(run) == (1, 0, {"not-declared": 1})


def test_a_cutoff_listed_twice_stays_in_its_set():
    run = averaged(FLAGGED, set())
    given = json.loads(run.record.model_dump_json(include={"document", "comparisons"}))
    for extra in ("≥3", "≥33"):  # the same place again; one that is not there
        rec = invented_record(given, extra)
        again = run_paper("p", rec, averaged_document())
        assert [f.reason for f in again.record.failures] in (["duplicate"], ["absent"])
        assert results(again) == [("c1 + c2 + c3", "infeasible")]


def averaged_document():
    return invented.document({"Results": "Test Z against histology in 100 cases, 100 controls."}, [
        {"rows": [("Cutoff", "Se", "Sp"), *FLAGGED]}])


def invented_record(given, extra):
    """The record with one more occurrence of c3's cutoff."""
    def plain(x):
        if isinstance(x, dict):
            return {"text": x["text"], "source": x["source"]} if "text" in x else {k: plain(v) for k, v in x.items()}
        return [plain(v) for v in x] if isinstance(x, list) else x

    out = plain(given)
    places = out["comparisons"][2]["qualifiers"][0]["value"]
    places.append({**places[0], "text": extra})
    return PaperRecord.model_validate(out)


def test_the_better_order_is_kept_also_after_an_unusual_rounding():
    # Low is abnormal and no sign is printed. As printed the order needs
    # truncation (30 and 30: 0.8 up to 25/30, 0.9 down to 27/30); reversed it fits.
    sizes = {"n_pos": "30", "n_neg": "30"}
    assert results(paper([("5", "0.8", "0.9"), ("6", "0.9", "0.8")], sizes=sizes)) == [("c1 + c2", "feasible")]
    assert results(paper([("<5", "0.8", "0.9"), ("<6", "0.9", "0.8")], sizes=sizes))[0][1] == "feasible"
