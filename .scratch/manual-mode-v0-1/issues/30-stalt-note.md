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

**Status:** needs-triage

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

- [ ] Criterion decided and written in the module docstring and README
- [ ] Both book examples written first as tests, arithmetic in comments,
      the first pointing to erratum 13
- [ ] One test per check that carries the note; one showing that a
      threshold p near its recomputed value gets no note
- [ ] Note counted in the run summary (ticket 21)
- [ ] Catalogue status for #11 updated; the spec's Out of Scope entry for
      #11 removed
