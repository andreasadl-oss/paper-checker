# Thesis study design

The thesis estimates how often DTA papers report arithmetically impossible
numbers. These choices fix how that estimate is produced, so it stays
honest about the pipeline's own errors. Scope: ADR-0001. Sequence:
ADR-0009.

## Decisions

1. **Corpus.** Europe PMC OA, MeSH "Sensitivity and Specificity",
   2015–2025, random sample: about 1,000 papers processed, 150–200
   hand-verified. Clinical area is a subgroup, not a filter.
2. **Model.** One pinned frontier model, with all outputs cached. An
   open-weights model as a robustness check *only if time and resources
   allow*. Budget: tens of euros.
3. **Preregistration.** The analysis plan is preregistered on OSF before
   the full-corpus run. The preregistration cites a git tag of the
   pipeline (e.g. `thesis-v1`), and the thesis run uses exactly that tag.
4. **Second rater.** Optional (ideally quantitative, with a codebook),
   recruited when ready. Their job is to verify extraction, not to find
   errors.
5. **Statistics.** Headline: prevalence corrected for pipeline
   misclassification. Supporting chapters: **pipeline validation** and
   **detectability** theory.
