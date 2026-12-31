# Thesis study design

The thesis estimates how often DTA papers report arithmetically impossible
numbers. These choices fix how that estimate is produced, so it stays
honest about the pipeline's own errors. Scope: ADR-0001. Sequence:
ADR-0009.

## Decisions

1. **Corpus.** Europe PMC OA, MeSH "Sensitivity and Specificity",
   2015–2025, random sample: about 1,000 papers processed, 150–200
   hand-verified. Clinical area is a subgroup, not a filter.
   **Correction 2026-12-25.** The query asked for `MESH:"…"`, a field
   Europe PMC does not have, so it searched for the word "MeSH" and found
   mostly reviews (9,953 hits; 8 of 53 sampled carried the term). `KW:"…"`
   is the field: 24,827 hits, 60 of 62 sampled carried the term, the other
   2 only as an author keyword. The population decided is unchanged. Any
   frame or sample drawn with the old query must be drawn again.
2. **Model.** One pinned frontier model, with all outputs cached. An
   open-weights model as a robustness check *only if time and resources
   allow*. Budget: tens of euros.
3. **Preregistration.** The analysis plan is preregistered on OSF before
   the full-corpus run. The preregistration cites a git tag of the
   pipeline (e.g. `thesis-v1`), and the thesis run uses exactly that tag.
4. **Second rater.** Optional (ideally quantitative, with a codebook),
   recruited when ready. Their job is to verify extraction, not to find
   errors.
   **Update 2026-12-18 (user decision).** The model is chosen by
   measurement in the pilot: the same pilot papers go through one pinned
   frontier model and one open-weights model (one that is also hosted by
   an API), and the open-weights model is chosen if its extraction
   accuracy is within a margin fixed before the pilot. Either way the
   model is pinned and every output cached; the cache, the prompts and
   the git tag, not the model, are what make the thesis run
   reproducible.

   **Update 2026-12-18 (user decision).** Two rules are fixed before the
   pilot, in the pilot ticket and the preregistration draft: the model
   margin (the open-weights model is chosen if at most 2 percentage
   points below the frontier model in per-value extraction accuracy),
   and the ROC entry rule (ROC figure checks join the thesis core only if
   the figure-reader spike is a go, at least 10% of pilot papers print an
   empirical ROC curve without printing the sensitivity/specificity or
   2×2 values those checks would supply, and their inputs pass the ≥ 95%
   gate). Updated 2026-12-20 (user decision, to save tokens): the
   pipeline reads no ROC images by default; ROC presence comes from
   figure labels and captions, and the curve type (empirical or smoothed)
   is labelled by hand on the pilot (#47).

   **Update 2026-12-23 (user decision; written here 2026-12-31).** The
   model margin above is replaced: the **cheapest** candidate at most 2
   percentage points below the **best** one is chosen, open-weights or not.
   The ROC entry rule stays. Both are in `docs/preregistration-draft.md`.

   **Update 2026-12-31 (user decision).** No hand labels: "hand-verified"
   in decision 1 now means cross-checked by different methods, with every
   flag and note investigated (ADR 0024). Needs the supervisor's agreement
   for the thesis run.
5. **Statistics.** Headline: prevalence corrected for pipeline
   misclassification. Supporting chapters: **pipeline validation** and
   **detectability** theory.
