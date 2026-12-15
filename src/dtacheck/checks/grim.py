"""GRIM: can a mean of integer data take the reported value? (catalogue check #7)

Implements Heathers (2025) §4.4.1, "Assessing means". A mean of n whole
numbers is a whole number divided by n, so many printed decimals cannot be
such a mean. With a scale of `items` integer-scored items averaged into
each participant's score, the sample mean is (sum of all n * items
responses) / (n * items): the grain is 1/N with N = n * items. (For a sum
score, or a single item, items = 1.)

A printed mean stands for the closed interval it could have been rounded
from, so exact halves are accepted whichever way they were rounded. The
mean is possible if some whole number k has k/N in that interval; it fits
only if truncated (tier 2) if k/N lies in the truncation interval and in
no conventional one. When the grain 1/N is no coarser than one unit of the
printed precision, every printed mean is possible and GRIM can test
nothing: NOT_CHECKABLE, so that such a mean is never mistaken for a pass
(docs/adr/0012).

GRIM is valid only for integer data. Age, BMI and lab values are not, and
on them GRIM flags honest means, so the check runs only when the user
declares the data integer-valued.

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

__all__ = ["GrimResult", "check_grim"]

NAME = "grim"
_EXTRA_DECIMALS = 2  # achievable means are shown this many decimals past the mean's


@dataclass(kw_only=True)
class GrimResult(CheckResult):
    reported_mean: str = ""
    # The step between achievable means, 1/(n * items).
    granularity: str = ""
    # The nearest achievable means at or below and at or above the printed
    # value, as "sum/N = mean" (or "≈" when the decimal is not exact).
    nearest_below: str = ""
    nearest_above: str = ""


def _whole(name: str, x: object) -> int:
    if isinstance(x, bool) or not isinstance(x, int):
        raise InputError(f"{name} must be a whole number, got {x!r}")
    if x < 1:
        raise InputError(f"{name} must be at least 1, got {x}")
    return x


def _has_multiple(i: Interval, n_values: int) -> bool:
    """Is some k/n_values (k whole) in `i`?"""
    lo, hi = i.lo * n_values, i.hi * n_values
    k = ceil(lo)
    if k == lo and not i.lo_closed:
        k += 1
    return k < hi or (k == hi and i.hi_closed)


def _shown(k: int, n_values: int, decimals: int) -> str:
    x = Fraction(k, n_values)
    scaled = x * 10**decimals
    if scaled.denominator == 1:
        return f"{k}/{n_values} = {decimal_text(x)}"
    # Rounded half away from zero, for display only.
    q = floor(abs(scaled) + Fraction(1, 2))
    return f"{k}/{n_values} ≈ {decimal_text(Fraction(q if x > 0 else -q, 10**decimals))}"


def check_grim(*, mean: Reported, n: int, items: int = 1, integer_data: bool = False) -> GrimResult:
    """Can n participants' scores on an integer-scored scale have this mean?

    `mean` is the mean as printed; `n` the number of participants it
    describes; `items` the number of integer-scored items averaged into
    each participant's score (1 for a sum score or a single item).
    `integer_data` declares that every response is a whole number; without
    it nothing is tested (NOT_CHECKABLE), so GRIM is never applied to age,
    BMI or lab values.

    INFEASIBLE if no whole-number sum gives a mean that rounds to the
    printed one, even if truncated; UNUSUAL_ROUNDING if one fits only when
    truncated; NOT_CHECKABLE without the declaration, or when n * items is
    so large that every printed mean is possible. n or items below 1, or a
    mean printed as a percentage, are input errors.

    Implements Heathers (2025) §4.4.1, GRIM: assessing means.
    """
    experimental = REGISTRY[NAME].experimental
    n, items = _whole("n", n), _whole("items", items)
    if mean.is_percent:
        raise InputError(
            f"{mean.text!r} is a percentage; GRIM here tests a mean of integer scores, "
            "so enter it as printed without percent"
        )
    if not integer_data:
        return GrimResult(
            tier=Tier.NOT_CHECKABLE,
            experimental=experimental,
            explanation=(
                "GRIM is only valid for integer-valued data (e.g. questionnaire items "
                "scored in whole numbers), never for age, BMI or lab values; declare "
                "integer data to run it. Nothing was tested."
            ),
        )

    n_values = n * items
    conv = mean.conventional()
    unit = conv.hi - conv.lo
    printed_decimals = mean.decimals
    value = (conv.lo + conv.hi) / 2
    k_below, k_above = floor(value * n_values), ceil(value * n_values)
    shown_decimals = printed_decimals + _EXTRA_DECIMALS

    def result(tier: Tier, explanation: str, tested: tuple[str, ...] = ("mean", "n", "items")) -> GrimResult:
        return GrimResult(
            tier=tier,
            inputs_tested=tested,
            experimental=experimental,
            explanation=explanation,
            reported_mean=mean.text,
            granularity=f"1/{n_values}",
            nearest_below=_shown(k_below, n_values, shown_decimals),
            nearest_above=_shown(k_above, n_values, shown_decimals),
        )

    grain = f"n × items = {n} × {items} = {n_values}" if items > 1 else f"n = {n}"
    if n_values * unit >= 1:
        return result(
            Tier.NOT_CHECKABLE,
            f"With {grain}, means step by 1/{n_values}, no coarser than the printed "
            f"precision ({decimal_text(unit)}), so every mean printed to "
            f"{printed_decimals} decimal(s) is possible. Nothing was tested.",
            tested=(),
        )
    if _has_multiple(conv, n_values):
        return result(
            Tier.FEASIBLE,
            f"With {grain}, a whole-number sum gives a mean that rounds to {mean.text}.",
        )
    if _has_multiple(mean.rounded_or_truncated(), n_values):
        return result(
            Tier.UNUSUAL_ROUNDING,
            f"With {grain}, no whole-number sum gives a mean that rounds to {mean.text}; "
            "one fits only if the mean was truncated instead of rounded.",
        )
    return result(
        Tier.INFEASIBLE,
        f"With {grain}, no whole-number sum gives a mean that rounds or truncates to {mean.text}.",
    )
