# 15: #8 GRIMMER (§4.6)

**What to build:** A researcher can enter a mean, SD and n for
integer-valued data (with the number of items) and learn whether the SD
is possible, not only the mean. As with GRIM, it refuses to run unless
the data are declared integer-valued. Available from Python, as a
`dtacheck` subcommand and as a TOML entry kind. Labelled experimental.

**Blocked by:** 12 (GRIM and `scrutiny` fixtures).

**Status:** done

- [x] One module, one public function, keyword arguments; integer-data declaration required; cites Heathers 2025 §4.6
- [ ] Book's worked examples and the original GRIMMER paper's examples written first as tests, arithmetic in comments (book: done; original paper: not reachable from this environment, see Comments)
- [x] Mean passes GRIM first; SD tested over its rounding interval with exact arithmetic; exact halves never flag; truncation-only fit gives `UNUSUAL_ROUNDING`
- [x] Missing declaration → `NOT_CHECKABLE` with explanation
- [x] At least one infeasible, feasible, not-checkable and unusual-rounding case each
- [x] Seeded property test: generated integer data, honest mean and SD, conventional rounding, never `INFEASIBLE`
- [x] `scrutiny` agreement fixture following the pattern from 12; any known bug in the published variant that we deliberately do not reproduce is documented with an example
- [x] Registry entry (experimental), CLI subcommand with help, TOML entry kind, one in-process CLI test
- [x] Catalogue status for #8 updated

## Comments

Done. `checks/grimmer.py`, `tests/test_grimmer.py`,
`tests/test_grimmer_scrutiny.py` with `tests/fixtures/scrutiny/grimmer.{R,csv}`,
registry entry `grimmer` (CLI subcommand and TOML kind), CLI tests.

- The original GRIMMER paper (Anaya 2016) could not be fetched from this
  environment (peerj.com is not reachable), so its examples are not tests
  yet. The book's example and `scrutiny`'s own example (3.6, 0.2, n = 11)
  are.
- Beyond the book's integer and parity tests, the check follows `scrutiny`
  1.0.0 in requiring the least sum of squares that n whole numbers with the
  sum can have, and, for n ≤ 4, one they reach. Both are sound: honest data
  always satisfy them.
- The published variant with known bugs is `scrutiny` ≤ 0.6.1 (checked
  against 0.6.1 itself): it tries only `round(mean × n × items)` and flags
  honest data through its parity test; it also lacks the two tests above.
  Documented with examples in `tests/test_grimmer.py`.
- Tier 2 covers the mean rounded and the SD truncated (and the reverse);
  `scrutiny`'s `rounding` applies to both, so the fixture gets those
  readings by pinning each whole sum with an exact 10-decimal mean.
