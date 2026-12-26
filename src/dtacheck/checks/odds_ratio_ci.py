"""Odds-ratio confidence-interval symmetry (catalogue check #14, second part).

Question answered: is a printed confidence interval symmetric around its
estimate on the scale the model was fitted on?

Catalogue #14 cites Heathers (2025) §4.2.6, "Checking regression
statistics". The book does not discuss odds ratios; this check extends
that section to the logistic models of multivariable diagnostic papers,
where mixed odds-ratio and log-odds-ratio reporting is a known trap.

A Wald CI is estimate ± z SE on the fitted scale. For a logistic model
that is the log scale, so the printed odds ratio is the geometric midpoint
of its limits, whatever the confidence level:

    odds ratio:  ln OR = (ln lower + ln upper) / 2,  i.e.  OR = sqrt(lower × upper)
    log scale:   B = (lower + upper) / 2   (B and its CI printed on the log scale)

Both readings are tried and the result is flagged only if neither fits,
so a paper that mixes OR and B rows is never flagged for that. A row that
prints the OR with a log-scale CI (or B with an exponentiated one) is
flagged: its CI does not belong to its estimate. The odds-ratio reading
is tried only when no value is printed negative.

**Only a declared Wald CI is checked.** Profile-likelihood CIs (R's
`confint` on a `glm`), exact CIs and mid-p CIs
are not symmetric on the log scale, and an honest one would be flagged. So
the user declares the CI is Wald (`wald`), as the percentage-sum check
asks for mutual exclusivity; without the declaration the check returns
NOT_CHECKABLE. A flag says which declaration it rests on.

**Rounded inputs.** Each printed value stands for its rounding interval
(`dtacheck.recompute`). Both midpoints rise with each limit, so the
midpoint ranges from the low ends of the limits to their high ends, and is
compared with the interval the estimate claims. A limit that rounds to 0
is read as at least 0 under the odds-ratio reading.

This module is pure: no I/O, no LLM.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction

from dtacheck.errors import InputError
from dtacheck.recompute import Method, Range, Reading, RecomputationResult, compare
from dtacheck.registry import REGISTRY
from dtacheck.reported import ANY_ROUNDING, Reported
from dtacheck.result import Tier

__all__ = ["OddsRatioCIResult", "check_odds_ratio_ci"]

NAME = "odds-ratio-ci"
OR_READING = "odds ratio: sqrt(lower × upper)"
LOG_READING = "log scale: (lower + upper) / 2"
_NOT_WALD = (
    "This rests on the declaration that the CI is Wald; a profile-likelihood "
    "(R's confint on a glm), exact or mid-p CI is not symmetric, so check which CI the paper reports."
)


@dataclass(kw_only=True)
class OddsRatioCIResult(RecomputationResult):
    pass


def _geometric(lower: Reported, upper: Reported) -> Method:
    def method(reading: Reading) -> Range:
        lo, hi = reading(lower), reading(upper)
        zero = Fraction(0)
        return Range(
            math.sqrt(float(max(lo.lo, zero) * max(hi.lo, zero))),
            math.sqrt(float(lo.hi * hi.hi)),
        )

    return method


def _arithmetic(lower: Reported, upper: Reported) -> Method:
    def method(reading: Reading) -> Range:
        lo, hi = reading(lower), reading(upper)
        return Range(float((lo.lo + hi.lo) / 2), float((lo.hi + hi.hi) / 2))

    return method


def check_odds_ratio_ci(
    *,
    estimate: Reported | None = None,
    lower: Reported | None = None,
    upper: Reported | None = None,
    wald: bool = False,
) -> OddsRatioCIResult:
    """Is the CI from `lower` to `upper` symmetric around `estimate`: on the
    log scale for an odds ratio, or on the printed scale for B (the log
    odds ratio)?

    `wald` declares that the CI is a Wald CI (estimate ± z SE on the
    model's scale). Only a Wald CI is symmetric, so without the declaration
    the check returns NOT_CHECKABLE: it never guesses which CI a paper
    used.

    Every value is read as the interval it could have been rounded from.
    INFEASIBLE only if neither reading fits under any accepted rounding;
    UNUSUAL_ROUNDING if one fits only when a value was truncated or rounded twice;
    NOT_CHECKABLE unless the CI is declared Wald and the estimate and both
    limits are given. A lower
    limit printed above the upper one, or a percent value, is an input
    error.

    Extends Heathers (2025) §4.2.6, Checking regression statistics.
    """
    experimental = REGISTRY[NAME].experimental
    given = {"estimate": estimate, "lower": lower, "upper": upper}
    for name, value in given.items():
        if value is not None and value.is_percent:
            raise InputError(f"{name} is not a percent here (got {value.text!r})")
    if lower is not None and upper is not None and lower.exact().lo > upper.exact().lo:
        raise InputError(f"the lower limit {lower.text!r} is above the upper limit {upper.text!r}")
    if not wald:
        return OddsRatioCIResult(
            tier=Tier.NOT_CHECKABLE,
            experimental=experimental,
            explanation=(
                "The CI was not declared a Wald CI. Only a Wald CI is symmetric; a profile-likelihood "
                "(R's confint on a glm), exact or mid-p CI is not, so nothing is tested."
            ),
        )
    if estimate is None or lower is None or upper is None:
        missing = ", ".join(name for name, value in given.items() if value is None)
        return OddsRatioCIResult(
            tier=Tier.NOT_CHECKABLE,
            experimental=experimental,
            explanation=f"The symmetry of a CI needs the estimate and both limits; missing: {missing}.",
        )
    methods: dict[str, Method] = {}
    if not any(v.is_negative for v in (estimate, lower, upper)):
        methods[OR_READING] = _geometric(lower, upper)
    methods[LOG_READING] = _arithmetic(lower, upper)
    comparison = compare(estimate, methods)

    stated = (
        f"The midpoint of the CI {lower.text} to {upper.text}, over both readings, is {comparison.recomputed}; "
        f"the estimate {estimate.text} claims {comparison.reported_interval}"
    )
    names = ", ".join(m.method for m in comparison.methods_tried)
    explanation = {
        Tier.FEASIBLE: f"{stated}. Reproduced by: {', '.join(comparison.matched)}.",
        Tier.UNUSUAL_ROUNDING: (
            f"{stated}. Reproduced only if a value was {comparison.how_rounded}, "
            f"by: {', '.join(comparison.matched)}."
        ),
        Tier.INFEASIBLE: (
            f"{stated}. Neither reading ({names}) puts the estimate at the midpoint "
            f"under {ANY_ROUNDING}. {_NOT_WALD}"
        ),
    }[comparison.tier]
    return OddsRatioCIResult(
        tier=comparison.tier,
        inputs_tested=("estimate", "lower", "upper", "wald"),
        experimental=experimental,
        explanation=explanation,
        **comparison.evidence(),
    )
