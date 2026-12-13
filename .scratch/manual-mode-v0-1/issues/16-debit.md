# 16: #15 DEBIT (§6.1)

**What to build:** A researcher can enter the mean and SD of a binary
variable with n and learn whether they are compatible. The check runs
only when the variable is declared binary. Available from Python, as a
`dtacheck` subcommand and as a TOML entry kind. Labelled experimental.

**Blocked by:** 12 (GRIM and `scrutiny` fixtures).

**Status:** ready-for-agent

- [ ] One module, one public function, keyword arguments; binary declaration required; cites Heathers 2025 §6.1
- [ ] Book's worked examples written first as tests, arithmetic in comments
- [ ] Mean and SD treated as rounding intervals; the SD is checked under both the n and the n − 1 formulas; `INFEASIBLE` only if no proportion and formula fits
- [ ] Missing declaration → `NOT_CHECKABLE` with explanation
- [ ] At least one infeasible, feasible, not-checkable and unusual-rounding case each; an example where only the n − 1 formula fits and one where only the n formula fits
- [ ] Seeded property test: generated binary data, honest mean and SD, conventional rounding, never `INFEASIBLE`
- [ ] `scrutiny` agreement fixture following the pattern from 12
- [ ] Registry entry (experimental), CLI subcommand with help, TOML entry kind, one in-process CLI test
- [ ] Catalogue status for #15 updated
