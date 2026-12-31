"""The rules `statistic-name` and `ordinary-p` on regression rows (issue #80,
ADR 0023; src/dtacheck/pipeline/regression_rules.py). All papers are invented.

The row is the hand-worked one of tests/test_regression_declared.py: B = 0.52,
SE = 0.21, t = 2.48 and p = .015 with 96 df agree; read as a z, p = .013. A
Wald χ² of 6.13 (= 2.476²) has p = .013; 5.40 (a likelihood-ratio χ², p = .020)
is not (B / SE)². Without a df, as here, p may be from a t with any: only one below
the z tail can be wrong (.0001; no reading gives less than .0006).
"""

import pytest

from invented import document, result_of, run

METHODS = "Blood pressure was modelled by linear regression."


def in_table(header, statistic="2.48", p=".013", methods=METHODS, caption="Regression of blood pressure", p_header="p",
             b_header="B", footnotes=(), label="Age", more=()):
    doc = document({"Statistical analysis": [methods, *more], "Results": "Table 1 gives the model."},
                   [dict(rows=[["Variable", b_header, "SE", header, p_header], [label, "0.52", "0.21", statistic, p]],
                         caption=caption, footnotes=footnotes)])
    return of(doc, coefficient="0.52 @ t1[1,1]", se="0.21 @ t1[1,2]", statistic=f"{statistic} @ t1[1,3]", p=f"{p} @ t1[1,4]")


def in_text(label, statistic="2.48", p=".013", methods=METHODS):
    doc = document({"Statistical analysis": methods,
                    "Results": f"Blood pressure rose with age (B = 0.52, SE 0.21, {label}{statistic}, p = {p})."})
    return of(doc, coefficient="0.52 @ p2", se="0.21 @ p2", statistic=f"{statistic} @ p2", p=f"p = {p} @ p2")


def of(doc, **row):
    return result_of(run(doc, regressions=[row]), "regression")


def declared(call):
    return call.values.get("statistic_name"), call.values.get("ordinary_p")


def blockers(call):
    return {w.rule: w.blocker for w in call.withheld}


# --- The label -----------------------------------------------------------------------------------

LABELS = [("t", "t"), ("t value", "t"), ("t-statistic", "t"), ("T", "t"), ("t (96)", "t"), ("z", "z"), ("Z value", "z"),
          ("z-score", "z"), ("Wald", "wald"), ("Wald χ²", "wald"), ("Wald statistic", "wald"), ("Wald chi-squared", "wald"),
          ("Wald (χ2)", "wald"), ("Wald z", "wald")]


@pytest.mark.parametrize("header, name", LABELS)
def test_a_column_header_names_the_statistic(header, name):
    call, result = in_table(header)
    assert declared(call) == (name, True)
    assert result.tier.value == "feasible"
    assert call.rules == ("statistic-name", "ordinary-p")


@pytest.mark.parametrize("label, name", [
    ("t = ", "t"), ("t(96) = ", "t"), ("t96 = ", "t"), ("z = ", "z"), ("t-value: ", "t"), ("t value of ", "t"), ("Wald = ", "wald"),
    ("Wald χ2 = ", "wald"), ("Wald χ²(1) = ", "wald"), ("Wald χ2(1, N = 98) = ", "wald"), ("Wald ", "wald"),
])
def test_the_words_before_the_value_name_the_statistic(label, name):
    assert declared(in_text(label)[0]) == (name, True)


UNKNOWN = ["Statistic", "Test statistic", "χ²", "Chi-squared", "F", "t/z", "LR χ²", "Score", "Wald χ²(3)", "Wald F", "Estimate"]


@pytest.mark.parametrize("header", UNKNOWN)
def test_other_headers_declare_nothing(header):
    call, result = in_table(header)
    assert declared(call) == (None, None)
    assert result.tier.value == "not_checkable"


@pytest.mark.parametrize("label", ["χ2 = ", "F = ", "F(1, 96) = ", "statistic ", "", "LR χ2 = ", "Wald χ2(3) = "])
def test_other_words_before_the_value_declare_nothing(label):
    assert declared(in_text(label)[0]) == (None, None)


def test_places_that_name_it_differently_declare_nothing():
    doc = document({"Results": "Blood pressure rose with age (t = 2.48)."},
                   [dict(rows=[["Variable", "B", "SE", "z", "p"], ["Age", "0.52", "0.21", "2.48", ".013"]])])
    call, _ = of(doc, coefficient="0.52", se="0.21", statistic=["2.48 @ p1", "2.48 @ t1[1,3]"], p=".013")
    assert blockers(call)["statistic-name"] == "methods-differ"


# --- What follows ----------------------------------------------------------------------------------

def test_a_named_statistic_that_is_not_b_over_se_is_flagged_and_an_unnamed_one_noted():
    assert in_table("Wald", "5.40", ".020")[1].tier.value == "infeasible"
    for header in ("χ²", "Statistic", "LR χ²"):
        _, result = in_table(header, "5.40", ".020")
        assert result.tier.value == "not_checkable"
        assert [n.code for n in result.notes] == ["fits-no-computed-test", "fits-ordinary-p"]


def test_a_wrong_p_beside_a_named_statistic_is_flagged():
    assert in_table("t", p=".0001")[1].tier.value == "infeasible"


def test_the_result_names_the_rules_and_their_places():
    doc = document({"Results": "See Table 1."}, [dict(rows=[["", "B", "SE", "t", "p"], ["Age", "0.52", "0.21", "2.48", ".013"]])])
    (r,) = run(doc, regressions=[dict(coefficient="0.52", se="0.21", statistic="2.48", p=".013")]).to_json()["results"]
    assert r["declaration"] == {"rule": "statistic-name + ordinary-p",
                                "places": {"statistic_name": ["t1[0,3]"], "ordinary_p": ["t1[0,3]"]}}


# --- The test the paper names for the model ----------------------------------------------------------

@pytest.mark.parametrize("methods", [
    "Coefficients were tested with Wald tests.",
    "P values are from the Wald test.",
    "Significance was assessed with the Wald chi-squared statistic.",
    "Regression coefficients were tested with two-sided t tests.",
    "We report t tests of the regression coefficients.",
])
def test_a_named_test_of_the_model_declares_the_ordinary_p_only(methods):
    call, result = in_table("Statistic", methods=methods)
    assert declared(call) == (None, True)
    assert result.tier.value == "feasible"
    assert in_table("Statistic", p=".0001", methods=methods)[1].tier.value == "infeasible"


def test_it_serves_a_row_without_a_statistic():
    doc = document({"Statistical analysis": "Coefficients were tested with Wald tests.",
                    "Results": "Blood pressure rose with age (B = 0.52, SE 0.21, p = .0001)."})
    call, result = of(doc, coefficient="0.52", se="0.21", p="p = .0001")
    assert declared(call) == (None, True) and result.tier.value == "infeasible"


@pytest.mark.parametrize("methods", [
    "Groups were compared with t tests and associations with linear regression.",
    "Odds ratios are given with Wald confidence intervals.",
    "Odds ratios are given with 95% Wald CIs.",
    "The Wald test was not used.",
])
def test_words_that_name_no_test_of_the_model(methods):
    assert blockers(in_table("Statistic", methods=methods)[0])["ordinary-p"] == "not-stated"


def test_a_test_named_outside_the_methods_is_about_other_values():
    doc = document({"Results": ["In another cohort a Wald test was used.", "Blood pressure rose with age (B = 0.52, SE 0.21, p = .300)."]})
    call, _ = of(doc, coefficient="0.52", se="0.21", p="p = .300")
    assert declared(call) == (None, None)


# --- What stops the ordinary p -------------------------------------------------------------------------

@pytest.mark.parametrize("words", [
    "P values are from likelihood ratio tests.",
    "Likelihood-ratio chi-squared statistics are given.",
    "The variable was kept if the LR test was significant.",
    "We used Firth's correction for rare events.",
    "Penalized logistic regression was used.",
    "Penalised maximum likelihood was used.",
    "Profile likelihood confidence intervals are given.",
    "Cluster-robust standard errors were used.",
    "Standard errors were clustered by hospital.",
    "Robust standard errors were used.",
    "The sandwich estimator was used.",
    "Models were fitted with generalized estimating equations.",
    "A linear mixed model with a random intercept was fitted.",
    "Degrees of freedom follow Satterthwaite.",
    "Missing values were handled by multiple imputation.",
    "Standard errors were bootstrapped.",
    "P values were adjusted with the Bonferroni method.",
    "All p values were corrected for multiple testing.",
    "Tukey's test was used post hoc.",
    "P values are from likelihood ratio comparisons.",
    "Likelihood-ratio-based p values are given.",
    "P values were derived from the likelihood ratio.",
    "P values were calculated using likelihood ratio (LR) tests.",
    "Predictors were tested with the likelihood ratio.",
    "LR-based p values are given.",
    "Sensitivity and positive likelihood ratios are given, and models were compared with likelihood ratio tests.",
    "P values were obtained by analysis of deviance.",
    "P values are from comparing nested models by their deviance.",
    "P values follow the change in \u22122 log-likelihood.",
    "P values are from the change in deviance.",
    "Significance was tested with \u22122LL differences.",
    "Type III tests gave the p values.",
    "Rao's score statistic was used.",
    "P values used Kenward-Roger df.",
    "Degrees of freedom were the number of schools minus one.",
    "P values account for the nesting of pupils in schools.",
    "A generalised linear mixed model was used.",
    "Models were fitted by restricted maximum likelihood.",
    "The standard errors are robust.",
    "Heteroskedasticity-consistent standard errors (HC3) were used.",
    "Exact logistic regression was used for rare events.",
])
def test_one_such_word_anywhere_stops_the_ordinary_p(words):
    call, result = in_table("t", p=".300", more=[words])
    assert declared(call)[1] is None and blockers(call)["ordinary-p"] == "p-changed"
    assert result.tier.value == "feasible"  # the statistic is still tested
    assert declared(in_table("Statistic", p=".300", methods=f"Wald tests were used. {words}")[0]) == (None, None)


@pytest.mark.parametrize("words", [
    "The positive likelihood ratio was 4.2.",
    "Test W had a likelihood ratio of 4.2 (LR+).",
    "No correction for multiple testing was made.",
    "Odds ratios were adjusted for age.",
    "The findings were robust.",
    "Positive and negative likelihood ratios were computed.",
    "Likelihood ratios were calculated with 95% confidence intervals.",
    "The likelihood ratio of a positive test was 4.2.",
    "Sensitivity, specificity and likelihood ratio are given.",
    "LR+ and LR\u2212 are given.",
    "The summary likelihood ratio was high.",
    "The LR+ was 4.2 and the LR- 0.3.",
    "The negative likelihood ratio (LR\u2212) was 0.3 for the index test.",
    "This was a nested case-control study.",
    "Patients had type 2 diabetes.",
])
def test_words_that_say_nothing_about_p(words):
    assert declared(in_table("t", more=[words])[0]) == ("t", True)


def test_exact_stops_a_z_or_wald_row_but_not_a_t():
    words = "Exact p values are reported."  # of a t: not rounded to a threshold
    assert declared(in_table("t", more=[words])[0]) == ("t", True)
    for header in ("z", "Wald"):
        assert blockers(in_table(header, more=[words])[0])["ordinary-p"] == "p-changed"


@pytest.mark.parametrize("change", [
    dict(p_header="Adjusted p"), dict(p_header="p (adjusted)"), dict(p_header="p adj."), dict(p_header="p for trend"),
    dict(label="Age × sex interaction"), dict(footnotes=("Weighted by sampling fraction.",)), dict(p_header="q value"),
    dict(p_header="Corrected p"),
])
def test_words_at_the_p_stop_the_ordinary_p(change):
    call, _ = in_table("t", **change)
    assert declared(call) == ("t", None)


def test_a_model_or_an_adjusted_ratio_at_the_p_does_not():
    call, _ = in_table("Wald", b_header="Adjusted OR", caption="Multivariable logistic regression model, adjusted for sex")
    assert declared(call) == ("wald", True)


# --- What stops the statistic's name -------------------------------------------------------------------

@pytest.mark.parametrize("change", [
    dict(footnotes=("Statistics are from likelihood ratio tests.",)),
    dict(caption="Firth logistic regression"),
    dict(b_header="Standardized β"),
    dict(b_header="Std. β"),
    dict(footnotes=("SE from 1000 bootstrap samples.",)),
])
def test_words_at_the_row_stop_the_name(change):
    call, _ = in_table("t", **change)
    assert declared(call) == (None, None)
    assert blockers(call)["statistic-name"] == "not-b-over-se"


@pytest.mark.parametrize("note", ["\u22122 log likelihood = 240.1; Nagelkerke R² = .21.", "Residual deviance: 240.1 on 96 df.", "\u22122LL 240.1."])
def test_a_measure_of_the_models_fit_does_not(note):
    assert declared(in_table("Wald", footnotes=(note,))[0]) == ("wald", True)


def test_an_unstandardized_coefficient_does_not():
    assert declared(in_table("t", b_header="Unstandardized B")[0]) == ("t", True)
