# An interval is flagged only against the method the paper names

Decided by the user on 2026-12-26 (issue #73).

`sens-spec-ci` compared a printed confidence interval with four methods and
called it INFEASIBLE when none fitted. Correct intervals by other methods
were flagged: 45 of 50 has the Jeffreys interval 79.5% to 96.1%, which none
of the four gives. Adding methods helps, but cannot close the gap:
bootstrap, Bayesian and clustered intervals, and variants that differ by
software, can never be listed in full. "No method we know fits" is then a
statement about our list, not a proven impossibility, which is what tier 1
means (ADR 0003).

So an interval can be a flag only if all of this is declared:

- the paper **names a method the check computes**;
- the level is **95%**;
- the data are **one result per patient** (clustered data need other
  intervals, usually wider, from methods that use the clusters).

It is then compared with that method alone, in every form that common
software prints under the name: naming "Wilson" does not say whether there
was a continuity correction. A flag names the three declarations it rests
on. If one is missing, or the named method is not computed, the result is
NOT_CHECKABLE, whatever the numbers: not a flag, and not a pass either, since
fitting one of nine unnamed methods says little.

What the numbers show is kept as a note (ADR 0013): `fits-computed-method`,
with which, or `fits-no-computed-method`. The second is worth a look in the
paper, but it is no flag and is not counted as one. Both can only arise on an
undeclared interval.

The declarations are declarations in the sense of ADR 0015. The pipeline does
not make them yet (#75), so it gives NOT_CHECKABLE for every interval.

This record is about intervals. Whether the same holds for a test printed as
"chi-squared" is decided in #74.

## Considered Options

- **Add the missing methods and keep flagging.** Rejected: the list stays
  open, and each method added also lets more wrong intervals pass.
- **Flag as tier 2.** Rejected: tier 2 is a fit under unusual rounding (ADR
  0003); here nothing is known to fit.
- **FEASIBLE when some method fits undeclared.** Rejected: with nine methods
  and their variants a wrong interval may well fit one, and a pass that could
  not have been a flag would count as checked (ADR 0012).
- **Test the named method in one standard form.** Rejected: papers seldom
  give the variant, so honest intervals would be flagged.
