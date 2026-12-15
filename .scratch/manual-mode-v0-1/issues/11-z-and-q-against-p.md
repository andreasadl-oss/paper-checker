# 11: #12 Z and Q statistics against p (§4.2.7)

**What to build:** A researcher can enter a Z statistic (e.g. a DeLong
AUC comparison) or a Q statistic with its degrees of freedom, and a
reported p, and learn whether they agree. One- and two-sided readings are
tried for Z. Available from Python, as a `dtacheck` subcommand and as a
TOML entry kind. Labelled experimental.

**Blocked by:** 05 (F-to-p and p-value groundwork).

**Status:** done

- [x] One module, one public function, keyword arguments; cites Heathers 2025 §4.2.7
- [x] Book's worked examples written first as tests, arithmetic in comments (§4.2.7 has none: hand-worked examples, see the comment below)
- [x] Z: one- and two-sided both tried, with an example where only each one matches; Q: χ² with the given df
- [x] Recomputed p range shown next to the reported p
- [x] Missing statistic or p → `NOT_CHECKABLE`
- [x] At least one infeasible, feasible and not-checkable case each
- [x] Seeded property test: honest Z/Q and p, conventional rounding, never `INFEASIBLE`
- [x] Registry entry (experimental), CLI subcommand with help, TOML entry kind, one in-process CLI test
- [x] Catalogue status for #12 updated

## Comments

**2026-12-15 (agent):** Implemented. Ready for human review.

`checks/z_or_q.py`, `check_z_or_q(*, z=None, q=None, df=None, p=None)`,
subcommand and TOML kind `z-or-q`.

**No book examples exist.** §4.2.7 (p. 20, checked on the rendered Zenodo
PDF) is two sentences with no worked example. The tests are hand-worked
instead, using closed forms where possible: Z = 2.10 (two-sided p .0353 to
.0362, one-sided .0176 to .0181, one example where only each reading
matches) and Q(2) = 6.00 (p = exp(-Q/2), .04966 to .04991).

**Q is read as χ²(df), not as a q-value.** The book glosses "Q-value
(pFDR)", which is Storey's q-value, an adjusted p with no df that cannot be
recomputed from one number. §4.3 on the same page says StatCheck checks Q
"relative to [its] p-values and degrees of freedom", i.e. a χ² statistic
such as Cochran's Q, which is also what this ticket asks for. Recorded as
possible erratum 10. q-value consistency stays with A2 (ticket 17).

Other decisions (please confirm or reopen):
- **One function, one subcommand** for both statistics. Exactly one of `z`
  or `q`; both, `q` without `df`, or `df` with `z` is an input error (exit
  2). No statistic at all, or no p, is `NOT_CHECKABLE`, per the ticket.
- **Sign of Z ignored**, as for t. A one-sided p is the tail in the
  direction of the data (at most .5); the opposite-direction one-sided p
  is not tried, as in the t-test checks.
- **Q has one method**, the upper tail. A heterogeneity Q is never
  one-sided.
- Property tests: 1,500 honest Z (two-sample, known SE, one- or two-sided
  p) and 1,500 honest Cochran's Q (2 to 29 studies, with and without
  heterogeneity). A further 30,000 cases (10 seeds) flagged nothing. The
  generator found that "≤ 1.0" (a p near 1, rounded) claims every p and is
  correctly `NOT_CHECKABLE`.
- Built before ticket 10 (§4.2.6), out of the book's order: 11 is blocked
  only by 05.

**2026-12-15 (review):** Two-axis review. Fixed: the percent guard is
renamed `_not_percent`, as in `independent_t.py`, and the sides are no
longer parsed back out of method labels. Open for the user:
- **Opposite-direction one-sided p** (e.g. Z = -2.10, p = .982) is flagged,
  as in the t-test checks. For a DeLong Z the sign may be arbitrary, so
  the predicted direction is unknown. Options: try the other tail too, or
  leave it consistent with the t checks and settle it for all of them
  (ticket 21 is the nearest place).
- **The top-level `recomputed` field** spans every method (0.01764 to
  0.03618 for Z = 2.10), including p values no method gives. This comes
  from the shared `recompute.Comparison`, so the t and χ² checks do the
  same. The explanation now names each reading's range; the field itself
  is unchanged.
Not changed: the duplication with `f_to_p.py` (df guard, tail range,
explanation map) and the sixth copy of `_rounded`/`_printed_p` in the
tests. Worth a shared-helpers refactor across the p checks, separately.

**2026-12-15 (user decision):** The opposite-direction one-sided p is
settled in ticket 23: sidedness becomes a declared input for every check
that reads a one- or two-sided p, and an unstated one-sided fit gives a
note instead of a flag.
