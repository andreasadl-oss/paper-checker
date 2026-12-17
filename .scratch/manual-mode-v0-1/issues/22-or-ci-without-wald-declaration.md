# 22: Odds-ratio CI check without a Wald declaration

**What to build:** Since ticket 10, `odds-ratio-ci` runs only when the user
declares the CI is a Wald CI (`wald`). Without it the check is
`NOT_CHECKABLE`, because a profile-likelihood CI (R's `confint` on a
`glm`), an exact or a mid-p CI is not symmetric on the log scale, and an
honest one would otherwise be flagged. Example: OR 2.10 (1.18 to 3.95),
whose geometric midpoint is 2.159, not 2.10.

The cost is coverage: papers often do not say which CI they report, so the
check may seldom run (the pilot will measure how often), and in the
pipeline the declaration has to come from the extraction step.

Ways to get coverage back, to be decided in triage:
- **Bounded asymmetry.** A profile or exact CI still contains the
  estimate. Is its asymmetry on the log scale bounded by something
  printed (CI width, n)? If a bound can be proved (not just simulated),
  the check could flag only rows beyond it, without the declaration. Not
  known yet whether such a bound exists.
- **Infer Wald from the paper.** Methods that name Stata, SPSS or SAS's
  default output, or a CI given as B ± 1.96 SE, make Wald near certain.
  This belongs to extraction, not to the check.
- **Cross-check with the regression row.** With B and SE, a Wald CI is
  exp(B ± z SE) for some z. If the CI matches that for a standard z (1.645,
  1.96, 2.576), it is Wald, with no declaration needed. If it does not,
  the CI is not Wald or one of the numbers is wrong.
- **Leave it as it is.**

**Blocked by:** 10 (regression statistics and OR CI).

**Status:** wontfix

## Comments

**2026-12-17 (triage, decided with the user):** Wontfix in the check;
the `wald` declaration stays. The options, weighed:
- *Bounded asymmetry:* open research, and unlikely: a zero or small cell
  makes a profile or exact CI arbitrarily lopsided on the log scale, so
  no bound from printed values alone is in sight.
- *Cross-check with the regression row:* adds no flags. A CI is shown to
  be Wald only when it matches exp(B ± z SE), and a match already means
  it is consistent; a mismatch says only "not Wald, or wrong", which
  cannot be flagged.
- *Infer Wald from the paper:* the right route, but it belongs to
  extraction (ADR 0002): the pipeline's extraction step should supply
  `wald` from cues such as Stata, SPSS or SAS default output, or a CI
  printed as B ± 1.96 SE. Carry this into the pipeline spec when it is
  written; the pilot then measures how often the check runs.

Reopen if the pilot shows the check almost never runs even with
extraction supplying the declaration.
