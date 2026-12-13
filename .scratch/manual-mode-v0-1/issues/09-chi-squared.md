# 09: #5 χ² tests: Pearson, Yates, Fisher (§4.2.5)

**What to build:** A researcher can enter a 2×2 or r×c table of counts and
a reported χ² and/or p. Pearson's χ², the Yates-corrected χ² (2×2) and
Fisher's exact test are all tried, and the result is flagged only if none
matches. The output shows which methods were tried and which matched,
with the recomputed values next to the reported ones. Available from
Python, as a `dtacheck` subcommand and as a TOML entry kind. Labelled
experimental.

**Blocked by:** 05 (F-to-p and p-value groundwork).

**Status:** ready-for-agent

- [ ] One module, one public function, keyword arguments; counts as integers, χ²/p as reported values; cites Heathers 2025 §4.2.5
- [ ] Book's worked examples written first as tests, arithmetic in comments
- [ ] Yates applies only to 2×2; Fisher for 2×2 (and r×c if SciPy supports it; otherwise documented as not tried)
- [ ] For each method an example where only that method matches
- [ ] Neither χ² nor p reported → `NOT_CHECKABLE`
- [ ] At least one infeasible, feasible and not-checkable case each
- [ ] Seeded property test: generated tables, honest statistic by a randomly chosen method, conventional rounding, never `INFEASIBLE`
- [ ] Registry entry (experimental), CLI subcommand with help, TOML entry kind, one in-process CLI test
- [ ] Catalogue status for #5 updated
