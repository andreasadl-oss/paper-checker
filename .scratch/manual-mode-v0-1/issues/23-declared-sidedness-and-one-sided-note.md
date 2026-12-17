# 23: Declared sidedness, and a note when only an unstated one-sided p fits

**What to build:** A researcher can say what the paper states about
sidedness: nothing (the default), two-sided, one-sided without a direction,
or one-sided in a stated direction. The checks follow that statement.
When the paper states nothing and the reported p fits only as a one-sided
test, the result keeps its tier and carries a **note** ("fits only as a
one-sided test, and no sidedness was entered: check the paper's methods").
A p that no reading reproduces is still flagged, whatever was entered.

Covers **every check implemented so far** that reads a p with a
sidedness (see the inventory below), not only `z-or-q`. Decided with the
user while reviewing ticket 11.

**Blocked by:** none. Takes over the "notes" shape and the one-sided part
of ticket 21.

**Status:** done

## Decisions (settled with the user)

- **A note, not a tier.** An unstated one-sided test is a reporting issue,
  not an impossibility, so it does not count as a flag or towards
  prevalence (ADR 0003 unchanged). Add a structured `notes` field to
  `CheckResult`: a tuple of (code, text), first code `one-sided-not-stated`.
  Shown in text output and in JSON (an added field: no schema-version bump).
- **Note and tier are independent.** The tier still comes from rounding:
  one-sided and rounded fine → `FEASIBLE` + note; one-sided and only if
  truncated → `UNUSUAL_ROUNDING` + note.
- **The note is the "sidedness not entered" warning.** When nothing is
  entered, sidedness matters only if no two-sided reading fits and a
  one-sided one does; that is exactly when the note appears. No note when
  a two-sided reading fits, and none on an `INFEASIBLE` result (no reading
  fits, so sidedness did not decide it).
- **One input, four values**, a new registry input kind ("choice"):
  - not given (default): try two-sided; if only a one-sided reading fits,
    in the direction of the data (p at most .5, as the book reads it), add
    the note. *(Changed 2026-12-16, see Comments: originally "in either
    direction, including the opposite tail".)*
  - `two-sided`: only two-sided readings are tried. A p that fits only
    one-sided is `INFEASIBLE`: it is not the stated test's p.
  - `one-sided` (stated, direction not given, or the paper prints |Z|/|t|):
    both tails tried, no note.
  - `greater` / `less`: only that tail, so p may be above .5 (data against
    the hypothesis). The direction refers to the statistic **as the check
    defines it** (below). The help text must say this plainly: entering
    the direction against the paper's ordering gives a false flag.
- Entering a sidedness when no p is given (t alone, χ² alone) changes
  nothing and is not an error.

## Inventory: every implemented check

| Check | Reads p with sidedness? | What this ticket does |
|---|---|---|
| `z-or-q` (Z) | yes | all four values; direction = sign of Z as printed |
| `z-or-q` (Q) | no: upper tail of χ²(df) | `greater`/`less`/`one-sided` with Q is an input error; note never set |
| `independent-t` | yes (Student, Welch) | all four; direction = mean1 − mean2 (if the means' rounding lets the difference take both signs, both tails are honest) |
| `paired-t` | yes (via the implied correlation) | all four; direction = mean1 − mean2; the opposite tail extends the implied-correlation reasoning, so this is the largest piece |
| `chi-squared` | yes, 2×2 only (halved Pearson/Yates, Fisher one-sided) | not given / `two-sided` / `one-sided` only; `greater`/`less` is an input error (χ² has no sign). Add Fisher's other tail for "either direction". r×c: one-sided does not apply |
| `regression` | yes (z and t, one- and two-sided) | all four; direction = sign of the coefficient (B > 0, or OR > 1) |
| `f-to-p` | no: F is an upper tail | no input; documented as not applicable |
| `one-way-anova` | no: F is an upper tail | no input; documented |
| `odds-ratio-ci` | no p | no input |
| `two-by-two`, `percentage-sum`, `summary-order`, `participant-flow`, `sd-range` | no p | no input |

Any check added after this ticket that reads a one- or two-sided p must
take the same input and set the same note.

## Acceptance

- [x] `notes` field on `CheckResult`, shown in text and JSON; CLI test
- [x] "choice" input kind in the registry and CLI (flag with fixed values; TOML string), with help naming the values and the direction rule
- [x] Each check in the inventory marked "yes": tests through the public function for (a) not given + two-sided fits → no note; (b) not given + only one-sided fits → note, tier unchanged; (c) not given + opposite tail (p > .5) → flagged, no note (changed 2026-12-16; was "note, not flagged"); (d) `two-sided` + only one-sided fits → `INFEASIBLE`; (e) `greater`/`less` each with an example where only that tail fits; (f) a p no reading fits → `INFEASIBLE` without a note
- [x] `z-or-q` with Q and `chi-squared` refuse `greater`/`less`; checks marked "no" have no sidedness input
- [x] Property tests extended: honest p generated with a random sidedness and direction, entered or not; never `INFEASIBLE`, and the note appears only when no two-sided reading fits
- [x] README, catalogue and module docstrings updated; ticket 21 updated (shape decided here)

## Comments

**2026-12-15 (implemented):** Done as specified. Points for the user:
- **The book's paired-t example is no longer flagged by default.**
  Afsharpour (p = .604) fits, with nothing entered, as a one-sided test
  against the data's direction (opposite tail, r .53): FEASIBLE with the
  note. Entered as `two-sided` (as the paper reports it) it is INFEASIBLE,
  as the book concludes. This follows decision (c); changing it is one
  line in `sidedness.tails(None)` (e.g. drop the opposite tail by
  default). Worth confirming.
- **Unsigned statistic, two rules.** A Z printed without a sign counts as
  positive (the spec: "sign of Z as printed"). A regression statistic
  printed without a sign, with no coefficient and SE, leaves the
  direction open (both tails honest), since that check already reads it
  as possibly |t|.
- **r×c chi-squared with `one-sided`** is an input error even with no p
  (the spec says "one-sided does not apply"; it also says a sidedness with
  no p is not an error). Chosen as an error because it contradicts the
  table, not the p. Easy to relax.
- **Added beyond the letter:** the opposite tail for Pearson and Yates
  (1 - half p) as well as Fisher's, for "either direction"; `Range.pieces`
  in `recompute.py`, so a one-sided p is not widened across .5 when the
  sign of t is open but |t| is fixed by a reported t (an existing test
  caught that).
- **Review (standards, judgement calls, not done):** the note wiring
  (`tail_of` → `fits_by_tail` → `one_sided_note`) repeats in five checks
  and could be one helper; the |t| ± split repeats in four places; the
  entered sidedness is a str while readings are a `Tail` enum, and
  chi-squared uses `Tail.GREATER` for "either one-sided tail". Candidates
  for the shared-helpers refactor noted in ticket 11.

**2026-12-16 (user decision):** With nothing entered, the opposite tail
is **not** tried: a p is read as the book reads it (two-sided, or
one-sided in the data's direction, at most .5). Reason: keep to the book
and keep coverage high; trying the opposite tail by default cleared the
book's paired-t example (Afsharpour, p = .604), which is INFEASIBLE again
by default. The opposite tail is tried only when a one-sided test is
stated (`one-sided`, `greater`, `less`). New `Tail.DATA` ("one-sided")
in `dtacheck.sidedness`; variant names with nothing entered are back to
"two-sided" / "one-sided". Chi-squared's opposite tails (1 - half p,
Fisher's larger tail) likewise only with `one-sided`. Property tests: an
honest test whose data went against it is always entered as stated.
r×c chi-squared with `one-sided` stays an input error (user agreed).

**2026-12-16 (user decision):** A Z printed without a minus sign leaves
the direction open (it may be |Z|: a DeLong Z's sign depends on which AUC
came first), as an unsigned statistic does in regression. Only a minus
sign sets the direction. A flag must be a proof, and treating an unsigned
Z as positive could flag a true negative Z under a stated direction. This
refines the inventory line "direction = sign of Z as printed".

Closed: all acceptance items met; the follow-ups (shared note wiring and
|t| ± split, noted above) go with the shared-helpers refactor from
ticket 11.

**2026-12-17 (agent, ticket 28, decided with the user):** The note now
follows the best fit. Before, a two-sided reading that fit only if
truncated silenced it, so a FEASIBLE resting on a one-sided reading that
fit as rounded carried no caveat (t(8) = -3.00, p = .01). Now the note is
set when no two-sided reading fits as well as the best one-sided one
(`sidedness.one_sided_note` takes the methods tried, with their fits).
Every p-reading check follows; hand examples unchanged, the property
tests' expectation is `tests/honest_p.py`'s `one_sided_note_expected`.
