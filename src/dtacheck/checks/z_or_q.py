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

**When the p is tested** (`dtacheck.ordinary_p`, ADR 0021). Only if it is
declared the ordinary p of the statistic (`ordinary_p`). Otherwise the result
is NOT_CHECKABLE, and a note says whether p fits the ordinary p, only another
method (Bonferroni; an exact p of a rank test or of
Cochran's Q cannot be recomputed from its statistic), or none.

This module is pure: no I/O, no LLM.
"""

from __future__ import annotations

from fractions import Fraction

from dataclasses import dataclass

from scipy.stats import chi2 as chi2_distribution
from scipy.stats import norm

from dtacheck.errors import InputError, whole_number
from dtacheck.ordinary_p import judged
from dtacheck.recompute import (
    ALPHA, STALT_K, Method, PSettings, RecomputationResult, compare, untested_p,
    upper_tail,
)
from dtacheck.registry import REGISTRY
from dtacheck.reported import Reported, ReportedP
from dtacheck.result import Tier
from dtacheck.sidedness import notes_opposite_direction, SIDEDNESS, TWO_SIDED, check_sidedness, one_sided_note, printed_p_method, readings_text, tails

__all__ = ["ZOrQResult", "check_z_or_q"]

NAME = "z-or-q"
Q_METHOD = "Q upper tail"


@dataclass(kw_only=True)
class ZOrQResult(RecomputationResult):
    pass


def _not_percent(name: str, value: Reported) -> None:
    if value.is_percent:
        raise InputError(f"a {name} statistic is not a percent (got {value.text!r})")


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
    ordinary_p: bool = False,
    stalt_k: int = STALT_K, alpha: Fraction | float | str = ALPHA,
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
    value was truncated or rounded twice; NOT_CHECKABLE when no statistic or no
    p is given, or the p claim allows every p. Both `z` and `q`, `q` without
    `df`, `df` with `z`, a df below 1, a negative Q, a percent statistic, or a
    sidedness other than "two-sided" with `q` is an input error.

    `ordinary_p` declares that p is the statistic's ordinary p (not exact,
    corrected or adjusted). Without it p is not tested: NOT_CHECKABLE, with a
    note that says what p fits (`dtacheck.ordinary_p`).

    Implements Heathers (2025) §4.2.7, Other recalculable statistics.
    """
    experimental = REGISTRY[NAME].experimental
    settings = PSettings.checked(stalt_k, alpha)
    p = settings.read(p)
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
        whole_number(df, "df", minimum=1, what="a degrees-of-freedom count")

    missing = "No Z or Q statistic was given, so nothing is tested." if z is None and q is None else untested_p(p)
    if missing is not None:
        return ZOrQResult(tier=Tier.NOT_CHECKABLE, experimental=experimental, explanation=missing)
    assert p is not None

    methods: dict[str, Method]
    inputs: tuple[str, ...]
    tail_of = {}
    if z is not None:
        # A minus sign gives the direction; without one, Z may be |Z|.
        tail_of = {f"Z {tail.value}": tail for tail in tails(sidedness)}
        methods = {name: printed_p_method(z, tail, [_normal_tail]) for name, tail in tail_of.items()}
        statistic, inputs = f"Z = {z.text}", ("z", "p")
    else:
        assert q is not None and df is not None
        methods = {Q_METHOD: upper_tail(q, lambda x: float(chi2_distribution.sf(x, df)))}
        statistic, inputs = f"Q({df}) = {q.text}", ("q", "df", "p")

    comparison = compare(p, methods)
    gives = readings_text(comparison.methods_tried, tail_of) if z is not None else comparison.recomputed
    stated = (
        f"{statistic} gives p from {gives}; "
        f"the reported p {p.text!r} claims {comparison.reported_interval}"
    )
    return ZOrQResult(experimental=experimental, **judged(
        p=p, methods=methods, comparison=comparison, declared=ordinary_p, inputs=inputs, stated=stated,
        values="the statistic or p", settings=settings, notes=one_sided_note(sidedness, comparison.methods_tried, tail_of),
    ))
