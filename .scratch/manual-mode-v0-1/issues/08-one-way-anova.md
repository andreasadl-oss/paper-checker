# 08: #13 One-way ANOVA from group summaries (§4.2.3)

**What to build:** A researcher can enter the means, SDs and ns of two or
more groups and a reported F and/or p for a one-way ANOVA, and learn
whether they agree. The F is recomputed from the summaries with every
rounded input treated as an interval. Available from Python, as a
`dtacheck` subcommand and as a TOML entry kind. Labelled experimental.

**Blocked by:** 05 (F-to-p and p-value groundwork).

**Status:** done

- [x] One module, one public function, keyword arguments (groups as a sequence of mean/SD/n); cites Heathers 2025 §4.2.3
- [x] Book's worked examples written first as tests, arithmetic in comments
- [x] Recomputed F range over the input intervals shown next to the reported F; p checked via the shared machinery from 05
- [x] `INFEASIBLE` only if no input combination within the intervals reproduces the reported F/p
- [x] Fewer than two groups, or neither F nor p reported → `NOT_CHECKABLE`
- [x] At least one infeasible, feasible and not-checkable case each; unusual-rounding cases where possible
- [x] Seeded property test: generated groups, honest F and p, conventional rounding, never `INFEASIBLE`
- [x] Registry entry (experimental), CLI subcommand with help, TOML entry kind, one in-process CLI test
- [x] Catalogue status for #13 updated

## Comments

**2026-12-14 (agent):** Implemented. Ready for human review.

The tests start from the book, checked on the rendered Zenodo PDF:
- §4.2.3 (pp. 16-17): means 1.52, 1.86, 1.33; SDs 2.5, 2.1, 0.94; n 20,
  21, 19. The calculator image shows SS 2.9058 / 222.8548, F 0.3716, p
  0.6913; R gives 0.3716134 / 0.6912792. All of it is consistent, so there
  is no erratum.
- §4.7.2 (pp. 32-33): the book recomputes one-way ANOVAs for four rows of
  Fujii and Shiga (2005) (retracted) and lists p = .9842, .77, .8335,
  .7251. All four fit, as does F = 0.0521.
- §10.6 (p. 56): Cheng et al. (2009), height 1.60 ± 0.08 / 0.07 / 0.04,
  p = 0.687. The book does not print the group sizes, so the test uses
  invented n = 100 per group. The test shows the book's point: printed
  identical means still allow p well below 1. With about 300 per group the
  book's corner gives p = .067, which matches its "p = 0.07". We can't
  check this without the real ns, so it is not recorded as a slip.

Decisions taken, open to review:
- **API:** `check_one_way_anova(groups=[Group(mean, sd, n), ...], f=None,
  p=None)`. `Group` lives in `reported.py` (the CLI builds it without
  importing a check) and is re-exported by the check module.
- **Ranges:** SSW comes from the SDs' ends. The smallest SSB is exact: min
  over c of sum(n·dist(c, interval)²), piecewise quadratic. The largest is
  exact over every corner up to 12 groups (4,096 corners, about 1 s at
  12). Above 12 it uses the upper bound min over c of sum(n·(|c − mid| +
  w/2)²). The bound never flags falsely, but it can be loose: in a
  3,000-case fuzz it was up to 6.6× the true maximum where the means'
  intervals overlap a lot, so flags can be missed with many groups. The
  fuzz also confirmed that both exact parts match brute force.
- **F and p together:** as in independent-t, p is recomputed from the F
  values that both the inputs and the reported F allow (`compare_joint`).
- **One method only:** the classic pooled-variance ANOVA from the book.
  **Welch's ANOVA is not tried**, although it is R's `oneway.test`
  default and an SPSS option. A paper that used it without saying so can
  be flagged. This is a known gap in the no-false-flag guarantee. It
  is stated in the module docstring, the explanation of a tier-1 result
  and the README. Adding it needs its own range search, because Welch's F
  and df are not monotone in the SDs.
- Reported df (the "2, 57" in "F(2, 57)") is not an input. It could be
  checked against k − 1 and N − k later.
- **CLI:** new input kind `groups`. On the command line it is `--group MEAN
  SD N`, repeated. In TOML it is `groups = [{ mean = "1.52", sd = "2.5", n
  = 20 }, ...]`. Text output now shows mappings as `key=value`, which also
  changes how participant-flow counts are echoed (formerly a Python dict).


**2026-12-14 (agent, after review):** Standards and spec reviews ran in
parallel.
- The spec review fuzzed 2,500 honest datasets with F only, p only and
  both: k from 2 to 13, n up to 5,000, signed means, zero-variance groups,
  and half-up, half-even and half-down rounding. It also tried edge cases:
  SD "0", F "0", p "= 1.000", n = 10^7. **No false flag.** It confirmed
  the exact SSB min and max against brute force, and that the >12-group
  bound is never below the true maximum.
- Fixed: the property test now also draws k = 12 (the exact path at its
  limit) and SDs that print as "0". The F-pins-p invariant is its own
  test. A CLI test pins the new participant-flow `name=value` echo.

Open, for the user to decide:
- **Welch's ANOVA** is not tried (see above). That leaves a known gap in
  the spec's "never flags honest numbers" guarantee. It needs a decision,
  ideally an ADR: add it as a second variant, or accept and document it.
- **Above 12 groups** the largest SSB is a sound bound, not exact. That
  departs from the spec line "Bounds are exact, not rules of thumb", so it
  needs sign-off.

Left as they are (judgement calls): duplicated helpers shared with
independent-t / f-to-p (`_narrowed`, F validation, vacuous-p test, percent
message, SD clamp). These belong in a later refactor into `recompute`,
like the deferrals in tickets 05 and 06. `independent-t` still takes flat
mean1/sd1/n1 rather than the new `Group`.

**2026-12-14 (decisions, with the user):**
1. **Welch's ANOVA added** as a second variant. Both are tried and the
   result is flagged only if neither fits.
2. **The >12-group bound is accepted for now.** It is noted in the module
   docstring and the catalogue, and filed as ticket 19 (needs-triage).

**2026-12-14 (agent): Welch's ANOVA.**
- Formula as R's `oneway.test(var.equal = FALSE)` (Welch 1951). SciPy
  1.15+ `f_oneway(equal_var=False)` gives the same F and p to the last
  digit. With two groups it is Welch's t-test (F = t²), and a test
  checks that against the split example from test_independent_t.py.
- **Ranges:** the numerator is a weighted spread with weights
  w = n/sd², and it never falls when a weight grows. So the classic
  exact min/max machinery is reused with the weights at their ends, now
  generalised from n to any weights. L (and with it B and df2) is bounded
  through each group's share w/W. L is at least (k − 1)²/(N − k) by
  Cauchy–Schwarz, so df2 stays finite when an SD may be 0. F's numerator
  and denominator are bounded separately, which can only widen F.
- **p over df2:** the F tail is *not* monotone in df2: in 66 of 1,600
  (x, d1) pairs I tried, it rose and then fell. So Welch's p extremes over
  df2's range are found numerically, with a 33-point grid and then
  `minimize_scalar`, and widened by 1e-7 relative. This is the one place
  in the check where a bound is found numerically, not proved. Everything
  else is exact rational arithmetic.
- **Speed:** the corner enumeration now runs on integers over a common
  denominator. It is exact and checked against the Fraction brute force on
  2,000 cases. A 12-group CLI run takes 0.8 s with both variants
  (it was 1.3 s with the classic variant alone), and the test file runs
  in about 6 s.
- **Tests:** one example where only Welch fits and one where only classic
  fits (3 groups, hand arithmetic), the two-group t-test equivalence, and
  F and p required from the same variant. The property test now generates
  honest Welch results too (800 cases). A further 8,000-case fuzz (n up
  to 3,000, k up to 13, half-up/even/down rounding, signed means, both
  variants) flagged nothing, not even tier 2.
- **Changed expectations, checked:** the book's §10.6 values (n = 100
  invented) reach p = .2570 under Welch (brute force: .25698; the check's
  bound .2565). So "p = .05" is now tier 2 (with truncated inputs), and
  the infeasible example uses ".02". For the book's own example, Welch's
  F range (0.506–0.595) misses 0.3716, so that example still matches
  only the classic variant.
- Dev extra now requires SciPy 1.15+ (for the property test only; the
  runtime still needs SciPy 1.10+).

**2026-12-15 (decision, with the user):** The >12-group bound is accepted
(ticket 19 closed as wontfix). Above 12 groups, the explanation now carries
a note that the check is weaker there. There is no separate warnings field
in the result shape; the note is part of the explanation, so it shows in
both text and JSON output.

