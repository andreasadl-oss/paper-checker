# 10: #14 Regression statistics and OR CI log-symmetry (§4.2.6)

**What to build:** A researcher can enter a regression coefficient, its
SE, the test statistic and/or p (any subset of at least two) and learn
whether they agree. Separately, they can enter an odds ratio with its CI
and learn whether the CI is symmetric on the log scale. Both the OR and
the log-OR readings of the coefficient are tried, so papers that mix the
two are never flagged. Available from Python, as `dtacheck` subcommands
and as TOML entry kinds. Labelled experimental.

**Blocked by:** 05 (F-to-p and p-value groundwork).

**Status:** done

- [x] One module per check or one module with one public function per check, consistent with the registry; cites Heathers 2025 §4.2.6
- [x] Book's worked examples written first as tests, arithmetic in comments
- [x] Coefficient / SE / statistic / p: statistic = coef / SE checked over input intervals; p checked via the shared machinery (z and, when df is given, t)
- [x] OR CI: log-symmetry around the log OR checked over the rounding intervals of OR, lower and upper bound
- [x] Mixed reporting: examples where only the OR reading fits and where only the log-OR reading fits
- [x] Fewer than two related values supplied → `NOT_CHECKABLE`
- [x] At least one infeasible, feasible and not-checkable case for each check
- [x] Seeded property tests: honest estimates and CIs, conventional rounding, never `INFEASIBLE`
- [x] Registry entries (experimental), CLI subcommands with help, TOML entry kinds, one in-process CLI test each
- [x] Catalogue status for #14 updated

## Comments

**2026-12-15 (agent):** Implemented. Ready for human review.

**No book example.** §4.2.6 (pp. 19-20, checked on the rendered Zenodo
PDF) gives only the formula t = (B - B0) / SE and says p should follow
from t. It has no worked example, and the book says nothing about odds
ratios or CIs. So every test is hand-worked, with the arithmetic in the
comments. No erratum.

Two modules, one public function each (as the spec asks):
`checks/regression.py` (`regression`) and `checks/odds_ratio_ci.py`
(`odds-ratio-ci`, sourced as an extension of §4.2.6).

Decisions made while implementing (please confirm or reopen):
- **"Any subset of at least two" narrowed.** Only some pairs are related:
  the statistic and p, or the coefficient and SE with the statistic or p.
  A coefficient and SE alone, or a coefficient and p without the SE, rule
  nothing out, so they are `NOT_CHECKABLE`. A coefficient given without
  its SE is set aside, and the explanation says so.
- **Three coefficient readings, not two.** B, OR with the SE of ln OR,
  and OR with the delta-method SE of the OR (SE(OR) = OR SE(B)), which is
  what Stata's `logistic` prints. Without the third, honest Stata rows
  would be flagged. Each reading has a test where only it fits. They are
  also tried for linear models; that only ever removes a flag.
- **Sign of the statistic is ignored**, as in the t-test checks. Some
  tables print |t|, and under the OR reading the sign follows ln OR, not
  the printed value. So a sign mismatch between B and t is not caught.
- **p readings:** z, plus t(df) when df is given, each one- and two-sided
  (as the other checks do). A one-sided reading is accepted silently
  (ticket 21).
- **OR CI readings:** OR = sqrt(lower × upper), or B = (lower + upper) / 2
  for a CI printed on the log scale. A row with an OR and a log-scale CI
  (or B and an exponentiated CI) is flagged, since its CI does not belong
  to its estimate. The CI check needs the estimate and both limits; with
  fewer it is `NOT_CHECKABLE`. A lower limit above the upper is an input
  error.
- **Open risk: non-Wald CIs.** Profile-likelihood CIs (R's `confint` on
  a `glm`), exact and mid-p CIs are not symmetric on the log scale, so an
  honest one can be flagged. The INFEASIBLE explanation says so. A
  declaration guard (like `mutually_exclusive`) would remove the risk;
  not added, because the ticket asks for the check as specified.
- Property tests: 2,000 honest rows each, every subset of values, all
  three readings, z and t, one- and two-sided p; honest Wald CIs at 90,
  95 and 99%, OR or B. A further 40,000 cases (10 seeds) flagged nothing.

**2026-12-15 (code review, agent):** Standards and spec reviews ran on the
first commit. Fixed:
- **No df meant z only, so honest rows were flagged.** Regression tables
  often leave df out; t = 2.50, p = .027 (t(13)) was INFEASIBLE. Without
  df, p is now read from t with any df: from the z tail to the t(1) tail
  ("t, df not given"). This is wide (t = 1.96 two-sided allows .049 to
  .30), so without df only a p beyond both ends is flagged. The property
  test now leaves df out whatever distribution made p.
- The statistic's help no longer says "Wald": SPSS's "Wald" column is z²,
  and entering it as the statistic flags an honest row. The help and
  README now say to enter t or z.
- `Reported.is_negative` replaces a helper duplicated in both modules;
  the shared p help text is used in every registry entry that had it.

Open, for the user to decide (not changed):
- **SPSS Wald χ² (z²) and F = t² as a statistic reading.** Not tried, so
  such an input is flagged; only the help warns against it.
- **Non-Wald CIs** (profile likelihood, R's default `confint` on a glm):
  an honest one such as OR 2.10 (1.18 to 3.95) is flagged. Options: a
  declaration that the CI is Wald (NOT_CHECKABLE without it), or leave as
  is with the caveat in the explanation.
- **Sign of the statistic** is ignored, so B = -0.52 with t = 2.48 passes.
  It could be compared under the B reading when the statistic is printed
  negative.
- The narrowed "at least two" rule and the delta-method reading (above).

**2026-12-15 (decided with the user):**
- **Wald declaration (done).** `odds-ratio-ci` takes a `wald` declaration
  (`--wald`, `wald = true`); without it the check is NOT_CHECKABLE, as
  the percentage-sum check does without `mutually_exclusive`. Getting the
  coverage back is ticket 22 (needs-triage).
- **Squared statistic (done).** A statistic printed without a minus sign
  is also read as t² (SPSS's "Wald" χ², an F(1, df)); p then comes from
  sqrt(statistic). The cost is power: a wrong statistic can match some
  reading squared (e.g. "2.58" with B 0.52, SE 0.21 fits the
  delta-method reading as t²). A quarter of the property test's rows print
  t².
- **Narrowed "at least two" rule and the delta-method reading:**
  confirmed.
- **Sign of the statistic (done, one way).** A statistic printed negative
  is compared with its sign: it fits only a reading that is negative there
  (B < 0, or OR < 1). One printed without a sign is compared as |t|, since
  tables may print |t|. B = 0.52, t = -2.48 is now flagged (the OR reading
  gives -3.0 to -3.2, the delta reading -1.6). A quarter of the property
  test's rows print |t|.
- **Power cost of t² (measured, 3,000 corrupted rows each):** with the
  coefficient and SE, a wrong p is flagged as often either way (46.5% vs
  46.9% without the t² reading), since p is tied to B / SE; a wrong
  statistic 85.0% vs 89.6%. With only the statistic and p, a wrong p
  42.9% vs 46.4%.
