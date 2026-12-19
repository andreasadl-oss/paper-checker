"""Scatter plots: more distinct markers than the reported n (catalogue check #25).

Implements the simplest reading of Heathers (2025) §7.1, "Scatter plots (XY
data)": a scatter plot of one sample shows one marker per participant.
Overplotting, identical values and markers hidden behind others only ever
lower the number of markers a reader can tell apart, never raise it, so a
plot with more distinct markers than the reported n is impossible as
described. Fewer markers than n is never a flag.

The count is a person's (or, later, a figure reader's: an adapter, ADR
0002), and the check takes it as given. It runs only when the user declares
that the plot shows one sample with one marker per participant: pooled
groups, repeated time points or plotted summaries legitimately give more
markers than n.

This module is pure: no I/O, no LLM.
"""

from __future__ import annotations

from dataclasses import dataclass

from dtacheck.errors import whole_number
from dtacheck.registry import REGISTRY
from dtacheck.result import CheckResult, Tier

__all__ = ["ScatterCountResult", "check_scatter_count"]

NAME = "scatter-count"


@dataclass(kw_only=True)
class ScatterCountResult(CheckResult):
    markers: int = 0  # distinct markers counted in the plot
    n: int = 0  # participants reported for the plot
    excess: int = 0  # markers beyond n (0 when the count fits)


def check_scatter_count(*, markers: int, n: int, one_sample: bool = False) -> ScatterCountResult:
    """Can a scatter plot of n participants show this many distinct markers?

    `markers` is the number of clearly separate markers in the plot (a blob
    is one marker; legend symbols are not data); `n` the reported number of
    participants the plot shows. `one_sample` declares that the plot shows
    one sample with one marker per participant (no pooled groups, repeated
    time points or plotted summaries such as group means); without it
    nothing is tested (NOT_CHECKABLE).

    INFEASIBLE if markers > n; otherwise FEASIBLE. A negative or non-whole
    count, or n below 1, is an input error.

    Implements Heathers (2025) §7.1, Scatter plots (XY data).
    """
    markers = whole_number(markers, "markers", minimum=0)
    n = whole_number(n, "n", minimum=1)
    experimental = REGISTRY[NAME].experimental
    excess = max(markers - n, 0)
    if not one_sample:
        return ScatterCountResult(
            tier=Tier.NOT_CHECKABLE,
            experimental=experimental,
            explanation=(
                "A plot can honestly show more markers than n when it pools groups, repeats time "
                "points or plots summaries; declare one_sample (one marker per participant) to run "
                "the check. Nothing was tested."
            ),
            markers=markers,
            n=n,
            excess=excess,
        )
    if excess:
        tier = Tier.INFEASIBLE
        explanation = (
            f"The plot shows {markers} distinct markers, {excess} more than the {n} participants "
            "reported. Overplotting can only hide markers, so no plot of these participants shows "
            "this many."
        )
    else:
        tier = Tier.FEASIBLE
        explanation = (
            f"The plot shows {markers} distinct markers for {n} participants; overplotting or "
            "identical values can hide markers, so this fits."
        )
    return ScatterCountResult(
        tier=tier,
        inputs_tested=("markers", "n"),
        experimental=experimental,
        explanation=explanation,
        markers=markers,
        n=n,
        excess=excess,
    )
