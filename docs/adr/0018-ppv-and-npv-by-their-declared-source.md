# PPV and NPV are tested by their declared source

Decided by the user on 2026-12-27 (issue #77).

`two-by-two` took every PPV and NPV as a proportion counted in the study's own
2×2 table. Case-control studies often compute them by Bayes' rule at an
outside prevalence instead, because their sample cannot estimate them. With 100
and 100 participants, sensitivity 90% and specificity 80%, a PPV of 33.3% is
right at a prevalence of 10%, and was flagged. In the thesis core, a correct
paper must not be.

| Declared | Test | If it fails |
|---|---|---|
| counted in the study's own sample (`ppv_npv_from_sample`) | must fit the whole-number table | flag |
| computed at a stated prevalence (`ppv_npv_prevalence`) | must follow by Bayes' rule | flag |
| nothing, both printed | must share one prevalence: odds(PPV) × odds(NPV) is the diagnostic odds ratio | flag |
| nothing, one printed | none: some prevalence always fits (ADR 0012) | – |

Each printed value stands for its rounding interval, the stated prevalence
included, so values computed from rounded inputs pass. Truncation and rounding
twice stay tier 2.

Two readings the table leaves open:

- **A stated prevalence with both values printed**: they must also share one
  prevalence. Otherwise declaring more would flag less.
- **Sensitivity or specificity not printed, but given by the printed cells**: it
  stands for ± half a percentage point, because the authors may have used it
  rounded. If the cells do not give it either, anything from 0 to 1 is allowed.

**The price.** Without a declared source, two errors are a note and no longer a
flag: a PPV and NPV that are swapped (the product of the odds stays the same),
and an error in one printed alone. In whole percents, fewer errors in a pair are
caught (`docs/check-catalogue.md`, "What the source of PPV and NPV costs"). The
pipeline declares a source by rule (ADR 0020).

**Notes** (ADR 0013), when the study's own table does not give an undeclared
value:

- `fits-other-prevalence`: it fits only at another prevalence, with the range
  this implies and the sample's.
- `fits-from-rounded-inputs`: it fits at the sample's own prevalence, but only
  from rounded sensitivity and specificity. Issue #77 did not list this one;
  without it a small error would pass unseen, or be called another prevalence.
- `fits-if-swapped`: the table fits with PPV and NPV exchanged. For one value
  alone: it fits under the other name.

**Accuracy** may be the balanced one, (sensitivity + specificity) / 2. That is
accepted with the note `fits-balanced-accuracy`. If only n_total is known and
sensitivity or specificity is missing, almost any value could be a balanced
accuracy, so one that fits only so counts as not tested.

**Other checks.** `sens-spec-ci` and `cutoff-table` use these values to choose
among tables. A wrong choice would flag a correct paper, so they use PPV and NPV
only if declared from the sample, and an accuracy only if it cannot be a balanced
one. Having no use for a stated prevalence, they do not take one.

## Considered Options

- **Test undeclared values against the table, as before.** Rejected: 300 of 300
  correct pairs at another prevalence were flagged (1 decimal).
- **Do not test undeclared values at all.** Rejected: the common prevalence is
  arithmetic, whatever the source, and still catches 299 of 300 altered PPVs.
- **Test PPV and NPV only one by one.** Rejected: without a declaration it
  can never fail.
