# 02: ROC curves and cutoff tables: AUC grain, monotone cutoffs, the curve's grid (DTA addition)

Status: needs-triage

**What to build:** Checks on what a DTA paper reports about the ROC
analysis of a continuous index test. Not in the book; a DTA addition
after §4.4.3 (#1) and §7.1 (ticket 01), like A1. Proposed 2026-12-17 in
the discussion on ticket 01. Three parts, from the cheapest (text only)
to the one that needs a digitised figure; triage may split them.

**A. AUC grain (text only, GRIM for the AUC).** The empirical AUC is the
Mann–Whitney U over n_pos × n_neg: the share of (positive, negative)
pairs ranked correctly, ties counting ½. So AUC × 2 × n_pos × n_neg is a
whole number (AUC × n_pos × n_neg without ties). Hand example: n_pos =
n_neg = 10, so the AUC steps by 1/200 = 0.005; a printed 0.873 ([0.8725,
0.8735]) holds no multiple of 0.005 (0.870, 0.875): INFEASIBLE. Power
vanishes quickly: at 3 decimals the check can fail only when n_pos × n_neg
< 500 (ties allowed) or < 1,000 (no ties), so most results are
NOT_CHECKABLE (ADR 0012). Applies only to the empirical (trapezoidal)
AUC: a binormal or smoothed AUC is off the grid. Needs a declaration,
like `integer_data`.

**B. Cutoff tables (text only, monotone counts).** DTA papers often list
sensitivity and specificity at several cutoffs, all on the same patients.
Raising the cutoff can only move patients from test-positive to
test-negative, so TP can only fall and TN only rise. Each row is a 2×2
table (`check_two_by_two` gives its possible TP and TN); flag only if no
choice of one witness per row is monotone. Also: a reported "optimal"
cutoff by Youden's index must have the largest sens + spec − 1 among the
rows, if the table lists every cutoff (declared, never assumed).
Probably the highest applicability of the three.

**C. The curve itself (needs digitising, ticket 01's adapter seam).** An
empirical ROC moves up in steps of 1/n_pos and across in steps of
1/n_neg. Checks: the reported operating point (sens, 1 − spec) must lie on
the curve within the tolerance; the step sizes must fit the reported
n_pos and n_neg (only at small n: at n = 100 a step is 1% of the axis,
about 4 px on a typical figure); the area under the digitised curve must
fit the reported AUC within the tolerance. A smooth curve is a fitted
(binormal) one, and none of the grid checks apply: the user declares
empirical.

**Questions to settle (triage):**
- Split into three tickets? A and B need no image and could join manual
  mode as soon as they are written; C waits for ticket 01's tolerance and
  calibration decision.
- A's declarations: empirical AUC; ties possible or not (default: ties
  possible, the weaker check).
- B: which direction is "positive above the cutoff" (declared per table);
  what to do with rows the paper rounds to the same cutoff.
- AUC CIs (Hanley–McNeil, DeLong): Hanley–McNeil is a formula from AUC,
  n_pos, n_neg, but papers mostly use DeLong, which needs the data. Out,
  unless a deterministic route turns up.
- Catalogue rows (DTA additions A3–A5?) and whether any of this is a
  thesis-core candidate (B looks applicable enough to rank).

**Blocked by:** none for A and B; 01 for C.

- [ ] Hand-worked examples first, as tests (the book has none): A's
      n = 10 + 10 example above and a NOT_CHECKABLE one; B with a
      monotone table, a broken one, and one that is broken only without
      rounding
- [ ] `scrutiny`-style agreement is not available; check A against
      SciPy's `mannwhitneyu` on generated data (every U gives a
      reachable AUC)
- [ ] Catalogue rows
