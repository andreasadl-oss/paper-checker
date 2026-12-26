"""DEBIT: can a binary variable have the reported mean and SD? (catalogue check #15)

Implements Heathers (2025) §6.1, "Analyzing regression coefficients with
DEBIT" (Heathers and Brown's DEBIT). The mean of 0/1 data fixes its SD:
with k ones among n values,

    mean = k / n,
    SD² = k (n - k) / (n (n - 1))   (the sample SD, n - 1 denominator: the book's formula),
    SD² = k (n - k) / n²            (the population SD, n denominator).

So the printed mean and SD are possible only if some whole k in 0..n has
k/n in the mean's rounding interval (GRIM on the mean, the arithmetic
`check_grim_percentage` uses) and, under one of the two formulas, an SD in
the SD's rounding interval. Papers rarely say which SD they print, so both
are tried, and the result is flagged only if neither fits. This is
`scrutiny` 1.0.0's `debit()` with `formula = "exact"` and
`sd_meaning = "sd_sample_or_pop"`; the book's own reading treats the mean as
a continuous value (scrutiny's `"mean_n"`), which misses a mean that no
whole count gives.

Printed values stand for closed intervals, so exact halves fit whichever
way they were rounded; SD² is compared with the squared interval, so the
arithmetic is exact. FEASIBLE if some k fits with both values rounded;
UNUSUAL_ROUNDING if some fits only when the mean or the SD (or both) was
truncated or rounded twice; else INFEASIBLE.

What can fail (ADR 0012): the SD always can. No 0/1 data have an SD above
√(n / (4 (n - 1))), so every SD printed above that fails, whatever n and
the mean's precision, and the reading "it and every SD printed above it
fit" that makes GRIMMER's SD untestable never holds. So DEBIT is
NOT_CHECKABLE only without the declaration, even when the mean on its own
could not fail (n × unit >= 1).

DEBIT is valid only for a variable coded 0/1 with each participant counted
once, so it runs only when the user declares the data binary: never for a
weighted or imputed mean.

This module is pure: no I/O, no LLM, exact rational arithmetic throughout.
"""

from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass
from fractions import Fraction
from typing import Callable

from dtacheck.checks._grim import PrintedGrain
from dtacheck.display import ratio_text, root_text, shown_decimals
from dtacheck.errors import InputError, whole_number
from dtacheck.registry import REGISTRY
from dtacheck.reported import ANY_ROUNDING, Interval, Reported, unusual_text
from dtacheck.result import CheckResult, Tier

__all__ = ["DebitResult", "check_debit"]

NAME = "debit"
_WITNESSES_KEPT = 10
_SAMPLE, _POPULATION = "n - 1", "n"


@dataclass(kw_only=True)
class DebitResult(CheckResult):
    reported_mean: str = ""
    reported_sd: str = ""
    # The SD formulas, by denominator ("n - 1", "n"), under which some count
    # fits (under the readings the tier rests on).
    formulas: tuple[str, ...] = ()
    # Up to ten counts of ones that reproduce the printed mean and SD, as
    # "k/n ≈ mean, SD (n - 1) ≈ x".
    witnesses: tuple[str, ...] = ()
    # The achievable SDs nearest at or below and at or above the printed
    # one, over the counts the mean allows and both formulas, in that form.
    nearest_sd_below: str = ""
    nearest_sd_above: str = ""


def check_debit(*, mean: Reported, sd: Reported, n: int, binary_data: bool = False) -> DebitResult:
    """Can n values coded 0 or 1 have this mean and SD?

    `mean` and `sd` are as printed (the mean as a proportion, e.g. "0.41";
    the SD with either denominator, n - 1 or n: both are tried); `n` is the
    number of participants. `binary_data` declares that the variable is
    coded 0/1 and each participant counts once; without it nothing is
    tested (NOT_CHECKABLE), so DEBIT is never applied to a weighted or
    imputed mean.

    INFEASIBLE if no whole count of ones gives a mean and SD that round
    (once or twice) or truncate to the printed ones (this includes a mean that
    fails GRIM);
    UNUSUAL_ROUNDING if some fit only when a value was truncated or rounded twice;
    NOT_CHECKABLE without the declaration. n below 2, a mean outside 0 to
    1, a negative SD, or a value printed as a percentage are input errors.

    Implements Heathers (2025) §6.1, DEBIT.
    """
    experimental = REGISTRY[NAME].experimental
    n = whole_number(n, "n", minimum=2, why="for an SD")
    for name, value in (("mean", mean), ("sd", sd)):
        if value.is_percent:
            raise InputError(
                f"{name} {value.text!r} is a percentage; DEBIT tests the mean and SD of a 0/1 "
                "variable, so enter them as proportions (e.g. 0.41 and 0.49)"
            )
    if mean.is_negative or mean.exact().lo > 1:
        raise InputError(f"mean {mean.text!r} is not between 0 and 1; the mean of 0/1 data is a proportion")
    if sd.is_negative:
        raise InputError(f"sd {sd.text!r} is negative; an SD is never below 0")
    if not binary_data:
        return DebitResult(
            tier=Tier.NOT_CHECKABLE,
            experimental=experimental,
            explanation=(
                "DEBIT is only valid for a variable coded 0/1 with each participant counted once "
                "(e.g. present/absent), never for a weighted or imputed mean; declare binary data "
                "to run it. Nothing was tested."
            ),
        )

    grain = PrintedGrain.of(mean, shares=True)
    rounded_counts = grain.fitting(grain.conventional, n)
    either_counts = grain.fitting(grain.unusual, n)
    fits = _fits(n, rounded_counts, _squared(sd.conventional()))
    tier = Tier.FEASIBLE
    if not fits:
        fits = _fits(n, either_counts, _squared(sd.unusual()))
        tier = Tier.UNUSUAL_ROUNDING if fits else Tier.INFEASIBLE

    mean_decimals, sd_decimals = shown_decimals(mean), shown_decimals(sd)

    def shown(k: int, formula: str) -> str:
        return (
            f"{ratio_text(k, n, mean_decimals)}, "
            f"SD ({formula}) {root_text(_variance(n, k, formula), sd_decimals)}"
        )

    formulas = tuple(fits)
    below, above = _nearest(n, rounded_counts or either_counts, sd.exact().lo)
    printed = f"a mean of {mean.text} and an SD of {sd.text}"
    if not either_counts:
        explanation = (
            f"With n = {n}, the mean {mean.text} fails GRIM: no whole count of ones out of {n} gives "
            f"that mean under {ANY_ROUNDING}, so no SD can fit (see grim-percentage for the "
            "nearest counts)."
        )
    elif tier is Tier.INFEASIBLE:
        explanation = (
            f"With n = {n}, no count of ones gives {printed}, even if truncated or rounded twice, with the SD's "
            "denominator n - 1 (sample) or n (population)."
        )
    else:
        how = {
            (_SAMPLE,): "with the sample SD (denominator n - 1) only",
            (_POPULATION,): "with the population SD (denominator n) only",
            (_SAMPLE, _POPULATION): "with either SD denominator (n - 1 or n)",
        }[formulas]
        rounding = unusual_text(
            lambda reading: bool(_fits(n, grain.fitting(reading(mean), n), _squared(reading(sd))))
        ) if tier is Tier.UNUSUAL_ROUNDING else ""
        explanation = {
            Tier.FEASIBLE: f"With n = {n}, 0/1 data can give {printed}, {how}.",
            Tier.UNUSUAL_ROUNDING: (
                f"With n = {n}, no count of ones gives {printed} as rounded; some fit only if the "
                f"mean or the SD was {rounding}, {how}."
            ),
        }[tier]
    return DebitResult(
        tier=tier,
        inputs_tested=("mean", "sd", "n"),
        experimental=experimental,
        explanation=explanation,
        reported_mean=mean.text,
        reported_sd=sd.text,
        formulas=formulas,
        witnesses=tuple(shown(k, f) for f, ks in fits.items() for k in ks)[:_WITNESSES_KEPT],
        nearest_sd_below=shown(*below) if below else "",
        nearest_sd_above=shown(*above) if above else "",
    )


def _variance(n: int, k: int, formula: str) -> Fraction:
    return Fraction(k * (n - k), n * (n - 1) if formula == _SAMPLE else n * n)


def _squared(sd: Interval) -> Interval:
    """The SD² for SDs in `sd` (clipped at 0, which an SD cannot go below)."""
    if sd.lo < 0:
        return Interval(Fraction(0), sd.hi**2, True, sd.hi_closed)
    return Interval(sd.lo**2, sd.hi**2, sd.lo_closed, sd.hi_closed)


def _monotone_parts(n: int, counts: range) -> tuple[range, range]:
    """`counts` split where k (n - k) peaks, both parts ordered so that
    k (n - k) does not decrease along them."""
    half = n // 2
    rising = range(counts.start, min(counts.stop, half + 1))
    falling = range(max(counts.start, half + 1), counts.stop)
    return rising, falling[::-1]


def _first(ks: range, holds: Callable[[int], bool]) -> int:
    """The index of the first k in `ks` for which `holds`, which is false
    and then true along `ks`; len(ks) if none."""
    return bisect_left(ks, True, key=holds)


def _reaches(x: Fraction, i: Interval) -> bool:
    """x is at or above the bottom of `i` (above it, if that end is open)."""
    return i.lo <= x if i.lo_closed else i.lo < x


def _fits(n: int, counts: range, sd_squared: Interval) -> dict[str, list[int]]:
    """For each formula, up to ten k from `counts` whose SD² is in
    `sd_squared`. Each part of `counts` is monotone in SD², so the fitting
    k form one run per part, found by bisection."""
    found: dict[str, list[int]] = {}
    for formula in (_SAMPLE, _POPULATION):
        ks_fitting: list[int] = []
        for ks in _monotone_parts(n, counts):
            start = _first(ks, lambda k: _reaches(_variance(n, k, formula), sd_squared))
            for k in ks[start : start + _WITNESSES_KEPT - len(ks_fitting)]:
                if _variance(n, k, formula) not in sd_squared:
                    break
                ks_fitting.append(k)
        if ks_fitting:
            found[formula] = sorted(ks_fitting)
    return found


def _nearest(n: int, counts: range, v: Fraction) -> tuple[tuple[int, str] | None, tuple[int, str] | None]:
    """The (k, formula) whose SD is nearest at or below, and at or above, `v`."""
    below: tuple[int, str] | None = None
    above: tuple[int, str] | None = None
    target = v * v
    for formula in (_SAMPLE, _POPULATION):
        for ks in _monotone_parts(n, counts):
            i = _first(ks, lambda k: _variance(n, k, formula) >= target)
            if i < len(ks) and (above is None or _variance(n, ks[i], formula) < _variance(n, *above)):
                above = (ks[i], formula)
            j = _first(ks, lambda k: _variance(n, k, formula) > target) - 1
            if j >= 0 and (below is None or _variance(n, ks[j], formula) > _variance(n, *below)):
                below = (ks[j], formula)
    return below, above
