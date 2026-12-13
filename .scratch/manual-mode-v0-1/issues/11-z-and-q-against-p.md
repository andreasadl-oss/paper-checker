# 11: #12 Z and Q statistics against p (§4.2.7)

**What to build:** A researcher can enter a Z statistic (e.g. a DeLong
AUC comparison) or a Q statistic with its degrees of freedom, and a
reported p, and learn whether they agree. One- and two-sided readings are
tried for Z. Available from Python, as a `dtacheck` subcommand and as a
TOML entry kind. Labelled experimental.

**Blocked by:** 05 (F-to-p and p-value groundwork).

**Status:** ready-for-agent

- [ ] One module, one public function, keyword arguments; cites Heathers 2025 §4.2.7
- [ ] Book's worked examples written first as tests, arithmetic in comments
- [ ] Z: one- and two-sided both tried, with an example where only each one matches; Q: χ² with the given df
- [ ] Recomputed p range shown next to the reported p
- [ ] Missing statistic or p → `NOT_CHECKABLE`
- [ ] At least one infeasible, feasible and not-checkable case each
- [ ] Seeded property test: honest Z/Q and p, conventional rounding, never `INFEASIBLE`
- [ ] Registry entry (experimental), CLI subcommand with help, TOML entry kind, one in-process CLI test
- [ ] Catalogue status for #12 updated
