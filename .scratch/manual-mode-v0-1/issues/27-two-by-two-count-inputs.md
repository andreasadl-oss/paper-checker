# 27: Two-by-two: whole-number counts, and say why a zero denominator fails

**What to build:** `check_two_by_two` tests its counts only for being
negative. Found after ticket 24 (shared `whole_number` helper), which left
contingency alone because fixing it changes behaviour. Called from Python
or a `paper.toml` entry (the CLI parses counts as text first, so it is
safe):

- `n_pos=50.0` crashes with a raw `TypeError` instead of an `InputError`.
- `n_pos=True` is read as 1 and gives INFEASIBLE: a flag from nonsense
  input.

Counts go through `errors.whole_number(..., minimum=0)`, as in every other
check.

**A zero denominator stays INFEASIBLE** (user decision, 2026-12-16).
Hand example 8 (`test_undefined_metric_reported`) already expects it: with
n_pos = 0 no table has a sensitivity, so a printed one cannot come from any
table. That is an impossibility, not "nothing to test": ADR 0012 covers
inputs where no value could fail, and here every value fails. NOT_CHECKABLE
was considered and rejected, since it would hide a typo or a wrong
denominator, and would reverse a decision on a thesis-core check. What
changes is the explanation: when the group sizes are fixed and a reported
metric's denominator is 0 there (sensitivity with n_pos = 0, specificity
with n_neg = 0, accuracy or prevalence with no participants), it names
the metric and why, instead of the generic "no table fits". PPV and NPV
are left out: their denominators depend on the table.

**Blocked by:** none.

**Status:** done

- [x] A float or bool count is an `InputError` (tests first).
- [x] n_pos = 0 with a sensitivity: still INFEASIBLE, and the explanation
      says sensitivity is undefined with n_pos = 0.
- [x] Full suite and mypy pass.
