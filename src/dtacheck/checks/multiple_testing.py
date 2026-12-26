"""Multiple-testing consistency (catalogue check A2).

Question answered: can a family of raw p-values and the adjusted values a
paper prints for them both be true? Two things are asked:

1. **Adjusted at least raw.** Every common adjustment (Bonferroni, Holm,
   Hochberg, Benjamini-Hochberg, Benjamini-Yekutieli) only raises a p, so
   an adjusted value below its raw value is impossible. A pair is flagged
   only if every value the adjusted claim allows is below every value the
   raw claim allows. Always tested.

2. **Benjamini-Hochberg recomputation.** Tested only when the user declares
   the adjusted values are BH over exactly these tests: Bonferroni, Holm or
   Storey's q-values are honestly different, and in a family shown only in
   part the other tests change the ranks. BH is R's
   `p.adjust(method = "BH")`: with the m raw values in increasing order,

       adjusted p_(i) = min over j >= i of min(1, m p_(j) / j).

   Written without sorting, test k's adjusted value is the least
   min(1, m t / #{raw values <= t}) over the raw values t >= p_k. Raising
   any raw value shrinks every count and the set of t, so each adjusted
   value rises with every raw value; it is also continuous. Over the raw
   values' intervals it therefore runs from BH of every lower end to BH of
   every upper end, every value between reached. A value is flagged only
   if that range misses its own claim.

A DTA addition, not in the book: the book's "Q-value (pFDR)" gloss in
§4.2.7 names a quantity that needs every p of the family (docs/book-errata.md,
entry 10), which is this check. No distribution function is involved, so
the arithmetic is exact; claims are read by `dtacheck.reported.ReportedP`
("= .032", "< .001", "= .000", "n.s."), with ends treated as closed, which
leans towards feasibility.

**What is not tested.** Each adjusted value is compared with its own range.
A family whose values fit one at a time but not under any one set of raw
values (e.g. adjusted values out of the raw values' order) is not flagged.

This module is pure: no I/O, no LLM.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal, localcontext
from fractions import Fraction
from typing import Callable, Sequence

from dtacheck.errors import InputError
from dtacheck.recompute import Fit
from dtacheck.registry import REGISTRY
from dtacheck.reported import ANY_ROUNDING, Interval, ReportedP, unusual_text
from dtacheck.result import CheckResult, Tier

__all__ = ["BHValue", "MultipleTestingResult", "check_multiple_testing"]

NAME = "multiple-testing"
_SHOWN_DIGITS = 4  # significant digits of a recomputed bound in the evidence
_EVERY_P = Interval(Fraction(0), Fraction(1))

ClaimReading = Callable[[ReportedP], Interval]


@dataclass(frozen=True)
class BHValue:
    """One test's BH recomputation: the adjusted values its raw value and
    the others' allow (under conventional rounding), against the claim."""

    test: int  # position in the entered order, from 1
    raw: str
    recomputed: str
    reported: str
    fit: Fit

    def __str__(self) -> str:
        return (
            f"test {self.test}: raw {self.raw}, BH {self.recomputed}, "
            f"reported {self.reported} (fits: {self.fit.value})"
        )


@dataclass(kw_only=True)
class MultipleTestingResult(CheckResult):
    below_raw: tuple[str, ...] = ()  # pairs whose adjusted value is below the raw one
    bh_values: tuple[BHValue, ...] = ()  # per test; empty when BH is not declared


def _bh(raw: Sequence[Fraction]) -> list[Fraction]:
    """Benjamini-Hochberg adjusted values, in the order given, exactly."""
    m = len(raw)
    order = sorted(range(m), key=lambda i: raw[i])
    adjusted = [Fraction(0)] * m
    running = Fraction(1)
    for rank in range(m, 0, -1):
        i = order[rank - 1]
        running = min(running, m * raw[i] / rank)
        adjusted[i] = running
    return adjusted


def _bound(x: Fraction, rounding: str) -> str:
    """x to a few significant digits, rounded towards `rounding`, exactly."""
    if x == 0:
        return "0"
    with localcontext() as ctx:
        ctx.prec, ctx.rounding = 50, rounding
        d = Decimal(x.numerator) / Decimal(x.denominator)
        q = d.quantize(Decimal(1).scaleb(d.adjusted() - _SHOWN_DIGITS + 1))
    return f"{q.normalize():f}"


def _range_text(lo: Fraction, hi: Fraction) -> str:
    """Shown rounded outwards, so the shown range holds the true one."""
    return f"{_bound(lo, ROUND_FLOOR)} to {_bound(hi, ROUND_CEILING)}"


def _meets(lo: Fraction, hi: Fraction, claim: Interval) -> bool:
    return lo <= claim.hi and claim.lo <= hi


def _worst(fits: Sequence[Fit]) -> Fit:
    return Fit.NONE if Fit.NONE in fits else Fit.UNUSUAL if Fit.UNUSUAL in fits else Fit.ROUNDED


def _tests(numbers: Sequence[int]) -> str:
    return ("test " if len(numbers) == 1 else "tests ") + ", ".join(map(str, numbers))


def _below_raw(raw: ReportedP, adjusted: ReportedP) -> Fit:
    """Can the adjusted value be at least the raw one?"""
    if adjusted.conventional().hi >= raw.conventional().lo:
        return Fit.ROUNDED
    if adjusted.unusual().hi >= raw.unusual().lo:
        return Fit.UNUSUAL
    return Fit.NONE


def _bh_ranges(raw: Sequence[ReportedP], read: ClaimReading) -> list[tuple[Fraction, Fraction]]:
    claims = [read(p) for p in raw]
    return list(zip(_bh([c.lo for c in claims]), _bh([c.hi for c in claims])))


def _bh_fits(raw: Sequence[ReportedP], adjusted: Sequence[ReportedP]) -> list[BHValue]:
    conventional = _bh_ranges(raw, ReportedP.conventional)
    unusual = _bh_ranges(raw, ReportedP.unusual)
    values = []
    for i, (p, q) in enumerate(zip(raw, adjusted)):
        lo, hi = conventional[i]
        if _meets(lo, hi, q.conventional()):
            fit = Fit.ROUNDED
        elif _meets(*unusual[i], q.unusual()):
            fit = Fit.UNUSUAL
        else:
            fit = Fit.NONE
        shown = _range_text(lo, hi)
        if fit is Fit.UNUSUAL:
            shown += f" (truncated or rounded twice: {_range_text(*unusual[i])})"
        values.append(BHValue(i + 1, p.text.strip(), shown, q.text.strip(), fit))
    return values


_TIER = {Fit.ROUNDED: Tier.FEASIBLE, Fit.UNUSUAL: Tier.UNUSUAL_ROUNDING, Fit.NONE: Tier.INFEASIBLE}


def check_multiple_testing(
    *,
    raw: Sequence[ReportedP],
    adjusted: Sequence[ReportedP],
    benjamini_hochberg: bool = False,
) -> MultipleTestingResult:
    """Can the `adjusted` p-values (as printed, one per raw p, in the same
    order) follow from the `raw` ones?

    Every adjusted value must be able to be at least its raw value. With
    `benjamini_hochberg` declared (the adjusted values are BH over exactly
    these tests, the whole family), a BH recomputation over the raw values'
    intervals must also reach each reported adjusted value. INFEASIBLE only
    if some pair or value fails under every accepted rounding;
    UNUSUAL_ROUNDING if one fits only when a value was truncated or rounded twice;
    NOT_CHECKABLE with fewer than two tests, when every adjusted (or
    every raw) value allows every p, or, without the declaration, when
    every raw value may be 0. Lists of different lengths are an
    input error.

    Catalogue A2, a DTA addition (not in Heathers 2025).
    """
    experimental = REGISTRY[NAME].experimental
    raw, adjusted = list(raw), list(adjusted)
    if len(raw) != len(adjusted):
        raise InputError(
            f"{len(raw)} raw p-values but {len(adjusted)} adjusted values; "
            "give one adjusted value per raw p-value, in the same order"
        )
    missing = None
    if len(raw) < 2:
        missing = "A multiple-testing correction needs at least two tests; with fewer, nothing is tested."
    elif all(q.conventional() == _EVERY_P for q in adjusted):
        missing = "Every adjusted value allows every p from 0 to 1, so nothing is tested."
    elif all(p.conventional() == _EVERY_P for p in raw):
        missing = "Every raw value allows every p from 0 to 1, so nothing is tested."
    elif not benjamini_hochberg and all(p.conventional().lo == 0 for p in raw):
        missing = (
            "Every raw value may be 0, so any adjusted value can be at least it; nothing is tested "
            "(Benjamini-Hochberg is tested only when declared)."
        )
    if missing is not None:
        return MultipleTestingResult(tier=Tier.NOT_CHECKABLE, experimental=experimental, explanation=missing)

    order_fits = [_below_raw(p, q) for p, q in zip(raw, adjusted)]
    below_raw = tuple(
        f"test {i}: adjusted {q.text.strip()} is below raw {p.text.strip()}"
        + (" unless truncated or rounded twice" if fit is Fit.UNUSUAL else "")
        for i, (p, q, fit) in enumerate(zip(raw, adjusted, order_fits), start=1)
        if fit is not Fit.ROUNDED
    )
    order_fit = _worst(order_fits)
    order_how = unusual_text(lambda read: all(read(q).hi >= read(p).lo for p, q in zip(raw, adjusted)))
    sentences = [{
        Fit.ROUNDED: "Every adjusted value can be at least its raw value.",
        Fit.UNUSUAL: (
            f"An adjusted value is below its raw value unless a value was {order_how} "
            f"({_tests([i for i, f in enumerate(order_fits, 1) if f is Fit.UNUSUAL])})."
        ),
        Fit.NONE: (
            "An adjusted value is below its raw value under any rounding "
            f"({_tests([i for i, f in enumerate(order_fits, 1) if f is Fit.NONE])}); "
            "no adjustment lowers a p."
        ),
    }[order_fit]]

    bh_values: tuple[BHValue, ...] = ()
    fit = order_fit
    if benjamini_hochberg:
        bh_values = tuple(_bh_fits(raw, adjusted))
        bh_fit = _worst([v.fit for v in bh_values])
        failing = [v.test for v in bh_values if v.fit is bh_fit]
        bh_how = unusual_text(lambda read: all(_meets(*r, read(q)) for r, q in zip(_bh_ranges(raw, read), adjusted)))
        sentences.append({
            Fit.ROUNDED: "A Benjamini-Hochberg recomputation from the raw values reaches every reported adjusted value.",
            Fit.UNUSUAL: (
                "A Benjamini-Hochberg recomputation from the raw values reaches the reported adjusted "
                f"values only if a value was {bh_how} ({_tests(failing)})."
            ),
            Fit.NONE: (
                "A Benjamini-Hochberg recomputation from the raw values does not reach the reported "
                f"adjusted values of {_tests(failing)} under {ANY_ROUNDING}."
            ),
        }[bh_fit])
        fit = _worst([order_fit, bh_fit])
    else:
        sentences.append(
            "Benjamini-Hochberg was not tested: declare that the adjusted values are BH over exactly "
            "these tests to test it."
        )
    return MultipleTestingResult(
        tier=_TIER[fit],
        inputs_tested=("raw", "adjusted"),
        experimental=experimental,
        explanation=" ".join(sentences),
        below_raw=below_raw,
        bh_values=bh_values,
    )
