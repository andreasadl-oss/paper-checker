"""GRIMMER: can an SD of integer data take the reported value? (catalogue check #8)

Implements Heathers (2025) §4.6, GRIMMER: Anaya's test, in the derivation
by Allard (2018) that the book uses. Each participant's score is s_i / k,
with s_i a whole number (the sum of their k integer-scored items; k = 1
for a single item or a sum score). With S = Σ s_i and Q = Σ s_i², the
sample mean and SD (n - 1 in the denominator) satisfy

    mean = S / (n k),    (n - 1) k² SD² = Q - S² / n,

so the printed mean and SD are possible only if

1. S is a whole number whose S/(n k) rounds to the printed mean (GRIM,
   the arithmetic `check_grim` uses);
2. some whole number Q puts the SD in the printed SD's rounding interval;
3. that Q has the parity of S (s² and s are both odd or both even);
4. n whole numbers with sum S can have that Q: at least the least one,
   from numbers as equal as possible, and for n <= 4 one they actually
   reach (two numbers with sum S have Q exactly when 2Q - S² is a square;
   three are searched exactly; four have it unless 4Q - S² is
   4^a (8b + 7), by Legendre's three-square theorem; from five numbers on,
   every Q at or above the least with the parity of S occurs).

1-3 are the book's and Allard's tests; 4 follows R `scrutiny` 1.0.0, which
added it. Every S the printed mean allows is tried (whether one admits the
SD depends only on S mod n, so at most n are worked through).

The book and `scrutiny` assume the sample SD. Some software divides by n by
default (Excel's STDEV.P, NumPy), so that population SD, n in place of
n - 1 in the formula above, is tried too, and only an SD impossible with
both is flagged (issue #81; `check_debit` does the same). One that fits only
with n carries the note `fits-population-sd` (ADR 0013).

Printed values stand for closed intervals, so exact halves fit whichever
way they were rounded. FEASIBLE if some S and Q fit with both values
rounded; UNUSUAL_ROUNDING if they fit only when the mean or the SD (or
both) was truncated or rounded twice; else INFEASIBLE. At each step n - 1
is tried first, then n, so an SD that fits as rounded with n is FEASIBLE
even if with n - 1 it would fit truncated.

What can fail (ADR 0012): the mean, unless n × items >= 10^decimals (as in
GRIM); the SD, unless it and every SD printed to the same decimals above it
fit whatever sum the mean allows. That holds when the SD's interval for Q
lies above the least Q for every S and is long enough to hold a reachable
Q: 2 for n >= 5, 4 for n = 4; for n = 2 in SD terms; never for n = 3 (see
`_Scores.sd_cannot_fail`). It is asked for the denominator n, whose
intervals for Q are the longer. If neither can fail, the result is
NOT_CHECKABLE; if only the SD cannot, only the mean is tested.

GRIMMER is valid only for integer data, so, like GRIM, it runs only when
the user declares the data integer-valued.

This module is pure: no I/O, no LLM, exact rational arithmetic throughout.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from fractions import Fraction
from math import ceil, floor, isqrt
from typing import Iterator

from dtacheck.checks._grim import PrintedGrain
from dtacheck.display import root_text, shown_decimals
from dtacheck.errors import InputError, whole_number
from dtacheck.registry import REGISTRY
from dtacheck.reported import ANY_ROUNDING, Interval, Reported, unusual_text
from dtacheck.result import CheckResult, Note, Tier

__all__ = ["GrimmerResult", "check_grimmer"]

NAME = "grimmer"
_WITNESSES_KEPT = 10
_N_WITHOUT_GAPS = 5  # from this n on, the least Q and its parity decide
_SAMPLE, _POPULATION = "n - 1", "n"  # the SD's denominator
POPULATION_SD = "fits-population-sd"


@dataclass(kw_only=True)
class GrimmerResult(CheckResult):
    reported_mean: str = ""
    reported_sd: str = ""
    # The step between achievable means, 1/(n * items).
    granularity: str = ""
    # Up to ten pairs of a whole-number sum S and sum of squares Q that
    # reproduce the printed mean and SD (under the readings the tier rests
    # on), as "sum S, sum of squares Q: SD (n - 1) ≈ x", the SD's
    # denominator in parentheses. It is n only when no pair fits with n - 1.
    witnesses: tuple[str, ...] = ()
    # The achievable SDs nearest at or below and at or above the printed
    # one, over the sums the mean allows and both denominators, in the same form.
    nearest_sd_below: str = ""
    nearest_sd_above: str = ""


def check_grimmer(
    *, mean: Reported, sd: Reported, n: int, items: int = 1, integer_data: bool = False
) -> GrimmerResult:
    """Can n participants' scores on an integer-scored scale have this mean and SD?

    `mean` and `sd` are as printed (the SD with either denominator,
    n - 1 or n: both are tried); `n` is the number of participants; `items` the number of
    integer-scored items averaged into each participant's score (1 for a
    sum score or a single item). `integer_data` declares that every
    response is a whole number; without it nothing is tested
    (NOT_CHECKABLE), so GRIMMER is never applied to age, BMI or lab values.

    INFEASIBLE if no whole-number data give a mean and SD that round
    (once or twice) or truncate to the printed ones (this includes a mean that
    fails GRIM);
    UNUSUAL_ROUNDING if some fit only when a value was truncated or rounded twice;
    either with the note `fits-population-sd` if the SD fits only with the
    denominator n;
    NOT_CHECKABLE without the declaration, or when neither the mean nor the
    SD could have failed at the printed precision. n below 2, items below
    1, a negative SD, or a value printed as a percentage are input errors.

    Implements Heathers (2025) §4.6, GRIMMER.
    """
    experimental = REGISTRY[NAME].experimental
    n = whole_number(n, "n", minimum=2, why="for an SD")
    items = whole_number(items, "items", minimum=1)
    for name, value in (("mean", mean), ("sd", sd)):
        if value.is_percent:
            raise InputError(
                f"{name} {value.text!r} is a percentage; GRIMMER tests the mean and SD of "
                "integer scores, so enter them as printed without percent"
            )
    if sd.is_negative:
        raise InputError(f"sd {sd.text!r} is negative; an SD is never below 0")
    if not integer_data:
        return GrimmerResult(
            tier=Tier.NOT_CHECKABLE,
            experimental=experimental,
            explanation=(
                "GRIMMER is only valid for integer-valued data (e.g. questionnaire items "
                "scored in whole numbers), never for age, BMI or lab values; declare "
                "integer data to run it. Nothing was tested."
            ),
        )

    sample = _Scores(n, items, _SAMPLE)
    population = replace(sample, denominator=_POPULATION)
    grain = PrintedGrain.of(mean)
    rounded_sums = grain.fitting(grain.conventional, sample.n_values)
    either_sums = grain.fitting(grain.unusual, sample.n_values)
    sd_rounded, sd_either = _non_negative(sd.conventional()), _non_negative(sd.unusual())

    for tier, sums, sds, data in (
        (Tier.FEASIBLE, rounded_sums, sd_rounded, sample),
        (Tier.FEASIBLE, rounded_sums, sd_rounded, population),
        (Tier.UNUSUAL_ROUNDING, either_sums, sd_either, sample),
        (Tier.UNUSUAL_ROUNDING, either_sums, sd_either, population),
    ):
        fits = data.fits(sums, sds)
        if fits:
            break
    else:
        tier = Tier.INFEASIBLE
    notes: tuple[Note, ...] = ()
    if fits and data is population:
        sample_unusual = tier is Tier.FEASIBLE and sample.fits(either_sums, sd_either)
        notes = (_population_note(bool(sample_unusual)),)
    mean_testable = grain.fit(sample.n_values).tier is not Tier.NOT_CHECKABLE
    sd_testable = not population.sd_cannot_fail(rounded_sums, sd_rounded)
    if not mean_testable and not sd_testable:
        tier = Tier.NOT_CHECKABLE

    decimals = shown_decimals(sd)

    def shown(scores: _Scores, s: int, q: int) -> str:
        root = root_text(scores.variance(s, q), decimals)
        return f"sum {s}, sum of squares {q}: SD ({scores.denominator}) {root}"

    below, above = _nearest((sample, population), rounded_sums or either_sums, sd.exact().lo)
    grain_text = f"n × items = {n} × {items} = {sample.n_values}" if items > 1 else f"n = {n}"
    printed = f"a mean of {mean.text} and an SD of {sd.text}"
    sd_free = (
        f"every SD printed to {sd.decimals} decimal(s) from {sd.text} up is possible with this "
        "mean, with the SD's denominator n - 1 or n (its rounding interval always holds a reachable "
        "sum of squares of either parity)"
    )
    if tier is Tier.NOT_CHECKABLE:
        explanation = (
            f"With {grain_text}, every mean printed to {mean.decimals} decimal(s) is possible, and "
            f"{sd_free}. Nothing was tested."
        )
    elif not either_sums:
        explanation = (
            f"With {grain_text}, the mean {mean.text} fails GRIM: no whole-number sum gives that "
            f"mean under {ANY_ROUNDING}, so no SD can fit (see grim for the nearest means)."
        )
    else:
        how = unusual_text(
            lambda reading: bool(data.fits(grain.fitting(reading(mean), data.n_values), _non_negative(reading(sd))))
        ) if tier is Tier.UNUSUAL_ROUNDING else ""
        explanation = {
            Tier.FEASIBLE: f"With {grain_text}, whole-number data can give {printed}.",
            Tier.UNUSUAL_ROUNDING: (
                f"With {grain_text}, no whole-number data give {printed} as rounded; some fit only "
                f"if the mean or the SD was {how}."
            ),
            Tier.INFEASIBLE: (
                f"With {grain_text}, no whole-number data give {printed}, even if truncated or "
                "rounded twice: no sum of squares that whole numbers with the mean's sum can have gives the SD, "
                "with its denominator n - 1 or n."
            ),
        }[tier]
        if not sd_testable:
            explanation += f" Only the mean was tested: {sd_free}."
    if tier is Tier.NOT_CHECKABLE:
        tested: tuple[str, ...] = ()
    elif sd_testable:
        tested = ("mean", "sd", "n", "items")
    else:
        tested = ("mean", "n", "items")
    return GrimmerResult(
        tier=tier,
        inputs_tested=tested,
        notes=notes,
        experimental=experimental,
        explanation=explanation,
        reported_mean=mean.text,
        reported_sd=sd.text,
        granularity=f"1/{sample.n_values}",
        witnesses=tuple(shown(data, s, q) for s, q in fits),
        nearest_sd_below=shown(*below) if below and either_sums else "",
        nearest_sd_above=shown(*above) if above and either_sums else "",
    )


def _population_note(sample_unusual: bool) -> Note:
    aside = " (with n - 1, only if a value was truncated or rounded twice)" if sample_unusual else ""
    return Note(
        POPULATION_SD,
        f"The SD fits only as a population SD, computed with the denominator n instead of the usual n - 1{aside}. "
        "Some software does so by default (e.g. Excel's STDEV.P, NumPy). Check whether the paper says so.",
    )


@dataclass(frozen=True)
class _Scores:
    """The layout of the data, n participants' whole-number scores s_i,
    each the sum of `items` items, and the denominator of their SD."""

    n: int
    items: int
    denominator: str  # _SAMPLE or _POPULATION

    @property
    def n_values(self) -> int:
        return self.n * self.items

    @property
    def scale(self) -> int:
        """(n - 1) k² or n k²: Q - S²/n = scale × SD²."""
        return (self.n - 1 if self.denominator == _SAMPLE else self.n) * self.items**2

    def variance(self, s: int, q: int) -> Fraction:
        return Fraction(q * self.n - s * s, self.n * self.scale)

    def least(self, s: int) -> int:
        """The least Q of n whole numbers with sum s: as equal as possible."""
        return _least(self.n, s)

    def reachable(self, s: int, q: int) -> bool:
        """Can n whole numbers with sum s have sum of squares q? (q at
        least `least(s)`, with the parity of s.)"""
        if self.n >= _N_WITHOUT_GAPS:
            return True
        # Shift to deviations d from floor(s/n): sum r, sum of squares q'.
        base, r = divmod(s, self.n)
        return _reachable(self.n, r, q - 2 * base * s + self.n * base * base)

    def sums_of_squares(self, s: int, sd: Interval) -> Iterator[int]:
        """Every Q, ascending, that n whole numbers with sum s can have and
        that puts the SD in `sd`."""
        shift = Fraction(s * s, self.n)
        lo, hi = self.scale * sd.lo**2 + shift, self.scale * sd.hi**2 + shift
        first, last = ceil(lo), floor(hi)
        if first == lo and not sd.lo_closed:
            first += 1
        if last == hi and not sd.hi_closed:
            last -= 1
        first = max(first, self.least(s))
        first += (first - s) % 2
        return (q for q in range(first, last + 1, 2) if self.reachable(s, q))

    def fits(self, sums: range, sd: Interval) -> list[tuple[int, int]]:
        """Up to ten (S, Q) that fit, S from `sums`. Whether an S admits the
        SD depends only on S mod n, so a failing remainder is not retried."""
        found: list[tuple[int, int]] = []
        failed: set[int] = set()
        for s in sums:
            if s % self.n in failed:
                continue
            qs = [q for _, q in zip(range(_WITNESSES_KEPT - len(found)), self.sums_of_squares(s, sd))]
            if not qs:
                failed.add(s % self.n)
                if len(failed) == self.n:
                    break
            found += [(s, q) for q in qs]
            if len(found) >= _WITNESSES_KEPT:
                break
        return found

    def sd_cannot_fail(self, sums: range, sd: Interval) -> bool:
        """True if the SD would fit whatever S the mean allows, and so would
        every SD printed to the same decimals above it. The SD's interval
        must start at or above the least Q for every S, and be wide enough
        to hold a reachable Q wherever it lies:
        - n >= 5: a Q interval at least 2 long (Q steps by 2);
        - n = 4: at least 4 long (reachable Q of one parity are never more
          than 4 apart; checked by search up to 6,400 above the least);
        - n = 2: the SDs two numbers reach, t / √(2 scale) with t of the
          parity of S, step by 2 / √(2 scale), or half that when the mean
          allows sums of both parities; the SD interval must be at least
          that wide;
        - n = 3: never (the gaps between reachable Q keep growing).
        """
        if not sums:
            return False
        remainders = {s % self.n for s in sums[: self.n]}
        # least(s) - s²/n = r (n - r) / n for s = n·base + r
        if any(self.scale * sd.lo**2 < Fraction(r * (self.n - r), self.n) for r in remainders):
            return False
        q_length = self.scale * (sd.hi**2 - sd.lo**2)
        if self.n >= _N_WITHOUT_GAPS:
            return q_length >= 2
        if self.n == 4:
            return q_length >= 4
        if self.n == 2:
            both_parities = len({s % 2 for s in sums[:2]}) == 2
            step_squared = Fraction(1 if both_parities else 4, 2 * self.scale)
            return (sd.hi - sd.lo) ** 2 >= step_squared
        return False

    def nearest(self, sums: range, v: Fraction) -> tuple[tuple[int, int] | None, tuple[int, int] | None]:
        """The (S, Q) whose SD is nearest at or below, and at or above, `v`."""
        below: tuple[int, int] | None = None
        above: tuple[int, int] | None = None
        for s in sums[: self.n]:  # the SDs an S allows depend only on S mod n
            target, least = self.scale * v * v + Fraction(s * s, self.n), self.least(s)
            q = floor(target)
            q -= (q - s) % 2
            while q >= least and not self.reachable(s, q):
                q -= 2
            if q >= least and (below is None or self.variance(s, q) > self.variance(*below)):
                below = (s, q)
            q = max(ceil(target), least)
            q += (q - s) % 2
            while not self.reachable(s, q):
                q += 2
            if above is None or self.variance(s, q) < self.variance(*above):
                above = (s, q)
        return below, above


def _nearest(
    readings: tuple[_Scores, ...], sums: range, v: Fraction
) -> tuple[tuple[_Scores, int, int] | None, tuple[_Scores, int, int] | None]:
    """The nearest of `_Scores.nearest` over `readings`, with the reading
    each comes from (the first of them on a tie)."""
    pairs = [(scores, *scores.nearest(sums, v)) for scores in readings]
    below = [(scores, *low) for scores, low, _ in pairs if low]
    above = [(scores, *high) for scores, _, high in pairs if high]

    def variance(found: tuple[_Scores, int, int]) -> Fraction:
        scores, s, q = found
        return scores.variance(s, q)

    return max(below, key=variance, default=None), min(above, key=variance, default=None)


def _least(n: int, s: int) -> int:
    """The least sum of squares of n whole numbers with sum s: as equal as possible."""
    base, r = divmod(s, n)
    return n * base * base + 2 * base * r + r


def _reachable(n: int, r: int, q: int) -> bool:
    """Do n whole numbers with sum r and sum of squares q exist? Exact
    search; meant for n <= 4, where sums of squares have gaps."""
    if q < 0:
        return False
    if n == 1:
        return q == r * r
    if n == 2:  # (a - b)² = 2q - r²
        t = 2 * q - r * r
        return t >= 0 and isqrt(t) ** 2 == t
    if n == 4 and q >= _least(4, r) and (q - r) % 2 == 0:
        # 4q - r² is then a sum of three squares (the pairwise differences,
        # Helmert-transformed), so Legendre's three-square theorem rules out
        # exactly 4^a (8b + 7). Checked against exhaustive search for sums
        # -9..12 and sums of squares up to 4,700.
        m = 4 * q - r * r
        while m and m % 4 == 0:
            m //= 4
        return m % 8 != 7
    # One number a, the other n - 1 with sum r - a and sum of squares q - a².
    # Those need (n - 1)(q - a²) >= (r - a)² (Cauchy-Schwarz), which holds
    # only for a within (r ± D) / n, D² = (n - 1)(n q - r²). Try those a from
    # the centre outwards, where a reachable split usually is.
    d_squared = (n - 1) * (n * q - r * r)
    if d_squared < 0:
        return False
    d = isqrt(d_squared) + 1  # D rounded up
    candidates = [a for a in range((r - d) // n, (r + d) // n + 1) if (n - 1) * (q - a * a) >= (r - a) ** 2]
    candidates.sort(key=lambda a: abs(n * a - r))
    return any(_reachable(n - 1, r - a, q - a * a) for a in candidates)


def _non_negative(i: Interval) -> Interval:
    """`i` without the negative values an SD cannot take."""
    if i.lo >= 0:
        return i
    return Interval(Fraction(0), i.hi, True, i.hi_closed)
