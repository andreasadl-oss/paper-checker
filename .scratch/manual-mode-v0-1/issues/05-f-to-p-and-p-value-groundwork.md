# 05: #18 F-to-p conversion (§4.2.4), plus the groundwork for every statistic-recomputation check

**What to build:** A researcher can enter an F statistic with its degrees
of freedom and a reported p (as printed: "= .032", "< .001", "= .000",
"n.s.") and learn whether the conversion is right. This is the simplest
recomputation check. It is used to build and prove the shared machinery
that the later recomputation checks (t, paired t, ANOVA, χ², regression,
Z/Q, CI, multiple testing) depend on:

- **p-value reading** in the reported-value module: inequalities ("< .001", "> 0.05"), "= .000" read as below half a unit, "n.s." read as p above the stated or conventional threshold;
- **rounded inputs as intervals**: a statistic is `INFEASIBLE` only if no input value within its rounding interval reproduces the reported value under any accepted rounding, with floating-point comparisons biased towards feasibility by a small tolerance;
- **methods-tried evidence**: which method variants were tried and which, if any, matched, plus the recomputed value range shown next to the reported value;
- **SciPy** as the one added runtime dependency, for distribution functions.

Available from Python, as a `dtacheck` subcommand and as a TOML entry
kind. Labelled experimental.

**Blocked by:** 01 (tracer bullet).

**Status:** done

- [x] SciPy added as the only new runtime dependency; R remains absent from runtime and tests
- [x] Reported-value module reads p-value forms "= .032", "< .001", "> 0.05", "= .000", "n.s." and returns the interval each claims. Direct tests only for forms no check exercises yet
- [x] A shared, documented way for checks to take rounded inputs as intervals and compare a recomputed range with a reported interval, with a small tolerance biased towards feasibility
- [x] A shared evidence shape for "methods tried / matched" and "recomputed range vs reported", reusable by later checks
- [x] F→p check: one module, one public function; F as a reported value; df as integers; cites Heathers 2025 §4.2.4
- [x] Book's worked examples written first as tests, arithmetic in comments
- [x] `INFEASIBLE` only if no F within its rounding interval gives a p consistent with the reported p; truncation-only fit gives `UNUSUAL_ROUNDING`
- [x] At least one infeasible, feasible and not-checkable case each; an example per p-value printed form
- [x] Seeded property test: F and p computed honestly from generated data, conventionally rounded at random precision, never `INFEASIBLE`
- [x] Registry entry (experimental), CLI subcommand with help, TOML entry kind, one in-process CLI test
- [x] Catalogue status for #18 updated

## Comments

**2026-12-14 (agent):** Implemented. Ready for human review.

Tests start from the book's §4.2.4 examples, checked on the rendered
Zenodo PDF (pp. 17–18; the quoted paragraphs are images): Gino and Moore
(2007), "F(1,23) = 6.193, p = 0.021" (R: 0.02050397) and "F(1,60) = 28.55,
p < 0.0001" (R: 1.486112e-06). Both are feasible. No slips found in this
section, so nothing was added to `docs/book-errata.md`. Arithmetic for every
hand example is in the comments of `tests/test_f_to_p.py`.

Decisions taken, open to review:
- **p-values:** a new `ReportedP` in `reported.py`, separate from
  `Reported` because a p claim is not always a rounded number. "= .032",
  "p = .032", ".032" are rounded values (truncation allowed for tier 2);
  "= .000" falls out as [0, .0005]. "<", "<=", "≤" give [0, t] and ">",
  ">=", "≥" give [t, 1], **closed** at the threshold (a p exactly at a
  printed threshold is never worth a flag), with the threshold read
  exactly, not as a rounded number. "n.s." / "ns" is [.05, 1]. For a
  stated threshold other than .05 the user enters the claim itself
  ("> .10") instead of an alpha option: fewer inputs, same meaning.
  A sign, a percent, a value above 1 or anything else is an input error.
- **Shared machinery:** `src/dtacheck/recompute.py`. A method variant is a
  function from a *reading* (`Reported.conventional` or
  `Reported.rounded_or_truncated`) to a `Range` of recomputed values;
  `compare(claim, methods)` tries every method under both readings and
  returns the tier and the evidence. Tolerance: the claimed interval is
  widened by 1e-9 relative (at least 1e-12) and open ends count as closed.
  `monotone_range` covers one-input monotone statistics; later checks with
  several inputs (t from means/SDs/ns) will need their own range search
  but reuse `compare`, `meets`, `Range` and the evidence shape.
- **Evidence shape** (`RecomputationResult`): `reported`,
  `reported_interval`, `recomputed` (outward-rounded, 4 significant
  digits), `methods_tried` (method, range, fit: "rounded" / "only if
  truncated" / "no") and `matched`.
- **F-to-p:** `check_f_to_p(f=, df1=, df2=, p=None)`, one method ("F upper
  tail"); one- and two-sided p do not apply to F. F below 0 inside its
  rounding interval is clipped to 0. No p, or a claim that allows every p
  ("> 0", "<= 1"), is `NOT_CHECKABLE`. Negative or percent F, df < 1 or
  not a whole number are input errors.
- **Tolerance test:** F(2, 6) printed "4" reaches F = 4.5, where the exact
  tail is (6/15)^3 = .064 but SciPy returns 0.06400000000000002; "p <=
  .064" must be feasible. Setting the tolerance to 0 fails that test.
  Using the printed F as exact (no interval) fails 5 tests, including the
  property test.
- **Registry/CLI:** new input kind `p`; new `Input.percent_allowed` so
  that `--percent` is not offered for a check whose only printed value is
  a test statistic.
- **Typing:** SciPy has no type information; `pyproject.toml` tells mypy
  to ignore its missing stubs rather than adding `scipy-stubs`.

**2026-12-14 (agent, after review):** Standards and spec reviews ran in
parallel. The spec review probed soundness (p "1"/"1.00" with F "0",
"= .0", huge F with an underflowing tail, df2 = 1e9, F at the .05
boundary) and found no false flag among the forms tested, but two real
problems, both fixed test-first:
- "≤ .001" was read as an exact threshold, so F(1,200) = 10.55 (p =
  .00136, printed ".001" and written "p ≤ .001") was flagged. "≤"/"<=" and
  "≥"/">=" now take their number as rounded ("≤ .001" is [0, .0015],
  "≥ .05" is [.045, 1]). Strict "<" and ">" stay exact. The tolerance test
  now uses "< .064".
- "> 1" and "< 0" (claims no p can meet) gave a tier-1 flag from a typo.
  They are now input errors.
- The property test now also prints p as "p = x", "≤ x" and ">= x", with up
  to 8 groups of up to 59. ">= 0.000" (a tiny p rounded to zero) is
  correctly `NOT_CHECKABLE`.

Standards fixes: the invalid-p tests go through the check, not
`ReportedP` directly; `fit` is a `Fit` enum (JSON value unchanged);
`Comparison.evidence()` derives its fields rather than listing them;
`c` renamed `comparison`; `_CONVENTIONAL_ALPHA` made private; numpy is
declared in the `dev` extra (the property test uses it).

Left as they are, open to review:
- "n.s." with a stated threshold other than .05 is entered as the claim
  ("> .10"), not through an alpha option.
- `ReportedP` has no separate `truncated()`; only `rounded_or_truncated()`
  is needed, and nothing would test it.
- R's "p < 2.2e-16" (an exponent) is refused as input, as `Reported`
  refuses exponents. Nothing is flagged.
- The input-kind switch in cli.py and the whole-number validation in
  `_df` (similar to sd-range's n) were not refactored here.

