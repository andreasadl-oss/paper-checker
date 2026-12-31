# Extraction accuracy comes from cross-checking, not from hand labels

Decided by the user on 2026-12-31 (issues #51, #52). It replaces the labelling
plans of 2026-12-20 and 2026-12-23, and "hand-verified" in ADR 0004 and ADR 0007.
For the thesis run it needs the supervisor's agreement.

## Decided

1. **No paper is labelled by hand**, not even a few in full. One person reading
   whole papers misses values. Each miss then counts against a model that found
   the value, so the yardstick would add an error of its own.
2. **Different methods read the same papers, and code compares them value by
   value**: the pipeline's candidate models, a model from another company
   (ADR 0008), and a Claude session with an entirely different prompt.
3. **Every flag and every note on these papers is investigated** against the
   paper: a real inconsistency, a wrong extraction, or a check that does not fit
   the case.

## Proposed, not yet confirmed by the user

What the three points need to give numbers for ADR 0004 and ADR 0007.

- **Disagreements are settled at the paper, never by majority.** The question
  shows the marked place and the candidate answers, not which method gave which.
  A Claude session may look up the place and prepare the question; the user answers.
  Two Claude methods agreeing are not independent evidence.
- **One output format.** The Claude session gets its own prompt, but writes a
  paper record, so that code can compare it. It does not see other output.
- **A random sample of the values all methods agree on** (about 150) is checked
  as yes/no questions with the place marked. This is the only measure of
  mistakes all methods share. No wrong value in 150 means at most about 2% wrong
  (95% limit, values treated as independent; clustering in papers makes it wider).
- **Numbers nobody extracted.** Code lists every number in a table that no method
  used. A random sample is looked at: should it have been extracted? This makes
  values all methods missed visible without anyone reading a whole paper.
- **Planted errors** (foreseen in ADR 0007). Code changes one printed number in a
  copy of a paper, and the whole pipeline runs on the copy. The truth is known by
  construction, so the share flagged measures what the pipeline misses. The
  places are drawn from the paper's numbers, not from what the pipeline
  extracted. Changes that leave the numbers possible are counted apart: no check
  could flag them.

## What each part can and cannot show

| Part | Shows | Does not show |
|---|---|---|
| Disagreements | which model reads better | mistakes all methods share |
| Sample of agreed values | mistakes all methods share | values all methods missed |
| Unused numbers | values all methods missed in tables | those in running text |
| Flags and notes | false flags | errors that were never flagged |
| Planted errors | errors that were never flagged | how common each kind of error really is |

Investigating flags alone gives a **lower bound** on the prevalence: false flags
are removed, missed errors are not added.

The **choice between models** (ADR 0004) is hardly touched by shared mistakes:
where all methods agree, all candidates get the same score. The **95% gate**
(ADR 0007) is touched, so it needs the sample of agreed values.

## Considered Options

- **Hand labels of sampled items, some papers in full**: built (#51), not used.
- **Agreement alone as accuracy**: rejected. A mistake that all methods share
  counts as correct.
