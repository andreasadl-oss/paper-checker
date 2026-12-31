"""The rules on where a comparison's PPV and NPV come from (#77, ADR 0018)
and on values averaged over readers or folds (#83, ADR 0019), by the words
quoted (ADR 0020; src/dtacheck/pipeline/comparison_rules.py).

100 with and 100 without the condition, sensitivity 90%, specificity 80%:
the sample's own PPV is 90/110 = 81.8% and NPV 80/90 = 88.9%; at a
prevalence of 10% they are .09/(.09 + .18) = 33.3% and .72/.73 = 98.6%.
With 50 patients, readers who find 45 and 44 average 89.0%, no count of 50.
"""

import pytest

from dtacheck.schema.provenance import verify
from dtacheck.schema.record import PaperRecord
from dtacheck.adapters.jats import parse_jats
from dtacheck.pipeline.runner import run_paper
from invented import document, record, result_of, run

SIZES = "Of 200 patients, 100 had the disease and 100 did not."


# --- PPV and NPV -----------------------------------------------------------------------------

def predictive(methods="Assays were run.", results=(), ppv="33.3%", npv="98.6%", head=("Test", "Sens", "Spec", "PPV", "NPV"),
               caption="Accuracy.", footnotes=(), **facts):
    results = [results] if isinstance(results, str) else list(results)
    doc = document({"Methods": methods, "Results": [SIZES, *results]}, [
        {"rows": [head, ("Assay", "90%", "80%", ppv, npv)], "caption": caption, "footnotes": footnotes}])
    c = {"n_pos": "100 had @ p2", "n_neg": "100 did @ p2", "sensitivity": "90% @ t1[1,1]", "specificity": "80% @ t1[1,2]",
         "ppv": f"{ppv} @ t1[1,3]", "npv": f"{npv} @ t1[1,4]", **facts}
    c["n_pos"], c["n_neg"] = "100 @ p2", "100 @ p2"
    return run(doc, comparisons=[c])


def source(**kw):
    """(what is declared, what stopped the rule, the tier)"""
    call, result = result_of(predictive(**kw), "two-by-two")
    got = {k: v for k, v in call.values.items() if k.startswith("ppv_npv")}
    return got, [w.blocker for w in call.withheld if w.rule.startswith("ppv-npv")], result.tier.value


TABLE = "Sensitivity, specificity, PPV and NPV were calculated from 2 × 2 tables."


def test_ppv_and_npv_counted_in_the_samples_table():
    kw = {"methods": TABLE, "ppv_npv_source": "calculated from 2 × 2 tables"}
    assert source(ppv="81.8%", npv="88.9%", **kw) == ({"ppv_npv_from_sample": True}, [], "feasible")
    assert source(ppv="33.3%", npv="98.6%", **kw) == ({"ppv_npv_from_sample": True}, [], "infeasible")


def test_silence_declares_no_source():
    assert source() == ({}, ["not-stated"], "feasible")
    # The design is context, never a source.
    text = "This case-control study ran assays."
    assert source(methods=text, design="case-control study") == ({}, ["not-stated"], "feasible")
    # A table is named, but not for PPV and NPV.
    text = "Sensitivity and specificity were calculated from 2 × 2 tables. PPV and NPV are given too."
    assert source(methods=text, ppv_npv_source="calculated from 2 × 2 tables")[:2] == ({}, ["no-pattern"])


@pytest.mark.parametrize("more", [
    "PPV and NPV were computed by Bayes' theorem.",
    "Predictive values assume a prevalence of 10%.",
    "PPV was also computed for a hypothetical prevalence.",
    "Predictive values were adjusted for the prevalence.",
])
def test_words_of_another_prevalence_stop_the_table(more):
    kw = {"methods": f"{TABLE} {more}", "ppv_npv_source": "calculated from 2 × 2 tables"}
    assert source(**kw) == ({}, ["prevalence-stated"], "feasible")


def test_ppv_and_npv_at_a_stated_prevalence():
    text = "PPV and NPV were calculated assuming a prevalence of 10%."
    kw = {"methods": text, "ppv_npv_source": "assuming a prevalence of 10%", "ppv_npv_prevalence": "10%"}
    assert source(**kw) == ({"ppv_npv_prevalence": "10%"}, [], "feasible")
    assert source(ppv="71.8%", **kw)[2] == "infeasible"


def test_the_prevalence_in_a_header_or_a_note():
    head = ("Test", "Sens", "Spec", "PPV at 10% prevalence", "NPV at 10% prevalence")
    assert source(head=head, ppv_npv_prevalence=("10% @ t1[0,3]", "10% @ t1[0,4]"))[0] == {"ppv_npv_prevalence": "10%"}
    # Over the PPV alone it says nothing of the NPV.
    head = ("Test", "Sens", "Spec", "PPV at 10% prevalence", "NPV")
    assert source(head=head, ppv_npv_prevalence="10% @ t1[0,3]")[:2] == ({}, ["stated-elsewhere"])
    note = {"footnotes": ("Predictive values for a prevalence of 10%.",), "ppv_npv_prevalence": "10%"}
    assert source(**note)[0] == {"ppv_npv_prevalence": "10%"}


@pytest.mark.parametrize("text, blocker", [
    ("The prevalence was 10% and the PPV is in Table 1.", "no-pattern"),  # no word that PPV was computed at it
    ("PPV and NPV were calculated from the prevalence of 10% observed in our sample.", "no-pattern"),
    ("PPV and NPV were calculated at prevalences of 5%, 10% and 20%.", "several-prevalences"),
    ("PPV and NPV were calculated for a prevalence of 5% or 10%.", "several-prevalences"),
    ("Assuming a prevalence of 10%, 500 patients were needed.", "no-pattern"),  # a sample size
])
def test_a_prevalence_that_is_not_surely_theirs(text, blocker):
    assert source(methods=text, ppv_npv_prevalence="10%")[:2] == ({}, [blocker])


def test_the_scale_of_the_stated_prevalence():
    text = "PPV and NPV were calculated assuming a prevalence (in percent) of 10."
    assert source(methods=text, ppv_npv_prevalence="10")[0] == {"ppv_npv_prevalence": "10%"}
    text = "PPV and NPV were calculated assuming a prevalence of 0.1."  # 10%, a proportion
    assert source(methods=text, ppv_npv_prevalence="0.1")[:2] == ({"ppv_npv_prevalence": "0.1"}, [])
    # Beside values printed as percentages without their sign it may be 0.1%.
    doc = document({"Methods": text, "Results": SIZES}, [{"rows": [("Test", "Sens", "Spec", "PPV"), ("A", "90", "80", "33.3")]}])
    c = {"n_pos": "100 @ p2", "n_neg": "100 @ p2", "sensitivity": "90", "specificity": "80", "ppv": "33.3", "ppv_npv_prevalence": "0.1"}
    call, _ = result_of(run(doc, comparisons=[c]), "two-by-two")
    assert "ppv_npv_prevalence" not in call.values and [w.blocker for w in call.withheld] == ["other-scale"]


def test_an_assumed_prevalence_is_not_the_samples():
    # The extractor lists 10% under both: as the sample's own (100 of 200) it
    # would be flagged.
    text = "PPV and NPV were calculated assuming a prevalence of 10%."
    for facts in ({"prevalence": "10%", "ppv_npv_prevalence": "10%"}, {"prevalence": "10%"}):
        call, result = result_of(predictive(methods=text, **facts), "two-by-two")
        assert "prevalence" not in call.values and result.tier.value == "feasible"
    call, _ = result_of(predictive(results="The prevalence was 50%.", prevalence="50%"), "two-by-two")
    assert call.values["prevalence"] == "50%"


# --- Averages over readers or folds ------------------------------------------------------------

def readings(methods="Images were read.", sens="89.0%", spec="90.0%", label="CT", results=(), head=("Test", "Sensitivity", "Specificity"),
             caption="Accuracy.", ci=False, **facts):
    results = [results] if isinstance(results, str) else list(results)
    doc = document({"Methods": methods, "Results": ["Of 100 patients, 50 had the disease and 50 did not.", *results]}, [
        {"rows": [head, (label, sens, spec)], "caption": caption}])
    c = {"n_pos": "50 @ p2", "n_neg": "50 @ p2", "sensitivity": f"{sens.split(' ')[0]} @ t1[1,1]",
         "specificity": f"{spec.split(' ')[0]} @ t1[1,2]", **facts}
    return run(doc, comparisons=[c])


def averaging(**kw):
    """(sensitivity's, specificity's declaration, the tier)"""
    call, result = result_of(readings(**kw), "two-by-two")
    return call.values.get("sensitivity_averaging"), call.values.get("specificity_averaging"), result.tier.value


READERS = "Three radiologists read all images."


def test_no_readers_or_folds_no_declaration():
    assert averaging() == (None, None, "infeasible")


def test_a_mean_of_readers_is_not_tested():
    text = f"{READERS} Sensitivity and specificity are means of the three readers."
    kw = {"methods": text, "readers_folds": "Three radiologists", "combined": "means of the three readers"}
    assert averaging(**kw) == ("averaged", "averaged", "not_checkable")
    text = f"{READERS} The sensitivity is the mean of the three readers."
    kw = {"methods": text, "readers_folds": "Three radiologists", "combined": "mean of the three readers"}
    # Nothing is said of the specificity: three readers, so unclear.
    assert averaging(**kw)[:2] == ("averaged", "unclear")


@pytest.mark.parametrize("text, readers_folds, combined, expected", [
    ("Models were tested by 5-fold cross-validation. Metrics were averaged over the folds.", "5-fold cross-validation", "averaged over the folds", "averaged"),
    ("Models were tested by 5-fold cross-validation. Predictions of all folds were pooled.", "5-fold cross-validation", "pooled", "pooled"),
    ("Models were tested by leave-one-out cross-validation. Predictions were combined.", "leave-one-out cross-validation", "combined", "pooled"),
    # Each participant is counted in every repeat, or by every reader.
    ("Ten repeats of 5-fold cross-validation were run. Predictions were pooled.", "Ten repeats of 5-fold cross-validation", "pooled", "averaged"),
    ("Three radiologists read all images. Readings were pooled.", "Three radiologists", "pooled", "averaged"),
    ("Three radiologists read all images.", "Three radiologists", (), "unclear"),
    ("Models were tested by 5-fold cross-validation.", "5-fold cross-validation", (), "unclear"),
    # One reading per patient.
    ("Two radiologists read all images in consensus.", "Two radiologists", "in consensus", None),
    ("Two radiologists read all images; disagreements were resolved by a third.", "Two radiologists", (), None),
    ("The majority decision of three radiologists was used.", "three radiologists", "majority decision", None),
    ("Two pathologists set the reference standard.", "Two pathologists", (), None),
])
def test_how_readers_and_folds_were_combined(text, readers_folds, combined, expected):
    assert averaging(methods=text, readers_folds=readers_folds, combined=combined)[0] == expected


def test_one_readers_own_value_is_one_count():
    text = f"{READERS} Averages over the readers are given too."
    kw = {"methods": text, "readers_folds": "Three radiologists", "combined": "Averages over the readers"}
    assert averaging(label="Reader 1", qualifiers=[("reader", "Reader 1")], **kw)[:2] == (None, None)
    assert averaging(label="Mean of readers", qualifiers=[("reader", "Mean of readers")], **kw)[:2] == ("averaged", "averaged")


def test_words_at_the_value_itself():
    assert averaging(head=("Test", "Mean sensitivity", "Specificity"))[:2] == ("averaged", None)
    assert averaging(label="Average")[:2] == ("averaged", "averaged")
    assert averaging(label="Mean platelet volume")[:2] == (None, None)
    assert averaging(caption="Accuracy, averaged over three readers.")[:2] == ("averaged", "averaged")
    # A spread after the value: of what is not said.
    assert averaging(sens="89.0% ± 2.1%")[:2] == ("unclear", None)
    assert averaging(sens="89.0% (SD 2.1%)")[:2] == ("unclear", None)


def test_averaging_the_extractor_missed_is_unclear():
    text = "Sensitivity and specificity were averaged across the five folds."
    assert averaging(methods=text)[:2] == ("unclear", "unclear")
    assert averaging(methods="The AUC was averaged across the five folds.")[:2] == (None, None)


def test_an_averaged_value_has_no_binomial_interval():
    text = "95% Wilson confidence intervals are given. Sensitivity and specificity are means of three readers."
    doc = document({"Methods": text, "Results": "Of 100 patients, 50 had the disease and 50 did not."}, [
        {"rows": [("Test", "Sensitivity", "Specificity"), ("CT", "89.0% (60.0-99.9)", "90.0%")]}])
    c = {"n_pos": "50 @ p2", "n_neg": "50 @ p2", "sensitivity": "89.0%", "sensitivity_ci_lower": "60.0", "sensitivity_ci_upper": "99.9",
         "specificity": "90.0%", "ci_method": "Wilson", "combined": "means of three readers"}
    call, result = result_of(run(doc, comparisons=[c]), "sens-spec-ci", "sensitivity")
    assert [w.blocker for w in call.withheld] == ["averaged"] and result.tier.value == "not_checkable"


def test_averaged_values_are_in_no_cutoff_set():
    # At cutoff 3 the sensitivity rises: impossible for counts, not checked for averages.
    def tiers(methods, **facts):
        doc = document({"Methods": methods, "Results": "Of 100 patients, 50 had the disease and 50 did not."}, [
            {"rows": [("Cutoff", "Sensitivity", "Specificity"), ("≥ 2", "80.0%", "70.0%"), ("≥ 3", "90.0%", "80.0%")]}])
        rows = [{"index_test": "score", "reference_standard": "biopsy", "n_pos": "50 @ p2", "n_neg": "50 @ p2",
                 "qualifiers": [("cutoff", cut)], "sensitivity": f"{a} @ t1[{k},1]", "specificity": f"{b} @ t1[{k},2]", **facts}
                for k, (cut, a, b) in enumerate((("≥ 2", "80.0%", "70.0%"), ("≥ 3", "90.0%", "80.0%")), 1)]
        return [o.result.tier.value for call, o in run(doc, comparisons=rows).outcomes if call.check == "cutoff-table"]

    assert tiers("The score was compared with biopsy.") == ["infeasible"]
    assert tiers("The score was compared with biopsy. Sensitivity and specificity are means of three readers.",
                 combined="means of three readers") == []


def test_what_accuracy_means_is_shown_beside_the_result():
    r = predictive(methods="Accuracy is the mean of sensitivity and specificity.", results="The accuracy was 85%.",
                   accuracy="85%", accuracy_definition="mean of sensitivity and specificity")
    (result,) = [x for x in r.to_json()["results"] if x["check"] == "two-by-two"]
    assert result["sources"]["accuracy_definition"] == ["p1"]


def test_a_quote_may_differ_in_capitals_a_value_may_not():
    # Seen in a live call: "assuming ..." quoted from a sentence that begins with it.
    text = "Assuming a prevalence of 10%, PPV and NPV were calculated."
    doc = document({"Methods": text, "Results": SIZES})
    at = {"kind": "text", "paragraph": "p1"}
    given = record(doc, comparisons=[{"n_total": "200"}]).model_dump()
    given["comparisons"][0] |= {"ppv_npv_source": [{"text": "assuming a prevalence of 10%", "source": at}],
                                "index_test": [{"text": "ppv", "source": at}]}
    verified = verify(PaperRecord.model_validate(given), doc)
    assert [o.found for o in verified.comparisons[0].ppv_npv_source] == ["Assuming a prevalence of 10%"]
    assert [(f.field, f.reason) for f in verified.failures] == [("index_test", "absent")]


# --- Found in review (2026-12-28) -----------------------------------------------------------------

def test_a_prevalence_in_a_cell_of_its_own():
    doc = document({"Methods": "PPV and NPV depend on prevalence.", "Results": SIZES}, [
        {"rows": [("Sens", "Spec", "Prevalence", "PPV", "NPV"), ("90%", "80%", "10%", "33.3%", "98.6%")]}])
    c = {"n_pos": "100 @ p2", "n_neg": "100 @ p2", "sensitivity": "90%", "specificity": "80%", "ppv": "33.3%", "npv": "98.6%",
         "ppv_npv_prevalence": "10% @ t1[1,2]"}
    call, result = result_of(run(doc, comparisons=[c]), "two-by-two")
    assert call.values["ppv_npv_prevalence"] == "10%" and result.tier.value == "feasible"


def test_a_quote_pointing_into_a_merged_header():
    # "Pooled over three readers" spans columns 1 and 2; quoted for the specificity at column 2.
    xml = (b'<article><front><article-meta><article-id pub-id-type="pmcid">P1</article-id></article-meta></front><body>'
           b'<sec id="s1"><title>Results</title><p id="p1">Of 100 patients, 50 had the disease and 50 did not.</p>'
           b'<table-wrap id="t1"><table><thead><tr><th rowspan="2">Test</th><th colspan="2">Pooled over three readers</th></tr>'
           b'<tr><th>Sensitivity</th><th>Specificity</th></tr></thead><tbody><tr><td>CT</td><td>89.0%</td><td>91.0%</td></tr></tbody>'
           b'</table></table-wrap></sec></body></article>')
    doc = parse_jats(xml)
    at = lambda row, col, text: [{"text": text, "source": {"kind": "cell", "table": "t1", "row": row, "col": col}}]  # noqa: E731
    size = [{"text": "50", "source": {"kind": "text", "paragraph": "p1"}}]
    for col in (1, 2):
        rec = PaperRecord.model_validate({"document": "P1", "comparisons": [{
            "id": "c1", "n_pos": size, "n_neg": size, "sensitivity": at(2, 1, "89.0%"), "specificity": at(2, 2, "91.0%"),
            "combined": at(0, col, "Pooled over three readers"), "readers_folds": at(0, col, "three readers")}]})
        call, _ = result_of(run_paper("p", rec, doc), "two-by-two")
        assert (call.values["sensitivity_averaging"], call.values["specificity_averaging"]) == ("averaged", "averaged")


@pytest.mark.parametrize("caption", ["Values are means over three readers.", "Data are mean ± SD across five folds."])
def test_a_caption_that_says_mean_over_or_across(caption):
    assert averaging(caption=caption) == ("averaged", "averaged", "not_checkable")


def test_a_quoted_mean_performance():
    text = "Models were tested by 5-fold cross-validation. Mean performance over the folds is given."
    kw = {"methods": text, "readers_folds": "5-fold cross-validation", "combined": "Mean performance over the folds"}
    assert averaging(**kw)[:2] == ("averaged", "averaged")


def test_averaged_together_is_an_average_not_one_reading():
    text = f"{READERS} Sensitivity and specificity of the readers were averaged together."
    assert averaging(methods=text, readers_folds="Three radiologists", combined="averaged together")[0] == "averaged"
    # Disagreement is mentioned, but not that it was settled.
    text = f"{READERS} Images on which readers disagreed were also shown."
    assert averaging(methods=text, readers_folds="Three radiologists")[0] == "unclear"
    text = "Two radiologists read all images together."
    assert averaging(methods=text, readers_folds="Two radiologists")[0] is None


def test_pooling_said_under_the_table_for_a_value_the_text_repeats():
    # 134 of 150 readings are 89.3%, no count of 50.
    doc = document({"Methods": "Images were read.", "Results": ["Of 100 patients, 50 had the disease and 50 did not.",
                                                               "The sensitivity was 89.3%."]}, [
        {"rows": [("Test", "Sensitivity", "Specificity"), ("CT", "89.3%", "90%")], "footnotes": ("Readings of the three readers were pooled.",)}])
    c = {"n_pos": "50 @ p2", "n_neg": "50 @ p2", "sensitivity": ("89.3% @ t1[1,1]", "89.3% @ p3"), "specificity": "90%",
         "readers_folds": "three readers", "combined": "pooled"}
    call, result = result_of(run(doc, comparisons=[c]), "two-by-two")
    assert call.values["sensitivity_averaging"] == "averaged" and result.tier.value == "not_checkable"


def test_pooling_said_in_a_heading_over_the_row():
    doc = document({"Methods": "Images were read.", "Results": "Of 100 patients, 50 had the disease and 50 did not."}, [
        {"rows": [("Test", "Sensitivity", "Specificity"), ("Pooled over three readers", "", ""), ("CT", "89.3%", "90%")]}])
    c = {"n_pos": "50 @ p2", "n_neg": "50 @ p2", "sensitivity": "89.3%", "specificity": "90%",
         "readers_folds": "three readers", "combined": "Pooled over three readers"}
    call, result = result_of(run(doc, comparisons=[c]), "two-by-two")
    assert call.values["sensitivity_averaging"] == "averaged" and result.tier.value == "not_checkable"


@pytest.mark.parametrize("words, number", [
    ("a prevalence of 5 per 1000 women", "5"), ("a prevalence of 100 per 1,000", "100"), ("a prevalence of 1 in 20", "1"),
    ("a prevalence (per 1000) of 5", "5"), ("a prevalence of 5/1000", "5"),
])
def test_a_prevalence_per_thousand_is_no_percentage(words, number):
    kw = {"methods": f"PPV and NPV were calculated assuming {words}.", "ppv_npv_prevalence": number}
    assert source(**kw)[:2] == ({}, ["other-scale"])


@pytest.mark.parametrize("text", [
    "In earlier studies the prevalence was 10% and the PPV for the assay was low.",
    "In earlier studies with a prevalence of 10%, the PPV was low.",
])
def test_a_prevalence_only_mentioned_beside_the_ppv(text):
    assert source(methods=text, ppv_npv_prevalence="10%", ppv="81.8%", npv="88.9%") == ({}, ["no-pattern"], "feasible")


@pytest.mark.parametrize("text", [
    "PPV and NPV were calculated with the prevalence assumed to be 10%.",
    "The prevalence was set at 10% to compute PPV and NPV.",
    "PPV and NPV are given for an expected disease prevalence of 10%.",
    "With Bayes' theorem and a prevalence of 10% we computed PPV and NPV.",
])
def test_ways_to_say_that_ppv_was_computed_at_it(text):
    assert source(methods=text, ppv_npv_prevalence="10%")[0] == {"ppv_npv_prevalence": "10%"}


def test_the_prevalence_of_an_external_cohort_is_the_samples_own():
    text = "In the external validation cohort the prevalence was 40%."  # 100 of 200 are 50%
    call, result = result_of(predictive(results=text, prevalence="40%"), "two-by-two")
    assert call.values["prevalence"] == "40%" and result.tier.value == "infeasible"
    # One that is left out is named.
    text = "PPV and NPV used the prevalence from the literature, 10%."
    call, _ = result_of(predictive(results=text, prevalence="10%"), "two-by-two")
    assert "prevalence" not in call.values and ("own-prevalence", "prevalence-stated") in [(w.rule, w.blocker) for w in call.withheld]


def test_a_measurement_averaged_is_no_average_of_the_results():
    text = "ADC values were measured three times by two radiologists and averaged."
    assert averaging(methods=text) == (None, None, "infeasible")
    assert averaging(methods="Results were averaged over the five folds.")[0] == "unclear"


def test_averaged_rows_left_out_of_a_cutoff_table_are_listed():
    doc = document({"Methods": "The score was compared with biopsy. Sensitivity and specificity are means of three readers.",
                    "Results": "Of 100 patients, 50 had the disease and 50 did not."}, [
        {"rows": [("Cutoff", "Sensitivity", "Specificity"), ("≥ 2", "80.0%", "70.0%"), ("≥ 3", "70.0%", "80.0%")]}])
    rows = [{"index_test": "score", "reference_standard": "biopsy", "n_pos": "50 @ p2", "n_neg": "50 @ p2", "qualifiers": [("cutoff", cut)],
             "sensitivity": f"{a} @ t1[{k},1]", "specificity": f"{b} @ t1[{k},2]", "combined": "means of three readers"}
            for k, (cut, a, b) in enumerate((("≥ 2", "80.0%", "70.0%"), ("≥ 3", "70.0%", "80.0%")), 1)]
    (left,) = [u for u in run(doc, comparisons=rows).mapped.unmapped if u.check == "cutoff-table"]
    assert (left.item, left.reason, left.not_declared.blocker) == ("c1 + c2", "not-declared", "averaged")


# --- Found in review (2026-12-31) -----------------------------------------------------------------

AVERAGED = f"{READERS} Sensitivity and specificity were averaged over the three readers."
AVERAGED_Q = {"readers_folds": "Three radiologists", "combined": "averaged over the three readers"}


@pytest.mark.parametrize("label", ["All readers", "Overall", "Readers", "Three readers", "Radiologists", "Junior radiologists"])
def test_a_row_of_several_readers_is_no_single_reader(label):
    assert averaging(methods=AVERAGED, label=label, qualifiers=[("reader", label)], **AVERAGED_Q)[0] == "averaged"
    kw = {"methods": READERS, "readers_folds": "Three radiologists"}
    assert averaging(label=label, qualifiers=[("reader", label)], **kw)[0] == "unclear"


@pytest.mark.parametrize("label", ["Reader 1", "Radiologist A", "Senior radiologist", "First reader", "JS"])
def test_a_row_of_one_reader_is_one_count(label):
    assert averaging(methods=AVERAGED, label=label, qualifiers=[("reader", label)], **AVERAGED_Q)[0] is None


@pytest.mark.parametrize("more", [
    "Two other radiologists read the CT scans in consensus.",
    "Lesions were segmented by two radiologists in consensus.",
    "Before the study, the radiologists agreed on the criteria in a consensus meeting.",
])
def test_a_consensus_on_something_else(more):
    assert averaging(methods=f"{READERS} {more}", readers_folds="Three radiologists")[0] == "unclear"


def test_a_consensus_on_the_readings():
    text = f"{READERS} They were blinded to the biopsy. Disagreements were resolved by consensus."
    assert averaging(methods=text, readers_folds="Three radiologists")[0] is None


@pytest.mark.parametrize("head", ["Sensitivity (mean)", "Sensitivity (mean ± SD)", "Sensitivity, mean", "Median sensitivity"])
def test_a_mean_named_after_the_metric(head):
    assert averaging(head=("Test", head, "Specificity"))[:2] == ("averaged", None)


def test_readings_taken_together_are_pooled():
    text = f"{READERS} The results of the readers were taken together."
    assert averaging(methods=text, readers_folds="Three radiologists", combined="taken together")[0] == "averaged"


@pytest.mark.parametrize("more", [
    "The prevalence was set at 10%.",
    "Values are based on a prevalence of 10%.",
    "PPV and NPV are given for a prevalence of 10%.",
    "PPV and NPV were recalculated with the local prevalence (10%).",
    "PPV and NPV were weighted by the prevalence in the target population.",
])
def test_another_prevalence_the_extractor_missed(more):
    kw = {"methods": f"{TABLE} {more}", "ppv_npv_source": "calculated from 2 × 2 tables"}
    assert source(**kw) == ({}, ["prevalence-stated"], "feasible")


def test_another_prevalence_in_a_footnote():
    kw = {"methods": TABLE, "ppv_npv_source": "calculated from 2 × 2 tables"}
    assert source(footnotes=("PPV and NPV at 10% prevalence.",), **kw)[1] == ["prevalence-stated"]


@pytest.mark.parametrize("more", [
    "Predictive values depend on the prevalence.",
    "The prevalence was 50% in our cohort.",
])
def test_a_prevalence_that_changes_no_ppv(more):
    kw = {"methods": f"{TABLE} {more}", "ppv_npv_source": "calculated from 2 × 2 tables"}
    assert source(ppv="81.8%", npv="88.9%", **kw) == ({"ppv_npv_from_sample": True}, [], "feasible")
