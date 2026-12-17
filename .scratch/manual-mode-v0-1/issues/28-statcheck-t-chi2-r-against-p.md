# 28: #16 StatCheck-style results: t, χ² and r against p, and an APA result as input (§4.3)

**What to build:** A researcher can enter a test statistic with its
degrees of freedom and a reported p, as a paper prints it without the
underlying data ("t(28) = 2.20, p = .036", "χ²(2) = 7.81, p = .020",
"r(48) = .31, p = .03"), and learn whether they agree. StatCheck covers
t, F, χ², Z, Q (the book, §4.3) and r (the R package). Available from
Python, as a `dtacheck` subcommand and as a TOML entry kind. Labelled
experimental.

**Why the spec's reason for leaving #16 out does not hold.** The spec says
StatCheck's recalculation "is covered by #5, #6, #12, #13 and #18". It is
only partly covered:

| StatCheck statistic | Covered today? |
|---|---|
| F(df1, df2) | yes: `f-to-p` |
| Z, Q(df) | yes: `z-or-q` |
| t(df) with no means or SDs | only through `regression` (statistic, p, df), which also tries t² and B/OR readings, so it is more lenient than a plain t-to-p check and its wording is about regression rows |
| χ²(df) with no table of counts | **no**: `chi-squared` needs the counts |
| r(df) | **no** |

A bare "χ²(1) = 3.2, p = .02" is common in medical papers, and the counts
are often not given. This is the deterministic part of #16, and it is
cheap: the recomputation machinery (`recompute.py`, `ReportedP`, intervals
over the printed statistic) is already there.

**Blocked by:** none (05's groundwork is done). Best after 21 if the
one-sided note is to show in the run summary.

**Status:** done (in v0.1.0: blocks 18)

Decisions (2026-12-17, with the user):
- **One new check, `statistic-to-p`,** for t(df), χ²(df) and r(df). F, Z
  and Q stay in `f-to-p` and `z-or-q`, unchanged. Shared logic goes
  through `recompute.py`, not copies (ticket 24).
- **Flags and TOML fields only.** No pasted APA string in v0.1.0 (the
  parser would be manual-mode-only surface; the pipeline extracts with an
  LLM, ADR 0002). It can be a later ticket.
- **An R `statcheck` agreement fixture,** as for `scrutiny`
  (`tests/fixtures/statcheck/<name>.R` and `.csv`, see
  `docs/scrutiny-fixtures.md` for the pattern; R never needed at test
  time). Where we differ on purpose (closed rounding intervals, `ReportedP`
  claims such as "< .001", one-sided readings), the difference is
  documented and only ever means fewer flags. Generating it needs R, which
  this container may not have: if so, commit the script and ask the user
  to run it.

Settled details:
- **Sidedness** follows ticket 23: t and r one- or two-sided (the sign gives
  the direction), χ² upper tail only.
- **r:** t = r √df / √(1 − r²), df = n − 2. The printed r is an interval, so
  t and p are too. |r| ≥ 1 is an input error.
- **Inputs:** the statistic (as printed), df (whole number ≥ 1), p (as
  printed). Without p the result is `NOT_CHECKABLE`.

- [x] Hand-worked examples written first as tests, arithmetic in comments
      (the book's §4.3 has no worked numbers, only StatCheck's screenshot)
- [x] t, χ² and r each: one infeasible, one feasible, one not-checkable case
- [x] Seeded property test: honest statistic and p, conventional rounding,
      never `INFEASIBLE`
- [x] `statcheck` agreement fixture (stored values, R script committed; differences documented)
- [x] Registry entry (experimental), CLI subcommand with help, TOML entry
      kind, one in-process CLI test
- [x] Catalogue status for #16 updated; the spec's Out of Scope entry for
      #16 removed

## Comments

**2026-12-17 (agent):** Implemented. Ready for human review.

`check_statistic_to_p(t=, chi2=, r=, df=, p=, sidedness=)` in
`checks/statistic_to_p.py`, registry entry `statistic-to-p` (experimental),
CLI subcommand and TOML kind from the registry. Shared logic moved into
`recompute.py` (`upper_tail`, `untested_p`, `explained`) and `sidedness.py`
(`printed_p_method`: a printed signed statistic's p under one reading),
and `f-to-p` and `z-or-q` now use them (no behaviour change, their tests
unchanged). The property tests' p helpers that `test_z_or_q.py` held are
in `tests/honest_p.py`, shared with the new tests.

Decisions taken, open to review:
- **r's sign is its direction.** A correlation is printed with its sign,
  so an r without a minus is positive ("greater" = positive correlation).
  A t without a minus may be |t| (as Z in `z-or-q`), so it leaves the
  direction open. Treating an unsigned r as |r| would only ever remove
  flags, and only for a stated direction.
- **|r| ≥ 1 is an input error** (as settled), also "1.00", which an honest
  r of .996 could print as. An r interval that reaches ±1 under
  truncation (".99" read as [.99, 1.00)) is read as t = ±infinity.
- **df without a statistic** is NOT_CHECKABLE (nothing to test), as
  `z-or-q`; a statistic without df is an input error.
- **The book's rows** (§4.3 p. 20, statcheck's screenshot) are Welch t with
  fractional df (t(2516.78) = 13.974). df is a whole number here, so they
  are tests with df rounded down (all fit "< .001" at any df that large).
- **statcheck fixture.** statcheck 1.6.1 via its public `statcheck()` on
  APA strings, 1,204 rows (the book's four and invented ones), asked
  two- and one-tailed with `pZeroError = FALSE` and with its defaults. The
  test compares each reading (two-sided, one-sided, χ² upper tail) with
  statcheck's: all agree except a statistic printed as 0, where statcheck
  reads |0 ± half a unit| and misses the values between (there we are
  only ever more lenient, asserted). `error_default` differs only on
  "= .000" rows (asserted). R was installed in the container, so the
  fixture is generated, not left for the user.

Found, not changed (pre-existing, shared by every p-reading check):
- **`one_sided_note` counts truncated fits.** When the two-sided reading
  fits only if truncated and the one-sided one fits as rounded, the tier
  is FEASIBLE (from the one-sided reading) and there is no
  `one-sided-not-stated` note, because a two-sided reading is in
  `matched`. Ticket 23's rule as written ("no note when a two-sided
  reading fits") allows it, but the FEASIBLE then rests on an unstated
  one-sided test with no caveat. 16 of the 1,204 fixture rows are like
  this (e.g. t(8) = -3.00, p = .01). A call for the maintainer.
- **Fractional df.** Welch t (and statcheck) print fractional df; a whole
  df means rounding it by hand. Reading t(386.25) as df in [386, 387]
  would be exact and only ever more lenient. A later ticket, if wanted.

**2026-12-17 (agent, after review):** The standards and spec reviews
found nothing missing. Fixed: the per-reading p text that `z-or-q` and
`statistic-to-p` each built is one helper (`sidedness.readings_text`);
the r one-sided test asserts that only that reading matches; the
catalogue says 1,169 rows agree exactly and the 35 with a statistic
printed as 0 are never stricter; the statcheck test says how it was
checked to fail and that tier 2 is tested by hand (statcheck has no
truncation); the spec keeps "parsing papers" in Out of Scope. Left as
judgement calls: the statistic kind switched on in a few places in
`statistic_to_p.py`, and `printed_p_method`'s two r-only options. Open
for the maintainer: the note without a truncated two-sided fit (above),
and that ticket 23 both says a sidedness without a p "is not an error"
and refuses `greater` with χ²/Q (here, as in `z-or-q`, it is refused).

**2026-12-17 (agent):** The user decided the note may fire when the
two-sided reading fits only if truncated: done for every p-reading check
(see ticket 23's comments). Merged into main.
