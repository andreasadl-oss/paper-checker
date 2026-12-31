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
4. **Disagreements are settled at the paper, never by majority.** The question
   shows the marked place and the candidate answers, not which method gave which. A
   Claude session may look up the place and prepare the question; the user answers.
   Two Claude methods agreeing are not independent evidence.
5. **One output format.** The Claude session gets its own prompt, but writes a
   paper record, so that code can compare it. It does not see other output.
6. **Numbers nobody extracted.** Code lists every number in a table that no method
   used, and a random sample is looked at: should it have been extracted?
7. **Planted errors** (foreseen in ADR 0007), as below.
8. **A missed number counts against a model** when models are compared
   (`docs/preregistration-draft.md`).
9. **The other company's model (Gemini 4 Hydrogen, ADR 0008) only cross-checks**
   for now. It is not a candidate for the main model, so the check stays apart
   from what it checks.

**Optional, blocks nothing:** a random sample of the values all methods agree on,
checked as yes/no questions with the place marked. The user has doubts about it;
it may be tried, and nothing waits for it. Without it, mistakes that all methods
share are not measured, so every accuracy is reported as "at most", counting
agreed values as right. No wrong value in 150 would mean at most about 2% wrong
(95% limit, values treated as independent).

Points 4 and 5 follow from 1 to 3 and were not discussed one by one.

## Planted errors

Code changes one printed number in a copy of a paper, and the whole pipeline runs
on the copy. The truth is known by construction, so the share flagged measures
what the pipeline misses. The user pointed out a bias: if a model that knows this
repo plants the errors, and the same model looks for them, it may plant what it can
find. Hence:

- **No model plants.** Fixed code with a seed picks the number and the change, from
  the numbers in the paper, not from what any method extracted.
- **No method that reads papers knows the repo.** It gets the paper and its prompt
  only, not the plan to plant errors nor which papers hold one. This goes for the
  cross-checking Claude session too: it is not started in this repo.
- **New papers**, published after the training data of every model used ends, so no
  model can know the original number. The corpus ends in 2025 (ADR 0004), so these
  are a set of their own, used for planted errors only and never for the prevalence.
  On 2026-12-31 the corpus query, with the dates changed, found 206 open-access papers
  first published since 2026-11-01. A model whose training end is not published
  cannot be ruled out this way.
- **Recall from memory shows itself**: a method that returns the original number
  instead of the changed one did not read it. These cases are counted.
- Changes that leave the numbers possible are counted apart: no check could flag them.

A side effect: whether every method returns the changed number says something about
shared reading mistakes without a person. It does not show a number put in the wrong
field.

## What each part can and cannot show

| Part | Shows | Does not show |
|---|---|---|
| Disagreements | which model reads better | mistakes all methods share |
| Sample of agreed values (optional) | mistakes all methods share | values all methods missed |
| Unused numbers | values all methods missed in tables | those in running text |
| Flags and notes | false flags | errors that were never flagged |
| Planted errors | errors that were never flagged | how common each kind of error really is |

Investigating flags alone gives a **lower bound** on the prevalence: false flags
are removed, missed errors are not added.

The **choice between models** (ADR 0004) is hardly touched by shared mistakes:
where all methods agree, all candidates get the same score. The **95% gate**
(ADR 0007) is touched: without the sample of agreed values, passing it means "at
least 95% if the methods share no mistakes", and the thesis must say so.

## Considered Options

- **Hand labels of sampled items, some papers in full**: built (#51), not used.
- **Agreement alone as accuracy**: rejected. A mistake that all methods share
  counts as correct.
