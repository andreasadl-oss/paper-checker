# A p beside its statistic is a flag only if declared the ordinary p

Decided by the user on 2026-12-31 (issue #78). Extends ADR 0016 and 0017 to a p
printed with a test statistic.

`statistic-to-p`, `z-or-q` and `f-to-p` read p from the statistic's own
distribution. An honest paper may print another p there: exact, corrected for
continuity, sphericity or several tests, or adjusted. Of 300 correct Fisher p
beside a Pearson χ², 293 were flagged. 12 of 40 against 4 of 40 with "χ² = 5.00,
p = .048" (Fisher's) was FEASIBLE in `chi-squared` and INFEASIBLE in `statistic-to-p`.

Every printed p is now compared with every method we compute. It can be a flag
only if it is declared the **ordinary p** of its statistic (`ordinary_p`).

| What fits | Declared | Not declared |
|---|---|---|
| the ordinary p | FEASIBLE (or UNUSUAL_ROUNDING) | not tested; note `fits-ordinary-p` |
| only another method | INFEASIBLE | not tested; note `fits-non-default-p`, which names it |
| nothing | INFEASIBLE | not tested; note `fits-no-computed-test` |

- **`fits-no-computed-test` is a warning of its own, not a flag.** It is counted by
  its code, apart from the prevalence of flags. Correct p still end up there: an
  exact p cannot be recomputed from a Z or a Q. The code is the one ADR 0017 gives a
  p alone that no test gives, as it says the same.
- **Other methods, from the statistic alone:** Bonferroni for 2 to 20 tests;
  in `f-to-p` also Greenhouse-Geisser, for any epsilon from 1/df1 to 1.
- **`chi-squared` follows the same rule.** The printed χ² is tested as before. The p
  beside it is tested only if `test` is named. Its ordinary p is that of a test that
  gives the printed χ² (Pearson's if none does); the other methods are the other
  tests of the table, and Bonferroni. A p alone stays as in ADR 0017.
- The notes say what was *entered*, not what the paper leaves out: the pipeline
  can miss a word.

## In the pipeline

- A χ² whose whole table of counts goes to `chi-squared` makes no `statistic-to-p` call.
- The rule `ordinary-p` (`pipeline/ordinary_p.py`, ADR 0015) declares it if the paper
  names a test that has the printed statistic, and nothing suggests another p. One such word
  anywhere in the paper is enough to declare nothing.
- **A rank test's Z, and Cochran's Q for related proportions,** also need a word such
  as "asymptotic", without a condition ("for n > 20"). The heterogeneity Q of a
  meta-analysis does not. This word is searched for, at the p or in the methods: no field
  of the extractor quotes it, and the prompt stays as it is. That is an exception to ADR
  0020, where a search only stops a rule. It is a narrow one: the test itself must
  still be quoted, and the word only takes away a doubt.
- **"Exact p values are given"** often means only that p is not printed as a threshold.
  Beside a χ², Z or Q it stops the rule. Beside a t, F or r it does not, as an exact p
  is rare there.
- **Welch's test named: not declared,** for a t or an F. Its df may be printed rounded, and
  then a correct p can miss. The p is still compared, and a note says what fits. The
  user left this choice open; it is the reading that flags less. Words that hint at such
  a test count as its name: unequal variances, corrected df, a Levene's test.

## The price

Undeclared, no wrong p is flagged. Declared, 249 (`chi-squared`, χ² with its
table) to 292 (Q) of 300 altered p are (docs/check-catalogue.md).
The rule rests on the words it knows: a paper that corrects its p and never says so can
still be flagged, and so can one that prints a Welch df rounded without naming the test. A flag says what it rests on.

## Considered Options

- **Flag a p that no method gives.** Rejected by the user: even with every method
  tried, 260 of 300 exact Mann-Whitney p and 202 of 300 Benjamini-Hochberg p
  were flagged.
- **Flag only a p that is too small.** Rejected: it catches about a third of the
  errors, and is no proof either.
- **FEASIBLE for an undeclared p that fits.** Rejected: it could not have been a
  flag, so it would count as checked (ADR 0012).
