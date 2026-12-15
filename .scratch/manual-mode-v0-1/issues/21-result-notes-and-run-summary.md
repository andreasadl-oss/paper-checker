# 21: Notes on results (soft caveats) and a run summary

**What to build:** Two related gaps, raised by the user while reviewing
ticket 09:

1. **Soft caveats with no place to go.** Some results are not flags, but
   a reader should know about them:
   - *Undisclosed one-sided test:* the values fit only if the p is
     one-sided (χ² halved, Fisher's smaller tail, a one-sided t-test).
     This is legitimate if the paper says so, but questionable if it does
     not. Today `chi-squared`, `independent-t` and `paired-t` accept it
     silently as FEASIBLE; only the `matched` list shows it.
   - *Weaker check:* one-way-anova above 12 groups uses a loose bound, so
     an F or p that is really too large may pass (ticket 19). Today this
     is a sentence in the explanation.
   - *Set aside:* chi-squared sets aside an r×c p that Pearson does not
     reproduce (ticket 20). Today this is a sentence in the explanation.
2. **No overview of what could not be checked.** `dtacheck run` prints
   each entry but no count of tiers, NOT_CHECKABLE results or caveats.
   The thesis needs these counts anyway ("applicability" in GLOSSARY.md).

**Blocked by:** none.

**Status:** needs-triage (unblocked: 23 is done)

Questions to settle (this touches ADR 0003, and ticket 19's decision of
"no separate warnings field"):
- A caveat is not a tier: it does not change whether the numbers can all
  be true, so it should not count towards prevalence (ADR 0003). Proposal:
  a structured `notes` field on `CheckResult` (a tuple of short codes with
  text, e.g. `one-sided-only`, `bound-not-exact`, `p-set-aside`), shown in
  text and JSON. Is a new field right, or a new tier (which reopens ADR
  0003)?
- When is "one-sided only" a note? Only when no two-sided method fits.
  Should the user be able to declare "the paper says one-sided", to
  silence it? (That mirrors the declarations GRIM and percentage-sum use.)
- Run summary: counts per tier, NOT_CHECKABLE and per note code, at the
  end of `run` text output and as a `summary` object in JSON (an added
  field, so no schema-version bump).

- [ ] Decide the shape (field vs tier; note codes)
- [ ] `notes` on the result, set by chi-squared, independent-t, paired-t
      (one-sided only), one-way-anova (> 12 groups), chi-squared (p set aside)
- [ ] Run summary in text and JSON
- [ ] Tests: one per note code, through the public functions; CLI test
      for the summary

## Comments

**2026-12-15 (decided with the user, ticket 11 review):** The shape is
settled: a `notes` field, not a tier. That field and the one-sided caveat
(with a user-declared sidedness: not given, two-sided, one-sided,
greater/less) move to ticket 23, for every implemented check. What stays
here: the other notes (`bound-not-exact` for one-way-anova above 12
groups, `p-set-aside` for r×c chi-squared) on top of ticket 23's field,
and the run summary.

**Blocked by:** 23.

**2026-12-15 (ticket 23 done):** The shape is in place: `CheckResult.notes`,
a tuple of `Note(code, text)` (`dtacheck.result`), shown as "note: …" lines
under the explanation and as `notes` (a list of `{code, text}`) in JSON;
no schema-version bump. The first code is `one-sided-not-stated`, set
through `dtacheck.sidedness.one_sided_note`. What is left here:
`bound-not-exact` (one-way-anova above 12 groups), `p-set-aside` (r×c
chi-squared), and the run summary (which can count notes by code).
