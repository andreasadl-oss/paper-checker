# Notes are caveats beside the tier, carried whatever the tier

Some findings matter to a reader but do not change whether the numbers
can all be true: a p that fits only as a one-sided test the paper does
not state, a stated direction that fits only the other way round, a CI
that fits several group sizes, a bound used in place of an exact value
(one-way ANOVA above 12 groups), a p set aside because the test that may
have produced it is not tried (r×c χ²). Each is a **note** on the result:
a fixed short `code`, for counting, and a `text` that says what to do
(`dtacheck.result.Note`; `CheckResult.notes`, a tuple). Notes are shown
under the explanation, listed in JSON as `notes`, and counted by code in
the run summary.

A note never changes the tier, and only the tier counts towards prevalence
(ADR 0003). A note is attached whenever its condition holds, **whatever
the tier, a flag included**. A result can be flagged on one value while
another carries a note (a χ² that fits no test next to a p that fits only
one-sided), and both findings should be visible, and countable, later.

Some notes can only arise on some tiers: `fits-opposite-direction` exists
only on a flag, and `fits-several-n` and `one-sided-not-stated` need a
value that fits. That follows from their conditions, not from a rule about
tiers. Likewise `one-sided-not-stated`, `p-far-below-threshold` and
`decision-error` need a p whose test is one we compute, so a p or χ² that is
not tested for lack of a test's name carries none of them (ADR 0017), nor does
a p not declared the ordinary p of its statistic (ADR 0021).

## Considered Options

- **A new tier for caveats.** Rejected: a caveat does not bear on
  feasibility, so it would blur what the tiers count (ADR 0003), and a
  result can need a tier and a caveat at once.
- **A sentence in the explanation.** Rejected for the reason ADR 0012
  gives: what is not structured is lost when results are tabulated.
- **Notes only on results that are not flags.** Rejected (ticket 21, decided
  with the user): a flag that also carries a caveat is easier to follow up
  with the caveat in view, and dropping it would make counts by code
  depend on the tier.
