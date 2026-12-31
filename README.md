# dtacheck

Consistency checks for the numbers reported in diagnostic-accuracy papers.

Given what a paper reports (sample sizes, sensitivity, specificity, PPV, …),
dtacheck asks whether those numbers can all be true at once. Some can't: if
50 patients had the condition, sensitivity can be 86% or 88% but never 87%.

Version 0.1.0: **manual mode**. You type in the numbers a paper prints,
and each check returns a tier with the evidence behind it. It comes as a
Python library and a `dtacheck` command. The automated pipeline, from
paper to tier, comes later (see [Goals](#goals)). dtacheck is not yet on
PyPI.

## What a flag means

A flag (an `INFEASIBLE` result, tier 1) means no reading of the numbers
fits. No whole-number data, under any conventional rounding and any
accepted method variant, give everything that was printed. **That's a
reason to verify, not evidence of misconduct.** Typos, wrong
denominators, mislabelled metrics and values copied from different
analyses produce exactly the same signal. Every text output that
contains a flag ends with that wording and lists those innocent
explanations; JSON output carries it as `framing`.

The guarantee the checks are built around: **a check is designed to never
flag numbers that were computed honestly and rounded in any conventional
way.**

- You enter values as printed, as text. "87" and "87.0" are different
  claims: the printed decimals are the precision the authors claimed.
- A rounded value stands for its whole rounding interval, both exact
  halves included (12.5% may be printed as 12% or 13%). A recomputed
  statistic is flagged only if no inputs within those intervals give what
  was printed.
- Every accepted variant is tried before anything is flagged: Student
  and Welch, Pearson, Yates and Fisher, one- and two-sided, and so on.
  Where the methods can never be listed in full, a value is tested only
  if the paper names its method or you declare what it is: confidence
  intervals; a p, alone or beside its statistic; and the statistic of a
  regression row. A t or F beside its groups' means and SDs is tested only
  if its printed degrees of freedom are those of a test tried here.
- Checks that only make sense for some data (GRIM, GRIMMER, DEBIT,
  percentage sums, …) run only when you declare that the data qualify.
  They never guess.
- Each check has a seeded property test: it generates honest data,
  rounds the reported values conventionally, and fails if the check ever
  flags them.

**Known gap: false flags are possible.** The guarantee holds only for the
methods a check tries, and its property test covers only those. These cases
are known, and still open. Do not count such flags as errors until they are
fixed:

- `two-by-two` flags a correct sensitivity or specificity that is an average
  over readers or cross-validation folds, unless you declare it (issue #83,
  [ADR 0019](docs/adr/0019-averaged-values-are-not-tested.md)). The pipeline
  declares it from the paper's words
  ([ADR 0020](docs/adr/0020-declarations-for-dta-values-by-rule.md)), but can
  miss an average that is worded otherwise or not mentioned. This one
  matters most: it is the thesis core. `cutoff-table` flags such averages too,
  and there it cannot be declared (the pipeline leaves them out).
- `sens-spec-ci` in the pipeline takes a CI as 95% and one result per patient
  unless the paper says otherwise (ADR 0020). A paper with several lesions per
  patient that does not say so can be flagged for a correct CI.
- `statistic-to-p`, `z-or-q`, `f-to-p` and `chi-squared` test a p beside its
  statistic only if you declare it the ordinary p, or name the test
  ([ADR 0021](docs/adr/0021-a-p-beside-its-statistic-needs-a-declaration.md)). The
  pipeline declares it from the paper's words, so a p that is corrected without
  a word about it can still be flagged.
- `independent-t`, `paired-t` and `one-way-anova` test a t or F only if its printed
  df is that of a test they compute
  ([ADR 0022](docs/adr/0022-test-a-t-or-f-only-by-its-printed-df.md)). Values that
  were transformed have the same df. The pipeline leaves out papers that speak of
  log-transformed values; in manual mode, look for this yourself.
- `regression` tests the statistic against coefficient / SE only if you say that the
  paper calls it t, z or Wald, and p only if you declare it the ordinary p
  ([ADR 0023](docs/adr/0023-a-regression-row-is-a-flag-only-as-declared.md)). A
  likelihood-ratio χ² printed as "Wald", or robust standard errors that the paper
  does not mention, can still give a flag.
- `multiple-testing` and `roc-curve` flag values from methods they do not know (#82).
- `chi-squared` flags a correct χ² that is survey-weighted, stratified, or
  McNemar's on a table not stated to be paired, when no test name is entered:
  a printed χ² is taken for a chi-squared test of the table
  ([ADR 0017](docs/adr/0017-test-a-p-alone-only-by-its-named-test.md)).

| Tier | Meaning |
|---|---|
| `INFEASIBLE` (1) | No reading fits. The only flag. |
| `UNUSUAL_ROUNDING` (2) | Fits only if some value was truncated rather than rounded, or rounded twice (93.846 to 93.85 to 93.9). Not a flag. |
| `FEASIBLE` (3) | Fits under conventional rounding. The evidence shows how: a witness table, the variant that matched. |
| `NOT_CHECKABLE` | Nothing was tested: an input or a declaration is missing, or no value could have failed at the printed precision. Never a pass. |

A result may also carry **notes**, such as `one-sided-not-stated`. A note
is a caveat to check in the paper, not a tier: it neither makes nor
clears a flag.

## Installing

dtacheck needs Python 3.11 or later; its only runtime dependency is
SciPy. Until it is on PyPI, install it from a copy of this repository:

```
pip install .
```

That gives you the `dtacheck` command and the `dtacheck` Python package.
To work on dtacheck itself, install it editable with the test
dependencies and run the tests (R is not needed):

```
pip install -e ".[dev]"
pytest
```

## Thesis core and experimental checks

dtacheck is also the software of an MSc Statistics thesis. The **thesis
core** is the set of checks the thesis validates end to end through the
pipeline: extraction and check together, measured on papers
cross-checked by different methods (ADR 0024). A pilot of about 50 papers will choose the core by how often each
check applies and how reliably its inputs can be extracted. Until then
only `two-by-two` is thesis core.

Every other check is **experimental**. Each one passes its hand-worked
examples (the book's own where they exist) and its property test, and
agrees with R `scrutiny` or `statcheck` where they overlap (GRIM,
GRIMMER, GRIM on percentages, DEBIT, `statistic-to-p`). But the thesis
does not validate it, so its results have not been measured on
cross-checked papers. The label is shown by `dtacheck list`, in each
check's `--help`, next to every result, and in JSON as
`"experimental": true`. Choosing the thesis core changes only the label,
never what a check computes.

## The checks

| Check | Asks | Source |
|---|---|---|
| `two-by-two` | Does a whole-number 2×2 table reproduce every reported metric (sensitivity, specificity, PPV, NPV, accuracy, prevalence)? | §4.4.3 |
| `sens-spec-ci` | Does the CI method the paper names, from a fitting 2×2 table, give the reported 95% CI for sensitivity or specificity? | DTA addition |
| `auc-grain` | Can an empirical AUC on n_pos and n_neg participants take the reported value (GRIM for the AUC)? | DTA addition |
| `cutoff-table` | Can sensitivity and specificity at several cutoffs of one test be true, with TP never rising and TN never falling at stricter cutoffs? | DTA addition |
| `percentage-sum` | Can the percentages of mutually exclusive categories sum to 100%? | §4.1.1 |
| `summary-order` | Can a reported min, Q1, median, Q3 and max be in order, within stated limits? | §4.1.2 |
| `participant-flow` | Do the participant-flow counts add up the way the paper says they should? | §4.1.3 |
| `sd-or-se` | Is a spread labelled SD or SE possible as labelled, given n and the bounds the data lie in? | §4.1.4 |
| `sd-range` | Can n values between the reported min and max have an SD this large? | §4.1.5 |
| `independent-t` | Does a Student or Welch t-test reproduce the reported t and p? | §4.2.1 |
| `paired-t` | Does a correlation in [-1, 1] make a paired t-test reproduce the reported t and p? | §4.2.2 |
| `one-way-anova` | Does a classic, Welch or Brown-Forsythe one-way ANOVA from group summaries reproduce the reported F and p? | §4.2.3 |
| `f-to-p` | Does the reported p follow from F and its degrees of freedom? | §4.2.4 |
| `chi-squared` | Does any test printed as "chi-squared" (Pearson, Yates, likelihood ratio, N−1, Fisher, …) on the table of counts reproduce the reported χ² and p? | §4.2.5 |
| `regression` | Do a coefficient, its SE, the t or z statistic and p agree (B or odds ratio)? | §4.2.6 |
| `odds-ratio-ci` | Is a Wald CI symmetric around its estimate (on the log scale for an odds ratio)? | §4.2.6, extended |
| `z-or-q` | Does the reported p follow from a Z, or a Q and its df? | §4.2.7 |
| `statistic-to-p` | Does the reported p follow from a t, χ² or r and its df, without the data? | §4.3 |
| `grim` | Can a mean of integer-scored data take the reported value? | §4.4.1 |
| `grim-percentage` | Can a whole count out of n give the reported percentage, or which n can? | §4.4.2 |
| `grimmer` | Can a mean and SD of integer-scored data take the reported values? | §4.6 |
| `debit` | Can a binary (0/1) variable have the reported mean and SD? | §6.1 |
| `scatter-count` | Does a scatter plot of one sample show no more distinct markers than the reported n? | §7.1 |
| `scatter-stats` | Can n points under the marks read from a scatter plot have the reported medians, quartiles and means (and, as a note, r)? | §7.1 |
| `roc-curve` | Can corners read from an ROC figure be the empirical ROC curve on n_pos and n_neg, with the reported operating point and AUC? | DTA addition |
| `multiple-testing` | Is every adjusted p at least its raw p, and does a Benjamini–Hochberg recomputation give the adjusted ones? | DTA addition |

§ is the section of Heathers (2025) the check implements (see
[Credits](#credits)). [`docs/check-catalogue.md`](docs/check-catalogue.md)
gives each check's status and what it does and does not test;
[`docs/adr/`](docs/adr/) records the decisions and
[`GLOSSARY.md`](GLOSSARY.md) the terms.

## Command line

`dtacheck list` shows every check with its one-line question, its status
and its source:

```
two-by-two        [thesis core]  Is there a whole-number 2x2 table that reproduces every reported metric?
                  source: catalogue #1; Heathers (2025) §4.4.3, Reconstructing contingency tables
sens-spec-ci      [EXPERIMENTAL]  Does the CI method the paper names, from a fitting 2x2 table, give the reported 95% CI for sensitivity or specificity?
...
```

### One check, inputs as flags

Each check is a subcommand. Its inputs are flags named as in the tables
of the paper, written as printed:

```bash
dtacheck two-by-two --n-pos 50 --n-neg 40 --sensitivity 87% --specificity 91%
```

<!-- output of: dtacheck two-by-two --n-pos 50 --n-neg 40 --sensitivity 87% --specificity 91% -->
```
command line: two-by-two [thesis core]: INFEASIBLE
  entered: n_pos=50, n_neg=40, sensitivity=87%, specificity=91%
  tested: sensitivity, specificity
  No whole-number 2x2 table reproduces every reported value, under conventional rounding, truncation or rounding twice.
  n_witnesses: 0

An INFEASIBLE (tier 1) result means no reading of the numbers fits. It is a reason to verify, not evidence of misconduct.
Common innocent explanations: a typo, a wrong denominator (e.g. a subgroup or the number analysed rather than enrolled), a mislabelled metric (e.g. PPV printed as sensitivity), or values taken from different analyses.
```

`dtacheck <check> --help` names the check's required and optional inputs,
what each declaration means, and the book section. `--label` sets the
label shown with the result. One example for every check:

```bash
dtacheck two-by-two --n-pos 50 --n-neg 40 --sensitivity 86% --specificity 90%
dtacheck two-by-two --tp 43 --fp 4 --fn 7 --tn 36 --sensitivity 86% --specificity 90%
dtacheck two-by-two --n-pos 100 --n-neg 100 --sensitivity 90% --specificity 80% \
    --ppv 33.3% --ppv-npv-prevalence 10%
dtacheck two-by-two --n-pos 50 --n-neg 40 --sensitivity 89% --specificity 90% \
    --sensitivity-averaging averaged
dtacheck sens-spec-ci --metric sensitivity --lower 68.9% --upper 91.1% \
    --n-pos 50 --n-neg 40 --sensitivity 80% \
    --method wald --level-95 --one-result-per-patient
dtacheck auc-grain --auc .873 --n-pos 10 --n-neg 10 --empirical-auc
dtacheck cutoff-table --n-pos 40 --n-neg 60 --cutoff ">= 5" 90.0% 50.0% \
    --cutoff ">= 6" 85.0% 66.7% --cutoff ">= 7" 87.5% 80.0%
dtacheck percentage-sum --percentages 40% 40% 25% --mutually-exclusive
dtacheck summary-order --lower-bound 30 --minimum 23.0 --median 34.0 --maximum 45.0
dtacheck participant-flow --counts enrolled=120 excluded=12 analysed=100 \
    --relations "enrolled = excluded + analysed"
dtacheck sd-range --sd 6.5 --minimum 10 --maximum 20 --n 20
dtacheck sd-range --sd 5.130 --mean 11.0 --minimum 10 --maximum 20 --n 20
dtacheck sd-or-se --mean 14.0 --spread 6.6 --labelled se --n 42 \
    --lower-bound 0 --upper-bound 72 --bounds stated
dtacheck f-to-p --f 6.193 --df1 1 --df2 23 --p "= .021" --ordinary-p
dtacheck independent-t --mean1 2060.10 --sd1 411.40 --n1 30 \
    --mean2 2115.03 --sd2 457.96 --n2 30 \
    --t 0.49 --df 58 --p "= .311" --ordinary-p
dtacheck paired-t --mean1 2060.10 --sd1 411.40 --mean2 2089.85 --sd2 724.97 \
    --n 30 --p "= .604" --test paired-t --ordinary-p
dtacheck one-way-anova --group 1.52 2.5 20 --group 1.86 2.1 21 \
    --group 1.33 0.94 19 --f 0.3716 --df1 2 --df2 57 --p "= .6913" --ordinary-p
dtacheck chi-squared --row 9 57 --row 117 325 --p "= .02" --test chi-squared
dtacheck regression --coefficient 0.52 --se 0.21 --statistic 2.48 \
    --p "= .015" --df 96 --statistic-name t --ordinary-p
dtacheck odds-ratio-ci --estimate 2.10 --lower 1.14 --upper 3.86 --wald
dtacheck z-or-q --z 2.10 --p "= .036" --ordinary-p
dtacheck z-or-q --z 2.10 --p "= .018" --ordinary-p --sidedness greater
dtacheck z-or-q --q 6.00 --df 2 --p "= .050" --ordinary-p
dtacheck statistic-to-p --t 2.20 --df 28 --p "= .036" --ordinary-p
dtacheck statistic-to-p --t 2.20 --df 28 --p "= .108"    # not declared: a note only
dtacheck statistic-to-p --chi2 7.81 --df 2 --p "= .020" --ordinary-p
dtacheck statistic-to-p --r .31 --df 48 --p "= .03" --ordinary-p
dtacheck grim --mean 3.51 --n 30 --integer-data
dtacheck grimmer --mean .90 --sd 1.48 --n 30 --integer-data
dtacheck grim-percentage --percentage 49.1% --n 160 --binary-data
dtacheck grim-percentage --percentage 49.1% --max-n 161 --binary-data
dtacheck grim-percentage --percentage 29.0% --count 45 --max-n 150 --denominators 155 300 --binary-data
dtacheck debit --mean 0.01 --sd 0.75 --n 2988 --binary-data
dtacheck scatter-count --markers 26 --n 25 --one-sample
dtacheck scatter-stats --marker 1 10 --marker 2 20 --marker 3 30 --overlap 4 40 0 0 \
    --tolerance-x 0.1 --tolerance-y 0.4 --n 5 --x-median 3.5 --r .9 --one-sample
dtacheck roc-curve --corner 0.004 0.493 --corner 0.207 0.508 --corner 0.196 0.744 \
    --corner 0.603 0.757 --corner 0.592 0.991 --tolerance 0.02 --n-pos 4 --n-neg 5 \
    --sensitivity 75% --specificity 80% --auc .80 --empirical-curve
dtacheck multiple-testing --raw "= .010" "= .020" "= .030" "= .040" \
    --adjusted "= .040" "= .040" "= .040" "= .040" --benjamini-hochberg
```

### A whole paper from a file

To audit a paper, write everything you enter into one file and run it,
which also keeps a record of what you entered:

```bash
dtacheck run paper.toml          # many labelled entries for one paper
dtacheck run --json paper.toml   # the same as JSON
```

A `paper.toml` holds one `[[check]]` table per entry. Write reported
values as strings, so the printed precision is kept:

```toml
paper = "Invented example study"

[[check]]
label = "Table 2, row 3"
kind = "two-by-two"
n_pos = 50
n_neg = 40
sensitivity = "87%"
specificity = "91.0%"

[[check]]
label = "Table 1, ethnicity"
kind = "percentage-sum"
mutually_exclusive = true
percentages = ["33.3%", "33.3%", "33.3%"]
```

Each entry has a `kind` (a check name from `dtacheck list`), an optional
`label` that points back to the paper, an optional `percent = true`, and
the check's inputs, named as in `--help` with underscores (`n_pos` for
`--n-pos`). Counts are whole numbers; a declaration is `true`. If any
entry has an input error, all of them are reported and none is run.
Run settings, such as `stalt_k` and `alpha` (see [how each check reads its
inputs](#how-each-check-reads-its-inputs)), go at the top of the file,
above the first `[[check]]`, and apply to every entry whose check takes
them; the same option on the command line (`dtacheck run --stalt-k 8
paper.toml`) overrides the file.

`dtacheck run` prints every result, then a summary: the number of results
per tier (`NOT_CHECKABLE` included) and per note code, with the labels of
the entries that carry each note, so a `FEASIBLE` result with a note is
not lost among the rest. For the file above:

<!-- output of: dtacheck run paper.toml -->
```
Paper: Invented example study

Table 2, row 3: two-by-two [thesis core]: INFEASIBLE
  entered: n_pos=50, n_neg=40, sensitivity=87%, specificity=91.0%
  tested: sensitivity, specificity
  No whole-number 2x2 table reproduces every reported value, under conventional rounding, truncation or rounding twice.
  n_witnesses: 0

Table 1, ethnicity: percentage-sum [EXPERIMENTAL check]: FEASIBLE
  entered: mutually_exclusive=True, percentages=[33.3%, 33.3%, 33.3%]
  tested: percentages
  Under conventional rounding the true sum is between 99.75% and 100.05%, which includes 100%.
  sum_low: 99.75%
  sum_high: 100.05%
  target: 100%

Summary of 2 results:
  INFEASIBLE: 1
  UNUSUAL_ROUNDING: 0
  FEASIBLE: 1
  NOT_CHECKABLE: 0
  notes: none

An INFEASIBLE (tier 1) result means no reading of the numbers fits. It is a reason to verify, not evidence of misconduct.
Common innocent explanations: a typo, a wrong denominator (e.g. a subgroup or the number analysed rather than enrolled), a mislabelled metric (e.g. PPV printed as sensitivity), or values taken from different analyses.
```

### JSON output

`--json`, on `run` or on any single check, prints the same results as
JSON for your own scripts. Shortened, for the file above:

```json
{
  "schema_version": 2,
  "paper": "Invented example study",
  "results": [
    {
      "label": "Table 2, row 3",
      "check": "two-by-two",
      "inputs": {"n_pos": 50, "n_neg": 40, "sensitivity": "87%", "specificity": "91.0%"},
      "values_read_as_percent": false,
      "tier": "infeasible",
      "inputs_tested": ["sensitivity", "specificity"],
      "experimental": false,
      "explanation": "No whole-number 2x2 table reproduces every reported value, ...",
      "notes": [],
      "evidence": {"given_cells": {}, "witnesses": [], "n_witnesses": 0}
    },
    ...
  ],
  "summary": {
    "results": 2,
    "tiers": {"infeasible": 1, "unusual_rounding": 0, "feasible": 1, "not_checkable": 0},
    "notes": {}
  },
  "framing": "An INFEASIBLE (tier 1) result means no reading of the numbers fits. ..."
}
```

- `schema_version` is the version of this shape. It goes up when a field
  is renamed, removed or changes meaning; a new field can appear without
  it. Version 2 renamed the fields for values that fit only if truncated or
  rounded twice to `*_if_unusual`, and changed the text of such a `fit`.
- Each result has the same fields, whatever the check: `inputs` as you
  entered them, `tier`, `inputs_tested`, `experimental`, `explanation`
  and `notes` (each a `code` and a `text`). `evidence` holds the
  check's own fields (witness tables, the variants tried and which
  matched, recomputed ranges, feasible n, ...), in full where the text
  output shortens long lists.
- `summary` (from `run` only) counts results per tier and per note code.
- `framing` is there when any result is `INFEASIBLE`.

### Exit codes

| Code | Meaning |
|---|---|
| 0 | It ran, and no result is `INFEASIBLE`. |
| 1 | At least one result is `INFEASIBLE`. |
| 2 | Input or usage error (the message says what to fix). |

## Python

The command line is a thin layer over the library. Every check is one
function, `check_<name>` in `dtacheck.checks.<module>`, and all of them
are called the same way: keyword arguments only, printed values as
`Reported` (a p-value as `ReportedP`), counts as integers, declarations
as booleans. The names are the command line's inputs (`n_pos` for
`--n-pos`). Checks are pure functions: no files, no network.

```python
from dtacheck.checks.contingency import check_two_by_two
from dtacheck.checks.f_to_p import check_f_to_p
from dtacheck.reported import Reported, ReportedP
from dtacheck.result import Tier

# Printed values as text, so their decimals count.
r = check_two_by_two(
    n_pos=50, n_neg=40,
    sensitivity=Reported("87%"),   # or Reported("87", percent=True)
    specificity=Reported("91%"),
)
assert r.tier is Tier.INFEASIBLE
print(r.explanation)

# A p as printed is read as the claim it makes: "= .021", "< .001", "n.s.".
r = check_f_to_p(f=Reported("6.193"), df1=1, df2=23, p=ReportedP("= .021"), ordinary_p=True)
print(r.tier)                      # Tier.FEASIBLE
print(r.experimental)              # True: outside the thesis core
print(r.evidence()["recomputed"])  # 0.02049 to 0.02051
```

Each check returns its own result type. They all share `tier`,
`inputs_tested`, `experimental`, `explanation` and `notes`, so results
can be tabulated across checks; `evidence()` returns the check's own
fields by name. Incomplete or contradictory input raises
`dtacheck.errors.InputError` (a `ValueError`) with a message written for
the person who typed it. The modules are in [`src/dtacheck/checks/`](src/dtacheck/checks/),
one per check (`percentage-sum` and `summary-order` share
`simple_errors`; `two-by-two` is `contingency`).

## How each check reads its inputs

A 2×2 table the paper prints is entered as its cells, `tp`, `fp`, `fn`
and `tn` (`--tp` etc.), whole numbers, in `two-by-two` and
`sens-spec-ci`. Any of them may be given; only tables with exactly those
cells are then tried, so with all four the metrics are checked against
that one table. TP + FN gives n_pos and FP + TN gives n_neg when those
are not entered. Cells that disagree with the entered group sizes (TP +
FN is not n_pos, a cell larger than its group, the four not summing to
n_total) are INFEASIBLE, with the sum in the explanation: that is an
inconsistency in the paper, not an input error. The result lists the
cells given (`given_cells`) beside the tables that fit.

A PPV or NPV need not come from the study's own table: case-control studies
often compute it by Bayes' rule at another prevalence. So `two-by-two` tests it as
strictly as you can say where it comes from
([ADR 0018](docs/adr/0018-ppv-and-npv-by-their-declared-source.md)):

- `ppv_npv_from_sample`: both were counted in this sample. They must fit its
  table.
- `ppv_npv_prevalence = "10%"`: the prevalence the paper states for them. They
  must follow by Bayes' rule.
- Neither: a PPV and NPV must at least share one prevalence. One of them alone
  cannot fail and is not tested.

If an undeclared value does not fit the study's own table, a note says why it may
still be right: `fits-other-prevalence` (with the prevalence it implies),
`fits-from-rounded-inputs` or `fits-if-swapped` (PPV and NPV exchanged?). Look the
source up and declare it. An accuracy that fits only as (sensitivity +
specificity) / 2 is accepted, with the note `fits-balanced-accuracy`.
`sens-spec-ci` and `cutoff-table` use PPV and NPV only with
`ppv_npv_from_sample`, and an accuracy only if it cannot be a balanced one.

A sensitivity from several readers or cross-validation folds is one count only
if the counts were pooled. Say so with `sensitivity_averaging` (and
`specificity_averaging`): `pooled` is tested as usual; `averaged` and `unclear`
are not, nor are the accuracy, PPV, NPV and cells that rest on the value. They carry
the notes `averaged-not-tested` and `pooled-or-averaged-unclear`.

A 95% CI for sensitivity or specificity (`sens-spec-ci`) is entered with
`metric`, its limits `lower` and `upper`, and the 2×2 inputs, which must
include that metric. It is tested only if you declare three things
([ADR 0016](docs/adr/0016-flag-an-interval-only-by-its-named-method.md)):

- `method`: the method the paper names. `wald`, `wilson`,
  `clopper-pearson`, `exact` (a paper that says only "exact"), `jeffreys`,
  `mid-p`, `likelihood-ratio`, `agresti-coull` and `logit` are computed,
  each in every form that common software prints; `other` is any method not
  computed (bootstrap, Bayesian, GEE, …).
- `level_95`: it is a 95% CI. Other levels are not checked.
- `one_result_per_patient`: the data are one result per patient. Several
  lesions or eyes per patient need a clustered interval, usually wider.

From every 2×2 table that fits the reported metrics, the CI is recomputed by
the named method, and flagged only if no table and no form of it give both
printed limits; the flag names the declarations it rests on. With any of the
three missing, or `other`, the CI is NOT_CHECKABLE, never a pass or a flag,
and a note says whether a computed method gives it (`fits-computed-method`,
naming which) or none does (`fits-no-computed-method`): a reason to look up
what the paper used, not an error. The pipeline derives the three from the
paper's words, with 95% and one result per patient as the default
([ADR 0020](docs/adr/0020-declarations-for-dta-values-by-rule.md)). When only n_total is given and the CI fits counts
out of more than one group size, the result keeps its tier and carries the
note `fits-several-n`, naming those sizes. If far too many group sizes are
possible (n_total above about 3,600 for a metric in whole percent, with no
prevalence), nothing is tried: NOT_CHECKABLE with the note `search-too-large`. If no table fits the metrics at all, the CI is NOT_CHECKABLE and the
flag belongs to `two-by-two`.

An AUC (`auc-grain`) is entered as printed, with n_pos and n_neg, or
n_total and the prevalence (then every split the prevalence allows is
tried, and the AUC is flagged only if none fits). The area under the
empirical (trapezoidal) ROC curve is the Mann–Whitney U over
n_pos × n_neg, ties counting ½ (Bamber 1975, *J. Math. Psychol.*
12:387–415; Hanley and McNeil 1982, *Radiology* 143:29–36), so it steps
by 1/(2 n_pos n_neg), or 1/(n_pos n_neg) when you declare that no
positive and negative participant can share a test value (`--no-ties`).
Testing the AUC as GRIM tests a mean is our own reading, as far as we know
unpublished. Only the apparent, empirical AUC on exactly these
participants is on that grid, so the check runs only when you declare it
is one (`--empirical-auc`, or `empirical_auc = true` in a file). Off the
grid: binormal or smoothed AUCs, partial AUCs, optimism-corrected
(bootstrap) AUCs, cross-validated or averaged AUCs, AUCs on imputed or
weighted data, and an AUC computed on fewer patients than reported
(missing test results). The power goes fast: at three decimals an AUC can
fail only when n_pos × n_neg is below 500 (1,000 without ties); above
that the result is NOT_CHECKABLE.
A table of accuracy at several cutoffs of one test, on the same patients
(`cutoff-table`), is entered row by row, **loosest cutoff first**:
`--cutoff ">= 5" 90.0% 50.0%` per row, or in a file
`rows = [{ cutoff = ">= 5", sensitivity = "90.0%", specificity = "50.0%" }, ...]`
(a row may also give `ppv`, `npv` or `accuracy`, and the cells `tp`, `fp`,
`fn`, `tn` the paper prints at that cutoff, any subset, in a file only),
with n_pos and n_neg, or
n_total and the prevalence, the same for every row. A stricter cutoff can
only move patients from test-positive to test-negative, so TP can only
fall or stay and TN only rise or stay. Each row's tables are those
`two-by-two` allows, and the table is flagged only if no choice of one
table per row is in that order; the evidence names the first two rows that
cannot be ordered. The cutoffs are labels only: the check never reads them
or guesses the direction of positivity. When the rows fit in the reversed
order, the flag carries the note `fits-reversed-order`: they may have been
entered strictest first. A row whose own values fit no table is named, and
the result is INFEASIBLE; when its printed cells disagree with n_pos or
n_neg, the explanation gives the sum. The cells never give the group
sizes here: enter those once for the table.
An SD's bound (`sd-range`) is the exact largest sample SD of n values
between the min and max; given the mean too, the largest with that mean,
which is tighter the nearer the mean is to an end.
A spread printed with a mean (`sd-or-se`) is entered with its label as
printed, `labelled = "sd"` or `"se"` (an SE implies SD = SE × √n), n, and
the bounds the data lie in, with where they come from: `bounds =
"observed"` (a reported min and max, read as rounded), `"stated"` (a
range the paper states, such as a scale's 0 to 72, read exactly) or
`"declared"` (your judgement of a range no real sample leaves, such as
age 0 to 120; shown in the output). The SD is flagged if it is larger
than any n values within the bounds with that mean can have, or, with
observed bounds only, smaller than any can have with both the min and max
present. Without both bounds nothing is tested; with stated or declared bounds
the too-small side is not tested, and the explanation says so. The
evidence says whether the other label fits: "impossible as an SE, fits as
an SD" is usually an honest mislabel (Heathers 2025 §4.1.4), and still a
flag in the numbers as printed; such a result carries the note
`other-label-fits`.
A p-value is entered as printed and read as the claim it makes:
`"= .032"`, `"< .001"`, `"> .05"`, `"= .000"` (below .0005) or `"n.s."`
(p ≥ alpha: .05 unless you set `--alpha`; for another stated threshold,
enter that claim, e.g. `"> .10"`).
After `≤` or `≥` the number is read as rounded (`"≤ .001"` allows up to
.0015); after `<` or `>` it is read exactly.
A rounded statistic stands for its whole rounding interval, so it is
flagged only if no value in that interval gives the reported p.
A p from a test that can be one- or two-sided (Z, t, a 2×2 χ², a
regression statistic) is read as the paper states: enter `--sidedness`
(`sidedness = "..."` in a file) as `two-sided`, `one-sided` (direction not
stated, or the paper prints |t| or |Z|), or `greater` / `less` (one-sided
in that direction, so p may be above .5). The direction is that of the
statistic as each check defines it (mean1 − mean2; the sign of Z, or of
B, or OR > 1). Entered against the paper's ordering, a correct paper is
flagged; when the other direction fits, the flag carries the note
`fits-opposite-direction`, so check the group order before reading it as
an error. Left out (the paper states nothing), two-sided is tried, and so is
one-sided in the direction of the data (p at most .5), as the book reads
a p; if only the one-sided reading fits (or fits rounded where the
two-sided one needs truncation or rounding twice), the result keeps its tier and
carries a **note**, `one-sided-not-stated`: a reporting issue to check in
the paper's methods, not a flag. A one-sided test against the data (p
above .5) is tried only when you state one-sided. A note is carried
whatever the tier, a flag included (docs/adr/0013); but this note and the two
below need a p that is tested, so a p that is not declared the ordinary one, or
whose test is not named in `chi-squared`, has none of them. Notes are
shown under the explanation and in JSON as `notes`, a list of `code` and
`text`. A χ² has no sign, so it takes only `two-sided` or `one-sided`;
an F has one tail and takes none.
`statistic-to-p`, `z-or-q`, `f-to-p` and `regression` compare a p with the statistic printed
beside it. A correct paper may print an exact, corrected or adjusted p there, so
p can be flagged only if you declare it the statistic's **ordinary p**
(`--ordinary-p`): the one read from the statistic's own distribution
([ADR 0021](docs/adr/0021-a-p-beside-its-statistic-needs-a-declaration.md)).
Without the declaration p is not tested, and one note says what p
fits: `fits-ordinary-p`; `fits-non-default-p`, only another method, which it
names (Bonferroni for 2 to 20 tests; for an F also Greenhouse-Geisser); or
`fits-no-computed-test`, none of them. The last is worth looking up, but no
error by itself: an exact p, for one, cannot be recomputed from a statistic.
A p printed as a threshold (`"< .05"`, `"<= .001"`, or `"= .000"`, read
as below .0005) may hide a far smaller p (STALT, "Smaller Than A Lowest
Threshold", Heathers 2025 §4.7.1). Every check that recomputes a p
(`independent-t`, `paired-t`, `one-way-anova`, `chi-squared`, `f-to-p`,
`z-or-q`, `regression`, `statistic-to-p`) then shows how far below the
threshold the recomputed p lies (`threshold_gap`), and adds the note
`p-far-below-threshold` when every reading that fits the reported p lies
wholly below threshold × 10^-k, with k = 6 unless you set `--stalt-k`
(`stalt_k` at the top of a file). The cut-off is this tool's convention,
not the book's, which leaves the call to "a good deal of subjective
judgment", and, as far as we could check, not the STALT preprint's. A
tiny p is often honest, in a large study with a real effect: the note
says the threshold hides a far smaller p, not that the p is suspect, and
it never changes the tier. With no reading that fits the reported p there
is no recomputed p to compare, so no note.
When no reading fits and the misfit crosses alpha, the result carries the
note `decision-error` (statcheck's "decision error", or gross
inconsistency): the reported p claims one side of alpha (`"< .05"`,
`"= .03"`, `"n.s."`) and **every** reading tried, two- and one-sided, over
the statistic's whole rounding interval, recomputes p on the other side,
so the paper's conclusion about significance may change, not only a
digit. A claim that straddles alpha (`"< .10"` at .05) makes none; a p
exactly at alpha counts as significant, as statcheck counts it. Alpha is
.05 unless you set `--alpha` (`alpha` at the top of a file), which also
sets what `"n.s."` means. Like every note, it never changes the tier. It is
stricter than statcheck's, which reads one value and, by default, one
tail: on statcheck's own output for 2,404 generated t, F, χ², r, Z and Q
results, every result with the note is a statcheck decision error, and
every statcheck decision error without it has a reading that fits or keeps
the conclusion, or touches alpha (`tests/test_decision_error_statcheck.py`).
`independent-t`, `paired-t` and `one-way-anova` recompute a t or F from the
groups' means, SDs and sizes. A correct t or F beside those may come from another
model, such as an ANCOVA or a post hoc test, which has other degrees of freedom. So
enter the printed df (`--df`, or `--df1` and `--df2`): the t or F is tested only
if it is n1 + n2 − 2, n − 1 (paired) or N − k (ANOVA). Welch's and
Brown-Forsythe's df also count, if printed with decimals ("57.4") or if you enter
the test the paper names (`--test welch`). With another df nothing is tested. The p
is tested only if you declare it the ordinary one (`--ordinary-p`) and its test is known: by
that df or, for a p printed without a t or F, by name (`--test`). If not, it has one of the
three notes above. So without a df neither the t or F nor the p beside it is tested. Do not enter a t or F
of log-transformed values
([ADR 0022](docs/adr/0022-test-a-t-or-f-only-by-its-printed-df.md)).
An independent-samples t-test is tried as Student and Welch, two-sided
and one-sided. t and p are matched separately, since a paper may print Student's t
beside Welch's p, and one is flagged only if no variant reproduces it; the output lists
every variant with its recomputed range.
A paired t-test is checked through the correlation between the two
measurements that its t or p implies: flagged only if every reading
(two- or one-sided) needs a correlation outside [-1, 1].
A one-way ANOVA is tried as the classic (pooled-variance), as Welch's and as
Brown-Forsythe's (F*), and an F or p is flagged only if none reproduces it. Above
12 groups the largest F is bounded, not found exactly, so the result
carries the note `bound-not-exact`: an F that is too large may pass (a
flag still holds). In a
file, give the groups as a list:
`groups = [{ mean = "1.52", sd = "2.5", n = 20 }, ...]`.
A χ² test on a table of counts is tried as every test that common software
prints under that name: Pearson's, the likelihood ratio (G²) and N−1
(MedCalc's; also Mantel–Haenszel); for a 2×2 table also Yates-corrected,
corrected Mantel–Haenszel, the unpooled z² of two proportions, and Fisher's
exact test and its mid-p, each two- and one-sided; for a larger table also
the trend and linear-by-linear χ² with scores 1 to k (unless you enter
`chi-squared`, below), and Fisher's test. It
is flagged only if none reproduces the reported χ² or p.
A printed χ² says itself that it is a chi-squared test. A p may come from
another test, such as an adjusted model, or be corrected for several tests, so it
is tested only if you enter the test the paper names
([ADR 0017](docs/adr/0017-test-a-p-alone-only-by-its-named-test.md), ADR 0021):
`test` is `chi-squared` (an ordinary one, whichever version; Fisher's p is
accepted too), `fisher`, or `other` (trend, McNemar, stratified,
survey-weighted, a simulated p, …: not checked, and neither is its χ²).
Left out, a p alone is NOT_CHECKABLE with the note `test-not-named`, and also
`fits-no-computed-test` when no test computed gives it: worth looking up, not
an error. A p beside a χ² then has one of the three notes above, and the χ² alone
is tested. The pipeline takes the name from the paper's words (ADR 0020). On a table larger than 2×2, a χ² that no test gives but a
trend test with other scores could is NOT_CHECKABLE with the note
`may-be-trend`, unless you enter `chi-squared`.
The χ² and the p are matched separately, since software prints every test in
one table and a paper may copy from two rows. For a larger table Fisher's
test (which has no sides there) is exact, as R's `fisher.test`: every table
with the observed margins is enumerated, up to 3,000,000 tables (about a
second). Above that it is not tried, so a p that no other test
reproduces is set aside, never flagged, and the result carries the note
`p-set-aside`. In a
file, give the table as a list of rows:
`table = [[9, 57], [117, 325]]`.
A regression row is compared as statistic = coefficient / SE and p from
the statistic (z and t, one- and two-sided; t uses the residual df if
given, and otherwise any df, so p may lie anywhere from the z tail to the
t(1) tail). The statistic is read as t or z and, unless printed
negative, as its square (SPSS's "Wald" column, an F with 1 df). A
statistic printed negative must have the sign of B (or of ln OR); one
printed without a sign may be |t|, so its sign is not compared. Any of
coefficient, SE, statistic and p may be left out, as long as something
is left to compare: the statistic and p, or the coefficient and SE with
either. The coefficient is read as B and as an odds ratio (with the SE
of ln OR, or Stata's delta-method SE of the OR), so a table that mixes
the two is never flagged for it.
Some programs print a likelihood-ratio χ² in the statistic column, which the row
cannot give. So the statistic is tested against coefficient / SE only if you
enter what the paper calls it, `--statistic-name` `t`, `z` or `wald`; leave it out
for "statistic", "χ²" or anything else. Then a note says whether it
fits: `fits-b-over-se`, or `fits-no-computed-test`, which is worth looking up but no error
by itself. p needs `--ordinary-p`, as above
([ADR 0023](docs/adr/0023-a-regression-row-is-a-flag-only-as-declared.md)).
A CI is checked for symmetry around its
estimate: on the log scale for an odds ratio (OR = √(lower × upper)), on
the printed scale for B. Only a Wald CI is symmetric, so the CI check
runs only when you declare it Wald (`--wald`, or `wald = true` in a
file); a profile-likelihood CI (R's `confint` on a glm) or an exact CI is
not.
A Z statistic (e.g. a DeLong AUC comparison) is tried two- and one-sided,
its sign used only for a stated direction (a Z printed without a minus
sign may be |Z| and leaves the direction open); a Q statistic (e.g.
Cochran's Q) is read as χ² with the given df.
GRIM runs only when you declare the data integer-valued (`--integer-data`,
or `integer_data = true` in a file): never on age, BMI or lab values. Give
`items` when each participant's score averages several integer items (the
default, 1, is a single item or a sum score). When n × items is large
enough that every printed mean is possible, the result is NOT_CHECKABLE,
not a pass.
GRIMMER takes the mean and SD of integer data, with
the same declaration and `items`. The mean must pass GRIM, and some whole
sum of squares must give the SD: one with the parity of the sum, at
least as large as n whole numbers with that sum can have, and, for n ≤ 4,
one they actually reach. Every sum the mean allows is tried. The SD may
have the denominator n − 1 or n, and only an SD impossible with both is
flagged; one that fits only with n (the default of Excel's STDEV.P and
NumPy) gets the note `fits-population-sd`. When neither
the mean nor the SD could have failed, the result is NOT_CHECKABLE; when
only the SD could not, the output says only the mean was tested.
GRIM on percentages reads a share of n participants as a whole count out
of n (`"49.1%"`, or the proportion `".491"`). Give n, or, when n is not
reported, `max_n` (at most 100,000): the result then lists every n up to
it that some count fits, and apart, those that fit only if the share was
truncated or rounded twice. Once n (or `max_n`) reaches 1/unit of the printed precision
(100 for `"49%"`, 1,000 for `"49.1%"`), every value is possible and the
result is NOT_CHECKABLE; the n are still listed. Like GRIM, it runs only
when you declare the data binary (`--binary-data`, or `binary_data = true`
in a file): the percentage is a count out of n, never a mean percentage,
a percent change, or a weighted or imputed share.
When the paper prints the count too ("45 (30.0%)"), give it as `count`:
only the denominator is then open. Say which ones you accept: `n` accepts
n alone; `max_n` accepts every whole number from the count up to it (some
participants may be missing, so enter the group's size); `denominators`
(`[155, 300]` in a file) adds others, such as the row total of a row
percentage or the whole sample. It is flagged only if the count over none
of them gives the printed percentage.
DEBIT takes the mean (a proportion, `"0.41"`) and SD of a variable coded
0/1, with n. Some whole count of ones must give the mean, and its SD must
round to the printed one with the denominator n − 1 or n (papers rarely
say which; the output lists the ones that fit). It runs only when you
declare the data binary (`--binary-data`, or `binary_data = true` in a
file): each participant counted once, never a weighted or imputed mean.
A scatter plot's marker count (`scatter-count`) takes the number of
distinct markers in the plot and the reported n. Overplotting and
identical values only ever hide markers, so more markers than n is
flagged and fewer never is. Count only markers that are clearly separate:
a large blob is one marker, not an estimate of several, and legend symbols
are not data. The count is yours (a figure reader may supply it later),
and the check runs only when you declare that the plot shows one sample,
one marker per participant (`--one-sample`, or `one_sample = true` in a
file): no pooled groups, repeated time points or plotted group means.
Statistics read off a scatter plot (`scatter-stats`) take the marks you
read: each distinct marker (`--marker X Y`) and each overlap blob
(`--overlap X Y HX HY`: its centre and how far its ink reaches from the
centre on each axis, half its width and height; required), in data units
(in a file `markers = [["1", "10"], ...]` and `overlaps = [["4", "40",
"1.5", "2"], ...]`), a tolerance per axis (`tolerance_x`, `tolerance_y`:
how far a read position may lie from the true one, in data units; shown
in the output), and the reported n. Each mark holds at least one point; the
n − marks points not seen are hidden under some mark, which one unknown.
A point at a marker lies within the tolerance of it; a point in a blob, or
hidden at it, within the blob's half-extent plus the tolerance (a blob of
several markers spreads further than one marker). A reported median, Q1, Q3 or mean of
either axis (`x_median`, `y_q3`, ...: you say which axis each belongs to)
is flagged only when no placement of the hidden points, with every point
anywhere within the tolerance, gives it under any of R's quantile types
1–9. A reported `r` (Pearson or Spearman) is only ever a note
(`r-within-placements`, `r-outside-placements`): the range of r over
placements of the hidden points at mark centres, which the hidden points
alone can make wide. More marks than n is `scatter-count`'s flag; this
check then tests nothing. It runs only when you declare that the plot
shows one sample, the one the statistics describe (`--one-sample`).
Regression slopes and SDs are not taken. A flag rests on the tolerance:
declare one no smaller than the figure's real error.
An ROC curve read from a figure (`roc-curve`) is entered as its corners,
every corner in order from (0, 0) to (1, 1), each `--corner X Y` in data
units (x = 1 − specificity, y = sensitivity, as proportions; in a file
`corners = [["0.004", "0.493"], ...]`), with a `tolerance` you declare: how
far, in data units on either axis, a read corner may lie from the true one
(shown in the output; the figure reader of `docs/spikes/figure-reader.md`
states half the line width plus half a pixel), and n_pos and n_neg. An
empirical curve moves in steps of 1/n_pos and 1/n_neg, so each corner is a
2×2 table. An axis whose step is wider than twice the tolerance snaps: each
corner is then one count; otherwise it is the range of counts within the
tolerance, and only what every curve through those ranges fails is
flagged (the note `not-snapped`). The check flags a corner on no grid
point, corners that fall along the curve (the monotone test of
`cutoff-table`), a reported operating point (`sensitivity` and
`specificity`) that is on no curve within the tolerance, and a printed
`auc` that the area under the curve cannot round to (exact by the
trapezoid rule when every corner snaps, else bounds). It runs only when you
declare one empirical (step) curve of one test on exactly these
participants, with every corner entered (`--empirical-curve`): never a
smoothed or binormal curve, or one of several curves in a figure. A flag
rests on the tolerance: declare one no smaller than the figure's real
error.
Multiple-testing consistency takes a family of raw p-values and the
adjusted values printed for them, in the same order, as printed
(`raw = ["= .010", "< .001"]` in a file). Every adjusted value must be
able to be at least its raw one, under any adjustment; a pair is flagged
only if every value the adjusted claim allows is below the raw one. A
Benjamini–Hochberg recomputation (R's `p.adjust(method = "BH")`) over the
raw values' rounding intervals is tested only when you declare the values
are BH over exactly these tests, the whole family
(`--benjamini-hochberg`, or `benjamini_hochberg = true` in a file):
Bonferroni, Holm and Storey q-values differ honestly, and a family shown
in part has other ranks. Each adjusted value is compared with the range BH
gives it, so a family that fits value by value is not flagged even if no
single set of raw values gives all of it at once.

A participant flow has many counts, so it is easiest in a file. Name the
counts, then declare which parts should add up to which total; relations
are never guessed. A failing relation is shown with its gap,
(sum of parts) − total:

```toml
[[check]]
label = "Figure 1"
kind = "participant-flow"
counts = { enrolled = 120, excluded = 12, analysed = 100, n_pos = 40, n_neg = 60 }
relations = [
  "enrolled = excluded + analysed",   # 112 - 120: gap -8
  "analysed = n_pos + n_neg",
]
```

## Goals

The checks are deterministic, following forensic metascience (Heathers
2025). The project has two goals:

1. **Public tool.** First release: **manual mode** (a person enters what
   a paper reports, and the checks return a tier). Long-term goal: a full
   **pipeline** that any paper can be run through.
2. **MSc Statistics thesis** (stat.de, Berlin). The thesis covers a core
   set of checks, validated end to end through the pipeline.

## Design

```
adapters/  -> raw paper (JATS XML now, PDF later) to a normalised document
extract/   -> LLM maps document to schema, with provenance for every value
schema/    -> the shared structured paper format (the only thing checks see)
pipeline/  -> mappers (paper record to check calls, in code), paper.toml export, runner, inventory
checks/    -> one module per catalogue check, pure functions, no I/O
corpus/    -> Europe PMC / PMC OA queries, download, caching
validation/-> hand labels, planted errors, inter-rater agreement (κ)
analysis/  -> prevalence (misclassification-corrected), detectability
```

Checks never see raw papers or call an LLM. A new input format is a new
adapter, and nothing downstream changes. In 0.1.0 only `checks/` was
built (with the shared reading of printed values, the registry and the
CLI beside it). The pipeline (spec *Pipeline v1*) has since added
`corpus/` and the JATS adapter, `adapters/jats.py`; the other folders
are still the plan.

The pipeline is being built (spec *Pipeline v1*). `corpus/` draws the
thesis corpus: `python -m dtacheck.corpus frame` queries Europe PMC
(ADR 0004) and saves the sampling frame with its query, date and hit
count; `sample` draws the seeded held-out, pilot and full samples,
disjoint, held-out first so it never moves; `download <set>` fetches each
paper's JATS XML, cached and resumable. Figure images are fetched only
with `--figures`, from PMC's open-data bucket, because nothing in the
pipeline reads an image yet; fetching them costs no model call. All of it is
written under `data/private/corpus/`, which is never committed (ADR 0010,
0011).
`adapters/jats.py` turns a JATS article into the normalised document
that extraction reads and provenance points into, the abstract and the
body: sections and paragraphs with ids and character offsets, table cells addressed by
(table, row, column) with their headers, spans and footnotes, and tables
printed only as images, figures and supplements listed but not read. Its tests use hand-written
JATS only (`tests/fixtures/jats/`).

`pipeline/` (issue #46) turns a verified paper record (`schema/`,
docs/paper-record.md) into check calls: the **mappers** decide in code
which printed values go into which check input (ADR 0002), one set of
calls per comparison, for `two-by-two` and `sens-spec-ci`, and per
set of comparisons that differ only in their cutoff, for `cutoff-table`
(both directions of the cutoff are tried, #49), and per
summary (a Table 1 row of descriptive statistics, #67), for
`summary-order`, `sd-range`, `sd-or-se`, `grim` and `grimmer`, and per hypothesis test (a reported t, F,
χ², Z, Q or r with its df, p and stated sidedness, #68), for
`independent-t`, `paired-t`, `one-way-anova`, `chi-squared`, `f-to-p`,
`z-or-q` and `statistic-to-p`, and per regression row (a coefficient with
its SE, statistic, df and p, #69), for `regression`, and per frequency
row (a count with its percentage, "45 (30.0)", which code reads from the
cells of a table whose groups and variables the extractor names, #49), for
`grim-percentage`. `grim-percentage`, `sd-or-se`, `grim` and `grimmer`
need a declaration, which a **rule** derives (`pipeline/rules.py`, `pipeline/summary_rules.py`,
ADR 0015): code tests the words quoted from the paper ("n (%)", "ranges
from 0 to 20", "10 items, each scored 0-3") and what is printed around the value; if the rule
does not hold, the check is not run and the row is counted as not
declared, with what stopped it. `summary-order` takes a stated age limit or
scale range the same way, and runs without one too. So do `sens-spec-ci`
(the CI's method, level and unit of analysis; `pipeline/interval_rules.py`),
`two-by-two` (where PPV and NPV come from, averages over readers or folds;
`pipeline/comparison_rules.py`) and `chi-squared` (the test the paper names;
`pipeline/named_test.py`), by ADR 0020, and `statistic-to-p`, `z-or-q` and `f-to-p`
(whether p is the ordinary one; `pipeline/ordinary_p.py`), by ADR 0021,
`independent-t`, `paired-t` and `one-way-anova` (the test and its p;
`pipeline/group_tests.py`), by ADR 0022, which do not run on a paper that speaks of
log-transformed values, and `regression` (what the statistic is called, and whether p is
the ordinary one; `pipeline/regression_rules.py`), by ADR 0023. The corpus summary counts
the papers that name a CI
method (`method_named`) and the test (`test_named`). Decimal commas
and middle dots are read by field kind (a comma in a count separates
thousands or is an input error). A field's occurrences agree if their
rounding intervals overlap ("86.0" in a "%" column and "86%" in the
text); then the most precise is used. When one field's occurrences
differ, every variant (one call per printed value) is run: the
result is kept only if all give the same tier, otherwise the comparison
"depends on occurrence" and gives no result, never a flag; when two or
more fields differ, no call is made ("occurrences differ"). A record can
be written as a `paper.toml` that `dtacheck run` accepts, labels pointing
back to the comparison, the variant, and the places each value was
printed.
`extract/` fills those records: `python -m dtacheck.extract PAPERS --model M`
writes one per paper under `data/private/pipeline/records/`. There are two
ways to connect an account, always your own:

- **An API key.** `--model anthropic:<model id>` with `ANTHROPIC_API_KEY`
  set, `--model gemini:<model id>` with `GEMINI_API_KEY` set, or
  `--model mistral:<model id>` with `MISTRAL_API_KEY` set. Each paper is
  billed, unless your account has a free tier.
- **Your Claude subscription.** Install
  [Claude Code](https://code.claude.com/docs/en/overview), start `claude`
  once and log in, then use `--model claude-code:<model id>` (e.g.
  `claude-code:claude-sonnet-5-6`). dtacheck starts your own `claude`
  command and never sees your login. If the usage limit stops a run, start
  the same command again later: papers already read come from the cache.

The subscription route is **outside what the thesis validates** (ADR 0008):
our instructions replace Claude Code's, but it adds a few lines of its own
and changes between versions.

`python -m dtacheck.pipeline RECORDS PAPERS` runs a directory of records
against their JATS documents and writes per-paper JSON results (the
`--json` schema, each result with its declaration source, ADR 0015) and
a corpus summary (papers with at least one flag, flagged items, and
counts per check: extracted, not mapped by reason,
variant groups, mapped, checked, per tier, per note, flags) under `data/private/pipeline/results/`,
with an experimental count of fields whose occurrences agree, disagree
or cannot be compared (#63; a pipeline diagnostic, never a flag), and a
count of the values the abstract prints otherwise than the body (#56; the
body's value is used, the abstract's only where the body prints none).
`python -m dtacheck.pipeline.inventory PAPERS --model M` takes each
paper's **inventory** (#47; GLOSSARY): what it contains, apart from
extraction, for the denominators. Tables printed only as images,
supplements and figures (ROC curve, scatter plot, flow diagram, other,
from their labels and captions; no image is read) come from the JATS
structure; where the check inputs (2×2 cells, sensitivity and
specificity, their CIs, group sizes, AUC, Table 1 summaries, test
statistics, regression rows, counts with percentages, results at several
cutoffs) and the statements the rule-declared checks need are printed comes from a separate LLM call
with its own prompt, each place checked like provenance, the form
(table, text, only an image, only a supplement, absent) decided in code.
Inventories go under `data/private/pipeline/inventory/`; given to the
runner with `--inventory`, they fill each check's `present` count (over the
papers with both an inventory and a record; the others are listed with the
reason), count what was extracted though the inventory missed it, and add
the inventory's counts to the corpus summary, among them the papers with
a ROC curve that print neither 2×2 cells nor a sensitivity or
specificity.

`validation/` measures the extraction against **hand labels** (#51). No paper is labelled by
hand any more (ADR 0024); the comparison is to be reused between extractions.
`python -m dtacheck.validation draw pilot` draws the 25 papers to label, once,
and which 4 of them in full; `pages pilot` writes one self-contained web page
per paper, made from the normalised document only, never from an extraction.
On it a person counts the items of each kind, the page names 4 of each at
random (all in a full paper), and the labels are exported as a paper record.
`compare pilot NAME=RECORDS ...` scores one or more models against them, per field, kind
and check: accuracy = correct / (correct + wrong), found = (correct + wrong) / all.
All of it stays under `data/private/labelling/`. How to label, with a practice
paper: [`docs/labelling-codebook.md`](docs/labelling-codebook.md).

## Credits

The checks implement the data techniques described by James Heathers in
*An Introduction to Forensic Metascience*, and follow its structure:
checks are built in the book's order, and each check names the section it
implements (see [`docs/check-catalogue.md`](docs/check-catalogue.md)).
Worked examples from the book are used as tests. If you use dtacheck,
please cite the book as well:

> Heathers, J. (2025) An Introduction to Forensic Metascience.
> www.forensicmetascience.com. Version 1.0, published 14th Feb 2025.
> https://doi.org/10.5281/zenodo.14871843

The book is licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). dtacheck is an
independent implementation and is not affiliated with or endorsed by the
author.

Some checks are DTA-specific additions that are not in the book:
confidence-interval recomputation for sensitivity/specificity, the AUC
grain, the cutoff table, and multiple-testing consistency.
