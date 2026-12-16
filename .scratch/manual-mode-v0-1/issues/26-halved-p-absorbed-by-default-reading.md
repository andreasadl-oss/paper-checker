# 26: Decision to review: a halved p passes with only a note

**What to decide:** Whether the default reading of an unstated sidedness
lets through an error the check should flag, and what to do about it.
Raised after ticket 23.

**Blocked by:** none (relates to 21, the run summary).

**Status:** needs-triage

## The problem

Ticket 23, decision (1): with no sidedness entered, p is tried as
two-sided and as one-sided in the direction of the data, as the book
reads p. A p that fits only the one-sided reading keeps its tier
(FEASIBLE) and carries the note `one-sided-not-stated`.

So a paper that ran a two-sided test but printed half the right p (a
real reporting error, and one that makes the result look stronger) is
not flagged. Only the note shows it. A reader who scans for flags, or a
count of flags for the thesis, misses it. (A doubled p does not slip
through this way: it fits neither reading.)

## Options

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
