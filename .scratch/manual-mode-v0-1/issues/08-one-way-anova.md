# 08: #13 One-way ANOVA from group summaries (§4.2.3)

**What to build:** A researcher can enter the means, SDs and ns of two or
more groups and a reported F and/or p for a one-way ANOVA, and learn
whether they agree. The F is recomputed from the summaries with every
rounded input treated as an interval. Available from Python, as a
`dtacheck` subcommand and as a TOML entry kind. Labelled experimental.

**Blocked by:** 05 (F-to-p and p-value groundwork).

**Status:** ready-for-agent

- [ ] One module, one public function, keyword arguments (groups as a sequence of mean/SD/n); cites Heathers 2025 §4.2.3
- [ ] Book's worked examples written first as tests, arithmetic in comments
- [ ] Recomputed F range over the input intervals shown next to the reported F; p checked via the shared machinery from 05
- [ ] `INFEASIBLE` only if no input combination within the intervals reproduces the reported F/p
- [ ] Fewer than two groups, or neither F nor p reported → `NOT_CHECKABLE`
- [ ] At least one infeasible, feasible and not-checkable case each; unusual-rounding cases where possible
- [ ] Seeded property test: generated groups, honest F and p, conventional rounding, never `INFEASIBLE`
- [ ] Registry entry (experimental), CLI subcommand with help, TOML entry kind, one in-process CLI test
- [ ] Catalogue status for #13 updated
