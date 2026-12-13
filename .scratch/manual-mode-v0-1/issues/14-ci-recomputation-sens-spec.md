# 14: A1 CI recomputation for sensitivity/specificity (after §4.4.3)

**What to build:** A researcher can enter a reported 95% CI for
sensitivity or specificity together with the 2×2 inputs, and learn
whether any standard method reproduces it from any feasible table. Wald,
Wilson and Clopper–Pearson intervals are computed from every 2×2 table
that fits the reported metrics, and the CI is flagged only if no method
on any feasible table matches. The output shows which methods were tried
and which matched. Available from Python, as a `dtacheck` subcommand and
as a TOML entry kind. Labelled experimental (DTA addition, builds on
§4.4.3).

**Blocked by:** 05 (F-to-p and p-value groundwork: SciPy, methods-tried evidence). The 2×2 reconstruction it reuses is done in 01.

**Status:** ready-for-agent

- [ ] One module, one public function, keyword arguments; reuses the 2×2 check's feasible tables through its public function, not its internals; docs cite §4.4.3 and mark this as a DTA addition
- [ ] Hand-worked examples written first as tests, arithmetic in comments
- [ ] For each method (Wald, Wilson, Clopper–Pearson) an example where only that method matches
- [ ] CI bounds are reported values (rounding intervals); `INFEASIBLE` only if no feasible table × method gives bounds inside both intervals
- [ ] No feasible 2×2 table → result says the CI could not be checked because the metrics themselves are infeasible (explanation points at the 2×2 result), not a second independent flag
- [ ] At least one infeasible, feasible and not-checkable case each
- [ ] Seeded property test: random table, honest CI by a random method, conventional rounding, never `INFEASIBLE`
- [ ] Registry entry (experimental), CLI subcommand with help, TOML entry kind, one in-process CLI test
- [ ] Catalogue status for A1 updated
