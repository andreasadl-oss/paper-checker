# 16: #15 DEBIT (§6.1)

**What to build:** A researcher can enter the mean and SD of a binary
variable with n and learn whether they are compatible. The check runs
only when the variable is declared binary. Available from Python, as a
`dtacheck` subcommand and as a TOML entry kind. Labelled experimental.

**Blocked by:** 12 (GRIM and `scrutiny` fixtures).

**Status:** done

- [x] One module, one public function, keyword arguments; binary declaration required; cites Heathers 2025 §6.1
- [x] Book's worked examples written first as tests, arithmetic in comments
- [x] Mean and SD treated as rounding intervals; the SD is checked under both the n and the n − 1 formulas; `INFEASIBLE` only if no proportion and formula fits
- [x] Missing declaration → `NOT_CHECKABLE` with explanation
- [x] At least one infeasible, feasible, not-checkable and unusual-rounding case each; an example where only the n − 1 formula fits and one where only the n formula fits
- [x] Seeded property test: generated binary data, honest mean and SD, conventional rounding, never `INFEASIBLE`
- [x] `scrutiny` agreement fixture following the pattern from 12
- [x] Registry entry (experimental), CLI subcommand with help, TOML entry kind, one in-process CLI test
- [x] Catalogue status for #15 updated

## Comments

Done. `checks/debit.py` (`check_debit`), `tests/test_debit.py`,
`tests/test_debit_scrutiny.py` with `tests/fixtures/scrutiny/debit.{R,csv}`,
registry entry `debit` (CLI subcommand and TOML kind), CLI tests.

- The mean is read as a whole count of ones out of n (GRIM on the mean), as
  in `scrutiny` 1.0.0's `formula = "exact"`; the book's own formula treats
  the mean as continuous. At the book's n (2988, two decimals) the two agree.
- `formulas` in the evidence says which SD denominators fit. Neither
  formula is preferred, and a fit only with n is not a note: papers rarely
  say which they print.
- Never NOT_CHECKABLE with the declaration: the SD can always fail (an SD
  above √(n / (4(n − 1))) never fits). Recorded in ADR 0012.
- Book examples: all of Regnerus (2012) Table 1 (p. 40) and Figure 9
  (p. 41, scrutiny's `pigs3`, n = 1683), checked against the rendered
  pages. The table is titled "Weighted summary statistics", which DEBIT's
  declaration excludes; the book's flag (SD .75) holds for any weights
  that leave two or more effective participants (comment in the test).
  Possible erratum 12: Figure 9's x axis says "Ratio of n1/n2" but plots
  the mean.
- `scrutiny` 1.0.0 agrees on all 961 fixture rows, tiers and formulas.
- GRIMMER's exact square-root display moved to `display.root_text`, shared
  by both checks.
