# dtacheck

Consistency checks for the numbers reported in diagnostic-accuracy papers.

Given what a paper reports (sample sizes, sensitivity, specificity, PPV, …),
dtacheck asks whether those numbers can all be true at once. Some can't: if
50 patients had the condition, sensitivity can be 86% or 88% but never 87%.

A flag means the reported numbers are arithmetically impossible. That's
a reason to look closer, not evidence of misconduct. Typos and wrong
denominators produce exactly the same signal.

Status: early. Implemented and tested: 2×2 table reconstruction, the
95% CI of sensitivity or specificity recomputed from its tables, two
simple numerical error checks (percentage sums; five-number-summary
order, within stated eligibility limits), participant-flow
reconciliation, an SD bounded by the reported range (and mean), an SD
or SE that the data's bounds rule out, the F-to-p
conversion (the first statistic-recomputation check), the
independent-samples t-test, the paired t-test with its implied
correlation, the one-way ANOVA from group summaries, the χ² tests on
a table of counts (Pearson, Yates, Fisher), regression statistics
(coefficient, SE, t or z, p; and odds-ratio CI symmetry), Z or Q
statistics against their p, t, χ² or r statistics against their p
without the data (StatCheck's recalculation), GRIM (means of integer data), GRIM on
percentages (whole counts out of n, or which n could give a share),
GRIMMER (SDs of integer data), DEBIT (mean and SD of a binary
variable) and multiple-testing consistency (adjusted p-values against
raw ones, with a Benjamini–Hochberg recomputation). See
[`docs/check-catalogue.md`](docs/check-catalogue.md) for the plan,
[`docs/adr/`](docs/adr/) for the decisions, and
[`GLOSSARY.md`](GLOSSARY.md) for the terms.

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
checks/    -> one module per catalogue check, pure functions, no I/O
corpus/    -> Europe PMC / PMC OA queries, download, caching
validation/-> hand labels, planted errors, inter-rater agreement (κ)
analysis/  -> prevalence (misclassification-corrected), detectability
```

Checks never see raw papers or call an LLM. A new input format is a new
adapter, and nothing downstream changes.

## Try it

```bash
pip install -e ".[dev]"
pytest
```

```python
from dtacheck.checks.contingency import check_two_by_two
from dtacheck.reported import Reported

r = check_two_by_two(
    n_pos=50, n_neg=40,
    sensitivity=Reported("87", percent=True),
    specificity=Reported("91", percent=True),
)
print(r.tier)  # Tier.INFEASIBLE
```

From the command line:

```bash
dtacheck list
dtacheck two-by-two --n-pos 50 --n-neg 40 --sensitivity 87% --specificity 91%
dtacheck sens-spec-ci --metric sensitivity --lower 68.9% --upper 91.1% \
    --n-pos 50 --n-neg 40 --sensitivity 80%
dtacheck percentage-sum --percentages 40% 40% 25% --mutually-exclusive
dtacheck summary-order --lower-bound 30 --minimum 23.0 --median 34.0 --maximum 45.0
dtacheck sd-range --sd 6.5 --minimum 10 --maximum 20 --n 20
dtacheck sd-range --sd 5.130 --mean 11.0 --minimum 10 --maximum 20 --n 20
dtacheck sd-or-se --mean 14.0 --spread 6.6 --labelled se --n 42 \
    --lower-bound 0 --upper-bound 72 --bounds stated
dtacheck f-to-p --f 6.193 --df1 1 --df2 23 --p "= .021"
dtacheck independent-t --mean1 2060.10 --sd1 411.40 --n1 30 \
    --mean2 2115.03 --sd2 457.96 --n2 30 --p "= .311"
dtacheck paired-t --mean1 2060.10 --sd1 411.40 --mean2 2089.85 --sd2 724.97 \
    --n 30 --p "= .604"
dtacheck one-way-anova --group 1.52 2.5 20 --group 1.86 2.1 21 \
    --group 1.33 0.94 19 --f 0.3716 --p "= .6913"
dtacheck chi-squared --row 9 57 --row 117 325 --p "= .02"
dtacheck regression --coefficient 0.52 --se 0.21 --statistic 2.48 \
    --p "= .015" --df 96
dtacheck odds-ratio-ci --estimate 2.10 --lower 1.14 --upper 3.86 --wald
dtacheck z-or-q --z 2.10 --p "= .036"
dtacheck z-or-q --z 2.10 --p "= .018" --sidedness greater
dtacheck z-or-q --q 6.00 --df 2 --p "= .050"
dtacheck statistic-to-p --t 2.20 --df 28 --p "= .036"
dtacheck statistic-to-p --chi2 7.81 --df 2 --p "= .020"
dtacheck statistic-to-p --r .31 --df 48 --p "= .03"
dtacheck grim --mean 3.51 --n 30 --integer-data
dtacheck grimmer --mean .90 --sd 1.87 --n 30 --integer-data
dtacheck grim-percentage --percentage 49.1% --n 160 --binary-data
dtacheck grim-percentage --percentage 49.1% --max-n 161 --binary-data
dtacheck debit --mean 0.01 --sd 0.75 --n 2988 --binary-data
dtacheck multiple-testing --raw "= .010" "= .020" "= .030" "= .040" \
    --adjusted "= .040" "= .040" "= .040" "= .040" --benjamini-hochberg
dtacheck run paper.toml          # many labelled entries for one paper
dtacheck run --json paper.toml   # JSON with a schema_version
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

A 95% CI for sensitivity or specificity (`sens-spec-ci`) is entered with
`metric`, its limits `lower` and `upper`, and the 2×2 inputs, which must
include that metric. From every 2×2 table that fits the reported metrics,
the CI is recomputed as Wald, Wilson, Wilson with continuity correction
(R's `prop.test`) and Clopper–Pearson, and flagged only if no table and
method give both printed limits. Other methods (Agresti–Coull, Jeffreys,
mid-p, bootstrap) are not tried, so a flag says which methods it rests
on. Only 95% CIs are checked: enter no other level (a 90% CI is narrower
and would be flagged). When only n_total is given and the CI fits counts
out of more than one group size, the result keeps its tier and carries the
note `fits-several-n`, naming those sizes. If no table fits the metrics at all, the CI is NOT_CHECKABLE and the
flag belongs to `two-by-two`.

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
(p ≥ .05; for another stated threshold, enter that claim, e.g. `"> .10"`).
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
two-sided one needs truncation), the result keeps its tier and
carries a **note**, `one-sided-not-stated`: a reporting issue to check in
the paper's methods, not a flag. A one-sided test against the data (p
above .5) is tried only when you state one-sided. A note is carried
whatever the tier, a flag included (docs/adr/0013). Notes are
shown under the explanation and in JSON as `notes`, a list of `code` and
`text`. A χ² has no sign, so it takes only `two-sided` or `one-sided`;
an F has one tail and takes none.
An independent-samples t-test is tried as Student and Welch, two-sided
and one-sided, and flagged only if no variant reproduces the reported t
and p together; the output lists every variant with its recomputed range.
A paired t-test is checked through the correlation between the two
measurements that its t or p implies: flagged only if every reading
(two- or one-sided) needs a correlation outside [-1, 1].
A one-way ANOVA is tried as the classic (pooled-variance) and as Welch's
ANOVA, and flagged only if neither reproduces the reported F and p. Above
12 groups the largest F is bounded, not found exactly, so the result
carries the note `bound-not-exact`: an F that is too large may pass (a
flag still holds). In a
file, give the groups as a list:
`groups = [{ mean = "1.52", sd = "2.5", n = 20 }, ...]`.
A χ² test on a table of counts is tried as Pearson's, Yates-corrected
(2×2 only) and Fisher's exact test, each two- and one-sided for a 2×2
table, and flagged only if none reproduces the reported χ² or p. The
χ² and the p are matched separately, since software prints every test in
one table and a paper may copy from two rows. For a larger table Fisher's
test (which has no sides there) is exact, as R's `fisher.test`: every table
with the observed margins is enumerated, up to 3,000,000 tables (about a
second). Above that it is not tried, so a p that Pearson does not
reproduce is set aside, never flagged, and the result carries the note
`p-set-aside`. In a
file, give the table as a list of rows:
`table = [[9, 57], [117, 325]]`.
A regression row is checked as statistic = coefficient / SE and p from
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
the two is never flagged for it. A CI is checked for symmetry around its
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
GRIMMER takes the mean and SD (n − 1 denominator) of integer data, with
the same declaration and `items`. The mean must pass GRIM, and some whole
sum of squares must give the SD: one with the parity of the sum, at
least as large as n whole numbers with that sum can have, and, for n ≤ 4,
one they actually reach. Every sum the mean allows is tried. When neither
the mean nor the SD could have failed, the result is NOT_CHECKABLE; when
only the SD could not, the output says only the mean was tested.
GRIM on percentages reads a share of n participants as a whole count out
of n (`"49.1%"`, or the proportion `".491"`). Give n, or, when n is not
reported, `max_n` (at most 100,000): the result then lists every n up to
it that some count fits, and apart, those that fit only if the share was
truncated. Once n (or `max_n`) reaches 1/unit of the printed precision
(100 for `"49%"`, 1,000 for `"49.1%"`), every value is possible and the
result is NOT_CHECKABLE; the n are still listed. Like GRIM, it runs only
when you declare the data binary (`--binary-data`, or `binary_data = true`
in a file): the percentage is a count out of n, never a mean percentage,
a percent change, or a weighted or imputed share.
DEBIT takes the mean (a proportion, `"0.41"`) and SD of a variable coded
0/1, with n. Some whole count of ones must give the mean, and its SD must
round to the printed one with the denominator n − 1 or n (papers rarely
say which; the output lists the ones that fit). It runs only when you
declare the data binary (`--binary-data`, or `binary_data = true` in a
file): each participant counted once, never a weighted or imputed mean.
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

`dtacheck run` ends with a summary: the number of results per tier
(NOT_CHECKABLE included) and per note code, with the labels of the entries
that carry each note, so a FEASIBLE result with a note is not lost among
the rest. In JSON it is `summary`, with `results`, `tiers` and `notes`
(counts by code).

Exit codes: 0 = ran, no tier-1 result; 1 = at least one tier-1 result;
2 = input or usage error.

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

Two checks are DTA-specific additions that are not in the book:
confidence-interval recomputation for sensitivity/specificity, and
multiple-testing consistency.
