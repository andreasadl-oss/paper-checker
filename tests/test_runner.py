"""The pipeline runner and the corpus summary (issue #46).

A directory of paper records and one of their JATS documents -> verify
(#43) -> map -> run the checks -> one JSON result file per paper (the
`dtacheck run --json` schema, each result with its declaration source,
ADR 0014) and a corpus summary of counts per check and stage.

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
    assert summary["not_read"] == [{"record": "no_document.json", "reason": "no document PMC0000099.xml"}]
    assert summary["extraction_failures"] == {
        "papers": 1, "occurrences": 1,
        "by_reason": {"absent": 1, "no-such-target": 0, "not-body": 0, "image-table": 0},
    }
    no_tier = {"infeasible": zero(), "unusual_rounding": zero(), "feasible": zero(), "not_checkable": zero()}
    assert summary["checks"]["two-by-two"] == {
        "declaration_source": "none",
        "present": None,
        "extraction_failures": {"absent": 1, "no-such-target": 0, "not-body": 0, "image-table": 0},
        "extracted": {"papers": 3, "comparisons": 3, "calls": 3},
        "not_mapped": {"input-error": zero(), "occurrences-differ": zero(), "missing-group-size": one()},
        "mapped": {"papers": 2, "comparisons": 2, "calls": 2},
        "input_errors": zero(),
        "results": {"papers": 2, "comparisons": 2, "calls": 2},
        "checked": {"papers": 2, "comparisons": 2, "calls": 2},
        "tiers": {**no_tier, "infeasible": one(), "feasible": one()},
        "notes": {},
        "flags": one(),
    }
    assert summary["checks"]["sens-spec-ci"] == {
        "declaration_source": "none",
        "present": None,
        "extraction_failures": {"absent": 1, "no-such-target": 0, "not-body": 0, "image-table": 0},
        "extracted": {"papers": 2, "comparisons": 2, "calls": 2},
        "not_mapped": {"input-error": zero(), "occurrences-differ": zero(), "missing-group-size": one()},
        "mapped": one(),
        "input_errors": zero(),
        "results": one(),
        "checked": zero(),
        "tiers": {**no_tier, "not_checkable": one()},
        "notes": {},
        "flags": zero(),
    }


def test_summary_written_with_per_paper_results(corpus):
    _, _, out = corpus
    run_corpus(*corpus)
    assert sorted(p.name for p in out.iterdir()) == ["infeasible.json", "single_2x2.json", "summary.json", "text_only.json"]
    doc = json.loads((out / "single_2x2.json").read_text())
    assert doc["schema_version"] == 1 and doc["paper"] == "PMC0000001"
    (result,) = doc["results"]
    assert result["check"] == "two-by-two" and result["tier"] == "feasible"
    assert result["declaration_source"] == "none"
    assert result["comparison"] == "c1"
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
        "comparison": "c1", "field": "specificity", "text": "91.0%",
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
    assert "3 of 4 records read" in capsys.readouterr().out
