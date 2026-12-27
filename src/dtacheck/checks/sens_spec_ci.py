"""CI recomputation for sensitivity and specificity (catalogue A1).

Question answered: does the method the paper names, from any 2x2 table that
fits the reported metrics, give the printed 95% confidence interval for
sensitivity or specificity?

A DTA addition, not in the book. It builds on Heathers (2025) §4.4.3,
"Reconstructing contingency tables" (`dtacheck.checks.contingency`): a
sensitivity is TP / n_pos and a specificity TN / n_neg, so every table
that fits gives a count x out of n, and each method gives a CI from x and
n alone.

**Three declarations** (ADR 0016). The possible methods can never be listed
in full (bootstrap, Bayesian, clustered, ...), so an interval that fits
none of those tried is no proven impossibility. The CI is tested, and can be
flagged, only if all three are declared: the method the paper names
(`method`), that the level is 95% (`level_95`), and that the data are one
result per patient (`one_result_per_patient`; several lesions or eyes per
patient need a clustered interval, usually wider). Otherwise, or if the
named method is not computed here (`other`), the result is NOT_CHECKABLE
with a note: `fits-computed-method` (and which) or `fits-no-computed-method`.

**Methods**, with p = x / n, z = Φ⁻¹(.975) and t the same quantile of t with
n - 1 df. Where software differs, every variant is accepted under the name:

- **wald**: p ± z sqrt(p(1 - p) / n); with continuity correction, 1/2n
  wider each way (SAS, SPSS); with t for z (Stata's `proportion,
  citype(normal)`); and with n - 1 for n too (the mean of a 0/1 variable).
- **wilson**: the score interval; with continuity correction, as R's
  `prop.test` prints it (Wilson with p - 1/2n for the lower limit and p +
  1/2n for the upper); Prism's "Wilson/Brown" (Brown, Cai and DasGupta 2001),
  with a one-sided Poisson limit at x <= 2 (3 if n > 50) and at n - x the
  same; and Hmisc's, which does so at x = 1 and n - 1 only.
- **clopper-pearson**: binomial tails of 2.5%; at x = 0 and n also 5%, all
  in the one tail there is.
- **exact**: Clopper-Pearson, mid-p or Blaker, which are all called exact.
  Blaker (Minitab's default; Blaker 2000) is the p whose acceptability
  exceeds .05: the smaller of P(X <= x) and P(X >= x), plus the largest
  opposite tail that is no larger. If those p leave a gap, its ends are used.
- **jeffreys**: quantiles of Beta(x + 1/2, n - x + 1/2); with 0 at x = 0 and 1 at
  x = n; the modified form (0 at x <= 1, 1 at x >= n - 1, and
  Clopper-Pearson's other limit at x = 0 and n); and the 95% of highest
  density (R's `binom` by default, as "bayes"), one-sided at x = 0 and n.
- **mid-p**: Clopper-Pearson with half the probability of x itself.
- **likelihood-ratio**: twice the log-likelihood difference is z².
- **agresti-coull**: Wald on x + z²/2 out of n + z², or x + 2 out of n + 4.
- **logit**: Wald on ln(x / (n - x)), with z or t (Stata's `proportion`), also
  over n - 1. At x = 0 and n it is undefined: Clopper-Pearson's limits (R's
  `binom`, MedCalc), or 0.5 added to both cells (metafor).

A Wald or Agresti-Coull limit can leave [0, 1], and software prints it as it
comes (R's `binom`, epiR) or limited, so both are accepted.

R solves mid-p and the likelihood ratio with `uniroot`, whose default
tolerance is 1.2e-4, PropCIs reads mid-p off a grid of .0005 (always
inwards), and Blaker is reached in steps of 1e-5. Those errors are allowed for.

**Which tables.** The 2x2 check is asked once with the reported values.
If no table fits, the metrics themselves are infeasible and the CI is
NOT_CHECKABLE: the flag belongs to the 2x2 result, not here. Otherwise
the CI's own metric must be reported, and each count x out of n that
could give it, rounded (once or twice) or truncated, is put to the 2x2 check
again, with that metric printed to more decimals than any other count out of n
could round to. That pins the count, so the 2x2 check says whether a table with
exactly this count fits every other reported value, and no list of witness
tables is ever cut short.

**Large searches.** With only n_total, every group size is tried, and a coarse
CI can fit hundreds of counts. Once `_ENOUGH` counts fit, a further one is listed
only if it shows that another variant fits, or fits better, or that a second
group size fits as well as the best (`fits-several-n`).

The work grows with the square of n_total, so the group sizes that a printed
prevalence rules out are dropped first, and if more than `MAX_COUNTS` counts
are left (n_total of about 3,600 for a metric in whole percent, 11,000 with one
decimal) none is tried: NOT_CHECKABLE with the note `search-too-large`.

**Printed cells** (issue #44). TP, FP, FN and TN, where the paper prints
them, go to the 2x2 check with the metrics, so only tables with exactly
those cells are tried, and TP + FN or FP + TN give the group size.

**Rounding.** Each printed limit stands for its rounding interval (closed,
with the floating-point tolerance of `dtacheck.recompute`). A (count,
variant) pair fits as well as its worst part: the table, the metric and
both limits. With all three declared, FEASIBLE if one fits under conventional rounding throughout;
UNUSUAL_ROUNDING if one fits only when some value was truncated or rounded twice;
INFEASIBLE if none fits either way.

This module is pure: no I/O, no LLM.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from typing import Callable, Sequence

import numpy as np
from numpy.typing import NDArray
from scipy import special

from dtacheck.checks.contingency import CELLS, check_two_by_two, fitting_tables, implied_sizes, narrowing_values
from dtacheck.errors import InputError
from dtacheck.recompute import FITS, Fit, MethodTried, Range, RecomputationResult, meets, worst_fit
from dtacheck.registry import CI_METHODS, REGISTRY
from dtacheck.reported import ANY_ROUNDING, Interval, Reading, Reported, decimal_text, unusual_text
from dtacheck.result import Note, Tier

__all__ = ["SensSpecCIResult", "check_sens_spec_ci"]

NAME = "sens-spec-ci"
METRICS = ("sensitivity", "specificity")
_ALPHA = 0.05
_Z = float(special.ndtri(1 - _ALPHA / 2))
_ENOUGH = 50  # fitting counts listed before a search stops looking for more
MAX_COUNTS = 100_000  # counts x/n a search tries at most; about half a minute
_LISTED = 5  # methods or group sizes named in a sentence

Array = NDArray[np.float64]
Limits = Callable[[Array, Array], tuple[Array, Array]]


@dataclass(kw_only=True)
class SensSpecCIResult(RecomputationResult):
    metric: str = ""  # sensitivity or specificity
    counts: tuple[str, ...] = ()  # each count x/n from a fitting table that was tried


# --- The methods --------------------------------------------------------------
#
# Each takes arrays of counts x and group sizes n and returns both limits.
# NaN where it is undefined (t with n = 1). The binomial is symmetric in
# events and non-events, so most upper limits are 1 minus the lower limit
# of n - x (`_mirrored`).


def _mirrored(lower: Callable[[Array, Array], Array]) -> Limits:
    return lambda x, n: (lower(x, n), 1 - lower(n - x, n))


def _t(n: Array) -> Array:
    return np.asarray(special.stdtrit(np.where(n > 1, n - 1, np.nan), 1 - _ALPHA / 2))


def _wald(x: Array, n: Array) -> tuple[Array, Array]:
    p = x / n
    half = _Z * np.sqrt(p * (1 - p) / n)
    return p - half, p + half


def _wald_cc(x: Array, n: Array) -> tuple[Array, Array]:
    lower, upper = _wald(x, n)
    return lower - 0.5 / n, upper + 0.5 / n


def _wald_t(x: Array, n: Array) -> tuple[Array, Array]:
    p = x / n
    half = _t(n) * np.sqrt(p * (1 - p) / n)
    return p - half, p + half


def _wald_t_n1(x: Array, n: Array) -> tuple[Array, Array]:
    p = x / n
    half = _t(n) * np.sqrt(p * (1 - p) / (n - 1))
    return p - half, p + half


def _wilson_lower(p: Array, n: Array) -> Array:
    z2 = _Z * _Z
    half = _Z * np.sqrt(p * (1 - p) / n + z2 / (4 * n * n))
    return np.maximum(0.0, (p + z2 / (2 * n) - half) / (1 + z2 / n))


def _wilson(x: Array, n: Array) -> Array:
    return _wilson_lower(x / n, n)


def _wilson_cc(x: Array, n: Array) -> Array:
    return np.where(x < 1, 0.0, _wilson_lower(np.maximum(0.0, x / n - 0.5 / n), n))


def _wilson_brown(x: Array, n: Array) -> Array:
    near = (x >= 1) & (x <= np.where(n > 50, 3, 2))
    return np.where(near, special.gammaincinv(np.maximum(x, 1), _ALPHA) / n, _wilson(x, n))


def _wilson_hmisc(x: Array, n: Array) -> Array:
    return np.where(x == 1, -np.log(1 - _ALPHA) / n, _wilson(x, n))


def _at_least(k: Array, n: Array, p: Array) -> Array:
    """P(X >= k) of a binomial, for any whole k."""
    inside = special.betainc(np.clip(k, 1, n), n - np.clip(k, 1, n) + 1, p)
    return np.where(k <= 0, 1.0, np.where(k > n, 0.0, inside))


def _tail_lower(x: Array, n: Array, tail: float) -> Array:
    """The p with P(X >= x) = tail; 0 at x = 0."""
    return np.where(x == 0, 0.0, special.betaincinv(np.maximum(x, 1), n - np.maximum(x, 1) + 1, tail))


def _clopper_pearson(x: Array, n: Array) -> Array:
    return _tail_lower(x, n, _ALPHA / 2)


def _clopper_pearson_one_sided(x: Array, n: Array) -> Array:
    return np.where(x == n, _tail_lower(x, n, _ALPHA), _clopper_pearson(x, n))


def _first(reached: Callable[[Array], NDArray[np.bool_]], lo: Array, hi: Array, halvings: int = 40) -> Array:
    """The least p in [lo, hi] at which `reached`, which then stays true; by
    halving, to about 1e-12 of hi - lo (4e-9 with 28)."""
    for _ in range(halvings):
        mid = (lo + hi) / 2
        there = reached(mid)
        lo, hi = np.where(there, lo, mid), np.where(there, mid, hi)
    return hi


def _tails(x: Array, n: Array) -> tuple[Array, Array]:
    """Mid-p and Blaker limits lie between the p with P(X >= x) = α/2 and with α:
    for mid-p, P(X > x) + P(X = x)/2 is at most P(X >= x) and at least half of
    it; an acceptability is at least the smaller tail and at most twice it."""
    return _tail_lower(x, n, _ALPHA / 2), _tail_lower(x, n, _ALPHA)


def _mid_p(x: Array, n: Array) -> Array:
    def reached(p: Array) -> NDArray[np.bool_]:
        return (_at_least(x, n, p) + _at_least(x + 1, n, p)) / 2 >= _ALPHA / 2

    return _first(reached, *_tails(x, n))


def _blaker(x: Array, n: Array) -> Array:
    lo, hi = _tails(x, n)
    # Lower tails P(X <= y) no larger than P(X >= x), at lo: the largest such y.
    y = np.asarray(special.bdtrik(_ALPHA / 2, n, np.where(x == 0, 0.5, lo)))
    y = np.where(np.isfinite(y), np.floor(y), -1.0)
    y = np.where(_at_least(n - y, n, 1 - lo) > _ALPHA / 2, y - 1, y)  # bdtrik is inexact near a whole number
    y = np.where(_at_least(n - y - 1, n, 1 - lo) <= _ALPHA / 2, y + 1, y)

    # Above lo, the acceptability is P(X >= x) + P(X <= y) until P(X <= y + 1) is
    # no larger than P(X >= x) either; from there it is twice a tail above α/2,
    # so above α. Until there it falls and then rises, from at most α, so it
    # crosses α once at most.
    def reached(p: Array) -> NDArray[np.bool_]:
        tail = _at_least(x, n, p)
        return (tail + _at_least(n - y, n, 1 - p) > _ALPHA) | (_at_least(n - y - 1, n, 1 - p) <= tail)

    return np.where(x == 0, 0.0, _first(reached, lo, hi))


def _beta_quantile(x: Array, n: Array, tail: float) -> Array:
    """Of Jeffreys' posterior, Beta(x + 1/2, n - x + 1/2)."""
    return np.asarray(special.betaincinv(x + 0.5, n - x + 0.5, tail))


def _jeffreys(x: Array, n: Array) -> Array:
    return _beta_quantile(x, n, _ALPHA / 2)


def _jeffreys_ends(x: Array, n: Array) -> Array:
    return np.where(x == 0, 0.0, _jeffreys(x, n))


def _jeffreys_modified(x: Array, n: Array) -> Array:
    return np.where(x == n, _clopper_pearson(x, n), np.where(x <= 1, 0.0, _jeffreys(x, n)))


def _log_density(x: Array, n: Array, p: Array | float) -> Array:
    """Of Jeffreys' posterior, less its constant. For 0 < x < n it rises up to the
    mode, (x - 1/2) / (n - 1), and then falls."""
    return np.asarray(special.xlogy(x - 0.5, p) + special.xlog1py(n - x - 0.5, -p))


def _jeffreys_highest_density(x: Array, n: Array) -> tuple[Array, Array]:
    a, b = x + 0.5, n - x + 0.5

    def upper(lower: Array) -> Array:
        """The upper limit with 95% between the two."""
        return np.asarray(special.betaincinv(a, b, np.minimum(1.0, special.betainc(a, b, lower) + 1 - _ALPHA)))

    # As the lower limit rises, so does the upper one. The density rises at the
    # lower and falls at the upper until they are equal. At x = 0 it only falls, so
    # the α is all above; at x = n it only rises, so all of it is below.
    most = _beta_quantile(x, n, _ALPHA)
    lower = _first(lambda p: _log_density(x, n, p) >= _log_density(x, n, upper(p)), np.zeros_like(most), most, halvings=28)
    lower = np.where(x == 0, 0.0, np.where(x == n, most, lower))
    return lower, np.where(x == n, 1.0, upper(lower))


def _likelihood_ratio(x: Array, n: Array) -> Array:
    p = x / n

    def reached(p0: Array) -> NDArray[np.bool_]:
        ratio = special.xlogy(x, p / p0) + special.xlogy(n - x, (1 - p) / (1 - p0))
        return np.asarray(2 * ratio <= _Z * _Z)

    return np.where(x == 0, 0.0, _first(reached, np.zeros_like(p), p))


def _agresti_coull(x: Array, n: Array) -> tuple[Array, Array]:
    return _wald(x + _Z * _Z / 2, n + _Z * _Z)


def _plus_four(x: Array, n: Array) -> tuple[Array, Array]:
    return _wald(x + 2, n + 4)


def _logit_lower(x: Array, n: Array, half: Array) -> Array:
    """`half` standard errors sqrt(1/x + 1/(n - x)) below ln(x / (n - x));
    Clopper-Pearson at x = 0 and n, where that is undefined."""
    inside = (x > 0) & (x < n)
    a = np.where(inside, x, 1.0)
    b = np.where(inside, n - x, 1.0)
    return np.where(inside, special.expit(np.log(a / b) - half * np.sqrt(1 / a + 1 / b)), _clopper_pearson(x, n))


def _logit(x: Array, n: Array) -> Array:
    return _logit_lower(x, n, np.full_like(n, _Z))


def _logit_t(x: Array, n: Array) -> Array:
    return _logit_lower(x, n, _t(n))


def _logit_t_n1(x: Array, n: Array) -> Array:
    return _logit_lower(x, n, _t(n) * np.sqrt(n / (n - 1)))


def _logit_adjusted(x: Array, n: Array) -> Array:
    ends = (x == 0) | (x == n)
    return np.where(ends, _logit(x + 0.5, n + 1), _logit(x, n))


_Span = tuple[float, float]


def _span(reported: Reported, slack: float) -> _Span:
    """Where a limit could fit the printed one: for a quick first pass, wider
    than any reading of it (by the width of the widest)."""
    claimed = reported.unusual()
    width = float(claimed.hi - claimed.lo) + slack
    return float(claimed.lo) - width, float(claimed.hi) + width


def _within(limits: Array, span: _Span) -> NDArray[np.bool_]:
    return (limits >= span[0]) & (limits <= span[1])


# Counts for which a variant's limits could lie in the spans of the lower and upper one.
_Near = Callable[[Array, Array, _Span, _Span], NDArray[np.bool_]]


def _tails_near(x: Array, n: Array, lower: _Span, upper: _Span) -> NDArray[np.bool_]:
    """For limits between those of `_tails`."""
    lo, hi = _tails(x, n)
    lo_mirrored, hi_mirrored = _tails(n - x, n)
    return (hi >= lower[0]) & (lo <= lower[1]) & (1 - lo_mirrored >= upper[0]) & (1 - hi_mirrored <= upper[1])


def _highest_density_near(x: Array, n: Array, lower: _Span, upper: _Span) -> NDArray[np.bool_]:
    """For `_jeffreys_highest_density`: some limits in the spans have 95%
    between them, and some have equal densities."""
    (l0, l1), (u0, u1) = (np.clip(span, 0.0, 1.0) for span in (lower, upper))

    def between(p: float, q: float) -> Array:
        return np.asarray(special.betainc(x + 0.5, n - x + 0.5, q) - special.betainc(x + 0.5, n - x + 0.5, p))

    mode = (x - 0.5) / np.maximum(n - 1, 1)
    lower_density = _log_density(x, n, l0), np.where(l1 < mode, _log_density(x, n, l1), np.inf)
    upper_density = _log_density(x, n, u1), np.where(u0 > mode, _log_density(x, n, u0), np.inf)
    equal = (lower_density[0] <= upper_density[1]) & (upper_density[0] <= lower_density[1])
    ends = (x == 0) | (x == n)
    return (between(l0, u1) >= 1 - _ALPHA) & (between(l1, u0) <= 1 - _ALPHA) & (equal | ends)


@dataclass(frozen=True)
class _Variant:
    """One way of computing an interval. `outwards` and `inwards` are how
    far from the exact limit software may leave a limit it searches for.
    `near` is a quick test of whether the limits could fit the printed ones,
    for limits that are slow to find."""

    name: str
    limits: Limits
    outwards: float = 0.0
    inwards: float = 0.0
    near: _Near | None = None


_NOT_LIMITED = ", not limited to 0 to 1"


def _raw_and_limited(name: str, raw: Limits) -> tuple[_Variant, _Variant]:
    def limited(x: Array, n: Array) -> tuple[Array, Array]:
        lower, upper = raw(x, n)
        return np.maximum(0.0, lower), np.minimum(1.0, upper)

    return _Variant(name, limited), _Variant(name + _NOT_LIMITED, raw)


_UNIROOT = 1.3e-4  # R's uniroot, default tolerance .Machine$double.eps^0.25 = 1.22e-4

# Every method computed, by the name shown.
_COMPUTED: dict[str, tuple[_Variant, ...]] = {
    "Wald": (
        *_raw_and_limited("Wald", _wald),
        *_raw_and_limited("Wald with continuity correction", _wald_cc),
        *_raw_and_limited("Wald with t(n - 1)", _wald_t),
        *_raw_and_limited("Wald with t(n - 1), SE over n - 1", _wald_t_n1),
    ),
    "Wilson": (
        _Variant("Wilson", _mirrored(_wilson)),
        _Variant("Wilson with continuity correction", _mirrored(_wilson_cc)),
        _Variant("Wilson, modified near the ends (Wilson/Brown)", _mirrored(_wilson_brown)),
        _Variant("Wilson, modified at x = 1 and n - 1 (Hmisc)", _mirrored(_wilson_hmisc)),
    ),
    "Clopper-Pearson": (
        _Variant("Clopper-Pearson", _mirrored(_clopper_pearson)),
        _Variant("Clopper-Pearson, one-sided at x = 0 or n", _mirrored(_clopper_pearson_one_sided)),
    ),
    "Mid-p": (_Variant("Mid-p", _mirrored(_mid_p), outwards=_UNIROOT, inwards=5e-4, near=_tails_near),),
    "Blaker": (_Variant("Blaker", _mirrored(_blaker), outwards=1e-5, near=_tails_near),),
    "Jeffreys": (
        _Variant("Jeffreys", _mirrored(_jeffreys)),
        _Variant("Jeffreys, 0 at x = 0 and 1 at x = n", _mirrored(_jeffreys_ends)),
        _Variant("Jeffreys, modified near the ends", _mirrored(_jeffreys_modified)),
        _Variant("Jeffreys, highest density", _jeffreys_highest_density, near=_highest_density_near),
    ),
    "likelihood ratio": (
        _Variant("Likelihood ratio", _mirrored(_likelihood_ratio), outwards=_UNIROOT, inwards=_UNIROOT),
    ),
    "Agresti-Coull": (
        *_raw_and_limited("Agresti-Coull", _agresti_coull),
        *_raw_and_limited("Agresti-Coull, plus four", _plus_four),
    ),
    "logit": (
        _Variant("Logit", _mirrored(_logit)),
        _Variant("Logit with t(n - 1)", _mirrored(_logit_t)),
        _Variant("Logit with t(n - 1), SE over n - 1", _mirrored(_logit_t_n1)),
        _Variant("Logit, 0.5 added at x = 0 or n", _mirrored(_logit_adjusted)),
    ),
}

# What each `method` a paper can name (`registry.CI_METHODS`) stands for.
_NAMED: dict[str, tuple[str, ...]] = {
    "wald": ("Wald",),
    "wilson": ("Wilson",),
    "clopper-pearson": ("Clopper-Pearson",),
    "exact": ("Clopper-Pearson", "Mid-p", "Blaker"),
    "jeffreys": ("Jeffreys",),
    "mid-p": ("Mid-p",),
    "likelihood-ratio": ("likelihood ratio",),
    "agresti-coull": ("Agresti-Coull",),
    "logit": ("logit",),
}
OTHER = "other"  # a method the paper names that is not computed here

# The farthest outside [0, 1] any of them reaches: Wald with t, 1/2.
_REACH = _wald_t_n1(np.array([1.0]), np.array([2.0]))
_LOWEST, _HIGHEST = float(_REACH[0][0]), float(_REACH[1][0])


def _fit(limit: Range, reported: Reported) -> Fit:
    if meets(limit, reported.conventional()):
        return Fit.ROUNDED
    if meets(limit, reported.unusual()):
        return Fit.UNUSUAL
    return Fit.NONE


_TIERS = {Fit.NONE: Tier.INFEASIBLE, Fit.UNUSUAL: Tier.UNUSUAL_ROUNDING, Fit.ROUNDED: Tier.FEASIBLE}


@dataclass(frozen=True)
class _Interval:
    """One variant's interval for one count, and how both its limits fit
    the printed ones."""

    variant: str
    lower: float
    upper: float
    fit: Fit


def _limits(
    variants: list[tuple[str, _Variant]], counts: list[tuple[int, int]], lower: Reported, upper: Reported,
    fitting_only: bool,
) -> tuple[Array, Array]:
    """Both limits of every (method, variant) (rows) for every count (x, n)
    (columns). NaN where undefined, where an earlier variant of the method
    gives the same, and, with `fitting_only`, where they are too far from the
    printed ones to fit."""
    xs = np.array([x for x, _ in counts], dtype=float)
    ns = np.array([n for _, n in counts], dtype=float)
    lows, highs = np.full((2, len(variants), len(counts)), np.nan)
    for i, (method, v) in enumerate(variants):
        slack = max(v.outwards, v.inwards)
        cols = np.arange(len(counts))
        if fitting_only and v.near:
            cols = np.flatnonzero(v.near(xs, ns, _span(lower, slack), _span(upper, slack)))
        with np.errstate(divide="ignore", invalid="ignore"):
            lo, hi = v.limits(xs[cols], ns[cols])
        keep = np.isfinite(lo) & np.isfinite(hi)
        if fitting_only:
            keep &= _within(lo, _span(lower, slack)) & _within(hi, _span(upper, slack))
        for j in range(i):
            if variants[j][0] == method:
                keep &= (lo != lows[j, cols]) | (hi != highs[j, cols])
        lows[i, cols[keep]], highs[i, cols[keep]] = lo[keep], hi[keep]
    return lows, highs


def _ranges(v: _Variant, lo: float, hi: float) -> tuple[Range, Range]:
    """Both limits with the variant's search error. A limit of 0 or 1 is set,
    not searched for, so it has none."""
    return (
        Range(lo, lo) if lo in (0, 1) else Range(lo - v.outwards, lo + v.inwards),
        Range(hi, hi) if hi in (0, 1) else Range(hi - v.inwards, hi + v.outwards),
    )


def _interval(v: _Variant, lo: float, hi: float, lower: Reported, upper: Reported) -> _Interval:
    low, high = _ranges(v, lo, hi)
    return _Interval(v.name, lo, hi, worst_fit((_fit(low, lower), _fit(high, upper))))


def _pinned(x: int, n: int) -> Reported:
    """x / n printed to so many decimals that no other count out of n
    rounds (once or twice) or truncates to it (one unit is below 1 / (10 n))."""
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
        ppv_npv_from_sample=True,  # any other was left out before
    ).tier


FITS_SEVERAL_N = "fits-several-n"
FITS_COMPUTED = "fits-computed-method"
SEARCH_TOO_LARGE = "search-too-large"
FITS_NO_COMPUTED = Note(
    "fits-no-computed-method",
    f"No method computed here ({', '.join(_COMPUTED)}), at 95% and with one result per patient, gives the "
    "CI. That is no error by itself: look up which method, level and unit of analysis the paper used.",
)


def _some(items: list[str], separator: str = ", ") -> str:
    """The items in a sentence, only the first few when there are many."""
    more = len(items) - _LISTED
    return separator.join(items) if more <= 1 else f"{separator.join(items[:_LISTED])} and {more} more"


def _several_n(sizes: set[int], own_size: str, stopped: bool) -> tuple[Note, ...]:
    """A note when the CI fits, as well as it fits at all, counts out of
    more than one group size: a fit then says little about the paper."""
    ns = sorted(sizes)
    if len(ns) < 2:
        return ()
    shown = _some([str(n) for n in ns]) if len(ns) > 2 * _LISTED else ", ".join(map(str, ns))
    return (Note(
        FITS_SEVERAL_N,
        f"The CI fits with {own_size} = {shown}{' (there may be more)' if stopped else ''}, so it says "
        f"little about this table; enter {own_size} if the paper gives it.",
    ),)


def _undeclared(method: str | None, level_95: bool, one_result_per_patient: bool) -> list[str]:
    """What keeps an interval from being tested: each missing declaration."""
    missing = []
    if method is None:
        missing.append("the method the paper names (method)")
    elif method == OTHER:
        missing.append("a method this check computes (the paper names one that it does not compute)")
    if not level_95:
        missing.append("that the level is 95% (level_95)")
    if not one_result_per_patient:
        missing.append("that there is one result per patient (one_result_per_patient)")
    return missing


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
    ppv_npv_from_sample: bool = False,
    method: str | None = None,
    level_95: bool = False,
    one_result_per_patient: bool = False,
) -> SensSpecCIResult:
    """Does the CI method the paper names, from any 2x2 table that fits the
    reported metrics, give the printed 95% CI from `lower` to `upper` for
    `metric` ("sensitivity" or "specificity")?

    `method` is the method the paper names (a key of `_NAMED`, or "other"
    for one not computed here), `level_95` declares that the CI is a 95% CI,
    and `one_result_per_patient` that each participant gives one result.
    Without all three the result is NOT_CHECKABLE, with a note on which
    computed methods fit, if any (ADR 0016).

    The 2x2 inputs are those of `check_two_by_two`, and the metric whose
    CI this is must be among them; printed cells (tp, fp, fn, tn) narrow
    the tables as they do there. PPV and NPV narrow them only if declared to
    be from this sample (`ppv_npv_from_sample`), and an accuracy only if it
    cannot be the balanced one (ADR 0018). Every printed value is read as the
    interval it could have been rounded from. INFEASIBLE only if no table
    and no variant of the named method fit under any accepted rounding;
    UNUSUAL_ROUNDING if one fits only when a value was truncated or rounded twice;
    NOT_CHECKABLE also if a limit or the metric is missing, or if no table
    fits the metrics at all (then the 2x2 check has the flag). Limits that
    no interval of a proportion can have are an input error: a lower limit
    above the upper one or above 1, an upper limit below 0, or one farther
    from 0 to 1 than any method here reaches.

    A DTA addition building on Heathers (2025) §4.4.3, Reconstructing
    contingency tables.
    """
    if metric not in METRICS:
        raise InputError(f"metric must be sensitivity or specificity (got {metric!r})")
    if method is not None and method not in CI_METHODS:
        raise InputError(f"method must be one of {', '.join(CI_METHODS)} (got {method!r})")
    own = sensitivity if metric == "sensitivity" else specificity
    for name, limit in (("lower", lower), ("upper", upper)):
        if limit is None:
            continue
        lowest, highest = (_LOWEST, 1.0) if name == "lower" else (0.0, _HIGHEST)
        claimed = limit.conventional()
        outside = not 0 <= limit.exact().lo <= 1
        mixed = outside and not limit.is_percent and own is not None and own.is_percent
        if mixed or not meets(Range(lowest, highest), claimed):
            hint = "" if limit.is_percent else "; for a percentage, write it with %"
            raise InputError(
                f"the {name} limit {limit.text!r} is not one that a CI of a proportion can have: it is "
                f"outside {lowest:.3g} to {highest:.3g}{' or on another scale than the metric' if mixed else ''}{hint}"
            )
    if lower is not None and upper is not None and lower.exact().lo > upper.exact().lo:
        raise InputError(f"the lower limit {lower.text!r} is above the upper limit {upper.text!r}")
    experimental = REGISTRY[NAME].experimental
    metrics = {
        "sensitivity": sensitivity, "specificity": specificity, "ppv": ppv,
        "npv": npv, "accuracy": accuracy, "prevalence": prevalence,
    }
    cells = {"tp": tp, "fp": fp, "fn": fn, "tn": tn}
    printed_cells = {c: v for c, v in cells.items() if v is not None}
    known_pos, known_neg, _ = implied_sizes(n_pos, n_neg, n_total, printed_cells)
    narrowing = narrowing_values(
        {name: v for name, v in metrics.items() if v is not None}, printed_cells, known_pos, known_neg,
        ppv_npv_from_sample,
    )
    metrics = {name: narrowing.get(name) for name in metrics}
    from_sample = "ppv" in narrowing or "npv" in narrowing
    sizes = {"n_pos": n_pos, "n_neg": n_neg, "n_total": n_total}
    table = check_two_by_two(
        n_pos=n_pos, n_neg=n_neg, n_total=n_total, sensitivity=sensitivity, specificity=specificity,
        ppv=metrics["ppv"], npv=metrics["npv"], accuracy=metrics["accuracy"], prevalence=prevalence, tp=tp, fp=fp, fn=fn, tn=tn,
        ppv_npv_from_sample=True,  # any other was left out above
    )

    def not_checkable(why: str, notes: tuple[Note, ...] = ()) -> SensSpecCIResult:
        return SensSpecCIResult(
            tier=Tier.NOT_CHECKABLE, experimental=experimental, explanation=why, metric=metric, notes=notes,
        )

    if table.tier is Tier.INFEASIBLE:
        return not_checkable(
            f"The CI could not be checked: no 2x2 table fits the reported metrics. {table.explanation} "
            "The flag belongs to the two-by-two check; run it on the same inputs."
        )
    estimate = metrics[metric]
    if lower is None or upper is None or estimate is None:
        absent = [name for name, v in (("lower", lower), ("upper", upper), (metric, estimate)) if v is None]
        return not_checkable(f"A CI for {metric} needs both limits and the {metric} itself; missing: {', '.join(absent)}.")

    # The 2x2 check found a table, so the printed cells agree with the
    # sizes, and the sizes they give can stand in for missing ones.
    n_pos, n_neg, n_total = implied_sizes(n_pos, n_neg, n_total, table.given_cells)
    implied = {"n_pos": n_pos, "n_neg": n_neg, "n_total": n_total}
    own_size, other_size = ("n_pos", "n_neg") if metric == "sensitivity" else ("n_neg", "n_pos")
    own_n, other = implied[own_size], implied[other_size]
    searched = own_n is None and (other is None or n_total is None)
    candidate_ns: Sequence[int]
    if own_n is not None:
        candidate_ns = [own_n]
    elif not searched:
        assert n_total is not None and other is not None
        candidate_ns = [n_total - other]  # not negative, or the 2x2 check found no table
    else:
        assert n_total is not None  # check_two_by_two raised otherwise
        candidate_ns = range(1, n_total + 1)
        if prevalence is not None:  # n is n_pos, or n_neg
            share = prevalence.unusual()
            in_group = _counts(share, n_total)
            if own_size == "n_neg":
                in_group = range(n_total - in_group.stop + 1, n_total - in_group.start + 1)
            candidate_ns = range(max(1, in_group.start), in_group.stop)

    missing = _undeclared(method, level_95, one_result_per_patient)
    methods = tuple(_COMPUTED) if missing or method is None else _NAMED[method]
    # The counts whose share gives the metric under any accepted rounding (none with
    # n = 0: no participants in the group, and the 2x2 check found no table).
    printed = estimate.unusual()
    if searched:
        n_counts = 0
        for n in candidate_ns:
            n_counts += len(_counts(printed, n))
            if n_counts > MAX_COUNTS:
                return not_checkable(
                    f"The CI was not tested: with only n_total = {n_total}, more than {MAX_COUNTS:,} counts could "
                    f"give the {metric}, too many to try.",
                    (Note(
                        SEARCH_TOO_LARGE,
                        f"Too many group sizes are possible to try them all; enter {own_size} if the paper gives it.",
                    ),),
                )
    candidates = [(x, n) for n in candidate_ns if n for x in _counts(printed, n) if Fraction(x, n) in printed]
    # A search lists only the counts whose CI some method gives (every split's
    # would bury the evidence), and an undeclared CI only the methods that do.
    fitting_only = searched or bool(missing)
    variants = [(m, v) for m in methods for v in _COMPUTED[m]]
    lows, highs = _limits(variants, candidates, lower, upper, fitting_only)
    constrained = bool(table.given_cells) or any(v is not None for name, v in metrics.items() if name != metric)
    n_fits: dict[int, bool] = {}  # group size searched -> whether a table with it fits the metrics

    def possible(n: int) -> bool:
        """Whether a table with this group size fits every reported value."""
        if not (constrained and searched):
            return True
        if n not in n_fits:
            n_fits[n] = _two_by_two({**sizes, own_size: n}, metrics, cells) is not Tier.INFEASIBLE
        return n_fits[n]

    def table_fit(x: int, n: int) -> Fit:
        """How a table with exactly x out of n fits the other reported values."""
        if not constrained:
            return Fit.ROUNDED  # nothing else to fit
        pinned = _two_by_two({**sizes, own_size: n}, {**metrics, metric: _pinned(x, n)}, cells)
        return next(fit for fit, tier in _TIERS.items() if tier is pinned)  # the pinned metric is always tested

    def table_fits(x: int, n: int, reading: Reading) -> bool:
        """`table_fit` for one reading of the other values."""
        assert other is not None or n_total is not None
        rest = other if other is not None else (n_total or 0) - n
        others = {name: v for name, v in metrics.items() if v is not None and name != metric}
        pos, neg, own_cells = (n, rest, ("tp", "fn")) if metric == "sensitivity" else (rest, n, ("tn", "fp"))
        pinned = {**table.given_cells, **dict(zip(own_cells, (x, n - x)))}
        return any(True for _ in fitting_tables(pos, neg, others, reading, pinned))

    unusual_fits: list[tuple[int, int]] = []  # (row, column) of each fit that needs unusual rounding

    def fits_read(reading: Reading) -> bool:
        """Whether one of those fits with every value read by `reading`."""
        for row, column in unusual_fits:
            x, n = candidates[column]
            low, high = _ranges(variants[row][1], float(lows[row, column]), float(highs[row, column]))
            if (Fraction(x, n) in reading(estimate) and meets(low, reading(lower)) and meets(high, reading(upper))
                    and table_fits(x, n, reading)):
                return True
        return False

    counts: list[str] = []
    tried: list[MethodTried] = []
    sizes_by_fit: dict[Fit, set[int]] = {fit: set() for fit in FITS}  # group sizes of the intervals tried
    reached = np.zeros(len(variants), dtype=int)  # each variant's best fit so far, as an index of FITS
    n_fitting = 0  # counts for which some variant fits
    stopped = False
    lowers: list[float] = []
    uppers: list[float] = []
    for column, (x, n) in enumerate(candidates):
        rows = np.flatnonzero(~np.isnan(lows[:, column]))
        if not rows.size or not possible(n):
            continue
        estimate_fit = Fit.ROUNDED if Fraction(x, n) in estimate.conventional() else Fit.UNUSUAL

        def fits_of(rows: NDArray[np.intp]) -> list[tuple[int, _Interval]]:
            found = [
                (int(r), _interval(variants[r][1], float(lows[r, column]), float(highs[r, column]), lower, upper))
                for r in rows
            ]
            return [(r, i) for r, i in found if i.fit is not Fit.NONE or not fitting_only]

        def adds(fits: list[tuple[int, Fit]]) -> bool:
            """Whether these fits (by row) are worth listing after `_ENOUGH`."""
            best = max(reached)
            sizes = sizes_by_fit[FITS[best]]
            second = len(sizes) == 1 and n not in sizes
            return any(FITS.index(fit) > reached[r] or (second and FITS.index(fit) == best) for r, fit in fits)

        here = fits_of(rows)
        if not here:
            continue
        # The table is slow to fit, so first as if it fits rounded.
        if n_fitting >= _ENOUGH and not adds([(r, worst_fit((estimate_fit, i.fit))) for r, i in here]):
            stopped = True
            continue
        whole_table = table_fit(x, n)
        if whole_table is Fit.NONE:
            continue
        fits = [worst_fit((whole_table, estimate_fit, i.fit)) for _, i in here]
        if n_fitting >= _ENOUGH and not adds([(r, fit) for (r, _), fit in zip(here, fits)]):
            stopped = True
            continue
        count = f"{x}/{n}"
        counts.append(count)
        n_fitting += any(fit is not Fit.NONE for fit in fits)
        for (row, i), fit in zip(here, fits):
            tried.append(MethodTried(f"{i.variant}, {count}", f"{i.lower:.4f} to {i.upper:.4f}", fit))
            sizes_by_fit[fit].add(n)
            if fit is Fit.UNUSUAL:
                unusual_fits.append((row, column))
            reached[row] = max(reached[row], FITS.index(fit))
            lowers.append(i.lower)
            uppers.append(i.upper)

    best_fit = FITS[max(reached)]
    how = unusual_text(fits_read) if best_fit is Fit.UNUSUAL else ""
    fitted = list(dict.fromkeys(m for (m, _), r in zip(variants, reached) if r == max(reached)))
    matched = tuple(m.method for m in tried if m.fit is not Fit.NONE)
    notes = _several_n(sizes_by_fit[best_fit], own_size, stopped) if best_fit is not Fit.NONE else ()
    reported = f"{lower.text} to {upper.text}"
    if searched:
        scope = f" (every split of n_total = {n_total} was searched; only counts whose CI some method gives are listed)"
    else:
        scope = ""
    if stopped:
        scope += f"; after {_ENOUGH} that fit, the rest were not listed"
    if missing:
        tier = Tier.NOT_CHECKABLE
        explanation = (
            f"The {metric} CI {reported} was not tested. That needs three declarations, because a correct CI by "
            f"another method, at another level or for clustered data would be flagged. Missing: {'; '.join(missing)}."
        )
        if best_fit is Fit.NONE:
            notes += (FITS_NO_COMPUTED,)
        else:
            only_if = f", only if a value was {how}" if how else ""
            notes = (Note(
                FITS_COMPUTED,
                f"The CI is what these give at 95% with one result per patient{only_if}: {', '.join(fitted)}. "
                "That is no pass: look up which method the paper names.",
            ), *notes)
    else:
        tier = _TIERS[best_fit]
        named = " or ".join(methods) if len(methods) < 3 else f"{', '.join(methods[:-1])} or {methods[-1]}"
        stated = f"The {metric} CI {reported} was compared with {named} on {len(counts)} fitting count(s){scope}"
        listed = _some(list(matched), "; ")  # names of variants contain commas
        tried_names = "; ".join(v.name for _, v in variants if not v.name.endswith(_NOT_LIMITED))
        explanation = {
            Tier.FEASIBLE: f"{stated}. Reproduced by: {listed}.",
            Tier.UNUSUAL_ROUNDING: (
                f"{stated}. Reproduced only if a value was {how}, by: {listed}."
            ),
            Tier.INFEASIBLE: (
                f"{stated}. No variant of it ({tried_names}) on any "
                f"table that fits the reported metrics gives both limits under {ANY_ROUNDING}. "
                f"This rests on three declarations: that the paper names this method ({method}), that the level is "
                "95%, and that there is one result per patient. Check all three in the paper."
                + (" It also rests on the declaration that PPV and NPV are from the study's own sample."
                   if from_sample else "")
            ),
        }[tier]
    return SensSpecCIResult(
        tier=tier,
        inputs_tested=() if missing else (
            tuple(c for c in CELLS if cells[c] is not None)
            + tuple(name for name, v in metrics.items() if v is not None)
            + ("lower", "upper", "method", "level_95", "one_result_per_patient")
            + (("ppv_npv_from_sample",) if from_sample else ())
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
