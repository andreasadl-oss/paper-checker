"""GRIM on percentages: can a whole count out of n give the reported
percentage, and which n could? (catalogue check #4)

Implements Heathers (2025) §4.4.2, "Reconstructing prevalence, and
introducing percentages". A percentage of n participants is k/n for a
whole count k: GRIM on the mean of n values of 0 or 1. Printed to one
decimal, a percentage is a proportion to three ("49.1%" is .491), so it
tests far more than a mean printed the same way.

With n known, the result says whether some count k in 0..n fits, and
lists the counts that do. With n unknown, the user gives an upper bound
and gets every n up to it that some count fits, so the denominator can be
inferred (the book's Ballot et al. example, p. 24).

The printed percentage stands for the closed interval it could have been
rounded from, so exact halves are accepted whichever way they were
rounded. A count that fits only if it was truncated or rounded twice gives
tier 2. When the grain 1/n is no coarser than one unit of the printed
precision, every printed percentage is possible and nothing is tested:
NOT_CHECKABLE (docs/adr/0012). With n unknown that happens as soon as the
bound reaches 1/unit, since that n always fits.

GRIM on percentages is valid only for a count out of n: the share of
participants with a yes/no property. A mean percentage, a percent change,
or a weighted or imputed share is not one, and on it this check flags
honest values, so it runs only when the user declares the percentage
binary data (as GRIM needs integer data declared).

**With the count** (issue #49). A cell "45 (30.0)" prints the count, so only
the denominator is open. `count` is that count, and which denominators are
accepted is explicit: with `n`, n alone; with `max_n`, every whole number
from the count up to it (participants may be missing); `denominators` adds
others (a row total, the whole sample). It is a flag only if the count over
none of them gives the printed percentage. Nothing is searched, so `max_n`
has no upper limit then. The count bounds the share from below, so a printed
value can nearly always fail; NOT_CHECKABLE only when none could.

This module is pure: no I/O, no LLM, exact rational arithmetic throughout.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from math import ceil, floor
from typing import Callable, Sequence

from dtacheck.checks._grim import PrintedGrain
from dtacheck.display import ratio_text, shown_decimals
from dtacheck.errors import InputError, whole_number
from dtacheck.registry import REGISTRY
from dtacheck.reported import ANY_ROUNDING, Interval, Reported, decimal_text, unusual_text
from dtacheck.result import CheckResult, Tier

__all__ = ["CountPercentageResult", "GrimPercentageResult", "check_grim_percentage"]

NAME = "grim-percentage"
MAX_N_LIMIT = 100_000  # the largest bound searched when n is unknown


@dataclass(kw_only=True)
class GrimPercentageResult(CheckResult):
    reported_percentage: str = ""
    # n known: the counts k (as "k/n = value") that round to the printed
    # value, and, apart, those that fit only if it was truncated or rounded
    # twice; the nearest counts at or below and at or above the printed value.
    counts: tuple[str, ...] = ()
    counts_if_unusual: tuple[str, ...] = ()
    nearest_below: str = ""
    nearest_above: str = ""
    # n unknown: every n up to max_n that some count fits, and, apart, the
    # n that fit only if the value was truncated or rounded twice.
    ns: tuple[int, ...] = ()
    ns_if_unusual: tuple[int, ...] = ()


@dataclass(kw_only=True)
class CountPercentageResult(CheckResult):
    """The result with the printed count given: which denominators fit.
    Runs of consecutive denominators are shown as "45 to 150"."""

    reported_percentage: str = ""
    count: int = 0
    denominators_tried: tuple[str, ...] = ()
    denominators_that_fit: tuple[str, ...] = ()
    denominators_if_unusual: tuple[str, ...] = ()  # only if the value was truncated or rounded twice
    # The accepted shares nearest at or below, and at or above, the printed
    # value ("45/150 = 30%"); empty if there is none on that side.
    nearest_below: str = ""
    nearest_above: str = ""


def check_grim_percentage(
    *, percentage: Reported, n: int | None = None, max_n: int | None = None, count: int | None = None,
    denominators: Sequence[int] | None = None, binary_data: bool = False
) -> GrimPercentageResult | CountPercentageResult:
    """Can a whole count out of n give this percentage? Or, without n,
    which n up to max_n can? Or, with the count printed beside it, can that
    count over any accepted denominator?

    `percentage` is the share as printed: "49.1%", or a proportion such as
    "0.491". Give exactly one of `n` (the number of participants the share
    is of) and `max_n` (the largest n to try, at most 100,000, when n is
    not reported or not trusted). `binary_data` declares that the
    percentage is a count out of n (participants with a yes/no property);
    without it nothing is tested (NOT_CHECKABLE).

    With n: INFEASIBLE if no count k in 0..n gives k/n that rounds to the
    printed value, even if truncated or rounded twice; UNUSUAL_ROUNDING if
    one fits only that way; evidence lists the fitting counts. With max_n: the
    same, over every n from 1 to max_n; evidence lists the n that fit.
    NOT_CHECKABLE without the declaration, or when n (or max_n) is so large that every printed value
    is possible. A value below 0 or above 100%, a bare number above 1
    (a percentage entered without %), n and max_n both or neither, or
    either below 1, are input errors.

    With `count`, the count printed with the percentage ("45 (30.0%)"):
    INFEASIBLE if count/d gives the printed value for no accepted d, even
    truncated or rounded twice. Accepted: with n, n alone; with max_n, every
    whole number from the count to max_n (some participants may be missing; no
    upper limit); and each of `denominators` (e.g. the row total, the whole
    sample). Denominators below the count are skipped; a count above all of
    them, or `denominators` without a count, is an input error.

    Implements Heathers (2025) §4.4.2, reconstructing prevalence.
    """
    experimental = REGISTRY[NAME].experimental
    if (n is None) == (max_n is None):
        raise InputError(
            "give n (the number the percentage is of) or max_n (the largest n to try "
            "when n is unknown), not both" if n is not None
            else "give n or max_n (the largest n to try when n is unknown)"
        )
    printed = PrintedGrain.of(percentage, shares=True)
    value, unit = printed.value, printed.unit
    if value > 1 and not percentage.is_percent:
        raise InputError(
            f"{percentage.text!r} is read as a proportion, so it cannot be above 1; "
            f"for a percentage enter {percentage.text.strip()}% (or use --percent)"
        )
    if not 0 <= value <= 1:
        raise InputError(f"{percentage.text!r} is not a share of participants: it must be between 0 and 100%")
    precision = decimal_text(unit * 100) + "%" if percentage.is_percent else decimal_text(unit)

    if n is not None:
        n = whole_number(n, "n", minimum=1)
    else:
        max_n = whole_number(max_n, "max_n", minimum=1)
        if max_n > MAX_N_LIMIT and count is None:
            raise InputError(f"max_n must be at most {MAX_N_LIMIT:,}, got {max_n:,}")
    accepted = _accepted(count, n, max_n, denominators)
    if not binary_data:
        return GrimPercentageResult(
            tier=Tier.NOT_CHECKABLE,
            experimental=experimental,
            explanation=(
                "GRIM on percentages is only valid for a count out of n (the share of participants "
                "with a yes/no property), never for a mean percentage, a percent change, or a "
                "weighted or imputed share; declare binary data to run it. Nothing was tested."
            ),
            reported_percentage=percentage.text,
        )

    def shown(k: int, of: int) -> str:
        # On the scale the value was printed on.
        if percentage.is_percent:
            return ratio_text(k, of, shown_decimals(percentage), scale=100, suffix="%")
        return ratio_text(k, of, shown_decimals(percentage))

    if count is not None:
        names = ("percentage", "count", "n" if n is not None else "max_n")
        return _with_count(percentage, printed, count, accepted, shown, experimental,
                           names + (("denominators",) if denominators else ()))

    if n is not None:
        fit = printed.fit(n)
        how = unusual_text(lambda reading: bool(printed.fitting(reading(percentage), n)))

        def known(tier: Tier, explanation: str) -> GrimPercentageResult:
            return GrimPercentageResult(
                tier=tier,
                inputs_tested=() if tier is Tier.NOT_CHECKABLE else ("percentage", "n"),
                experimental=experimental,
                explanation=explanation,
                reported_percentage=percentage.text,
                counts=tuple(shown(k, n) for k in fit.counts),
                counts_if_unusual=tuple(shown(k, n) for k in fit.counts_if_unusual),
                nearest_below=shown(fit.nearest_below, n),
                nearest_above=shown(fit.nearest_above, n),
            )

        return known(fit.tier, {
            Tier.NOT_CHECKABLE: (
                f"With n = {n}, shares step by 1/{n}, no coarser than the printed precision "
                f"({precision}), so every value printed that way is possible. Nothing was tested."
            ),
            Tier.FEASIBLE: f"With n = {n}, a whole count gives a share that rounds to {percentage.text}.",
            Tier.UNUSUAL_ROUNDING: (
                f"With n = {n}, no whole count gives a share that rounds to {percentage.text}; "
                f"one fits only if the share was {how}."
            ),
            Tier.INFEASIBLE: f"With n = {n}, no whole count gives a share of {percentage.text} under {ANY_ROUNDING}.",
        }[fit.tier])

    assert max_n is not None
    found = [(m, printed.counts(m)) for m in range(1, max_n + 1)]
    ns = tuple(m for m, (counts, _) in found if counts)
    ns_unusual = tuple(m for m, (_, unusual) in found if unusual)

    def unknown(tier: Tier, explanation: str, tested: tuple[str, ...] = ("percentage", "max_n")) -> GrimPercentageResult:
        return GrimPercentageResult(
            tier=tier,
            inputs_tested=tested,
            experimental=experimental,
            explanation=explanation,
            reported_percentage=percentage.text,
            ns=ns,
            ns_if_unusual=ns_unusual,
        )

    if max_n * unit >= 1:
        return unknown(
            Tier.NOT_CHECKABLE,
            f"Any n of at least {ceil(1 / unit)} gives every value printed to the precision of "
            f"{percentage.text} ({precision}), and max_n = {max_n} reaches it, so the search cannot "
            f"fail. Nothing was tested; the {len(ns)} n up to {max_n} that fit are listed.",
            tested=(),
        )
    if ns:
        return unknown(
            Tier.FEASIBLE,
            f"{len(ns)} n up to {max_n} give a share that rounds to {percentage.text}.",
        )
    if ns_unusual:
        how = unusual_text(lambda reading: any(printed.fitting(reading(percentage), m) for m in ns_unusual))
        return unknown(
            Tier.UNUSUAL_ROUNDING,
            f"No n up to {max_n} gives a share that rounds to {percentage.text}; "
            f"{len(ns_unusual)} fit only if it was {how}.",
        )
    return unknown(
        Tier.INFEASIBLE,
        f"No n up to {max_n} gives a share of {percentage.text} under {ANY_ROUNDING}.",
    )


# --- With the printed count (issue #49) --------------------------------------------------------

def _accepted(count: int | None, n: int | None, max_n: int | None,
              denominators: Sequence[int] | None) -> list[range]:
    """The denominators to try with the count, as runs of consecutive whole
    numbers in order; none without a count."""
    if count is None:
        if denominators is not None:
            raise InputError("denominators needs the count printed with the percentage (count)")
        return []
    whole_number(count, "count", minimum=0)
    first = max(count, 1)
    tried = {n} if n is not None else set()
    if denominators is not None:
        if isinstance(denominators, (str, bytes)) or not isinstance(denominators, Sequence):
            raise InputError(f"denominators must be a list of whole numbers, got {denominators!r}")
        if not denominators:
            raise InputError("denominators must list at least one whole number; leave it out if there is none")
        tried |= {whole_number(d, "each of denominators", minimum=1) for d in denominators}
    runs = [range(first, max_n + 1)] if max_n is not None and max_n >= first else []
    runs = _merged(runs + [range(d, d + 1) for d in tried if d >= first])
    if not runs:
        raise InputError(f"the count {count} is above every denominator given, so it is a share of none of them")
    return runs


def _merged(runs: list[range]) -> list[range]:
    """The runs in order, overlapping and adjacent ones joined."""
    out: list[range] = []
    for r in sorted((r for r in runs if len(r)), key=lambda r: r.start):
        if out and r.start <= out[-1].stop:
            out[-1] = range(out[-1].start, max(out[-1].stop, r.stop))
        else:
            out.append(r)
    return out


def _denominators(i: Interval, count: int, run: range) -> range:
    """The d in the run with count/d in the interval. count/d falls as d
    rises, so they are consecutive."""
    first, last = run.start, run.stop - 1
    if count == 0:
        return run if Fraction(0) in i else range(0)
    if i.hi <= 0:
        return range(0)
    first = max(first, ceil(count / i.hi))
    if first * i.hi == count and not i.hi_closed:
        first += 1
    if i.lo > 0:
        last = min(last, floor(count / i.lo))
        if last * i.lo == count and not i.lo_closed:
            last -= 1
    return range(first, last + 1)


def _cannot_fail(unit: Fraction, count: int, runs: list[range]) -> bool:
    """Whether every value from 0 to 100% printed to this precision fits
    some accepted denominator (docs/adr/0012). 0 and the values just under
    100% are the hardest to reach, so they are tried first."""
    steps = floor(1 / unit)

    def reached(k: int) -> bool:
        i = Interval(k * unit - unit / 2, k * unit + unit / 2)
        return any(len(_denominators(i, count, run)) for run in runs)

    return reached(0) and all(reached(k) for k in range(steps, 0, -1))


def _with_count(percentage: Reported, printed: PrintedGrain, count: int, runs: list[range],
                shown: Callable[[int, int], str], experimental: bool,
                inputs: tuple[str, ...]) -> CountPercentageResult:
    def fitting(i: Interval) -> list[range]:
        return _merged([_denominators(i, count, run) for run in runs])

    def texts(found: list[range]) -> tuple[str, ...]:
        return tuple(str(r.start) if len(r) == 1 else f"{r.start} to {r.stop - 1}" for r in found)

    fit = fitting(printed.conventional)
    unusual = [] if fit else fitting(printed.unusual)
    # Shares fall as d rises: the nearest at or above the printed value has
    # the largest d that keeps it there, the nearest below the smallest.
    above = fitting(Interval(printed.value, Fraction(1)))
    below = fitting(Interval(Fraction(0), printed.value))
    tried = " or ".join(texts(runs)) if len(runs) < 3 else ", ".join(texts(runs))
    if _cannot_fail(printed.unit, count, runs):
        tier, explanation = Tier.NOT_CHECKABLE, (
            f"{count} over the denominators accepted ({tried}) gives every value printed to this precision. "
            "Nothing was tested.")
    elif fit:
        tier, explanation = Tier.FEASIBLE, f"{count} out of {' or '.join(texts(fit))} rounds to {percentage.text}."
    elif unusual:
        how = unusual_text(lambda reading: bool(fitting(reading(percentage))))
        tier, explanation = Tier.UNUSUAL_ROUNDING, (
            f"{count} rounds to {percentage.text} over no accepted denominator ({tried}); it fits only if the "
            f"share was {how} (out of {' or '.join(texts(unusual))}).")
    else:
        tier, explanation = Tier.INFEASIBLE, (
            f"{count} gives {percentage.text} over no accepted denominator ({tried}) under {ANY_ROUNDING}.")
    return CountPercentageResult(
        tier=tier, inputs_tested=() if tier is Tier.NOT_CHECKABLE else inputs, experimental=experimental,
        explanation=explanation, reported_percentage=percentage.text, count=count,
        denominators_tried=texts(runs), denominators_that_fit=texts(fit), denominators_if_unusual=texts(unusual),
        nearest_below=shown(count, below[0].start) if below else "",
        nearest_above=shown(count, above[-1].stop - 1) if above else "",
    )
