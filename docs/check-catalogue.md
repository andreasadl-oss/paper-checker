# Check catalogue: ranked for diagnostic-accuracy papers

Source: the data techniques in Heathers, J. (2025). *An Introduction to
Forensic Metascience*. Version 1.0. https://doi.org/10.5281/zenodo.14871843
(CC BY 4.0; free; web version at https://jamesheathers.curve.space/). The
"Book §" column gives the section of the book each check comes from. Two
DTA-specific checks not in the book are added at the end. Slips found in the
book's examples are listed in [book-errata.md](book-errata.md).

**This is a draft ranking.** It's a judgement about how often each check
should apply to diagnostic-accuracy (DTA) papers. The pilot (about 50 papers)
replaces the guesses in the "Applies" and "Extraction" columns with measured
numbers, and the order is then re-ranked by applicability × extraction
reliability. That ranking picks the **thesis core**; manual mode ships
every deterministic check that passes the release gate (ADR-0001). The
ranking decides what the thesis covers. It does not decide the order in
which checks are built (see the last section).

## Rules

- **Deterministic checks** (✓) prove impossibility and return a tier. They
  are the only checks in the thesis and the pipeline.
- **Probabilistic checks** (*P*) give "unlikely", not "impossible". Manual
  mode only, as an experimental *signal*, never a tier, and each needs a
  calibration test on simulated data (ADR-0005).
- **Release gate** (ADR-0007): the hand-worked examples, including the
  book's own where they exist, pass as unit tests, plus `scrutiny`
  agreement where they overlap. In the pipeline, extraction of the check's
  inputs must also be ≥ 95% correct on **held-out** cross-checked papers (ADR 0024),
  never on the pilot papers. Planted-error detection joins the gate later.
- **Sidedness and notes** (ticket 23): every check that reads a p that
  can be one- or two-sided (now `z-or-q` for Z, `statistic-to-p` for t
  and r, `independent-t`,
  `paired-t`, `chi-squared` for a 2×2 table, `regression`) takes the
  `sidedness` input (not given, `two-sided`, `one-sided`, `greater`,
  `less`; a χ² only the first three). With nothing entered, a p is read
  as the book reads it: two-sided, or one-sided in the data's direction
  (at most .5), and when only the one-sided reading fits, or it fits
  rounded where the two-sided one needs truncation or rounding twice, the
  note `one-sided-not-stated` is set. The opposite tail (p above .5) is tried
  only when a one-sided test is stated. When a stated `greater` /
  `less` is INFEASIBLE and the opposite direction fits, the flag stays
  and the note `fits-opposite-direction` is set
  (`sidedness.notes_opposite_direction`). A
  note is not a tier and never counts as a flag (ADR-0003). A check added
  later that reads such a p must do the same. Checks whose p is an upper
  tail (F, Q, a bare χ²(df)) or that read no p take no sidedness.
- **Status:** `todo` → `tests` (hand examples written) → `impl` → `gated`.

## Ranked list

Applies: how often the inputs appear in a typical DTA paper (H / M / L).
Extraction: how hard it is to pull the inputs reliably (easy / medium / hard).

| # | Check | Book § | What it tests | Det. | Applies | Extraction | Status | Notes for DTA papers |
|---|---|---|---|---|---|---|---|---|
| 1 | Reconstructing contingency tables | 4.4.3 | A whole-number 2×2 table reproduces sens/spec/PPV/NPV/accuracy/prevalence at the reported precision | ✓ | H | medium | **impl** | The core check. `checks/contingency.py`. The book's worked example (63.7% vs 44.9%, N = 180) is a test. Printed cells TP/FP/FN/TN (any subset; issue 44) narrow the tables to those with exactly those cells; cells that disagree with n_pos/n_neg/n_total are INFEASIBLE with the sum in the explanation. A1 takes them too. PPV and NPV are tested by their declared source (issue 77, ADR 0018): `ppv_npv_from_sample` → the table; `ppv_npv_prevalence` → Bayes' rule (`checks/_bayes.py`); neither → a pair must share one prevalence, one alone is not tested; notes `fits-other-prevalence`, `fits-from-rounded-inputs`, `fits-if-swapped`. An accuracy that fits only as balanced accuracy is accepted (`fits-balanced-accuracy`). A sensitivity or specificity declared `averaged` or `unclear` over readers or folds is not tested, nor what rests on it (issue 83, ADR 0019; notes `averaged-not-tested`, `pooled-or-averaged-unclear`). The pipeline declares all three by rule (ADR 0020). What this costs: see below. |
| 2 | Sample and cell size mysteries | 4.1.3 | Totals, subtotals and exclusions reconcile across abstract, flow diagram, tables | ✓ | H | hard | **impl** | STARD flow diagrams make this very applicable. The hard part is that the numbers are spread across the paper. `checks/participant_flow.py`: named counts plus user-declared sum relations; tests include the book's Ballot et al. (1989) example. |
| 3 | Simple numerical errors | 4.1.1–4.1.2 | Percentages sum to ~100%, ranges are coherent (min ≤ median ≤ max), etc. | ✓ | H | easy | **impl** | Cheap, broad and good for a first win. Watch for multi-response items, which legitimately sum to more than 100%. `checks/simple_errors.py`: `percentage-sum` (runs only when mutual exclusivity is declared) and `summary-order`. `summary-order` also takes stated eligibility limits (read exactly), which is how the book's §4.1.2 example (BMI > 30 stated, minimum 23.0 reported) is caught. Both book examples are tests. In the pipeline `summary-order` takes a stated scale range or age limit from a rule (`stated-limits`, #49), and runs without one too; `percentage-sum` is not mapped (#49). |
| 4 | Reconstructing prevalence | 4.4.2 | GRIM on percentages: which n can produce "37.5% female"? | ✓ | H | easy | **impl** | Every demographics table has these. Shares its rounding logic with #1. `checks/grim_percentage.py` (`grim-percentage`): a share is k/n, GRIM on 0/1 data; runs only when the data are declared binary (`binary_data`), else NOT_CHECKABLE, as GRIM needs `integer_data`. With n: the fitting counts k in 0..n; with `max_n` instead: every n up to it that fits (at most 100,000), to infer the denominator. Exact rational arithmetic; closed rounding intervals (exact halves never flag); a fit only when truncated or rounded twice is tier 2 and listed apart. NOT_CHECKABLE when n × unit ≥ 1, or when `max_n` × unit ≥ 1 (that n always fits), unit on the proportion scale (ADR 0012); the n are still listed. Accepts "49.1%" or a proportion ".491"; a bare number above 1 is an input error. Book examples are tests: Ballot et al. (1989), 49.1% with n = 156–161 and the three lists of n up to 161 (§4.4.2 pp. 23–24). Agrees with R `scrutiny` 1.0.0 (`x_meaning = "percentage"`) on all 1,101 rows of `tests/fixtures/scrutiny/grim_percentage.csv` (8 fit only rounded twice, which `scrutiny` does not read: ADR 0003), every tier, the NOT_CHECKABLE boundary and the book's search over n. The declaration keeps out percentages that are not a count over n (a mean percentage, a percent change, a weighted or imputed share). With the count printed beside the percentage (`count`, #49) only the denominator is open: n alone (`n`), any whole number from the count up to `max_n` (some missing), and those listed in `denominators` (a row total, the whole sample); a flag only if the count over none of them prints as reported. Hand-worked and property tests: `tests/test_grim_percentage_count.py`. |
| 5 | Chi-squared tests | 4.2.5 | Reported χ² / p matches some test printed as "chi-squared" (Pearson, Yates, Fisher, …) from the counts | ✓ | M | medium | **impl** | Cases-vs-controls categorical comparisons in Table 1. `checks/chi_squared.py` (`chi-squared`). **When a value is tested** (ADR 0017, 0021): a printed χ², always; a p only if the paper names the test (`test`: `chi-squared`, which covers every test here, or `fisher`). An unnamed p beside a χ² has one note: `fits-ordinary-p` (that of the printed χ²), `fits-non-default-p` (another test here, or Bonferroni) or `fits-no-computed-test`. An unnamed p alone is NOT_CHECKABLE with the note `test-not-named`, and `fits-no-computed-test` when no test gives it. `other`: nothing is tested. The pipeline takes the name from the paper's words by rule (ADR 0020). **Tests tried** (the book names Pearson, Yates and Fisher; the others are printed next to them, or as "the" chi-squared test, by common software: issue #74): Pearson, G² and N−1 (MedCalc's) for every table. 2×2 also: Yates (capped at \|O − E\|, and not), corrected Mantel–Haenszel, the unpooled z² between rows and between columns; Fisher's exact p by small probabilities (R's `fisher.test`) and doubled, the mid-p of each, and SPSS's exact p of Pearson's χ²; one-sided, half the χ² p, Fisher's smaller tail and its mid-p (and, when a one-sided test is stated, the opposite tails). r×c also: trend N r² and linear-by-linear (N−1) r², scores 1 to k, 1 df; Fisher's exact test (no sides), by enumerating every table with the observed margins, as R's `fisher.test` (SciPy only simulates it), up to 3,000,000 tables, bounded before enumerating (ticket 20; user story 24); above that a p that no other test gives is set aside, never flagged, with the note `p-set-aside`. The χ² and p are matched separately (software prints every test in one table, and papers copy across rows). A trend χ² with other scores is at most N times the largest squared canonical correlation: an unnamed r×c χ² that fits nothing but is within that bound is NOT_CHECKABLE with the note `may-be-trend`, whatever the p beside it. Named `chi-squared`, no trend test is tried. The mapper leaves out a table stated paired (McNemar). Not computed, so a correct value can still be flagged beside an unnamed χ²: survey-weighted, stratified and McNemar χ², Williams- or Yates-corrected G². Hand-worked 2×2, 2×3 and 3×3 tables and R's `Job` example (p = 0.7827, above the cap) are tests, as are the book's §4.2.5 example (p = 0.02: Pearson .0243, Fisher .0225, Yates .0358) and §4.4.3 χ² (6.407, p = .011). **What it catches** (seeded simulation, invented data: Pearson's χ² to 2 decimals and its p, .002 to .95, to 3, each changed by 10–50% up or down; caught before #74 → now, #76 included). 1,000 2×2 tables, groups of 20–150: χ² 957 → 944; p with the test named 844 → 743, and as many of the same p unnamed carry `fits-no-computed-test`, none flagged. 500 tables of 2–4 rows by 3–4 columns, rows of 20–60: χ² named 500 → 497, unnamed and alone 500 → 285, unnamed with a right p 500 → 491 (since ADR 0021 as if alone); p named 257 → 254 (most of the rest are set aside), p beside a right χ² 257 → 253 (since ADR 0021 only if the test is named). Correct G² with its p: 761 of 1,000 and 483 of 500 flagged before, none now. |
| 6 | Independent-sample t-tests | 4.2.1 | p matches t recomputed from means, SDs, ns | ✓ | M | medium | **impl** | Age and scores, cases vs controls. `checks/independent_t.py` (`independent-t`): Student and Welch, one- and two-sided, are all tried, t and p apart, and a value is flagged only if none reproduces it. Printed means and SDs are intervals; the sign of t is ignored, and a one-sided test's direction is that of mean1 − mean2. The book's example (Afsharpour et al. 2019, energy at baseline: p = 0.311 against a recomputed .6269 two-sided, .3134 one-sided) is a test. **When a value is tested** (ADR 0022): the t only if its printed df is n1 + n2 − 2, or Welch's (with decimals, or named); the p only if declared the ordinary p (`ordinary_p`) with its test known: by that df or, for a p printed alone, by name (`test`). Otherwise not tested, and the p has one of the notes of row 16. Not run by the pipeline on a paper that speaks of log values. |
| 7 | GRIM | 4.4.1 | Mean possible given integer data and n | ✓ | M | medium | **impl** | Only for integer-scored scales (e.g. questionnaire totals). Never for age, BMI or lab values: the main false-positive trap. `checks/grim.py` (`grim`): runs only when the data are declared integer-valued (`integer_data`), else NOT_CHECKABLE. The grain is 1/(n × items), items averaged per participant; exact rational arithmetic; the printed mean is a closed interval (exact halves never flag), and a mean that fits only truncated or rounded twice is tier 2. When n × items ≥ 10^decimals every printed mean is possible, so the result is NOT_CHECKABLE rather than a pass (ADR 0012). Evidence: the nearest achievable means either side. Book examples are tests: 3.51 with n = 30, 29 (tier 2: the book's "failed to round correctly"), 28 (§4.4.1 p. 21); Bauer and Francis (2021), Table 1 (p. 22); 5.27 with n = 43–45 (§4.4.2 p. 22). Agrees with R `scrutiny` 1.0.0 on all 610 rows of `tests/fixtures/scrutiny/grim.csv` (2 fit only rounded twice, which `scrutiny` does not read: ADR 0003), every tier (see [scrutiny-fixtures.md](scrutiny-fixtures.md)). In the pipeline a rule (`integer-items`, #49) declares it from the stated items and their scoring, with n printed in the row itself. |
| 8 | GRIMMER | 4.6 | SD consistent with integer data and n | ✓ | M | medium | **impl** | Same applicability as #7. `checks/grimmer.py` (`grimmer`): runs only when the data are declared integer-valued (`integer_data`, with `items`), else NOT_CHECKABLE. The mean must pass GRIM; then a whole sum of squares Q must put the SD in its rounding interval, with the parity of the sum S, at least the least Q of n whole numbers with sum S, and, for n ≤ 4, one they reach (n = 2: 2Q − S² a square; n = 3 by exact search; n = 4: 4Q − S² not of the form 4^a(8b + 7), by Legendre's three-square theorem, checked against exhaustive search). Every S the mean allows is tried. The SD is tried with the denominator n − 1 and with n (Excel's STDEV.P, NumPy's default), and flagged only if impossible with both; one that fits only with n carries the note `fits-population-sd` (issue 81; what it costs: see below). Exact rational arithmetic; closed intervals (exact halves never flag); a fit only with the mean or the SD (or both) truncated or rounded twice is tier 2. NOT_CHECKABLE when neither value could fail: n × items ≥ 10^decimals for the mean; for the SD, it and every SD printed above it fit (its Q range starts at or above the least Q and is at least 2 long for n ≥ 5, 4 for n = 4; for n = 2 the SD interval is at least as wide as the step between reachable SDs; never for n = 3; asked for the denominator n, the more often untestable) (ADR 0012); when only the SD cannot fail, only the mean is tested. Evidence: witnesses (S, Q and the SD they give) and the nearest achievable SDs either side. The book's example (.90, 1.88, n = 30: Q = 127, §4.6 pp. 27–28) is a test. Agrees with R `scrutiny` 1.0.0 on 728 of the 745 rows of `tests/fixtures/scrutiny/grimmer.csv` (both values rounded, both truncated, and one of each; 4 fit only rounded twice, which `scrutiny` does not read: ADR 0003), every tier; on the other 17 we are milder, because the SD fits with the denominator n, which `scrutiny` does not try. The published variant with known bugs, `scrutiny` ≤ 0.6.1 (one sum, `round(mean × n)`), flags honest data (3.0, 1.23, n = 24) and accepts impossible values (no least Q, no reachability); neither is reproduced (`tests/test_grimmer.py`). In the pipeline: the rule of #7, and the spread labelled an SD. |
| 9 | The "quick" SD check | 4.1.5 | SD ≤ about half the range | ✓ | M | easy | **impl** | Needs min/max reported, which is less common. `checks/sd_range.py` (`sd-range`): the exact largest sample SD for n values in [min, max], sqrt(⌊n/2⌋⌈n/2⌉ / (n(n − 1))) × range, not "half the range"; tested at the widest range and smallest SD that the printed values allow. The book's example (min 10, max 20, n = 20: largest SD 5.130) is a test. With an optional mean (ticket 29) the bound is the exact largest SD of n values in the range with that mean (k at max, n − k − 1 at min, one in between), largest over the mean's rounding interval: tighter the nearer the mean is to an end. Shared with #10 (`checks/_sd_bounds.py`). |
| 10 | Confusing SD and SE | 4.1.4 | Reported SD is really an SE (or the reverse) | ✓ | M | easy | **impl** | `checks/sd_or_se.py` (`sd-or-se`): a mean with a spread labelled SD or SE (implied SD = SE × √n), n, and the bounds the data lie in, with their kind: `observed` (reported min and max, read as rounded), `stated` (a scale's range or eligibility limits, read exactly) or `declared` (the user's judgement, e.g. age 0 to 120, shown in the output). Too large: above the exact largest SD of n values in the bounds with that mean (never above Bhatia–Davis). Too small: only with observed bounds, below the exact least SD with both extremes present. Each bound at its widest over the rounding intervals. The tier is the labelled reading's; the evidence says whether the other label fits (a mislabel, "usually an honest mistake"). Without both bounds NOT_CHECKABLE. In the pipeline the bounds are `stated` only, from a rule (`stated-limits`, #49). The book's Heydendael et al. (2003) rows are tests (PASI 0 to 72 stated; age with declared 0 to 120). |
| 11 | STALT | 4.7.1 | "p < 0.05" hides a much smaller recomputed p | ✓ | M | medium | **impl** | Not a tier (imprecise, not impossible: ADR 0003), a note on every check that recomputes p (issue 30): `independent-t`, `paired-t`, `one-way-anova`, `chi-squared`, `f-to-p`, `z-or-q`, `regression`, `statistic-to-p`. `recompute.stalt`: when p is printed as a threshold (`<`, `<=`, or `= .000` read as below .0005) and every reading that fits the reported p (each method's own p range, `Comparison.readings`; per claim, so a flag resting on another value keeps the note, ADR 0013) lies wholly below threshold × 10^-k (`recompute.side_of`, leaning towards no note), the note `p-far-below-threshold`. k = 6 by default, a run setting (`--stalt-k`, `stalt_k` in TOML): the project's convention, since the book leaves the call to judgment and the preprint (Heathers and Meyerowitz-Katz 2024, OSF 10.17605/OSF.IO/2SP5B) gives, as far as could be checked, no numeric criterion; k = 6 catches both book examples (about 43 and 9 orders below). The evidence `threshold_gap` carries the gap whenever a threshold p has a fitting reading. Both book examples are tests (p. 30: t = 18.39, p = 1.3e-48, erratum 13; p. 31: p = 3.7e-13 Student, 7.1e-13 Welch). Known limit: a tiny p is often honest in a large study. |
| 12 | Other recalculable statistics | 4.2.7 | Z and Q values match their p-values | ✓ | L | easy | **impl** | Z-tests for AUC comparisons (e.g. DeLong) appear in some DTA papers. `checks/z_or_q.py` (`z-or-q`): Z is tried two- and one-sided (a minus sign gives the direction; without one Z may be |Z|, so it is left open), Q as the upper tail of χ²(df) (Cochran's Q, as StatCheck reads it); the printed statistic is an interval, so p is too. §4.2.7 has no worked example, so the tests are hand-worked; agrees with R `statcheck` 1.6.1 reading by reading on the 775 Z and Q rows of `tests/fixtures/statcheck/statcheck.csv` not printed as 0 and is never stricter on the other 25 (`tests/test_f_z_q_statcheck.py`, the same deliberate differences as #16); the book's "Q-value (pFDR)" gloss is possible erratum 10 (q-values belong to A2). **When p is tested** (ADR 0021): only if declared the ordinary p (`ordinary_p`; in the pipeline by the rule `ordinary-p`). Undeclared: NOT_CHECKABLE, with the note `fits-ordinary-p`, `fits-non-default-p` (Bonferroni) or `fits-no-computed-test`. |
| 13 | One-way ANOVA | 4.2.3 | F and p match group summaries | ✓ | L | medium | **impl** | Multi-group DTA designs are rare. `checks/one_way_anova.py` (`one-way-anova`): the classic (pooled-variance), Welch's and Brown-Forsythe's (F*) ANOVA are tried, F and p apart, and a value is flagged only if none reproduces it. F is recomputed over the rounding intervals of every printed mean and SD (smallest weighted spread of the means found exactly; largest exactly over every corner up to 12 groups, bounded above that, so the result then carries the note `bound-not-exact`: ticket 19), with p from the F tail. The book's §4.2.3 example (F = 0.3716, p = 0.6913) and its recomputed Fujii and Shiga (2005) rows (§4.7.2) are tests. **When a value is tested** (ADR 0022): the F only if its printed df is k − 1 and N − k, or Welch's or Brown-Forsythe's (with decimals, or named); the p only if declared the ordinary p (`ordinary_p`) with its test known: by that df or, for a p printed alone, by name (`test`). Otherwise not tested, and the p has one of the notes of row 16. Not run by the pipeline on a paper that speaks of log values. |
| 14 | Checking regression statistics | 4.2.6 | Coefficient, SE, t/z and p agree | ✓ | M | medium | **impl** | Logistic models in multivariable diagnostic papers. Mixed OR / log-OR reporting is a trap. `checks/regression.py` (`regression`): statistic = coefficient / SE over the rounding intervals, with the statistic read as |t| and, unless printed negative, as t² (SPSS's Wald χ², F(1, df)); a statistic printed negative must have the sign of B or ln OR (one way only: tables may print |t|); the coefficient as B, as an OR with the SE of ln OR, and as an OR with Stata's delta-method SE; p from z and t, two-sided and one-sided (in the data's direction, or a stated one: the sign of B, or OR > 1), with t at the given df or, when df is left out, any df (z tail to t(1) tail); flagged only if no variant fits. The statistic is tested only if named t, z or Wald (`statistic_name`), p only if declared the ordinary p (`ordinary_p`); else a note says what each fits (ADR 0023). Needs the statistic and p, or the coefficient and SE with either. `checks/odds_ratio_ci.py` (`odds-ratio-ci`, an extension: the book has no odds ratios): the estimate is the CI's midpoint on the log scale (OR = √(lower × upper)) or, for B, on the printed scale, over the rounding intervals. Only Wald CIs are symmetric, so the check runs only when the CI is declared Wald (`wald`), and is NOT_CHECKABLE otherwise (ticket 22 is about getting that coverage back). The book's §4.2.6 gives only the formula t = B / SE (pp. 19–20), no worked example, so the tests are hand-worked. |
| 15 | DEBIT | 6.1 | Mean and SD of binary variables are compatible | ✓ | L | medium | **impl** | Only when binary covariates are reported with mean/SD. `checks/debit.py` (`debit`): runs only when the data are declared binary (`binary_data`: coded 0/1, each participant counted once; never a weighted or imputed mean), else NOT_CHECKABLE. Some whole count of ones k in 0..n must give the mean (GRIM on the mean) and an SD in the SD's rounding interval, under the sample (n − 1) or the population (n) denominator; flagged only if neither fits, and `formulas` says which do. Exact rational arithmetic (SD² against the squared interval); closed intervals (exact halves never flag); a fit only with the mean or the SD (or both) truncated or rounded twice is tier 2. Never NOT_CHECKABLE with the declaration: no 0/1 data have an SD above √(n / (4(n − 1))), so the SD can always fail (ADR 0012). Evidence: witnesses (k/n and the SD it gives) and the nearest achievable SDs either side. Book examples are tests: every distinct row of Regnerus (2012) Table 1 (§6.1 p. 40; all 38, duplicates included, are in the scrutiny fixture; only the two SDs of .75 with mean .01 are flagged, as the book says) and Figure 9's seven points (scrutiny's `pigs3`, n = 1683; only 0.19, 0.35 is flagged). Agrees with R `scrutiny` 1.0.0 (`formula = "exact"`, `sd_sample` and `sd_pop` apart) on all 961 rows of `tests/fixtures/scrutiny/debit.csv` (9 fit only rounded twice, which `scrutiny` does not read: ADR 0003), tiers and the formulas that fit. |
| 16 | StatCheck | 4.3 | APA-formatted t, F, χ², Z, Q recalculation | ✓ | L | easy | **impl** | Medical journals rarely use APA style. Reuse the logic, not the parser: values are entered, no APA text is parsed. F, Z and Q are #18 and #12. `checks/statistic_to_p.py` (`statistic-to-p`): t(df), χ²(df) and r(df) against p without the data (a bare "χ²(1) = 3.2, p = .02" is common in medical papers, the counts often not given). The printed statistic is an interval, so p is too; t and r two- and one-sided (a minus sign gives t's direction, an unsigned t may be |t|; r's printed sign is its direction), χ² its upper tail; r read as t = r √df / √(1 − r²). df is a whole number, so a Welch t(386.25) is entered with df rounded down. The book's StatCheck output (§4.3 p. 20, four Welch t) is a test. Agrees with R `statcheck` 1.6.1 reading by reading (two- and one-tailed, `pZeroError = FALSE`) on the 1,169 of the 1,204 t, χ² and r rows of `tests/fixtures/statcheck/statcheck.csv` whose statistic is not printed as 0, and is never stricter on the other 35; the differences (a one-sided fit accepted with a note, "= .000" read as p < .0005, a statistic printed as 0 read as its whole interval, truncation and rounding twice as tier 2) only ever mean fewer flags. Its "decision error" (reported and recomputed p on opposite sides of alpha) is the note `decision-error` on every check that recomputes a p (Checks v0.2), stricter by design: no reading fits and **every** reading tried, over the statistic's whole interval, is on the other side; alpha is a run setting (.05). On all 2,404 rows, every note is a statcheck decision error, and every statcheck decision error without one has a reading that fits, keeps the conclusion or touches alpha, or a claim that straddles alpha (`tests/test_decision_error_statcheck.py`). **When p is tested** (ADR 0021): only if declared the ordinary p (`ordinary_p`; in the pipeline by the rule `ordinary-p`). Undeclared: NOT_CHECKABLE, with the note `fits-ordinary-p`, `fits-non-default-p` (Bonferroni) or `fits-no-computed-test`. |
| 17 | Within-subjects t-tests | 4.2.2 | Paired results consistent, implied correlation valid | ✓ | L | medium | **impl** | Test–retest reliability sections only. `checks/paired_t.py` (`paired-t`): the reported t and/or p, read two- and one-sided, imply a range of correlations between the two measurements; flagged only if every reading needs one outside [-1, 1]. Printed means, SDs, t and p are intervals; the sign of t is ignored, and a one-sided test's direction is that of mean1 − mean2. Both book examples are tests: the worked example (n = 10, p = .382: r .571 to .748) and Afsharpour et al. (2019), propolis group (p = 0.604 needs r 1.002 to 1.004 two-sided and cannot be one-sided in the data's direction: INFEASIBLE, as the book concludes; only a test stated one-sided the other way, `greater`, would fit, at r .53). **When a value is tested** (ADR 0022): the t only if its printed df is n − 1; the p only if declared the ordinary p (`ordinary_p`) with its test known: by that df or, for a p printed alone, by name (`test`). Otherwise not tested, and the p has one of the notes of row 16. Not run by the pipeline on a paper that speaks of log values. |
| 18 | Two-way ANOVAs etc. | 4.2.4 | F-to-p conversion is correct | ✓ | L | medium | **impl** | Rare in DTA papers. `checks/f_to_p.py` (`f-to-p`): the printed F is an interval, so p is an interval too, compared with the claim the printed p makes ("< .001", "= .000", "n.s." read by `ReportedP`). Built with the shared recomputation machinery (`recompute.py`) the later statistic checks reuse. Both book examples (Gino and Moore 2007: F(1,23) = 6.193, p = .021; F(1,60) = 28.55, p < .0001) are tests. Agrees with R `statcheck` 1.6.1 on the 370 F rows of `tests/fixtures/statcheck/statcheck.csv` not printed as 0 and is never stricter on the other 30 (`tests/test_f_z_q_statcheck.py`). **When p is tested** (ADR 0021): only if declared the ordinary p (`ordinary_p`; in the pipeline by the rule `ordinary-p`). Undeclared: NOT_CHECKABLE, with the note `fits-ordinary-p`, `fits-non-default-p` (Bonferroni, Greenhouse-Geisser) or `fits-no-computed-test`. |
| 19 | Converting mean (SD) ↔ median (IQR) | 5.1 | Approximate conversion between summary formats | ✗ | M | easy | out | Approximate by design, so it can't prove impossibility. |
| 20 | SPRITE | 5.2 | Reconstructs plausible integer datasets | ~ | L | medium | later | A reconstruction tool, not a pass/fail check. Useful for case studies. |
| 21 | CORVIDS | — | Exhaustively reconstructs all integer datasets | ✓ | L | medium | later | Too slow at large n, and better done by hand for single cases. |
| 22 | RIVETS | 4.5 | Recalculated statistics more consistent than chance suggests | P | L | hard | later | Probabilistic: manual mode only, as a signal (ADR-0005). Needs FDR control across papers. |
| 23 | Table 1 p-value tests (incl. Carlisle-Stouffer-Fisher, Bayesian) | 4.7.2–4.7.3 | Baseline p-values too homogeneous for randomisation | P | — | — | later | Manual mode only, as a signal (ADR-0005). Assumes randomisation, so it refuses to run on other designs: in case-control DTA designs, cases and controls are *meant* to differ, and these tests would flag honest papers. |
| 24 | MVRNORM correlation reconstruction | 6.2 | Simulates data from a correlation matrix | ✗ | L | hard | out | Exploratory, not a check. |
| 25 | Scatter plots: marker count | 7.1 | A scatter plot of one sample shows no more distinct markers than the reported n | ✓ | L | hard | **impl** | DTA papers plot an index test against a reference measure; scatter plots are commoner outside DTA. `checks/scatter_count.py` (`scatter-count`): the number of distinct markers, counted by a person (later, possibly by the figure reader of issue 36: an adapter, ADR 0002), and n. Overplotting and identical values only hide markers, so markers > n is INFEASIBLE and markers ≤ n FEASIBLE; fewer than n is never a flag. Runs only when the plot is declared one sample, one marker per participant (`one_sample`: no pooled groups, repeated time points or plotted summaries), else NOT_CHECKABLE. Only clearly separate markers count (a blob is one; legend symbols are not data). Extraction is "hard": counting is by hand until a figure reader exists. Recomputing statistics from the points is issue 38. Experimental; invented hand-worked examples (the book has no worked count). |
| 26 | Scatter plots: statistics from the points | 7.1 | A reported median, quartile or mean of a scatter plot's sample fits n points under the marks read from it | ✓ | L | hard | **impl** | `checks/scatter_stats.py` (`scatter-stats`): takes points, not an image (ADR 0002; the figure reader stays in `spikes/`, its adapter is issue 64): the distinct markers and overlap blobs read, each (x, y) in data units (a blob also its half-width and half-height, required), a tolerance per axis the user declares (shown in the output), and n. Model (go decision on issue 36, narrowed form): each mark (marker or blob) holds at least one point, never assumed two (the spike found a "distinct" marker hiding two more); the k = n − marks hidden points each lie under some mark: within the tolerance of a marker, within half-extent plus tolerance of a blob's centre (as do the blob's own points; centre ± tolerance alone is too narrow for a blob of several markers). Median, Q1, Q3 and mean of X and of Y (the user says which axis each printed value belongs to) are bounded exactly over every placement and every point within the tolerance (each is nondecreasing in every value, so the lowest and highest samples give the bounds); INFEASIBLE only when the printed value's rounding interval misses the bounds under every R quantile type 1–9 (ADR 0003), tier 2 when it fits only truncated or rounded twice. r (Pearson and Spearman) is a note only (`r-within-placements`, `r-outside-placements`, ADR 0013): its range over placements of the hidden points at mark centres (not an exact bound over the tolerance boxes), enumeration capped at 10,000 placements (the note says so). k < 0 is NOT_CHECKABLE, pointing to scatter-count (catalogue no. 25); also NOT_CHECKABLE without the declaration `one_sample` (one sample, the analysed one) and when only r is given (ADR 0012). Out: regression slope and intercept, SD, an IQR printed as one width. A tier rests on the declared tolerance (ADR 0014); calibrate on published figures before a flag rests on points read from an image. Book example (pp. 43–44, Figure 11, read by the spike's reader): the printed median 438 (IQR 354–555) fits, and the printed r = 0.8 meets the Pearson range 0.795–0.907 over the 2,024 placements, so the book's "would serve as a flag" does not survive the hidden points. Experimental. |

### DTA-specific additions (not in the book)

| # | Check | Builds on | What it tests | Det. | Applies | Extraction | Status | Notes |
|---|---|---|---|---|---|---|---|---|
| A1 | Confidence-interval recomputation | §4.4.3 (#1) | Reported 95% CI for sens/spec is what the method the paper names gives from a feasible 2×2 table | ✓ | H | medium | **impl** | Natural extension of #1. `checks/sens_spec_ci.py` (`sens-spec-ci`). **Tested only when three things are declared** (ADR 0016): the method the paper names (`method`), that the level is 95% (`level_95`) and one result per patient (`one_result_per_patient`); a flag names them. The pipeline declares them by rule, the last two by default (ADR 0020). Otherwise, or for a method not computed (`other`), NOT_CHECKABLE with a note: `fits-computed-method` (which; and whether only if truncated or rounded twice) or `fits-no-computed-method`. Computed, every variant accepted under its name: `wald` (z, or t with n − 1 df, the latter also with SE over n − 1; with continuity correction), `wilson` (plain; continuity-corrected as R's `prop.test`; Prism's Wilson/Brown; Hmisc's), `clopper-pearson` (also one-sided at x = 0 or n), `exact` (Clopper–Pearson, mid-p or Blaker), `jeffreys` (with or without 0 and 1 at the ends; modified; the 95% of highest density, as R's `binom`), `mid-p`, `likelihood-ratio`, `agresti-coull` (z² or plus four), `logit` (z or t; at x = 0 or n Clopper–Pearson or 0.5 added). Wald and Agresti–Coull limits outside [0, 1] are accepted as printed; mid-p and likelihood-ratio limits within the tolerance of R's root search (1.3 × 10⁻⁴) or PropCIs' grid (.0005 inwards). Every count x/n of a 2×2 table that fits the reported metrics is tried (each is put to `check_two_by_two` with its metric pinned, so the witness list is never cut short), and the CI is flagged only if no table and variant give both limits. Needs the metric itself; when only n_total is given and the CI fits more than one group size, the note `fits-several-n` names them (a CI far from every count still fails), and after 50 fitting counts the search stops listing more; sizes a printed prevalence rules out are dropped first, and above 100,000 possible counts nothing is tried (note `search-too-large`); no fitting table at all → NOT_CHECKABLE (the flag is #1's). 95% only. Experimental; hand-worked examples (the book has none). **What it catches** (seeded simulation, invented data: 360 honest intervals per named method, a variant drawn at random, n_pos 20–300 and known, sensitivity ≥ 60%, one decimal; then one limit moved by 0.1–1.0 points): fully declared, 3,111 of 3,240 altered intervals (96%) are flagged and none of the honest ones; of 360 each: Wald 349, Wilson 351, Clopper–Pearson 354, "exact" 332, Jeffreys 345, mid-p 341, likelihood ratio 345, Agresti–Coull 348, logit 346. Undeclared, none is flagged, and 2,852 of 3,240 (88%) carry `fits-no-computed-method`. In the pipeline the three facts are not extracted yet (#75), so every CI is NOT_CHECKABLE there. |
| A3 | AUC grain | §4.4.1 (#7), §4.4.3 (#1) | An empirical AUC is a count over 2 × n_pos × n_neg (Mann–Whitney U, ties ½), so only some values are possible | ✓ | M | easy | **impl** | GRIM for the AUC: the empirical (trapezoidal) AUC is U / (n_pos n_neg) (Bamber 1975; Hanley and McNeil 1982); applying GRIM's reasoning is ours, as far as we know unpublished. `checks/auc_grain.py` (`auc-grain`): grain 1/(2 n_pos n_neg), or 1/(n_pos n_neg) when declared without ties (`no_ties`); GRIM's arithmetic (`checks/_grim.py`), exact, closed intervals, a fit only truncated or rounded twice is tier 2. Runs only when the AUC is declared the apparent, empirical AUC on exactly these patients (`empirical_auc`; binormal, smoothed, partial, bootstrap-corrected, cross-validated, averaged, imputed or weighted AUCs, and AUCs on fewer patients, are off the grid), else NOT_CHECKABLE. n_total with the prevalence: every split the prevalence allows (rounded once or twice, or truncated, as `two-by-two` reads it) is tried, each shown with its grain and the nearest AUCs either side; flagged only if none fits; no split → NOT_CHECKABLE (the flag is #1's). NOT_CHECKABLE when the grain is no coarser than the printed unit: at 3 decimals n_pos n_neg ≥ 500 (≥ 1,000 without ties) (ADR 0012). Small studies only. Hand-worked examples (issue 34; ".87" at 10 × 10 is NOT_CHECKABLE, not FEASIBLE as the issue lists it, by ADR 0012) and a seeded property test on SciPy's `mannwhitneyu`. Experimental. |
| A4 | Cutoff tables | §4.4.3 (#1) | At stricter cutoffs of one test on the same patients, TP never rises and TN never falls | ✓ | M | medium | **impl** | Common in DTA papers (a table of sens/spec per cutoff). `checks/cutoff_table.py` (`cutoff-table`): rows entered loosest cutoff first, each a cutoff label and its printed metrics, with one n_pos/n_neg (or n_total and prevalence: every split `two-by-two` allows) for all rows. Each row's (TP, TN) are all `two-by-two`'s tables (`contingency.fitting_tables`, uncapped); flagged only if no choice of one per row is monotone (TP non-increasing, TN non-decreasing; equal counts fine), found by a dynamic programme over rows. FEASIBLE with every value rounded; tier 2 if only with truncation or rounding twice. A row that fits no table on its own makes the result INFEASIBLE and is named; the monotone test still runs on the other rows. Evidence: a monotone choice (witnesses) or the first pair of rows that cannot be ordered, with their TP or TN. The cutoffs are never read; when an INFEASIBLE table fits with the rows reversed (and every row fits on its own), the note `fits-reversed-order` (ADR 0013). PPV, NPV, accuracy are not used for the ordering; they narrow a row's tables only when declared from this sample (`ppv_npv_from_sample`) or, for accuracy, when it cannot be balanced accuracy (ADR 0018). A row may also give printed cells TP/FP/FN/TN (any subset, as in #1), which narrow its tables (`fitting_tables(..., cells)`); a row of cells alone is fine; cells that disagree with n_pos/n_neg leave the row without a table, named with the sum (`contingency.cell_conflicts`). The cells do not give the group sizes here. Out: the Youden cutoff. Invented hand-worked examples (issue 35). In the pipeline (#49) it runs on sets of comparisons that differ only in their cutoff (`pipeline/cutoff_sets.py`), sensitivity, specificity and printed cells only, sorted by cutoff and tried in both directions; flagged only if neither fits. Experimental. |
| A5 | ROC curves from the figure | §4.4.3 (#1), A4, §7.1 | Corners read from an empirical ROC curve lie on the grid (FP / n_neg, TP / n_pos), never fall, pass through the reported operating point and enclose an area that rounds to the reported AUC | ✓ | M | hard | **impl** | DTA papers often print ROC curves. `checks/roc_curve.py` (`roc-curve`): takes points, not an image (ADR 0002; the figure reader stays in `spikes/`, its adapter is issue 64): every corner in data units, in order from (0, 0) to (1, 1), a tolerance in data units the user declares (shown in the output; the spike's reader states half the line width plus half a pixel), n_pos and n_neg, optionally the reported sensitivity and specificity and the AUC as printed. Snapping rule (issue 39, kept in the go decision on issue 36): an axis snaps only when its step is wider than twice the tolerance; else corners are ranges of counts. Flags, each only when every curve within the tolerance fails (ADR 0003): a corner on no grid point (only on an axis that snaps); corners that fall (cutoff-table's monotone search, `cutoff_table.monotone_chain`, with the note `fits-reversed-order`); an operating point (`contingency.fitting_tables`, truncation and rounding twice tier 2) on no curve (on the polyline when every corner snaps, else in the box between neighbouring corners' counts); a printed AUC whose rounding interval misses the area (exact trapezoid when every corner snaps; else least and greatest area over monotone paths, by dynamic programme). Note `not-snapped` when an axis does not snap (ADR 0013). Runs only when one empirical curve of one test on exactly these participants is declared, every corner entered (`empirical_curve`; smoothed/binormal curves and figures with several curves are off the grid), else NOT_CHECKABLE; also NOT_CHECKABLE when nothing could fail (ADR 0012). n_total with the prevalence is not taken. Out: AUC CIs. A flag rests on the declared tolerance; the spike measured clean renders only, so calibrate on published figures before a flag rests on points read from an image. Invented hand-worked examples (issue 39; the book has no ROC example). Experimental. |
| A2 | Multiple-testing consistency | — | q ≥ p, BH recomputation, adjusted p ≥ raw p | ✓ | L | medium | **impl** | Rare in DTA papers. Kept for the general tool. `checks/multiple_testing.py` (`multiple-testing`): raw and adjusted p-values as printed (`ReportedP`: "< .001", "n.s." read as claims), one adjusted per raw, at least two tests (else NOT_CHECKABLE; different lengths are an input error). Adjusted ≥ raw is always tested (true of Bonferroni, Holm, Hochberg, BH, BY): a pair is flagged only if the whole adjusted claim lies below the whole raw claim; the pairs are named. The BH recomputation (R's `p.adjust(method = "BH")`) runs only when the values are declared BH over exactly these tests (`benjamini_hochberg`): Bonferroni, Holm and Storey q-values differ honestly, and a partial family has other ranks. Each BH value rises with every raw value, so its range over the raw intervals is BH of the lower ends to BH of the upper ends, computed exactly; a value is flagged only if that range misses its claim, and the evidence shows each range. Not tested: joint fit (values that each fit but not under one set of raw values). NOT_CHECKABLE also when every adjusted, or every raw, claim allows every p, and, without the declaration, when every raw value may be 0 (ADR 0012). Experimental; hand-worked examples (the book has none) and a seeded property test against SciPy's `false_discovery_control`. |

## What rounding twice costs

Since issue #76 a value that fits only if rounded twice is tier 2, not a flag
(ADR 0003). The table gives how many altered values each check flags, before
and after. Seeded simulation, invented data: 1,000 honest results per check,
each value rounded once, of which one printed value, drawn at random, is
altered. None of the honest results is flagged, before or after.

| Check | Data | Altered | Before | After |
|---|---|---|---|---|
| `two-by-two` | groups of 20–300; sens, spec, PPV, NPV to 0.1% | 1–10 units | 975 | 972 |
| `grim` | 1–7 scores, n 10–60; mean to 2 decimals | 1–10 units | 512 | 496 |
| `grimmer` | as `grim`, SD to 2 decimals | 1–10 units | 381 | 360 |
| `debit` | n 10–200; mean and SD to 2 decimals | 1–10 units | 869 | 865 |
| `grim-percentage` | n 20–300; to 0.1% | 1–10 units | 802 | 789 |
| `independent-t` | groups of 10–80; means and SDs to 1 decimal, t to 2, p to 3 | t or p, 10–50% | 937 | 929 |
| `one-way-anova` | three such groups; F to 2 decimals, p to 3 | F or p, 10–50% | 935 | 931 |
| `f-to-p` | F to 2 decimals, p to 3 | 10–50% | 998 | 998 |
| `statistic-to-p` | t to 2 decimals, p to 3 | 10–50% | 992 | 992 |
| `z-or-q` | Z to 2 decimals, p to 3 | 10–50% | 994 | 994 |
| `regression` | B, SE and Z to 2 decimals, p to 3 | 10–50% | 721 | 718 |
| `chi-squared` | 2×2, set-up in row 5: χ² | 10–50% | 948 | 944 |
| `chi-squared` | the same: p, test named | 10–50% | 747 | 743 |
| `sens-spec-ci` | set-up in row A1, fully declared, out of 3,240 | 1–10 units | 3,121 | 3,111 |

"Units" are of the last printed decimal; a percentage is a change up or down
by that share of the value, with p from .002 to .95. The loss is largest where
the grid of possible values is about as fine as the printed decimal, as in
`grim` and `grimmer`.

## What declaring the ordinary p costs

Since issue #78 a p beside its statistic can be a flag only if it is declared the
ordinary p (ADR 0021). Seeded simulation, invented data: 300 results per row, the
statistic to 2 decimals, p (.002 to .95) to 3. An altered p is changed by 10–50% up or
down. The last three columns give the note without the declaration, when nothing is
flagged: fits the ordinary p / only another method / none.

| p printed | Flagged when declared | Ordinary | Other | None |
|---|---|---|---|---|
| **Altered:** beside t | 282 | 18 | 18 | 264 |
| **Altered:** beside F, repeated measures | 289 | 11 | 75 | 214 |
| **Altered:** beside Z | 281 | 19 | 22 | 259 |
| **Altered:** beside Q | 292 | 8 | 0 | 292 |
| **Altered:** beside χ²(1), no table | 289 | 11 | 0 | 289 |
| **Altered:** beside r | 254 | 46 | 62 | 192 |
| **Altered:** beside χ², with its table (`chi-squared`) | 249 | 11 | 42 | 247 |
| **Correct:** ordinary, beside each of the first six | 0 | 300 | 0 | 0 |
| **Correct:** Bonferroni (× 3), beside t or χ² | 300 | 0 | 300 | 0 |
| **Correct:** Greenhouse-Geisser, beside F | 288 | 12 | 288 | 0 |
| **Correct:** Fisher's, beside χ²(1), no table | 292 | 8 | 15 | 277 |
| **Correct:** Yates's, beside χ²(1), no table | 300 | 0 | 50 | 250 |
| **Correct:** exact Mann-Whitney, beside Z | 218 | 82 | 0 | 218 |
| **Correct:** exact, beside Cochran's Q | 283 | 17 | 4 | 279 |
| **Correct:** Fisher's or Yates's, with the table (`chi-squared`) | 0 | 11 or 0 | 289 or 300 | 0 |

The correct p in the lower rows are flagged only if declared wrongly.

## What naming the statistic of a regression row costs

Since issue #80 (ADR 0023). Same set-up: 300 rows each, B, SE and the statistic to 2
decimals, p to 3. The columns give the rows flagged when the statistic is named, when
p is declared, and with both. With neither, no row is flagged; the last
two columns give how many then have the note `fits-no-computed-test`, by value.

| Row | Named | p declared | Both | Statistic fits nothing | p fits nothing |
|---|---|---|---|---|---|
| **Altered:** t, with df | 263 | 0 | 292 | 263 | 0 |
| **Altered:** z | 269 | 0 | 278 | 269 | 0 |
| **Altered:** p beside t, with df | 0 | 212 | 265 | 0 | 131 |
| **Altered:** p beside z, no df printed | 0 | 65 | 84 | 0 | 33 |
| **Correct:** t with df, or z | 0 | 0 | 0 | 0 | 0 |
| **Correct:** Firth's regression, penalised likelihood-ratio χ² | 214 | 0 | 222 | 214 | 0 |
| **Correct:** likelihood-ratio χ² | 174 | 0 | 174 | 174 | 0 |
| **Correct:** p from t with (clusters - 1) df, residual df entered | 0 | 144 | 248 | 0 | 66 |
| **Correct:** Bonferroni p (× 3) | 0 | 287 | 299 | 0 | 0 |

The correct rows are flagged only if declared wrongly.

## What the denominator n costs `grimmer`

Since issue #81 `grimmer` also accepts an SD computed with the denominator n.
Seeded simulation, invented data: 1–7 scores, one item, mean and SD to 2
decimals, 1,000 results per cell. An altered SD is moved by 1 to 10 units of
its last decimal. Cells give the flags before → now; the SDs were computed with
n − 1, unless stated.

| n | Correct, denominator n − 1 | Correct, denominator n | Altered |
|---|---|---|---|
| 5–25 | 0 → 0 | 571 → 0 | 573 → 358 |
| 12–60 | 0 → 0 | 160 → 0 | 176 → 77 |

Of the altered SDs, another 269 and 183 now carry the note
`fits-population-sd`. So do 711 and 310 of the correct SDs computed with n; the
rest also fit with n − 1. The `grimmer` row of the table above was measured
before this change.

## What the source of PPV and NPV costs

Since issue #77 `two-by-two` tests a PPV or NPV by its declared source (ADR
0018). Seeded simulation, invented data: 300 studies per row, 30–200 per group,
sensitivity and specificity from 60% to 98%, other prevalences 5% to 40%. An altered
value is moved by 1 to 10 percentage points. Each cell gives the flags with values
printed to 1 decimal / in whole percents.

| Values printed beside sensitivity and specificity | Before | Nothing declared | Declared from the sample | Declared at a stated prevalence |
|---|---|---|---|---|
| **Correct:** PPV and NPV, own table | 0 / 0 | 0 / 0 | 0 / 0 | – |
| **Correct:** PPV and NPV, other prevalence | 300 / 289 | 0 / 0 | – | 0 / 0 |
| **Correct:** balanced accuracy | 268 / 147 | 0 / 0 | – | – |
| **Altered:** PPV, beside NPV | 300 / 295 | 299 / 204 | 300 / 295 | 298 / 215 |
| **Altered:** NPV, beside PPV | 300 / 297 | 300 / 209 | 300 / 297 | – |
| **Altered:** PPV, alone | 300 / 295 | 0 / 0 | 300 / 295 | 286 / 215 |
| **Altered:** PPV and NPV swapped | 300 / 292 | 0 / 0 | 300 / 292 | – |
| **Altered:** sensitivity, beside PPV and NPV | 300 / 286 | 300 / 215 | 300 / 286 | – |
| **Altered:** accuracy | 300 / 297 | 299 / 262 | 299 / 262 | – |

The stated prevalence is printed in whole percents. The errors no longer flagged in the
"alone" and "swapped" rows are not lost: they carry a note.

**Averages** (issue #83, ADR 0019). Correct sensitivity and specificity, 1 decimal,
averaged: flagged with nothing declared 235 of 300 over 2 readers, 202 over 5
folds, 234 over 10 folds; declared `averaged` or `unclear`, 0.

## Order of implementation: the book's order

Checks are built in the order the book presents them, so that the code,
the tests and the book line up section by section, and each check's
module and tests cite the section they implement. A DTA addition comes
straight after the book section it builds on.

| Step | Book § | Check |
|---|---|---|
| 1 | 4.1.1–4.1.2 | #3 Simple numerical errors (summation, consistency) |
| 2 | 4.1.3 | #2 Sample and cell size mysteries |
| 2b | 4.1.4 | #10 Confusing SD and SE (added later: ticket 29, after #9, sharing its bound) |
| 3 | 4.1.5 | #9 The "quick" SD check |
| 4 | 4.2.1 | #6 Independent-sample t-tests |
| 5 | 4.2.2 | #17 Within-subjects t-tests |
| 6 | 4.2.3 | #13 One-way ANOVA |
| 7 | 4.2.4 | #18 Two-way ANOVAs etc. |
| 8 | 4.2.5 | #5 Chi-squared |
| 9 | 4.2.6 | #14 Checking regression statistics |
| 10 | 4.2.7 | #12 Other recalculable statistics |
| 10b | 4.3 | #16 StatCheck: t, χ² and r against p (added later: ticket 28, after #12, reusing its p machinery) |
| 11 | 4.4.1 | #7 GRIM |
| 12 | 4.4.2 | #4 Reconstructing prevalence |
| 13 | 4.4.3 | #1 Reconstructing contingency tables (implemented; book example is a test) |
| 14 | after 4.4.3 | A1 Confidence-interval recomputation |
| 14b | after 4.4.3 | A3 AUC grain (added in Checks v0.2) |
| 14c | after 4.4.3 | A4 Cutoff tables (added in Checks v0.2) |
| 15 | 4.6 | #8 GRIMMER |
| 16 | 6.1 | #15 DEBIT |
| 17 | — | A2 Multiple-testing consistency |
| 18 | 7.1 | #25 Scatter plots: marker count (added in Checks v0.2) |
| 18b | 7.1, after 4.4.3 | A5 ROC curves from the figure (added in Checks v0.2) |
| 18c | 7.1 | 26 Scatter plots: statistics from the points (added in Checks v0.2) |

After the deterministic checks and the pipeline: the probabilistic checks
for manual mode, §4.5 (#22) then §4.7.2–4.7.3 (#23), each with a
calibration test on simulated data (ADR-0005).

Skipped here (see the table above for why): §5 (#19, #20), §6.2 (#24).
§4.7.1 (#11, STALT) was added in Checks v0.2 as a note on the checks that
recompute p, not as a check of its own.

Manual mode v0.1.0 ships every check in the order above, each `impl`;
none is `gated` yet, since the full gate also needs extraction accuracy
on held-out papers, which needs the pipeline.
Only #1 is thesis core until the pilot ranks the rest.

Shared rounding logic (the reported-value module) is first needed at
step 1, and is built there.

## What the df rule costs

Since issue #79 a t or F beside group summaries is tested only if its printed df is
that of a test computed here, and p is matched apart from it (ADR 0022). Seeded
simulation, invented data: 300 results per number, groups of 10-80, means and SDs to 1
decimal, t or F to 2, p (.002 to .95) to 3, the true df printed (Welch's and
Brown-Forsythe's to 1 decimal), p declared ordinary. One value is altered by 10-50% up or
down. "Before" is without the rule. The numbers are how many are flagged.

| Test | Correct: before | after | t or F altered: before | after | p altered: before | after |
|---|---|---|---|---|---|---|
| Student | 0 | 0 | 284 | 265 | 281 | 204 |
| Welch, two groups | 0 | 0 | 284 | 265 | 282 | 219 |
| paired | 0 | 0 | 292 | 292 | 277 | 277 |
| classic ANOVA, three groups | 0 | 0 | 285 | 230 | 287 | 173 |
| Welch, three groups | 0 | 0 | 287 | 238 | 283 | 168 |
| Brown-Forsythe, three groups | 223 | 0 | 293 | 227 | 287 | 175 |

The loss is mostly in p: before, it also had to follow from the printed t or F. That is
what `statistic-to-p` and `f-to-p` test (the table above: 282 and 289 of 300). Without a
printed df nothing is flagged, the p beside the t or F included. Correct results of other models (ANCOVA, post hoc, paired,
two-way), with their true df, are never tested, so never flagged (`tests/test_by_df.py`).
