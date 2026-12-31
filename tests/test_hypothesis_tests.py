"""Hypothesis tests through the pipeline (issue #68): `independent-t`,
`paired-t`, `one-way-anova`, `f-to-p`, `chi-squared`, `z-or-q` and
`statistic-to-p`. Their declarations: test_named_test.py,
test_ordinary_p_rule.py, test_group_test_rules.py.

A **hypothesis test** is one reported statistical test in a paper record
(not the index test): its statistic as printed, named as the checks' inputs
(`t`, `f`, `chi2`, `z`, `q`, `r`), its degrees of freedom (`df`, or `df1`
and `df2` for F), its `p`, every place that states it two- or one-sided
(`sidedness`, a fact with provenance, never guessed) or paired (`paired`),
the ids of the summaries (#67) whose groups it compares (`groups`), and
its table of `counts`. Verified like a comparison's values, mapped in code.

The invented paper (tests/fixtures/jats/tests.xml, record
tests/fixtures/records/tests.json; ADR 0010) uses the book's examples,
worked by hand; "All of these tests were two-sided" (m1) is listed as the
sidedness of h1-h4:

- h1, Energy, cases vs controls (s1, s2): the book's §4.2.1 Afsharpour
  example, 2060.10 (411.40) vs 2115.03 (457.96), n = 30 each, p "0.311"
  (in Table 1 and in the text, agreeing), printed with t(58) = 0.49. Two-
  sided p is .6269 (one-sided .3134; neither meets [.3105, .3115]; the
  book's R code pairs Welch's se with Student's df, harmless at equal ns:
  docs/book-errata.md, entry 8): independent-t FEASIBLE for the t, by its
  df (ADR 0022); the p has a note only, as no test is named. statistic-to-p:
  t in [.485, .495] gives two-sided p .6225 to .6295, so p fits nothing. But the
  record quotes no test name, so nothing declares the ordinary p (ADR 0021), and
  statistic-to-p, f-to-p and z-or-q are NOT_CHECKABLE for every test here, with
  the note that says what p fits.
- h2, symptom score before (s3) and after (s4), n = 10 pairs (the caption):
  the book's §4.2.2 worked example, 14.5 (3.03) and 13.3 (5.46), "paired"
  stated, t(9) = 0.92 (the book prints 0.92 for -0.919:
  docs/book-errata.md, entry 9), p = .382: paired-t FEASIBLE (two-sided r
  .5713 to .7479). statistic-to-p: t in [.915, .925], df 9, two-sided p
  .3791 to .3841, which holds [.3815, .3825]: it fits.
- h3, marker by grade (s5-s7): the book's §4.2.3 example, F(2, 57) =
  0.3716, p = 0.6913: one-way-anova FEASIBLE; f-to-p: F in [.37155,
  .37165] gives p .691254 to .691322, which meets [.69125, .69135]: it fits.
- h4, illness by water source: the book's §4.2.5 table [[9, 57], [117,
  325]], p = 0.02, two-sided: Pearson .0243 fits, but no χ² is printed and
  nothing reads the test's name (ADR 0017): chi-squared NOT_CHECKABLE.
- h5, a DeLong Z = 1.80, p = .036, stated one-sided: tail of [1.795, 1.805]
  is .03554 to .03633, which meets [.0355, .0365]: it fits.
- h6, Cochran's Q(2) = 7.81, p = .020, no sidedness: exp(-Q/2) over [7.805,
  7.815] is .02009 to .02019, inside [.0195, .0205]: it fits.
"""

import json
from pathlib import Path

import pytest

from dtacheck.adapters.jats import parse_jats
from dtacheck.schema.provenance import verify
from dtacheck.schema.record import PaperRecord

FIXTURES = Path(__file__).parent / "fixtures"


def raw() -> dict:
    return json.loads((FIXTURES / "records" / "tests.json").read_text())


def record(d: dict | None = None) -> PaperRecord:
    return PaperRecord.model_validate(raw() if d is None else d)


def document():
    return parse_jats((FIXTURES / "jats" / "tests.xml").read_bytes())


# --- Schema and provenance -------------------------------------------------------------------

def test_tests_round_trip_and_verify():
    r = record()
    assert PaperRecord.model_validate_json(r.model_dump_json()) == r
    assert [h.id for h in r.tests] == ["h1", "h2", "h3", "h4", "h5", "h6"]
    v = verify(r, document())
    assert v.failures == []
    h1 = v.tests[0]
    assert h1.groups == ["s1", "s2"]
    assert [(o.text, o.found) for o in h1.p] == [("0.311", "0.311"), ("p = 0.311", "p = 0.311")]
    assert list(h1.values()) == ["variable", "t", "df", "p", "sidedness"]
    h4 = v.tests[3]
    assert list(h4.values()) == ["variable", "p", "sidedness", "counts[0][0]", "counts[0][1]", "counts[1][0]",
                                 "counts[1][1]"]


def test_a_count_not_where_it_points_is_an_extraction_failure_and_leaves_its_cell_empty():
    d = raw()
    d["tests"][3]["counts"][1][0] = [{"text": "118", "source": {"kind": "cell", "table": "t3", "row": 4, "col": 1}}]
    v = verify(record(d), document())
    assert [(f.item, f.field, f.text, f.reason) for f in v.failures] == [("h4", "counts[1][0]", "118", "absent")]
    assert [[len(c) for c in row] for row in v.tests[3].counts] == [[1, 1], [0, 1]]


def test_ids_are_unique_across_comparisons_summaries_and_tests():
    from pydantic import ValidationError
    d = raw()
    d["tests"][0]["id"] = "s1"
    with pytest.raises(ValidationError, match="unique"):
        PaperRecord.model_validate(d)


# --- The mapper ------------------------------------------------------------------------------

from dtacheck.pipeline.mapper import Call, Unmapped, VariantGroup, map_record  # noqa: E402

TWO = "two-sided"


def mapped(d: dict | None = None, xml: str | None = None):
    doc = document() if xml is None else parse_jats(xml.encode())
    return map_record(verify(record(d), doc))


def test_calls_per_test():
    calls = [(u.item, u.check, u.metric, u.values) for u in mapped().units
             if isinstance(u, Call) and u.item.startswith("h")]
    assert calls == [
        ("h1", "independent-t", None, {"mean1": "2060.10", "sd1": "411.40", "n1": 30, "mean2": "2115.03",
                                       "sd2": "457.96", "n2": 30, "t": "0.49", "p": "0.311", "sidedness": TWO, "df": "58"}),
        ("h1", "statistic-to-p", "t", {"t": "0.49", "df": 58, "p": "0.311", "sidedness": TWO}),
        ("h2", "paired-t", None, {"mean1": "14.5", "sd1": "3.03", "mean2": "13.3", "sd2": "5.46", "n": 10,
                                  "t": "0.92", "p": "p = .382", "sidedness": TWO, "df": "9"}),
        ("h2", "statistic-to-p", "t", {"t": "0.92", "df": 9, "p": "p = .382", "sidedness": TWO}),
        ("h3", "one-way-anova", None, {"groups": [{"mean": "1.52", "sd": "2.5", "n": 20},
                                                  {"mean": "1.86", "sd": "2.1", "n": 21},
                                                  {"mean": "1.33", "sd": "0.94", "n": 19}],
                                       "f": "0.3716", "p": "p = 0.6913", "df1": "2", "df2": "57"}),
        ("h3", "f-to-p", None, {"f": "0.3716", "df1": 2, "df2": 57, "p": "p = 0.6913"}),
        ("h4", "chi-squared", None, {"table": [[9, 57], [117, 325]], "p": "p = 0.02", "sidedness": TWO}),
        ("h5", "z-or-q", "z", {"z": "1.80", "p": "p = .036", "sidedness": "one-sided"}),
        ("h6", "z-or-q", "q", {"q": "7.81", "df": 2, "p": "p = .020"}),
    ]
    assert all(c.declaration_source == "none" and c.scales == {} and not c.percent for c in mapped().calls)


def test_a_call_names_every_place_it_used():
    labels = {(u.item, u.check): u.label for u in mapped().calls}
    assert labels["h1", "independent-t"] == (
        "h1 | s1.mean: t1[1,1] | s1.sd: t1[1,1] | s1.n: t1[0,1] | s2.mean: t1[1,2] | s2.sd: t1[1,2] | s2.n: t1[0,2]"
        " | t: r1 | p: t1[1,3], r1 | sidedness: m1 | df: r1")
    # The pairs: the n both summaries print, once per place; and where the
    # paper says the test is paired.
    assert labels["h2", "paired-t"] == (
        "h2 | s3.mean: t2[1,1] | s3.sd: t2[1,1] | s4.mean: t2[2,1] | s4.sd: t2[2,1] | n: t2 caption"
        " | t: r2 | p: r2 | sidedness: m1 | df: r2 | paired: r2")
    assert labels["h4", "chi-squared"] == (
        "h4 | counts[0][0]: t3[3,1] | counts[0][1]: t3[3,2] | counts[1][0]: t3[4,1] | counts[1][1]: t3[4,2]"
        " | p: r4 | sidedness: m1")


def unit_of(units, comparison, check):
    (u,) = [u for u in units if (u.item, u.check) == (comparison, check)]
    return u


def test_units_in_record_order():
    assert [(u.item, u.check, u.metric) for u in mapped().units if u.item.startswith("h")] == [
        ("h1", "independent-t", None), ("h1", "statistic-to-p", "t"),
        ("h2", "paired-t", None), ("h2", "statistic-to-p", "t"),
        ("h3", "one-way-anova", None), ("h3", "f-to-p", None),
        ("h4", "chi-squared", None),
        ("h5", "z-or-q", "z"), ("h6", "z-or-q", "q"),
    ]


def test_a_p_with_groups_but_no_statistic_is_no_group_unit():
    # The p may come from another test (Mann-Whitney, ...): only a printed t
    # or F says which check it is.
    d = raw()
    d["tests"][0]["t"] = []
    assert [u.check for u in mapped(d).units if u.item == "h1"] == []


def test_an_f_stated_paired_is_no_one_way_anova():
    # A repeated-measures F is not a one-way ANOVA; f-to-p still reads p
    # from F.
    d = raw()
    d["tests"][2]["paired"] = [{"text": "paired", "source": {"kind": "text", "paragraph": "r2"}}]
    assert [u.check for u in mapped(d).units if u.item == "h3"] == ["f-to-p"]


def test_a_paired_n_printed_differently_in_one_place_is_not_merged():
    # The caption prints both groups' n, "10" and "11" (invented): one
    # pointer, two places (#65). Merging the pairs' n by pointer alone kept
    # only the first; they differ, so paired-t is a variant group on n.
    xml = (FIXTURES / "jats" / "tests.xml").read_text().replace(
        "after treatment (n = 10).", "after treatment (n = 10 before, 11 after).")
    d = raw()
    d["summaries"][3]["n"] = [{"text": "11", "source": {"kind": "caption", "table": "t2"}}]
    u = unit_of(mapped(d, xml).units, "h2", "paired-t")
    assert isinstance(u, VariantGroup) and u.field == "n"
    assert [v.values["n"] for v in u.variants] == [10, 11]


def test_a_group_that_is_no_summary_is_an_input_error():
    d = raw()
    d["tests"][0]["groups"] = ["s1", "s9"]
    units = mapped(d).units
    u = unit_of(units, "h1", "independent-t")
    assert isinstance(u, Unmapped)
    assert (u.reason, u.fields) == ("input-error", ("groups",))
    assert "'s9'" in u.detail
    assert isinstance(unit_of(units, "h1", "statistic-to-p"), Call)  # needs no group


@pytest.mark.parametrize("test, edit, check, missing", [
    (0, lambda h, d: d["summaries"][1].update(sd=[]), "independent-t", ("s2.sd",)),
    (1, lambda h, d: [d["summaries"][k].update(n=[]) for k in (2, 3)], "paired-t", ("n",)),
    (2, lambda h, d: d["summaries"][6].update(mean=[]), "one-way-anova", ("s7.mean",)),
    (2, lambda h, d: h.update(df2=[]), "f-to-p", ("df2",)),
    (5, lambda h, d: h.update(df=[]), "z-or-q", ("df",)),
    (0, lambda h, d: h.update(df=[]), "statistic-to-p", ("df",)),
])
def test_without_an_input_the_check_needs_a_unit_is_not_mapped(test, edit, check, missing):
    d = raw()
    edit(d["tests"][test], d)
    u = unit_of(mapped(d).units, f"h{test + 1}", check)
    assert isinstance(u, Unmapped)
    assert (u.reason, u.fields) == ("missing-input", missing)


def test_a_table_stated_paired_is_no_chi_squared_unit():
    # McNemar's test of 12 against 4 changes is (12 - 4)² / 16 = 4.0, whatever
    # the 84 others; a chi-squared test of the table gives something else, so
    # a correct paper would be flagged (issue #74).
    d = raw()
    d["tests"][3]["paired"] = d["tests"][1]["paired"]
    assert not [u for u in mapped(d).units if u.check == "chi-squared"]


def test_a_count_not_verified_leaves_the_table_incomplete():
    d = raw()
    d["tests"][3]["counts"][1][0] = [{"text": "118", "source": {"kind": "cell", "table": "t3", "row": 4, "col": 1}}]
    u = unit_of(mapped(d).units, "h4", "chi-squared")
    assert (u.reason, u.fields) == ("missing-input", ("counts[1][0]",))


def test_a_sidedness_printed_differently_is_a_variant_group():
    # m1 says two-sided; an invented second place says one-sided. Every
    # unit that takes the sidedness becomes a variant group.
    d = raw()
    d["tests"][0]["sidedness"].append({"text": "one-sided", "source": {"kind": "text", "paragraph": "r5"}})
    group = unit_of(mapped(d).units, "h1", "statistic-to-p")
    assert isinstance(group, VariantGroup) and group.field == "sidedness"
    assert [(v.variant.label, v.values["sidedness"]) for v in group.variants] == [
        ("variant 1/2 of sidedness", "two-sided"), ("variant 2/2 of sidedness", "one-sided")]


@pytest.mark.parametrize("text", ["these tests", "two-sided and one-sided"])
def test_a_sidedness_stating_neither_side_or_both_is_an_input_error(text):
    xml = (FIXTURES / "jats" / "tests.xml").read_text().replace("were two-sided.", "were two-sided and one-sided.")
    d = raw()
    for h in d["tests"][:4]:
        h["sidedness"][0]["text"] = text
    u = unit_of(mapped(d, xml).units, "h4", "chi-squared")
    assert (u.reason, u.fields) == ("input-error", ("sidedness",))


def test_a_fractional_df_is_an_input_error():
    # A Welch df ("57.35") is no whole number: f-to-p and statistic-to-p
    # take whole-number df only.
    xml = (FIXTURES / "jats" / "tests.xml").read_text().replace("F(2, 57)", "F(2, 57.35)")
    d = raw()
    d["tests"][2]["df2"][0]["text"] = "57.35"
    u = unit_of(mapped(d, xml).units, "h3", "f-to-p")
    assert (u.reason, u.fields) == ("input-error", ("df2",))


@pytest.mark.parametrize("printed, read", [("p = 0·311", "p = 0.311"), ("P<0,001", "P<0.001"), ("n.s.", "n.s.")])
def test_a_p_is_read_as_printed_with_its_decimal_mark(printed, read):
    from dtacheck.pipeline.read import read as read_value
    assert read_value(printed, "p") == read


def test_a_p_printed_as_a_threshold_agrees_with_an_exact_one_and_the_exact_one_is_used():
    # "< .05" claims [0, .05], "= .032" [.0315, .0325]: they overlap, so the
    # call uses the narrower, from the text.
    from dtacheck.pipeline.read import agree, most_precise
    assert agree(["p < .05", "p = .032"], "p") == "agree"
    assert most_precise(["p < .05", "p = .032"], "p", [True, False]) == 1
    assert agree(["p = .03", "p = .04"], "p") == "disagree"


# --- The runner and the corpus summary ------------------------------------------------------

import shutil  # noqa: E402

from dtacheck.pipeline.runner import run_corpus  # noqa: E402

TEST_CHECKS = ("independent-t", "paired-t", "one-way-anova", "chi-squared", "f-to-p", "z-or-q", "statistic-to-p")


def zero():
    return {"papers": 0, "tests": 0, "calls": 0}


def units(tests: int, calls: int | None = None):
    return {"papers": 1, "tests": tests, "calls": tests if calls is None else calls}


@pytest.fixture
def corpus(tmp_path):
    records, papers = tmp_path / "records", tmp_path / "papers"
    records.mkdir()
    papers.mkdir()
    shutil.copy(FIXTURES / "records" / "tests.json", records)
    shutil.copy(FIXTURES / "jats" / "tests.xml", papers / "PMC0000068.xml")
    return records, papers, tmp_path / "out"


def test_corpus_summary_counts_independent_t(corpus):
    s = run_corpus(*corpus)["checks"]["independent-t"]
    no_tier = {"infeasible": zero(), "unusual_rounding": zero(), "feasible": zero(), "not_checkable": zero()}
    assert s == {
        "declaration_source": "none or rule",
        "present": None, "extracted_not_present": None,
        "extraction_failures": {"absent": 0, "no-such-target": 0, "image-table": 0, "duplicate": 0,
                                "not-a-scale": 0},
        "extracted": units(1),
        "not_mapped": {"input-error": zero(), "occurrences-differ": zero(), "missing-input": zero(),
                       "not-declared": zero(), "depends-on-occurrence": zero()},
        "variant_groups": {"agree": zero(), "depends-on-occurrence": zero()},
        "mapped": units(1),
        "input_errors": zero(),
        "results": units(1),
        "checked": units(1),
        # The t, by its df. No test is named, so the book's Afsharpour p has a note, no flag.
        "tiers": {**no_tier, "feasible": units(1)},
        "notes": {"fits-no-computed-test": units(1)},
        "rules": {},
        "not_declared_by": {"not-stated": units(1)},
        "flags": zero(),
    }


@pytest.mark.parametrize("check, tiers, notes", [
    ("paired-t", {"feasible": units(1)}, {"fits-ordinary-p": units(1)}),
    ("one-way-anova", {"feasible": units(1)}, {"fits-ordinary-p": units(1)}),
    ("f-to-p", {"not_checkable": units(1)}, {"fits-ordinary-p": units(1)}),
    ("z-or-q", {"not_checkable": units(2)}, {"fits-ordinary-p": units(2)}),  # h5's Z, h6's Q
    # h1's t(58) = 0.49, h2's t(9) = 0.92
    ("statistic-to-p", {"not_checkable": units(2)}, {"fits-no-computed-test": units(1), "fits-ordinary-p": units(1)}),
])
def test_corpus_summary_counts_every_test_check(corpus, check, tiers, notes):
    s = run_corpus(*corpus)["checks"][check]
    assert s["declaration_source"] == "none or rule"
    assert {t: c for t, c in s["tiers"].items() if c != zero()} == tiers
    assert s["input_errors"] == zero()
    assert s["notes"] == notes
    assert "scale" not in s


def test_an_unnamed_p_alone_is_counted_by_its_note(corpus):
    # h4 prints a table and a p, no χ²: not a flag, not a pass, but counted.
    s = run_corpus(*corpus)["checks"]["chi-squared"]
    assert {t: c for t, c in s["tiers"].items() if c != zero()} == {"not_checkable": units(1)}
    assert s["notes"] == {"test-not-named": units(1)}


def test_per_paper_results(corpus):
    _, _, out = corpus
    run_corpus(*corpus)
    doc = json.loads((out / "tests.json").read_text())
    assert [(r["item"], r["check"], r["tier"]) for r in doc["results"]] == [
        ("h1", "independent-t", "feasible"),
        ("h1", "statistic-to-p", "not_checkable"),
        ("h2", "paired-t", "feasible"),
        ("h2", "statistic-to-p", "not_checkable"),
        ("h3", "one-way-anova", "feasible"),
        ("h3", "f-to-p", "not_checkable"),
        ("h4", "chi-squared", "not_checkable"),
        ("h5", "z-or-q", "not_checkable"),
        ("h6", "z-or-q", "not_checkable"),
    ]
    paired = doc["results"][2]
    assert paired["sources"]["paired"] == ["r2"] and paired["declaration_source"] == "none"
    assert doc["results"][6]["inputs"]["table"] == [[9, 57], [117, 325]]
    # h1's p, printed in Table 1 and in the text, is the only value printed
    # twice, and it agrees.
    agreement = doc["occurrence_agreement"]
    assert (agreement["several"], agreement["agree"], agreement["disagree"]) == (1, 1, 0)


def test_a_test_value_not_where_it_points_counts_for_the_checks_that_take_it(corpus):
    records, _, _ = corpus
    d = raw()
    d["tests"][2]["df2"].append({"text": "58", "source": {"kind": "caption", "table": "t3"}})
    (records / "tests.json").write_text(json.dumps(d))
    checks = run_corpus(*corpus)["checks"]
    assert checks["f-to-p"]["extraction_failures"]["absent"] == 1
    assert checks["one-way-anova"]["extraction_failures"]["absent"] == 1  # it takes the df too
    assert checks["chi-squared"]["extraction_failures"]["absent"] == 0


def test_present_from_the_inventory(corpus, tmp_path):
    # An invented stored inventory: Table 1 prints both groups' mean (SD)
    # beside a p, and the text t(58) = 0.49 (independent-t, table form);
    # the text prints F(2, 57) with its p (f-to-p); nothing else.
    from dtacheck.extract.inventory import QUANTITIES, STATEMENTS
    from dtacheck.pipeline.inventory import Inventory

    forms = {"independent_t": "table", "f_to_p": "text"}
    inv = Inventory.model_validate({
        "document": "PMC0000068", "tables": {"markup": ["t1", "t2", "t3"], "image": []}, "supplements": [],
        "figures": [], "quantities": {q: {"form": forms.get(q, "absent")} for q in QUANTITIES},
        "statements": {s: [] for s in STATEMENTS},
        "llm": {"key": {"model": "test:fake", "prompt_sha": "p", "document_sha": "d"}, "request": {},
                "model_reported": None, "cached": True},
    })
    stored = tmp_path / "inventory"
    stored.mkdir()
    (stored / "PMC0000068.json").write_text(inv.model_dump_json())
    checks = run_corpus(*corpus, inventory=stored)["checks"]
    assert {c: checks[c]["present"] for c in TEST_CHECKS} == {
        "independent-t": {"papers": 1}, "paired-t": {"papers": 0}, "one-way-anova": {"papers": 0},
        "chi-squared": {"papers": 0}, "f-to-p": {"papers": 1}, "z-or-q": {"papers": 0},
        "statistic-to-p": {"papers": 0},
    }


def test_one_wrong_p_beside_a_t_is_two_flags_and_one_flagged_item():
    """Decided on #68 (2026-12-23). Means 12.0 and 10.0, SD 2.0, n = 20 each:
    t = 2 / (2 × sqrt(2/20)) = 3.16 with df 38, p = .003. Printed p = .50:
    independent-t (from the summaries) and statistic-to-p (from the t, a t test by name) both
    flag it; the paper has one flagged item, the test."""
    from dtacheck.pipeline.runner import run_paper, summarise

    text = "Means 12.0 and 10.0 (SD 2.0, n = 20 each), t test, t = 3.16, df = 38, p = .50."
    xml = (f'<article><front><article-meta><article-id pub-id-type="pmcid">P</article-id></article-meta></front>'
           f'<body><sec id="s"><title>R</title><p id="p">{text}</p></sec></body></article>')

    def at(value):
        return [{"text": value, "source": {"kind": "text", "paragraph": "p"}}]

    record = PaperRecord.model_validate({
        "document": "P", "comparisons": [],
        "summaries": [{"id": i, "mean": at(m), "sd": at("2.0"), "n": at("20")} for i, m in (("s1", "12.0"), ("s2", "10.0"))],
        "tests": [{"id": "h1", "groups": ["s1", "s2"], "t": at("3.16"), "df": at("38"), "p": at("p = .50"), "test": at("t test")}]})
    summary = summarise([run_paper("P", record, parse_jats(xml.encode()))], [])
    assert {c: s["flags"]["calls"] for c, s in summary["checks"].items() if s["flags"]["calls"]} == {
        "independent-t": 1, "statistic-to-p": 1}
    assert summary["flags"] == {"papers": 1, "items": 1}
