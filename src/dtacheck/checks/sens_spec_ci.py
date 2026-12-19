"""CI recomputation for sensitivity and specificity (catalogue A1).

Question answered: does any standard method, from any 2x2 table that
fits the reported metrics, give the printed 95% confidence interval for
sensitivity or specificity?

A DTA addition, not in the book. It builds on Heathers (2025) §4.4.3,
"Reconstructing contingency tables" (`dtacheck.checks.contingency`): a
sensitivity is TP / n_pos and a specificity TN / n_neg, so every table
that fits gives a count x out of n, and each method gives a CI from x and
n alone. Four methods are tried, with p = x / n and z = Φ⁻¹(.975):

- **Wald**: p ± z sqrt(p(1 - p) / n), limited to [0, 1].
- **Wilson** (score interval, no correction).
- **Wilson with continuity correction**, as R's `prop.test` and VassarStats
  print it: Wilson with p - 1/2n for the lower limit and p + 1/2n for the
  upper (0 and 1 when those leave [0, 1]).
- **Clopper-Pearson** ("exact"): Beta quantiles.

The CI is flagged only if no method on any fitting table gives both
limits. Other methods (Agresti-Coull, Jeffreys, mid-p, bootstrap) are not
tried, so a flag says which methods it rests on.

**Which tables.** The 2x2 check is asked once with the reported values.
If no table fits, the metrics themselves are infeasible and the CI is
NOT_CHECKABLE: the flag belongs to the 2x2 result, not here. Otherwise
the CI's own metric must be reported, and each count x out of n that
could round (or truncate) to it is put to the 2x2 check again, with that
metric printed to more decimals than any other count out of n could
round to. That pins the count, so the 2x2 check says whether a table with
exactly this count fits every other reported value, and no list of
witness tables is ever cut short.

**Printed cells** (issue #44). TP, FP, FN and TN, where the paper prints
them, go to the 2x2 check with the metrics, so only tables with exactly
those cells are tried, and TP + FN or FP + TN give the group size.

**Rounding.** Each printed limit stands for its rounding interval (closed,
with the floating-point tolerance of `dtacheck.recompute`). A (count,
method) pair fits as well as its worst part: the table, the metric and
both limits. FEASIBLE if one fits under conventional rounding throughout;
UNUSUAL_ROUNDING if one fits only when some value was truncated;
INFEASIBLE if none fits either way.

This module is pure: no I/O, no LLM.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from typing import Callable

from scipy import stats

from dtacheck.checks.contingency import CELLS, check_two_by_two, implied_sizes
from dtacheck.errors import InputError
from dtacheck.recompute import Fit, MethodTried, Range, RecomputationResult, meets
from dtacheck.registry import REGISTRY
from dtacheck.reported import Interval, Reported, decimal_text
from dtacheck.result import Note, Tier

__all__ = ["SensSpecCIResult", "check_sens_spec_ci"]

NAME = "sens-spec-ci"
METRICS = ("sensitivity", "specificity")
_ALPHA = 0.05
_Z = float(stats.norm.ppf(1 - _ALPHA / 2))

WALD = "Wald"
WILSON = "Wilson"
WILSON_CC = "Wilson with continuity correction"
CLOPPER_PEARSON = "Clopper-Pearson"

CI = tuple[float, float]


@dataclass(kw_only=True)
class SensSpecCIResult(RecomputationResult):
    metric: str = ""  # sensitivity or specificity
    counts: tuple[str, ...] = ()  # each count x/n from a fitting table that was tried


def _wald(x: int, n: int) -> CI:
    p = x / n
    half = _Z * math.sqrt(p * (1 - p) / n)
    return max(0.0, p - half), min(1.0, p + half)


def _wilson_limit(p: float, n: int, sign: int) -> float:
    z2 = _Z * _Z
    centre = p + z2 / (2 * n)
    half = _Z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n))
    return (centre + sign * half) / (1 + z2 / n)


def _wilson(x: int, n: int) -> CI:
    p = x / n
    return max(0.0, _wilson_limit(p, n, -1)), min(1.0, _wilson_limit(p, n, +1))


def _wilson_cc(x: int, n: int) -> CI:
    # R's prop.test: the corrected p for each limit, then Wilson.
    low, high = x / n - 0.5 / n, x / n + 0.5 / n
    lower = 0.0 if low <= 0 else max(0.0, _wilson_limit(low, n, -1))
    upper = 1.0 if high >= 1 else min(1.0, _wilson_limit(high, n, +1))
    return lower, upper


def _clopper_pearson(x: int, n: int) -> CI:
    lower = 0.0 if x == 0 else float(stats.beta.ppf(_ALPHA / 2, x, n - x + 1))
    upper = 1.0 if x == n else float(stats.beta.ppf(1 - _ALPHA / 2, x + 1, n - x))
    return lower, upper


_METHODS: dict[str, Callable[[int, int], CI]] = {
    WALD: _wald,
    WILSON: _wilson,
    WILSON_CC: _wilson_cc,
    CLOPPER_PEARSON: _clopper_pearson,
}


def _fit(value: float, reported: Reported) -> Fit:
    point = Range(value, value)
    if meets(point, reported.conventional()):
        return Fit.ROUNDED
    if meets(point, reported.rounded_or_truncated()):
        return Fit.TRUNCATED
    return Fit.NONE


def _worst(fits: list[Fit]) -> Fit:
    return Fit.NONE if Fit.NONE in fits else Fit.TRUNCATED if Fit.TRUNCATED in fits else Fit.ROUNDED


def _pinned(x: int, n: int) -> Reported:
    """x / n printed to so many decimals that no other count out of n
    rounds or truncates to it (one unit is below 1 / (10 n))."""
    decimals = len(str(n)) + 1
    digits = round(Fraction(x, n) * 10**decimals)
    whole, frac = divmod(digits, 10**decimals)
    return Reported(f"{whole}.{frac:0{decimals}d}")


def _counts(interval: Interval, n: int) -> range:
    """The x in 0..n with x / n possibly in `interval` (its ends treated as closed)."""
    return range(max(0, math.ceil(interval.lo * n)), min(n, math.floor(interval.hi * n)) + 1)


def _two_by_two(
    sizes: dict[str, int | None], metrics: dict[str, Reported | None], cells: dict[str, int | None]
) -> Tier:
    """The 2x2 check's tier, through its public function."""
    return check_two_by_two(
        n_pos=sizes["n_pos"], n_neg=sizes["n_neg"], n_total=sizes["n_total"],
        sensitivity=metrics["sensitivity"], specificity=metrics["specificity"], ppv=metrics["ppv"],
        npv=metrics["npv"], accuracy=metrics["accuracy"], prevalence=metrics["prevalence"],
        tp=cells["tp"], fp=cells["fp"], fn=cells["fn"], tn=cells["tn"],
    ).tier


FITS_SEVERAL_N = "fits-several-n"


def _several_n(fits_by_n: list[tuple[int, Fit]], tier: Tier, own_size: str) -> tuple[Note, ...]:
    """A note when the CI fits, at the result's tier, counts out of more
    than one group size: the pass then says little about the paper."""
    fit = {Tier.FEASIBLE: Fit.ROUNDED, Tier.UNUSUAL_ROUNDING: Fit.TRUNCATED}.get(tier)
    ns = sorted({n for n, f in fits_by_n if f is fit})
    if len(ns) < 2:
        return ()
    return (Note(
        FITS_SEVERAL_N,
        f"The CI fits with {own_size} = {', '.join(map(str, ns))}, so it says little about this table; "
        f"enter {own_size} if the paper gives it.",
    ),)


def _interval_text(i: Interval) -> str:
    return f"{decimal_text(i.lo)} to {decimal_text(i.hi)}"


def check_sens_spec_ci(
    *,
    metric: str,
    lower: Reported | None = None,
    upper: Reported | None = None,
    n_pos: int | None = None,
    n_neg: int | None = None,
    n_total: int | None = None,
    sensitivity: Reported | None = None,
    specificity: Reported | None = None,
    ppv: Reported | None = None,
    npv: Reported | None = None,
    accuracy: Reported | None = None,
    prevalence: Reported | None = None,
    tp: int | None = None,
    fp: int | None = None,
    fn: int | None = None,
    tn: int | None = None,
) -> SensSpecCIResult:
    """Does a Wald, Wilson, continuity-corrected Wilson or Clopper-Pearson
    95% CI, from any 2x2 table that fits the reported metrics, give the
    printed CI from `lower` to `upper` for `metric` ("sensitivity" or
    "specificity")?

    The 2x2 inputs are those of `check_two_by_two`, and the metric whose
    CI this is must be among them; printed cells (tp, fp, fn, tn) narrow
    the tables as they do there. Every printed value is read as the
    interval it could have been rounded from. INFEASIBLE only if no table
    and method fit under any accepted rounding; UNUSUAL_ROUNDING if one
    fits only when a value was truncated; NOT_CHECKABLE if a limit or the
    metric is missing, or if no table fits the metrics at all (then the
    2x2 check has the flag). A limit outside [0, 1] (after reading a
    percent) or a lower limit above the upper one is an input error.

    A DTA addition building on Heathers (2025) §4.4.3, Reconstructing
    contingency tables.
    """
    if metric not in METRICS:
        raise InputError(f"metric must be sensitivity or specificity (got {metric!r})")
    for name, limit in (("lower", lower), ("upper", upper)):
        if limit is not None and not 0 <= limit.exact().lo <= 1:
            hint = "; for a percentage, write it with %" if limit.exact().lo > 1 and not limit.is_percent else ""
            raise InputError(
                f"the {name} limit {limit.text!r} is outside 0 to 1 (0% to 100%); a CI of a proportion "
                f"is limited to that range, as every method tried here prints it{hint}"
            )
    if lower is not None and upper is not None and lower.exact().lo > upper.exact().lo:
        raise InputError(f"the lower limit {lower.text!r} is above the upper limit {upper.text!r}")
    experimental = REGISTRY[NAME].experimental
    metrics = {
        "sensitivity": sensitivity, "specificity": specificity, "ppv": ppv,
        "npv": npv, "accuracy": accuracy, "prevalence": prevalence,
    }
    sizes = {"n_pos": n_pos, "n_neg": n_neg, "n_total": n_total}
    cells = {"tp": tp, "fp": fp, "fn": fn, "tn": tn}
    table = check_two_by_two(
        n_pos=n_pos, n_neg=n_neg, n_total=n_total, sensitivity=sensitivity, specificity=specificity,
        ppv=ppv, npv=npv, accuracy=accuracy, prevalence=prevalence, **cells,
    )

    def not_checkable(why: str) -> SensSpecCIResult:
        return SensSpecCIResult(tier=Tier.NOT_CHECKABLE, experimental=experimental, explanation=why, metric=metric)

    if table.tier is Tier.INFEASIBLE:
        return not_checkable(
            f"The CI could not be checked: no 2x2 table fits the reported metrics. {table.explanation} "
            "The flag belongs to the two-by-two check; run it on the same inputs."
        )
    estimate = metrics[metric]
    if lower is None or upper is None or estimate is None:
        missing = [name for name, v in (("lower", lower), ("upper", upper), (metric, estimate)) if v is None]
        return not_checkable(f"A CI for {metric} needs both limits and the {metric} itself; missing: {', '.join(missing)}.")

    # The 2x2 check found a table, so the printed cells agree with the
    # sizes, and the sizes they give can stand in for missing ones.
    n_pos, n_neg, n_total = implied_sizes(n_pos, n_neg, n_total, table.given_cells)
    implied = {"n_pos": n_pos, "n_neg": n_neg, "n_total": n_total}
    own_size, other_size = ("n_pos", "n_neg") if metric == "sensitivity" else ("n_neg", "n_pos")
    own, other = implied[own_size], implied[other_size]
    searched = own is None and (other is None or n_total is None)
    if own is not None:
        candidate_ns = [own]
    elif not searched:
        assert n_total is not None and other is not None
        candidate_ns = [n_total - other]  # not negative, or the 2x2 check found no table
    else:
        assert n_total is not None  # check_two_by_two raised otherwise
        candidate_ns = list(range(1, n_total + 1))

    counts: list[str] = []
    tried: list[MethodTried] = []
    fits_by_n: list[tuple[int, Fit]] = []  # (group size, fit) of each method tried
    lowers: list[float] = []
    uppers: list[float] = []
    for n in candidate_ns:
        if n == 0:
            continue  # no participants in the group: the 2x2 check found no table
        for x in _counts(estimate.rounded_or_truncated(), n):
            share = Fraction(x, n)
            if share not in estimate.rounded_or_truncated():
                continue
            cis = {method: interval(x, n) for method, interval in _METHODS.items()}
            ci_fits = {method: _worst([_fit(lo, lower), _fit(hi, upper)]) for method, (lo, hi) in cis.items()}
            if searched and set(ci_fits.values()) == {Fit.NONE}:
                continue  # listing every split's counts would bury the evidence
            pinned = _two_by_two({**sizes, own_size: n}, {**metrics, metric: _pinned(x, n)}, cells)
            if pinned is Tier.INFEASIBLE:
                continue
            assert pinned in (Tier.FEASIBLE, Tier.UNUSUAL_ROUNDING)  # the pinned metric is always tested
            table_fit = Fit.ROUNDED if pinned is Tier.FEASIBLE else Fit.TRUNCATED
            estimate_fit = Fit.ROUNDED if share in estimate.conventional() else Fit.TRUNCATED
            count = f"{x}/{n}"
            counts.append(count)
            for method, (lo, hi) in cis.items():
                fit = _worst([table_fit, estimate_fit, ci_fits[method]])
                tried.append(MethodTried(f"{method}, {count}", f"{lo:.4f} to {hi:.4f}", fit))
                fits_by_n.append((n, fit))
                lowers.append(lo)
                uppers.append(hi)

    found = {m.fit for m in tried}
    tier = (
        Tier.FEASIBLE if Fit.ROUNDED in found
        else Tier.UNUSUAL_ROUNDING if Fit.TRUNCATED in found
        else Tier.INFEASIBLE
    )
    matched = tuple(m.method for m in tried if m.fit is not Fit.NONE)
    notes = _several_n(fits_by_n, tier, own_size)
    reported = f"{lower.text} to {upper.text}"
    stated = f"The {metric} CI {reported} was compared with {len(_METHODS)} methods on {len(counts)} fitting count(s)"
    if searched:
        stated += (
            f" (every split of n_total = {n_total} was searched; only counts whose CI some method gives are listed)"
        )
    explanation = {
        Tier.FEASIBLE: f"{stated}. Reproduced by: {', '.join(matched)}.",
        Tier.UNUSUAL_ROUNDING: (
            f"{stated}. Reproduced only if a value was truncated instead of rounded, by: {', '.join(matched)}."
        ),
        Tier.INFEASIBLE: (
            f"{stated}. No method ({', '.join(_METHODS)}) on any table that fits the reported metrics gives "
            "both limits under conventional rounding or truncation. Another method (e.g. Agresti-Coull, "
            "Jeffreys, mid-p or a bootstrap) or another confidence level would not be caught here, so check "
            "which CI the paper reports."
        ),
    }[tier]
    return SensSpecCIResult(
        tier=tier,
        inputs_tested=(
            tuple(c for c in CELLS if cells[c] is not None)
            + tuple(name for name, v in metrics.items() if v is not None) + ("lower", "upper")
        ),
        experimental=experimental,
        explanation=explanation,
        reported=reported,
        reported_interval=f"lower: {_interval_text(lower.conventional())}; upper: {_interval_text(upper.conventional())}",
        recomputed=(
            f"lower: {Range(min(lowers), max(lowers))}; upper: {Range(min(uppers), max(uppers))}" if tried else ""
        ),
        methods_tried=tuple(tried),
        matched=matched,
        notes=notes,
        metric=metric,
        counts=tuple(counts),
    )
