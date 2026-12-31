# A regression row is a flag only as its statistic and p are declared

Decided by the user on 2026-12-31 (issue #80). Extends ADR 0021 to `regression`.

`regression` compares the printed statistic with coefficient / SE and its square, and
p with the statistic. Some programs print a likelihood-ratio χ² in the statistic
column instead. It cannot be recomputed from the row, so correct rows were flagged:
of 300 correct rows with the χ² of Firth's logistic regression, 222.

Each value is still compared, but can be a flag only if it is declared:

| Value | Declared by | Fits, not declared | Fits nothing, not declared |
|---|---|---|---|
| statistic against coefficient / SE | `statistic_name`: the paper calls it t, z or Wald | note `fits-b-over-se` | note `fits-no-computed-test` |
| p | `ordinary_p`, as in ADR 0021 | `fits-ordinary-p` or `fits-non-default-p` | note `fits-no-computed-test` |

- **Both declared:** one reading must give both, as before.
- **Only p declared:** p may follow from the printed statistic or from the coefficient
  and SE, as the statistic may not be theirs.
- **The name narrows no reading.** t² is tried for a "z" too. That only removes flags.

## In the pipeline

The rules are in `pipeline/regression_rules.py`; the prompt is unchanged.

- **`statistic-name`** reads the words before the value ("Wald χ² = 6.13"), or else the header
  of its column. "Statistic", "χ²", "F" and a label it does not know
  declare nothing.
- **`ordinary-p`** needs such a name, or a test the paper names for its models: Wald's, or a
  t or z test *of the coefficients*. It is stopped by the words of ADR 0021 for a t or a Z,
  by a likelihood-ratio or score test, Firth's or another penalised likelihood,
  an analysis of deviance, and robust or clustered standard errors. "Exact p values" stop it
  beside a z or Wald, not beside a t.
- **An exception to ADR 0020.** The name of the models' test is found by a search of the
  methods and of the words at the p, not in a quote, while ADR 0020 lets a search only
  stop a rule. A regression row has no field for the name of its test, and adding one
  would change the prompt (see below). The search asks for a full phrase ("Wald tests", "t tests of the coefficients"), not denied, and a
  flag names its place.
- **Added to the user's decision, to flag less.** Bootstrapped standard errors, mixed models
  and multiple imputation also stop `ordinary-p`. The name of the statistic is not
  declared if the row's own table or sentence speaks of a likelihood-ratio test, a penalised
  model, a bootstrap or a standardised coefficient.

## The price

A wrong value in a row without a clear label is not flagged. Both declared, 292 of 300
altered t and 265 of 300 altered p are; without a printed df only 84 of 300 altered p
(docs/check-catalogue.md). A paper that puts a likelihood-ratio χ² under "Wald", or uses
robust standard errors without a word about it, can still be flagged.

## Considered Options

- **FEASIBLE for an undeclared value that fits.** Rejected as in ADR 0021: it could not have
  been a flag (ADR 0012).
- **Read the label in extraction.** Rejected: code decides (ADR 0002), and a new prompt
  would make every stored answer void.
