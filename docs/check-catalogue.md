# Check catalogue: ranked for diagnostic-accuracy papers

Source: the data techniques in Heathers, J. (2025). *An Introduction to
Forensic Metascience*. https://doi.org/10.5281/zenodo.14871843 (free; web
version at https://jamesheathers.curve.space/). Two DTA-specific checks
not in the book are added at the end.

**This is a draft ranking.** It's a judgement about how often each check
should apply to diagnostic-accuracy (DTA) papers. The pilot (about 50 papers)
replaces the guesses in the "Applies" and "Extraction" columns with measured
numbers, and the order is then re-ranked by applicability × extraction
reliability. That ranking picks the **thesis core**; manual mode ships
every deterministic check that passes the release gate (ADR-0001).

## Rules

- **Deterministic checks** (✓) prove impossibility and return a tier. They
  are the only checks in the thesis and the pipeline.
- **Probabilistic checks** (*P*) give "unlikely", not "impossible". Manual
  mode only, as an experimental *signal*, never a tier, and each needs a
  calibration test on simulated data (ADR-0005).
- **Release gate** (ADR-0007): the hand-worked examples, including the
  book's own where they exist, pass as unit tests, plus `scrutiny`
  agreement where they overlap. In the pipeline, extraction of the check's
  inputs must also be ≥ 95% correct on **held-out** hand-verified papers,
  never on the pilot papers.
- **Status:** `todo` → `tests` (hand examples written) → `impl` → `gated`.

## Ranked list

Applies: how often the inputs appear in a typical DTA paper (H / M / L).
Extraction: how hard it is to pull the inputs reliably (easy / medium / hard).

| # | Check | What it tests | Det. | Applies | Extraction | Status | Notes for DTA papers |
|---|---|---|---|---|---|---|---|
| 1 | Reconstructing contingency tables | A whole-number 2×2 table reproduces sens/spec/PPV/NPV/accuracy/prevalence at the reported precision | ✓ | H | medium | **impl** | The core check. `checks/contingency.py`. Needs the book's worked example added as a test. |
| 2 | Sample and cell size mysteries | Totals, subtotals and exclusions reconcile across abstract, flow diagram, tables | ✓ | H | hard | todo | STARD flow diagrams make this very applicable. The hard part is that the numbers are spread across the paper. |
| 3 | Simple numerical errors | Percentages sum to ~100%, ranges are coherent (min ≤ median ≤ max), etc. | ✓ | H | easy | todo | Cheap, broad and good for a first win. Watch for multi-response items, which legitimately sum to more than 100%. |
| 4 | Reconstructing prevalence | GRIM on percentages: which n can produce "37.5% female"? | ✓ | H | easy | todo | Every demographics table has these. Shares its rounding logic with #1. |
| 5 | Chi-squared tests | Reported χ² / p matches Pearson, Yates or Fisher from the counts | ✓ | M | medium | todo | Cases-vs-controls categorical comparisons in Table 1. Must try all three variants before flagging. |
| 6 | Independent-sample t-tests | p matches t recomputed from means, SDs, ns | ✓ | M | medium | todo | Age and scores, cases vs controls. Must try Welch and Student before flagging. |
| 7 | GRIM | Mean possible given integer data and n | ✓ | M | medium | todo | Only for integer-scored scales (e.g. questionnaire totals). Never for age, BMI or lab values: the main false-positive trap. |
| 8 | GRIMMER | SD consistent with integer data and n | ✓ | M | medium | todo | Same applicability as #7. Known bugs in one published variant, so test it carefully. |
| 9 | The "quick" SD check | SD ≤ about half the range | ✓ | M | easy | todo | Needs min/max reported, which is less common. |
| 10 | Confusing SD and SE | Reported SD is really an SE (or the reverse) | ~ | M | easy | todo | Partly judgement-based: implausibly small "SD" given n. Decide a deterministic rule or drop it. |
| 11 | STALT | "p < 0.05" hides a much smaller recomputed p | ✓ | M | medium | todo | Depends on #5/#6 being implemented first. |
| 12 | Other recalculable statistics | Z and Q values match their p-values | ✓ | L | easy | todo | Z-tests for AUC comparisons (e.g. DeLong) appear in some DTA papers. |
| 13 | One-way ANOVA | F and p match group summaries | ✓ | L | medium | todo | Multi-group DTA designs are rare. |
| 14 | Checking regression statistics | Coefficient, SE, t/z and p agree | ✓ | M | medium | todo | Logistic models in multivariable diagnostic papers. Mixed OR / log-OR reporting is a trap. |
| 15 | DEBIT | Mean and SD of binary variables are compatible | ✓ | L | medium | todo | Only when binary covariates are reported with mean/SD. |
| 16 | StatCheck | APA-formatted t, F, χ², Z, Q recalculation | ✓ | L | easy | todo | Medical journals rarely use APA style. Reuse the logic, not the parser. |
| 17 | Within-subjects t-tests | Paired results consistent, implied correlation valid | ✓ | L | medium | todo | Test–retest reliability sections only. |
| 18 | Two-way ANOVAs etc. | F-to-p conversion is correct | ✓ | L | medium | todo | Rare in DTA papers. |
| 19 | Converting mean (SD) ↔ median (IQR) | Approximate conversion between summary formats | ✗ | M | easy | out | Approximate by design, so it can't prove impossibility. |
| 20 | SPRITE | Reconstructs plausible integer datasets | ~ | L | medium | later | A reconstruction tool, not a pass/fail check. Useful for case studies. |
| 21 | CORVIDS | Exhaustively reconstructs all integer datasets | ✓ | L | medium | later | Too slow at large n, and better done by hand for single cases. |
| 22 | RIVETS | Recalculated statistics more consistent than chance suggests | P | L | hard | later | Probabilistic. Needs FDR control across papers. |
| 23 | Table 1 p-value tests (incl. Carlisle-Stouffer-Fisher, Bayesian) | Baseline p-values too homogeneous for randomisation | P | — | — | **invalid** | Assumes randomisation. In case-control DTA designs, cases and controls are *meant* to differ, so these tests would flag honest papers. |
| 24 | MVRNORM correlation reconstruction | Simulates data from a correlation matrix | ✗ | L | hard | out | Exploratory, not a check. |

### DTA-specific additions (not in the book)

| # | Check | What it tests | Det. | Applies | Extraction | Status | Notes |
|---|---|---|---|---|---|---|---|
| A1 | Confidence-interval recomputation | Reported 95% CI for sens/spec matches Wald, Wilson or Clopper–Pearson from a feasible 2×2 table | ✓ | H | medium | todo | Natural extension of #1: reuse its witness tables. Flag only if *no* standard method reproduces the CI. |
| A2 | Multiple-testing consistency | q ≥ p, BH recomputation, adjusted p ≥ raw p | ✓ | L | medium | later | Rare in DTA papers. Kept for the general tool. |

## Draft order of implementation

1 → 3 → 4 → A1 → 2 → 5 → 6 → 7/8 → the rest as time allows.

Reasoning: 1, 3 and 4 share the rounding-interval logic and have high
applicability. A1 reuses #1's output. 2 is the most valuable after #1 but has
the hardest extraction, so it comes after the pipeline has matured.
