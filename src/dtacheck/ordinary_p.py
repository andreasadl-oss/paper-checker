"""Which method a printed p comes from, and when it may be a flag (ADR 0021).

The **ordinary p** of a test statistic is the one read from its own
distribution with its printed degrees of freedom: not exact, not corrected
(for continuity, sphericity or several tests), not adjusted. An honest paper
may print any of these beside the statistic, and seldom says which. So a check
that compares a p with a statistic takes the declaration `ordinary_p`:

- declared, the p is tested against the ordinary p only, and may be a flag;
- not declared, it is not tested. It is compared with every method computed,
  and one note, by a fixed code, says what it fits: `fits-ordinary-p`;
  `fits-non-default-p` (only another method, named in the note); or
  `fits-no-computed-test` (none: worth a look, but no flag, since the
  list of methods is never complete, and an exact p cannot be recomputed from
  a statistic).

"Fits" is under any accepted rounding. The notes that need a tested p
(`one-sided-not-stated`, `p-far-below-threshold`, `decision-error`) come with
a declared p only.

**Other methods from the statistic alone.** `bonferroni`: the ordinary p times
2 to 20 (at most 1). A check may add its own (`f-to-p`: Greenhouse-Geisser;
`chi-squared`: the other tests of the table).

`judged` does all of this for a check whose p is its one tested value;
`looked_up` gives the note and the evidence for a check that tests
other values too.

Pure: no I/O, no LLM.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Mapping, Sequence

from dtacheck.recompute import (
    Comparison, Fit, Method, MethodTried, PSettings, Range, Reading, compare, explained,
)
from dtacheck.reported import ReportedP
from dtacheck.result import Note, Tier

__all__ = [
    "FITS_NON_DEFAULT_P", "FITS_NO_COMPUTED_TEST", "FITS_ORDINARY_P", "RESTS_ON_ORDINARY_P", "TIMES",
    "bonferroni", "judged", "looked_up", "undeclared",
]

FITS_ORDINARY_P = "fits-ordinary-p"
FITS_NON_DEFAULT_P = "fits-non-default-p"
FITS_NO_COMPUTED_TEST = "fits-no-computed-test"
RESTS_ON_ORDINARY_P = (
    "This rests on the p being declared the ordinary one: check that the paper does not call it exact, corrected or "
    "adjusted."
)
TIMES = range(2, 21)  # the numbers of tests tried for a Bonferroni correction
_NOT_TESTED = (
    "The p was not tested: it was not entered as the ordinary p of this statistic, and a correct p may be an exact, "
    "corrected or adjusted one."
)


def _times(method: Method, k: int) -> Method:
    def times(r: Range) -> Range:
        return Range.union([times(piece) for piece in r.pieces]) if r.pieces else Range(min(1.0, k * r.lo), min(1.0, k * r.hi))

    return lambda reading: times(method(reading))


def bonferroni(p: ReportedP, ordinary: Mapping[str, Method]) -> tuple[MethodTried, ...]:
    """The Bonferroni p that fits, if any: of the first method in `ordinary`
    (two-sided comes first) with a multiple that does. The multiples that fit
    follow each other, so they are one entry ("× 2 to × 5")."""
    for name, method in ordinary.items():
        tried = compare(p, {str(k): _times(method, k) for k in TIMES}).readings()
        if fitting := [r for r in tried if r.fit is not Fit.NONE]:
            first, last = fitting[0], fitting[-1]
            times = f"× {first.method}" + (f" to × {last.method}" if last is not first else "")
            fit = Fit.ROUNDED if any(r.fit is Fit.ROUNDED for r in fitting) else Fit.UNUSUAL
            return (MethodTried(f"{name}, Bonferroni {times}", str(Range(first.range.lo, last.range.hi)), fit),)
    return ()


def undeclared(p: ReportedP, ordinary: Sequence[str], others: Sequence[str]) -> Note:
    """The note on a p that is not declared, from the names of the methods
    that fit it: ordinary ones, and others."""
    if ordinary:
        return Note(FITS_ORDINARY_P, f"the reported p {p.text!r} fits the ordinary p ({', '.join(ordinary)}). But nothing "
                    "entered says that it must, so this is no pass")
    if others:
        return Note(FITS_NON_DEFAULT_P, f"the reported p {p.text!r} is not the ordinary p. It fits only as: "
                    f"{', '.join(others)}. No such method was entered: look up whether the paper mentions it")
    return Note(FITS_NO_COMPUTED_TEST, f"no method computed here gives the reported p {p.text!r}. That is no error by "
                "itself (it may be exact, adjusted or from another test), but it is worth looking up how the paper got it")


def looked_up(p: ReportedP, compared: Comparison, own: Mapping[str, Method]) -> tuple[Comparison, Note]:
    """The note on a p that is not tested, and the evidence: `compared` with
    the Bonferroni p that fit. `own` are the methods, of those compared, that
    give its ordinary p (two-sided first)."""
    ordinary = [name for name in compared.matched if name in own]
    others = [name for name in compared.matched if name not in own]
    if not ordinary:
        times = bonferroni(p, own)
        found = tuple(m.method for m in times)
        others += found
        compared = replace(compared, methods_tried=compared.methods_tried + times, matched=compared.matched + found)
    return compared, undeclared(p, ordinary, others)


def judged(
    *, p: ReportedP, methods: Mapping[str, Method], others: Mapping[str, Method] | None = None, comparison: Comparison,
    declared: bool, inputs: tuple[str, ...], stated: str, values: str, settings: PSettings, notes: tuple[Note, ...] = (),
) -> dict[str, Any]:
    """The result fields of a check that tests one p: `methods` give its
    ordinary p, `comparison` is `compare(p, methods)`, and `others` are more
    methods than Bonferroni's. `inputs` are the inputs a declared p tests,
    `stated` and `values` as in `explained`, and `notes` what a declared p
    carries besides the notes of `settings`."""
    fitting: tuple[MethodTried, ...] = ()
    if not comparison.matched:
        more = compare(p, others).methods_tried if others else ()
        fitting = (*(m for m in more if m.fit is not Fit.NONE), *bonferroni(p, methods))
    names = tuple(m.method for m in fitting)
    if declared:
        explanation = explained(stated, comparison, values)
        if comparison.tier is Tier.INFEASIBLE:
            explanation += f" {RESTS_ON_ORDINARY_P}" + (f" It would fit as: {', '.join(names)}." if names else "")
        gap, p_notes = settings.notes(p, comparison.readings())
        return dict(tier=comparison.tier, inputs_tested=inputs, explanation=explanation, notes=notes + p_notes,
                    threshold_gap=gap, **comparison.evidence())
    shown = replace(comparison, methods_tried=comparison.methods_tried + fitting, matched=comparison.matched + names)
    return dict(tier=Tier.NOT_CHECKABLE, explanation=f"{stated}. {_NOT_TESTED}",
                notes=(undeclared(p, comparison.matched, names),), **shown.evidence())
