# 17: A2 Multiple-testing consistency

**What to build:** A researcher can enter a set of raw p-values and their
adjusted values (as printed) and learn two things: whether every adjusted
value is at least its raw value, and whether a Benjamini–Hochberg
recomputation from the raw values matches the reported adjusted values.
Available from Python, as a `dtacheck` subcommand and as a TOML entry
kind. Labelled experimental (DTA addition; not in the book).

**Blocked by:** 05 (F-to-p and p-value groundwork: p-value reading, interval comparison).

**Status:** ready-for-agent

- [ ] One module, one public function, keyword arguments; p-values as reported values including "< .001" forms
- [ ] Hand-worked examples written first as tests, arithmetic in comments
- [ ] Adjusted < raw is `INFEASIBLE` only if it holds for every value within both rounding intervals; evidence names the offending pair
- [ ] BH recomputation over the raw intervals; `INFEASIBLE` only if no raw values within their intervals give adjusted values within the reported intervals; evidence shows the recomputed range per value
- [ ] Mismatched list lengths → input error; fewer than two tests → `NOT_CHECKABLE`
- [ ] At least one infeasible, feasible and not-checkable case each
- [ ] Seeded property test: random raw p, honest BH adjustment, conventional rounding, never `INFEASIBLE`
- [ ] Registry entry (experimental), CLI subcommand with help, TOML entry kind, one in-process CLI test
- [ ] Catalogue status for A2 updated
