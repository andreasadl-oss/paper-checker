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

**Status:** ready-for-agent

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
- [ ] Fisher's exact test for r×c tables by exact enumeration of the
      tables with the observed margins, ordered by probability (Freeman–
      Halton, as R's `fisher.test` and SPSS's exact test), summing tables
      with probability ≤ observed × (1 + 1e-7), R's tie tolerance
- [ ] A deterministic size cap on the number of tables (counted or bounded
      before enumerating, never a time limit), set so the worst case at the
      cap runs in about a second; above it the p is set aside as today
- [ ] Two- vs one-sided: r×c Fisher has no sides; only `two-sided` or
      sidedness left out apply, as for Pearson r×c
- [ ] Hand-worked small tables (2×3, 3×3, N ≈ 10) with the arithmetic in
      the test comments, and published reference values (R's `?fisher.test`
      examples, stored, no R at test time); a reference table above the cap
      (R's 4×4 `Job` example, p = 0.7827, likely is) becomes the bound test
- [ ] Property test extended with honest r×c Fisher p below the cap
- [ ] Explanation, README and catalogue #5 updated (user story 24)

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
