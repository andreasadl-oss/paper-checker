# 24: Refactor: shared helpers that each check copied

**What to build:** No behaviour change. Each check copied the same small
helpers. They still agree (each checks its own minimum, and the minimums
differ on purpose: 2 for a t-test, 1 elsewhere), but every new check adds
another copy. Move each into one place,
and keep every test passing unchanged except where it imports a helper.
Found in the review of ticket 12 (GRIM), then checked by grep over the
whole tree.

**Blocked by:** none. Best done between tickets, not in the middle of one.

**Status:** needs-triage

- [ ] **Whole-number inputs.** "x must be a whole number" (rejecting bools
      and floats), usually followed by "must be at least 1", is written out
      separately in `checks/f_to_p.py` (`_df`), `checks/independent_t.py`
      (`_n`), `checks/paired_t.py`, `checks/sd_range.py` (inline),
      `checks/z_or_q.py`, `checks/regression.py`, `checks/grim.py`
      (`_whole`), `checks/one_way_anova.py` and `checks/participant_flow.py`
      (per count), plus `checks/chi_squared.py` (table cells). Make it one
      helper that takes a name and a minimum, perhaps beside `InputError`
      in `errors.py`. Keep each message's wording where a test matches it.
      `cli.py`'s `_count` parses text, which is a different job, so leave
      it.
- [ ] **Printed decimals.** `checks/sd_range.py:135` works the decimals
      out from the interval width (`len(str(unit.denominator)) - 1`).
      `Reported.decimals` now exists (ticket 12); use it, minding that
      sd-range shows percentages on the percent scale.
- [ ] **Showing a bound past the printed precision.** `sd_range.py` and
      `grim.py` each have an `_EXTRA_DECIMALS = 2` and their own way of
      rounding a value for display. One shared display helper, if the two
      can agree on rounding (sd-range rounds outwards on purpose; grim
      rounds to nearest with "≈").
- [ ] **Test rounding helpers.** The property tests' "round honestly"
      helpers are written out 12 times: `_rounded(x: float, decimals,
      mode)` in test_chi_squared, test_f_to_p, test_independent_t,
      test_odds_ratio_ci, test_one_way_anova, test_paired_t,
      test_regression and test_z_or_q; `_round_half_up(x: Fraction, ...)`
      in test_contingency, test_sd_range and test_simple_errors; and
      `_round` in test_grim. Move them into one test-support module (e.g.
      `tests/rounding.py`), with a float and an exact Fraction version.
      This touches no public seam: the spec's rule that tests call only
      public functions concerns the checks, not test utilities.
- [ ] **Sidedness wiring (from ticket 23).** Each p-reading check
      (`z_or_q`, `independent_t`, `paired_t`, `regression`, `chi_squared`)
      builds its own tail-name map and calls `one_sided_note` /
      `fits_by_tail` from `sidedness.py` the same way, and t-based checks
      split a |t| into its two signed pieces in more than one place
      (`_t_tests.narrowed_signed`, `regression._p_method`,
      `z_or_q`). Fold these into `sidedness.py` if one shape fits all
      five. See ticket 23's comments.
- [ ] **One GRIM core (from ticket 13).** `checks/grim.py` and
      `checks/grim_percentage.py` repeat the same arithmetic: the whole k
      with k/N in an `Interval` (`_has_multiple`, `_fitting`) and the tier
      order (NOT_CHECKABLE when N × unit ≥ 1, then rounded, truncated,
      infeasible). Move it into one private core that takes the printed
      value and N and returns the tier, the fitting counts, the counts that
      fit only truncated and the nearest counts, as numbers, no text. Both
      public checks keep their own inputs, declaration and display
      (`check_grim` with N = n × items, `check_grim_percentage` with N = n,
      or once per candidate n). Not `check_grim` calling the other:
      different inputs, declaration and evidence. GRIMMER and DEBIT
      (tickets 15, 16) should build on the core. Both `scrutiny` fixtures
      must pass unchanged. Decided with the maintainer: do it later, not
      inside ticket 13.
- [ ] **Fit and tier helpers (from ticket 14).** `checks/sens_spec_ci.py`
      has its own `_worst` (the worst of several `Fit`s), the
      fits-to-tier cascade and `_interval_text`, all as in
      `recompute._compare`. Export them from `recompute` and use them in
      both.
- [ ] Full suite and mypy pass, no expectations changed.

## Not in this ticket, to decide

- **CLI tests that repeat check results.** The spec (Testing Decisions,
  seam 2) says CLI tests "do not test check logic again". Several assert a
  check's evidence values (e.g. `test_sd_range_from_flags_...` asserts the
  bounds, `test_grim_from_flags_...` the nearest means). That may be fine:
  they show the evidence reaches the output. Either relax the spec's
  wording or thin the asserts down to "the field is shown". This is a
  call for the maintainer, so it is not ready for an agent.
