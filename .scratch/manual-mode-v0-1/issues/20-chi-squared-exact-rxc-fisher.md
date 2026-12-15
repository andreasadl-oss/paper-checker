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

**Status:** needs-triage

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

- [ ] Decide which option
- [ ] If built: hand examples checked against R's `fisher.test` (stored
      values, no R at test time), a bound test, and the property test
      extended with honest r×c Fisher p
