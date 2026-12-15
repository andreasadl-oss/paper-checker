# 19: #13 One-way ANOVA: exact largest spread above 12 groups

**What to build:** Above 12 groups, `one-way-anova` stops trying every
corner of the box of rounded means (2^k corners). It uses an upper bound
for the largest weighted spread of the means instead. The bound is min
over c of sum(v_i (|c - mid_i| + width_i / 2)^2). It never causes a false
flag, but it can be loose. In a 3,000-case fuzz it was up to 6.6× the true
largest spread, where the means' intervals overlap a lot. With many
groups, an F or p that is really too large can then pass. This departs
from the spec's "Bounds are exact, not rules of thumb". The user accepted
it for now (ticket 08), pending triage.

**Blocked by:** 08 (one-way ANOVA).

**Status:** wontfix

Options to weigh:
- Accept and document as is (ANOVAs with more than 12 groups are rare in
  DTA papers).
- Find the exact largest spread faster. In general this is NP-hard: it
  is the upper end of the variance of interval data (Ferson et al.), but
  polynomial when no interval is strictly inside another. Rounded means
  printed to the same decimals have equal widths, so none is strictly
  inside another, and an exact sorted sweep may then be possible.
- Tighten the bound: also evaluate the corners the bound picks and switch
  single groups (local search) to get a lower bound. Report exact when the
  two meet, and only otherwise fall back to the bound.

- [ ] Decide which option
- [ ] If changed: tests where the bound is loose (heavily overlapping means, > 12 groups) and the exact answer flags

## Comments

**2026-12-15 (decision, with the user):** Accepted as is. ANOVAs with more
than 12 groups are rare in DTA papers. Instead, the explanation now warns
above 12 groups that the check is weaker: a value that is really too large
may pass, but a flag still holds. Reopen if such ANOVAs turn up; the
exact-sweep option above is the first to try.

