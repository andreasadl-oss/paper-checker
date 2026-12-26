"""AUC grain: GRIM for the area under an empirical ROC curve (catalogue A3).

A DTA addition, not in the book. The area under the empirical
(trapezoidal) ROC curve equals the Mann-Whitney U statistic divided by
n_pos × n_neg: the share of (positive, negative) pairs the test ranks
correctly, ties counting ½ (Bamber 1975, "The area above the ordinal
dominance graph and the area below the receiver operating characteristic
graph", J. Math. Psychol. 12:387-415; Hanley and McNeil 1982, "The meaning
and use of the area under a receiver operating characteristic (ROC) curve",
Radiology 143:29-36). So AUC × 2 × n_pos × n_neg is a whole number, and
AUC × n_pos × n_neg is one when no two participants can share a test
value. Reading that as a GRIM test (Heathers 2025, §4.4.1) is ours: as far
as we know it is unpublished.

The printed AUC stands for its closed rounding interval, read exactly, and
the arithmetic is GRIM's (`dtacheck.checks._grim`): the grain is 1/N with
N = 2 n_pos n_neg (ties possible, the default and the weaker check) or
n_pos n_neg (declared without ties). FEASIBLE when some k/N rounds to the
printed AUC, UNUSUAL_ROUNDING when one fits only truncated or rounded
twice, INFEASIBLE when none fits any way, and NOT_CHECKABLE when the grain is no
coarser than one unit of the printed precision (every printed AUC is possible:
at 3 decimals, n_pos × n_neg ≥ 500 with ties possible, ≥ 1,000 without;
docs/adr/0012).

With n_total and the prevalence in place of n_pos and n_neg, every split
the prevalence allows (a whole n_pos out of n_total, as `two-by-two` reads
a prevalence) is tried, each with n_pos and n_neg at least 1, and the AUC
is flagged only if it fits none. If any split it fits conventionally
leaves the AUC unable to fail, nothing was tested. If the prevalence fits
no split, the AUC is NOT_CHECKABLE: the flag belongs to `two-by-two`.

Only the apparent, empirical AUC on exactly these patients lies on this
grid, so the check runs only when the user declares it is one. Binormal or
smoothed AUCs, partial AUCs, optimism-corrected (bootstrap) AUCs,
cross-validated or averaged AUCs, AUCs on imputed or weighted data, and an
AUC computed on fewer patients than reported (missing test results) are
all off the grid.

This module is pure: no I/O, no LLM, exact rational arithmetic throughout.
"""

from __future__ import annotations

from dataclasses import dataclass

from dtacheck.checks._grim import GrimFit, PrintedGrain
from dtacheck.display import ratio_text, shown_decimals
from dtacheck.errors import InputError, whole_number
from dtacheck.registry import REGISTRY
from dtacheck.reported import ANY_ROUNDING, Reading, Reported, decimal_text, unusual_text
from dtacheck.result import CheckResult, Tier

__all__ = ["AucGrainResult", "check_auc_grain"]

NAME = "auc-grain"

_OFF_GRID = (
    "binormal or smoothed AUCs, partial AUCs, optimism-corrected (bootstrap) AUCs, cross-validated "
    "or averaged AUCs, AUCs on imputed or weighted data, and an AUC computed on fewer patients than "
    "reported"
)


@dataclass(kw_only=True)
class AucGrainResult(CheckResult):
    reported_auc: str = ""
    # The step between achievable AUCs, 1/N, with one split; "" with several.
    granularity: str = ""
    # The nearest achievable AUCs at or below and at or above the printed
    # value, as "k/N = AUC" (or "≈"); with several splits, "".
    nearest_below: str = ""
    nearest_above: str = ""
    # With n_total and prevalence: each split tried, its grain and the tier
    # the AUC gets there.
    splits: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Split:
    n_pos: int
    n_neg: int
    prevalence_unusual: bool  # the prevalence fits this split only if truncated or rounded twice
    fit: GrimFit
    n_values: int

    def tier(self) -> Tier:
        if self.fit.tier is Tier.NOT_CHECKABLE:
            return Tier.UNUSUAL_ROUNDING if self.prevalence_unusual else Tier.NOT_CHECKABLE
        if self.fit.tier is Tier.FEASIBLE and self.prevalence_unusual:
            return Tier.UNUSUAL_ROUNDING
        return self.fit.tier


def _splits(
    n_pos: int | None, n_neg: int | None, n_total: int | None, prevalence: Reported | None
) -> list[tuple[int, int, bool]]:
    """(n_pos, n_neg, prevalence fits only truncated or rounded twice) for every split to try."""
    if n_pos is not None or n_neg is not None:
        if n_pos is None or n_neg is None:
            raise InputError("give both n_pos and n_neg, or n_total with the prevalence")
        if n_total is not None or prevalence is not None:
            raise InputError("give n_pos and n_neg, or n_total with the prevalence, not both")
        n_pos = whole_number(n_pos, "n_pos", minimum=1, why="(an AUC needs both groups)")
        n_neg = whole_number(n_neg, "n_neg", minimum=1, why="(an AUC needs both groups)")
        return [(n_pos, n_neg, False)]
    if n_total is None or prevalence is None:
        raise InputError("give n_pos and n_neg, or n_total with the prevalence")
    n_total = whole_number(n_total, "n_total", minimum=2, why="(an AUC needs both groups)")
    # Every split the prevalence allows, rounded or only truncated or rounded
    # twice: a split that needs that can still give a tier-2 fit.
    printed = PrintedGrain.of(prevalence, shares=True)
    counts = printed.fitting(printed.conventional, n_total)
    either = printed.fitting(printed.unusual, n_total)
    found = [(k, n_total - k, k not in counts) for k in either]
    return [s for s in sorted(found) if 0 < s[0] < n_total]


def check_auc_grain(
    *,
    auc: Reported,
    n_pos: int | None = None,
    n_neg: int | None = None,
    n_total: int | None = None,
    prevalence: Reported | None = None,
    empirical_auc: bool = False,
    no_ties: bool = False,
) -> AucGrainResult:
    """Can an empirical AUC on n_pos and n_neg participants take this value?

    `auc` is the AUC as printed (a proportion such as ".873", or "87.3%").
    Give `n_pos` and `n_neg`, or `n_total` with the reported `prevalence`
    (every split it allows is tried). `empirical_auc` declares that the AUC
    is the apparent, empirical (trapezoidal, Mann-Whitney) AUC on exactly
    these participants; without it nothing is tested (NOT_CHECKABLE).
    `no_ties` declares that no positive and negative participant can share
    a test value, which halves the grain; by default ties are possible.

    INFEASIBLE if no whole count over 2 n_pos n_neg (n_pos n_neg without
    ties) gives an AUC that rounds (once or twice) or truncates to
    the printed one, under any split tried. An AUC outside [0, 1], n_pos or
    n_neg below 1, or an incomplete or mixed set of sizes are input errors.

    A DTA addition (Bamber 1975; Hanley and McNeil 1982), read with the
    reasoning of Heathers (2025) §4.4.1, GRIM.
    """
    experimental = REGISTRY[NAME].experimental
    value = auc.conventional()
    if auc.is_negative or value.lo > 1:
        raise InputError(f"auc must be between 0 and 1 (or 0% and 100%), got {auc.text!r}")
    splits = _splits(n_pos, n_neg, n_total, prevalence)
    if not empirical_auc:
        return AucGrainResult(
            tier=Tier.NOT_CHECKABLE,
            experimental=experimental,
            explanation=(
                "Only the apparent, empirical (trapezoidal) AUC on exactly these participants is a "
                "count over n_pos × n_neg; declare empirical_auc to run the check. Off the grid: "
                f"{_OFF_GRID}. Nothing was tested."
            ),
            reported_auc=auc.text,
        )
    if not splits:
        return AucGrainResult(
            tier=Tier.NOT_CHECKABLE,
            experimental=experimental,
            explanation=(
                f"No split of {n_total} participants with both groups non-empty gives the reported "
                "prevalence, so there is no n_pos and n_neg to test the AUC against; the flag, if "
                "any, belongs to two-by-two."
            ),
            reported_auc=auc.text,
        )
    printed = PrintedGrain.of(auc, shares=True)
    factor = 1 if no_ties else 2
    tried = []
    for pos, neg, unusual in splits:
        n_values = factor * pos * neg
        tried.append(_Split(pos, neg, unusual, printed.fit(n_values), n_values))
    tiers = {s.tier() for s in tried}
    tier = next(t for t in (Tier.NOT_CHECKABLE, Tier.FEASIBLE, Tier.UNUSUAL_ROUNDING, Tier.INFEASIBLE) if t in tiers)

    def fits_all(reading: Reading) -> bool:
        allowed = None
        if prevalence is not None and n_total is not None:
            allowed = PrintedGrain.of(prevalence, shares=True).fitting(reading(prevalence), n_total)
        return any(
            printed.fitting(reading(auc), s.n_values) for s in tried if allowed is None or s.n_pos in allowed
        )

    how = unusual_text(fits_all) if tier is Tier.UNUSUAL_ROUNDING else ""
    ties = "no ties" if no_ties else "ties possible"
    decimals = shown_decimals(auc)
    if n_total is None:  # n_pos and n_neg given: one split
        s = tried[0]
        grain = f"n_pos = {s.n_pos}, n_neg = {s.n_neg} ({ties})"
        explanation = {
            Tier.NOT_CHECKABLE: (
                f"With {grain}, AUCs step by 1/{s.n_values}, no coarser than the printed precision "
                f"({decimal_text(printed.unit)}), so every AUC printed to {auc.decimals} decimal(s) "
                "is possible. Nothing was tested."
            ),
            Tier.FEASIBLE: f"With {grain}, a whole count over {s.n_values} gives an AUC that rounds to {auc.text}.",
            Tier.UNUSUAL_ROUNDING: (
                f"With {grain}, no whole count over {s.n_values} gives an AUC that rounds to "
                f"{auc.text}; one fits only if the AUC was {how}."
            ),
            Tier.INFEASIBLE: (
                f"With {grain}, no whole count over {s.n_values} gives an AUC of "
                f"{auc.text} under {ANY_ROUNDING}."
            ),
        }[tier]
        return AucGrainResult(
            tier=tier,
            inputs_tested=() if tier is Tier.NOT_CHECKABLE else ("auc", "n_pos", "n_neg"),
            experimental=experimental,
            explanation=explanation,
            reported_auc=auc.text,
            granularity=f"1/{s.n_values}",
            nearest_below=ratio_text(s.fit.nearest_below, s.n_values, decimals),
            nearest_above=ratio_text(s.fit.nearest_above, s.n_values, decimals),
        )

    def nearest(s: _Split) -> str:
        below = ratio_text(s.fit.nearest_below, s.n_values, decimals)
        above = ratio_text(s.fit.nearest_above, s.n_values, decimals)
        return f"nearest {below}" if below == above else f"nearest {below} and {above}"

    shown = tuple(
        f"n_pos = {s.n_pos}, n_neg = {s.n_neg}: grain 1/{s.n_values}, {nearest(s)}, {s.tier().name}"
        + (" (prevalence fits only truncated or rounded twice)" if s.prevalence_unusual else "")
        for s in tried
    )
    assert prevalence is not None
    sizes = f"{len(tried)} split(s) of {n_total} that the prevalence {prevalence.text} allows ({ties})"
    explanation = {
        Tier.NOT_CHECKABLE: (
            f"Of the {sizes}, one or more has a grain no coarser than the printed precision, so "
            f"every AUC printed to {auc.decimals} decimal(s) is possible. Nothing was tested."
        ),
        Tier.FEASIBLE: f"Of the {sizes}, one or more gives an AUC that rounds to {auc.text}.",
        Tier.UNUSUAL_ROUNDING: (
            f"Of the {sizes}, none gives an AUC that rounds to {auc.text} with the prevalence "
            f"rounded too; one fits only if a value was {how}."
        ),
        Tier.INFEASIBLE: f"Of the {sizes}, none gives an AUC of {auc.text} under {ANY_ROUNDING}.",
    }[tier]
    return AucGrainResult(
        tier=tier,
        inputs_tested=() if tier is Tier.NOT_CHECKABLE else ("auc", "n_total", "prevalence"),
        experimental=experimental,
        explanation=explanation,
        reported_auc=auc.text,
        splits=shown,
    )
