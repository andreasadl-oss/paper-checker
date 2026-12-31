# Sensitivity and specificity averaged over readers or folds are not tested

Decided by the user on 2026-12-27 (issue #83).

A sensitivity averaged over readers or cross-validation folds is not one count
over the group size. With 50 patients, readers who find 45 and 44 average
89%, which no count out of 50 gives, and `two-by-two` flagged it.

So for each of the two values it can be declared how it was made
(`sensitivity_averaging`, `specificity_averaging`):

- `pooled`: counts were summed, each participant counted once. Tested as usual,
  as without a declaration.
- `averaged`: not tested. Note `averaged-not-tested`.
- `unclear`: several readers or folds, but the paper does not say which. Never
  a flag, so not tested either. Note `pooled-or-averaged-unclear`, its own code
  so that the pilot (#52) shows how often it occurs.

What rests on such a value is left out with it: its two cells (which may be
sums over readers), the accuracy, PPV and NPV. They are averages too, or computed
from one: readers with accuracies of 81/90 and 80/90 average 89.4%, no count out
of 90. The other of the two values, and the prevalence, are still tested.

`cutoff-table` and `sens-spec-ci` do not take these declarations. A cutoff table of
averaged values can still be flagged. In the pipeline, rules declare averages
(ADR 0020), and such comparisons are left out of its cutoff tables.

## Considered Options

- **Test a mean over R readers in steps of 1 / (R × n).** Not built for now: the
  pilot shows first whether it is worth it.
- **Test unclear values as pooled.** Rejected: it would flag correct averages.
- **One note for both cases.** Rejected: "averaged" is a fact about the paper,
  "unclear" a gap in it.
