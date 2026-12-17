# 05: ROC curves from the figure: the curve's grid, its operating point and its area (DTA addition)

Status: needs-triage

Split 2026-12-17: the text-only parts are now 03 (AUC grain) and 04
(cutoff tables). Not in the book; a DTA addition after §4.4.3 (#1) and
§7.1 (ticket 01).

**What to build.** Needs digitised points (ticket 02, or a person). An
empirical ROC moves up in steps of 1/n_pos and across in steps of
1/n_neg. Checks: the reported operating point (sens, 1 − spec) must lie on
the curve within the tolerance; the step sizes must fit the reported
n_pos and n_neg (only at small n: at n = 100 a step is 1% of the axis,
about 4 px on a typical figure); the area under the digitised curve must
fit the reported AUC within the tolerance. A smooth curve is a fitted
(binormal) one, and none of the grid checks apply: the user declares
empirical.

**Every corner is a 2×2 table.** With n_pos and n_neg (given, or from
n_total and the prevalence, as `two-by-two` already does), a corner at
(1 − spec, sens) is (FP / n_neg, TP / n_pos). Where a grid step is larger
than the digitising error, each corner snaps to one (TP, FP), and the
figure gives the whole table at every cutoff: ticket 04's monotone test
and `two-by-two` then run on what the figure shows, and the reported
operating point must be one of those tables.

**Questions to settle (triage):**
- Tolerance: from ticket 02's calibration.
- Snapping: only when the step is wider than twice the tolerance; else
  report the corners as ranges and test only what they can fail.
- AUC CIs (Hanley–McNeil, DeLong): DeLong needs the data. Out, unless a
  deterministic route turns up.

**Blocked by:** 02 (or a person digitising by hand), 04.

- [ ] Hand-worked examples first, as tests: a curve drawn from an
      invented table at small n (snaps exactly), one with the reported
      operating point off the curve
- [ ] Catalogue row (DTA addition)
