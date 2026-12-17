# 29: #10 Confusing SD and SE: an SD or SE that its bounds rule out (§4.1.4)

**What to build:** A researcher can enter a mean with its spread as
printed, say whether the paper labels the spread SD or SE, and give n and
the bounds the data must lie in. They learn whether the spread, read as
labelled, is possible. For a spread labelled SE, the SD it implies is
SE × √n. If that SD is larger than any n values within the bounds can
have, the label cannot be right. Available from Python, as a `dtacheck`
subcommand (or an extension of `sd-range`, see below) and as a TOML entry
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

**Status:** needs-triage (in v0.1.0: blocks 18; decided with the user 2026-12-17)

Questions to settle:
- **New check or an extension of `sd-range`?** It is the same bound. Proposal:
  extend `sd-range` with an optional mean (tighter bound, also useful
  without any SE question), an `se` label (convert before testing) and a
  bounds kind (observed / stated / declared). Then #10 and #9 share one
  module, and the catalogue points both to it. A separate `sd-or-se` check
  would be easier to find in `dtacheck list`.
- **Exact or upper bound?** Bhatia–Davis is attained only when every value
  can sit at L or U. For small n the exact maximum (k values at U, the
  rest at L, one value in between) is a little lower. An upper bound never
  gives a false flag; the exact maximum flags a little more. `sd-range`
  chose exact; match it?
- **The other direction (an SE printed as SD).** Only *observed* min and
  max force a smallest SD (both values are in the sample: SD ≥
  R / sqrt(2(n − 1)), tighter with the mean). Stated or declared bounds
  force nothing. Ticket 04 left this out as "a separate check". In scope
  here, or later?
- **Tier and wording.** "Impossible as an SE, possible as an SD" is a
  tier-1 inconsistency in the numbers as printed (ADR 0003 unchanged).
  The usual innocent explanation is a mislabel, and the book stresses it is
  "usually an honest mistake". The explanation should say so, beyond the
  standard framing wording.
- **Fixture source.** Heydendael et al. (2003) is the book's own example
  (ADR 0001: book examples are allowed).

- [ ] Shape decided (extension or new check; exact or upper bound; reverse direction)
- [ ] The book's example written first as tests (all four rows above),
      arithmetic in comments
- [ ] Mean, SD/SE and bounds read as rounding intervals; the bound taken at
      its widest over them
- [ ] At least one infeasible, feasible and not-checkable case each
- [ ] Seeded property test: honest data in [L, U], SD or SE computed and
      labelled correctly, conventional rounding, never `INFEASIBLE`
- [ ] Registry entry (experimental), CLI with help, TOML entry kind, one
      in-process CLI test
- [ ] Catalogue status for #10 updated; the spec's Out of Scope entry for
      #10 removed
