# 14: A1 CI recomputation for sensitivity/specificity (after §4.4.3)

**What to build:** A researcher can enter a reported 95% CI for
sensitivity or specificity together with the 2×2 inputs, and learn
whether any standard method reproduces it from any feasible table. Wald,
Wilson and Clopper–Pearson intervals are computed from every 2×2 table
that fits the reported metrics, and the CI is flagged only if no method
on any feasible table matches. The output shows which methods were tried
and which matched. Available from Python, as a `dtacheck` subcommand and
as a TOML entry kind. Labelled experimental (DTA addition, builds on
§4.4.3).

**Blocked by:** 05 (F-to-p and p-value groundwork: SciPy, methods-tried evidence). The 2×2 reconstruction it reuses is done in 01.

**Status:** done

- [x] One module, one public function, keyword arguments; reuses the 2×2 check's feasible tables through its public function, not its internals; docs cite §4.4.3 and mark this as a DTA addition
- [x] Hand-worked examples written first as tests, arithmetic in comments
- [x] For each method (Wald, Wilson, Wilson with continuity correction, Clopper–Pearson) an example where only that method matches
- [x] CI bounds are reported values (rounding intervals); `INFEASIBLE` only if no feasible table × method gives bounds inside both intervals
- [x] No feasible 2×2 table → result says the CI could not be checked because the metrics themselves are infeasible (explanation points at the 2×2 result), not a second independent flag
- [x] At least one infeasible, feasible and not-checkable case each
- [x] Seeded property test: random table, honest CI by a random method, conventional rounding, never `INFEASIBLE`
- [x] Registry entry (experimental), CLI subcommand with help, TOML entry kind, one in-process CLI test
- [x] Catalogue status for A1 updated

## Comments

Done. `checks/sens_spec_ci.py` (`check_sens_spec_ci`, registry name
`sens-spec-ci`), tests in `tests/test_sens_spec_ci.py`, three CLI tests in
`tests/test_cli.py`.

- No book example: the book has no CIs, so every example is worked by
  hand. The Wilson, continuity-corrected Wilson and Clopper–Pearson
  examples use x = n (20/20), where each lower limit has a closed form;
  the Wald one uses 40/50. No errata.
- Decisions taken here, for review:
  - **A fourth method, Wilson with continuity correction** (R's
    `prop.test`, VassarStats), agreed with the maintainer: without it an
    honest CI from those tools would be flagged (spec story 11). The
    implementation agrees with SciPy's `binomtest(...).proportion_ci`
    (`wilson`, `wilsoncc`, `exact`) to 2e-14 for every x out of n ≤ 79;
    the property test draws its honest CIs from SciPy, not from the module.
    Agresti–Coull, Jeffreys, mid-p and bootstrap CIs are not tried, and
    the flag's explanation says so.
  - **The witness list is capped at 20**, so it cannot be "every feasible
    table". Instead each count x/n that could round (or truncate) to the
    reported metric is put to `check_two_by_two` again with the metric
    printed to more decimals than any other count out of n could round to
    (unit < 1/(10n)). That pins the count, and the 2×2 check says whether a
    table with it fits every other reported value. Public function only;
    nothing in `contingency.py` changed. A test shows a CI that fits 41/50
    being flagged once accuracy and specificity rule out TP = 41.
  - **Tables that fit only if truncated are tried too**, giving
    UNUSUAL_ROUNDING at best, so a truncated metric never turns into a CI
    flag.
  - **The metric itself is required** (sensitivity for its CI): without
    it, NOT_CHECKABLE. It keeps the candidate counts few and the evidence
    readable; a CI printed without its estimate is rare.
  - **Searching n_total**: when the metric's group size is unknown, every
    split is searched, and only counts whose CI some method gives are
    put to the 2×2 check and listed (else every split's counts would be).
    About 5 s for n_total = 1000, 1.3 s of it the 2×2 check's own search.
  - 95% only, no `level` input. A limit above 1 after reading a percent is
    an input error suggesting "%".
- The spec's user story 10 still names three methods; left as written
  (it is the history of the decision), the catalogue row and README name
  four.
- Review (standards and spec axes), fixed here: `recomputed` now shows
  the range of each limit over every table and method; `inputs_tested`
  lists every reported metric that narrowed the tables; the property test
  now asserts "never INFEASIBLE" (the spec's wording) and also draws
  proportions, n_total-only searches and an extra PPV; a negative or
  over-100% limit gets its own message; the pinned 2×2 tier is asserted,
  not assumed.
- Review, open for the maintainer:
  - With only n_total, a large n and a coarse estimate, nearly any CI fits
    some split, so FEASIBLE there tests little (ADR 0012 asks for
    NOT_CHECKABLE wherever power can vanish). No rule yet for when.
  - A sensitivity CI with n_pos alone is an input error (inherited from
    the 2×2 check, which needs both group sizes or n_total).
  - Ticket 24 (shared helpers) was merged while this was open, so this
    module's copies of `recompute`'s helpers were not folded in: `_worst`
    (the worst of several `Fit`s), the fits-to-tier cascade and
    `_interval_text`, all as in `recompute._compare`. Export them from
    `recompute` in the next refactor.
- Maintainer, after review: with only n_total, a CI that fits counts out
  of several group sizes keeps its tier and gets the note
  `fits-several-n` (the n that fit at the result's tier). Not
  NOT_CHECKABLE: ADR 0012's condition (no printed value could fail) does
  not hold, since a CI far from every count still fails.
- Maintainer, after review, also: n_pos alone, the shared helpers and the
  method/count strings are fine as they are; warning about untried
  methods and about 95% only (README) is enough; the speed is fine.
