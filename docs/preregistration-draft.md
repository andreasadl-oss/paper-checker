# Preregistration draft

**Draft, not registered.** Rules that must be fixed before the pilot (#52) are
written here before its first run. The full plan is agreed with the supervisor and
registered on OSF before the full-corpus run (ADR 0009). No results and no
paper identifiers here (ADR 0010).

Status of each rule: **decided** (by the user) or **proposed** (not confirmed).

## 1. Choice of the model

**Decided (2026-12-23).** The cheapest candidate at most **2 percentage points**
below the best candidate is chosen. Numbers decide; names and quoted words are
reported apart.

**Decided (2026-12-31): the score.** Correct numbers / (correct + wrong + missed), over the
cross-checked pilot papers. A number that is not in the paper, or stands in the
wrong field, is wrong. Accuracy without the missed numbers would favour a model
that extracts little. Wrong and missed are also reported apart.

- The reference is what the methods agree on, and what was settled at the paper
  where they do not (ADR 0021).
- Cost is the API cost per paper, measured on the same pilot papers.
- The 2 points are a decision rule, not a proof that two models are equal. With 25
  papers the difference is uncertain by roughly ±2.3 points (rough estimate).

**To fill in before the first run:** the pinned model ids. Candidates named on
2026-12-23: Claude Sonnet 5.6, Claude Haiku 5.5, Mistral Large, and Claude Opus 5.6
if it costs nothing extra. Gemini 4 Hydrogen only cross-checks and is no candidate
(decided 2026-12-31, for now).

## 2. Entry of the ROC checks

**Decided (2026-12-18, 2026-12-20; ADR 0004).** ROC figure checks join the thesis
core only if all three hold:

1. the figure-reader spike is a go (it is, 2026-12-20; to be calibrated on real
   published figures before any flag rests on it);
2. at least **10%** of the pilot papers print an empirical ROC curve without
   printing the sensitivity/specificity or 2×2 values those checks would supply;
3. their inputs pass the ≥ 95% gate.

A ROC curve is found from the figure's label and caption. Whether it is empirical
or smoothed is judged by a person looking at the figure (its image: `download pilot
--figures`, #57). No model reads an image.

## 3. How accuracy is measured

**Decided (2026-12-31; ADR 0021).** No hand labels. Different methods cross-check
each other, and every flag and note on the cross-checked papers is investigated.

Disagreements are settled at the paper without showing which method said what. A sample
of the table numbers no method used is looked at. Errors are planted by code, in new
papers outside the corpus.

**Optional.** A yes/no check of about 150 agreed values. If it is not done, every
accuracy is reported as an upper limit. Whether it is done is written here before the
full-corpus run.

**Papers.** 25 of the 50 pilot papers, drawn with a fixed seed before the first run
(decided 2026-12-23 for hand labels, kept). The number may change before the first run,
never after a result is seen.

## 4. Gate and prevalence

**Decided (ADR 0007).** A check counts only if its inputs are extracted ≥ 95%
correctly on held-out papers, never on the pilot papers.

**Proposed; the supervisor decides.**
- The gate's accuracy counts settled values as settled and agreed values as right,
  lowered by the share found wrong if the optional sample is done.
- Two prevalences are reported: papers with at least one **confirmed** flag (a lower
  bound), and that share corrected for missed errors with the planted errors. The
  second depends on which errors are planted, so their kinds and sizes are fixed here
  before the run.

## Before the first pilot run

- [ ] Model ids pinned
- [ ] Faults 1 to 7 of the comparison (#85) fixed
