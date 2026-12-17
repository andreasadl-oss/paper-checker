# 20: #5 χ²: exact Fisher's test for r×c tables

**What to build:** `chi-squared` tries Fisher's exact test only for 2×2
tables. SciPy (1.15+) computes r×c Fisher only by Monte Carlo or
permutation sampling, which is not deterministic. So for a table larger
than 2×2, a p that Pearson does not reproduce is set aside (it may be
Fisher's, e.g. from R's `fisher.test`, which is exact for r×c). With no χ²
reported the result is then `NOT_CHECKABLE`. A p of .9 against a Pearson
p of 1e-10 is never flagged. That is safe, but it leaves user story 24
("an r×c table of counts and a reported χ² or p") only partly covered.

**Blocked by:** 09 (χ² tests).

**Status:** done

Options to weigh:
- Exact enumeration of every table with the observed margins (the
  probability of each is a multivariate hypergeometric term; p sums those
  no more likely than the observed one, with R's 1e-7 tie tolerance).
  Cheap for 2×3 with N of a few hundred (about N² tables), but it explodes
  for 3×3 and up (about N⁴). It would need a size bound, as one-way-anova
  has above 12 groups (ticket 19).
- A network algorithm (Mehta and Patel, as in R's `fisher.test`): exact
  and much faster, but a lot more code to get right and test.
- Leave as is (documented): r×c tables with only a p are rare in DTA
  papers' Table 1? Count them in the pilot first.

- [x] Decide which option (exact enumeration with a size cap; see Comments)
- [x] Fisher's exact test for r×c tables by exact enumeration of the
      tables with the observed margins, ordered by probability (Freeman–
      Halton, as R's `fisher.test` and SPSS's exact test), summing tables
      with probability ≤ observed × (1 + 1e-7), R's tie tolerance
- [x] A deterministic size cap on the number of tables (counted or bounded
      before enumerating, never a time limit), set so the worst case at the
      cap runs in about a second; above it the p is set aside as today
- [x] Two- vs one-sided: r×c Fisher has no sides; only `two-sided` or
      sidedness left out apply, as for Pearson r×c
- [x] Hand-worked small tables (2×3, 3×3, N ≈ 10) with the arithmetic in
      the test comments, and published reference values (R's `?fisher.test`
      examples, stored, no R at test time); a reference table above the cap
      (R's 4×4 `Job` example, p = 0.7827, likely is) becomes the bound test
- [x] Property test extended with honest r×c Fisher p below the cap
- [x] Explanation, README and catalogue #5 updated (user story 24)

## Comments

**2026-12-17 (triage, decided with the user):** Exact enumeration with a
size cap. Fisher's test is chosen because counts are small, so N is
usually small and the enumeration usually cheap; that is exactly where
an r×c p comes alone. The network algorithm is more code than the gain
justifies now. "Count them in the pilot first" was dropped: the pilot
needs the pipeline, which does not exist yet. Above the cap the p is still
set aside, with ticket 21's `p-set-aside` note (whichever of 20 and 21
lands second wires the note to the cap). A p from R's
`simulate.p.value = TRUE` is random and cannot be checked exactly anyway,
so setting it aside above the cap stays right. No R in this environment:
use hand-worked tables and stored published values.

**2026-12-17 (done):** `dtacheck.checks._fisher_rxc` enumerates every
table with the observed margins, column by column in chunks of numpy
arrays (memory stays under about 30 MB), and sums the probabilities of
those with P ≤ observed × (1 + 1e-7). Only R's tolerance is used: at
SciPy's 1e-14, floating-point error in the sums of log-factorials dropped
exact ties (one 2×3 table gave .4547 instead of .4617). The cap,
`MAX_TABLES` = 3,000,000, is on an upper bound computed before
enumerating: the product, over every row but the largest, of the ways to
split the row total into cells no larger than the column totals (exact for
two rows), or the same by columns, whichever is smaller. Timed here at
about 0.2 µs per table (up to about 0.35 µs for long 2×c tables), so the
slowest case at the cap takes 1 to 1.1 s. The r×c method is named
"Fisher's exact" (no sides). Tests: hand-worked 2×3 (p = 2/7, with exact
ties) and 3×3 (p = 1/15); R's `Job` (bound 138,630,800) is the set-aside
test, and replaces the 2×3 table in the CLI run-summary test. No other
published r×c value below the cap could be stored without R, so the
property test checks against an independent brute force in exact integers
(tables with N ≤ 16).

**2026-12-17 (review):** `fisher_rxc_p` now checks the cap itself (None
above it), and the bound has its own test (exact for two rows, never below
the true count, `Job` above the cap). Two points left open for the user:
the bound is loose for three rows or more (a 3×3 at a bound of 2.9M runs
in about 0.25 s), so some fairly small tables (4×4 with every cell 2,
N = 32) are set aside; an exact count by DP over row remainders, or a cap
on bound × cells, could widen coverage. And no published r×c p below the
cap is stored (R's `MP6` is also above it); a value from Agresti or Mehta
and Patel, checked against the source, would add one.
