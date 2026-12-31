"""The rules `group-test` and `log-transformed` (issue #79, ADR 0022;
src/dtacheck/pipeline/group_tests.py), and the printed df passed on. All
papers are invented.

10.00 ± 2.00 (n 10) and 12.00 ± 6.00 (n 40): Student t(48) = 1.03, p = .307;
Welch t(43.84) = 1.75, p = .086 (test_by_df.py). With three groups 10.00 ±
1.00 (n 10), 11.00 ± 3.00 (n 20), 12.00 ± 6.00 (n 30): F(2, 57) = 0.78, p = .465;
Welch F(2, 36.76) = 2.16.
"""

import pytest

from dtacheck.pipeline.runner import run_paper, summarise
from invented import document, record, result_of

T = "Groups were compared with the t test."


def paper(methods, quoted, printed="t(48) = 1.03, p = .307", more="", paired=None, title="Statistical analysis"):
    """A paper with one t or F over the groups of a table."""
    name, rest = printed[0].lower(), printed.partition("(")[2]
    dfs, value = rest.split(")")[0], rest.partition("= ")[2].split(",")[0]
    groups = (("10.00", "2.00", "10"), ("12.00", "6.00", "40")) if name == "t" else (
        ("10.00", "1.00", "10"), ("11.00", "3.00", "20"), ("12.00", "6.00", "30"))
    if paired and name == "t":
        groups = tuple((m, s, "40") for m, s, _ in groups)
    rows = [("Group", "Mean", "SD", "n"), *((f"G{k}", *g) for k, g in enumerate(groups))]
    doc = document({title: f"{methods} {more}".strip(), "Results": f"The score differed ({printed})."}, [{"rows": rows}])
    keys = {"df": dfs} if name == "t" else dict(zip(("df1", "df2"), dfs.split(", ")))
    test = {name: f"{value} @ p2", **{k: f"{v} @ p2" for k, v in keys.items() if v}, "test": quoted,
            **({"p": printed[printed.index("p = "):] + " @ p2"} if "p = " in printed else {}),
            **({"paired": paired} if paired else {})}
    summaries = [{"mean": f"{m} @ t1[{k},1]", "sd": f"{s} @ t1[{k},2]", "n": f"{n} @ t1[{k},3]"}
                 for k, (m, s, n) in enumerate(groups, 1)]
    rec = record(doc, tests=[test], summaries=summaries)
    rec.tests[0].groups[:] = [s.id for s in rec.summaries]
    result = run_paper("p", rec, doc)
    assert not result.record.failures
    return result


def outcome(run, check="independent-t"):
    call, result = result_of(run, check)
    return call, result.tier.value


# --- The printed df is passed on -----------------------------------------------------------------

@pytest.mark.parametrize("df, tier", [("48", "infeasible"), ("43.8", "infeasible"), ("43,8", "infeasible"), ("47", "not_checkable")])
def test_the_df_decides_whether_the_t_is_tested(df, tier):
    call, found = outcome(paper("Groups were compared.", (), f"t({df}) = 2.60"))
    assert (call.values["df"], found) == (df.replace(",", "."), tier)
    assert call.sources["df"][0].paragraph == "p2"


def test_without_a_df_the_t_is_not_tested():
    assert outcome(paper(T, ("t test",), "t() = 2.60"))[1] == "not_checkable"


def test_both_df_of_an_f():
    call, tier = outcome(paper("Groups were compared.", (), "F(2, 57) = 4.10"), "one-way-anova")
    assert (call.values["df1"], call.values["df2"], tier) == ("2", "57", "infeasible")
    assert outcome(paper("Groups were compared.", (), "F(2, 56) = 4.10"), "one-way-anova")[1] == "not_checkable"


# --- The name of the test ------------------------------------------------------------------------

def named(methods, quoted, printed="t(48) = 1.03, p = .307", check="independent-t", **kw):
    """The declared test, or the blocker."""
    call, _ = outcome(paper(methods, (quoted,) if quoted else (), printed, **kw), check)
    return call.values.get("test") or next(w.blocker for w in call.withheld if w.rule == "group-test")


@pytest.mark.parametrize("methods, quoted, test", [
    (T, "t test", "student"),
    ("Student's t-test was used.", "Student's t-test", "student"),
    ("Welch's t test was used.", "Welch's t test", "welch"),
    ("A t test for unequal variances was used.", "t test for unequal variances", "welch"),
    ("We used the t test or the Mann-Whitney U test.", "t test or the Mann-Whitney U test", "student"),
    ("Groups were compared by ANCOVA.", "ANCOVA", "other"),
    ("A linear mixed model was fitted.", "linear mixed model", "other"),
    ("Bootstrapped t tests were used.", "Bootstrapped t tests", "other"),
    ("Tukey's test was used.", "Tukey's test", "other"),
    ("Groups were compared with the Mann-Whitney U test.", "Mann-Whitney U test", "no-pattern"),
    (T, None, "not-stated"),
])
def test_the_name_of_a_t_test(methods, quoted, test):
    assert named(methods, quoted) == test


@pytest.mark.parametrize("methods, quoted, test", [
    ("One-way ANOVA was used.", "One-way ANOVA", "anova"),
    ("Welch's ANOVA was used.", "Welch's ANOVA", "welch"),
    ("The Brown-Forsythe F test was used.", "Brown-Forsythe F test", "brown-forsythe"),
    ("Homogeneity of variance was tested with the Brown-Forsythe test.", "Brown-Forsythe test", "no-pattern"),
    ("Two-way ANOVA was used.", "Two-way ANOVA", "other"),
    ("Repeated-measures ANOVA was used.", "Repeated-measures ANOVA", "other"),
    ("ANCOVA was used.", "ANCOVA", "other"),
])
def test_the_name_of_an_anova(methods, quoted, test):
    assert named(methods, quoted, "F(2, 57) = 0.78, p = .465", "one-way-anova") == test


def test_a_welch_df_printed_as_a_whole_number_needs_the_name():
    printed = "t(44) = 2.60, p = .012"
    assert outcome(paper("Welch's t test was used.", ("Welch's t test",), printed))[1] == "infeasible"
    assert outcome(paper(T, ("t test",), printed))[1] == "not_checkable"
    # An adjusted comparison elsewhere in the paper: this df may be an ANCOVA's.
    more = "No patient was lost, and scores were also compared by analysis of covariance."
    assert named("Welch's t test was used.", "Welch's t test", printed, more=more) == "methods-differ"
    assert outcome(paper("Welch's t test was used.", ("Welch's t test",), printed, more=more))[1] == "not_checkable"


WELCH_44 = ("Welch's t test was used.", "Welch's t test", "t(44) = 2.60, p = .012")


@pytest.mark.parametrize("more", [
    "Outcomes were compared controlling for baseline.", "Outcomes were controlled for age.", "Scores were compared accounting for baseline.",
    "Baseline was a covariate.", "The covariates were age and sex.", "Change was analysed with baseline score as a covariable.",
    "Outcomes were adjusted for baseline.", "Outcomes were adjusted to the baseline score.", "Baseline-adjusted scores were compared.",
    "The adjusted difference was computed.", "Scores were compared with and without adjustment for age.", "To control for age, a second comparison was made.",
    "The final scores were compared in a linear model with baseline as predictor.", "Differences were corrected for baseline.",
    "Age was taken into account.", "Least-squares means were compared.", "Allowing for baseline, scores were compared.",
])
def test_words_for_an_adjusted_comparison(more):
    assert named(*WELCH_44, more=more) == "methods-differ"


@pytest.mark.parametrize("more", [
    "No covariates were used.", "Scores were not adjusted for baseline.", "Women accounted for 60% of the sample.",
    "P values were adjusted for multiple comparisons.", "P values were corrected for the number of tests.", "Two controls for each case were included.",
    "Quality control for the assay was daily.",
])
def test_words_that_adjust_no_comparison(more):
    assert named(*WELCH_44, more=more) == "welch"


@pytest.mark.parametrize("methods, quoted", [
    ("The t test with equal variances not assumed was used.", "t test with equal variances not assumed"),
    ("The heteroscedastic t test was used.", "heteroscedastic t test"),
])
def test_other_names_of_welchs_test(methods, quoted):
    assert named(methods, quoted) == "welch"


def test_two_tests_named_for_one_value():
    r = paper("Groups were compared with the t test and by ANCOVA.", ("t test", "ANCOVA"))
    call, tier = outcome(r)
    assert [w.blocker for w in call.withheld if w.rule == "group-test"] == ["methods-differ"]
    assert tier == "feasible"  # the t, by its df


def test_a_wrong_p_beside_a_right_t():
    call, tier = outcome(paper(T, ("t test",), "t(48) = 1.03, p = .500"))
    assert (call.values["ordinary_p"], tier) == (True, "infeasible")
    assert call.rules == ("group-test", "ordinary-p")
    # Not declared: a note, no flag.
    call, tier = outcome(paper("Groups were compared.", (), "t(48) = 1.03, p = .500"))
    assert "ordinary_p" not in call.values and tier == "feasible"


def test_a_paired_t():
    # 10.00 ± 2.00 and 12.00 ± 6.00, 40 pairs: |t| is at most 2 √40 / 4 = 3.2.
    methods = "Occasions were compared with the paired t test."
    call, tier = outcome(paper(methods, ("paired t test",), "t(39) = 5.60, p = .001", paired="paired"), "paired-t")
    assert (call.values["test"], call.values["df"], tier) == ("paired-t", "39", "infeasible")
    assert outcome(paper(methods, ("paired t test",), "t(78) = 5.60, p = .001", paired="paired"), "paired-t")[1] == "not_checkable"


# --- Log-transformed data -------------------------------------------------------------------------

LOGS = [
    "Skewed data were log-transformed.", "CRP was logarithmically transformed.", "Values were log10 transformed.",
    "A log\u2082 scale was used.", "We analysed ln(CRP).", "Natural logarithms were taken.", "Data were log transformed before testing.",
    "Geometric means are given.", "Means were back-transformed.", "CRP (log mg/L) was compared.", "Ln (CRP) was compared.", "LogCRP was compared.", "The log2FC is given.",
    "The data were not normally distributed and were log-transformed.", "Data without a normal distribution were log-transformed.",
    "As CRP was not normally distributed, log transformation was used.", "No outliers were removed; CRP was log-transformed.",
    "Skewed data were log-transformed, but age was not.",
    "Values were logged.",
    "Results were similar with and without log transformation.", "The analysis was run with or without log-transformation.",
    "LN-transformed CRP was used.", "CRP was LN transformed.", "CRP was converted to logs.", "Values were converted to their natural logs.", "We took logs of CRP.",
    "Logs of the concentrations were compared.", "Logs were taken before testing.", "Natural-log transformation was used.", "The natural log was used.",
    "The logarithm of CRP was compared.", "CRP was compared on the log scale.", "Titres were analysed on a log10 scale.",
    "Values were transformed to their natural log.", "Values were loge-transformed.", "Data were transformed logarithmically.",
    "Data that were not log-transformed are given as means.", "Values are GMT with 95% CI.", "Log transformation did not change the results.",
]
NO_LOGS = [
    "Survival was compared with the log-rank test.", "Survival was compared with the log rank test.", "Survival was compared with the log\u2013rank test.",
    "Logistic regression was used.", "The log-likelihood was maximised.", "The \u22122 log likelihood is given.",
    "Log odds ratios were pooled.", "The logit link was used.", "Visual acuity was measured in logMAR.",
    "A log-binomial model was used.", "Screening logs were kept.", "The LN was removed.",
    "Data were not log-transformed.", "No log transformation was applied.", "Log transformation was not needed.", "Values had not been log-transformed.",
    "Logarithmic transformation was not used.", "A technology was tested.",
    "There was no need for log transformation.", "Visits were recorded in logs.", "Patients kept a log of symptoms.", "An online log was filled in daily.", "Server logs were analysed.", "LN metastasis was recorded.", "Acuity was converted to logMAR.", "Acuity is in log MAR units.",
    "Data were analysed without log transformation.",
]


@pytest.mark.parametrize("printed, check, paired", [
    ("t(48) = 2.60, p = .012", "independent-t", None), ("F(2, 57) = 4.10, p = .022", "one-way-anova", None),
    ("t(39) = 5.60, p = .001", "paired-t", "paired")])
def test_logs_anywhere_stop_the_three_checks(printed, check, paired):
    r = paper("Groups were compared; paired data too.", (), printed, more=LOGS[0], paired=paired)
    (u,) = [u for u in r.mapped.unmapped if u.check == check]
    assert (u.reason, u.not_declared.rule, u.not_declared.blocker) == ("not-declared", "log-transformed", "log-transformed")
    assert LOGS[0] in u.detail
    assert all(c.check != check for c, _ in r.outcomes)
    counted = summarise([r], [])["checks"][check]
    assert counted["not_mapped"]["not-declared"]["calls"] == counted["not_declared_by"]["log-transformed"]["calls"] == 1


def stopped(text):
    return not [c for c, _ in paper(T, ("t test",), more=text).outcomes if c.check == "independent-t"]


@pytest.mark.parametrize("text", LOGS)
def test_words_for_logs(text):
    assert stopped(text)


@pytest.mark.parametrize("text", NO_LOGS)
def test_words_that_are_no_logs(text):
    assert not stopped(text)
