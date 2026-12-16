"""Z and Q statistics against p (catalogue check #12).

Question answered: does the reported p-value follow from the reported Z
statistic (e.g. a DeLong comparison of two AUCs), or from the reported Q
statistic and its degrees of freedom (e.g. Cochran's Q for heterogeneity)?

Implements Heathers (2025) §4.2.7, "Other recalculable statistics": Z and Q
values are "trivial to re-calculate" from where they are cited. §4.3 names
what StatCheck does with them: it "recalculates t, F, χ2, Z and Q values
relative to their presented p-values and degrees of freedom". So Q here is
a test statistic with df, compared as χ²(df), as StatCheck does. The
book's gloss "Q-value (pFDR)" names a different thing, a false-discovery
q-value, which cannot be recomputed from one value and needs every p in
the family; that is catalogue check A2 (see docs/book-errata.md, entry 10).

    Z: p = 2 tail(|Z|) two-sided, tail(|Z|) one-sided, tail = 1 - Phi
    Q: p = upper tail of chi-squared(df) at Q (one method)

**Sidedness** (`dtacheck.sidedness`). With nothing entered, Z is read
two-sided and one-sided in the data's direction (tail(|Z|), at most .5);
when only the one-sided reading fits, the result keeps its tier and
carries the note `one-sided-not-stated`. An entered sidedness sets the
readings: `two-sided`, `one-sided` (both tails), `greater` or `less`
(that tail only, so p may be above .5; "greater" means the alternative
Z > 0). Only a Z printed with a minus sign gives the direction: one
printed without may be |Z| (a DeLong Z's sign depends on which AUC came
first, and software often prints |Z|), so then both tails are honest
readings of a stated direction, as in `regression`. A stated direction that is flagged while the other one fits keeps
the flag and carries the note `fits-opposite-direction`.
Q is an upper tail with no direction: only `two-sided` (which changes
nothing) may be entered with it.

Each tail is monotone in Z, so the printed statistic's rounding interval
gives a p interval between its ends, which is compared with the claim the
printed p makes (`dtacheck.reported.ReportedP`, `dtacheck.recompute`). Z
is flagged only if no reading tried fits.

This module is pure: no I/O, no LLM.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Callable

from scipy.stats import chi2 as chi2_distribution
from scipy.stats import norm

from dtacheck.errors import InputError
from dtacheck.recompute import Method, Range, Reading, RecomputationResult, compare, monotone_range
from dtacheck.registry import REGISTRY
from dtacheck.reported import Interval, Reported, ReportedP
from dtacheck.result import Tier
from dtacheck.sidedness import notes_opposite_direction, SIDEDNESS, TWO_SIDED, Tail, abs_range, check_sidedness, fits_by_tail, one_sided_note, p_range, tails

__all__ = ["ZOrQResult", "check_z_or_q"]

NAME = "z-or-q"
Q_METHOD = "Q upper tail"


@dataclass(kw_only=True)
class ZOrQResult(RecomputationResult):
    pass


def _not_percent(name: str, value: Reported) -> None:
    if value.is_percent:
        raise InputError(f"a {name} statistic is not a percent (got {value.text!r})")


def _tail_range(value: Reported, tail: Callable[[float], float]) -> Method:
    """p over the printed statistic's interval (below 0 is rounding, not data)."""

    def method(reading: Reading) -> Range:
        interval = reading(value)
        lo = max(interval.lo, Fraction(0))
        return monotone_range(tail, Interval(lo, max(interval.hi, lo)))

    return method


def _normal_tail(x: float) -> float:
    return float(norm.sf(x))


@notes_opposite_direction
def check_z_or_q(
    *,
    z: Reported | None = None,
    q: Reported | None = None,
    df: int | None = None,
    p: ReportedP | None = None,
    sidedness: str | None = None,
) -> ZOrQResult:
    """Does the reported `p` follow from `z`, or from `q` with `df` degrees
    of freedom?

    Give either `z` or `q` (with `df`), as printed. Z is tried two-sided
    and one-sided in the data's direction, unless `sidedness` ("two-sided",
    "one-sided", "greater", "less": the direction is set only by a Z
    printed with a minus sign) says which; with nothing entered, a p that fits only one-sided
    carries the note `one-sided-not-stated`. Q is read as the upper tail of
    chi-squared(df). Each printed value is read as the interval it could
    have been rounded from, and `p` as the claim it makes ("= .032",
    "< .001", "= .000", "n.s.", ...). INFEASIBLE only if no reading fits
    under any accepted rounding; UNUSUAL_ROUNDING if one fits only when a
    value was truncated; NOT_CHECKABLE when no statistic or no p is given,
    or the p claim allows every p. Both `z` and `q`, `q` without `df`,
    `df` with `z`, a df below 1, a negative Q, a percent statistic, or a
    sidedness other than "two-sided" with `q` is an input error.

    Implements Heathers (2025) §4.2.7, Other recalculable statistics.
    """
    experimental = REGISTRY[NAME].experimental
    if z is not None and q is not None:
        raise InputError("give either a Z or a Q statistic, not both")
    if z is not None:
        if df is not None:
            raise InputError("a Z statistic has no df; give df only with Q")
        _not_percent("Z", z)
    sidedness = check_sidedness(
        sidedness,
        allowed=(TWO_SIDED,) if q is not None else SIDEDNESS,
        why="Q is read as the upper tail of chi-squared, which has no direction",
    )
    if q is not None:
        if df is None:
            raise InputError("a Q statistic needs its df (degrees of freedom)")
        _not_percent("Q", q)
        if q.conventional().hi < 0:
            raise InputError(f"a Q statistic cannot be negative (got {q.text!r})")
    if df is not None:
        if isinstance(df, bool) or not isinstance(df, int):
            raise InputError(f"df must be a whole number, got {df!r}")
        if df < 1:
            raise InputError(f"df is a degrees-of-freedom count and must be at least 1, got {df}")

    missing = None
    if z is None and q is None:
        missing = "No Z or Q statistic was given, so nothing is tested."
    elif p is None:
        missing = "No p-value was given, so nothing is tested."
    elif p.conventional() == Interval(Fraction(0), Fraction(1)):
        missing = f"The p-value {p.text!r} allows every p from 0 to 1, so nothing is tested."
    if missing is not None:
        return ZOrQResult(tier=Tier.NOT_CHECKABLE, experimental=experimental, explanation=missing)
    assert p is not None

    methods: dict[str, Method]
    inputs: tuple[str, ...]
    tail_of = {}
    if z is not None:
        printed = z

        def z_method(tail: Tail) -> Method:
            def method(reading: Reading) -> Range:
                i = reading(printed)
                signed = Range(float(i.lo), float(i.hi))
                if printed.is_negative:  # a minus sign gives the direction
                    return p_range(tail, signed, [_normal_tail])
                # Without one, Z may be printed as |Z|: either sign.
                a = abs_range(signed)
                return p_range(tail, [a, Range(-a.hi, -a.lo)], [_normal_tail])

            return method

        tail_of = {f"Z {tail.value}": tail for tail in tails(sidedness)}
        methods = {name: z_method(tail) for name, tail in tail_of.items()}
        statistic, inputs = f"Z = {z.text}", ("z", "p")
    else:
        assert q is not None and df is not None
        methods = {Q_METHOD: _tail_range(q, lambda x: float(chi2_distribution.sf(x, df)))}
        statistic, inputs = f"Q({df}) = {q.text}", ("q", "df", "p")

    comparison = compare(p, methods)
    # Each reading's own range: the two Z ranges do not touch, so one span
    # over both would show p values that neither reading gives.
    if z is not None:
        gives = ", ".join(f"{m.recomputed} {tail_of[m.method].value}" for m in comparison.methods_tried)
    else:
        gives = comparison.recomputed
    stated = (
        f"{statistic} gives p from {gives}; "
        f"the reported p {p.text!r} claims {comparison.reported_interval}"
    )
    explanation = {
        Tier.FEASIBLE: f"{stated}: they meet.",
        Tier.UNUSUAL_ROUNDING: f"{stated}: they meet only if the statistic or p was truncated instead of rounded.",
        Tier.INFEASIBLE: f"{stated}: they do not meet under any conventional rounding or truncation.",
    }[comparison.tier]
    return ZOrQResult(
        tier=comparison.tier,
        inputs_tested=inputs,
        experimental=experimental,
        explanation=explanation,
        notes=one_sided_note(sidedness, comparison.tier, **fits_by_tail(comparison.matched, tail_of)),
        **comparison.evidence(),
    )
