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
  them, any subset. Entered in `two-by-two` and `sens-spec-ci`, they
  narrow the tables tried to those with exactly these cells.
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
  was truncated), 3 `FEASIBLE`, plus `NOT_CHECKABLE` (nothing was tested:
  an input or declaration is missing, or no value could have failed at the
  printed precision; ADR 0012).
- **Sidedness**: what a paper states about a test whose p can be one- or
  two-sided: nothing (the default), two-sided, one-sided (no direction),
  or one-sided in a direction (`greater` / `less`, of the statistic as
  each check defines it). Entered by the researcher; never guessed.
- **Note**: a caveat on a result (a code and a text), e.g.
  `one-sided-not-stated`: the numbers fit only as a one-sided test the
  paper does not state; `fits-opposite-direction`: a stated direction
  is flagged but the other one fits (often groups entered the other way
  round); `fits-several-n`: a CI fits counts out of more than one group
  size, so a pass says little; `bound-not-exact`: a one-way ANOVA of
  more than 12 groups uses a bound, so a too-large F may pass;
  `p-set-aside`: an r×c χ² p that Pearson does not give, for a table too
  large for Fisher's exact test to be enumerated, is set aside, not
  tested; `other-label-fits`: a spread impossible as its SD or SE label
  fits as the other one (a likely mislabel); `fits-reversed-order`: a
  cutoff table that is flagged fits with its rows reversed (entered
  strictest cutoff first?). `p-far-below-threshold`: a p printed as a
  threshold ("< .05") hides a recomputed p more than k orders of
  magnitude smaller (STALT; k = 6 by default, a run setting);
  `decision-error`: no reading fits and every reading tried recomputes p
  on the other side of alpha (a run setting, .05 by default) from the
  reported claim (statcheck's "decision error"); `r-within-placements` /
  `r-outside-placements`: the printed r of a scatter plot meets / misses
  the range of r over placements of the hidden points (`scatter-stats`;
  r is never a tier there). Not a tier: it neither makes nor clears a flag, and it is
  carried whatever the tier, a flag included (docs/adr/0013).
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
- **Applicability**: share of papers where a check's inputs are present.
- **Gate**: the conditions a check must pass before its results count
  (see docs/check-catalogue.md).
- **Pipeline validation**: measuring the sensitivity and specificity of the
  *whole* pipeline (extraction + checks) against hand-verified papers. This
  is what makes the prevalence estimate correctable.
- **Detectability**: probability that an error of a given size is
  detectable, as a function of n and reported decimals.
