# Test a t or F beside group summaries only by its printed df

Decided by the user on 2026-12-31 (issue #79). Extends ADR 0021 to
`independent-t`, `paired-t` and `one-way-anova`.

These checks recompute t or F from the means, SDs and sizes of the groups. An honest t
or F printed beside those may come from another model. Of 300 correct results each,
266 ANCOVA t, 148 post hoc t, 287 paired t not stated as paired and 213 two-way F
were flagged. Such a model has other degrees of freedom (df), and papers often print them.

**A printed t or F is tested only if its df is that of a test we compute.**

| Check | df |
|---|---|
| `independent-t` | n1 + n2 - 2; or Welch's |
| `paired-t` | n - 1 |
| `one-way-anova` | k - 1 and N - k; or k - 1 and Welch's or Brown-Forsythe's |

- **Welch's and Brown-Forsythe's df count only if printed with decimals, or if the paper
  names the test** (`test`). An ANCOVA of 30 + 30 people has df 57; a Welch df of
  57.4 may be printed "57". 332 of 2,000 invented ANCOVAs had a df that a rounded Welch
  df also gives, and 300 of those were flagged.
- **Another df:** nothing is tested, the p included. **No df:** neither the t or F nor the
  p beside it is tested, also if the test is named: a paper that names the t test in its
  methods may print an adjusted or a post hoc t here. The explanation says why.
- **t (or F) and p are matched apart**, each with every test: a paper may print Student's
  t beside Welch's p. Whether p follows from t is for `statistic-to-p` and `f-to-p`.
- **p** can be a flag only if it is declared the ordinary p (ADR 0021) and its test is
  known: by the df beside the t or F or, for a p printed alone, by name. Otherwise
  one of the three notes of ADR 0021 says what it fits. Its ordinary p is that of a
  test that gives the printed t or F (Student's or the classic ANOVA's if none does).
- **Brown-Forsythe's F\*** is new, since SPSS prints it beside Welch's.

## In the pipeline

- The df goes to the check as printed. The rule `group-test`
  (`pipeline/group_tests.py`, ADR 0015) reads the name of the test from the quoted words.
  It does not declare Welch's or Brown-Forsythe's if the paper speaks of an ANCOVA, a
  covariate, a linear model or of adjusting or controlling for something. That was not
  part of the user's decision; it flags less.
- `ordinary-p` declares the p, as for `statistic-to-p`. So with Welch's test named, no p
  is declared.
- **Log values have the same df as raw ones.** 253 of 300 correct t of log values were
  flagged beside raw means. So the three checks do not run if the paper says anywhere
  that values were log-transformed, or gives geometric means (rule `log-transformed`).
  "With and without log transformation" counts too. "Log-rank", "logistic",
  "log-likelihood" and the like do not. In manual mode
  nothing declares this: a flag says to check it.

## The price

- No df, no test. And one logged variable stops the checks for the whole paper.
- Matching p apart from t is weaker. Of 300 altered p (10-50%), 204 are now flagged by
  `independent-t` (281 before) and 173 by `one-way-anova` (287). `statistic-to-p` and
  `f-to-p` catch 282 and 289 of such p from the printed t or F
  (docs/check-catalogue.md).
- The df cannot show every other model. Another transformation (a square root), or a
  paper that takes logs and never says so, can still be flagged.

## Considered Options

- **Let a whole-number df that fits Welch's count without its name.** Rejected by the
  user: it flags correct ANCOVAs, as above.
- **Test a t without a df if the test is named.** Rejected: a paper that names the t
  test in its methods may print a post hoc or an adjusted t. The same holds for the p
  beside it.
- **Ask for a declaration that the values were not transformed.** Rejected: papers seldom
  say so, so little would be tested.
