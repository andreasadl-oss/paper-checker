# 07: #17 Paired t-test with implied correlation (§4.2.2)

**What to build:** A researcher can enter paired-sample summaries (the two
means and SDs, n) with a reported t and/or p, and learn the range of
correlations between the measurements that those numbers imply. If every
reading needs a correlation outside [-1, 1], the result is `INFEASIBLE`.
The evidence shows the implied correlation range. Available from Python,
as a `dtacheck` subcommand and as a TOML entry kind. Labelled
experimental.

**Blocked by:** 05 (F-to-p and p-value groundwork).

**Status:** ready-for-agent

- [ ] One module, one public function, keyword arguments; cites Heathers 2025 §4.2.2
- [ ] Book's worked examples written first as tests, arithmetic in comments
- [ ] Implied correlation computed over all inputs within their rounding intervals and over one- and two-sided p; `INFEASIBLE` only if the whole implied range lies outside [-1, 1]
- [ ] Evidence: implied correlation range, variants tried and matched
- [ ] An example where only the one-sided reading fits, and one where only the two-sided reading fits
- [ ] At least one infeasible, feasible and not-checkable case each
- [ ] Seeded property test: generated correlated pairs, honest summaries and t, conventional rounding, never `INFEASIBLE`
- [ ] Registry entry (experimental), CLI subcommand with help, TOML entry kind, one in-process CLI test
- [ ] Catalogue status for #17 updated
