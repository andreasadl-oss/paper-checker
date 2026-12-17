# 29: #10 Confusing SD and SE: an SD or SE that its bounds rule out (§4.1.4)

**What to build:** A researcher can enter a mean with its spread as
printed, say whether the paper labels the spread SD or SE, and give n and
the bounds the data must lie in. They learn whether the spread, read as
labelled, is possible. For a spread labelled SE, the SD it implies is
SE × √n. If that SD is larger than any n values within the bounds can
have, the label cannot be right. Available from Python, as a `dtacheck`
subcommand (`sd-or-se`) and as a TOML entry
kind. Labelled experimental.

**Why this is deterministic after all.** The spec left #10 out as "partly
judgement-based". The book's method (§4.1.4, p. 9) is: convert SE to SD
and judge whether the SD is plausible. The plausibility judgement becomes
exact once the bounds are given, because the largest SD that n values in
[L, U] with mean m can have is known:

  SD ≤ sqrt((U − m)(m − L) × n / (n − 1))   (Bhatia–Davis, sample SD)

and it is never above the exact range-only bound `sd-range` already uses.
Where the bounds come from:
- **stated in the paper**: a scale's range (the book's example prints
  "Scores ... range from 0 ... to 72"), or eligibility limits;
- **observed**: a reported min and max;
- **declared by the user**: a bound no real sample can exceed (age in
  [0, 120]). This is the user's judgement, made explicit and shown in the
  output, like the `integer_data` and `binary_data` declarations. Without
  any bounds the check is `NOT_CHECKABLE`.

**Book example (§4.1.4, p. 8, Heydendael et al. 2003, Table 1, "Plus–minus
values are means ±SE"; checked on the rendered page):**
- PASI, cyclosporine group: 14.0 ± 6.6, n = 42, scale 0 to 72 (stated).
  As SE the SD is 6.6 × √42 = 42.77; the largest possible SD with mean 14.0
  is sqrt(58 × 14 × 42/41) = 28.84. INFEASIBLE as labelled; fits as an SD.
- PASI, methotrexate group: 13.4 ± 3.6, n = 43. As SE the SD is 23.61, below
  the bound of 28.35. FEASIBLE: the bound cannot tell here.
- Age: 41.6 ± 13.0 (n = 43) and 38.3 ± 12.4 (n = 42) give SDs of 85.25 and
  80.36, as the book computes. No bound is printed. With a declared [0, 120]
  the bounds are 57.8 and 56.6: INFEASIBLE as labelled. This reproduces the
  book's conclusion ("No sample of ages in human history has ever had an
  SD of 80 or 85!"), with the judgement made explicit as a declaration.

**Blocked by:** none (04's bound is done).

**Status:** done (in v0.1.0: blocks 18)

Decisions (2026-12-17, with the user):
- **A new check, `sd-or-se`,** not an extension of `sd-range`. The bounds
  live in one shared helper that both checks use.
- **The exact largest sample SD,** not the Bhatia–Davis formula: for n
  values in [L, U] with mean m, k values at U, n − k − 1 at L and one in
  between (whatever the mean requires), maximised over k and over the
  rounding intervals. Exact rational arithmetic, as in `sd-range`.
  Bhatia–Davis stays a cross-check in the tests (the exact maximum is
  never above it).
- **Both directions.** A spread labelled SE whose implied SD (SE × √n) is
  too large, and a spread labelled SD that is too small. The smallest SD
  exists only when min and max are *observed* (both values occur in the
  sample): the exact least sample SD with both extremes present and the
  given mean (without the mean, R / √(2(n − 1))). With stated or declared
  bounds the too-small direction is `NOT_CHECKABLE` (nothing can fail,
  ADR 0012), while the too-large direction still runs.
- **Declared bounds are allowed** (e.g. age in [0, 120]): the kind of
  bounds is an input, `observed`, `stated` (scale range, eligibility
  limits) or `declared` (the user's judgement), and is shown in the text
  output and in JSON. Without any bounds the check is `NOT_CHECKABLE`.
- **`sd-range` takes an optional mean** and uses the shared exact bound
  with it. Without a mean its results are unchanged (its existing tests
  must pass untouched).

Settled details:
- **Tier and wording.** "Impossible as an SE, possible as an SD" (or the
  reverse) is tier 1 in the numbers as printed (ADR 0003 unchanged). The
  explanation names the likely innocent cause, a mislabel, which the book
  calls "usually an honest mistake", and says whether the other reading
  fits.
- **Evidence:** the label, the implied SD (interval), the largest (and,
  with observed bounds, smallest) possible SD, the bounds and their kind,
  and whether the other label would fit.
- **Fixture source.** Heydendael et al. (2003) is the book's own example
  (ADR 0001: book examples are allowed).

- [x] The book's example written first as tests (all four rows above),
      arithmetic in comments
- [x] Mean, SD/SE and bounds read as rounding intervals; each bound taken at
      its widest over them
- [x] Shared exact-bound helper; `sd-range` takes an optional mean, its
      existing tests unchanged, new tests for the tighter bound
- [x] Too-small direction with observed min/max, one test each way;
      `NOT_CHECKABLE` for it with stated or declared bounds
- [x] At least one infeasible, feasible and not-checkable case each
- [x] Seeded property test: honest data in [L, U] (observed min/max taken
      from the data), SD or SE computed and labelled correctly,
      conventional rounding, never `INFEASIBLE`; the same for `sd-range`
      with a mean
- [x] Registry entry (experimental), CLI with help, TOML entry kind, one
      in-process CLI test
- [x] Catalogue status for #10 (and #9's note on the mean) updated; the spec's Out of Scope entry for
      #10 removed

## Comments

**2026-12-17 (agent):** Implemented. Ready for human review.

`check_sd_or_se(mean=, spread=, labelled=, n=, lower_bound=, upper_bound=,
bounds=)` in `checks/sd_or_se.py`; the bounds in `checks/_sd_bounds.py`
(`largest_variance`, `smallest_variance_with_extremes`), shared with
`sd-range`, which now takes an optional `mean`. The book's four rows are
the first tests; the exact largest SDs are 28.541 (PASI cyclosporine),
28.350 (PASI methotrexate), 57.594 and 55.875 (age, declared [0, 120]).

Decisions taken, open to review:
- Names: `labelled` ("sd" / "se"), not `label`, which is the entry label
  in TOML and on the command line; `lower_bound` / `upper_bound` as in
  `summary-order`; `bounds` is the kind.
- Stated and declared bounds are read exactly (as `summary-order` reads
  eligibility limits); observed bounds as rounding intervals.
- The too-large bound does not require the extremes to be present, even
  when observed: requiring them can only lower it, so the bound is sound
  but can be slightly loose when the mean lies within (max − min)/n of an
  end.
- The least SD over the rounding intervals is found exactly: the pairs
  (a, b) = (mean − min, max − mean) form a convex polygon, and the sum of
  squares is convex in them, so the least value is on an edge.
- Edges (a value exactly at a bound) are accepted, never flagged.
- Input errors (exit 2): bounds without their kind or the reverse, an
  unknown label or kind, a mean outside the bounds, lower above upper,
  a negative spread, mixed scales, and, with observed bounds, a mean no
  n values with both extremes present can have (n = 3, min 0, max 10,
  mean 1). That last one is an impossibility in the numbers, but not of
  the SD/SE label; like `sd-range`'s min > max it is refused, not flagged.
- Only one bound given: NOT_CHECKABLE (no spread is too large).
- The Bhatia–Davis cross-check and a brute force over k test
  `largest_variance` directly (a shared helper, the seam both checks use).
- `sd-range`'s help now lists "Optional inputs: mean": the one existing
  CLI assertion that said it had none was changed. `test_sd_range.py` is
  unchanged above the new tests.
- The spec's Out of Scope had no entry for #10 left to remove.

**2026-12-17 (agent, after review):** The standards and spec reviews
confirmed the bounds' maths (a 6,000-case random test, truncation
included, found no false flag). Fixed:
- Honest truncated values were refused as input errors: a mean outside
  the bounds (both checks) and, with observed bounds, a mean no sample
  with both extremes can have. Each is now refused only if truncation
  cannot reach it either; one that only truncation reaches is tier 2.
  The property test now also truncates.
- `sd-range` with a mean showed too high a low end (`max_sd_low`): it is
  now the least, over the mean's interval, of the largest SD at the
  narrowest range (`least_largest_variance`).
- With stated or declared bounds the explanation now says the too-small
  side was not tested (ADR 0012).
- A flag (or tier 2) whose other label fits carries the note
  `other-label-fits` (ADR 0013), so it can be counted.
- A test comment's rounding (23.279 vs the shown 23.278) and the 28.84
  (Bhatia–Davis, the ticket's figure) vs 28.541 (exact) explained;
  `math.ceil`; `round_sqrt` moved into `tests/rounding.py`.
Not changed:
- Stated and declared bounds stay exact (a scale's "0 to 72" has no
  rounding slack); this narrows the ticket's "bounds read as rounding
  intervals" to observed bounds. Decided with the user (2026-12-17):
  they stay exact.
- Open interval ends (truncation) are compared as closed: an exact edge
  is tier 2, not 1. Lenient, so never a false flag.
- The labels and kinds are written out in both the module and the
  registry, as other checks' choices are.
