# 15: #8 GRIMMER (§4.6)

**What to build:** A researcher can enter a mean, SD and n for
integer-valued data (with the number of items) and learn whether the SD
is possible, not only the mean. As with GRIM, it refuses to run unless
the data are declared integer-valued. Available from Python, as a
`dtacheck` subcommand and as a TOML entry kind. Labelled experimental.

**Blocked by:** 12 (GRIM and `scrutiny` fixtures).

**Status:** ready-for-agent

- [ ] One module, one public function, keyword arguments; integer-data declaration required; cites Heathers 2025 §4.6
- [ ] Book's worked examples and the original GRIMMER paper's examples written first as tests, arithmetic in comments
- [ ] Mean passes GRIM first; SD tested over its rounding interval with exact arithmetic; exact halves never flag; truncation-only fit gives `UNUSUAL_ROUNDING`
- [ ] Missing declaration → `NOT_CHECKABLE` with explanation
- [ ] At least one infeasible, feasible, not-checkable and unusual-rounding case each
- [ ] Seeded property test: generated integer data, honest mean and SD, conventional rounding, never `INFEASIBLE`
- [ ] `scrutiny` agreement fixture following the pattern from 12; any known bug in the published variant that we deliberately do not reproduce is documented with an example
- [ ] Registry entry (experimental), CLI subcommand with help, TOML entry kind, one in-process CLI test
- [ ] Catalogue status for #8 updated
