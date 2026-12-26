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
only if truncated or rounded twice (tier 2) if k/N lies in that wider
interval (`Reported.unusual`) and in no conventional one. When the grain 1/N is
no coarser than one unit of the printed precision, every printed mean is
possible and GRIM can test nothing: NOT_CHECKABLE, so that such a mean is never
mistaken for a pass (docs/adr/0012).

GRIM is valid only for integer data. Age, BMI and lab values are not, and
on them GRIM flags honest means, so the check runs only when the user
declares the data integer-valued.

This module is pure: no I/O, no LLM, exact rational arithmetic throughout.
"""

from __future__ import annotations

from dataclasses import dataclass

from dtacheck.checks._grim import PrintedGrain
from dtacheck.display import ratio_text, shown_decimals
from dtacheck.errors import InputError, whole_number
from dtacheck.registry import REGISTRY
from dtacheck.reported import ANY_ROUNDING, Reported, decimal_text, unusual_text
from dtacheck.result import CheckResult, Tier

__all__ = ["GrimResult", "check_grim"]

NAME = "grim"


@dataclass(kw_only=True)
class GrimResult(CheckResult):
    reported_mean: str = ""
    # The step between achievable means, 1/(n * items).
    granularity: str = ""
    # The nearest achievable means at or below and at or above the printed
    # value, as "sum/N = mean" (or "≈" when the decimal is not exact).
    nearest_below: str = ""
    nearest_above: str = ""


def check_grim(*, mean: Reported, n: int, items: int = 1, integer_data: bool = False) -> GrimResult:
    """Can n participants' scores on an integer-scored scale have this mean?

    `mean` is the mean as printed; `n` the number of participants it
    describes; `items` the number of integer-scored items averaged into
    each participant's score (1 for a sum score or a single item).
    `integer_data` declares that every response is a whole number; without
    it nothing is tested (NOT_CHECKABLE), so GRIM is never applied to age,
    BMI or lab values.

    INFEASIBLE if no whole-number sum gives a mean that rounds to the
    printed one, even if truncated or rounded twice; UNUSUAL_ROUNDING if one
    fits only that way; NOT_CHECKABLE without the declaration, or when n * items is
    so large that every printed mean is possible. n or items below 1, or a
    mean printed as a percentage, are input errors.

    Implements Heathers (2025) §4.4.1, GRIM: assessing means.
    """
    experimental = REGISTRY[NAME].experimental
    n, items = whole_number(n, "n", minimum=1), whole_number(items, "items", minimum=1)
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
    printed = PrintedGrain.of(mean)
    fit = printed.fit(n_values)
    grain = f"n × items = {n} × {items} = {n_values}" if items > 1 else f"n = {n}"
    how = unusual_text(lambda reading: bool(printed.fitting(reading(mean), n_values)))
    explanation = {
        Tier.NOT_CHECKABLE: (
            f"With {grain}, means step by 1/{n_values}, no coarser than the printed "
            f"precision ({decimal_text(printed.unit)}), so every mean printed to "
            f"{mean.decimals} decimal(s) is possible. Nothing was tested."
        ),
        Tier.FEASIBLE: f"With {grain}, a whole-number sum gives a mean that rounds to {mean.text}.",
        Tier.UNUSUAL_ROUNDING: (
            f"With {grain}, no whole-number sum gives a mean that rounds to {mean.text}; "
            f"one fits only if the mean was {how}."
        ),
        Tier.INFEASIBLE: f"With {grain}, no whole-number sum gives a mean of {mean.text} under {ANY_ROUNDING}.",
    }[fit.tier]
    decimals = shown_decimals(mean)
    return GrimResult(
        tier=fit.tier,
        inputs_tested=() if fit.tier is Tier.NOT_CHECKABLE else ("mean", "n", "items"),
        experimental=experimental,
        explanation=explanation,
        reported_mean=mean.text,
        granularity=f"1/{n_values}",
        nearest_below=ratio_text(fit.nearest_below, n_values, decimals),
        nearest_above=ratio_text(fit.nearest_above, n_values, decimals),
    )
