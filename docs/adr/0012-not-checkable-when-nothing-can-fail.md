# NOT_CHECKABLE when the inputs could not fail

A check returns `NOT_CHECKABLE`, not `FEASIBLE`, when no value of the
reported number could have failed it at the printed precision. FEASIBLE
means "this was tested and it fits". It must not be used for "nothing was
tested", because a reader, or a tally across papers, would count it as a
pass (spec user story 45).

The first case is GRIM (ticket 12). When n × items ≥ 10^decimals, the
means step by no more than one unit of the printed precision, so every
printed mean is possible. `scrutiny` returns TRUE there. The book's
Bauer and Francis (2021) table (§4.4.1, p. 22) marks "5.3" with n = 20 and
n = 23 as consistent, because it reads them as 5.30. Read as printed, both
are NOT_CHECKABLE. The evidence still shows the nearest achievable means,
and `inputs_tested` is empty.

Later checks follow the same rule wherever their power can vanish:
GRIM on percentages and GRIMMER at large n or coarse precision (DEBIT
turned out never to lose its power; see below).
Agreement tests against `scrutiny` read its TRUE as NOT_CHECKABLE in
exactly those cases, and they test the condition itself, so a check that
gives up too often fails the gate (docs/scrutiny-fixtures.md).

For GRIMMER's SD (ticket 15), "could not have failed" is read per printed
value, upwards: the SD cannot fail when it and every SD printed to the same
decimals above it fit whatever sum the mean allows. Read strictly per
precision, an SD could almost never be untestable, because SDs below the
least that whole numbers with the mean can have always fail. When only
the SD cannot fail, the mean was still tested, so the tier stands and
`inputs_tested` leaves out `sd`; when neither can fail, NOT_CHECKABLE.

For DEBIT (ticket 16) the same reading never gives NOT_CHECKABLE: no 0/1
data have an SD above √(n / (4 (n − 1))), so some SD printed above the
reported one always fails, however large n or coarse the mean. A mean that
could not fail on its own (n × unit ≥ 1) is still tested through the SD
it implies, so DEBIT is NOT_CHECKABLE only without the binary declaration.

## Considered Options

- **FEASIBLE with a note in the explanation.** This matches `scrutiny` and
  the book. Rejected: the tier is what gets tabulated, and the note would
  be lost.
- **A fifth tier ("uninformative").** Rejected: it is a case of "nothing
  to test against", which `NOT_CHECKABLE` already means (ADR 0003, the
  glossary).
