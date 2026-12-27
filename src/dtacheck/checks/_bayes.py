"""PPV and NPV by Bayes' rule, over ranges of their inputs.

With sensitivity se, specificity sp and prevalence P:

    PPV = se P / (se P + (1 - sp)(1 - P))
    NPV = sp (1 - P) / (sp (1 - P) + (1 - se) P)

NPV is PPV with se and sp exchanged and 1 - P for P. In odds, odds(PPV) =
se / (1 - sp) x odds(P) and odds(NPV) = sp / (1 - se) / odds(P), so whatever
P is, odds(PPV) x odds(NPV) is the diagnostic odds ratio.

Every value here is a `Span`: a closed range within [0, 1]. Each function is
monotone in every input, so its range comes from the corners. Where a corner
is 0/0, the range is widened to the end of the scale, never narrowed.
Exact rational arithmetic.
"""

from __future__ import annotations

from fractions import Fraction

from dtacheck.reported import Interval

__all__ = ["Span", "WHOLE", "implied_prevalence", "npv_range", "ppv_range", "share_a_prevalence", "within_scale"]

Span = tuple[Fraction, Fraction]
WHOLE: Span = (Fraction(0), Fraction(1))


def within_scale(interval: Interval) -> Span | None:
    """The part of a printed value's interval that a proportion can take."""
    lo, hi = max(interval.lo, WHOLE[0]), min(interval.hi, WHOLE[1])
    return (lo, hi) if interval.meets(*WHOLE) else None


def _complement(x: Span) -> Span:
    return 1 - x[1], 1 - x[0]


def _share(part: Fraction, rest: Fraction, if_undefined: int) -> Fraction:
    return part / (part + rest) if part + rest else Fraction(if_undefined)


def ppv_range(se: Span, sp: Span, prevalence: Span) -> Span:
    """Rises with se, sp and the prevalence."""
    lo, hi = (
        _share(se[i] * prevalence[i], (1 - sp[i]) * (1 - prevalence[i]), i) for i in (0, 1)
    )
    return lo, hi


def npv_range(se: Span, sp: Span, prevalence: Span) -> Span:
    return ppv_range(sp, se, _complement(prevalence))


def share_a_prevalence(ppv: Span, npv: Span, se: Span, sp: Span) -> bool:
    """Whether some prevalence, se and sp give both values: the ranges of
    odds(PPV) x odds(NPV) and of the diagnostic odds ratio overlap. Multiplied
    out, so that infinite odds need no special case; 0 x infinity passes."""
    def at_most(a: Fraction, b: Fraction, c: Fraction, d: Fraction) -> bool:
        """odds(a) x odds(b) <= odds(c) x odds(d)"""
        return a * b * (1 - c) * (1 - d) <= c * d * (1 - a) * (1 - b)

    return at_most(ppv[0], npv[0], se[1], sp[1]) and at_most(se[0], sp[0], ppv[1], npv[1])


def implied_prevalence(name: str, value: Span, se: Span, sp: Span) -> Span:
    """The prevalences at which `value` is the PPV or the NPV (`name`)."""
    if name == "npv":
        return _complement(implied_prevalence("ppv", value, sp, se))
    lo, hi = (
        _share(value[i] * (1 - sp[1 - i]), (1 - value[i]) * se[1 - i], i) for i in (0, 1)
    )
    return lo, hi
