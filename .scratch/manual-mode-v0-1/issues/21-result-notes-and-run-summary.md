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

**Status:** done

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

- [x] Decide the shape (field vs tier; note codes): a `notes` field, done in 23
- [x] `one-sided-not-stated` set by chi-squared, independent-t, paired-t (23)
- [x] `bound-not-exact` on one-way-anova above 12 groups (replacing or
      alongside the explanation's sentence)
- [x] `p-set-aside` on chi-squared when an r×c p is set aside (after
      ticket 20: only above its size cap)
- [x] Run summary in text and JSON
- [x] The run summary counts results by note code, every code that occurs
      (e.g. `one-sided-not-stated`, `fits-opposite-direction`,
      `fits-several-n`), not a fixed list, so a FEASIBLE
      result that carries a note is not lost among the rest (see the
      2026-12-16 comment)
- [x] Tests: one per note code, through the public functions; CLI test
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

**2026-12-16 (blind spot, decided with the user):** With no sidedness
entered, a p printed at half its two-sided value fits the one-sided
reading. It passes as FEASIBLE with only the `one-sided-not-stated` note,
so a reader who looks only at flags, or a thesis count of flags, misses
a real reporting error that makes the result look stronger. (A doubled p
fits neither reading and is still flagged.) Reading p as two-sided by
default would catch it, but would undo ticket 23's choice to follow the
book. Decided: keep the book's reading and have the run summary count
notes by code, as in the item above.

**2026-12-17 (triage):** Ready for an agent. Everything open is settled
above: two more note codes on 23's field, and a run summary (counts per
tier, NOT_CHECKABLE, and results per note code, at the end of `run` text
output and as a `summary` object in JSON, an added field, so no
schema-version bump). Exit codes do not change. Order with ticket 20 does
not matter; see its triage comment for the `p-set-aside` wiring. Ticket 18
(v0.1.0 README) should land after this, or its README goes stale.

**2026-12-17 (done):** `bound-not-exact` (one-way-anova above 12 groups,
on a result that is not a flag, since a flag still holds) and
`p-set-aside` (r×c chi-squared, whenever a p is set aside, the
NOT_CHECKABLE case included) are notes; their sentences moved out of the
explanations. `dtacheck run` ends with a summary block before the
framing: results per tier (every tier, zeros included) and per note code
with the entries' labels; JSON has `summary` = `{results, tiers, notes}`
(note counts by code, only codes that occur). Single-check commands get
no summary. Schema version stays 1.

**2026-12-17 (review, decided with the user):** Notes are carried whatever
the tier, a flag included, so findings stay visible later (ADR 0013).
`bound-not-exact` now goes on every result above 12 groups, and
`one-sided-not-stated` no longer drops off a result flagged on another
value (`one_sided_note` lost its tier argument). Note texts say what to do;
the r×c Fisher caveat is said once, in the note.
