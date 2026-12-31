# How the pipeline declares a CI's method, level and unit, and the test behind a p

The first section was decided by the user on 2026-12-28 (issue #75). The rest
follows from ADR 0015 to 0019 and was built with it (issues #84, #77, #83).

ADR 0016 to 0019 let a check run fully only on a declaration, and the pipeline
made none of them. Now the extractor quotes the words, and rules in code turn
them into declarations (ADR 0015). The LLM decides nothing: a quote that is not
in the paper is dropped, and one the rule does not recognise declares nothing.

## Confidence intervals of sensitivity and specificity

- **Level: 95%, and unit: one result per patient, unless something in the paper
  suggests otherwise** ("90% CI", "per lesion", "per eye", "clustered", GEE, ...).
  What is printed nearest to the value decides. If nothing there speaks of it,
  one such word anywhere in the paper is enough to declare nothing.
- **A method named once in the statistics section covers every such interval**,
  unless another method is named for some of them. A table's own caption or
  footnote goes first, for that table. Two methods for one interval: nothing is
  declared, also if the second stands only in the next sentence ("For estimates
  above 90%, the exact method was used").
- **No method named, or not recognised: no flag.** Only the note says whether a
  computed method fits (ADR 0016).

**The price of the defaults.** Silence now counts as a declaration. A paper that
analyses several lesions per patient and never says so can be flagged for an
interval that is right. The rule finds only the wordings it knows
(`pipeline/interval_rules.py`). So a flag names the three declarations and their
places; an empty list of places means "by default", and that is what a person
must check first.

The other way round, one "per lesion" in the discussion of another study costs
the test of every interval that does not say "per patient" nearby. Group sizes counted
in "samples" are not taken as patients either.

## The test behind a p

The words quoted as the test's name decide `test`: a name at the p itself, else
one in the statistics section. "Chi-squared or Fisher's exact test" is
`chi-squared`, which accepts Fisher's p. "Fisher's" quoted from the methods of a
paper that names both is `chi-squared` too, as which one gave this p is not
said. Nothing is declared if the p may be corrected for several tests, weighted,
clustered, simulated, from a model, or (table above 2×2) from a test for trend,
or if the methods say that p-values were adjusted. If one of the tests quoted is
unknown to the rule ("Fisher's or Barnard's test"), nothing is declared either.

## PPV, NPV and averages

- PPV and NPV are declared **from the sample** only if the paper says they were
  computed from a 2×2 table, and **at a prevalence** only if it says so and
  states one. Silence declares neither, nor does the design. "Bayes' theorem with
  the study's prevalence" is not "from the sample": it starts from rounded values.
- A prevalence that a sentence assumes is never used as the sample's own; the
  result says that it was left out. One given "per 1000" is not read as a percentage.
- A mean over readers or folds is `averaged`. Pooled readings of several readers,
  or of repeated cross-validation, are `averaged` too: each patient counts more than
  once. Folds pooled once are `pooled`. Readers or folds without a word how they
  were combined are `unclear`, unless they agreed on one reading (consensus,
  majority), quoted or said in the paragraph that describes them. A row of "All
  readers" is not one reader's own count.
- An averaged value gets no interval test, and its comparison joins no cutoff set
  (it is listed as `not-declared`, `averaged`).

## What is counted

The corpus summary counts the papers that name a CI method, and the papers and
tests that name the test, per name, with those whose words are not recognised.
Every result lists the rules that did not hold, and why (`not_declared`).

## Considered Options

- **Declare one result per patient only when the paper says so.** Rejected by the
  user: few papers say it, so almost no interval would be tested.
- **Search the paper for a method without a quote.** Rejected: the rules test
  quoted words (ADR 0015). The search is used only to stop a rule.
  Two later rules are exceptions: the test of a regression model (ADR 0023) and "asymptotic" (ADR 0021).
- **Let a word that stops a rule count only near the value.** Rejected: a paper
  often says once, in the methods, that eyes or lesions were counted.
- **Take pooled readers as `pooled`.** Rejected: ADR 0019 means by it that each
  participant is counted once.
