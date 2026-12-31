"""The rule `named-test` (issue #84, ADR 0017, 0020;
src/dtacheck/pipeline/named_test.py): which test the paper names behind a
p printed without a chi-squared statistic.

Hand-checked with SciPy: 18 of 51 against 22 of 49 ([[18, 33], [22, 27]])
gives p = .327 by Pearson's test and .415 by Fisher's; 12 of 16 against 28
of 64 ([[12, 4], [28, 36]]) .0253 by Pearson's, .0504 by Yates's and .0482
by Fisher's.
"""

import pytest

from invented import document, result_of, run

CHI = "Categorical variables were compared with the chi-squared test."


def paper(methods=CHI, quoted=("chi-squared test",), counts=(("18", "33"), ("22", "27")), p=".33", head="p", label="Smoker",
          caption="Characteristics.", footnotes=(), tables=(), more=(), third=False, **facts):
    (a, b), (c, d) = counts
    doc = document({"Statistical analysis": methods, "Results": "Groups were compared."}, [
        {"rows": [("Characteristic", "Cases", "Controls", head), (label, a, c, p), (f"No {label.lower()}", b, d, ""), *more],
         "caption": caption, "footnotes": footnotes}, *tables])
    at = " @ t1[{},{}]"
    test = {"variable": label.split("^")[0] + " @ t1[1,0]", "p": p.split("^")[0].split("p = ")[-1] + " @ t1[1,3]", "test": quoted,
            "counts": [[a + at.format(1, 1), c + at.format(1, 2)], [b + at.format(2, 1), d + at.format(2, 2)]]
            + ([[more[0][k] + at.format(3, k) for k in (1, 2)]] if third else []), **facts}
    return run(doc, tests=[test])


def named(**kw):
    """The test declared, or the blocker."""
    call, _ = result_of(paper(**kw), "chi-squared")
    (blocker,) = [w.blocker for w in call.withheld] or [None]
    return call.values.get("test") or blocker


def tier(**kw):
    return result_of(paper(**kw), "chi-squared")[1].tier.value


def test_a_p_alone_is_tested_by_the_test_named_in_the_methods():
    assert named() == "chi-squared"
    assert tier(p=".33") == "feasible"
    assert tier(p=".03") == "infeasible"
    # Fisher's p passes too: papers use "chi-squared" for the family (ADR 0017).
    assert tier(p=".415") == "feasible"


def test_the_result_names_the_rule_and_its_places():
    (r,) = [r for r in paper().to_json()["results"] if r["check"] == "chi-squared"]
    assert r["declaration"] == {"rule": "named-test", "places": {"test": ["p1"]}}


@pytest.mark.parametrize("words", ["χ2 test", "χ² test", "Chi-square test", "chi square tests", "Pearson's chi-squared", "Pearson χ2"])
def test_ways_to_write_it(words):
    assert named(methods=f"Proportions were compared by {words}.", quoted=(words,)) == "chi-squared"


@pytest.mark.parametrize("sentence, quoted, test", [
    ("Groups were compared with Fisher's exact test.", "Fisher's exact test", "fisher"),
    ("Groups were compared with the chi-squared or Fisher's exact test, as appropriate.", "chi-squared or Fisher's exact test", "chi-squared"),
    ("Groups were compared with the t test or the chi-squared test.", "t test or the chi-squared test", "chi-squared"),
    ("Paired proportions were compared with McNemar's test.", "McNemar's test", "other"),
    ("Groups were compared with the Cochran-Armitage trend test.", "Cochran-Armitage trend test", "other"),
    ("Groups were compared with the Mann-Whitney U test.", "Mann-Whitney U test", "other"),
    ("P values are from logistic regression.", "logistic regression", "other"),
    ("Groups were compared with the likelihood ratio chi-squared test.", "likelihood ratio chi-squared test", "chi-squared"),
])
def test_what_each_name_declares(sentence, quoted, test):
    assert named(methods=sentence, quoted=(quoted,)) == test


def test_fishers_test_alone_is_fishers():
    kw = {"methods": "Groups were compared with Fisher's exact test.", "quoted": ("Fisher's exact test",)}
    assert tier(p=".415", **kw) == "feasible"
    assert tier(p=".327", **kw) == "infeasible"  # Pearson's


def test_fisher_quoted_where_the_paper_also_uses_chi_squared():
    # Which of the two gave this p is not said, unless the table says it.
    methods = CHI + " Fisher's exact test was used for small counts."
    kw = {"methods": methods, "quoted": ("Fisher's exact test",)}
    assert named(**kw) == "chi-squared"
    note = {"label": "Smoker^1", "footnotes": ("Fisher's exact test.",), "quoted": ("Fisher's exact test @ t1 fn1",)}
    assert named(methods=methods, **note) == "fisher"


def test_silence_and_unknown_names_declare_nothing():
    kw = {"methods": "Groups were compared.", "p": ".03"}
    assert named(quoted=(), **kw) == "not-stated"
    assert tier(quoted=(), **kw) == "not_checkable"
    assert named(methods="Groups were compared by the method of Doe.", quoted=("method of Doe",)) == "no-pattern"
    # The rule reads quoted words only: it does not search for a name itself.
    assert named(quoted=()) == "not-stated"


@pytest.mark.parametrize("more", [
    "P values were adjusted by the Bonferroni method.",
    "The Holm procedure was applied to all p values.",
    "P values were corrected for multiple comparisons.",
    "The false discovery rate was controlled at 5%.",
    "P values were obtained by Monte Carlo simulation.",
    "Clustering was accounted for by GEE.",
    "The analysis used survey weights and the Rao-Scott correction.",
])
def test_what_changes_a_p_stops_the_rule(more):
    assert named(methods=f"{CHI} {more}", p=".03") == "p-changed"
    assert tier(methods=f"{CHI} {more}", p=".03") == "not_checkable"


def test_a_trend_test_stops_the_rule_on_a_larger_table():
    # On a 2x2 table a trend test is a chi-squared test (its N or N - 1 form).
    methods = CHI + " Chi-squared tests for trend were used for ordered variables."
    assert named(methods=methods) == "chi-squared"
    assert named(methods=methods, more=(("Ex-smoker", "10", "12", ""),), third=True) == "p-changed"


@pytest.mark.parametrize("more", [
    "No adjustment was made for multiple comparisons.",
    "P values were not corrected for multiple testing.",
    "Estimates of the regression model were adjusted for age.",
])
def test_what_does_not_change_a_p(more):
    assert named(methods=f"{CHI} {more}") == "chi-squared"


def test_words_at_the_p_itself():
    for kw in ({"head": "Adjusted p"}, {"head": "p for trend"}, {"caption": "Weighted characteristics."},
               {"p": ".03^1", "footnotes": ("From logistic regression.",)}, {"head": "p (McNemar)"}):
        assert named(**kw) == "p-changed", kw
    # A note no cell of the row cites is of other rows.
    assert named(footnotes=("Age: Mann-Whitney test.",)) == "chi-squared"


def test_a_name_in_another_table_is_not_this_ps():
    other = {"rows": [("Marker", "p"), ("A", ".5")], "caption": "Markers, chi-squared test."}
    assert named(methods="Groups were compared.", quoted=("chi-squared test @ t2 caption",), tables=(other,)) == "stated-elsewhere"
    assert named(methods="Groups were compared.", caption="Characteristics (chi-squared test).", quoted=("chi-squared test",)) == "chi-squared"
    # A footnote only the other row cites:
    kw = {"methods": "Groups were compared.", "more": (("Statins^1", "1", "2", ".5"),), "footnotes": ("Fisher's exact test.",)}
    assert named(quoted=("Fisher's exact test",), **kw) == "stated-elsewhere"


def test_a_p_beside_its_chi_squared_needs_no_name():
    # The statistic says itself which test it is; a name that is stated is
    # still passed on (a trend test declared "other" is not tested).
    r = paper(methods="Groups were compared.", quoted=(), p="χ2 = 0.96, p = .33", chi2="0.96 @ t1[1,3]")
    _, result = result_of(r, "chi-squared")
    assert result.tier.value == "feasible"


# --- Found in review (2026-12-28) -----------------------------------------------------------------

@pytest.mark.parametrize("more, expected", [
    ("P values were corrected with the Bonferroni method, as the tests were not independent.", "p-changed"),
    ("P values were corrected with the Bonferroni method as the tests were not independent.", "p-changed"),
    ("The tests were not independent, so a Bonferroni correction was applied.", "p-changed"),
    ("No correction for multiple testing was applied.", "chi-squared"),
    ("P values were not adjusted for multiple comparisons.", "chi-squared"),
    ("Adjustment for multiple comparisons was not made.", "chi-squared"),
])
def test_only_a_denied_correction_is_none(more, expected):
    assert named(methods=f"{CHI} {more}") == expected


def test_a_note_that_names_both_tests_of_which_one_was_quoted():
    note = {"methods": "Groups were compared.", "footnotes": ("P values are from the chi-squared test or Fisher's exact test.",),
            "quoted": ("Fisher's exact test",)}
    assert named(**note) == "chi-squared" and tier(p=".327", **note) == "feasible"


# --- Found in review (2026-12-31) -----------------------------------------------------------------

@pytest.mark.parametrize("words, expected", [
    ("Pearson's or Fisher's exact test", "chi-squared"),
    ("Fisher's exact test or Pearson's test", "chi-squared"),
    ("Fisher's exact test or x2 test", "chi-squared"),
    ("chi or Fisher's exact test", "chi-squared"),
    ("Fisher's exact test or the z test", "chi-squared"),  # the z test of two proportions is Pearson's
    ("Fisher's exact test or the t test", "fisher"),  # for other data
    ("Fisher's exact test or Barnard's test", "no-pattern"),
    ("chi-squared test or Barnard's test", "no-pattern"),
])
def test_every_test_of_a_quote_counts(words, expected):
    kw = {"methods": f"Groups were compared with {words}.", "quoted": (words,)}
    assert named(**kw) == expected
    if expected != "fisher":
        assert tier(p=".327", **kw) != "infeasible"  # Pearson's own p


@pytest.mark.parametrize("more, expected", [
    ("All P values were adjusted for age and sex.", "p-changed"),
    ("Adjusted P values are reported.", "p-changed"),
    ("P values were multiplied by the number of tests.", "p-changed"),
    ("Post hoc tests were corrected by Tukey's method.", "p-changed"),
    ("P values were not adjusted.", "chi-squared"),
    ("Unadjusted P values are reported.", "chi-squared"),
    ("P values were corrected for continuity.", "chi-squared"),
])
def test_p_values_adjusted_in_the_methods(more, expected):
    assert named(methods=f"{CHI} {more}") == expected
