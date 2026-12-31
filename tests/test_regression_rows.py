"""Regression rows through the pipeline (issue #69): `regression`. What it
takes declared, rules derive (issue #80; tests/test_regression_rules.py).

A **regression row** is one coefficient of a fitted model as a paper
prints it: the coefficient (B, or an odds ratio where B would be), its SE,
its CI, the test statistic (t, z, or a Wald χ² or F(1, df) = t²), the
residual df, p, and every place that states the tests two- or one-sided
(`sidedness`, a fact with provenance, never guessed). Fields are named as
the check's inputs, so in extraction no "kind of statistic" or "kind of coefficient" is
judged: the check tries every reading (B or OR; |t| or t²; z or t).
Verified like a comparison's values, mapped in code.

The book's §4.2.6 gives the formula t = B / SE only, with no worked
example (pp. 19-20), so the invented paper (tests/fixtures/jats/regression.xml,
record tests/fixtures/records/regression.json; ADR 0010) reuses the hand-worked
rows of tests/test_regression.py. "All tests were two-sided" (m1) is
listed as the sidedness of every row, so only two-sided p is tried:

- b1, Age (Table 1, residual df = 96 in the caption): B = 0.52, SE 0.21,
  t = 2.48, p = .015 (in Table 1 and the text, agreeing; B and SE too).
  B / SE over [.515, .525] / [.205, .215] is [2.395, 2.561], holding t;
  t(96) two-sided p over [2.475, 2.485] is .01469 to .01508, inside
  [.0145, .0155]: FEASIBLE.
- b2, Body mass index: B = 0.74, SE 0.31, t = 2.39 (B / SE in [2.333,
  2.443]), p = .15: t(96) two-sided p at 2.39 is about .019, and no
  reading of the coefficient or the statistic comes near .15: INFEASIBLE.
- b3, Smoking (Table 2, logistic): OR = 2.10, SE 0.31 (of ln OR), z =
  2.39, p = .017, 95% CI 1.14-3.86: ln 2.10 / .31 = 2.393 (range [2.348,
  2.440]); two-sided z tail over [2.385, 2.395] is .01662 to .01708, in
  [.0165, .0175]: FEASIBLE. The CI is extracted but not mapped in v1
  (odds-ratio-ci needs the CI declared Wald: a rule, #49).
- b4, Diabetes: OR = 1.45, p = .008 and a CI, no SE or statistic: the
  check is called and says nothing can be tested: NOT_CHECKABLE.
- b5, smoking in the model of diabetes (text only): B = 0.693, SE 0.250,
  Wald = 7.684, p = .006: B / SE in [2.7645, 2.7796], squared [7.642,
  7.726], holding the Wald read as t²; two-sided z p at |t| = 2.772 is
  .0056, printed .006: FEASIBLE.
"""

import json
from pathlib import Path

import pytest

from dtacheck.adapters.jats import parse_jats
from dtacheck.schema.provenance import verify
from dtacheck.schema.record import PaperRecord

FIXTURES = Path(__file__).parent / "fixtures"


def raw() -> dict:
    return json.loads((FIXTURES / "records" / "regression.json").read_text())


def record(d: dict | None = None) -> PaperRecord:
    return PaperRecord.model_validate(raw() if d is None else d)


def document():
    return parse_jats((FIXTURES / "jats" / "regression.xml").read_bytes())


# --- Schema and provenance -------------------------------------------------------------------

def test_regression_rows_round_trip_and_verify():
    r = record()
    assert PaperRecord.model_validate_json(r.model_dump_json()) == r
    assert [b.id for b in r.regressions] == ["b1", "b2", "b3", "b4", "b5"]
    v = verify(r, document())
    assert v.failures == []
    b1 = v.regressions[0]
    assert [(o.text, o.found) for o in b1.p] == [(".015", ".015"), ("p = .015", "p = .015")]
    assert list(b1.values()) == ["variable", "coefficient", "se", "statistic", "df", "p", "sidedness"]
    assert list(v.regressions[2].values()) == ["variable", "coefficient", "se", "ci_lower", "ci_upper",
                                               "statistic", "p", "sidedness"]


def test_a_value_not_where_it_points_is_an_extraction_failure():
    d = raw()
    d["regressions"][0]["se"][0]["text"] = "0.12"
    v = verify(record(d), document())
    assert [(f.item, f.field, f.text, f.reason) for f in v.failures] == [("b1", "se", "0.12", "absent")]


def test_ids_are_unique_across_every_list():
    from pydantic import ValidationError
    d = raw()
    d["tests"] = [{"id": "b1"}]
    with pytest.raises(ValidationError, match="unique"):
        PaperRecord.model_validate(d)


# --- The mapper ------------------------------------------------------------------------------

from dtacheck.pipeline.mapper import Call, Unmapped, VariantGroup, map_record  # noqa: E402

TWO = "two-sided"


def mapped(d: dict | None = None, xml: str | None = None):
    doc = document() if xml is None else parse_jats(xml.encode())
    return map_record(verify(record(d), doc))


def unit_of(units, comparison):
    (u,) = [u for u in units if u.item == comparison]
    return u


def test_one_regression_call_per_row():
    calls = [(u.item, u.check, u.metric, u.values) for u in mapped().units if isinstance(u, Call)]
    assert calls == [
        ("b1", "regression", None, {"coefficient": "0.52", "se": "0.21", "statistic": "2.48", "df": 96,
                                    "p": ".015", "sidedness": TWO, "statistic_name": "t", "ordinary_p": True}),
        ("b2", "regression", None, {"coefficient": "0.74", "se": "0.31", "statistic": "2.39", "df": 96,
                                    "p": ".15", "sidedness": TWO, "statistic_name": "t", "ordinary_p": True}),
        ("b3", "regression", None, {"coefficient": "2.10", "se": "0.31", "statistic": "2.39", "p": ".017",
                                    "sidedness": TWO, "statistic_name": "z", "ordinary_p": True}),
        ("b4", "regression", None, {"coefficient": "1.45", "p": ".008", "sidedness": TWO}),
        ("b5", "regression", None, {"coefficient": "0.693", "se": "0.250", "statistic": "7.684", "p": "p = .006",
                                    "sidedness": TWO, "statistic_name": "wald", "ordinary_p": True}),
    ]
    # b4 prints no statistic, and the paper names no test of its models.
    assert [c.declaration_source for c in mapped().calls] == ["rule", "rule", "rule", "none", "rule"]
    assert all(c.scales == {} and not c.percent for c in mapped().calls)


def test_a_call_names_every_place_it_used_and_not_the_ci():
    labels = {u.item: u.label for u in mapped().calls}
    assert labels["b1"] == (
        "b1 | coefficient: t1[1,1], r1 | se: t1[1,2], r1 | statistic: t1[1,3] | df: t1 caption"
        " | p: t1[1,4], r1 | sidedness: m1")
    assert labels["b3"] == "b3 | coefficient: t2[1,1] | se: t2[1,2] | statistic: t2[1,3] | p: t2[1,4] | sidedness: m1"


def test_a_row_with_only_a_ci_or_a_df_is_no_unit():
    # The CI is not mapped in v1; a df or a sidedness tests nothing alone.
    d = raw()
    d["regressions"][3].update(coefficient=[], p=[])
    d["regressions"][1].update(coefficient=[], se=[], statistic=[], p=[])
    assert [u.item for u in mapped(d).units] == ["b1", "b3", "b5"]


def test_a_coefficient_printed_differently_is_a_variant_group():
    # b1's B is "0.52" in Table 1; an invented text prints "0.53".
    xml = (FIXTURES / "jats" / "regression.xml").read_text().replace("B = 0.52", "B = 0.53")
    d = raw()
    d["regressions"][0]["coefficient"][1]["text"] = "0.53"
    group = unit_of(mapped(d, xml).units, "b1")
    assert isinstance(group, VariantGroup) and group.field == "coefficient"
    assert [v.values["coefficient"] for v in group.variants] == ["0.52", "0.53"]


def test_a_fractional_df_is_an_input_error():
    # The check takes a whole residual df.
    xml = (FIXTURES / "jats" / "regression.xml").read_text().replace("df = 96", "df = 96.5")
    d = raw()
    d["regressions"][0]["df"][0]["text"] = "96.5"
    u = unit_of(mapped(d, xml).units, "b1")
    assert isinstance(u, Unmapped) and (u.reason, u.fields) == ("input-error", ("df",))


# --- The runner and the corpus summary ------------------------------------------------------

import shutil  # noqa: E402

from dtacheck.pipeline.runner import run_corpus  # noqa: E402


def zero():
    return {"papers": 0, "regressions": 0, "calls": 0}


def units(rows: int):
    return {"papers": 1, "regressions": rows, "calls": rows}


@pytest.fixture
def corpus(tmp_path):
    records, papers = tmp_path / "records", tmp_path / "papers"
    records.mkdir()
    papers.mkdir()
    shutil.copy(FIXTURES / "records" / "regression.json", records)
    shutil.copy(FIXTURES / "jats" / "regression.xml", papers / "PMC0000069.xml")
    return records, papers, tmp_path / "out"


def test_corpus_summary_counts_regression(corpus):
    s = run_corpus(*corpus)["checks"]["regression"]
    no_tier = {"infeasible": zero(), "unusual_rounding": zero(), "feasible": zero(), "not_checkable": zero()}
    assert s == {
        "declaration_source": "none or rule",
        "present": None, "extracted_not_present": None,
        "extraction_failures": {"absent": 0, "no-such-target": 0, "image-table": 0, "duplicate": 0,
                                "not-a-scale": 0},
        "extracted": units(5),
        "not_mapped": {"input-error": zero(), "occurrences-differ": zero(), "depends-on-occurrence": zero()},
        "variant_groups": {"agree": zero(), "depends-on-occurrence": zero()},
        "mapped": units(5),
        "input_errors": zero(),
        "results": units(5),
        "checked": units(4),
        "tiers": {**no_tier, "feasible": units(3), "infeasible": units(1), "not_checkable": units(1)},
        "notes": {},
        "flags": units(1),
        "rules": {"ordinary-p": units(4), "statistic-name": units(4)},
        "not_declared_by": {"not-stated": units(1)},
    }


def test_per_paper_results(corpus):
    _, _, out = corpus
    run_corpus(*corpus)
    doc = json.loads((out / "regression.json").read_text())
    assert [(r["item"], r["check"], r["tier"]) for r in doc["results"]] == [
        ("b1", "regression", "feasible"),
        ("b2", "regression", "infeasible"),
        ("b3", "regression", "feasible"),
        ("b4", "regression", "not_checkable"),
        ("b5", "regression", "feasible"),
    ]
    assert doc["results"][0]["sources"]["sidedness"] == ["m1"]
    # b1's coefficient, SE and p are each printed in Table 1 and the text,
    # and agree; b3's and b4's CI limits once each.
    agreement = doc["occurrence_agreement"]
    assert (agreement["several"], agreement["agree"], agreement["disagree"]) == (3, 3, 0)


def test_a_value_not_where_it_points_counts_only_for_the_checks_of_its_list(corpus):
    # A regression row's p that fails counts for regression, not for the
    # test checks that also take a field named p (nor the reverse).
    records, _, _ = corpus
    d = raw()
    d["regressions"][0]["p"].append({"text": ".016", "source": {"kind": "caption", "table": "t1"}})
    d["regressions"][2]["ci_lower"][0]["text"] = "1.41"
    (records / "regression.json").write_text(json.dumps(d))
    checks = run_corpus(*corpus)["checks"]
    assert checks["regression"]["extraction_failures"]["absent"] == 1  # the CI is not the check's
    assert checks["statistic-to-p"]["extraction_failures"]["absent"] == 0


def test_present_from_the_inventory(corpus, tmp_path):
    # An invented stored inventory: Table 1 prints regression rows.
    from dtacheck.extract.inventory import QUANTITIES, STATEMENTS
    from dtacheck.pipeline.inventory import Inventory

    def stored(form: str):
        return Inventory.model_validate({
            "document": "PMC0000069", "tables": {"markup": ["t1", "t2"], "image": []}, "supplements": [],
            "figures": [], "quantities": {q: {"form": form if q == "regression" else "absent"} for q in QUANTITIES},
            "statements": {s: [] for s in STATEMENTS},
            "llm": {"key": {"model": "test:fake", "prompt_sha": "p", "document_sha": "d"}, "request": {},
                    "model_reported": None, "cached": True},
        })

    for form, papers in (("table", 1), ("image", 0)):
        directory = tmp_path / f"inventory-{form}"
        directory.mkdir()
        (directory / "PMC0000069.json").write_text(stored(form).model_dump_json())
        assert run_corpus(*corpus, inventory=directory)["checks"]["regression"]["present"] == {"papers": papers}
