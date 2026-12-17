# 03: AUC grain: an empirical AUC is a count over n_pos × n_neg (DTA addition)

Status: needs-triage

Split from the ROC ticket (now 05), 2026-12-17. Text only, no figure.

**What to build:** GRIM for the AUC. The empirical (trapezoidal) AUC is
the Mann–Whitney U over n_pos × n_neg: the share of (positive, negative)
pairs ranked correctly, ties counting ½. So AUC × 2 × n_pos × n_neg is a
whole number (AUC × n_pos × n_neg if there are no ties). Manual mode,
experimental, a subcommand and a TOML kind like the other checks.

**Hand example:** n_pos = n_neg = 10, so the AUC steps by 1/200 = 0.005.
A printed 0.873 ([0.8725, 0.8735]) holds no multiple of 0.005 (0.870,
0.875): INFEASIBLE. 0.875 and 0.87 are FEASIBLE.

**Power vanishes fast.** At 3 decimals the check can fail only when
n_pos × n_neg < 500 (ties possible) or < 1,000 (no ties); above that,
NOT_CHECKABLE (ADR 0012). Small pilot DTA studies only.

**Declarations (never guessed):** the AUC is empirical, not binormal or
smoothed (off the grid), like `integer_data`; ties possible or not
(default: possible, the weaker check). n_pos and n_neg, or n_total with
the prevalence (every split `check_two_by_two` allows).

**Questions to settle:** whether a check this weak is worth its own
subcommand, or belongs as an extra input on `two-by-two`.

- [ ] The hand example and a NOT_CHECKABLE one, as tests first
- [ ] Property test: every U from SciPy's `mannwhitneyu` on generated data
      gives an AUC the check accepts
- [ ] Catalogue row (DTA addition)
