# Flags have three tiers; only tier 1 counts

A check returns one of three **tiers** (1 `INFEASIBLE`, 2
`UNUSUAL_ROUNDING`, 3 `FEASIBLE`) or `NOT_CHECKABLE`, rather than a
pass/fail. Only tier 1 counts towards the prevalence estimate and towards
contacting authors, because only tier 1 is a proven impossibility; tier 2
can come from legitimate truncation or from rounding twice.

**What tier 2 covers.** A value fits as tier 2 when it fits only if some
printed number was truncated, or was rounded twice: 61/65 = 93.846% rounded
to 93.85 in one table and then to 93.9 in the next (issue #76). Both are
habits that leave a slightly wrong last digit on a correct result, so neither
proves an error. This holds for every check and every printed value,
p-values and test statistics included.

**The interval.** Let u be one unit of the last printed decimal. A first
rounding to k extra decimals moves a value by at most u/2 × 10^-k, the second
by at most u/2. One extra decimal gives v ± .55u and more give less, so
v ± .55u covers any number of them; both ends are closed, as exact halves may
go either way. With truncation the whole tier 2 interval is [v − .55u, v + u)
for v ≥ 0, mirrored for v < 0; that also holds a value rounded and then
truncated, or the reverse. Three roundings in a row are not accepted: each
one more widens the interval for a rarer habit. `dtacheck.reported` defines
all this in one place (`Reported.unusual`), and the explanation says which
reading fits: truncated, rounded twice, or a mix.

- **p-values.** "= .031" is read like any value; "≤" and "≥" print a rounded
  number, so they get the same reading. "<" and ">" are comparisons with a
  limit the author chose, and stay exact.
- **What it costs.** A few altered values per hundred are no longer flagged
  (the table "What rounding twice costs" in `docs/check-catalogue.md`).
  Accepted: a correct value that was rounded, rounded twice or truncated is
  never flagged for its rounding. One that was rounded three times still can be.
