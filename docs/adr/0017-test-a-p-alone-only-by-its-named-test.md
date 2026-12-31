# A p without a statistic is tested only against the test the paper names

Decided by the user on 2026-12-26 (issue #74). Changed on 2026-12-31 by ADR 0021:
a p beside a χ² needs the test's name too.

`chi-squared` compared a printed χ² and p with Pearson's, Yates's and
Fisher's test and called them INFEASIBLE when none fitted. Correct results
of other tests were flagged. SPSS prints the likelihood-ratio χ² in the
same table as Pearson's, and MedCalc's "chi-squared" is the N−1 version. A
paper that prints only "p = .031" beside 12 of 40 and 4 of 40 may have used
an age-adjusted model, which no list of tests on the table can cover.

ADR 0016 settled this for intervals: "no method we know fits" is an
impossibility only if the paper says that it used a method we know. The same
holds here, but a test can be stated in two ways:

- **A printed χ² is itself the statement** that this is a chi-squared test.
  It is tested and may be flagged. The p printed with it is not, unless the test is
  named: it may be corrected for several tests, or adjusted (ADR 0021).
- **A p alone is tested only if the paper names the test** (`test`):
  `chi-squared` or `fisher`. `chi-squared` covers every version computed,
  Fisher's included, as papers use the word. Otherwise, or for a test not
  computed (`other`), it is NOT_CHECKABLE.

**An unnamed p alone is a category in its own right.** It always carries the
note `test-not-named`, and also `fits-no-computed-test` when no test computed
gives it: a reason to look at the paper, but not a flag, and counted apart by
code (ADR 0013). The note says that no name was *entered*. It does not say
that the paper leaves it out: the pipeline reads test names by rule (ADR
0020), and may miss one. The notes `one-sided-not-stated`,
`p-far-below-threshold` and `decision-error` are not attached to it (nor to a
`may-be-trend` result), because they rest on the test being one we compute.

**A trend χ² on a larger table.** It is also printed as "chi-squared", and
depends on scores a paper seldom gives. Whatever the scores, it is at most N
times the largest squared canonical correlation, which is never above
Pearson's χ². So a χ² above that bound that fits no test is flagged, named or
not. At or below it, with no test named, it is NOT_CHECKABLE with the note
`may-be-trend`, whatever the p beside it: that p is not declared, so it excludes
nothing (ADR 0021; before, a p that was not that χ²'s own tail with a trend
test's df made it a flag). Naming the test `chi-squared` declares an ordinary one (trend is
`other`), and lifts the exception.

**Clarified on 2026-12-27**, after a review found two errors excused:

- (Since ADR 0021 only with `fisher` named, where the p is tested.) A χ² that
  fits an ordinary test, printed with a p that is its tail with 1 df,
  is excused only if a trend test with scores **in the table's order** could
  give that χ². For two rows some scores always give Pearson's χ², but if the
  shares do not rise or fall along the table, they are not scores of a trend.
  Requiring the χ² itself to misfit was rejected: a correct trend χ² can equal
  Pearson's.
- Named `chi-squared`, the trend tests with scores 1 to k are not tried either.
  Before, a wrong p could pass by matching one. A paper that calls a trend test
  "chi-squared test" must be entered as `other`, or it is flagged.

This exception was not part of the user's decision of 2026-12-26. Asked,
the user was unsure and wanted it simple, so it stays as built for now.
Revisit it after the pilot, which shows how common such χ² are.

What this leaves open: a χ² from a test that is neither (survey-weighted,
stratified, McNemar's) is still flagged when no name
is entered. The mapper does not send tables stated paired to the check.

## Considered Options

- **Add the missing tests and keep flagging every p.** Rejected: the list
  stays open, as for intervals.
- **Require a name for a χ² too.** Rejected: the χ² already says which family
  it is from, and the pipeline could then flag nothing.
- **One note for an unnamed p.** Rejected by the user: a p that nothing gives
  is worth more attention than one that Pearson's test gives.
- **Flag every misfitting χ² on a larger table.** Of 500 altered χ² printed
  alone, 497 are caught, against 285 with the trend exception, but a correct
  trend χ² is flagged. With a p printed beside it the exception costs little:
  491 against 497 when the χ² is altered and the p is right, 253 against 254
  when the p is altered. (Counted before ADR 0021, which gives up the last three.)
- **Never flag a misfitting χ² at or below the bound, whatever its p.** Rejected:
  the p shows its df, so this gives up those 491 for nothing. ADR 0021 accepts this
  price for an unnamed test: an undeclared p proves nothing.
- **Take the printed df as an input.** It would separate a trend χ² (1 df) from
  an ordinary one without a name. The paper record already holds the printed
  df, so it would cost no extra extraction. Not done for now: it is the first
  thing to consider if the pilot shows that such χ² are common.
