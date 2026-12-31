"""SD or SE: is the spread possible under its label? (catalogue check #10)

Question answered: a mean is printed with a spread labelled SD or SE. Read
as labelled, can n values within the data's bounds have that spread?

Implements Heathers (2025) §4.1.4, "Confusing SD and SE". The book's method
is to convert an SE to the SD it implies (SD = SE × √n) and judge whether
that SD is plausible. Given the bounds the data lie in, the judgement is
exact: n values in [L, U] with mean m cannot have a sample SD above a
known largest one, and, when the min and max are observed (both present
in the sample), not below a known smallest one (`_sd_bounds`).

Where the bounds come from is an input, shown in the output:
- `observed`: a reported min and max, read as rounding intervals;
- `stated`: a range the paper states (a scale's 0 to 72, an eligibility
  limit), read exactly;
- `declared`: a range the user declares no real sample can leave (age in
  [0, 120]): the user's judgement, made explicit, read exactly.

Each bound is taken at its widest over the rounding intervals of the mean,
spread and bounds. The SD too large is tested whatever the kind of bounds;
the SD too small only with observed bounds (with stated or declared bounds
nothing forces a value to an end, so no spread is too small: ADR 0012).

The tier is that of the spread as labelled. The other label is tested too
and reported, because "impossible as an SE, possible as an SD" points to
the likely innocent cause, a mislabel, which the book calls "usually an
honest mistake".

This module is pure: no I/O, no LLM, exact rational arithmetic throughout.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from dtacheck.checks._sd_bounds import largest_variance, smallest_variance_with_extremes, sqrt_text
from dtacheck.display import shown_decimals
from dtacheck.errors import InputError, whole_number
from dtacheck.registry import REGISTRY
from dtacheck.reported import ANY_ROUNDING, Interval, Reading, Reported, unusual_text
from dtacheck.result import CheckResult, Note, Tier

__all__ = ["SdOrSeResult", "check_sd_or_se", "LABELS", "BOUND_KINDS"]

NAME = "sd-or-se"
LABELS = ("sd", "se")
BOUND_KINDS = ("observed", "stated", "declared")


@dataclass(kw_only=True)
class SdOrSeResult(CheckResult):
    labelled: str = ""  # "SD" or "SE", as the paper labels the spread
    reported_spread: str = ""
    # The SD the spread implies, read as labelled, rounded outwards.
    implied_sd: str = ""
    # The largest SD n values within the bounds can have (rounded up), and,
    # with observed bounds, the smallest (rounded down).
    largest_sd: str = ""
    smallest_sd: str = ""
    limits: str = ""  # the bounds, "L to U"
    bounds: str = ""  # their kind: observed, stated or declared
    other_label: str = ""
    other_implied_sd: str = ""
    other_label_fits: str = ""  # "yes", "no" or "only if a value was ..." (truncated, rounded twice)


def _variances(spread: Reported, label: str, n: int, reading: Reading) -> Interval:
    """The variances the spread implies, read as the label."""
    factor = n if label == "se" else 1
    i = reading(spread)
    lo = max(i.lo, Fraction(0))
    return Interval(lo * lo * factor, i.hi * i.hi * factor)


@dataclass(frozen=True)
class _Limits:
    """The largest (and, with observed bounds, smallest) variance."""

    largest: Fraction
    smallest: Fraction | None
    possible: bool = True  # some sample has the mean with both observed extremes present


def _fails(v: Interval, lim: _Limits) -> str:
    """Which way variances miss the limits ("" if some variance fits)."""
    if not lim.possible:
        return "extremes"
    if v.lo > lim.largest:
        return "large"
    if lim.smallest is not None and v.hi < lim.smallest:
        return "small"
    return ""


def check_sd_or_se(
    *,
    mean: Reported,
    spread: Reported,
    labelled: str,
    n: int,
    lower_bound: Reported | None = None,
    upper_bound: Reported | None = None,
    bounds: str | None = None,
) -> SdOrSeResult:
    """Can n values within the bounds, with this mean, have this spread
    read as `labelled` ("sd" or "se")?

    `bounds` says where `lower_bound` and `upper_bound` come from:
    "observed" (a reported min and max, read as rounded), "stated" (a range
    the paper states, read exactly) or "declared" (the user's judgement,
    read exactly). All printed values must be on one scale.

    INFEASIBLE if the SD the spread implies as labelled (SE × √n for an SE)
    is above the largest SD any such sample can have, or, with observed
    bounds, below the smallest, under every rounding of the inputs;
    UNUSUAL_ROUNDING if it fits only if a value was truncated or rounded twice;
    NOT_CHECKABLE without both bounds, or for n = 1. The evidence says
    whether the other label fits.

    Implements Heathers (2025) §4.1.4, Confusing SD and SE.
    """
    experimental = REGISTRY[NAME].experimental
    whole_number(n, "n", minimum=1, what="a sample size")
    if labelled not in LABELS:
        raise InputError(f"labelled must be one of {', '.join(LABELS)} (got {labelled!r})")
    given = [b for b in (lower_bound, upper_bound) if b is not None]
    if given and bounds is None:
        raise InputError(
            "say where the bounds come from: bounds = observed (a reported min and max), "
            "stated (a range the paper states) or declared (your judgement)"
        )
    if bounds is not None and bounds not in BOUND_KINDS:
        raise InputError(f"bounds must be one of {', '.join(BOUND_KINDS)} (got {bounds!r})")
    if bounds is not None and not given:
        raise InputError("bounds names the kind of bounds, but no lower_bound or upper_bound is given")
    if len({rep.is_percent for rep in (mean, spread, *given)}) > 1:
        raise InputError(
            "mean, spread and bounds must be on the same scale: give all of them "
            "with a percent sign, or none"
        )
    if spread.conventional().hi < 0:
        raise InputError(f"a spread cannot be negative (got {spread.text!r})")

    label, other = labelled.upper(), ("SE" if labelled == "sd" else "SD")
    if n == 1:
        return SdOrSeResult(
            tier=Tier.NOT_CHECKABLE, experimental=experimental, labelled=label, reported_spread=spread.text,
            explanation="With n = 1 a sample SD (n - 1 in the denominator) does not exist, so nothing is tested.",
        )
    if lower_bound is None or upper_bound is None:
        return SdOrSeResult(
            tier=Tier.NOT_CHECKABLE, experimental=experimental, labelled=label, reported_spread=spread.text,
            bounds=bounds or "",
            explanation=(
                "Without both bounds of the data (stated in the paper, observed as a min and max, or "
                "declared, e.g. age in [0, 120]) no spread is too large, so nothing is tested."
            ),
        )

    observed = bounds == "observed"

    def interval(rep: Reported, reading: Reading) -> Interval:
        return reading(rep) if observed else rep.exact()

    lower, upper = (interval(b, Reported.conventional) for b in (lower_bound, upper_bound))
    if lower.lo > upper.hi:
        raise InputError(f"lower bound {lower_bound.text} is above upper bound {upper_bound.text}")
    # Refused only if no reading, truncation and rounding twice included,
    # puts the mean in bounds.
    widest_lower, widest_upper = (interval(b, Reported.unusual) for b in (lower_bound, upper_bound))
    if mean.unusual().hi < widest_lower.lo or mean.unusual().lo > widest_upper.hi:
        raise InputError(
            f"mean {mean.text} lies outside the bounds {lower_bound.text} to {upper_bound.text}; "
            "check the values (and, for declared bounds, the declaration)"
        )

    def limits(reading: Reading) -> _Limits:
        lo, hi, m = interval(lower_bound, reading), interval(upper_bound, reading), reading(mean)
        largest = largest_variance(n, lo.lo, hi.hi, m)
        if not observed:
            return _Limits(largest, None)
        smallest = smallest_variance_with_extremes(n, lo, hi, m)
        return _Limits(largest, smallest, possible=smallest is not None)

    if not limits(Reported.unusual).possible:
        raise InputError(
            f"no {n} values with mean {mean.text} have both the minimum {lower_bound.text} and the "
            f"maximum {upper_bound.text} present; check the values"
        )
    strict = limits(Reported.conventional)

    def verdict(lab: str) -> tuple[Tier, str, str]:
        """The tier of one label's reading, which way it fails ("" if it
        fits; for a flag, the way it fails under every accepted rounding),
        and how a value must have been rounded if it fits only then."""
        def fails(reading: Reading) -> str:
            return _fails(_variances(spread, lab, n, reading), limits(reading))

        way = fails(Reported.conventional)
        if not way:
            return Tier.FEASIBLE, "", ""
        if still := fails(Reported.unusual):
            return Tier.INFEASIBLE, still, ""
        return Tier.UNUSUAL_ROUNDING, way, unusual_text(lambda reading: not fails(reading))

    tier, way, how = verdict(labelled)
    other_tier, _, other_how = verdict(other.lower())

    scale = 100 if spread.is_percent else 1
    decimals = shown_decimals(spread)
    suffix = "%" if spread.is_percent else ""

    def sd(v: Fraction, up: bool) -> str:
        return sqrt_text(v * scale * scale, decimals, up) + suffix

    def span(lab: str) -> str:
        v = _variances(spread, lab, n, Reported.conventional)
        return f"{sd(v.lo, up=False)} to {sd(v.hi, up=True)}"

    other_only = f"only if a value was {other_how}"
    fits_text = {Tier.FEASIBLE: "yes", Tier.UNUSUAL_ROUNDING: other_only, Tier.INFEASIBLE: "no"}
    lim_text = f"{lower_bound.text} to {upper_bound.text}"
    largest_text = sd(strict.largest, up=True)
    smallest_text = "" if strict.smallest is None else sd(strict.smallest, up=False)
    where = f"{n} values from {lim_text} ({bounds}) with mean {mean.text}"
    if labelled == "se":
        implied = f"Read as an SE, the spread implies an SD (SE × √{n}) of {span(labelled)}"
    else:
        implied = f"Read as an SD, the spread is {span(labelled)}"
    either = " either" if tier is Tier.INFEASIBLE else ""
    other_part = {
        Tier.FEASIBLE: f"it fits as an {other}",
        Tier.UNUSUAL_ROUNDING: f"as an {other} it fits {other_only}",
        Tier.INFEASIBLE: f"it does not fit as an {other}{either}",
    }[other_tier]
    ends = f"both the minimum {lower_bound.text} and the maximum {upper_bound.text} present"
    if way == "extremes":
        bound_part = f"no {n} values with mean {mean.text} have {ends}"
    elif way == "large":
        bound_part = f"no {where} have an SD above {largest_text}"
    else:
        bound_part = f"{n} values with mean {mean.text} and {ends} have an SD of at least {smallest_text}"

    untested = (
        "A too-small SD is not tested: with stated or declared bounds no value has to lie at a bound. "
    )
    if tier is Tier.FEASIBLE:
        within = f"of at most {largest_text}" + (f" (and, with {ends}, at least {smallest_text})" if observed else "")
        explanation = (
            f"{implied}; {where} can have an SD {within}, so it fits. "
            + ("" if observed else untested)
            + ("It fits as an " + other + " too, so the bounds cannot tell which label is right."
               if other_tier is Tier.FEASIBLE else f"{other_part[0].upper()}{other_part[1:]}.")
        )
    elif tier is Tier.UNUSUAL_ROUNDING:
        explanation = (
            f"{implied}; {bound_part}, unless a value was {how}. "
            f"Possible as an {label} only that way; {other_part}."
        )
    else:
        cause = (
            " The likely cause is a mislabel, usually an honest mistake (§4.1.4), but the numbers "
            "as printed cannot all be true."
            if other_tier is not Tier.INFEASIBLE else ""
        )
        explanation = (
            f"{implied}; {bound_part}, under {ANY_ROUNDING}. "
            f"Impossible as an {label}; {other_part}.{cause}"
        )

    notes: tuple[Note, ...] = ()
    if tier is not Tier.FEASIBLE and other_tier is Tier.FEASIBLE:
        notes = (Note(
            "other-label-fits",
            f"The spread fits as an {other}: check whether the paper's {label} label is a mislabel (§4.1.4).",
        ),)
    return SdOrSeResult(
        tier=tier,
        notes=notes,
        inputs_tested=("mean", "spread", "n", "lower_bound", "upper_bound"),
        experimental=experimental,
        explanation=explanation,
        labelled=label,
        reported_spread=spread.text,
        implied_sd=span(labelled),
        largest_sd=largest_text,
        smallest_sd=smallest_text,
        limits=lim_text,
        bounds=bounds or "",
        other_label=other,
        other_implied_sd=span(other.lower()),
        other_label_fits=fits_text[other_tier],
    )
