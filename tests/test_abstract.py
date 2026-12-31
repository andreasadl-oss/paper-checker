"""The abstract is read beside the body (issue #56, decided 2026-12-23).

The body's value is used, the abstract's only where the body prints none. A
value printed in both counts once. If the two differ, "abstract and body
disagree" is listed and counted apart: no flag, no variant group.

Every paper is invented (ADR 0010): test Q in 30 cases and 40 controls,
TP 26 (26/30 = 86.67%) and TN 36 (36/40 = 90.0%), printed in Table 1:

    row 0: Cases | Controls | Sensitivity | Specificity
    row 1: 30    | 40       | 86.7%       | 90.0%
"""

import pytest

from dtacheck.adapters.jats import parse_jats
from dtacheck.pipeline.export import to_toml
from dtacheck.pipeline.mapper import Call, VariantGroup, map_record
from dtacheck.pipeline.runner import run_paper, summarise
from dtacheck.schema.provenance import verify
from dtacheck.schema.record import PaperRecord

ROW = {"n_pos": "30", "n_neg": "40", "sensitivity": "86.7%", "specificity": "90.0%"}


def at(value, paragraph):
    return {"text": value, "source": {"kind": "text", "paragraph": paragraph}}


def cell(value, row, col, table="t1"):
    return {"text": value, "source": {"kind": "cell", "table": table, "row": row, "col": col}}


def document(abstract="", body="", row=ROW, abstract_table=""):
    head = "".join(f"<th>{f}</th>" for f in row)
    cells = "".join(f"<td>{v}</td>" for v in row.values())
    return parse_jats(f"""<article><front><article-meta><article-id pub-id-type="pmcid">P1</article-id>
    <abstract><p id="a1">{abstract}</p>{abstract_table}</abstract></article-meta></front>
    <body><sec id="s1"><title>Results</title><p id="r1">{body}</p>
    <table-wrap id="t1"><caption><p>Test Q.</p></caption><table><thead><tr>{head}</tr></thead>
    <tbody><tr>{cells}</tr></tbody></table></table-wrap></sec></body></article>""".encode())


def comparison(row=ROW, **more):
    """The table's comparison, with further places of each field."""
    c = {f: [cell(v, 1, k)] for k, (f, v) in enumerate(row.items())}
    for f, places in more.items():
        c[f] = c.get(f, []) + places
    return {"id": "c1", **c}


def run(c, name="p", **doc):
    r = run_paper(name, PaperRecord.model_validate({"document": "P1", "comparisons": [c]}), document(**doc))
    assert not r.record.failures
    return r


def only(r):
    ((call, outcome),) = r.outcomes
    return call, outcome.result.tier.value


def both(r):
    doc = r.to_json()["abstract_and_body"]
    return doc["both"], doc["agree"], doc["disagree"], doc["undecidable"]


def test_a_value_printed_in_both_counts_once_and_the_bodys_is_used():
    # "87%" is [86.5, 87.5], "86.7%" is [86.65, 86.75]: they agree.
    r = run(comparison(sensitivity=[at("87%", "a1")]), abstract="Sensitivity was 87%.")
    call, tier = only(r)
    assert (call.values["sensitivity"], tier) == ("86.7%", "feasible")
    assert "a1" not in call.label
    assert both(r) == (1, 1, 0, 0)
    assert r.to_json()["occurrence_agreement"]["several"] == 0  # printed once in the body


def test_the_bodys_value_is_used_even_if_the_abstracts_is_more_precise():
    # "86.67%" is [86.665, 86.675], inside the body's interval.
    r = run(comparison(sensitivity=[at("86.67%", "a1")]), abstract="Sensitivity was 86.67%.")
    assert only(r)[0].values["sensitivity"] == "86.7%"


def test_abstract_and_body_that_disagree_are_listed_not_flagged_and_no_variants():
    # "88%" is [87.5, 88.5]: not 86.7%. No TP of 30 gives 88% (26/30 = 86.7%,
    # 27/30 = 90%), so as a variant it would be INFEASIBLE.
    r = run(comparison(sensitivity=[at("88%", "a1")]), abstract="Sensitivity was 88%.")
    assert only(r)[1] == "feasible"
    assert r.mapped.groups == () and r.flagged_items() == []
    assert both(r) == (1, 0, 1, 0)
    assert r.to_json()["abstract_and_body"]["disagreements"] == [{
        "item": "c1", "field": "sensitivity",
        "body": [{"text": "86.7%", "place": "t1[1,2]"}], "abstract": [{"text": "88%", "place": "a1"}]}]


def test_variants_come_from_the_body_alone():
    # The body prints 86.7% and 90% (27/30); the abstract's 87% agrees with one.
    c = comparison(sensitivity=[at("90%", "r1"), at("87%", "a1")])
    r = run(c, abstract="Sensitivity was 87%.", body="Sensitivity was 90%.")
    (group,) = r.mapped.groups
    assert [v.values["sensitivity"] for v in group.variants] == ["86.7%", "90%"]
    assert both(r) == (1, 1, 0, 0)


def test_a_value_only_in_the_abstract_is_used():
    # TP 26 and FP 40 - 36 = 4: PPV 26/30 = 86.7%, "87%".
    r = run(comparison(ppv=[at("87%", "a1")]), abstract="The PPV was 87%.")
    call, tier = only(r)
    assert (call.values["ppv"], tier) == ("87%", "feasible")
    assert "ppv: a1" in call.label and both(r) == (0, 0, 0, 0)


@pytest.mark.parametrize("field, value", [("n_total", "75"), ("tp", "27")])
def test_a_count_in_the_abstract_is_not_mixed_with_the_bodys_counts(field, value):
    # 75 enrolled, 30 + 40 = 70 analysed: an honest paper, but n_total = 75
    # beside 30 and 40 is INFEASIBLE. The body prints counts for this
    # comparison, so the abstract's is left out.
    r = run(comparison(**{field: [at(value, "a1")]}), abstract=f"We enrolled {value} patients.")
    call, tier = only(r)
    assert field not in call.values and tier == "feasible"


def test_counts_only_in_the_abstract_are_used():
    row = {"sensitivity": "86.7%", "specificity": "90.0%"}
    r = run(comparison(row, n_pos=[at("30", "a1")], n_neg=[at("40", "a1")]), row=row,
            abstract="In 30 cases and 40 controls.")
    call, tier = only(r)
    assert (call.values["n_pos"], call.values["n_neg"], tier) == (30, 40, "feasible")


def test_scales_that_cannot_be_told_apart_are_undecidable():
    # "86.7" and "0.87", neither with "%" nor a stated scale.
    row = {**ROW, "sensitivity": "86.7"}
    r = run(comparison(row, sensitivity=[at("0.87", "a1")]), row=row, abstract="Sensitivity was 0.87.")
    assert both(r) == (1, 0, 0, 1)
    assert isinstance(r.mapped.units[0], Call)


def test_the_abstracts_name_does_not_split_a_cutoff_set():
    # Two cutoffs of one test; the abstract calls it "Q assay" for the first.
    def row(cid, cutoff, sens, name):
        return {"id": cid, "index_test": [at("Test Q", "r1"), *name], "reference_standard": [at("biopsy", "r1")],
                "qualifiers": [{"kind": "cutoff", "value": [at(cutoff, "r1")]}],
                "n_pos": [cell("30", 1, 0)], "n_neg": [cell("40", 1, 1)], "sensitivity": [at(sens, "r1")]}

    record = PaperRecord.model_validate({"document": "P1", "comparisons": [
        row("c1", "≥ 5", "90%", [at("Q assay", "a1")]), row("c2", "≥ 7", "80%", [])]})
    r = run_paper("p", record, document("The Q assay.", "Test Q against biopsy: 90% at ≥ 5 and 80% at ≥ 7."))
    assert [c.item for c, _ in r.outcomes if c.check == "cutoff-table"] == ["c1 + c2"]


def test_the_export_uses_the_body_too():
    record = PaperRecord.model_validate({"document": "P1", "comparisons": [
        comparison(sensitivity=[at("88%", "a1")])]})
    toml = to_toml(verify(record, document("Sensitivity was 88%.")))
    assert 'sensitivity = "86.7%"' in toml and "88%" not in toml


# --- Places that state a fact for a rule -----------------------------------------------------

def summary_run(abstract, body, row, summary):
    s = {"id": "s1", **{f: [cell(v, 1, k)] for k, (f, v) in enumerate(row.items())}, **summary}
    r = run_paper("p", PaperRecord.model_validate({"document": "P1", "comparisons": [], "summaries": [s]}),
                  document(abstract, body, row))
    assert not r.record.failures
    return r


AGED = "Adults aged 18 or older were eligible."


def age(body="Methods.", limits=()):
    row = {"variable": "Age", "minimum": "16", "maximum": "70"}
    r = summary_run(AGED, body, row, {"limits": [at("aged 18 or older", "a1"), *limits]})
    ((call, outcome),) = [(c, o) for c, o in r.outcomes if c.check == "summary-order"]
    return call.declaration_source, outcome.result.tier.value


def test_a_limit_stated_in_the_abstract_is_read():
    assert age() == ("rule", "infeasible")  # a minimum of 16, aged 18 or older


def test_a_limit_in_the_abstract_is_compared_with_the_bodys():
    # 18 in the abstract, 16 in the body: the limits differ, so neither is used.
    other = "Adults aged 16 or older were eligible."
    assert age(other, [at("aged 16 or older", "r1")]) == ("none", "feasible")


def test_sidedness_is_the_bodys_where_both_state_it():
    # t(28) = 2.20: p = .036 two-sided. The abstract's "one-sided" makes no variants.
    test = {"id": "h1", "t": [at("2.20", "r1")], "df": [at("28", "r1")], "p": [at("p = .036", "r1")], "test": [at("t test", "r1")],
            "sidedness": [at("two-sided", "r1"), at("one-sided", "a1")]}
    r = run_paper("p", PaperRecord.model_validate({"document": "P1", "comparisons": [], "tests": [test]}),
                  document("A one-sided test.", "A two-sided t test: t(28) = 2.20, p = .036."))
    call, tier = only(r)
    assert (call.values["sidedness"], tier) == ("two-sided", "feasible")
    assert both(r) == (1, 0, 1, 0)


def test_a_table_in_the_abstract_declares_nothing():
    # Rule 1 reads body tables only: "45 (30.0)" under "n (%)" in the abstract.
    table = """<table-wrap id="ta"><caption><p>Patients.</p></caption><table>
    <thead><tr><th>Sex</th><th>Cases (n = 150), n (%)</th></tr></thead>
    <tbody><tr><td>Women</td><td>45 (30.0)</td></tr></tbody></table></table-wrap>"""
    entry = {"id": "f1", "table": "ta", "label": [cell("n (%)", 0, 1, "ta")],
             "groups": [{"n": [cell("150", 0, 1, "ta")], "count_col": 1, "percentage_col": 1}],
             "variables": [{"name": [cell("Women", 1, 0, "ta")], "rows": [1]}]}
    record = verify(PaperRecord.model_validate({"document": "P1", "comparisons": [], "frequency_tables": [entry]}),
                    document(abstract_table=table))
    assert record.failures == []
    (unit,) = map_record(record).unmapped
    assert unit.not_declared.blocker == "not-in-body"


# --- The corpus summary ----------------------------------------------------------------------

def test_the_corpus_summary_counts_them_apart():
    agrees = run(comparison(sensitivity=[at("87%", "a1")]), "one", abstract="Sensitivity was 87%.")
    differs = run(comparison(sensitivity=[at("88%", "a1")], specificity=[at("90%", "a1")]), "two",
                  abstract="Sensitivity was 88% and specificity 90%.")
    neither = run(comparison(), "three")
    summary = summarise([agrees, differs, neither], [])
    assert summary["abstract_and_body"] == {
        "papers": 2, "papers_with_disagreement": 1, "both": 3, "agree": 2, "disagree": 1, "undecidable": 0,
        "by_paper": [{"paper": "one", "both": 1, "agree": 1, "disagree": 0, "undecidable": 0},
                     {"paper": "two", "both": 2, "agree": 1, "disagree": 1, "undecidable": 0},
                     {"paper": "three", "both": 0, "agree": 0, "disagree": 0, "undecidable": 0}]}
    assert summary["flags"] == {"papers": 0, "items": 0}
    assert summary["checks"]["two-by-two"]["results"]["calls"] == 3


def test_the_abstracts_own_scale_stays_with_the_abstracts_value():
    # Found in review (2026-12-31). "0.7" under "Prevalence (%)" in the
    # abstract, which the body does not print: 0.7% or 70% is an input
    # error (#66), also if the body says its own values are percentages.
    table = ('<table-wrap id="ta"><table><thead><tr><th>Prevalence (%)</th></tr></thead><tbody><tr><td>0.7</td></tr>'
             '</tbody></table></table-wrap>')
    for body in ([], [at("percentages", "r1")]):
        c = comparison(prevalence=[cell("0.7", 1, 0, "ta")], prevalence_scale=[cell("%", 0, 0, "ta"), *body])
        r = run(c, abstract="Test Q.", abstract_table=table, body="All values are percentages.")
        assert not r.outcomes and {u.reason for u in r.mapped.unmapped} == {"input-error"}
