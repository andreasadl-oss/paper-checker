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

**Status:** needs-triage (in v0.1.0: blocks 18; decided with the user 2026-12-17)

Questions to settle:
- **One new check or several?** Proposal: one check, `statistic-to-p`,
  for t(df), χ²(df) and r(df), so that each statistic has one obvious
  home. F, Z and Q stay in `f-to-p` and `z-or-q` (no duplicate
  logic). Alternative: extend `z-or-q` into the general check and keep
  `f-to-p` as is.
- **APA text as an input form.** Parsing one result string the user pastes
  (`--text "t(28) = 2.20, p = .036"`, or `text = "..."` in TOML) and
  dispatching to the right check is deterministic and small. Parsing whole
  PDFs stays out (that is the pipeline, ADR 0002). Is the string form
  worth having in manual mode, or are flags enough?
- **Sidedness.** Follows ticket 23: t and r one-sided when allowed (sign
  gives the direction), χ² upper tail only.
- **r.** t = r √df / √(1 − r²), with df = n − 2. The printed r is an
  interval, so t and p are intervals too. |r| ≥ 1 is an input error.
- **Agreement with R `statcheck`.** As with `scrutiny`: generate inputs
  and `statcheck`'s verdicts offline in R, commit them with the script,
  and compare in the tests (no R at test time). Where we differ on
  purpose (statcheck treats a printed p as a point and uses its own
  rounding rule; we use closed rounding intervals and `ReportedP`), the
  difference is documented and only ever in the direction of fewer flags.

- [ ] Shape decided (one check or extending `z-or-q`; string input or not)
- [ ] Hand-worked examples written first as tests, arithmetic in comments
      (the book's §4.3 has no worked numbers, only StatCheck's screenshot)
- [ ] t, χ² and r each: one infeasible, one feasible, one not-checkable case
- [ ] Seeded property test: honest statistic and p, conventional rounding,
      never `INFEASIBLE`
- [ ] `statcheck` agreement fixture (stored values, R script committed)
- [ ] Registry entry (experimental), CLI subcommand with help, TOML entry
      kind, one in-process CLI test
- [ ] Catalogue status for #16 updated; the spec's Out of Scope entry for
      #16 removed
