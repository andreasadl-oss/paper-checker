# 04: Cutoff tables: sensitivity can only fall and specificity only rise (DTA addition)

Status: ready-for-agent

Split from the ROC ticket (now 05), 2026-12-17. Text only, no figure.

**What to build:** A check on a table of sensitivity and specificity at
several cutoffs of one index test, on the same patients (common in DTA
papers). Moving the cutoff towards stricter positivity can only move
patients from test-positive to test-negative, so TP can only fall (or
stay) and TN only rise (or stay). Each row is a 2×2 table, so
`check_two_by_two` gives its possible (TP, TN); the table is flagged only
if no choice of one witness per row is monotone. Manual mode,
experimental, a subcommand and a TOML kind (`rows = [{ cutoff = "...",
sensitivity = "...", specificity = "..." }, ...]`), with the same n_pos,
n_neg (or n_total with prevalence) for every row.

**Decided at the split:**
- Rows are entered in order, loosest cutoff first. The check never
  reads the cutoff values or guesses the direction of positivity; the
  cutoffs are labels in the output only.
- Monotone, not strictly: equal counts in neighbouring rows are fine.
- Rounding as everywhere: a row's counts are all those its printed values
  allow; a flag holds only for every reading.
- A row whose own values fit no table makes the result INFEASIBLE,
  naming the row (`two-by-two`'s test, reported here because the rows are
  entered only once); the monotone test runs on the other rows and is
  shown in the evidence.
- Evidence: the first pair of rows that cannot be ordered, with their
  possible TP (or TN) ranges.
- Out of v1: the Youden "optimal" cutoff (needs a declaration that the
  table lists every cutoff); PPV/NPV per row (allowed as inputs, as
  `two-by-two` takes them, but not used for ordering).

**Hand examples (invented, ADR 0010), written first as tests:**
- n_pos = 40, n_neg = 60. Rows: 90.0% / 50.0% (TP 36, TN 30), 85.0% /
  66.7% (TP 34, TN 40), 87.5% / 80.0% (TP 35, TN 48). TP rises from 34
  to 35 at a stricter cutoff: INFEASIBLE, rows 2 and 3 named. At one
  decimal with n_pos = 40, each sensitivity fits one count only.
- The same with row 3 at 82.5% / 80.0% (TP 33): FEASIBLE.
- Printed values that rise only through rounding: n_pos = 7, rows
  "85.7%" then "86%": both are 6/7, so FEASIBLE, though the printed
  sensitivity rises.
- n_total and prevalence instead of n_pos and n_neg: the same table,
  through every split `two-by-two` allows.

- [ ] The examples above as tests, arithmetic in comments
- [ ] Check in `checks/`, pure, reusing `check_two_by_two`'s witnesses
- [ ] CLI subcommand, TOML kind, README paragraph
- [ ] Catalogue row (DTA addition, after A1)
