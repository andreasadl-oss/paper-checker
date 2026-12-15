# 09: #5 χ² tests: Pearson, Yates, Fisher (§4.2.5)

**What to build:** A researcher can enter a 2×2 or r×c table of counts and
a reported χ² and/or p. Pearson's χ², the Yates-corrected χ² (2×2) and
Fisher's exact test are all tried, and the result is flagged only if none
matches. The output shows which methods were tried and which matched,
with the recomputed values next to the reported ones. Available from
Python, as a `dtacheck` subcommand and as a TOML entry kind. Labelled
experimental.

**Blocked by:** 05 (F-to-p and p-value groundwork).

**Status:** done

- [x] One module, one public function, keyword arguments; counts as integers, χ²/p as reported values; cites Heathers 2025 §4.2.5
- [x] Book's worked examples written first as tests, arithmetic in comments
- [x] Yates applies only to 2×2; Fisher for 2×2 (and r×c if SciPy supports it; otherwise documented as not tried)
- [x] For each method an example where only that method matches
- [x] Neither χ² nor p reported → `NOT_CHECKABLE`
- [x] At least one infeasible, feasible and not-checkable case each
- [x] Seeded property test: generated tables, honest statistic by a randomly chosen method, conventional rounding, never `INFEASIBLE`
- [x] Registry entry (experimental), CLI subcommand with help, TOML entry kind, one in-process CLI test
- [x] Catalogue status for #5 updated

## Comments

**2026-12-15 (agent):** Implemented. Ready for human review.

The tests start from the book, checked on the rendered Zenodo PDF:
- §4.2.5 (pp. 18-19): water source A vs bottled water, rows [9, 57] and
  [117, 325], "p=0.02". The book's R output (Yates 4.4067 / .0358,
  Pearson 5.0715 / .02432, Fisher .02247) matches SciPy. Consistent, so
  no erratum. With p printed to three decimals the same table gives one
  example per method (.024 Pearson, .036 Yates, .022 Fisher two-sided,
  .014 Fisher one-sided).
- §4.4.3 (pp. 24-25): χ² = 6.407, p = .011 for the reconstructed table:
  Pearson only. The book's slips here are already errata 2, 3 and 6; the
  N = 179 one (6) does not touch this check, which takes no N.

Decisions made while implementing (please confirm or reopen):
- **r×c Fisher is not tried.** SciPy (1.15+) computes r×c Fisher only by
  Monte Carlo or permutation sampling, which is not deterministic. So for
  a table larger than 2×2, a p that Pearson does not reproduce is set
  aside, never flagged: with no χ², the result is `NOT_CHECKABLE`; with a
  χ², the χ² alone is tested. Without this, a paper that used R's exact
  r×c `fisher.test` would be falsely flagged. An exact r×c Fisher
  (enumerating tables, with a size bound) would make these checkable;
  not filed yet.
- **Fisher's p with Pearson's χ².** Fisher's test has no χ². When a χ²
  and a p are both reported, Fisher is tried with Pearson's χ², because
  SPSS prints both in one table and papers copy one of each. Yates's χ²
  with Pearson's p (or the reverse) is still flagged.
- **One-sided Fisher** (the smaller tail, as SPSS prints it) is tried too,
  per the spec's "plus one- and two-sided p where it applies". Pearson and
  Yates have no one-sided reading.
- **Fisher's tie tolerance:** R counts a table as "no more likely" up to a
  relative 1e-7, SciPy 1e-14. Both are computed; the two-sided p is the
  range between them.
- **Not tried:** the likelihood-ratio (G) test, which SPSS also prints,
  and Barnard's test, which the book mentions as esoteric. A paper that
  reports either is flagged if no listed method matches.
- Empty rows or columns are an input error (the test is undefined; R
  gives NaN). The reported df and N are not inputs.
- Property test: 1,500 tables (2×2 to 4×4, small and large counts, cells
  of 0), honest values from SciPy by a random method. A further 21,000
  cases (14 seeds) flagged nothing.
