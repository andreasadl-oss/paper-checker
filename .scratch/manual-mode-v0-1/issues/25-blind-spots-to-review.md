# 25: Blind spots to review

**What to decide:** Places where the checks can mislead a reader, each
with options and a recommendation. Not bugs: each follows a decision
already taken, but has a cost worth reviewing. Add new blind spots here
as sections. Raised after ticket 23.

**Blocked by:** none (section 2 relates to 21, the run summary).

**Status:** needs-triage

## 1. A stated direction against the paper's group order

Ticket 23 lets the user enter `--sidedness greater` or `less`. The
direction is defined by the check's own ordering: mean1 - mean2 for
independent-t and paired-t, the sign of B (OR > 1) for regression, and
the sign of Z as printed for z-or-q. A paper that says "group A scored
higher" with A entered as group 2 reverses that ordering. The check then
tries only the wrong tail, and a correct paper comes out INFEASIBLE, a
false flag (ADR 0003: only INFEASIBLE counts as a flag).

Today the only guard is the help text ("entering the direction against
the paper's ordering gives a false flag"). `one-sided`, with no
direction, is safe: it tries both tails.

### Options

1. **Leave it.** The help text warns; the user is responsible for group
   order. Cheapest; the false flag stays possible.
2. **Say so in the result.** When a stated direction is INFEASIBLE but
   the opposite tail fits, keep the tier and add a note (e.g.
   `fits-opposite-direction`: "fits if the groups are the other way
   round: check the group order"). Uses the `notes` field from ticket 23;
   the flag stays, but the reader sees the likely cause.
3. **Downgrade instead of flag.** In that case return a non-flag tier.
   This hides a real error when the paper states the direction and the
   data go the other way, which is something the check should catch.
4. **Drop greater/less.** Keep only `two-sided` / `one-sided`. Loses the
   real check of a stated direction.

Recommendation: 2. It keeps the flag (a stated direction the data
contradict is worth a flag) and points at the most likely cause.

#### Acceptance (if option 2)

- [ ] Each check with greater/less adds the note exactly when the stated
      tail fails and the opposite one fits; the tier is unchanged.
- [ ] Tests: the hand-worked cases from ticket 23 with the groups
      swapped; the property tests cover the note.
- [ ] README and catalogue mention it.

## 2. A halved p passes with only a note

Ticket 23, decision (1): with no sidedness entered, p is tried as
two-sided and as one-sided in the direction of the data, as the book
reads p. A p that fits only the one-sided reading keeps its tier
(FEASIBLE) and carries the note `one-sided-not-stated`.

So a paper that ran a two-sided test but printed half the right p (a
real reporting error, and one that makes the result look stronger) is
not flagged. Only the note shows it. A reader who scans for flags, or a
count of flags for the thesis, misses it. (A doubled p does not slip
through this way: it fits neither reading.)

### Options

1. **Leave it** (current). Follows the book and keeps coverage high; the
   note carries the doubt. Relies on readers acting on notes.
2. **Count notes in the run summary** (ticket 21): `dtacheck run` reports
   how many results carry `one-sided-not-stated`, so they are not lost
   among FEASIBLE results. Keeps the book reading.
3. **Two-sided by default.** With nothing entered, try two-sided only;
   one-sided only when stated. Catches the halved p, but flags papers
   that ran a one-sided test and said so in a part of the paper the user
   did not read. Reverses ticket 23's decision (1), which the user chose
   to keep to the book.
4. **A stricter tier for this case.** Needs a change to ADR 0003's three
   tiers; not lightly.

Recommendation: 2, done as part of 21. It keeps the book's reading and
makes the caveat visible in the counts. Revisit 3 only if the thesis
needs flags, not notes, for undisclosed one-sided p values.
