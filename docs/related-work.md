# Related work

Tools that overlap with dtacheck, and how we handle them. This file is a
record of what we knew and when, so that independent development can be
shown. It is not a review of anyone's results.

## Forensic Metascience AI Toolkit (The Metascience Observatory)

- Repo: https://github.com/The-Metascience-Observatory/forensic-metascience-ai-toolkit
- Project page: https://metascienceobservatory.org/forensic-metascience-ai-toolkit
- Licence: non-commercial, based on PolyForm Noncommercial 1.0.0;
  analysing more than 500 papers needs their written permission.

### Good-faith note

We first learned of this toolkit on **2026-12-18 at about 22:30 Berlin
time (CET, 21:30 UTC)**, through press coverage of it. Everything up to
and including commit `bce2692` (2026-12-18 16:32 UTC, "Merge issue-tracker
move …") was written without knowledge of it.

Commit dates can be set by their author, so they prove nothing on their
own. The independent record is GitHub's push log for the repo
(`GET /repos/andreasadl-oss/paper-checker/activity`), which shows
`bce2692` pushed to `main` at 2026-12-18 16:32:59 UTC, about five hours
before we learned of the toolkit. The repo was private until 2026-12-19,
when it was made public.

On 2026-12-19 we read their README, `docs/errorlevels.md`,
`eval/PREREGISTRATION.md`, `docs/GRIM_CONTEXT_DEPENDENCY.md`, the file
listings of their package, and the public tools page. We have not read
their source code.

Rules from here on:

- **No code is copied from it.** Its non-commercial licence is not
  compatible with dtacheck's MIT licence.
- **Ideas we adopt are credited** in the commit, the docs and, where it
  applies, the thesis.

### How it relates to dtacheck

Both projects implement the data techniques of Heathers (2025), so the
general-purpose checks overlap heavily (GRIM, GRIMMER, DEBIT, test-statistic
recomputation, SD bounds, sums, multiple testing). Both take rounding
intervals and method variants into account before flagging, and both
cross-check against R's `scrutiny`.

Differences as of 2026-12-19:

- **Scope.** Theirs reviews any paper with an LLM agent panel that picks
  tools, declares variables and has an adjudicator agent set a
  paper-level severity. dtacheck covers diagnostic-accuracy papers; an LLM
  only extracts values, and code decides which checks run and what they
  conclude (ADR 0002).
- **DTA checks.** Their public tools page lists no check on
  sensitivity, specificity, PPV, NPV or their confidence intervals. Their
  `reconstruct_2x2` starts from two column percentages and a total N.
  dtacheck's `contingency` reconstructs one 2×2 table from the DTA
  metrics jointly, and `sens-spec-ci` recomputes their intervals.
- **Research question.** Their preregistration measures whether their
  accusations are correct, on 78 fraud and control papers, and says it
  is not a prevalence study. The dtacheck thesis estimates prevalence in
  DTA papers, corrected for pipeline misclassification (ADR 0004).
