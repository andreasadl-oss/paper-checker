"""The single registry of checks.

One entry per check: its name, a one-line description, where it comes from
(catalogue number and book section), whether it is thesis core, its public
function and its inputs. The CLI lists and dispatches from this registry,
and each check reads its own experimental label from it, so picking the
thesis core later changes only this file (docs/adr/0001).

Functions are named by import path, not imported here, so check modules can
import the registry without a cycle.
"""

from __future__ import annotations

from dataclasses import dataclass
from importlib import import_module
from typing import Callable, Literal, Mapping

from dtacheck.result import CheckResult
from dtacheck.sidedness import GREATER, ONE_SIDED, SIDEDNESS, TWO_SIDED

__all__ = ["Input", "CheckSpec", "REGISTRY", "SETTINGS", "Setting"]


@dataclass(frozen=True)
class Input:
    """One keyword argument of a check's public function.

    kind "count" is a true whole number (an int); kind "reported" is a value
    as printed (a `Reported`, built from text so precision is kept);
    "reported_list" is one or more such values; "p" is a p-value as printed
    ("= .032", "< .001", "n.s.": a `ReportedP`); "declaration" is a yes/no
    statement by the user that guards a check's scope (a bool, default
    False); "named-counts" is a mapping from a name the user chooses to a
    true whole number; "relations" is a list of relation texts ("a = b + c");
    "p_list" is one or more such p-values, in order; "counts" is one or more
    true whole numbers;
    "groups" is a list of group summaries, each a printed mean and SD and a
    true whole-number n; "table" is a table of true whole-number counts, a
    list of rows; "choice" is one of the fixed texts in `choices` (a str,
    default None: not given); "cutoff_rows" is a list of rows of a table at
    several cutoffs, each a cutoff label and printed metrics (`CutoffRow`);
    "points" is a list of points read from a figure, each two numbers (x, y)
    in data units, read exactly; "number" is one number the user declares
    (not a printed value), read exactly; "blobs" is a list of overlap blobs
    read from a figure, each four numbers (x, y, half-width, half-height)
    in data units, read exactly.
    `flag` names the command-line flag of a "points" or "blobs" input,
    given once per item (--corner X Y for "corners"); it is required for
    those kinds.
    `percent_allowed` is false for a printed value that is never a
    percentage (a test statistic); the CLI then offers no --percent for it.
    """

    name: str
    kind: Literal[
        "count", "reported", "reported_list", "p", "p_list", "declaration", "named-counts", "relations", "groups", "table",
        "choice", "cutoff_rows", "points", "number", "blobs", "counts",
    ]
    help: str
    required: bool = False
    percent_allowed: bool = True
    choices: tuple[str, ...] = ()  # the values a "choice" input takes
    flag: str = ""  # the per-item flag of a "points" or "blobs" input, without "--"


@dataclass(frozen=True)
class CheckSpec:
    name: str
    description: str  # one line
    source: str  # catalogue number and book section
    thesis_core: bool
    function: str  # "module:attribute"
    inputs: tuple[Input, ...]
    requires: str = ""  # which inputs are needed, when that is not one fixed set
    # Run settings the function takes as keywords (see SETTINGS): not values
    # from the paper, but choices the user makes once for a whole run.
    settings: tuple[str, ...] = ()

    @property
    def experimental(self) -> bool:
        return not self.thesis_core

    def load(self) -> Callable[..., CheckResult]:
        module, attr = self.function.split(":")
        fn: Callable[..., CheckResult] = getattr(import_module(module), attr)
        return fn


@dataclass(frozen=True)
class Setting:
    """A run setting: a choice the user makes once for a whole run (a
    command-line option on each check that takes it and on `run`, and a
    top-level key in a TOML file), passed to each check as a keyword."""

    name: str
    help: str


SETTINGS: Mapping[str, Setting] = {
    "stalt_k": Setting(
        "stalt_k",
        "orders of magnitude for the note p-far-below-threshold (STALT, Heathers 2025 §4.7.1): the note "
        "fires when a p printed as a threshold (< .05, <= .001, = .000) hides a recomputed p below "
        "threshold x 10^-k for every reading that fits; a whole number, default 6 (a convention of "
        "this tool, not the book's)",
    ),
    "alpha": Setting(
        "alpha",
        "significance level for the note decision-error (statcheck's gross inconsistency: the reported "
        "and every recomputed p on opposite sides of alpha) and for reading n.s. as p >= alpha; a p "
        "exactly at alpha counts as significant, as statcheck counts it; default .05",
    ),
}
_P_SETTINGS = ("stalt_k", "alpha")  # the settings of every check that recomputes a p


_P_HELP = (
    'reported p-value, as printed: "= .032", "< .001", "> .05", "= .000" '
    '(below .0005), or "n.s." (read as p >= alpha, .05 unless --alpha is set)'
)


def _sidedness(direction: str, choices: tuple[str, ...] = SIDEDNESS) -> Input:
    """The sidedness the paper states. `direction` says what "greater"
    refers to in this check."""
    values = (
        "two-sided; one-sided (direction not stated, or the paper prints |t| or |Z|); "
        "greater or less (one-sided in that direction)"
        if GREATER in choices
        else "two-sided; one-sided (a 2x2 table only). A chi-squared statistic has no sign, so no direction"
    )
    text = (
        f"what the paper states about sidedness: {values}. Leave it out if the paper states "
        "nothing: two-sided is tried, and so is one-sided in the direction of the data (as the "
        "book reads p); a p that fits only that way is accepted with a note"
    )
    if GREATER in choices:
        text += (
            f". The direction is {direction}; entered against the paper's ordering, a "
            "correct paper is flagged, with the note fits-opposite-direction"
        )
    return Input("sidedness", "choice", text, choices=choices)


def _ordinary_p(statistic: str, not_so: str) -> Input:
    """The declaration a check needs before it tests a p printed beside its
    statistic (`dtacheck.ordinary_p`, ADR 0021)."""
    return Input(
        "ordinary_p", "declaration",
        f"declare that p is the ordinary p of {statistic}, read from its own distribution: not {not_so}, and not "
        "adjusted for several tests; without it p is never flagged, and a note says which method it fits, if any",
    )


def _df(name: str, statistic: str, own: str) -> Input:
    """A printed df that says which test a statistic comes from
    (`dtacheck.checks._by_df`, ADR 0022)."""
    return Input(
        name, "reported",
        f"{statistic}, as printed (decimals kept: 57.4); without it, or if it is not that of a test computed here "
        f"({own}), the statistic may come from another model (an ANCOVA, a post hoc test, ...) and is not tested",
        percent_allowed=False,
    )


def _named_test(choices: tuple[str, ...], what: str) -> Input:
    return Input(
        "test", "choice",
        f"the test the paper names: {what}; other: any other test or model, and values analysed as logs, which are not "
        "checked. A p alone is tested only if the test is named; one beside a statistic, only by the statistic's df",
        choices=choices,
    )


def _metric(name: str, what: str) -> Input:
    return Input(name, "reported", f"reported {what}, as printed (e.g. 87, 87.0%, .87)")


def _cells() -> tuple[Input, ...]:
    """The 2x2 cells a paper prints, if any (issue #44)."""
    what = {
        "tp": "true positives: positive by the index test and by the reference standard",
        "fp": "false positives: positive by the index test, negative by the reference standard",
        "fn": "false negatives: negative by the index test, positive by the reference standard",
        "tn": "true negatives: negative by the index test and by the reference standard",
    }
    return tuple(
        Input(name, "count", f"{text}, if the paper prints the cell; any of the four may be given, "
              "and then only tables with exactly those cells are tried")
        for name, text in what.items()
    )


# How a value from several readers or folds was made, for `two-by-two`.
AVERAGING = ("pooled", "averaged", "unclear")


def _averaging(metric: str) -> Input:
    return Input(
        f"{metric}_averaging", "choice",
        f"for a {metric} from several readers or cross-validation folds: pooled (counts summed over them, every "
        "participant counted once; tested as usual), averaged (the mean of their values) or unclear. The last two "
        "are not tested, nor is anything computed from the value, and each has its own note",
        choices=AVERAGING,
    )


# PPV and NPV narrow a check's 2x2 tables only when they were counted in them.
_FROM_SAMPLE = Input(
    "ppv_npv_from_sample", "declaration",
    "PPV and NPV were counted in this study's own sample, not computed for another prevalence; without it "
    "they do not narrow the tables",
)

# What `regression` takes as the name of its statistic.
STATISTIC_NAMES = ("t", "z", "wald")
# What `chi-squared` takes as the test a paper names; "other" is any it does not compute.
CHI_SQUARED_TESTS = ("chi-squared", "fisher", "other")
# What `independent-t`, `paired-t` and `one-way-anova` take as the test a paper names.
INDEPENDENT_T_TESTS = ("student", "welch", "other")
PAIRED_T_TESTS = ("paired-t", "other")
ANOVA_TESTS = ("anova", "welch", "brown-forsythe", "other")
# What `sens-spec-ci` takes as the CI method a paper names; "other" is any it does not compute.
CI_METHODS = (
    "wald", "wilson", "clopper-pearson", "exact", "jeffreys", "mid-p", "likelihood-ratio", "agresti-coull", "logit",
    "other",
)

_SPECS = (
    CheckSpec(
        name="two-by-two",
        description="Is there a whole-number 2x2 table that reproduces every reported metric?",
        source="catalogue #1; Heathers (2025) §4.4.3, Reconstructing contingency tables",
        thesis_core=True,
        function="dtacheck.checks.contingency:check_two_by_two",
        inputs=(
            Input("n_pos", "count", "participants with the target condition (reference standard)"),
            Input("n_neg", "count", "participants without the target condition"),
            Input("n_total", "count", "total participants; if group sizes are unknown, every split is tried"),
            _metric("sensitivity", "sensitivity"),
            _metric("specificity", "specificity"),
            _metric("ppv", "positive predictive value"),
            _metric("npv", "negative predictive value"),
            _metric("accuracy", "accuracy"),
            _metric("prevalence", "prevalence"),
            *_cells(),
            Input(
                "ppv_npv_from_sample", "declaration",
                "PPV and NPV were counted in this study's own sample, so they must fit its table; without a declared "
                "source they need only share one prevalence, and one of them alone is not tested",
            ),
            Input(
                "ppv_npv_prevalence", "reported",
                "the prevalence the paper states for its PPV and NPV, as printed (e.g. 10%), when they were computed "
                "by Bayes' rule and not counted in the sample; not together with ppv_npv_from_sample",
            ),
            _averaging("sensitivity"),
            _averaging("specificity"),
        ),
        requires=(
            "n_pos and n_neg, or n_total (printed cells may give them: n_pos = tp + fn, n_neg = fp + tn); "
            "at least one metric, or printed cells and a group size, to test"
        ),
    ),
    CheckSpec(
        name="sens-spec-ci",
        description=(
            "Does the CI method the paper names, from a fitting 2x2 table, give the reported 95% CI for "
            "sensitivity or specificity?"
        ),
        source=(
            "catalogue A1; builds on Heathers (2025) §4.4.3, Reconstructing contingency tables "
            "(a DTA addition: the book does not cover CIs)"
        ),
        thesis_core=False,
        function="dtacheck.checks.sens_spec_ci:check_sens_spec_ci",
        inputs=(
            Input(
                "metric", "choice", "the metric the CI is for: sensitivity or specificity",
                required=True, choices=("sensitivity", "specificity"),
            ),
            Input("lower", "reported", "lower limit of the 95% CI, as printed (e.g. 66.3%, .663)"),
            Input("upper", "reported", "upper limit of the 95% CI, as printed (e.g. 90.0%, .900)"),
            Input("n_pos", "count", "participants with the target condition (reference standard)"),
            Input("n_neg", "count", "participants without the target condition"),
            Input("n_total", "count", "total participants; if group sizes are unknown, every split is tried"),
            _metric("sensitivity", "sensitivity"),
            _metric("specificity", "specificity"),
            _metric("ppv", "positive predictive value"),
            _metric("npv", "negative predictive value"),
            _metric("accuracy", "accuracy"),
            _metric("prevalence", "prevalence"),
            *_cells(),
            _FROM_SAMPLE,
            Input(
                "method", "choice",
                "the CI method the paper names; without it nothing can be flagged. wald: also asymptotic, normal "
                "approximation, simple; wilson: score, Prism's Wilson/Brown, R's prop.test; clopper-pearson: named so; "
                "exact: a paper that says only exact or exact binomial (Clopper-Pearson, mid-p or Blaker, Minitab's "
                "default); jeffreys: Jeffreys' prior, quantiles or highest density; mid-p: mid-P exact; "
                "likelihood-ratio: profile likelihood; agresti-coull: adjusted Wald, GraphPad's and OpenEpi's modified "
                "Wald, plus four; logit; other: any method not listed (bootstrap, Bayesian, GEE, ...), which is not "
                "checked",
                choices=CI_METHODS,
            ),
            Input(
                "level_95", "declaration",
                "the paper says that the CI is a 95% CI; a CI at another level is never checked",
            ),
            Input(
                "one_result_per_patient", "declaration",
                "each participant gives one result; several lesions, eyes or readings per patient need a "
                "clustered CI, which is not checked",
            ),
        ),
        requires=(
            "the metric, both CI limits and the reported value of that metric; n_pos and n_neg, or n_total "
            "(or printed cells that give them); "
            "any other reported metrics narrow the tables"
        ),
    ),
    CheckSpec(
        name="auc-grain",
        description="Can an empirical AUC on n_pos and n_neg participants take the reported value (GRIM for the AUC)?",
        source=(
            "catalogue A3 (a DTA addition, not in the book: the empirical AUC is Mann-Whitney U over "
            "n_pos × n_neg, Bamber 1975, Hanley and McNeil 1982; reading it as GRIM, Heathers (2025) "
            "§4.4.1, is ours)"
        ),
        thesis_core=False,
        function="dtacheck.checks.auc_grain:check_auc_grain",
        inputs=(
            Input("auc", "reported", "the AUC as printed, as a proportion (e.g. .873)", required=True),
            Input("n_pos", "count", "participants with the target condition (at least 1)"),
            Input("n_neg", "count", "participants without the target condition (at least 1)"),
            Input("n_total", "count", "total participants, with the prevalence; every split it allows is tried"),
            _metric("prevalence", "prevalence (with n_total)"),
            Input(
                "empirical_auc", "declaration",
                "declare that the AUC is the apparent, empirical (trapezoidal or Mann-Whitney) AUC on "
                "exactly these n_pos and n_neg; not a binormal or smoothed AUC, a partial AUC, an "
                "optimism-corrected (bootstrap), cross-validated or averaged AUC, an AUC on imputed or "
                "weighted data, or one computed on fewer patients than reported (missing test results); "
                "without it nothing is tested",
            ),
            Input(
                "no_ties", "declaration",
                "declare that no participant with and none without the condition can share a test "
                "value (grain 1/(n_pos × n_neg)); by default ties are possible (grain "
                "1/(2 × n_pos × n_neg), the weaker check)",
            ),
        ),
        requires="the AUC; n_pos and n_neg, or n_total with the prevalence; the declaration that the AUC is empirical",
    ),
    CheckSpec(
        name="cutoff-table",
        description=(
            "Can sensitivity and specificity at several cutoffs of one test, on the same patients, be true "
            "with TP never rising and TN never falling at stricter cutoffs?"
        ),
        source=(
            "catalogue A4; builds on Heathers (2025) §4.4.3, Reconstructing contingency tables "
            "(a DTA addition: the book does not cover cutoff tables)"
        ),
        thesis_core=False,
        function="dtacheck.checks.cutoff_table:check_cutoff_table",
        inputs=(
            Input(
                "rows", "cutoff_rows",
                "the table's rows in order, LOOSEST cutoff first (the cutoff is a label, never read as a "
                "number): each row's cutoff and its sensitivity and specificity as printed; in a file a row "
                "may also give ppv, npv or accuracy, and the cells tp, fp, fn, tn printed at that cutoff "
                "(any subset, whole numbers), which narrow its tables",
                required=True,
            ),
            Input("n_pos", "count", "participants with the target condition (the same for every row)"),
            Input("n_neg", "count", "participants without the target condition"),
            Input("n_total", "count", "total participants; if group sizes are unknown, every split is tried"),
            _metric("prevalence", "prevalence (once, for the whole table)"),
            _FROM_SAMPLE,
        ),
        requires="two or more rows, loosest cutoff first; n_pos and n_neg, or n_total (with the prevalence)",
    ),
    CheckSpec(
        name="percentage-sum",
        description="Can the percentages of mutually exclusive categories sum to 100%?",
        source="catalogue #3; Heathers (2025) §4.1.1, Simple numerical errors: summation",
        thesis_core=False,
        function="dtacheck.checks.simple_errors:check_percentage_sum",
        inputs=(
            Input(
                "percentages", "reported_list",
                "each category's share, as printed (e.g. 40%, 33.3%, .25)", required=True,
            ),
            Input(
                "mutually_exclusive", "declaration",
                "declare that every participant is in exactly one listed category "
                "(no overlaps, none missing); without it nothing is tested",
            ),
        ),
    ),
    CheckSpec(
        name="summary-order",
        description="Can a reported min, Q1, median, Q3 and max be in order, within stated limits?",
        source="catalogue #3; Heathers (2025) §4.1.2, Simple numerical errors: consistency",
        thesis_core=False,
        function="dtacheck.checks.simple_errors:check_summary_order",
        inputs=(
            Input("minimum", "reported", "reported minimum, as printed"),
            Input("q1", "reported", "reported first quartile, as printed"),
            Input("median", "reported", "reported median, as printed"),
            Input("q3", "reported", "reported third quartile, as printed"),
            Input("maximum", "reported", "reported maximum, as printed"),
            Input(
                "lower_bound", "reported",
                "stated eligibility limit below, read exactly (e.g. 30 for BMI > 30; "
                "> and >= are both tested as >=)",
            ),
            Input(
                "upper_bound", "reported",
                "stated eligibility limit above, read exactly (e.g. 65 for age <= 65)",
            ),
        ),
        requires="at least two values, one of them from minimum, q1, median, q3, maximum",
    ),
    CheckSpec(
        name="participant-flow",
        description="Do the participant-flow counts add up the way the paper says they should?",
        source="catalogue #2; Heathers (2025) §4.1.3, Sample and cell size mysteries",
        thesis_core=False,
        function="dtacheck.checks.participant_flow:check_participant_flow",
        inputs=(
            Input(
                "counts",
                "named-counts",
                "named whole-number counts from the flow, e.g. enrolled=984 excluded=45",
            ),
            Input(
                "relations",
                "relations",
                "totals and the parts that should add up to them, "
                "e.g. 'enrolled = excluded + analysed'",
            ),
        ),
        requires="the counts, and at least one relation naming only those counts",
    ),
    CheckSpec(
        name="sd-range",
        description="Can n values between the reported min and max have an SD this large?",
        source="catalogue #9; Heathers (2025) §4.1.5, The 'quick' SD check (exact bound)",
        thesis_core=False,
        function="dtacheck.checks.sd_range:check_sd_range",
        inputs=(
            Input("sd", "reported", "reported sample SD, as printed", required=True),
            Input("minimum", "reported", "reported minimum, as printed", required=True),
            Input("maximum", "reported", "reported maximum, as printed", required=True),
            Input("n", "count", "number of values the SD, min and max describe", required=True),
            Input(
                "mean", "reported",
                "reported mean, as printed (optional); the bound is then the largest SD with that mean, "
                "tighter the nearer the mean is to the min or max",
            ),
        ),
    ),
    CheckSpec(
        name="sd-or-se",
        description="Is a spread labelled SD or SE possible as labelled, given n and the bounds the data lie in?",
        source="catalogue #10; Heathers (2025) §4.1.4, Confusing SD and SE",
        thesis_core=False,
        function="dtacheck.checks.sd_or_se:check_sd_or_se",
        inputs=(
            Input("mean", "reported", "reported mean, as printed", required=True),
            Input("spread", "reported", "the spread printed with the mean (the ± value), as printed", required=True),
            Input(
                "labelled", "choice",
                "what the paper calls the spread: sd or se (an SE implies SD = SE x sqrt(n))",
                required=True, choices=("sd", "se"),
            ),
            Input("n", "count", "number of values the mean and spread describe", required=True),
            Input("lower_bound", "reported", "lowest value the data can take, as printed (see bounds)"),
            Input("upper_bound", "reported", "highest value the data can take, as printed (see bounds)"),
            Input(
                "bounds", "choice",
                "where the bounds come from: observed (a reported min and max, read as rounded; only "
                "then is a too-small SD tested), stated (a range the paper states, e.g. a scale's 0 to "
                "72 or an eligibility limit, read exactly) or declared (your judgement of a range no real "
                "sample leaves, e.g. age 0 to 120, read exactly and shown in the output)",
                choices=("observed", "stated", "declared"),
            ),
        ),
        requires=(
            "the mean, the spread, its label and n; both bounds and their kind to test anything "
            "(without them the result is NOT_CHECKABLE)"
        ),
    ),
    CheckSpec(
        name="f-to-p",
        description="Does the reported p follow from the F statistic and its degrees of freedom?",
        source="catalogue #18; Heathers (2025) §4.2.4, Two-way ANOVAs etc. (F-to-p conversion)",
        thesis_core=False,
        function="dtacheck.checks.f_to_p:check_f_to_p",
        inputs=(
            Input("f", "reported", "reported F statistic, as printed", required=True, percent_allowed=False),
            Input("df1", "count", "numerator (effect) degrees of freedom", required=True),
            Input("df2", "count", "denominator (error) degrees of freedom", required=True),
            Input(
                "p", "p",
                'reported p-value, as printed: "= .032", "< .001", "> .05", "= .000" '
                '(below .0005), or "n.s." (read as p >= alpha, .05 unless --alpha is set; for a '
                'stated threshold enter the claim, e.g. "> .10")',
            ),
            _ordinary_p("this F", "corrected for sphericity (Greenhouse-Geisser, Huynh-Feldt)"),
        ),
        requires="f, df1 and df2; a p-value to test and its declaration as the ordinary p",
        settings=_P_SETTINGS,
    ),
    CheckSpec(
        name="independent-t",
        description="Does a Student or Welch t-test, one- or two-sided, reproduce the reported t and p?",
        source="catalogue #6; Heathers (2025) §4.2.1, Independent-sample t-tests",
        thesis_core=False,
        function="dtacheck.checks.independent_t:check_independent_t",
        inputs=(
            Input("mean1", "reported", "group 1 mean, as printed", required=True, percent_allowed=False),
            Input("sd1", "reported", "group 1 SD, as printed", required=True, percent_allowed=False),
            Input("n1", "count", "group 1 size", required=True),
            Input("mean2", "reported", "group 2 mean, as printed", required=True, percent_allowed=False),
            Input("sd2", "reported", "group 2 SD, as printed", required=True, percent_allowed=False),
            Input("n2", "count", "group 2 size", required=True),
            Input(
                "t", "reported",
                "reported t statistic, as printed; its sign is ignored (group order is arbitrary; "
                "a one-sided test's direction comes from the means)",
                percent_allowed=False,
            ),
            Input("p", "p", _P_HELP),
            _sidedness("that of mean1 - mean2 (greater: the alternative mean1 > mean2)"),
            _df("df", "the t's degrees of freedom", "n1 + n2 - 2, or Welch's with decimals or by name"),
            _named_test(INDEPENDENT_T_TESTS, "student (also a paper that says only t test); welch (unequal variances)"),
            _ordinary_p("its test", "exact or corrected"),
        ),
        requires=(
            "both groups' mean, SD and n; to test a t, its df; to test a p, its declaration as the ordinary p, and "
            "the t with its df or the name of the test"
        ),
        settings=_P_SETTINGS,
    ),
    CheckSpec(
        name="paired-t",
        description="Does a correlation in [-1, 1] make a paired t-test reproduce the reported t and p?",
        source="catalogue #17; Heathers (2025) §4.2.2, Within-subjects t-tests",
        thesis_core=False,
        function="dtacheck.checks.paired_t:check_paired_t",
        inputs=(
            Input(
                "mean1", "reported", "first measurement's mean (e.g. before), as printed",
                required=True, percent_allowed=False,
            ),
            Input("sd1", "reported", "first measurement's SD, as printed", required=True, percent_allowed=False),
            Input(
                "mean2", "reported", "second measurement's mean (e.g. after), as printed",
                required=True, percent_allowed=False,
            ),
            Input("sd2", "reported", "second measurement's SD, as printed", required=True, percent_allowed=False),
            Input("n", "count", "number of participants measured both times (pairs)", required=True),
            Input(
                "t", "reported",
                "reported paired t statistic, as printed; its sign is ignored (a one-sided test's "
                "direction comes from the means)",
                percent_allowed=False,
            ),
            Input("p", "p", _P_HELP),
            _sidedness("that of mean1 - mean2 (greater: the alternative mean1 > mean2)"),
            _df("df", "the t's degrees of freedom", "n - 1"),
            _named_test(PAIRED_T_TESTS, "paired-t"),
            _ordinary_p("its test", "exact or corrected"),
        ),
        requires=(
            "both measurements' mean and SD, the number of pairs; to test a t, its df; to test a p, its declaration as "
            "the ordinary p, and the t with its df or the name of the test"
        ),
        settings=_P_SETTINGS,
    ),
    CheckSpec(
        name="one-way-anova",
        description="Does a classic, Welch or Brown-Forsythe one-way ANOVA from group means, SDs and ns reproduce the reported F and p?",
        source="catalogue #13; Heathers (2025) §4.2.3, One-way ANOVA",
        thesis_core=False,
        function="dtacheck.checks.one_way_anova:check_one_way_anova",
        inputs=(
            Input(
                "groups", "groups",
                "each group's mean, SD and n, as printed (at least two groups)",
                required=True,
            ),
            Input("f", "reported", "reported F statistic, as printed", percent_allowed=False),
            Input("p", "p", _P_HELP),
            _df("df1", "the F's first (numerator) degrees of freedom", "the number of groups less 1"),
            _df("df2", "the F's second (denominator) degrees of freedom",
                "all participants less the number of groups, or Welch's or Brown-Forsythe's with decimals or by name"),
            _named_test(ANOVA_TESTS, "anova (the classic one-way ANOVA); welch; brown-forsythe (F*)"),
            _ordinary_p("its test", "corrected"),
        ),
        requires=(
            "two or more groups' mean, SD and n; to test an F, its df1 and df2; to test a p, its declaration as the "
            "ordinary p, and the F with its df or the name of the test"
        ),
        settings=_P_SETTINGS,
    ),
    CheckSpec(
        name="chi-squared",
        description=(
            "Does any test printed as chi-squared (Pearson, Yates, likelihood ratio, N-1, Fisher's exact, ...) "
            "on the table of counts reproduce the reported chi-squared and p?"
        ),
        source="catalogue #5; Heathers (2025) §4.2.5, Chi-squared",
        thesis_core=False,
        function="dtacheck.checks.chi_squared:check_chi_squared",
        inputs=(
            Input(
                "table", "table",
                "the table of counts, one row at a time (at least 2 rows of at least 2 counts)",
                required=True,
            ),
            Input("chi2", "reported", "reported chi-squared statistic, as printed", percent_allowed=False),
            Input("p", "p", _P_HELP),
            _sidedness("", choices=(TWO_SIDED, ONE_SIDED)),
            Input(
                "test", "choice",
                "the test the paper names; without it a p is never flagged. "
                "chi-squared: an ordinary chi-squared test, whichever version (Fisher's p is accepted too, since "
                "software prints it in the same table); fisher: Fisher's exact test; other: any other test, which "
                "is not checked (chi-squared for trend, McNemar, stratified Mantel-Haenszel, survey-weighted, "
                "a simulated p, an adjusted model, ...)",
                choices=CHI_SQUARED_TESTS,
            ),
        ),
        requires=(
            "a table of counts, at least 2x2; a chi-squared statistic, or a p-value and the test the paper names"
        ),
        settings=_P_SETTINGS,
    ),
    CheckSpec(
        name="regression",
        description="Do a regression coefficient, its SE, the t or z statistic and p agree (B or odds ratio)?",
        source="catalogue #14; Heathers (2025) §4.2.6, Checking regression statistics",
        thesis_core=False,
        function="dtacheck.checks.regression:check_regression",
        inputs=(
            Input(
                "coefficient", "reported",
                "the coefficient as printed: B (log-odds in a logistic model) or the odds ratio; "
                "both readings are tried",
                percent_allowed=False,
            ),
            Input("se", "reported", "its standard error, as printed", percent_allowed=False),
            Input(
                "statistic", "reported",
                "the test statistic, as printed: t or z (B / SE), or its square (SPSS's 'Wald' column, "
                "an F with 1 df); both readings are tried; printed negative, it must match the sign of B "
                "(or of ln OR); printed without a sign, it is compared as |t|",
                percent_allowed=False,
            ),
            Input("p", "p", _P_HELP),
            Input(
                "df", "count",
                "residual degrees of freedom, if printed; without it, p is read from t with any df",
            ),
            _sidedness(
                "the sign of the coefficient (greater: B > 0, or OR > 1); without a coefficient and SE, "
                "the sign of a statistic printed negative (one printed without a sign leaves it open)"
            ),
            Input(
                "statistic_name", "choice",
                "what the paper calls the statistic: t, z or wald (any Wald statistic, B / SE or its square); leave it out "
                "for anything else ('statistic', chi-squared, likelihood ratio, F). Without it the statistic is never "
                "flagged for not being B / SE, and a note says whether it is",
                choices=STATISTIC_NAMES,
            ),
            _ordinary_p("the statistic", "from a likelihood-ratio test, robust or bootstrapped"),
        ),
        requires=(
            "the statistic and p, or the coefficient and SE with the statistic or p; to test them, the statistic's name "
            "(for a statistic beside a coefficient and SE) and the declaration of p as the ordinary p"
        ),
        settings=_P_SETTINGS,
    ),
    CheckSpec(
        name="odds-ratio-ci",
        description="Is the confidence interval symmetric around the estimate, on the log scale for an odds ratio?",
        source=(
            "catalogue #14; Heathers (2025) §4.2.6, Checking regression statistics "
            "(an extension: the book does not cover odds ratios)"
        ),
        thesis_core=False,
        function="dtacheck.checks.odds_ratio_ci:check_odds_ratio_ci",
        inputs=(
            Input(
                "estimate", "reported",
                "the odds ratio, or B (log odds ratio), as printed; both readings are tried",
                percent_allowed=False,
            ),
            Input("lower", "reported", "lower confidence limit, as printed", percent_allowed=False),
            Input("upper", "reported", "upper confidence limit, as printed", percent_allowed=False),
            Input(
                "wald", "declaration",
                "declare that the CI is a Wald CI (estimate ± z SE on the model's scale: Stata, SPSS, "
                "R's confint.default); not profile likelihood (R's confint on a glm), exact or mid-p, "
                "which are not symmetric; without it nothing is tested",
            ),
        ),
        requires="the estimate, both confidence limits and the declaration that the CI is Wald",
    ),
    CheckSpec(
        name="z-or-q",
        description="Does the reported p follow from a Z statistic (two- or one-sided) or a Q statistic and its df?",
        source="catalogue #12; Heathers (2025) §4.2.7, Other recalculable statistics",
        thesis_core=False,
        function="dtacheck.checks.z_or_q:check_z_or_q",
        inputs=(
            Input(
                "z", "reported",
                "reported Z statistic (e.g. a DeLong AUC comparison), as printed; its sign matters "
                "only for a stated direction (sidedness greater or less)",
                percent_allowed=False,
            ),
            Input(
                "q", "reported",
                "reported Q statistic (e.g. Cochran's Q), as printed; read as chi-squared with df",
                percent_allowed=False,
            ),
            Input("df", "count", "degrees of freedom of Q (not given with Z)"),
            Input(
                "p", "p",
                'reported p-value, as printed: "= .032", "< .001", "> .05", "= .000" '
                '(below .0005), or "n.s." (read as p >= alpha, .05 unless --alpha is set)',
            ),
            _sidedness(
                "the sign of Z as printed (greater: Z > 0); a Z printed without a minus sign may be |Z|, "
                "so it leaves the direction open; with Q only two-sided applies"
            ),
            _ordinary_p("this Z or Q", "exact, as a rank test's or Cochran's Q's may be"),
        ),
        requires="either z, or q with df; a p-value to test and its declaration as the ordinary p",
        settings=_P_SETTINGS,
    ),
    CheckSpec(
        name="statistic-to-p",
        description=(
            "Does the reported p follow from a t, chi-squared or r statistic and its df, "
            "as printed without the data (t(28) = 2.20, p = .036)?"
        ),
        source="catalogue #16; Heathers (2025) §4.3, StatCheck",
        thesis_core=False,
        function="dtacheck.checks.statistic_to_p:check_statistic_to_p",
        inputs=(
            Input(
                "t", "reported",
                "reported t statistic, as printed; its sign matters only for a stated direction "
                "(sidedness greater or less)",
                percent_allowed=False,
            ),
            Input(
                "chi2", "reported",
                "reported chi-squared statistic, as printed; read as the upper tail of chi-squared(df)",
                percent_allowed=False,
            ),
            Input(
                "r", "reported",
                "reported correlation r, as printed, between -1 and 1; read as t = r sqrt(df) / sqrt(1 - r^2)",
                percent_allowed=False,
            ),
            Input("df", "count", "degrees of freedom of the statistic (for r, n - 2)"),
            Input("p", "p", _P_HELP),
            _sidedness(
                "the sign of r, or of t when printed with a minus sign (greater: r > 0 or t > 0); a t "
                "printed without a minus sign may be |t|, so it leaves the direction open; with "
                "chi-squared only two-sided applies"
            ),
            _ordinary_p("this t, chi-squared or r", "exact (Fisher's) or continuity-corrected (Yates's) beside a chi-squared"),
        ),
        requires="one of t, chi2 or r, with df; a p-value to test and its declaration as the ordinary p",
        settings=_P_SETTINGS,
    ),
    CheckSpec(
        name="grim",
        description="Can a mean of integer-scored data take the reported value, given n and the number of items?",
        source="catalogue #7; Heathers (2025) §4.4.1, GRIM: assessing means",
        thesis_core=False,
        function="dtacheck.checks.grim:check_grim",
        inputs=(
            Input("mean", "reported", "reported mean, as printed", required=True, percent_allowed=False),
            Input("n", "count", "number of participants the mean describes", required=True),
            Input(
                "items", "count",
                "number of integer-scored items averaged into each participant's score "
                "(default 1: a single item or a sum score)",
            ),
            Input(
                "integer_data", "declaration",
                "declare that every response is a whole number (e.g. a questionnaire item "
                "scored 1 to 7); never true for age, BMI or lab values; without it nothing is tested",
            ),
        ),
        requires="the mean, n and the declaration that the data are integer-valued",
    ),
    CheckSpec(
        name="grimmer",
        description="Can a mean and SD of integer-scored data take the reported values, given n and the number of items?",
        source="catalogue #8; Heathers (2025) §4.6, GRIMMER",
        thesis_core=False,
        function="dtacheck.checks.grimmer:check_grimmer",
        inputs=(
            Input("mean", "reported", "reported mean, as printed", required=True, percent_allowed=False),
            Input(
                "sd", "reported", "reported SD, as printed (denominator n - 1 or n: both are tried)",
                required=True, percent_allowed=False,
            ),
            Input("n", "count", "number of participants the mean and SD describe (at least 2)", required=True),
            Input(
                "items", "count",
                "number of integer-scored items averaged into each participant's score "
                "(default 1: a single item or a sum score)",
            ),
            Input(
                "integer_data", "declaration",
                "declare that every response is a whole number (e.g. a questionnaire item "
                "scored 1 to 7); never true for age, BMI or lab values; without it nothing is tested",
            ),
        ),
        requires="the mean, the SD, n and the declaration that the data are integer-valued",
    ),
    CheckSpec(
        name="grim-percentage",
        description="Can a whole count out of n give the reported percentage, or which n up to a bound can?",
        source="catalogue #4; Heathers (2025) §4.4.2, Reconstructing prevalence (GRIM on percentages)",
        thesis_core=False,
        function="dtacheck.checks.grim_percentage:check_grim_percentage",
        inputs=(
            Input(
                "percentage", "reported",
                "the share of participants, as printed (e.g. 49.1%, or a proportion such as .491)",
                required=True,
            ),
            Input("n", "count", "number of participants the percentage is of"),
            Input(
                "max_n", "count",
                "when n is unknown: the largest n to try (at most 100000); every n from 1 up "
                "that could give the percentage is listed. With the count: the group's size, and "
                "every whole number from the count up to it is accepted (some may be missing)",
            ),
            Input(
                "count", "count",
                "the count printed with the percentage (45 in \"45 (30.0%)\"): then only the "
                "denominators accepted are tried: n alone, or the count up to max_n",
            ),
            Input(
                "denominators", "counts",
                "with the count: other denominators the percentage may be of, accepted beside n or "
                "max_n (e.g. the row total for a row percentage, the whole sample)",
            ),
            Input(
                "binary_data", "declaration",
                "declare that the percentage is a count out of n (the share of participants with a "
                "yes/no property); never a mean percentage, a percent change, or a weighted or "
                "imputed share; without it nothing is tested",
            ),
        ),
        requires=(
            "the percentage, n or max_n (not both), and the declaration that the data are binary; "
            "the count if the paper prints it"
        ),
    ),
    CheckSpec(
        name="debit",
        description="Can a binary (0/1) variable have the reported mean and SD, given n?",
        source="catalogue #15; Heathers (2025) §6.1, Analyzing regression coefficients with DEBIT",
        thesis_core=False,
        function="dtacheck.checks.debit:check_debit",
        inputs=(
            Input(
                "mean", "reported", "reported mean, as printed, as a proportion (e.g. 0.41)",
                required=True, percent_allowed=False,
            ),
            Input(
                "sd", "reported", "reported SD, as printed; the denominators n - 1 and n are both tried",
                required=True, percent_allowed=False,
            ),
            Input("n", "count", "number of participants the mean and SD describe (at least 2)", required=True),
            Input(
                "binary_data", "declaration",
                "declare that the variable is coded 0/1 (e.g. present/absent) and each participant "
                "counts once; never a weighted or imputed mean; without it nothing is tested",
            ),
        ),
        requires="the mean, the SD, n and the declaration that the data are binary",
    ),
    CheckSpec(
        name="scatter-count",
        description="Does a scatter plot show no more distinct markers than the reported n?",
        source="catalogue #25; Heathers (2025) §7.1, Scatter plots (XY data)",
        thesis_core=False,
        function="dtacheck.checks.scatter_count:check_scatter_count",
        inputs=(
            Input(
                "markers", "count",
                "the number of distinct markers in the plot: count only markers that are clearly "
                "separate (a large blob is one marker, not an estimate of several); legend symbols "
                "are not data",
                required=True,
            ),
            Input("n", "count", "the reported number of participants the plot shows", required=True),
            Input(
                "one_sample", "declaration",
                "declare that the plot shows one sample, one marker per participant: no pooled "
                "groups, no repeated time points, no plotted summaries such as group means; "
                "without it nothing is tested",
            ),
        ),
        requires="the marker count, n and the declaration that the plot shows one sample",
    ),
    CheckSpec(
        name="scatter-stats",
        description=(
            "Can n points under the marks read from a scatter plot have the reported medians, quartiles "
            "and means (and, as a note, r)?"
        ),
        source="catalogue no. 26; Heathers (2025) §7.1, Scatter plots (XY data)",
        thesis_core=False,
        function="dtacheck.checks.scatter_stats:check_scatter_stats",
        inputs=(
            Input(
                "markers", "points",
                "each distinct marker read from the plot, X Y in data units (legend symbols are not data)",
                required=True, flag="marker",
            ),
            Input(
                "overlaps", "blobs",
                "each overlap blob read from the plot, X Y HX HY in data units: its centre, and how far "
                "its ink reaches from the centre on each axis (half its width and height); a blob holds "
                "at least one point, possibly more, each within HX and HY plus the tolerance of the centre",
                flag="overlap",
            ),
            Input(
                "tolerance_x", "number",
                "how far a read X may lie from the true one, in data units (declared; a figure reader "
                "states it: half a marker plus half a pixel)",
                required=True,
            ),
            Input("tolerance_y", "number", "the same for Y, in data units (declared)", required=True),
            Input("n", "count", "the reported number of participants the plot shows", required=True),
            Input("x_median", "reported", "reported median of X (the horizontal axis), as printed", percent_allowed=False),
            Input("x_q1", "reported", "reported first quartile (lower end of the IQR) of X (the horizontal axis), as printed", percent_allowed=False),
            Input("x_q3", "reported", "reported third quartile (upper end of the IQR) of X (the horizontal axis), as printed", percent_allowed=False),
            Input("x_mean", "reported", "reported mean of X (the horizontal axis), as printed", percent_allowed=False),
            Input("y_median", "reported", "reported median of Y (the vertical axis), as printed", percent_allowed=False),
            Input("y_q1", "reported", "reported first quartile (lower end of the IQR) of Y (the vertical axis), as printed", percent_allowed=False),
            Input("y_q3", "reported", "reported third quartile (upper end of the IQR) of Y (the vertical axis), as printed", percent_allowed=False),
            Input("y_mean", "reported", "reported mean of Y (the vertical axis), as printed", percent_allowed=False),
            Input(
                "r", "reported",
                "reported correlation of X and Y (Pearson or Spearman), as printed; only ever a note",
                percent_allowed=False,
            ),
            Input(
                "one_sample", "declaration",
                "declare that the plot shows one sample, one point per participant, and that it is the "
                "sample the reported statistics describe (which value belongs to which axis is yours to "
                "say); without it nothing is tested",
            ),
        ),
        requires=(
            "the markers (and any overlap blobs, with their extents), both tolerances, n, the declaration that the plot shows "
            "the one sample analysed, and at least one reported median, quartile, mean or r"
        ),
    ),
    CheckSpec(
        name="roc-curve",
        description=(
            "Can corners read from an ROC figure be the empirical ROC curve on n_pos and n_neg, with the "
            "reported operating point and AUC?"
        ),
        source=(
            "catalogue A5; builds on Heathers (2025) §4.4.3, Reconstructing contingency tables, and "
            "§7.1, data from figures (a DTA addition: the book has no ROC curves)"
        ),
        thesis_core=False,
        function="dtacheck.checks.roc_curve:check_roc_curve",
        inputs=(
            Input(
                "corners", "points",
                "every corner of the curve, in order from (0, 0) to (1, 1), each X Y in data units as "
                "read from the figure: x = 1 - specificity, y = sensitivity, as proportions",
                required=True, flag="corner",
            ),
            Input(
                "tolerance", "number",
                "how far a read corner may lie from the true one on either axis, in data units "
                "(declared; a figure reader states it: half the line width plus half a pixel)",
                required=True,
            ),
            Input("n_pos", "count", "participants with the target condition (at least 1)", required=True),
            Input("n_neg", "count", "participants without the target condition (at least 1)", required=True),
            _metric("sensitivity", "sensitivity at the reported operating point"),
            _metric("specificity", "specificity at the reported operating point"),
            Input("auc", "reported", "the AUC as printed, as a proportion (e.g. .873)"),
            Input(
                "empirical_curve", "declaration",
                "declare that the figure shows one empirical (step) ROC curve of one test on exactly "
                "these n_pos and n_neg, and that the corners are every corner of it; not a smoothed or "
                "binormal curve, and not one of several curves in one figure; without it nothing is tested",
            ),
        ),
        requires=(
            "the corners, the tolerance, n_pos and n_neg, and the declaration that the curve is "
            "empirical; a reported operating point (sensitivity and specificity) and AUC are optional"
        ),
    ),
    CheckSpec(
        name="multiple-testing",
        description=(
            "Is every adjusted p at least its raw p, and does a Benjamini-Hochberg recomputation "
            "from the raw p-values give the adjusted ones?"
        ),
        source="catalogue A2 (a DTA addition: multiple-testing consistency, not in the book)",
        thesis_core=False,
        function="dtacheck.checks.multiple_testing:check_multiple_testing",
        inputs=(
            Input(
                "raw", "p_list",
                'the raw p-values, as printed (e.g. "= .012" "< .001"), every test in the family',
                required=True,
            ),
            Input(
                "adjusted", "p_list",
                "the adjusted p-values (or FDR q-values), as printed, one per raw p, in the same order",
                required=True,
            ),
            Input(
                "benjamini_hochberg", "declaration",
                "declare that the adjusted values are Benjamini-Hochberg (FDR) over exactly these tests, "
                "the whole family with none left out; not Bonferroni, Holm, Benjamini-Yekutieli or "
                "Storey q-values; without it only adjusted >= raw is tested",
            ),
        ),
        requires="at least two raw p-values and as many adjusted values",
    ),
)

REGISTRY: Mapping[str, CheckSpec] = {spec.name: spec for spec in _SPECS}
