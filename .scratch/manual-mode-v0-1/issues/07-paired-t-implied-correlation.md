# 07: #17 Paired t-test with implied correlation (§4.2.2)

**What to build:** A researcher can enter paired-sample summaries (the two
means and SDs, n) with a reported t and/or p, and learn the range of
correlations between the measurements that those numbers imply. If every
reading needs a correlation outside [-1, 1], the result is `INFEASIBLE`.
The evidence shows the implied correlation range. Available from Python,
as a `dtacheck` subcommand and as a TOML entry kind. Labelled
experimental.

**Blocked by:** 05 (F-to-p and p-value groundwork).

**Status:** done

- [x] One module, one public function, keyword arguments; cites Heathers 2025 §4.2.2
- [x] Book's worked examples written first as tests, arithmetic in comments
- [x] Implied correlation computed over all inputs within their rounding intervals and over one- and two-sided p; `INFEASIBLE` only if the whole implied range lies outside [-1, 1]
- [x] Evidence: implied correlation range, variants tried and matched
- [x] An example where only the one-sided reading fits, and one where only the two-sided reading fits
- [x] At least one infeasible, feasible and not-checkable case each
- [x] Seeded property test: generated correlated pairs, honest summaries and t, conventional rounding, never `INFEASIBLE`
- [x] Registry entry (experimental), CLI subcommand with help, TOML entry kind, one in-process CLI test
- [x] Catalogue status for #17 updated

## Comments

**2026-12-14 (agent):** Implemented. Ready for human review.

`checks/paired_t.py` (`paired-t`). The tests start from both of the
book's §4.2.2 examples, checked on the rendered Zenodo PDF (pp. 13–15).
- **Worked example** (n = 10, 14.5 (3.03) vs 13.3 (5.46), p = .382):
  feasible two-sided only. The implied r is .5713 to .7479, which holds
  the data's .662.
- **Afsharpour et al. (2019), propolis group** (p = .604): two-sided
  needs r from 1.002 to 1.004, and a one-sided p cannot be above .5.
  Infeasible, as the book says.
- **New errata entry 9 (possible):** "-1.2/1.31, which is t=0.92" drops
  the sign.

Decisions taken, open to review:
- **How the tier is computed:** with the shared `compare_joint`. Over r
  in [-1, 1], sd_diff runs from |sd1 − sd2| to sd1 + sd2, which gives the
  |t| range, and p follows from it. A variant fits if and only if its
  implied correlations meet [-1, 1], so this is the same test as the
  ticket's, with truncation (tier 2) and the float tolerance included.
- **The implied r range is evidence only:** one per variant, under
  conventional rounding. It peaks at a corner of the SD box. Its lowest
  point is at a corner or at an edge point, sd2 = sqrt(sd1² − n d²/t²);
  a test covers the edge case. The code was checked against a
  brute-force grid on 3,000 random boxes here, and on 5,016 more in the
  spec review.
- **Variants:** with a p, two-sided and one-sided; with t alone, one
  variant, "paired t". The one-sided rule is the one ticket 06 settled:
  the tail in the data's direction, at most .5. A one-sided p above .5
  shows "r none".
- **Display:** more digits are printed when 4 significant digits would
  show an impossible bound as exactly ±1.
- **Shared code:** the t helpers shared with independent-t
  (`Unsigned`, `abs_difference`, `t_range`, `narrowed`, `p_range`,
  `TAILS`) moved to `checks/_t_tests.py`. The independent-t tests are
  unchanged and still pass.

**2026-12-14 (agent, after review):** The standards and spec reviews ran
in parallel.
- **Spec review:** it fuzzed 18,000 honest paired cases. Settings: n
  from 2 to 200, rho in [−1, 1] including ±1, SDs printed as "0", t
  alone, p alone or both, and every p form. None was flagged, and no
  input raised an exception. Its one finding is fixed: outward rounding
  printed an impossible range as "1.000 to 1.003", and there is now a
  test for it.
- **Standards review:** no hard violations. These smells are fixed:
  - `_t_method`, a middle man, is gone.
  - Each variant's tails are now passed explicitly, not looked up by
    variant name.
  - The docstrings say "variant" instead of "reading", which clashed with
    `recompute.Reading`.
  - `unsigned()` is now computed once.

Left as they are:
- The validation preamble (n, percent, negative SD, vacuous p, the
  NOT_CHECKABLE return) is now repeated in independent-t and paired-t.
  It belongs with the validator refactor that tickets 05 and 06 already
  deferred.
- `ImpliedCorrelation.r` stays text ("lo to hi" or "none"), like
  `MethodTried.recomputed`. A float range could be infinite, and the
  JSON output would then not be valid JSON.
