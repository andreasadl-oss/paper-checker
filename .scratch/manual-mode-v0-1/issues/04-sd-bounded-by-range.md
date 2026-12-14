# 04: #9 SD bounded by range (§4.1.5)

**What to build:** A researcher can enter an SD, min, max and n and learn
whether the SD is larger than the largest sample SD any dataset with that
min, max and n could have. The bound is exact (largest possible sample SD,
including the n − 1 correction), not the "half the range" rule of thumb.
Every rounded input is treated as an interval. Available from Python, as
a `dtacheck` subcommand and as a TOML entry kind. Labelled experimental.

**Blocked by:** 01 (tracer bullet).

**Status:** done

- [x] One module, one public function, keyword arguments, reported values as reported-value objects, n as integer; module, docs and tests cite Heathers 2025 §4.1.5
- [x] Book's worked examples written first as tests, arithmetic in comments (including a case where "half the range" would wrongly flag but the exact bound does not)
- [x] Exact rational arithmetic for the bound; widest min/max and smallest SD within their rounding intervals are used before flagging
- [x] `INFEASIBLE` only if the smallest SD consistent with its rounding still exceeds the largest achievable bound; truncation-only fit gives `UNUSUAL_ROUNDING`
- [x] Evidence shows the maximum achievable SD range next to the reported SD
- [x] n < 2 or min > max → `NOT_CHECKABLE` or input error with explanation (decide, document, test)
- [x] At least one infeasible, feasible and not-checkable case each
- [x] Seeded property test: SDs of real generated datasets, conventionally rounded, never `INFEASIBLE`
- [x] Registry entry (experimental), CLI subcommand with help, TOML entry kind, one in-process CLI test
- [x] Catalogue status for #9 updated

## Comments

**2026-12-14 (agent):** Implemented. Ready for human review.

Tests start from the book's §4.1.5 example (Zenodo PDF): min 10, max 20,
n = 20. Ten 10s and ten 20s give variance 500/19 = 26.316 and SD 5.130. The
general bound is c(n) · R², with c(n) = ⌊n/2⌋⌈n/2⌉ / (n(n − 1)), so the
largest SD is sqrt(c(n)) · R. The "half the range" case is min "10.00",
max "20.00", SD "5.13", which is feasible (exact bound 5.135 at the widest
range). A mutation test, with the bound replaced by R/2, fails 7 tests,
including the seeded property test.

Decisions taken, open to review:
- Name: `sd-range` (`check_sd_range(sd=, minimum=, maximum=, n=)`); all
  four inputs are required.
- n = 1 → `NOT_CHECKABLE` (a sample SD does not exist). n < 1, n not a
  whole number, a negative SD, and a minimum whose rounding interval lies
  wholly above the maximum's are input errors (exit 2). The min > max message points to
  `summary-order`, which is the check for a paper that really prints them
  so.
- Percent: the bound scales with the data, so "6.5%", "10%", "20%" works.
  Mixing percent and plain values is an input error. Evidence is shown in
  percent when the SD was printed with one.
- Comparisons are between squares in exact rationals. The bound is shown
  to two decimals beyond the SD's printed precision, rounded outwards
  (`max_sd_low` down, `max_sd_high` up).
- Evidence: `reported_sd`, `smallest_sd`, `widest_range`, `max_sd_low`,
  `max_sd_high`. The max-SD range is what the bound can be as the true
  min and max vary within their rounding intervals.
- Tier 2 arises only through the min or max: truncating a positive SD never
  lowers it.
- Not done: an SD that is too *small* for the range (a range > 0 forces
  SD ≥ R / sqrt(2(n − 1))). That is a separate check, not in this ticket.
- Shared change: `_decimal` moved from `simple_errors.py` into
  `reported.py` as `decimal_text`. The CLI no longer prints
  "Optional inputs: ." for a check with none.

**2026-12-14 (agent, after review):** The standards review found no hard
breach. The spec review confirmed the bound by enumerating every corner
for n = 2..8, and confirmed the soundness argument. Fixed: min > max was
judged on the printed values, which refused honest mixed-precision pairs
("10.0" and "9.97"). It is now refused only when the rounding intervals
cannot overlap. The property test now rounds min and max at independent
precisions, and a test covers the mixed-precision case. Renamed `_c` and
`conv` and made `_fits` take keyword arguments. Not changed:
- The formatting tail is duplicated between `_sqrt_text` and
  `decimal_text`, and `_round_half_up` exists twice in the tests.
- The text "between X and Y, below the reported SD (at least S)" can show
  Y equal to S, because Y is rounded up for display.
- The `if optional:` CLI fix stays in, with its test.
