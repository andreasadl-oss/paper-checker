# 10: #14 Regression statistics and OR CI log-symmetry (§4.2.6)

**What to build:** A researcher can enter a regression coefficient, its
SE, the test statistic and/or p (any subset of at least two) and learn
whether they agree. Separately, they can enter an odds ratio with its CI
and learn whether the CI is symmetric on the log scale. Both the OR and
the log-OR readings of the coefficient are tried, so papers that mix the
two are never flagged. Available from Python, as `dtacheck` subcommands
and as TOML entry kinds. Labelled experimental.

**Blocked by:** 05 (F-to-p and p-value groundwork).

**Status:** ready-for-agent

- [ ] One module per check or one module with one public function per check, consistent with the registry; cites Heathers 2025 §4.2.6
- [ ] Book's worked examples written first as tests, arithmetic in comments
- [ ] Coefficient / SE / statistic / p: statistic = coef / SE checked over input intervals; p checked via the shared machinery (z and, when df is given, t)
- [ ] OR CI: log-symmetry around the log OR checked over the rounding intervals of OR, lower and upper bound
- [ ] Mixed reporting: examples where only the OR reading fits and where only the log-OR reading fits
- [ ] Fewer than two related values supplied → `NOT_CHECKABLE`
- [ ] At least one infeasible, feasible and not-checkable case for each check
- [ ] Seeded property tests: honest estimates and CIs, conventional rounding, never `INFEASIBLE`
- [ ] Registry entries (experimental), CLI subcommands with help, TOML entry kinds, one in-process CLI test each
- [ ] Catalogue status for #14 updated
