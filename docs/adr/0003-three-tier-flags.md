# Flags have three tiers; only tier 1 counts

A check returns one of three **tiers** (1 `INFEASIBLE`, 2
`UNUSUAL_ROUNDING`, 3 `FEASIBLE`) or `NOT_CHECKABLE`, rather than a
pass/fail. Only tier 1 counts towards the prevalence estimate and towards
contacting authors, because only tier 1 is a proven impossibility; tier 2
can come from legitimate truncation.
