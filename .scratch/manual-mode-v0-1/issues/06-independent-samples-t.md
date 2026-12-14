# 06: #6 Independent-samples t-test (§4.2.1)

**What to build:** A researcher can enter two groups' means, SDs and ns
and a reported t and/or p, and learn whether any standard reading
reproduces them. Student and Welch, one- and two-sided are all tried, and
the result is flagged only if none matches. The output shows which
variants were tried and which matched, and the recomputed range next to
the reported value. Available from Python, as a `dtacheck` subcommand and
as a TOML entry kind. Labelled experimental.

**Blocked by:** 05 (F-to-p and p-value groundwork).

**Status:** done

- [x] One module, one public function, keyword arguments; means/SDs/t/p as reported values, ns as integers; cites Heathers 2025 §4.2.1
- [x] Book's worked examples written first as tests, arithmetic in comments
- [x] Uses the shared interval and methods-tried machinery from 05; rounded means and SDs never cause a false flag
- [x] For each variant (Student two-sided, Student one-sided, Welch two-sided, Welch one-sided) an example where only that variant matches
- [x] Neither t nor p reported → `NOT_CHECKABLE`
- [x] At least one infeasible, feasible and not-checkable case each; unusual-rounding cases where possible
- [x] Seeded property test: two generated samples, honest t and p, conventional rounding at random precision, never `INFEASIBLE`
- [x] Registry entry (experimental), CLI subcommand with help, TOML entry kind, one in-process CLI test
- [x] Catalogue status for #6 updated

## Comments

**2026-12-14 (agent):** Implemented. Ready for human review.

Built on ticket 05, which was finished on its own branch but not yet
merged into main. That branch is merged into this one, so this branch
holds both tickets.

The tests start from the book's §4.2.1 example, checked on the rendered
Zenodo PDF (pp. 11–12; the table and calculator output are images).
Afsharpour et al. (2019), energy at baseline: 2060.10 ± 411.40 vs
2115.03 ± 457.96, n = 30 each, P1 = 0.311. The recomputed p is .6269
two-sided and .3134 one-sided, under Student and Welch alike, so no
variant fits: infeasible, as the book concludes. One possible slip is
recorded as `docs/book-errata.md` entry 8: the book's R code pairs Welch's
standard error with Student's df. That is harmless with equal ns.

Decisions taken, open to review:
- **Variants:** with a p: Student/Welch × two-/one-sided, all four. With
  t alone: Student and Welch only, since t cannot tell one-sided from
  two-sided. A one-sided p is the tail in the data's direction (≤ .5); a
  one-sided test in the opposite direction (p = 1 − tail) is not tried and
  is flagged. Decided with the user: keep it that way (see below).
- **Sign of t is ignored** (group order is arbitrary). `Reported.unsigned()`
  keeps the printed precision.
- **Ranges:** |t| over the rounding box comes from the |difference| interval
  and the se, which grows with each SD. Welch's df is unimodal in
  r = (sd1²/n1)/(sd2²/n2), with its peak n1+n2−2 at r = (n1−1)/(n2−1). The
  t tail falls in |t| and in df. Both facts were checked numerically, so
  p's range comes from the corners.
- **t and p together** (`recompute.compare_joint`, new): each variant must
  fit both. When t is given, p is recomputed from the |t| values that both
  the inputs and the reported t allow, so a precise t pins p even when the
  means are printed loosely. Treating df and |t| as independent ranges
  widens p slightly, towards feasibility.
- A p claim that allows every p ("> 0", "≤ 1.0") counts as no p, as in
  F-to-p. With a t, the t is still tested.
- Percent means, SDs or t are input errors; n must be at least 2.

**2026-12-14 (agent, after review):** Standards and spec reviews ran in
parallel.
- The spec review fuzzed 20,000 honest cases: n from 2 to 2000, 0–3
  decimals, SDs printed "0", t signed, alone or with p. None was flagged.
  It confirmed the Welch-df and tail-monotonicity reasoning. Its one
  finding is the opposite-direction one-sided p above; it is documented,
  not changed.
- The standards review flagged a likely ADR-0010 breach. Tests built on
  the book's §4.1.5 table (a real study, which the book shows only for the
  SD check) published new t-test verdicts on it. They now use invented
  numbers with the same arithmetic.
- Smells fixed: `_Group(mean, sd, n)` replaces the six-field clump, there
  are clearer names (`_TAndDf`, `_TAILS`), and `unsigned()` is computed
  once.

Left as they are:
- The whole-number and percent validators are similar to f_to_p's. The
  refactor was already deferred in ticket 05.
- The tier-keyed explanation dict is repeated per check.
- `compare` is a thin wrapper over `_compare` with a `labelled` flag, so
  F-to-p's output is unchanged.

**2026-12-14 (decision, with the user):** The opposite-direction one-sided
reading stays out. A printed one-sided p above .5 is rare, and its most
likely cause is a typo or a copying error. A human verifies every tier-1
flag, and a stated direction is quick to confirm. The check is
experimental, so the flag never counts towards the thesis. The trade-off
is documented in the module docstring.
