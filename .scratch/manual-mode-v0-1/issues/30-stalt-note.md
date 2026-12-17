# 30: #11 STALT as a note: a threshold p that hides a far smaller one (§4.7.1)

**What to build:** When a paper prints p as a threshold ("p < .05",
"p < .001") and the p recomputed from the paper's own numbers lies far
below it, every recomputation check says so with a note,
`p-far-below-threshold`, giving the recomputed range and how many orders
of magnitude below the threshold it lies. The result's tier does not
change. The run summary counts the note (ticket 21).

**Why a note and not a tier.** The spec left #11 out because "imprecise
but not impossible, so no tier fits it". That is still true, and ADR 0003
stays as it is: "p < .05" with a true p of 1e-48 is a true statement. But
since ticket 23 there is a place for a caveat that is not a tier: the
`notes` field. The book itself says STALT is "barely a technique, more of
an observation about recalculated test statistics" and needs "a good deal
of subjective judgment" (p. 30). A note reports the observation and
leaves the judgement to the reader. The checks already compute the
recomputed p, so the cost is small.

**Book examples (checked on the rendered pages):**
- p. 30, invented: Group A 5.5 (2.1), n = 125; Group B 10.1 (1.9),
  n = 131; "p<0.05". Recomputed t = 18.39 (Student), two-sided p = 1.3e-48.
  The book prints t = 18.79, p ≈ 3e-50: erratum 13 in
  `docs/book-errata.md`.
- p. 31, Mohammadi et al. (2021) via Manouchehri et al. (2024): 16.17
  (5.14) against 9.98 (3.50), both n = 66, "p < 0.001". Recomputed t = 8.09,
  p = 3.7e-13 (Student, as the book's code; Welch, df ≈ 115, gives 7.1e-13).

**Blocked by:** 21 (run summary that counts notes). Notes field itself
is done (23).

**Status:** ready-for-agent (blocked by 21)

Questions to settle:
- **When does the note fire?** Any rule is a choice, so it must be stated
  and settable:
  - *Next threshold down:* the recomputed p lies wholly below the next
    conventional threshold (printed "< .05" but p < .001 throughout).
    Objective, but misses the book's second example: "< .001" is already
    the lowest conventional threshold.
  - *Orders of magnitude:* the recomputed upper end is below threshold ×
    10^-k. Catches both examples with k around 6. k is arbitrary.
  - *Always report, never note:* add the gap to the evidence only. Cheapest,
    but a FEASIBLE result is then easy to miss, which is what ticket 21's
    summary is for.
  Proposal: orders of magnitude, default k set from the pilot, overridable
  per run; the evidence always carries the gap.
- **Which checks.** Every check that recomputes p: `independent-t`,
  `paired-t`, `one-way-anova`, `chi-squared`, `f-to-p`, `z-or-q`,
  `regression`, and ticket 28's. The note is computed in one shared place
  (`recompute.py`), not copied (ticket 24).
- **Rounding.** The recomputed p is an interval over the printed inputs.
  The note fires only if the *whole* interval is below the cut, so rounding
  never produces it.
- **Read the preprint first.** Heathers and Meyerowitz-Katz (2024) define
  STALT. If they give a criterion, use theirs (or say why not).
- **Fixture source.** Both examples come from the book (ADR 0001).

- [x] Criterion decided (see the 2026-12-17 triage comment)
- [ ] Criterion written in the module docstring and README, saying it is
      a convention, not from the book or the preprint
- [ ] Fires when the p is printed as a threshold claim (`<`, `≤`, and
      `= .000`, read as below .0005) and, for every method the result
      lists as fitting, the whole recomputed interval lies below
      threshold × 10^-k; default k = 6
- [ ] k settable per run: a CLI option on every check that carries the
      note and on `run`, and a top-level key in the TOML file
- [ ] The evidence always carries the gap (recomputed range, orders of
      magnitude below the threshold), whether or not the note fires
- [ ] No note on an INFEASIBLE result: no method fits, so there is no
      recomputed p to compare
- [ ] Both book examples written first as tests, arithmetic in comments,
      the first pointing to erratum 13
- [ ] One test per check that carries the note; one showing that a
      threshold p near its recomputed value gets no note
- [ ] Note counted in the run summary (ticket 21)
- [ ] Catalogue status for #11 updated; the spec's Out of Scope entry for
      #11 removed

## Comments

**2026-12-17 (triage, decided with the user):** Orders of magnitude, with
default k = 6, settable per run. Neither the book (§4.7.1: "a good deal of
subjective judgment") nor, as far as could be checked, the preprint gives
a cut-off. The preprint could not be read from this environment: it is
OSF 10.17605/OSF.IO/2SP5B, per a search summary that says it has no
numeric criterion. Ian Hussey's "STALT-check" post (mmmdata.io, July 2025)
tries to estimate one but was not reachable either; read both when
network allows and revisit k. "Set k from the pilot" stays as a later
revisit, not a blocker: the pilot needs the pipeline. k = 6 catches both
book examples: example 1 is about 46 orders of magnitude below .05, and
example 2 about 9 below .001 (Student 3.7e-13, Welch 7.1e-13; both fit, both
below 1e-9). At "< .05", k = 6 puts the cut at 5e-8.

Known limit, to state in the README: a tiny p is often honest in a large
study with a real effect. The note says the threshold hides a far smaller
p, not that the p is suspicious; the book's concern in example 2 is the
effect's size for that n and setting. An effect size in the note (the
book's "logical addition (b)") is left out: it differs per test.

**2026-12-17 (from ticket 21's review):** ADR 0013 now says a note is
carried whatever the tier, a flag included, whenever its condition holds.
"No note on an INFEASIBLE result" above should be read as following from
the condition (no fitting method, no recomputed p), not as a tier rule.
Where a flag rests on another value and the p's methods still fit (e.g.
chi-squared, whose χ² and p are matched separately), the note should fire.
