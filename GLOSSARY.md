# Glossary

The words this project uses. For purpose, architecture and settled
decisions, see `README.md` and `docs/adr/`.

- **DTA study**: everyone receives the index test *and* a reference
  standard. Agreement is summarised as sensitivity, specificity, etc. Not
  randomised; often case-control. *Not an RCT.*
- **Index test / reference standard**: the test being evaluated / the
  best available "truth".
- **n_pos / n_neg**: participants with / without the target condition by
  the reference standard.
- **2×2 table**: TP, FP, FN, TN. All DTA metrics are ratios of these whole
  numbers.
- **Printed cells**: the 2×2 cells (TP, FP, FN, TN) as a paper prints
  them, any subset. Entered in `two-by-two` and `sens-spec-ci`, and per
  row in `cutoff-table`, they narrow the tables tried to those with
  exactly these cells.
- **Source of PPV and NPV**: how a paper got them: counted in the study's own
  2×2 table, or computed by Bayes' rule at another, stated prevalence. A
  declaration in `two-by-two` (ADR 0018). Undeclared, they must only share one
  prevalence.
- **Implied prevalence**: the prevalence at which Bayes' rule gives a printed PPV
  or NPV from the sensitivity and specificity.
- **Balanced accuracy**: (sensitivity + specificity) / 2. Sometimes printed as
  "accuracy", which is the share of participants classified correctly.
- **Pooled / averaged**: two ways to give one sensitivity for several readers or
  cross-validation folds: from summed counts, or as the mean of their values. A
  mean is no count out of the group and is not tested (ADR 0019).
- **Reported value**: a number *as printed*, kept as a string, because its
  decimals encode the authors' claimed precision.
- **Manual mode**: a person enters what a paper reports, and the checks
  return a tier. No extraction step.
- **Pipeline**: the automated path from paper to tier: corpus, adapter,
  extraction, checks, analysis. What the thesis validates.
- **Sampling frame**: every paper the corpus query (ADR 0004) returned on
  the day it was run, kept with the query, that date and the hit count.
  The samples are drawn from it.
- **Held-out / pilot / full sample**: disjoint seeded random draws from
  the frame. The held-out set is used only to validate the pipeline
  (ADR 0007), never in development; the pilot (about 50 papers) chooses
  the thesis core; the full sample (about 1,000) goes through the
  full-corpus run.
- **Normalised document**: what an adapter makes of a paper (JATS XML
  now): sections and paragraphs with ids and character offsets, table
  cells by (table, row, column), and figures, supplements and tables
  printed as images listed. Extraction reads it; provenance points into it.
- **Thesis core**: the checks the thesis validates through the pipeline.
  Any other check in the tool is *experimental*.
- **Check**: a pure, deterministic function from schema objects to a tier.
- **Tier**: 1 `INFEASIBLE` (no table fits under any rounding; the only
  tier that counts as a flag), 2 `UNUSUAL_ROUNDING` (fits only if a value
  was truncated or rounded twice), 3 `FEASIBLE`, plus `NOT_CHECKABLE` (nothing was tested:
  an input or declaration is missing, or no value could have failed at the
  printed precision; ADR 0012).
- **Sidedness**: what a paper states about a test whose p can be one- or
  two-sided: nothing (the default), two-sided, one-sided (no direction),
  or one-sided in a direction (`greater` / `less`, of the statistic as
  each check defines it). Entered by the researcher, or in the pipeline
  extracted as a fact with provenance (two- or one-sided; no direction in
  v1); never guessed.
- **Ordinary p**: the p read from a printed statistic's own distribution with its
  printed degrees of freedom: not exact, not corrected (for continuity, sphericity
  or several tests), not adjusted. A p beside a statistic can be a flag only if it
  is declared to be this (`ordinary_p`; ADR 0021).
- **Printed df**: the degrees of freedom a paper prints with a t or F, e.g. 58 in
  "t(58) = 0.49". They show which test it comes from: a t or F beside its groups' means
  and SDs is tested only if they are those of a test computed here. Welch's and
  Brown-Forsythe's count only with decimals or if the paper names the test. Without a
  printed df the p beside the t or F is not tested either (ADR 0022).
- **Note**: a caveat on a result (a code and a text), e.g.
  `one-sided-not-stated`: the numbers fit only as a one-sided test the
  paper does not state; `fits-opposite-direction`: a stated direction
  is flagged but the other one fits (often groups entered the other way
  round); `fits-several-n`: a CI fits counts out of more than one group
  size, so a pass says little; `search-too-large`: a CI is not tested,
  because only n_total is known and too many group sizes are possible;
  `fits-computed-method` /
  `fits-no-computed-method`: a CI that is not tested, because its method,
  level or unit of analysis is not declared, is / is not what some method
  computed here gives (ADR 0016); `bound-not-exact`: a one-way ANOVA of
  more than 12 groups uses a bound, so a too-large F may pass;
  `test-not-named`: a p printed without a χ² beside a table of counts is not
  tested, because no name of its test was entered, and
  `fits-no-computed-test`: moreover, no test computed gives it, which is
  worth looking up (ADR 0017); a p beside its statistic that is not
  declared the ordinary p is not tested, and has one of three:
  `fits-ordinary-p`, `fits-non-default-p` (only another method gives it, such as
  Bonferroni) or `fits-no-computed-test` (ADR 0021); `fits-b-over-se`: a regression
  row's statistic that is not named t, z or Wald, so not tested, is the coefficient
  over its SE (if not: `fits-no-computed-test`; ADR 0023); `may-be-trend`: an r×c χ², or
  the p printed with it, that no test computed gives, but a trend test with
  other scores could, is not tested;
  `p-set-aside`: an r×c χ² p that no test tried gives, for a table too
  large for Fisher's exact test to be enumerated, is set aside, not
  tested; `other-label-fits`: a spread impossible as its SD or SE label
  fits as the other one (a likely mislabel); `fits-reversed-order`: a
  cutoff table that is flagged fits with its rows reversed (entered
  strictest cutoff first?). `fits-other-prevalence`: an undeclared PPV or NPV
  fits only at another prevalence than the sample's;
  `fits-from-rounded-inputs`: it fits at the sample's, but only from rounded
  sensitivity and specificity; `fits-if-swapped`: the table fits with PPV
  and NPV exchanged; `fits-balanced-accuracy`: the accuracy fits only as
  balanced accuracy (ADR 0018); `fits-population-sd`: the SD of integer
  data fits only when computed with the denominator n, not the usual n − 1
  (`grimmer`); `averaged-not-tested` /
  `pooled-or-averaged-unclear`: a sensitivity or specificity is not tested,
  because it is / may be an average (ADR 0019). `p-far-below-threshold`: a p printed as a
  threshold ("< .05") hides a recomputed p more than k orders of
  magnitude smaller (STALT; k = 6 by default, a run setting);
  `decision-error`: no reading fits and every reading tried recomputes p
  on the other side of alpha (a run setting, .05 by default) from the
  reported claim (statcheck's "decision error"); `r-within-placements` /
  `r-outside-placements`: the printed r of a scatter plot meets / misses
  the range of r over placements of the hidden points (`scatter-stats`;
  r is never a tier there). Not a tier: it neither makes nor clears a flag, and it is
  carried whatever the tier, a flag included (docs/adr/0013). Only
  `one-sided-not-stated`, `p-far-below-threshold` and `decision-error` also
  need a test we compute: a p not tested for lack of a test's name has none.
- **Run setting**: a choice made once for a whole run, not a value from
  the paper (e.g. `stalt_k`, `alpha`): a command-line option on each check that
  takes it and on `run`, and a top-level key in a TOML file.
- **Bounds (of the data)**: the range every value must lie in, with
  where it comes from: `observed` (a reported min and max; both values
  occur in the sample), `stated` (a range the paper states: a scale's
  range, eligibility limits) or `declared` (the user's judgement, e.g.
  age in [0, 120], made explicit like the `integer_data` declaration).
  Used by `sd-or-se` (ticket 29).
- **Tolerance (of a read figure)**: how far, in data units on either axis,
  a point read from a figure may lie from the true one. Declared by the
  user (a figure reader states it: half the line width plus half a pixel)
  and shown in the output, per axis where the axes differ. Used by
  `roc-curve` (issue 39) and `scatter-stats` (issue 38).
- **Mark (of a scatter plot)**: a distinct marker or an overlap blob read
  from the plot. Each holds at least one point, never assumed more (a
  blob's size is no evidence of how many). A point at a marker lies
  within the tolerance of its centre; a point in a blob within the blob's
  half-extent (half its width or height, read with the blob) plus the
  tolerance. Used by `scatter-stats`.
- **Hidden point**: one of the n − marks points a scatter plot does not
  show; it lies under some mark, as far from its centre as a point of
  that mark may, which mark unknown.
- **Placement**: one choice of where the hidden points lie. A statistic
  is flagged only when no placement fits it (ADR 0014).
- **Snapping**: reading a corner of an empirical ROC curve as one grid
  point (FP / n_neg, TP / n_pos). An axis snaps only when its step is
  wider than twice the tolerance; otherwise the corner is the range of
  counts within the tolerance.
- **Signal**: the output of a probabilistic check: a probability or
  score, with its assumptions stated. Never a tier, never a flag.
- **Witness**: a whole-number table that reproduces all reported values.
  Proof of feasibility.
- **Provenance**: for every extracted value, the source cell or text span
  it came from, verified mechanically against the source.
- **Extraction failure**: an extracted value whose printed string is not
  found in the cell or span its provenance points to. It is dropped and
  counted, never repaired.
- **Declaration source**: where a check's declaration comes from in the
  pipeline: *none* (no declaration needed), *rule* (derived by fixed
  code from extracted facts) or *judgement* (made by the LLM, quoting its
  evidence; outside the thesis core). ADR 0015.
- **Rule**: fixed code that derives a declaration from extracted facts
  with provenance: it tests the words quoted from the paper against a
  fixed pattern and has *blockers* (words or conditions that stop it). A
  result names the rule and the places it rests on. When the rule does not
  hold, the unit is `not-declared`: the check does not run, and the unit is
  counted by what stopped it. A check that can run undeclared does, and its
  result lists the rule (`not_declared`). See `src/dtacheck/pipeline/rules.py`,
  `summary_rules.py`, `interval_rules.py`, `comparison_rules.py`,
  `named_test.py`, `ordinary_p.py`, `group_tests.py` and `regression_rules.py`.
- **Word field**: a field of the paper record that quotes what the paper says
  about how a value was made ("Wilson score method", "per lesion", "chi-squared
  test"). No value: only a rule reads it, or a person. ADR 0020.
- **Applicability**: share of papers where a check's inputs are present.
  Measured from the inventory (a check's `present` count in the corpus
  summary: its inputs printed in the abstract or the body, as table or
  text). Present, extracted and checked count the same papers: those with
  both a usable inventory and a paper record; the others are listed as left
  out, with the reason.
- **Inventory**: for every sampled paper, what it contains, recorded
  apart from extraction and whether or not anything is checked: which
  reported quantities and figure kinds are present (e.g. an empirical or
  smoothed ROC curve, a flow diagram) and in what form (a table as
  markup, a table only as an image, a supplement). Gives the
  denominators: present → extracted → checked → tier. Figures and image
  tables from the JATS structure (a ROC curve from its label or caption,
  its type, empirical or smoothed, labelled by hand on the pilot only);
  the rest from an LLM call of its own, not extraction's, each place
  checked like provenance. See `src/dtacheck/pipeline/inventory.py`.
- **Paper record**: what extraction produces for one paper: the values
  it reports, grouped as the paper groups them (e.g. one index test
  against one reference standard), each with its provenance. What
  checks are run on is derived from it by code, never chosen by the LLM.
- **Comparison**: one group in a paper record: one index test against
  one reference standard, singled out by optional qualifiers (cutoff,
  subgroup, reader, other). A paper split by cutoff × subgroup has one
  comparison per cell of the split. The unit one set of check calls runs
  on. See docs/paper-record.md.
- **Cutoff set**: two or more comparisons that differ only in their
  cutoff: same index test, reference standard, other qualifiers and group
  sizes, each printing a sensitivity, a specificity or a 2×2 cell. The unit `cutoff-table` runs on. Made by code, not listed in the
  paper record; named by its comparisons' ids joined with " + ". See
  `src/dtacheck/pipeline/cutoff_sets.py`.
- **Summary row**: one row of descriptive statistics in a paper record (a
  Table 1 row): one variable in one group (a subgroup qualifier), with
  every place its n, mean, SD, median, quartiles, minimum and maximum are
  printed, and the places stating its limits and its scoring. The unit `summary-order`,
  `sd-range`, `sd-or-se`, `grim` and `grimmer` calls run on, as a
  comparison is for the DTA checks. See docs/paper-record.md.
- **Stated limits**: the lowest and highest value a variable can have,
  as the paper states them: a scale's possible range ("ranges from 0 to
  20") or an age limit for taking part ("aged 18 or older"). Not the range
  observed. A rule turns the words into bounds of kind `stated`.
- **Hypothesis test**: one reported statistical test in a paper record
  (not the index test): its statistic (t, F, χ², Z, Q or r) as printed,
  its df and p, the places stating it two- or one-sided or paired, and the
  summaries it compares (by id) or its table of counts. The unit the
  test-statistic checks (`independent-t`, `paired-t`, `one-way-anova`,
  `f-to-p`, `chi-squared`, `z-or-q`, `statistic-to-p`) run on. See
  docs/paper-record.md.
- **Regression row**: one coefficient of a fitted model in a paper record:
  its coefficient (B, or an odds ratio where B would be), SE, CI,
  statistic (t, z, Wald or F, as printed), residual df and p, and the
  places stating it two- or one-sided. The unit `regression` runs on. Its
  statistic can be a flag only if the paper calls it t, z or Wald
  (`statistic_name`), and its p only as the ordinary p (ADR 0023). See
  docs/paper-record.md.
- **Frequency table**: one table of counts with percentages in a paper
  record: which columns are which group (with its n), which rows are the
  categories of which variable, and the places stating "n (%)". No cell's
  value: code reads the cells. See docs/paper-record.md.
- **Frequency row**: one category of one variable in one group, printed as
  a count with its percentage ("Women, n (%)": 45 (30.0)), read by code from
  the cells of a frequency table: the count, the percentage, the group's n
  and a denominator printed with the count ("45/144"). No part of the paper
  record. The unit `grim-percentage` runs on.
- **Item**: any one entry of a paper record's lists: a comparison, a
  summary row, a hypothesis test, a regression row or a frequency table. A
  frequency row, which code makes, counts as an item too. Its id is unique across
  the record; results, extraction failures, units not mapped and
  disagreements name the item they belong to (`item`). Not an inventory
  item (a quantity the inventory looks for).
- **Occurrence**: one place where a paper prints a value (a table cell,
  body text, a table footnote, a caption): the text as printed there and
  a pointer to the place. A paper record lists every occurrence of each
  field, and the provenance check checks each on its own. A field's
  occurrences *agree* if their rounding intervals, on one scale, share
  more than one point (`86%` and `86.0`; not `86%` and `87%`); the scale
  is *undecidable* if values printed with neither `%` nor a stated scale
  lie on both sides of 1 (`86` and `0.86`). See docs/paper-record.md.
- **Abstract and body disagree**: a value printed in both whose print in the
  abstract fits none in the body ("88%" and "86.7%"; not "87%" and "86.7%").
  The checks use the body's value. Listed and counted apart: never a flag,
  no variant group. See `src/dtacheck/pipeline/abstract.py`.
- **Stated scale**: a place where the paper states that a field's values
  are percentages (a header `Sensitivity (%)`, a caption "values are
  percentages"), extracted with its pointer and checked like a value. It
  decides the scale of the values it *covers* (a header cell: the cells
  below it in its columns, or along its row if it is the row label; a
  caption or table footnote: the whole table) when they carry no `%` sign;
  only when neither says, the scale is guessed from the values. A covered
  value up to 1 without its own `%` ("0.86" or "1.00" under `Sensitivity (%)`) is
  an input error: a proportion or a small percentage, never guessed (only a
  frequency row's count and n can settle it: "1 (0.7)" of 150 is 0.7%; "0 (0.0)" is 0 either way). So is a
  value without its own `%` when the stated scale stands in its table row
  but does not cover it. A
  proportion is never "stated" by absence. See docs/paper-record.md.
- **Variant group**: a check call one of whose fields has occurrences
  that do not agree: one call (a *variant*) per distinct printed value,
  everything else the same. Every variant is run; if all give the same
  tier, the group gives one result with that tier, marked that the
  occurrences differed. A mapping outcome, not a tier or a note.
- **Depends on occurrence**: the outcome of a variant group whose variants
  give different tiers, or one of which is an input error: no result,
  every variant kept for review. Never a flag, never counted in a tier.
- **Result vs flag**: a *result* is any outcome of a check on a paper
  (tier and notes); a *flag* is only a tier-1 result. Statistics are
  computed on results; only flags count towards prevalence. Each check
  counts its own flags; over all checks a paper with at least one flag
  counts once.
- **Flagged item**: an item with at least one flag, from any check,
  counted once. Reported instead of a sum of flags over checks, which is
  no number of errors: one wrong p can be flagged by two checks. A cutoff
  set is a flagged item of its own only if its rows cannot be ordered, not
  for a row that `two-by-two` already flags.
- **Gate**: the conditions a check must pass before its results count
  (see docs/check-catalogue.md).
- **Pipeline validation**: measuring the sensitivity and specificity of the
  *whole* pipeline (extraction + checks) by cross-checking (ADR 0024). This
  is what makes the prevalence estimate correctable.
- **Cross-checking**: different methods extract the same papers, code compares
  them value by value, and what differs is settled at the paper. Their
  *agreement* is not accuracy: they can share a mistake. ADR 0024.
- **Hand labels** (not used since 2026-12-31, ADR 0024): what a person, blind to the pipeline, says a paper
  prints: a paper record of the items drawn for labelling, with the counts
  of all items and what the person was not sure of. See
  docs/labelling-codebook.md.
- **Full paper** (of the labelled papers): one of the about 15%, drawn before labelling, in
  which every item and every place is labelled. Only these show what an
  extraction has that the paper does not say.
- **Extraction accuracy**: of the labelled values the pipeline has, the
  share that is *correct*: the string as printed, in the right field of the
  right item. *Found* is the share of all labelled values that it has, right
  or wrong; the rest is *missed*. Unweighted.
- **Detectability**: probability that an error of a given size is
  detectable, as a function of n and reported decimals.
