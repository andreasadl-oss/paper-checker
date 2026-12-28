"""The pipeline runner and the corpus summary (issue #46).

A directory of paper records and one of their JATS documents -> verify
(#43) -> map -> run the checks -> one JSON result file per paper (the
`dtacheck run --json` schema, each result with its declaration source,
ADR 0015) and a corpus summary of counts per check and stage.

The papers (all invented, ADR 0010), and their outcomes worked by hand:

- single_2x2 (PMC0000001): TP 43, FP 4, FN 7, TN 36 with n_pos 50, n_neg 40,
  n_total 90; 43/50 = 86.0% and 36/40 = 90.0% as printed: FEASIBLE. No CI.
- infeasible (PMC0000047): the README's example, n_pos 50, n_neg 40,
  sensitivity 87%, specificity 91.0%. 43/50 = 86% and 44/50 = 88%: no TP
  gives 87% under rounding ([86.5%, 87.5%]) or truncation ([87%, 88%)):
  INFEASIBLE. Its sensitivity CI is then NOT_CHECKABLE (sens-spec-ci leaves
  the flag to two-by-two). One occurrence of the specificity is not where
  it points: one extraction failure, `absent`; the field keeps the other.
- text_only (PMC0000044): n_pos only, so no group size: both units are
  extracted, neither is mapped (missing-group-size).
- no_document: its document is not in the papers directory: not read.

The variant rule (decided 2026-12-20) and agreement between occurrences
(#63), on variants (PMC0000048): six cohorts, each n_pos 50 and n_neg 40,
specificity "90.0" in a "%" column (36/40 = 90.0%: fits), and the
sensitivity printed in Table 1 and again in the text. Rounding intervals
on the percentage scale:

- agree-rounding: "86%" (r1, [85.5, 86.5]) and "86.0" (t1[1,1], [85.95,
  86.05]) agree: one call, with the more precise 86.0 and both places.
  43/50 = 86.0%: FEASIBLE. No variant group.
- tiers-differ: "86" (t1[2,1], [85.5, 86.5]) and "87%" (r2, [86.5,
  87.5]) touch at 86.5 only: they disagree (read.py, `agree`). 86 fits
  (43/50); for 87% no TP fits (43/50 = 86%, 44/50 = 88%; the README's
  example): FEASIBLE and INFEASIBLE, so no result: depends-on-occurrence,
  never a flag.
- variant-error: "86.0" (t1[3,1]) and "0.86" (r3), both without "%", one
  above 1 and one at most 1: undecidable, so they differ. Variant 1 reads
  86.0 and 90.0 as percentages: FEASIBLE. Variant 2 has 0.86 and 90.0
  without "%": an input error. So no result: depends-on-occurrence, with
  the reason kept.
- agree-two-fields: sensitivity "86.0" / "86%" and specificity "90.0" /
  "90%" each agree: one call with 86.0 and 90.0: FEASIBLE.
- same-tier: "86%" (r5, [85.5, 86.5]) and "88.0" (t1[5,1], [87.95,
  88.05]) disagree. 43/50 = 86% and 44/50 = 88.0% both fit: FEASIBLE
  twice, so one result, FEASIBLE. The variant reported is the table
  cell's, variant 2.
- two-fields: sensitivity "86.0" / "88%" and specificity "90.0" / "92%":
  two fields disagree, so no variants: occurrences-differ.

The experimental agreement diagnostic on it: eight fields printed twice
(one sensitivity in each cohort, and the specificity in agree-two-fields
and two-fields); agree 3 (agree-rounding's sensitivity, agree-two-fields'
two), disagree 4 (tiers-differ, same-tier, both of two-fields), undecidable
1 (variant-error).
"""

import json
import shutil
from pathlib import Path

import pytest

from dtacheck.pipeline.__main__ import main
from dtacheck.pipeline.runner import run_corpus

FIXTURES = Path(__file__).parent / "fixtures"


def zero():
    return {"papers": 0, "comparisons": 0, "calls": 0}


def one():
    return {"papers": 1, "comparisons": 1, "calls": 1}


@pytest.fixture
def corpus(tmp_path):
    records, papers = tmp_path / "records", tmp_path / "papers"
    records.mkdir()
    papers.mkdir()
    shutil.copy(FIXTURES / "records" / "single_2x2.json", records)
    shutil.copy(FIXTURES / "records" / "text_only.json", records)
    shutil.copy(FIXTURES / "pipeline" / "infeasible.json", records)
    shutil.copy(FIXTURES / "pipeline" / "no_document.json", records)
    shutil.copy(FIXTURES / "jats" / "simple_table.xml", papers / "PMC0000001.xml")
    shutil.copy(FIXTURES / "jats" / "cutoff_subgroup.xml", papers / "PMC0000044.xml")
    shutil.copy(FIXTURES / "pipeline" / "infeasible.xml", papers / "PMC0000047.xml")
    return records, papers, tmp_path / "out"


def test_summary(corpus):
    summary = run_corpus(*corpus)
    assert summary["papers"] == {"records": 4, "read": 3, "not_read": 1}
    assert summary["flags"] == {"papers": 1, "items": 1}  # infeasible's c1
    assert summary["not_read"] == [{"record": "no_document.json", "reason": "no document PMC0000099.xml"}]
    assert summary["extraction_failures"] == {
        "papers": 1, "occurrences": 1,
        "by_reason": {"absent": 1, "no-such-target": 0, "image-table": 0, "duplicate": 0, "not-a-scale": 0},
    }
    no_tier = {"infeasible": zero(), "unusual_rounding": zero(), "feasible": zero(), "not_checkable": zero()}
    assert summary["checks"]["two-by-two"] == {
        "declaration_source": "none or rule", "rules": {}, "not_declared_by": {},
        "present": None, "extracted_not_present": None,
        "extraction_failures": {"absent": 1, "no-such-target": 0, "image-table": 0, "duplicate": 0, "not-a-scale": 0},
        "extracted": {"papers": 3, "comparisons": 3, "calls": 3},
        "not_mapped": {"input-error": zero(), "occurrences-differ": zero(), "missing-group-size": one(),
                       "depends-on-occurrence": zero()},
        "variant_groups": {"agree": zero(), "depends-on-occurrence": zero()},
        "mapped": {"papers": 2, "comparisons": 2, "calls": 2},
        "input_errors": zero(),
        "results": {"papers": 2, "comparisons": 2, "calls": 2},
        "checked": {"papers": 2, "comparisons": 2, "calls": 2},
        "tiers": {**no_tier, "infeasible": one(), "feasible": one()},
        "notes": {},
        "flags": one(),
        # every value printed with "%": single_2x2 86.0%, 90.0%; infeasible 87%, 91.0%
        "scale": {"values": {"sign": 4, "stated": 0, "guess": 0}, "input_errors": zero(),
                  "scale-not-covering": {"papers": 0, "comparisons": 0, "occurrences": 0}},
    }
    assert summary["checks"]["sens-spec-ci"] == {
        "declaration_source": "none or rule",
        "present": None, "extracted_not_present": None,
        "extraction_failures": {"absent": 1, "no-such-target": 0, "image-table": 0, "duplicate": 0, "not-a-scale": 0},
        "extracted": {"papers": 2, "comparisons": 2, "calls": 2},
        "not_mapped": {"input-error": zero(), "occurrences-differ": zero(), "missing-group-size": one(),
                       "depends-on-occurrence": zero()},
        "variant_groups": {"agree": zero(), "depends-on-occurrence": zero()},
        "mapped": one(),
        "input_errors": zero(),
        "results": one(),
        "checked": zero(),
        "tiers": {**no_tier, "not_checkable": one()},
        "notes": {},
        "flags": zero(),
        # infeasible's CI call: 77.0%, 94.0%, 87%, 91.0%
        "scale": {"values": {"sign": 4, "stated": 0, "guess": 0}, "input_errors": zero(),
                  "scale-not-covering": {"papers": 0, "comparisons": 0, "occurrences": 0}},
        # It names no method; the level and the unit are declared by default.
        "rules": {"ci-level": one(), "one-per-patient": one()},
        "not_declared_by": {"not-stated": one()},
        "method_named": {"papers": 0, "by_method": {}, "not_recognised": {"papers": 0}},
    }


def test_summary_written_with_per_paper_results(corpus):
    _, _, out = corpus
    run_corpus(*corpus)
    assert sorted(p.name for p in out.iterdir()) == ["infeasible.json", "single_2x2.json", "summary.json", "text_only.json"]
    doc = json.loads((out / "single_2x2.json").read_text())
    assert doc["schema_version"] == 2 and doc["paper"] == "PMC0000001"
    (result,) = doc["results"]
    assert result["check"] == "two-by-two" and result["tier"] == "feasible"
    assert result["declaration_source"] == "none"
    assert result["item"] == "c1"
    assert result["label"].startswith("c1 | n_pos: p1, s2.1.p1 |")
    assert result["inputs"]["tp"] == 43
    assert doc["summary"]["tiers"]["feasible"] == 1
    assert doc["extraction_failures"] == [] and doc["not_mapped"] == []


def test_per_paper_failures_and_unmapped(corpus):
    _, _, out = corpus
    run_corpus(*corpus)
    infeasible = json.loads((out / "infeasible.json").read_text())
    assert [(r["check"], r["tier"]) for r in infeasible["results"]] == [
        ("two-by-two", "infeasible"), ("sens-spec-ci", "not_checkable"),
    ]
    assert infeasible["extraction_failures"] == [{
        "item": "c1", "field": "specificity", "text": "91.0%",
        "source": {"kind": "text", "paragraph": "r2"}, "reason": "absent",
    }]
    assert "framing" in infeasible  # a flag carries the framing, as in `dtacheck run --json`
    text_only = json.loads((out / "text_only.json").read_text())
    assert text_only["results"] == []
    assert [(u["check"], u["reason"]) for u in text_only["not_mapped"]] == [
        ("two-by-two", "missing-group-size"), ("sens-spec-ci", "missing-group-size"),
    ]


def test_entry_point(corpus, capsys):
    records, papers, out = corpus
    assert main([str(records), str(papers), "--out", str(out)]) == 0
    assert (out / "summary.json").exists()
    printed = capsys.readouterr().out
    assert "3 of 4 records read" in printed
    assert "papers with at least one flag: 1; flagged items: 1" in printed


# --- Undeclared confidence intervals (ADR 0016) ----------------------------------------------
# table_and_text: TP 34 of n_pos 40, sensitivity 0.85, CI 0.70 to 0.94; TN 73 of
# n_neg 80, specificity 0.91, CI 0.84 to 0.96: both Clopper-Pearson's. The
# paper names no method, so neither is checked, nor counted as a pass; the
# notes are counted.
def test_undeclared_cis_are_results_but_not_checked(tmp_path):
    records, papers = tmp_path / "records", tmp_path / "papers"
    records.mkdir()
    papers.mkdir()
    shutil.copy(FIXTURES / "records" / "table_and_text.json", records)
    shutil.copy(FIXTURES / "jats" / "table_and_text.xml", papers / "PMC0000045.xml")
    summary = run_corpus(records, papers, tmp_path / "out")["checks"]["sens-spec-ci"]
    two = {"papers": 1, "comparisons": 1, "calls": 2}
    assert summary["results"] == two and summary["tiers"]["not_checkable"] == two
    assert summary["checked"] == zero() and summary["flags"] == zero()
    assert summary["notes"] == {"fits-computed-method": two}


# --- The variant rule ----------------------------------------------------------------------

@pytest.fixture
def variants(tmp_path):
    records, papers = tmp_path / "records", tmp_path / "papers"
    records.mkdir()
    papers.mkdir()
    shutil.copy(FIXTURES / "pipeline" / "variants.json", records)
    shutil.copy(FIXTURES / "pipeline" / "variants.xml", papers / "PMC0000048.xml")
    return records, papers, tmp_path / "out"


def test_variant_summary(variants):
    summary = run_corpus(*variants)
    no_tier = {"infeasible": zero(), "unusual_rounding": zero(), "feasible": zero(), "not_checkable": zero()}
    two = {"papers": 1, "comparisons": 2, "calls": 2}
    three = {"papers": 1, "comparisons": 3, "calls": 3}
    assert summary["checks"]["two-by-two"] == {
        "declaration_source": "none or rule", "rules": {}, "not_declared_by": {},
        "present": None, "extracted_not_present": None,
        "extraction_failures": {"absent": 0, "no-such-target": 0, "image-table": 0, "duplicate": 0, "not-a-scale": 0},
        "extracted": {"papers": 1, "comparisons": 6, "calls": 6},
        "not_mapped": {"input-error": zero(), "occurrences-differ": one(), "missing-group-size": zero(),
                       "depends-on-occurrence": two},
        "variant_groups": {"agree": one(), "depends-on-occurrence": two},
        "mapped": three,
        "input_errors": zero(),
        "results": three,
        "checked": three,
        "tiers": {**no_tier, "feasible": three},
        "notes": {},
        "flags": zero(),
        # Every call made, every variant included; no scale is stated:
        # agree-rounding 86.0, 90.0 (guess 2); tiers-differ 86 + 90.0 (guess 2)
        # and 87% + 90.0 (sign 1, guess 1); variant-error 86.0 + 90.0 (guess 2,
        # its 0.86 variant an input error on the scale); agree-two-fields 86.0,
        # 90.0 (guess 2); same-tier 86% + 90.0 (sign 1, guess 1) and 88.0 + 90.0
        # (guess 2): sign 2, guess 12.
        "scale": {"values": {"sign": 2, "stated": 0, "guess": 12}, "input_errors": one(),
                  "scale-not-covering": {"papers": 0, "comparisons": 0, "occurrences": 0}},
    }
    assert summary["checks"]["sens-spec-ci"]["variant_groups"] == {"agree": zero(), "depends-on-occurrence": zero()}


def test_occurrences_that_agree_give_one_plain_result(variants):
    _, _, out = variants
    run_corpus(*variants)
    doc = json.loads((out / "variants.json").read_text())
    rounding, two_fields, _ = doc["results"]
    assert (rounding["item"], rounding["tier"], rounding["label"], rounding["inputs"]["sensitivity"]) == (
        "agree-rounding", "feasible",
        "agree-rounding | n_pos: m1 | n_neg: m1 | sensitivity: r1, t1[1,1] | specificity: t1[1,2]", "86.0")
    assert "occurrences_differ" not in rounding
    assert (two_fields["item"], two_fields["tier"], two_fields["inputs"]["sensitivity"],
            two_fields["inputs"]["specificity"]) == ("agree-two-fields", "feasible", "86.0", "90.0")
    assert two_fields["sources"] == {"n_pos": ["m1"], "n_neg": ["m1"], "sensitivity": ["t1[4,1]", "r4"],
                                     "specificity": ["t1[4,2]", "r4"]}


def test_variants_that_agree_give_one_result_carrying_every_variant(variants):
    _, _, out = variants
    run_corpus(*variants)
    doc = json.loads((out / "variants.json").read_text())
    result = doc["results"][2]
    assert result["item"] == "same-tier"
    assert result["tier"] == "feasible"
    assert result["label"] == (
        "same-tier | variant 2/2 of sensitivity | n_pos: m1 | n_neg: m1 | sensitivity: t1[5,1] | specificity: t1[5,2]"
    )
    assert result["inputs"]["sensitivity"] == "88.0"
    differ = result["occurrences_differ"]
    assert (differ["field"], differ["reported"], differ["reported_because"]) == ("sensitivity", 2, "table cell")
    assert [(v["variant"], v["value"], v["places"], v["tier"], v["notes"]) for v in differ["variants"]] == [
        (1, "86%", ["r5"], "feasible", []),
        (2, "88.0", ["t1[5,1]"], "feasible", []),
    ]
    assert doc["summary"]["tiers"]["feasible"] == 3
    assert "framing" not in doc  # no flag: the infeasible variant gives none


def test_variants_that_differ_give_no_result_but_are_kept(variants):
    _, _, out = variants
    run_corpus(*variants)
    doc = json.loads((out / "variants.json").read_text())
    tiers_differ, variant_error, two_fields = doc["not_mapped"]
    assert (tiers_differ["item"], tiers_differ["reason"], tiers_differ["fields"]) == (
        "tiers-differ", "depends-on-occurrence", ["sensitivity"])
    assert [(v["variant"], v["value"], v["places"], v["tier"]) for v in tiers_differ["variants"]] == [
        (1, "86", ["t1[2,1]"], "feasible"),
        (2, "87%", ["r2"], "infeasible"),
    ]
    assert (variant_error["item"], variant_error["reason"]) == ("variant-error", "depends-on-occurrence")
    first, second = variant_error["variants"]
    assert (first["variant"], first["value"], first["tier"]) == (1, "86.0", "feasible")
    assert (second["variant"], second["value"], second["places"]) == (2, "0.86", ["r3"])
    assert "tier" not in second and "some above 1 and some at most 1" in second["input_error"]
    assert "input error" in variant_error["detail"]
    assert (two_fields["item"], two_fields["reason"], two_fields["fields"]) == (
        "two-fields", "occurrences-differ", ["sensitivity", "specificity"])
    assert "variants" not in two_fields
    assert doc["input_errors"] == []


# --- Agreement between occurrences: experimental, apart from results (#63) -----------------

def test_agreement_diagnostic_per_paper(variants):
    _, _, out = variants
    run_corpus(*variants)
    doc = json.loads((out / "variants.json").read_text())
    diagnostic = doc["occurrence_agreement"]
    assert diagnostic["experimental"] is True
    assert (diagnostic["several"], diagnostic["agree"], diagnostic["disagree"], diagnostic["undecidable"]) == (
        8, 3, 4, 1)
    assert [(d["item"], d["field"], [(o["text"], o["place"]) for o in d["occurrences"]])
            for d in diagnostic["disagreements"]] == [
        ("tiers-differ", "sensitivity", [("86", "t1[2,1]"), ("87%", "r2")]),
        ("same-tier", "sensitivity", [("86%", "r5"), ("88.0", "t1[5,1]")]),
        ("two-fields", "sensitivity", [("86.0", "t1[6,1]"), ("88%", "r6")]),
        ("two-fields", "specificity", [("90.0", "t1[6,2]"), ("92%", "r6")]),
    ]
    # Never on a result, a tier or a note (ADR 0003, 0013).
    assert all("occurrence_agreement" not in r for r in doc["results"])
    assert doc["summary"]["tiers"]["feasible"] == 3 and doc["summary"]["tiers"]["infeasible"] == 0


def test_agreement_diagnostic_in_the_corpus_summary(variants):
    summary = run_corpus(*variants)
    assert summary["occurrence_agreement"] == {
        "experimental": True,
        "papers": 1,
        "papers_with_disagreement": 1,
        "several": 8, "agree": 3, "disagree": 4, "undecidable": 1,
        "by_paper": [{"paper": "variants", "several": 8, "agree": 3, "disagree": 4, "undecidable": 1}],
    }


# --- The inventory (#47) -------------------------------------------------------------------

def inventory(document: str, forms: dict[str, str] | None, roc: bool = False, stated=()):
    """A stored inventory (invented): the form of each quantity named, the
    statements found; `forms` None: the LLM's answer failed the schema."""
    from dtacheck.extract.inventory import QUANTITIES, STATEMENTS
    from dtacheck.pipeline.inventory import Inventory

    place = {"text": "x", "source": {"kind": "text", "paragraph": "p1"}, "start": 0, "end": 1, "found": "x"}
    return Inventory.model_validate({
        "document": document, "tables": {"markup": [], "image": []}, "supplements": [],
        "figures": [{"id": "f1", "label": None, "kinds": ["roc"]}] if roc else [],
        "quantities": None if forms is None else {q: {"form": forms.get(q, "absent")} for q in QUANTITIES},
        "statements": None if forms is None else {s: [place] if s in stated else [] for s in STATEMENTS},
        "llm": {"key": {"model": "test:fake", "prompt_sha": "p", "document_sha": "d"}, "request": {},
                "model_reported": None, "cached": True},
    })


def with_inventories(corpus, tmp_path, *inventories):
    stored = tmp_path / "inventory"
    stored.mkdir()
    for inv in inventories:
        (stored / f"{inv.document}.json").write_text(inv.model_dump_json())
    return run_corpus(*corpus, inventory=stored)


def test_with_inventories_the_summary_counts_what_is_present(corpus, tmp_path):
    """PMC0000001 prints a sensitivity in a table and its CI in the text;
    PMC0000047 prints sensitivity and specificity only in the text, no CI, and has a
    ROC figure; PMC0000044 prints nothing. Present for two-by-two: 2 papers; for
    sens-spec-ci: 1."""
    from dtacheck.pipeline.inventory import summarise

    inventories = [inventory("PMC0000001", {"sens_spec": "table", "sens_spec_ci": "text"}),
                   inventory("PMC0000044", {}), inventory("PMC0000047", {"sens_spec": "text"}, roc=True)]
    summary = with_inventories(corpus, tmp_path, *inventories)
    assert summary["checks"]["two-by-two"]["present"] == {"papers": 2}
    assert summary["checks"]["sens-spec-ci"]["present"] == {"papers": 1}
    assert summary["inventory"] == summarise(inventories)
    assert summary["inventory"]["roc_without_printed_values"] == {"papers": 0, "unknown": 0}
    assert summary["papers"] == {"records": 4, "read": 3, "not_read": 1, "counted": 3}
    assert summary["left_out"] == []


# Present, extracted and checked count the same papers (#47, decided
# 2026-12-23): those with a usable inventory and a paper record. By hand:
# - PMC0000001 (single_2x2): both. Counted.
# - PMC0000047 (infeasible, the only flag): its inventory's LLM answer failed
#   the schema. Left out: unusable-inventory.
# - PMC0000044 (text_only): no inventory. Left out: no-inventory.
# - PMC0000099: an inventory, but its record has no document here. Left out:
#   no-usable-record.
def test_present_extracted_and_checked_count_the_same_papers(corpus, tmp_path):
    summary = with_inventories(corpus, tmp_path, inventory("PMC0000001", {"two_by_two": "table"}),
                               inventory("PMC0000047", None), inventory("PMC0000099", {"sens_spec": "text"}))
    assert summary["papers"] == {"records": 4, "read": 3, "not_read": 1, "counted": 1}
    assert summary["left_out"] == [
        {"paper": "PMC0000044", "reason": "no-inventory"},
        {"paper": "PMC0000047", "reason": "unusable-inventory"},
        {"paper": "PMC0000099", "reason": "no-usable-record"}]
    check = summary["checks"]["two-by-two"]
    assert (check["present"], check["extracted"], check["checked"]) == ({"papers": 1}, one(), one())
    assert summary["flags"] == {"papers": 0, "items": 0}
    assert summary["extraction_failures"]["papers"] == 0  # infeasible's
    # The papers left out still have their own results.
    assert (corpus[2] / "infeasible.json").exists()


def test_what_is_extracted_though_the_inventory_says_absent_is_counted(corpus, tmp_path):
    """The inventory's own misses. PMC0000001's inventory finds neither cells nor a
    sensitivity (only in a supplement), yet the record has them: one. PMC0000047's finds
    them: none. PMC0000044's finds nothing, and its record has a sensitivity but no group
    size, so not all that the check needs: not counted."""
    summary = with_inventories(corpus, tmp_path, inventory("PMC0000001", {"two_by_two": "supplement"}),
                               inventory("PMC0000044", {}), inventory("PMC0000047", {"sens_spec": "text"}))
    check = summary["checks"]["two-by-two"]
    assert (check["present"], check["extracted"]["papers"], check["extracted_not_present"]) == ({"papers": 1}, 3, one())
    # infeasible's sensitivity CI, which its inventory lacks.
    assert summary["checks"]["sens-spec-ci"]["extracted_not_present"] == one()


def test_present_for_a_check_that_needs_a_statement(corpus, tmp_path):
    # sd-or-se needs stated limits: a scale's range or an eligibility limit.
    # grim needs whole-number scoring. A mean (SD) alone is neither.
    papers = {"PMC0000001": ("scale_range",), "PMC0000044": ("eligibility_limits",), "PMC0000047": ("integer_scoring",)}
    summary = with_inventories(corpus, tmp_path, *(
        inventory(p, {"mean_sd": "table", "cutoff_tables": "text"} if p != "PMC0000047" else {"mean_sd": "text"}, stated=s)
        for p, s in papers.items()))
    assert {c: summary["checks"][c]["present"]["papers"] for c in ("sd-or-se", "grim", "grimmer", "cutoff-table")} == {
        "sd-or-se": 2, "grim": 1, "grimmer": 1, "cutoff-table": 2}


def test_without_inventories_present_is_null(corpus):
    summary = run_corpus(*corpus)
    assert summary["inventory"] is None
    assert summary["checks"]["two-by-two"]["present"] is None


def test_entry_point_takes_an_inventory_directory(corpus, tmp_path, capsys):
    records, papers, out = corpus
    stored = tmp_path / "inventory"
    stored.mkdir()
    assert main([str(records), str(papers), "--out", str(out), "--inventory", str(stored)]) == 0
    summary = json.loads((out / "summary.json").read_text())
    assert summary["checks"]["two-by-two"]["present"] == {"papers": 0}
    printed = capsys.readouterr().out
    assert "0 papers counted, 3 left out" in printed
    assert "inventory: 0 papers" in printed
