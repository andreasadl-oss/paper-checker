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
from fractions import Fraction
from math import ceil, floor

from dtacheck.errors import InputError
from dtacheck.registry import REGISTRY
from dtacheck.reported import Interval, Reported, decimal_text
from dtacheck.result import CheckResult, Tier

__all__ = ["GrimPercentageResult", "check_grim_percentage"]

NAME = "grim-percentage"
MAX_N_LIMIT = 100_000  # the largest bound searched when n is unknown
_EXTRA_DECIMALS = 2  # counts are shown this many decimals past the printed value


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


def _whole(name: str, x: object) -> int:
    if isinstance(x, bool) or not isinstance(x, int):
        raise InputError(f"{name} must be a whole number, got {x!r}")
    if x < 1:
        raise InputError(f"{name} must be at least 1, got {x}")
    return x


def _fitting(i: Interval, n: int) -> range:
    """The whole counts k in 0..n with k/n in `i`."""
    lo, hi = i.lo * n, i.hi * n
    first = ceil(lo)
    if first == lo and not i.lo_closed:
        first += 1
    last = floor(hi)
    if last == hi and not i.hi_closed:
        last -= 1
    return range(max(first, 0), min(last, n) + 1)


def _shown(k: int, n: int, percent: bool, decimals: int) -> str:
    """k/n on the scale the value was printed on, with `decimals` decimals
    on that scale (rounded half up for display only, marked "≈")."""
    x = Fraction(k, n) * (100 if percent else 1)
    sign = "%" if percent else ""
    scaled = x * 10**decimals
    if scaled.denominator == 1:
        return f"{k}/{n} = {decimal_text(x)}{sign}"
    q = floor(scaled + Fraction(1, 2))
    return f"{k}/{n} ≈ {decimal_text(Fraction(q, 10**decimals))}{sign}"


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
    conv = percentage.conventional()
    value = (conv.lo + conv.hi) / 2
    if value > 1 and not percentage.is_percent:
        raise InputError(
            f"{percentage.text!r} is read as a proportion, so it cannot be above 1; "
            f"for a percentage enter {percentage.text.strip()}% (or use --percent)"
        )
    if not 0 <= value <= 1:
        raise InputError(f"{percentage.text!r} is not a share of participants: it must be between 0 and 100%")
    trunc = percentage.rounded_or_truncated()
    unit = conv.hi - conv.lo
    precision = decimal_text(unit * 100) + "%" if percentage.is_percent else decimal_text(unit)

    if n is not None:
        n = _whole("n", n)
    else:
        max_n = _whole("max_n", max_n)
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
        return _shown(k, of, percentage.is_percent, percentage.decimals + _EXTRA_DECIMALS)

    if n is not None:
        counts = _fitting(conv, n)
        truncated = () if counts else _fitting(trunc, n)
        k_below = min(max(floor(value * n), 0), n)
        k_above = min(max(ceil(value * n), 0), n)

        def known(tier: Tier, explanation: str, tested: tuple[str, ...] = ("percentage", "n")) -> GrimPercentageResult:
            return GrimPercentageResult(
                tier=tier,
                inputs_tested=tested,
                experimental=experimental,
                explanation=explanation,
                reported_percentage=percentage.text,
                counts=tuple(shown(k, n) for k in counts),
                counts_if_truncated=tuple(shown(k, n) for k in truncated),
                nearest_below=shown(k_below, n),
                nearest_above=shown(k_above, n),
            )

        if n * unit >= 1:
            return known(
                Tier.NOT_CHECKABLE,
                f"With n = {n}, shares step by 1/{n}, no coarser than the printed precision "
                f"({precision}), so every value printed that way is possible. Nothing was tested.",
                tested=(),
            )
        if counts:
            return known(Tier.FEASIBLE, f"With n = {n}, a whole count gives a share that rounds to {percentage.text}.")
        if truncated:
            return known(
                Tier.UNUSUAL_ROUNDING,
                f"With n = {n}, no whole count gives a share that rounds to {percentage.text}; "
                "one fits only if the share was truncated instead of rounded.",
            )
        return known(
            Tier.INFEASIBLE,
            f"With n = {n}, no whole count gives a share that rounds or truncates to {percentage.text}.",
        )

    assert max_n is not None
    ns = tuple(m for m in range(1, max_n + 1) if _fitting(conv, m))
    fitting = set(ns)
    ns_truncated = tuple(m for m in range(1, max_n + 1) if m not in fitting and _fitting(trunc, m))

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
