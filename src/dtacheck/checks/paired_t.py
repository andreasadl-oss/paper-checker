"""Paired (within-subjects) t-test with implied correlation (catalogue check #17).

Question answered: is there a correlation between the two measurements,
between -1 and 1, that makes the reported means, SDs and n give the
reported t and/or p?

Implements Heathers (2025) §4.2.2, "Within-subjects t-tests", adapted from
Jané et al. (2024). For n participants measured twice, the mean of the
differences is the difference in means, d = mean1 - mean2, and

    sd_diff^2 = sd1^2 + sd2^2 - 2 r sd1 sd2,   t = d / (sd_diff / sqrt(n)),   df = n - 1

where r is the correlation between the measurements, which papers rarely
print. A reported t (or the t a reported p implies) fixes r:

    r = (t^2 (sd1^2 + sd2^2) - n d^2) / (2 t^2 sd1 sd2)

and a correlation outside [-1, 1] is impossible.

**Variants.** With nothing entered, a p is read two-sided and one-sided
in the data's direction (at most .5), as the book does, and a p that
fits only one-sided carries the note `one-sided-not-stated`. An entered
sidedness sets the variants (`dtacheck.sidedness`): `two-sided`,
`one-sided` (both tails), `greater` or `less` (of d = mean1 - mean2;
greater: the alternative mean1 > mean2; p may then be above .5). With t
alone sidedness is untested and one variant ("paired t") is tried. As in
independent-t, the sign of a reported t is ignored: the direction comes
from the means, and t has the sign of d, whatever r. A stated direction that is flagged while the other one fits keeps
the flag and carries the note `fits-opposite-direction`.

**Tier.** Every printed value stands for its rounding interval
(`dtacheck.recompute`). Over r in [-1, 1], sd_diff runs from |sd1 - sd2|
to sd1 + sd2, so the inputs allow |t| from the smallest |d| over the largest
sd1 + sd2 to the largest |d| over the smallest |sd1 - sd2|, and p follows
(`compare_joint`, with p recomputed from the |t| that both the inputs and
a reported t allow). A variant fits exactly when the correlations it implies
meet [-1, 1], so the result is INFEASIBLE only if, for every variant, the
whole implied range lies outside [-1, 1].

**Evidence.** For each variant, the range of r implied by the reported t
and/or p and the inputs under conventional rounding. The variant fixes
the signed t values the reported values allow (a one-sided p fixes t's
sign: "greater" with p below .5 needs t > 0, above .5 t < 0); t and d
share a sign, so each sign is taken with the part of d's interval of that
sign, and r is computed from |t| and |d|. r falls as |d| rises and as |t|
falls. Over the SDs it peaks at a corner of their box and
bottoms out at a corner or where sd2^2 = sd1^2 - n d^2 / t^2 (or the same
with the SDs swapped) on an edge: there are no interior critical points
while n d^2 / t^2 > 0.

This module is pure: no I/O, no LLM.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from itertools import product

from scipy.stats import t as t_distribution

from dtacheck.checks._t_tests import (
    Unsigned,
    abs_difference,
    difference,
    printed_size,
    signed_t_range,
    t_range,
    t_tails,
)
from dtacheck.errors import InputError, whole_number
from dtacheck.recompute import (
    ALPHA, STALT_K, decision_error, valid_alpha, Claim, Method, Range, Reading, RecomputationResult, compare_joint, stalt, valid_stalt_k,
)
from dtacheck.registry import REGISTRY
from dtacheck.reported import Interval, Reported, ReportedP
from dtacheck.result import Tier
from dtacheck.sidedness import notes_opposite_direction, Tail, check_sidedness, either_sign, narrowed, one_sided_note, p_range, tails

__all__ = ["ImpliedCorrelation", "PairedTResult", "check_paired_t"]

NAME = "paired-t"
SUMMARY_INPUTS = ("mean1", "sd1", "mean2", "sd2", "n")
T_ALONE = "paired t"  # the one variant tried when no p is given
NO_T = "none"  # a variant under which no |t| gives the reported values


@dataclass(frozen=True)
class ImpliedCorrelation:
    """The correlations between the two measurements that one variant of
    the reported t and/or p implies, under conventional rounding."""

    variant: str
    r: str  # "lo to hi", rounded outwards, or "none"

    def __str__(self) -> str:
        return f"{self.variant}: r {self.r}"


@dataclass(kw_only=True)
class PairedTResult(RecomputationResult):
    implied_correlation: tuple[ImpliedCorrelation, ...] = ()


@dataclass(frozen=True)
class _Pair:
    """The two measurements' printed means and SDs, and n."""

    mean1: Reported
    sd1: Reported
    mean2: Reported
    sd2: Reported
    n: int

    def sds(self, reading: Reading) -> tuple[tuple[Fraction, Fraction], tuple[Fraction, Fraction]]:
        def one(sd: Reported) -> tuple[Fraction, Fraction]:
            i = reading(sd)
            return max(i.lo, Fraction(0)), i.hi  # an SD below 0 is rounding, not data

        return one(self.sd1), one(self.sd2)

    def se2(self, reading: Reading) -> tuple[Fraction, Fraction]:
        """The squared se of d over the inputs' intervals and every r in [-1, 1]."""
        (a1, b1), (a2, b2) = self.sds(reading)
        gap = max(Fraction(0), a1 - b2, a2 - b1)  # the smallest |sd1 - sd2|
        return gap * gap / self.n, (b1 + b2) ** 2 / self.n

    def t_values(self, reading: Reading) -> Range:
        """|t| over the inputs' intervals and every r in [-1, 1]."""
        return t_range(abs_difference(reading, self.mean1, self.mean2), self.se2(reading))

    def signed_t(self, reading: Reading) -> Range:
        """t = d / se, d = mean1 - mean2, over the same."""
        return signed_t_range(difference(reading, self.mean1, self.mean2), self.se2(reading))


def _n(value: int) -> int:
    return whole_number(value, "n", minimum=2, what="the number of pairs", why="for a t-test")


def _not_percent(name: str, value: Reported) -> Reported:
    if value.is_percent:
        raise InputError(
            f"{name} is read as printed, without a percent sign (got {value.text!r}); "
            "enter means and SDs on the scale the paper prints them"
        )
    return value


def _p_method(pair: _Pair, tail: Tail, t: Reported | None) -> Method:
    sfs = t_tails(Range(pair.n - 1, pair.n - 1))

    def method(reading: Reading) -> Range:
        signed = pair.signed_t(reading)
        t_values = [signed] if t is None else narrowed(signed, printed_size(reading(t)))
        return p_range(tail, t_values, sfs)

    return method


# --- Implied correlation (evidence) -------------------------------------------------
def _claimed_t(t: Reported | None, p: ReportedP | None, tail: Tail | None, df: int) -> list[Range]:
    """The signed t values the reported t (read without its sign) and p
    allow together under one variant: up to two pieces, one of each sign."""
    pieces = [Range(-math.inf, math.inf)]
    if t is not None:
        pieces = either_sign(printed_size(t.conventional()))
    if p is not None and tail is not None:
        i = p.conventional()
        p_lo, p_hi = float(i.lo), float(i.hi)

        def isf(q: float) -> float:
            return float(t_distribution.isf(q, df))  # isf(0) is infinity, isf(1) -infinity

        if tail in (Tail.TWO_SIDED, Tail.DATA):  # p = k tail(|t|), k = 2 or 1
            k = 2 if tail is Tail.TWO_SIDED else 1
            if p_lo / k > 0.5:
                return []  # a one-sided p above .5 is not in the data's direction
            allowed = either_sign(Range(isf(min(p_hi / k, 0.5)), isf(p_lo / k)))
        elif tail is Tail.GREATER:  # p = tail(t)
            allowed = [Range(isf(p_hi), isf(p_lo))]
        else:  # p = tail(-t)
            allowed = [Range(-isf(p_lo), -isf(p_hi))]
        pieces = [
            Range(max(a.lo, b.lo), min(a.hi, b.hi))
            for a in pieces for b in allowed
            if max(a.lo, b.lo) <= min(a.hi, b.hi)
        ]
    return pieces


def _r(s1: float, s2: float, k: float, at_pole: float) -> float:
    """r = (s1^2 + s2^2 - k) / (2 s1 s2), with k = n d^2 / t^2. Where an SD is
    0 the value is unbounded; `at_pole` is used if its sign is not decided."""
    if math.isinf(k):
        return -math.inf
    num, den = s1 * s1 + s2 * s2 - k, 2 * s1 * s2
    if den == 0:
        return math.copysign(math.inf, num) if num != 0 else at_pole
    return num / den


def _implied_r(pair: _Pair, t: Range, d: tuple[float, float]) -> Range:
    """The correlations |t| values imply with |d| in [d_lo, d_hi], over the
    SDs' conventional rounding intervals (see the module docstring)."""
    d_lo, d_hi = d
    if t.hi == 0:  # t = 0: only d = 0, and then any r
        return Range(-math.inf, math.inf)
    (a1, b1), (a2, b2) = ((float(lo), float(hi)) for lo, hi in pair.sds(Reported.conventional))
    n = pair.n
    k_lo = 0.0 if math.isinf(t.hi) else n * d_lo * d_lo / (t.hi * t.hi)
    k_hi = n * d_hi * d_hi / (t.lo * t.lo) if t.lo > 0 else (math.inf if d_hi > 0 else 0.0)
    corners = list(product((a1, b1), (a2, b2)))
    hi = max(_r(s1, s2, k_lo, math.inf) for s1, s2 in corners)
    candidates = [_r(s1, s2, k_hi, -math.inf) for s1, s2 in corners]
    if not math.isinf(k_hi):
        for fixed, (other_lo, other_hi) in ((a1, (a2, b2)), (b1, (a2, b2)), (a2, (a1, b1)), (b2, (a1, b1))):
            if fixed * fixed > k_hi:
                other = math.sqrt(fixed * fixed - k_hi)
                if other_lo <= other <= other_hi:
                    candidates.append(_r(fixed, other, k_hi, -math.inf))
    return Range(min(candidates), hi)


def _implied_by_sign(pair: _Pair, pieces: list[Range]) -> Range | None:
    """The correlations signed t values imply: t and d share a sign, so
    each sign of t is taken with the part of d's interval of that sign.
    None if no t pairs with a d."""
    d_lo, d_hi = (float(x) for x in difference(Reported.conventional, pair.mean1, pair.mean2))
    found: list[Range] = []
    for piece in pieces:
        for sign in (1, -1):
            t_lo, t_hi = (piece.lo, piece.hi) if sign == 1 else (-piece.hi, -piece.lo)
            m_lo, m_hi = (d_lo, d_hi) if sign == 1 else (-d_hi, -d_lo)
            if t_hi < 0 or m_hi < 0:
                continue  # no t, or no d, of this sign
            found.append(_implied_r(pair, Range(max(t_lo, 0.0), t_hi), (max(m_lo, 0.0), m_hi)))
    if not found:
        return None
    return Range(min(r.lo for r in found), max(r.hi for r in found))


def _r_text(r: Range) -> str:
    """The range rounded outwards, with more digits where 4 would put an
    impossible bound on the possible side of -1 or 1 ("1.000" for 1.0004)."""
    for digits in range(4, 16):
        text = r.shown(digits)
        lo, hi = (float(x) for x in text.split(" to "))
        if not (r.lo > 1 >= lo or r.hi < -1 <= hi):
            return text
    return text


def _implied(
    pair: _Pair, variant: str, tail: Tail | None, t: Reported | None, p: ReportedP | None
) -> ImpliedCorrelation:
    r = _implied_by_sign(pair, _claimed_t(t, p, tail, pair.n - 1))
    return ImpliedCorrelation(variant, NO_T if r is None else _r_text(r))


@notes_opposite_direction
def check_paired_t(
    *,
    mean1: Reported,
    sd1: Reported,
    mean2: Reported,
    sd2: Reported,
    n: int,
    t: Reported | None = None,
    p: ReportedP | None = None,
    sidedness: str | None = None,
    stalt_k: int = STALT_K, alpha: Fraction | float | str = ALPHA,
) -> PairedTResult:
    """Is there a correlation between the two measurements, in [-1, 1],
    that makes a paired t-test on these means, SDs and n give the reported
    `t` and/or `p`, read one- or two-sided?

    `sidedness` is what the paper states: None (nothing: two-sided and
    one-sided in the data's direction are tried, and a p that fits only
    one-sided carries the note `one-sided-not-stated`), "two-sided",
    "one-sided" (either direction), "greater" or "less" (the direction of
    mean1 - mean2).

    Means, SDs and t are read as the intervals of true values they could
    have been rounded from; the sign of t is ignored. INFEASIBLE only if
    every variant implies a correlation outside [-1, 1] under any accepted
    rounding; UNUSUAL_ROUNDING if one fits only when a value was truncated;
    NOT_CHECKABLE when neither t nor a p claim narrower than [0, 1] is
    given. The evidence gives the implied correlation range of each
    variant. n below 2, a negative SD or a percent value is an input error.

    Implements Heathers (2025) §4.2.2, Within-subjects t-tests.
    """
    experimental = REGISTRY[NAME].experimental
    stalt_k, alpha = valid_stalt_k(stalt_k), valid_alpha(alpha)
    p = p.at_alpha(alpha) if p is not None else None
    sidedness = check_sidedness(sidedness)
    pair = _Pair(
        _not_percent("mean1", mean1), _not_percent("sd1", sd1),
        _not_percent("mean2", mean2), _not_percent("sd2", sd2), _n(n),
    )
    for name, sd in (("sd1", sd1), ("sd2", sd2)):
        if sd.conventional().hi < 0:
            raise InputError(f"{name} is an SD and cannot be negative (got {sd.text!r})")
    if t is not None:
        _not_percent("t", t)
    if p is not None and p.conventional() == Interval(Fraction(0), Fraction(1)):
        p = None  # a claim every p meets tests nothing
    if t is None and p is None:
        return PairedTResult(
            tier=Tier.NOT_CHECKABLE,
            experimental=experimental,
            explanation="Neither a t statistic nor a p-value that rules anything out was given, so nothing is tested.",
        )

    unsigned_t: Reported | None = None
    claims: dict[str, Claim] = {}
    if t is not None:
        unsigned_t = t.unsigned()
        claims["t"] = Unsigned(t.text, unsigned_t)
    if p is not None:
        claims["p"] = p
    # t alone: sidedness untested
    sides: dict[str, Tail | None] = (
        {T_ALONE: None} if p is None else {tail.value: tail for tail in tails(sidedness)}
    )
    variants: dict[str, dict[str, Method]] = {}
    for side, tail in sides.items():
        methods: dict[str, Method] = {}
        if t is not None:
            methods["t"] = pair.t_values
        if tail is not None:
            methods["p"] = _p_method(pair, tail, unsigned_t)
        variants[side] = methods
    comparison = compare_joint(claims, variants)
    implied = tuple(_implied(pair, side, tail, unsigned_t, p) for side, tail in sides.items())
    tail_of = {side: tail for side, tail in sides.items() if tail is not None}
    tested = tuple(claims)

    what = " and ".join(tested)
    names = ", ".join(m.method for m in comparison.methods_tried)
    stated = (
        f"Recomputed from the means, SDs and n, over every correlation from -1 to 1 between the "
        f"two measurements: {comparison.recomputed}; the paper reports {comparison.reported}, "
        f"which claims {comparison.reported_interval}"
        + (" (t compared without its sign)" if t is not None else "")
        + ". Implied correlation: "
        + "; ".join(map(str, implied))
        + (f' ("{NO_T}": no t gives the reported values in that variant)' if any(i.r == NO_T for i in implied) else "")
    )
    explanation = {
        Tier.FEASIBLE: f"{stated}. Reproduced by: {', '.join(comparison.matched)}.",
        Tier.UNUSUAL_ROUNDING: (
            f"{stated}. A correlation in [-1, 1] fits only if a value was truncated instead of "
            f"rounded, by: {', '.join(comparison.matched)}."
        ),
        Tier.INFEASIBLE: (
            f"{stated}. Every variant tried ({names}) needs a correlation outside [-1, 1] to "
            f"reproduce the reported {what}, under any conventional rounding or truncation."
        ),
    }[comparison.tier]
    gap, p_notes = stalt(p, comparison.readings(), stalt_k)
    p_notes += decision_error(p, comparison.readings(), alpha)
    return PairedTResult(
        tier=comparison.tier,
        inputs_tested=SUMMARY_INPUTS + tested,
        experimental=experimental,
        explanation=explanation,
        notes=one_sided_note(sidedness, comparison.methods_tried, tail_of) + p_notes,
        threshold_gap=gap,
        implied_correlation=implied,
        **comparison.evidence(),
    )
