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
rounded. A count that fits only if the percentage was truncated gives
tier 2. When the grain 1/n is no coarser than one unit of the printed
precision, every printed percentage is possible and nothing is tested:
NOT_CHECKABLE (docs/adr/0012). With n unknown that happens as soon as the
bound reaches 1/unit, since that n always fits.

GRIM on percentages is valid only for a count out of n: the share of
participants with a yes/no property. A mean percentage, a percent change,
or a weighted or imputed share is not one, and on it this check flags
honest values, so it runs only when the user declares the percentage
binary data (as GRIM needs integer data declared).

This module is pure: no I/O, no LLM, exact rational arithmetic throughout.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil

from dtacheck.checks._grim import PrintedGrain
from dtacheck.display import ratio_text, shown_decimals
from dtacheck.errors import InputError, whole_number
from dtacheck.registry import REGISTRY
from dtacheck.reported import Reported, decimal_text
from dtacheck.result import CheckResult, Tier

__all__ = ["GrimPercentageResult", "check_grim_percentage"]

NAME = "grim-percentage"
MAX_N_LIMIT = 100_000  # the largest bound searched when n is unknown


@dataclass(kw_only=True)
class GrimPercentageResult(CheckResult):
    reported_percentage: str = ""
    # n known: the counts k (as "k/n = value") that round to the printed
    # value, and, apart, those that fit only if it was truncated; the
    # nearest counts at or below and at or above the printed value.
    counts: tuple[str, ...] = ()
    counts_if_truncated: tuple[str, ...] = ()
    nearest_below: str = ""
    nearest_above: str = ""
    # n unknown: every n up to max_n that some count fits, and, apart, the
    # n that fit only if the value was truncated.
    ns: tuple[int, ...] = ()
    ns_if_truncated: tuple[int, ...] = ()


def check_grim_percentage(
    *, percentage: Reported, n: int | None = None, max_n: int | None = None, binary_data: bool = False
) -> GrimPercentageResult:
    """Can a whole count out of n give this percentage? Or, without n,
    which n up to max_n can?

    `percentage` is the share as printed: "49.1%", or a proportion such as
    "0.491". Give exactly one of `n` (the number of participants the share
    is of) and `max_n` (the largest n to try, at most 100,000, when n is
    not reported or not trusted). `binary_data` declares that the
    percentage is a count out of n (participants with a yes/no property);
    without it nothing is tested (NOT_CHECKABLE).

    With n: INFEASIBLE if no count k in 0..n gives k/n that rounds to the
    printed value, even if truncated; UNUSUAL_ROUNDING if one fits only
    when truncated; evidence lists the fitting counts. With max_n: the
    same, over every n from 1 to max_n; evidence lists the n that fit.
    NOT_CHECKABLE without the declaration, or when n (or max_n) is so large that every printed value
    is possible. A value below 0 or above 100%, a bare number above 1
    (a percentage entered without %), n and max_n both or neither, or
    either below 1, are input errors.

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
        if max_n > MAX_N_LIMIT:
            raise InputError(f"max_n must be at most {MAX_N_LIMIT:,}, got {max_n:,}")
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

    if n is not None:
        fit = printed.fit(n)

        def known(tier: Tier, explanation: str, tested: tuple[str, ...] = ("percentage", "n")) -> GrimPercentageResult:
            return GrimPercentageResult(
                tier=tier,
                inputs_tested=tested,
                experimental=experimental,
                explanation=explanation,
                reported_percentage=percentage.text,
                counts=tuple(shown(k, n) for k in fit.counts),
                counts_if_truncated=tuple(shown(k, n) for k in fit.counts_if_truncated),
                nearest_below=shown(fit.nearest_below, n),
                nearest_above=shown(fit.nearest_above, n),
            )

        if fit.tier is Tier.NOT_CHECKABLE:
            return known(
                Tier.NOT_CHECKABLE,
                f"With n = {n}, shares step by 1/{n}, no coarser than the printed precision "
                f"({precision}), so every value printed that way is possible. Nothing was tested.",
                tested=(),
            )
        return known(fit.tier, {
            Tier.FEASIBLE: f"With n = {n}, a whole count gives a share that rounds to {percentage.text}.",
            Tier.UNUSUAL_ROUNDING: (
                f"With n = {n}, no whole count gives a share that rounds to {percentage.text}; "
                "one fits only if the share was truncated instead of rounded."
            ),
            Tier.INFEASIBLE: f"With n = {n}, no whole count gives a share that rounds or truncates to {percentage.text}.",
        }[fit.tier])

    assert max_n is not None
    found = [(m, printed.counts(m)) for m in range(1, max_n + 1)]
    ns = tuple(m for m, (counts, _) in found if counts)
    ns_truncated = tuple(m for m, (_, truncated) in found if truncated)

    def unknown(tier: Tier, explanation: str, tested: tuple[str, ...] = ("percentage", "max_n")) -> GrimPercentageResult:
        return GrimPercentageResult(
            tier=tier,
            inputs_tested=tested,
            experimental=experimental,
            explanation=explanation,
            reported_percentage=percentage.text,
            ns=ns,
            ns_if_truncated=ns_truncated,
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
    if ns_truncated:
        return unknown(
            Tier.UNUSUAL_ROUNDING,
            f"No n up to {max_n} gives a share that rounds to {percentage.text}; "
            f"{len(ns_truncated)} fit only if it was truncated instead of rounded.",
        )
    return unknown(
        Tier.INFEASIBLE,
        f"No n up to {max_n} gives a share that rounds or truncates to {percentage.text}.",
    )
