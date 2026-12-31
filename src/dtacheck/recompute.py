"""Shared machinery for checks that recompute a statistic and compare it
with a reported one (F to p now; t, chi-squared, ANOVA, regression, Z/Q,
CI and multiple-testing checks later).

**Rounded inputs as intervals.** Every printed input stands for the
interval of true values it could have been rounded from (`Reported`). A
check recomputes the statistic over those intervals, which gives a `Range`
of recomputed values, and compares that range with the interval the
reported value claims (`Reported` or `ReportedP`). The numbers fit if the
two meet. Each method variant (e.g. Student and Welch t) is a function that
takes a *reading* of the inputs, `Reported.conventional` or
`Reported.unusual`, and returns its range; `compare` tries
every variant under both readings and picks the tier:

- FEASIBLE if some variant fits under conventional rounding of every value;
- UNUSUAL_ROUNDING if one fits only when some value may be truncated or
  rounded twice (`Comparison.how_rounded` says which);
- INFEASIBLE if none fits either way.

**Floating-point tolerance.** Distribution functions are computed in
floating point, so before two intervals are compared the claimed one is
widened by `REL_TOLERANCE` of its bound (at least `ABS_TOLERANCE`), and
open and closed ends are treated alike. Both errors lean towards
feasibility: a rounding error in the last bits never produces a flag.
Exact rational arithmetic is used wherever no distribution function is
involved.

**Several reported values.** When one test prints more than one value (t
and p), `compare_joint` asks each variant to reproduce all of them: a
variant fits only as well as its worst-fitting value.

**Evidence.** A `RecomputationResult` carries the reported text, the
interval it claims, the recomputed range next to it, every method tried
with its own range and fit, and the methods that matched.

**A recomputed p against a threshold.** `side_of` says whether a whole
recomputed p range lies below or above a threshold (leaning towards
neither, so floating-point error never makes a note). The notes that rest
on such a comparison use it: `p-far-below-threshold` (`stalt`, catalogue
#11), and, with α as the threshold, `decision-error`. Each takes each
method's own p range (`Comparison.readings`), not the span over all of
them.

**STALT** (Heathers 2025, §4.7.1). A p printed as a threshold ("< .05",
"<= .001", "= .000") may hide a far smaller recomputed p. That is true,
not impossible, so it is a note, never a tier (docs/adr/0003, 0013). The
criterion is this project's convention, not the book's (which calls for
"a good deal of subjective judgment") nor, as far as could be checked, the
STALT preprint's: the note fires when every reading that fits the reported
p has its whole recomputed p range below threshold × 10^-k, with k =
`STALT_K` (6) unless set per run. The evidence carries the gap
(`threshold_gap`) whenever the p is a threshold claim and a reading fits,
whether or not the note fires. A tiny p is often honest (a large study, a
real effect): the note says the threshold hides a far smaller p, not that
the p is suspect.

**Decision errors.** statcheck's "gross inconsistency": the reported and
the recomputed p fall on different sides of the significance level α, so
the paper's conclusion may change, not only a digit. A note,
`decision-error` (`decision_error`), never a tier. It fires only when no
reading fits the reported p (so the p is part of a flag), the whole
claim lies on one side of α (a claim that straddles α, such as "< .10" at
α = .05, never fires), and **every** reading tried, one- and two-sided,
lies wholly on the other side; if any reading keeps the conclusion, there
is no note. A p exactly at α counts as significant, as statcheck's default
(`pEqualAlphaSig = TRUE`) counts it. α is .05 unless set per run, and
"n.s." is read as p >= α (`ReportedP.at_alpha`).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, fields
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from fractions import Fraction
from enum import Enum
from typing import Any, Callable, Iterable, Literal, Mapping, Sequence

from dtacheck.errors import InputError, whole_number
from dtacheck.reported import (
    ANY_ROUNDING, AnyReading, Interval, Printed, Reading, Reported, ReportedP, decimal_text, unusual_text,
)
from dtacheck.result import CheckResult, Note, Tier

__all__ = [
    "ABS_TOLERANCE",
    "ALPHA",
    "DECISION_ERROR",
    "FITS",
    "P_FAR_BELOW_THRESHOLD",
    "PReading",
    "PSettings",
    "STALT_K",
    "REL_TOLERANCE",
    "Comparison",
    "Fit",
    "Method",
    "MethodTried",
    "Range",
    "Reading",
    "RecomputationResult",
    "combined",
    "compare",
    "compare_joint",
    "decision_error",
    "explained",
    "meets",
    "monotone_range",
    "side_of",
    "stalt",
    "valid_alpha",
    "valid_stalt_k",
    "untested_p",
    "upper_tail",
    "worst_fit",
]

REL_TOLERANCE = 1e-9
ABS_TOLERANCE = 1e-12
_SHOWN_DIGITS = 4  # significant digits of a recomputed value in the evidence


def _shown(x: float, rounding: str, digits: int = _SHOWN_DIGITS) -> str:
    if x == 0:
        return "0"
    if math.isinf(x):
        return "infinity" if x > 0 else "-infinity"
    d = Decimal(x)
    q = d.quantize(Decimal(1).scaleb(d.adjusted() - digits + 1), rounding=rounding)
    return f"{q:f}" if q.adjusted() >= -4 else f"{q:E}"


@dataclass(frozen=True)
class Range:
    """Recomputed values, from lo to hi (both included).

    When the values are not one interval (a one-sided p when the sign of
    the statistic is open but its size is not), `pieces` holds the
    disjoint parts in order, and lo and hi span them; build it with
    `Range.union`."""

    lo: float
    hi: float
    pieces: tuple[Range, ...] = ()

    @staticmethod
    def union(ranges: Sequence[Range]) -> Range:
        """The values in any of `ranges`, as one range when they overlap."""
        merged: list[Range] = []
        for r in sorted(ranges, key=lambda r: r.lo):
            if merged and r.lo <= merged[-1].hi:
                merged[-1] = Range(merged[-1].lo, max(merged[-1].hi, r.hi))
            else:
                merged.append(Range(r.lo, r.hi))
        if len(merged) == 1:
            return merged[0]
        return Range(merged[0].lo, merged[-1].hi, tuple(merged))

    def __str__(self) -> str:
        """Shown to a few significant digits, rounded outwards, so the shown
        range contains the true one."""
        return self.shown()

    def shown(self, digits: int = _SHOWN_DIGITS) -> str:
        """As `str`, to `digits` significant digits."""
        if self.pieces:
            return " or ".join(piece.shown(digits) for piece in self.pieces)
        return f"{_shown(self.lo, ROUND_FLOOR, digits)} to {_shown(self.hi, ROUND_CEILING, digits)}"


def monotone_range(fn: Callable[[float], float], over: Interval) -> Range:
    """The values of a monotone `fn` over an interval of inputs: the
    function at both ends, in order."""
    a, b = fn(float(over.lo)), fn(float(over.hi))
    return Range(min(a, b), max(a, b))


def _slack(bound: Fraction) -> float:
    return max(ABS_TOLERANCE, REL_TOLERANCE * abs(float(bound)))


def meets(recomputed: Range, claimed: Interval) -> bool:
    """Do the recomputed values and the claimed interval share a value, up
    to the floating-point tolerance (which leans towards yes)?"""
    if recomputed.pieces:
        return any(meets(piece, claimed) for piece in recomputed.pieces)
    return (
        recomputed.lo <= float(claimed.hi) + _slack(claimed.hi)
        and float(claimed.lo) - _slack(claimed.lo) <= recomputed.hi
    )


Method = Callable[[Reading], Range]


def upper_tail(printed: Reported, sf: Callable[[float], float]) -> Method:
    """p as the upper tail `sf` of a statistic that cannot be negative (F,
    chi-squared, Q), over the printed statistic's interval. The tail falls
    as the statistic rises, so p runs between the tails at the ends; a
    value below 0 is rounding, not data, and is read as 0."""

    def method(reading: Reading) -> Range:
        interval = reading(printed)
        lo = max(interval.lo, Fraction(0))
        return monotone_range(sf, Interval(lo, max(interval.hi, lo)))

    return method


def untested_p(p: Printed | None) -> str | None:
    """Why a reported p tests nothing (none given, or a claim that allows
    every p), as an explanation; None when it can be tested."""
    if p is None:
        return "No p-value was given, so nothing is tested."
    if p.conventional() == Interval(Fraction(0), Fraction(1)):
        return f"The p-value {p.text!r} allows every p from 0 to 1, so nothing is tested."
    return None


def explained(stated: str, comparison: Comparison, values: str) -> str:
    """The explanation of a recomputation's tier: what was recomputed and
    claimed (`stated`), then whether they meet; `values` names the values
    that may have been rounded unusually ("F or p")."""
    return {
        Tier.FEASIBLE: f"{stated}: they meet.",
        Tier.UNUSUAL_ROUNDING: f"{stated}: they meet only if {values} was {comparison.how_rounded}.",
        Tier.INFEASIBLE: f"{stated}: they do not meet under {ANY_ROUNDING}.",
    }[comparison.tier]


class Fit(Enum):
    """How a method's recomputed values meet the reported value."""

    ROUNDED = "rounded"  # under conventional rounding of every value
    UNUSUAL = "only if truncated or rounded twice"  # only if some value was (docs/adr/0003)
    NONE = "no"


FITS = (Fit.NONE, Fit.UNUSUAL, Fit.ROUNDED)  # worst first


def worst_fit(fits: Iterable[Fit]) -> Fit:
    """What must fit together fits only as well as its worst part."""
    return min(fits, key=FITS.index)


@dataclass(frozen=True)
class MethodTried:
    """One method variant: its recomputed range (under conventional rounding
    of the inputs) and whether it fits the reported value."""

    method: str
    recomputed: str
    fit: Fit

    def __str__(self) -> str:
        return f"{self.method}: {self.recomputed} (fits: {self.fit.value})"


@dataclass(kw_only=True)
class RecomputationResult(CheckResult):
    """Evidence shared by every statistic-recomputation check."""

    reported: str = ""  # the reported value, as printed
    reported_interval: str = ""  # the values it claims
    recomputed: str = ""  # recomputed values over all methods, rounded outwards
    methods_tried: tuple[MethodTried, ...] = ()
    matched: tuple[str, ...] = ()  # methods that fit, under any accepted rounding
    # When p is printed as a threshold and a reading fits: how far below the
    # threshold the recomputed p lies (STALT), whether or not the note fires.
    threshold_gap: str = ""


@dataclass(frozen=True)
class PReading:
    """One method's recomputed range for one reported value (under
    conventional rounding of the inputs), and how it fits that value alone."""

    method: str
    range: Range
    fit: Fit


@dataclass(frozen=True)
class Comparison:
    """The outcome of `compare`: a tier and the evidence behind it."""

    tier: Tier
    reported: str
    reported_interval: str
    recomputed: str
    methods_tried: tuple[MethodTried, ...]
    matched: tuple[str, ...]
    # Per reported value (by claim name; "" from `compare`), each method's
    # own range and fit to that value alone. Not evidence: the notes that
    # compare a p with a threshold read it.
    per_claim: Mapping[str, tuple[PReading, ...]] = field(default_factory=dict, repr=False)
    # For UNUSUAL_ROUNDING, how the values were rounded (`unusual_text`), for
    # the explanation.
    how_rounded: str = ""

    def evidence(self) -> dict[str, Any]:
        """The `RecomputationResult` evidence fields, by name."""
        other = ("tier", "per_claim", "how_rounded")
        return {f.name: getattr(self, f.name) for f in fields(self) if f.name not in other}

    def readings(self, claim: str = "p") -> tuple[PReading, ...]:
        """Each method's own range and fit for one reported value: `claim`
        from `compare_joint`, the only one from `compare`."""
        if claim in self.per_claim:
            return self.per_claim[claim]
        return self.per_claim.get("", ())


def _fit(method: Method, claim: Printed) -> tuple[Range, Fit]:
    """A method's range under conventional rounding of the inputs, and how
    it fits one claim."""
    rng = method(Reported.conventional)
    if meets(rng, claim.conventional()):
        return rng, Fit.ROUNDED
    if meets(method(Reported.unusual), claim.unusual()):
        return rng, Fit.UNUSUAL
    return rng, Fit.NONE


def _interval_text(i: Interval) -> str:
    return f"{decimal_text(i.lo)} to {decimal_text(i.hi)}"


def _compare(
    claims: Mapping[str, Printed], methods: Mapping[str, Mapping[str, Method]], labelled: bool
) -> Comparison:
    if not methods:
        raise ValueError("compare needs at least one method")
    if any(set(per_claim) != set(claims) for per_claim in methods.values()):
        raise ValueError("every method needs one function per claim")

    def joined(texts: Mapping[str, str]) -> str:
        if not labelled:
            [text] = texts.values()
            return text
        return "; ".join(f"{name}: {text}" for name, text in texts.items())

    tried: list[MethodTried] = []
    ranges: dict[str, list[Range]] = {name: [] for name in claims}
    readings: dict[str, list[PReading]] = {name: [] for name in claims}
    for variant, per_claim in methods.items():
        fits: list[Fit] = []
        shown: dict[str, str] = {}
        for name, claim in claims.items():
            rng, fit = _fit(per_claim[name], claim)
            ranges[name].append(rng)
            readings[name].append(PReading(variant, rng, fit))
            fits.append(fit)
            shown[name] = str(rng)
        tried.append(MethodTried(variant, joined(shown), worst_fit(fits)))
    found = {m.fit for m in tried}
    if Fit.ROUNDED in found:
        tier = Tier.FEASIBLE
    elif Fit.UNUSUAL in found:
        tier = Tier.UNUSUAL_ROUNDING
    else:
        tier = Tier.INFEASIBLE

    def fits_all(reading: AnyReading) -> bool:
        return any(
            all(meets(per_claim[name](reading), reading(claim)) for name, claim in claims.items())
            for per_claim in methods.values()
        )

    return Comparison(
        tier=tier,
        reported=joined({name: c.text for name, c in claims.items()}),
        reported_interval=joined({name: _interval_text(c.conventional()) for name, c in claims.items()}),
        recomputed=joined({
            name: str(Range(min(r.lo for r in rs), max(r.hi for r in rs))) for name, rs in ranges.items()
        }),
        methods_tried=tuple(tried),
        matched=tuple(m.method for m in tried if m.fit is not Fit.NONE),
        per_claim={name: tuple(rs) for name, rs in readings.items()},
        how_rounded=unusual_text(fits_all) if tier is Tier.UNUSUAL_ROUNDING else "",
    )


def compare(claim: Printed, methods: Mapping[str, Method]) -> Comparison:
    """Try every method under conventional rounding of all values, then with
    truncation and rounding twice allowed, and pick the tier (see the module
    docstring)."""
    return _compare({"": claim}, {name: {"": m} for name, m in methods.items()}, labelled=False)


def compare_joint(
    claims: Mapping[str, Printed], methods: Mapping[str, Mapping[str, Method]]
) -> Comparison:
    """As `compare`, for several reported values that one method variant
    must reproduce together (a t and its p). `methods` maps each variant
    to one function per claim name. A variant fits under conventional
    rounding only if every value does; if every value fits, but one only
    truncated or rounded twice, so does the variant. The evidence labels
    each value with its name: "t: 2.10; p: .041"."""
    return _compare(claims, methods, labelled=True)


_TIER_ORDER = (Tier.INFEASIBLE, Tier.UNUSUAL_ROUNDING, Tier.FEASIBLE)


def combined(comparisons: dict[str, Comparison]) -> Comparison:
    """One comparison per reported value ("t", "p"), each tried against
    its own methods, joined: the tier is the worse of the two, the evidence
    is labelled by value, and with both values each method is named after
    the value it was tried on ("p: Pearson")."""
    both = len(comparisons) > 1

    def joined(field: str) -> str:
        return "; ".join(f"{name}: {getattr(c, field)}" for name, c in comparisons.items())

    def named(name: str, method: str) -> str:
        return f"{name}: {method}" if both else method

    return Comparison(
        tier=min((c.tier for c in comparisons.values()), key=_TIER_ORDER.index),
        reported=joined("reported"),
        reported_interval=joined("reported_interval"),
        recomputed=joined("recomputed"),
        methods_tried=tuple(
            MethodTried(named(name, m.method), m.recomputed, m.fit)
            for name, c in comparisons.items() for m in c.methods_tried
        ),
        matched=tuple(named(name, m) for name, c in comparisons.items() for m in c.matched),
        how_rounded=" and another ".join(
            dict.fromkeys(c.how_rounded for c in comparisons.values() if c.how_rounded)
        ),
    )


def side_of(recomputed: Range, threshold: float) -> Literal["below", "above"] | None:
    """Whether the whole recomputed range lies below or above `threshold`,
    or None when it touches or straddles it. The comparison leans towards
    None by the floating-point tolerance, so a note resting on it is never
    produced by rounding error in the last bits."""
    slack = max(ABS_TOLERANCE, REL_TOLERANCE * abs(threshold))
    if recomputed.hi < threshold - slack:
        return "below"
    if recomputed.lo > threshold + slack:
        return "above"
    return None


STALT_K = 6  # default orders of magnitude for p-far-below-threshold


def _sci(x: float) -> str:
    return f"{x:.2g}" if x >= 1e-4 else f"{x:.2e}"


def valid_stalt_k(value: object) -> int:
    """The STALT cut-off k (orders of magnitude) as entered: a whole number, at least 1."""
    return whole_number(value, "stalt_k", minimum=1, what="the orders of magnitude for the STALT note")


def stalt(p: ReportedP | None, readings: Sequence[PReading], k: int = STALT_K) -> tuple[str, tuple[Note, ...]]:
    """The STALT gap (evidence text) and the `p-far-below-threshold` note
    for a reported p and each method's recomputed p (`readings`).

    Nothing unless p is printed as a threshold (`ReportedP.threshold`) and
    some reading fits the reported p (no fitting reading, no recomputed p
    to compare: on a flag resting on p, never). The note fires when every
    fitting reading lies wholly below threshold × 10^-k (`side_of`)."""
    threshold = p.threshold() if p is not None else None
    fitting = [r for r in readings if r.fit is not Fit.NONE]
    if p is None or threshold is None or not fitting:
        return "", ()
    largest = max(r.range.hi for r in fitting)
    cut = threshold / 10**k
    stated = f"the threshold {decimal_text(threshold)} that {p.text!r} states"
    if largest > 0:
        orders = math.log10(float(threshold) / largest)
        gap = f"recomputes p at most {_sci(largest)}, {orders:.1f} orders of magnitude below {stated}"
    else:
        gap = f"recomputes p too small to compute (it underflows to 0), far below {stated}"
    text = (
        f"every fitting reading {gap}; the note's cut-off is threshold × 10^-{k} = {_sci(float(cut))}"
    )
    if all(side_of(r.range, float(cut)) == "below" for r in fitting):
        return text, (Note(
            P_FAR_BELOW_THRESHOLD,
            f"p is printed as {p.text!r}, but every reading that fits recomputes p below "
            f"{_sci(float(cut))} (more than {k} orders of magnitude lower): the threshold hides a far "
            "smaller p. Not an error, and common in large studies with real effects; check whether "
            "the effect is plausible for the sample and setting (STALT, Heathers 2025 §4.7.1)",
        ),)
    return text, ()


P_FAR_BELOW_THRESHOLD = "p-far-below-threshold"


ALPHA = Fraction(5, 100)  # default significance level for decision-error
DECISION_ERROR = "decision-error"


def valid_alpha(value: object) -> Fraction:
    """α as entered (a Fraction, a number, or text such as ".01"), exactly;
    between 0 and 1 (both excluded), else an input error."""
    if isinstance(value, bool):
        raise InputError(f"alpha must be a number between 0 and 1, got {value!r}")
    try:
        alpha = Fraction(value) if isinstance(value, (Fraction, int)) else Fraction(str(value).strip())
    except (ValueError, ZeroDivisionError):
        raise InputError(f"alpha must be a number between 0 and 1, got {value!r}") from None
    if not 0 < alpha < 1:
        raise InputError(f"alpha must be between 0 and 1 (both excluded), got {value!r}")
    return alpha


def _claimed_side(claim: Interval, alpha: Fraction) -> Literal["significant", "not significant"] | None:
    """Which side of α the whole claim lies on, or None if it straddles α.
    A p at α is significant, so "< .05" (up to .05) is significant; a claim
    that starts at α ("> .05", "n.s.") is read as not significant."""
    if claim.hi <= alpha:
        return "significant"
    if claim.lo >= alpha:
        return "not significant"
    return None


def decision_error(p: ReportedP | None, readings: Sequence[PReading], alpha: Fraction = ALPHA) -> tuple[Note, ...]:
    """The `decision-error` note for a reported p and each method's
    recomputed p (`readings`, every method tried), at significance level
    `alpha` (see the module docstring for when it fires)."""
    if p is None or not readings or any(r.fit is not Fit.NONE for r in readings):
        return ()
    side = _claimed_side(p.conventional(), alpha)
    if side is None:
        return ()
    other = "above" if side == "significant" else "below"
    if not all(side_of(r.range, float(alpha)) == other for r in readings):
        return ()
    shown = decimal_text(alpha) if (alpha * 10**6).denominator == 1 else str(alpha)
    return (Note(
        DECISION_ERROR,
        f"the reported p {p.text!r} is {side} at alpha = {shown}, but every reading tried recomputes p "
        f"{other} {shown}: the paper's conclusion about significance may change, not only a digit. "
        "Check which test was run (one- or two-sided, the test's variant) before reading more into it",
    ),)


@dataclass(frozen=True)
class PSettings:
    """The run settings of every check that recomputes p, checked: k for
    `p-far-below-threshold` and alpha for `decision-error`."""

    stalt_k: int = STALT_K
    alpha: Fraction = ALPHA

    @classmethod
    def checked(cls, stalt_k: object = STALT_K, alpha: object = ALPHA) -> PSettings:
        """The settings as entered, or an input error."""
        return cls(valid_stalt_k(stalt_k), valid_alpha(alpha))

    def read(self, p: ReportedP | None) -> ReportedP | None:
        """The reported p, with "n.s." read at this alpha."""
        return p.at_alpha(self.alpha) if p is not None else None

    def notes(self, p: ReportedP | None, readings: Sequence[PReading]) -> tuple[str, tuple[Note, ...]]:
        """The STALT gap (evidence) and the p notes: STALT, then decision error."""
        gap, notes = stalt(p, readings, self.stalt_k)
        return gap, notes + decision_error(p, readings, self.alpha)
