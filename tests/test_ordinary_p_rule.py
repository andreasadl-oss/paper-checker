"""The rule `ordinary-p` (issue #78, ADR 0021;
src/dtacheck/pipeline/ordinary_p.py): when a paper's words say that a p is the
ordinary p of the statistic printed beside it. All papers are invented.

Hand-checked with SciPy: t(38) = 2.20 gives p = .034, F(2, 57) = 3.40 .040,
χ²(1) = 5.00 .025, r(48) = .31 .028, Z = 2.10 .036, Q(2) = 6.00 .050.
"""

import pytest

from dtacheck.pipeline.runner import run_paper, summarise
from invented import document, record, result_of, run

PRINTED = {
    "t": ("t(38) = 2.20, p = .034", {"t": "2.20", "df": "38"}, "statistic-to-p", "t"),
    "f": ("F(2, 57) = 3.40, p = .040", {"f": "3.40", "df1": "2", "df2": "57"}, "f-to-p", None),
    "chi2": ("χ2(1) = 5.00, p = .025", {"chi2": "5.00", "df": "1"}, "statistic-to-p", "chi2"),
    "r": ("r(48) = .31, p = .028", {"r": ".31", "df": "48"}, "statistic-to-p", "r"),
    "z": ("Z = 2.10, p = .036", {"z": "2.10"}, "z-or-q", "z"),
    "q": ("Q = 6.00, df = 2, p = .050", {"q": "6.00", "df": "2"}, "z-or-q", "q"),
}


def paper(name, methods, quoted, p=None, more="", result="The score differed", **facts):
    text, values, _, _ = PRINTED[name]
    own = text[text.index("p = ") + 4:]
    text = f"{result} ({text.replace(own, p or own)})."
    test = {k: f"{v} @ p2" for k, v in values.items()}
    return run(document({"Statistical analysis": f"{methods} {more}".strip(), "Results": text}),
               tests=[{**test, "p": f"p = {p or own} @ p2", "test": quoted, **facts}])


def declared(name, methods, quoted=None, **kw):
    """True, or the blocker."""
    call, result = result_of(paper(name, methods, () if quoted is None else (quoted,), **kw), *PRINTED[name][2:])
    (blocker,) = [w.blocker for w in call.withheld] or [None]
    assert (result.tier.value == "feasible") == (blocker is None)
    return call.values.get("ordinary_p") or blocker


T = "Groups were compared with the t test."
PLAIN = [
    ("t", T, "t test"),
    ("t", "Means were compared with Student's paired t-test.", "Student's paired t-test"),
    ("f", "Means were compared with one-way ANOVA.", "one-way ANOVA"),
    ("f", "Means were compared by analysis of variance.", "analysis of variance"),
    ("chi2", "Proportions were compared with the chi-squared test.", "chi-squared test"),
    ("r", "Associations were tested with Pearson's correlation.", "Pearson's correlation"),
    ("z", "AUCs were compared with the DeLong test.", "DeLong test"),
    ("z", "Proportions were compared with a two-proportion z-test.", "z-test"),
    ("z", "Scores were compared with the Mann-Whitney U test (normal approximation).", "Mann-Whitney U test"),
    ("q", "Readers were compared with Cochran's Q test, with asymptotic p values.", "Cochran's Q test"),
    ("q", "In the meta-analysis, heterogeneity was tested with Cochran's Q.", "Cochran's Q"),
]


@pytest.mark.parametrize("name, methods, quoted", PLAIN)
def test_a_named_plain_test_declares_the_ordinary_p(name, methods, quoted):
    assert declared(name, methods, quoted) is True


@pytest.mark.parametrize("name, methods, quoted", PLAIN)
def test_then_a_wrong_p_is_flagged_and_without_a_name_noted(name, methods, quoted):
    check = PRINTED[name][2:]
    assert result_of(paper(name, methods, (quoted,), p=".310"), *check)[1].tier.value == "infeasible"
    _, r = result_of(paper(name, "Groups were compared.", (), p=".310"), *check)
    assert r.tier.value == "not_checkable" and len(r.notes) == 1


def test_the_result_names_the_rule_and_its_place():
    (r,) = paper(*PLAIN[0][:2], (PLAIN[0][2],)).to_json()["results"]
    assert r["declaration"] == {"rule": "ordinary-p", "places": {"ordinary_p": ["p1"]}}
    (r,) = paper("t", T, ()).to_json()["results"]
    assert [w["blocker"] for w in r["not_declared"]] == ["not-stated"]


@pytest.mark.parametrize("name, methods, quoted, blocker", [
    ("t", "Groups were compared with the Mann-Whitney U test.", "Mann-Whitney U test", "no-pattern"),
    ("t", "Groups were compared with a bootstrapped t test.", "bootstrapped t test", "p-changed"),
    ("f", "Groups were compared with the Kruskal-Wallis test.", "Kruskal-Wallis test", "no-pattern"),
    ("chi2", "Groups were compared with McNemar's test.", "McNemar's test", "no-pattern"),
    ("chi2", "Groups were compared with the chi-squared test for trend.", "chi-squared test for trend", "p-changed"),
    ("r", "Associations were tested with Spearman's correlation.", "Spearman's correlation", "no-pattern"),
    ("r", "Proportions were compared with Pearson's chi-squared test.", "Pearson's chi-squared test", "no-pattern"),
    ("z", "Scores were compared with the Mann-Whitney U test.", "Mann-Whitney U test", "may-be-exact"),
    ("z", "Scores were compared with the Wilcoxon signed-rank test.", "Wilcoxon signed-rank test", "may-be-exact"),
    ("q", "Readers were compared with Cochran's Q test.", "Cochran's Q test", "may-be-exact"),
])
def test_a_name_that_does_not_give_the_ordinary_p(name, methods, quoted, blocker):
    assert declared(name, methods, quoted) == blocker


@pytest.mark.parametrize("name, more", [
    *((n, more) for n in ("t", "f", "chi2", "z") for more in (
        "The Bonferroni correction was applied.", "P values were adjusted for age.", "Adjusted p values are given.",
        "P values were corrected for multiple comparisons.")),
    ("t", "Welch's correction was used for unequal variances."),
    ("t", "Tukey's test was used for pairwise comparisons."),
    ("f", "The Greenhouse-Geisser correction was applied."),
    ("f", "Huynh-Feldt epsilon was used."),
    ("f", "Time was entered as a repeated measure."),
    ("f", "Occasion was a within-subject factor."),
    ("f", "Welch's ANOVA was used for unequal variances."),
    ("chi2", "Fisher's exact test was used for small counts."),
    ("chi2", "Yates's correction was applied."),
    ("chi2", "A continuity correction was used."),
    ("chi2", "Exact p values were calculated."),
    ("z", "Exact tests were used for small groups."),
    ("r", "Spearman's correlation was used for skewed data."),
    # A sentence on accuracy counts too: this p may be of AUCs.
    ("z", "AUCs were compared with a Bonferroni correction."),
    *((n, more) for n in ("t", "f", "chi2", "r", "z") for more in (
        "The familywise error rate was controlled.", "The family-wise error rate was kept at 5%.", "P values were corrected with the method of Hommel.",
        "The Benjamini-Yekutieli procedure was used.", "A correction for the number of tests was applied.",
        "Reported p values account for the three comparisons made.", "Holm's step-down procedure was followed.",
        "We controlled the type I error over the three outcomes.", "Results are given with and without Bonferroni correction.",
        "Multiple pairwise comparisons were allowed for.", "P values were obtained by bootstrapping.",
        "Bootstrapped t tests confirmed the results.", "P values are based on 10,000 permutations.",
        "The overall alpha error was controlled across the endpoints.", "Bonferroni correction was not applied to secondary outcomes.")),
    *((n, more) for n in ("t", "f") for more in (
        "If variances were unequal, the degrees of freedom were corrected.", "Equal variances were not assumed.",
        "When equal variances could not be assumed, another test was used.", "The assumption of equal variances was violated for age.",
        "Heteroscedastic tests were used where needed.", "The df were adjusted when Levene's test was significant.",
        "Fractional degrees of freedom are rounded.", "The group variances were not equal.", "Variances differed between the groups.",
        "Homogeneity of variance was checked with Levene's test.", "Another test was used for samples with different variances.",
        "The t test was used with or without the assumption of equal variances.")),
    ("t", "Cochran-Cox t tests were used."),
    ("f", "The intra-subject factor was time."), ("f", "Paired measurements were compared with ANOVA."), ("f", "The design was a randomised block."),
    ("f", "Scores at baseline and at 3 and 6 months were compared with ANOVA."),
    ("f", "Time was analysed with RM-ANOVA."), ("f", "Time was analysed with rANOVA."), ("f", "Time was analysed with rmANOVA."),
    ("f", "Occasion was the within factor."), ("f", "Occasion was a within-group factor."), ("f", "Reader was a within-person factor."),
    ("f", "Between- and within-subjects effects were tested."), ("f", "ANOVA for repeated measurements was used."),
    ("f", "ANOVA was used for the scores over time."), ("f", "Scores were compared at the three time points."),
    ("f", "Reader was entered as a random factor."),
    *((n, more) for n in ("chi2", "z") for more in (
        "Exact two-sided p values were used for small counts.", "Exact (two-tailed) p-values were computed.", "A small-sample correction was applied.", "P values are exact.", "P values are exact (two-sided).", "Exact significance was used.",
        "P values were computed exactly for small groups.", "For small samples exact methods were used.", "The exact distribution was used.")),
    ("chi2", "The corrected chi-squared was used for 2x2 tables."), ("chi2", "The chi-squared statistic was corrected for small counts."),
    ("chi2", "The Freeman-Halton test was used for small counts."), ("chi2", "Barnard's test was used for small counts."),
])
def test_what_suggests_another_p_stops_the_rule(name, more):
    methods, quoted = next((m, q) for n, m, q in PLAIN if n == name)
    assert declared(name, methods, quoted, more=more) == "p-changed"


@pytest.mark.parametrize("name, more", [
    ("t", "No adjustment was made for multiple comparisons."),
    ("t", "P values were not adjusted."),
    ("t", "Fisher's exact test was used for counts."),
    ("t", "Repeated-measures ANOVA was used for the scores over time."),
    ("t", "Unadjusted p values are given."),
    ("t", "P values were not corrected for multiple testing because the study was exploratory."),
    ("f", "Tukey's test was used for pairwise comparisons."),
    ("chi2", "The test was used without continuity correction."),
    ("z", "Fisher's exact test was used for counts."),
    *((n, more) for n in ("t", "f", "r") for more in (
        "Exact p values are given.", "Exact p values are reported unless p < .001.", "P values are exact unless below .001.")),
    *((n, more) for n in ("t", "f", "chi2", "r", "z") for more in (
        "Confidence intervals are exact (Clopper-Pearson).", "Exact 95% confidence intervals were computed.",
        "Confidence intervals were computed with exact methods.", "A p value below .05 was considered significant.",
        "The type I error was set at 5%.", "No correction for multiple comparisons was made.",
        "Confidence intervals of the AUC were bootstrapped.", "Multiple logistic regression was used.",
        "Tests were two-sided.", "Hierarchical clustering was shown as a heatmap.", "Family history was recorded.", "Results were available within 30 days.")),
    ("t", "Equal variances were assumed."), ("t", "Student's t test for equal variances was used."), ("t", "The variances were equal."),
    ("t", "The three occasions were compared with rANOVA."),
    ("f", "Analysis of variance was used to see whether groups differed."), ("f", "The variance in scores was large."), ("f", "Paired t tests and one-way ANOVA were used."),
    ("chi2", "Uncorrected chi-squared statistics are given."),
])
def test_what_does_not_stop_it(name, more):
    methods, quoted = next((m, q) for n, m, q in PLAIN if n == name)
    assert declared(name, methods, quoted, more=more) is True


def test_an_exact_p_beside_an_asymptotic_one():
    methods = "Scores were compared with the Mann-Whitney U test (normal approximation)."
    assert declared("z", methods, "Mann-Whitney U test", more="Exact p values were used for small groups.") == "p-changed"


@pytest.mark.parametrize("words, blocker", [
    ("asymptotic p for n > 20, exact two-sided p otherwise", "p-changed"),
    ("exact significance for small groups and asymptotic significance otherwise", "p-changed"),
    ("asymptotic p for n > 20", "may-be-exact"),  # and what below?
    ("normal approximation if n > 20", "may-be-exact"),
    ("with asymptotic confidence intervals", "may-be-exact"),
    ("not the normal approximation", "may-be-exact"),
    ("its distribution in large samples is known", "may-be-exact"),
    ("asymptotic, two-sided", None),
    ("asymptotic significance", None),
    ("large-sample approximation", None),
])
def test_which_words_make_the_p_of_a_rank_test_asymptotic(words, blocker):
    methods = f"Scores were compared with the Mann-Whitney U test ({words})."
    assert declared("z", methods, "Mann-Whitney U test") == (blocker or True)


def test_a_test_stated_paired_is_no_plain_anova():
    assert declared("f", "Paired values were compared with ANOVA.", "ANOVA", paired="Paired") == "p-changed"


def test_words_at_the_p():
    assert declared("t", T, "t test", result="After adjustment for age the score differed") is True  # not of the p
    assert declared("t", T, "t test", result="The adjusted p was small") == "p-changed"


def test_a_name_in_a_place_about_other_values():
    doc = document({"Introduction": "Others used the t test.", "Results": "The score differed (t(38) = 2.20, p = .034)."})
    r = run(doc, tests=[{"t": "2.20", "df": "38", "p": "p = .034", "test": "t test"}])
    assert [w.blocker for w in result_of(r, "statistic-to-p", "t")[0].withheld] == ["stated-elsewhere"]


def test_a_statistic_without_a_p_asks_for_no_declaration():
    r = run(document({"Results": "The score differed (t(38) = 2.20)."}), tests=[{"t": "2.20", "df": "38"}])
    call, _ = result_of(r, "statistic-to-p", "t")
    assert call.withheld == () and call.declared is None


# --- The mapper: a χ² goes to one check --------------------------------------------------------
# 12 of 40 against 4 of 40: Pearson's χ² 5.00 (.025), Fisher's p .048.

def counts(p, whole=True):
    rows = [("", "Cases", "Controls", "Test"), ("Smoker", "12", "4", f"χ2(1) = 5.00, p = {p}"),
            ("Other", "28", "36" if whole else "", "")]
    doc = document({"Statistical analysis": "Groups were compared.", "Results": "See the table."}, [{"rows": rows}])
    last = ["36 @ t1[2,2]"] if whole else ["4 @ t1[1,2]"]
    rec = record(doc, tests=[{"chi2": "5.00", "df": "1 @ t1[1,3]", "p": f"p = {p}",
                              "counts": [["12", "4 @ t1[1,2]"], ["28", *last]]}])
    if not whole:
        rec.tests[0].counts[1][1] = []
    return run_paper("p", rec, doc)


def test_a_chi_squared_with_its_whole_table_goes_to_chi_squared_alone():
    ran = counts(".048")
    assert [c.check for c, _ in ran.outcomes] == ["chi-squared"]
    (_, o), = ran.outcomes
    assert o.result.tier.value == "feasible" and [n.code for n in o.result.notes] == ["fits-non-default-p"]
    assert ran.flagged_items() == []


def test_without_the_whole_table_it_goes_to_statistic_to_p():
    # One count is not printed, so chi-squared cannot run.
    assert [c.check for c, _ in counts(".025", whole=False).outcomes] == ["statistic-to-p"]


def test_the_corpus_summary_counts_the_notes_and_what_stopped_the_rule():
    runs = [paper("t", T, ("t test",)), paper("t", T, ()), paper("t", T, (), p=".102"), paper("t", T, (), p=".310")]
    one = {"papers": 1, "tests": 1, "calls": 1}
    for k, r in enumerate(runs):
        object.__setattr__(r, "name", f"p{k}")
    s = summarise(runs, [])["checks"]["statistic-to-p"]
    assert s["declaration_source"] == "none or rule"
    assert s["notes"] == {"fits-ordinary-p": one, "fits-non-default-p": one, "fits-no-computed-test": one}
    assert s["rules"] == {"ordinary-p": one}
    assert s["not_declared_by"] == {"not-stated": {"papers": 3, "tests": 3, "calls": 3}}
    assert s["checked"] == one and s["flags"]["calls"] == 0
