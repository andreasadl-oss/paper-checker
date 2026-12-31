"""The rules on a comparison's confidence intervals (issue #75, ADR 0020;
src/dtacheck/pipeline/interval_rules.py): the method the paper names, the
level, and one result per patient.

Seen through the runner on an invented paper: 50 with and 50 without the
condition, 45 and 40 correct. SciPy (`binomtest(...).proportion_ci`) gives
for 45/50 the Wilson interval 78.6-95.7 and the Clopper-Pearson interval
78.2-96.7; for 40/50 67.0-88.8 and 66.3-90.0; at 90%, for 45/50, Wilson
80.8-95.0.
"""

import pytest

from invented import document, result_of, run

WILSON = "95% confidence intervals were calculated with the Wilson score method."
RESULTS = "Of 100 patients, 50 had the disease and 50 did not."


def paper(methods=WILSON, quoted=("Wilson score method",), sens="90.0% (78.6-95.7)", spec="80.0% (67.0-88.8)",
          results=(), caption="Accuracy.", footnotes=(), head=("Test", "Sensitivity (95% CI)", "Specificity (95% CI)"),
          label="Assay", section="Statistical analysis", more=(), size=RESULTS, facts=None):
    """The paper with one row of results, and what the runner makes of it."""
    results = [results] if isinstance(results, str) else list(results)
    doc = document({section: methods, "Results": [size, *results]}, [
        {"rows": [head, (label, sens, spec), *more], "caption": caption, "footnotes": footnotes}])

    def limits(name, cell, col):
        value, (lower, upper) = cell.split(" (")[0], cell.split("(")[1].split(")")[0].split("-")
        return {name: f"{value} @ t1[1,{col}]", f"{name}_ci_lower": f"{lower} @ t1[1,{col}]",
                f"{name}_ci_upper": f"{upper} @ t1[1,{col}]"}

    c = {"n_pos": "50 @ p2", "n_neg": "50 @ p2", **limits("sensitivity", sens, 1), **limits("specificity", spec, 2),
         "ci_method": quoted, **(facts or {})}
    return run(doc, comparisons=[c])


DECLARATIONS = ("method", "level_95", "one_result_per_patient")


def declared(metric="sensitivity", **kw):
    call, _ = result_of(paper(**kw), "sens-spec-ci", metric)
    return tuple(call.values.get(k) for k in DECLARATIONS)


def tier(metric="sensitivity", **kw):
    return result_of(paper(**kw), "sens-spec-ci", metric)[1].tier.value


def withheld(rule, metric="sensitivity", **kw):
    call, _ = result_of(paper(**kw), "sens-spec-ci", metric)
    return [w.blocker for w in call.withheld if w.rule == rule]


# --- The method -------------------------------------------------------------------------------

def test_a_method_named_in_the_statistics_section_covers_every_interval():
    assert declared() == ("wilson", True, True)
    assert declared("specificity") == ("wilson", True, True)
    assert tier() == tier("specificity") == "feasible"
    # The Clopper-Pearson interval is not what the paper says it is.
    assert tier(sens="90.0% (78.2-96.7)") == "infeasible"


def test_the_result_names_the_rules_and_their_places():
    results = paper().to_json()["results"]
    (r,) = [r for r in results if r["check"] == "sens-spec-ci" and r["inputs"]["metric"] == "sensitivity"]
    assert r["declaration_source"] == "rule"
    assert r["declaration"] == {"rule": "ci-method + ci-level + one-per-patient",
                                "places": {"method": ["p1"], "level": ["t1[0,1]"], "unit": []}}


@pytest.mark.parametrize("sentence, name, method", [
    ("Exact 95% confidence intervals were computed according to Clopper and Pearson.", "Clopper and Pearson", "clopper-pearson"),
    ("We report 95% CIs based on the exact binomial distribution.", "exact binomial", "exact"),
    ("Confidence intervals (95% CI) used the Agresti–Coull method.", "Agresti–Coull", "agresti-coull"),
    ("95% confidence intervals were adjusted Wald intervals.", "adjusted Wald", "agresti-coull"),
    ("95% CIs were Wald intervals.", "Wald", "wald"),
    ("95% CIs were obtained by the normal approximation.", "normal approximation", "wald"),
    ("95% Jeffreys intervals are given.", "Jeffreys", "jeffreys"),
    ("95% CIs were mid-P exact intervals.", "mid-P", "mid-p"),
    ("95% CIs were calculated on the logit scale.", "logit", "logit"),
    ("95% profile likelihood confidence intervals are given.", "profile likelihood", "likelihood-ratio"),
    ("95% CIs were obtained by bootstrapping with 1000 samples.", "bootstrapping", "other"),
    ("95% credible intervals are given.", "credible", "other"),
    ("Proportions are given with 95% score intervals.", "score intervals", "wilson"),
])
def test_names_of_methods(sentence, name, method):
    assert declared(methods=sentence, quoted=(name,))[0] == method


@pytest.mark.parametrize("sentence, quoted", [
    ("95% confidence intervals were calculated.", ()),  # silence
    ("95% confidence intervals were calculated.", ("95% confidence intervals were calculated",)),  # no name in it
])
def test_no_method_named_is_not_declared(sentence, quoted):
    assert declared(methods=sentence, quoted=quoted) == (None, True, True)
    assert withheld("ci-method", methods=sentence, quoted=quoted) == ["not-stated"]
    # Neither a flag nor a pass: only the note whether a method fits (ADR 0016).
    for cell, note in (("90.0% (78.6-95.7)", "fits-computed-method"), ("90.0% (60.0-99.9)", "fits-no-computed-method")):
        _, result = result_of(paper(methods=sentence, quoted=quoted, sens=cell), "sens-spec-ci", "sensitivity")
        assert (result.tier.value, [n.code for n in result.notes]) == ("not_checkable", [note])


def test_a_name_that_is_not_recognised_is_not_declared():
    # "Binomial" is several methods; the other words name none the rule knows.
    for name in ("binomial", "method of Doe and Roe"):
        given = f"95% confidence intervals were calculated with the {name}."
        assert withheld("ci-method", methods=given, quoted=(name,)) == ["no-pattern"]


def test_a_method_the_extractor_did_not_quote_is_not_declared():
    assert withheld("ci-method", quoted=()) == ["not-stated"]


def test_a_method_named_for_one_metric_covers_that_one_only():
    text = "95% CIs were calculated with the Wilson method for sensitivity and the Wald method for specificity."
    quoted = ("Wilson method", "Wald method")
    assert declared("sensitivity", methods=text, quoted=quoted)[0] == "wilson"
    assert declared("specificity", methods=text, quoted=quoted)[0] == "wald"


@pytest.mark.parametrize("text", [
    "95% CIs were calculated with the Wilson method, and for the AUC by bootstrapping.",
    "Wilson 95% CIs are given for sensitivity and specificity, and bootstrap CIs for the area under the curve.",
    "95% CIs for sensitivity and specificity were calculated by the Wilson method; those for AUCs with DeLong's method.",
    "95% CIs were Wilson intervals. The confidence interval of the difference in sensitivity was that of Newcombe.",
    "95% CIs were Wilson intervals. Odds ratios are given with Wald confidence intervals.",
    "95% CIs were calculated with the Wilson method instead of the Wald method.",
    "95% CIs were Wilson intervals. Groups were compared with Fisher's exact test (95% confidence).",
])
def test_a_method_for_another_quantity_is_left_out(text):
    for metric in ("sensitivity", "specificity"):
        assert declared(metric, methods=text, quoted=("Wilson",))[0] == "wilson"


def test_a_quote_about_the_auc_does_not_stop_the_rule():
    text = WILSON + " The interval of the AUC is DeLong's."
    assert declared(methods=text, quoted=("Wilson score method", "DeLong's"))[0] == "wilson"


def test_two_methods_for_one_interval_declare_nothing():
    text = "95% CIs were calculated with the Wilson method. Clustered data were given bootstrap confidence intervals."
    assert withheld("ci-method", methods=text, quoted=("Wilson method",)) == ["methods-differ"]
    text = "95% CIs were calculated with the Wilson or the Clopper-Pearson method."
    assert withheld("ci-method", methods=text, quoted=("Wilson",)) == ["methods-differ"]
    text = "95% CIs for sensitivity and specificity were Wilson and Wald intervals, respectively."
    assert withheld("ci-method", methods=text, quoted=("Wilson",)) == ["methods-differ"]


def test_a_tables_own_method_goes_before_the_statistics_section():
    own = {"footnotes": ("Confidence intervals by the Clopper-Pearson method.",)}
    assert declared(quoted=("Wilson score method", "Clopper-Pearson"), **own)[0] == "clopper-pearson"
    # Seen though the extractor did not quote it: then nothing is declared.
    assert withheld("ci-method", **own) == ["not-stated"]
    # One in another table is about that table.
    doc_kw = {"results": "Table 2 gives exact confidence intervals of other assays."}
    assert declared(**doc_kw)[0] == "wilson"


def test_a_method_named_for_other_values_in_the_results_is_not_declared():
    text = "In the validation set, Wilson confidence intervals were wide."
    assert withheld("ci-method", methods="Assays were run.", results=text, quoted=("Wilson",)) == ["stated-elsewhere"]


# --- The level -------------------------------------------------------------------------------

def test_the_level_is_95_unless_the_paper_says_otherwise():
    bare = ("Test", "Sensitivity (CI)", "Specificity (CI)")
    silent = "Confidence intervals were calculated with the Wilson score method."
    assert declared(methods=silent, head=bare)[1] is True
    # 80.8-95.0 is the 90% interval: at 95% it would be flagged.
    assert tier(methods=silent, head=bare, sens="90.0% (80.8-95.0)") == "infeasible"
    for text in ("90% confidence intervals were calculated with the Wilson score method.",
                 "Confidence intervals were calculated with the Wilson score method at the 90% confidence level.",
                 "Confidence intervals (90 % CI) were calculated with the Wilson score method.",
                 silent + " For non-inferiority the 97.5% confidence interval was used.",
                 silent + " A one-sided 95% confidence interval was used.",
                 silent + " Bonferroni-corrected confidence intervals were used."):
        kw = {"methods": text, "head": bare, "sens": "90.0% (80.8-95.0)"}
        assert withheld("ci-level", **kw) == ["other-level"], text
        assert tier(**kw) == "not_checkable"


def test_the_nearest_level_decides():
    other = WILSON + " The non-inferiority margin was tested with a 90% confidence interval."
    assert declared(methods=other)[1] is True  # its own header says 95% CI
    head = ("Test", "Sensitivity (90% CI)", "Specificity (95% CI)")
    assert withheld("ci-level", head=head) == ["other-level"]
    assert declared("specificity", head=head)[1] is True
    assert withheld("ci-level", head=("Test", "Sensitivity (CI)", "Specificity (CI)"), caption="Accuracy with 90% CIs.") == ["other-level"]


def test_a_value_before_its_interval_is_no_level():
    bare = ("Test", "Sensitivity (CI)", "Specificity (CI)")
    for text in ("The sensitivity was 83% (CI 61% to 94%).", "It was 90% with confidence intervals from 80% to 95%.",
                 "The confidence interval of 78%-95% is wide."):
        assert declared(head=bare, results=text)[1] is True, text


# --- One result per patient ------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "Sensitivity was calculated per lesion.",
    "A per-segment analysis was done.",
    "We report lesion-level accuracy.",
    "The eye was the unit of analysis; eyes were the unit of analysis.",
    "Clustered data were accounted for.",
    "Generalised estimating equations accounted for repeated results.",
    "GEE models were used.",
    "A mixed-effects model was used.",
    "Both eyes of each patient were examined.",
    "Multiple lesions per patient were allowed.",
    "We examined 120 lesions in 90 patients.",
    "The variance was adjusted by the method of Obuchowski.",
    "Within-patient correlation was ignored.",
])
def test_more_than_one_result_per_patient_stops_the_rule(text):
    kw = {"results": text, "sens": "90.0% (60.0-99.9)"}
    assert withheld("one-per-patient", **kw) == ["clustered"]
    assert tier(**kw) == "not_checkable"


@pytest.mark.parametrize("text", [
    "K-means clustering was used to find subtypes.",
    "One eye per patient was examined.",
    "We examined 100 lesions in 100 patients.",
    "The patient was the unit of analysis.",
    "Patients with several comorbidities were included.",
    "An image-based assay was used in each patient.",
])
def test_one_result_per_patient_is_the_default(text):
    assert declared(results=text)[2] is True


def test_the_nearest_unit_decides():
    methods = WILSON + " Accuracy was calculated per patient and per lesion."
    assert withheld("one-per-patient", methods=methods) == ["clustered"]
    assert declared(methods=methods, caption="Per-patient accuracy.")[2] is True
    assert withheld("one-per-patient", methods=methods, caption="Per-patient accuracy.", label="Per lesion") == ["clustered"]
    assert declared(methods=methods, caption="Per-lesion accuracy.", label="Patient-level")[2] is True


def test_group_sizes_that_count_lesions_stop_the_rule():
    size = "Of 100 findings, 50 malignant lesions and 50 benign lesions were seen."
    assert withheld("one-per-patient", size=size, caption="Per-patient accuracy.") == ["clustered"]


def test_a_quoted_unit_other_than_patients_stops_the_rule():
    text = "Accuracy was assessed for each hemisphere."
    assert withheld("one-per-patient", results=text, facts={"analysis_unit": "for each hemisphere"}) == ["clustered"]
    text = "Accuracy was assessed in each participant."
    assert declared(results=text, facts={"analysis_unit": "in each participant"})[2] is True


# --- Found in review (2026-12-28) -----------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "We examined 1,500 lesions in 1,200 patients.", "We examined 120 lesions (90 patients).", "In all, 90 patients had 120 lesions.",
    "We included 90 patients with 120 suspicious lesions.", "A score was given for each lesion.",
])
def test_more_lesions_than_patients(text):
    assert withheld("one-per-patient", results=text) == ["clustered"]


@pytest.mark.parametrize("text", ["We examined 1,200 lesions in 1,200 patients.", "In all, 90 patients had 90 lesions."])
def test_one_lesion_each(text):
    assert declared(results=text)[2] is True


@pytest.mark.parametrize("methods", [
    "Confidence intervals (90%) were calculated with the Wilson score method.",
    "Confidence intervals used the Wilson score method. The confidence level was 90%.",
    "Confidence intervals used the Wilson score method, 90% conf. intervals are given.",
    "Intervals (CI, 90%) used the Wilson score method.",
])
def test_ways_to_give_another_level(methods):
    head = ("Test", "Sensitivity (CI)", "Specificity (CI)")
    assert withheld("ci-level", methods=methods, head=head) == ["other-level"]


def test_a_level_after_ci_in_the_header():
    head = ("Test", "Sensitivity (CI 90%)", "Specificity (CI 90%)")
    assert withheld("ci-level", methods="Intervals used the Wilson score method.", head=head) == ["other-level"]
    # A limit after "CI" is no level.
    for text in ("The accuracy was 85% (CI 80% to 90%).", "The accuracy was 85% (CI: 80%, 90%).", "The accuracy was 85% (CI 80%-90%)."):
        assert withheld("ci-level", results=text) == [] == withheld("ci-level", results=text, head=("Test", "Sens", "Spec"))


# --- Found in review (2026-12-31) -----------------------------------------------------------------

CLOPPER = "90.0% (78.2-96.7)"  # 45/50


def test_an_exception_in_the_next_sentence():
    text = f"{WILSON} For estimates of 90% or more, the exact Clopper-Pearson method was used instead."
    assert withheld("ci-method", methods=text, sens=CLOPPER) == ["methods-differ"]
    assert tier(methods=text, sens=CLOPPER) == "not_checkable"
    # The next sentence is about tests, or another quantity.
    for more in ("Differences were tested with McNemar's test.", "Bootstrapping was used for the AUC.",
                 "Groups were compared by logistic regression."):
        assert declared(methods=f"{WILSON} {more}")[0] == "wilson", more


@pytest.mark.parametrize("size", [
    "We examined 100 shoulders in 80 patients, 50 with and 50 without a tear.",
    "We examined 100 aneurysms in 80 patients, 50 with and 50 without rupture.",
    "We examined 100 nodules from eighty patients, 50 malignant and 50 not.",
    "In 80 patients, 100 nodules were found, 50 malignant and 50 not.",
    "There were 50 histologically proven malignant nodules and 50 others.",
    "Of 100 eyes, 50 had glaucoma and 50 did not.",
])
def test_ways_to_count_more_than_patients(size):
    assert withheld("one-per-patient", size=size) == ["clustered"]


@pytest.mark.parametrize("size", [
    "We examined 100 shoulders in 100 patients, 50 with and 50 without a tear.",
    "Of 100 patients with nodules, 50 had cancer and 50 did not.",
    "We took images of 100 patients, 50 with and 50 without a tear.",
])
def test_one_each_is_still_one_per_patient(size):
    assert declared(size=size)[2] is True


@pytest.mark.parametrize("sentence", [
    "90% Clopper-Pearson confidence intervals were calculated.",
    "Confidence intervals (CIs) were set at 90%, by the Clopper-Pearson method.",
    "We used the Clopper-Pearson method for confidence intervals (CI) at the 90% level.",
    "90% two-sided Clopper-Pearson CIs are given.",
    "Clopper-Pearson confidence intervals with a confidence level of 0.90 are given.",
])
def test_ways_to_state_another_level(sentence):
    # 80.1 to 96.0 is the right 90% interval of 45/50.
    kw = {"methods": sentence, "quoted": ("Clopper-Pearson",), "sens": "90.0% (80.1-96.0)",
          "head": ("Test", "Sensitivity (CI)", "Specificity (CI)")}
    assert withheld("ci-level", **kw) == ["other-level"]
    assert tier(**kw) == "not_checkable"


@pytest.mark.parametrize("more", [
    "A sensitivity of 90% using exact confidence intervals was expected.",
    "The study had 80% power and a confidence level of 0.95.",
])
def test_percentages_that_are_no_level(more):
    assert declared(methods=f"{WILSON} {more}")[1] is True
