"""What a paper states about a test's sidedness, and the p readings it allows.

A researcher enters one of four values, or nothing:

- nothing (the default): the paper does not say. Two-sided is tried, and
  so is one-sided in the direction of the data (the tail at |s|, so at
  most .5), as the book reads a p (Heathers 2025, §4.2.1-4.2.2). When only
  that one-sided reading fits, or fits better (rounded, where the
  two-sided one fits only if truncated or rounded twice), the result keeps its
  tier and carries the note `one-sided-not-stated`: an unstated one-sided test
  is a reporting issue, not an impossibility (docs/adr/0003). The opposite tail
  (p above .5, data against the hypothesis) is not tried: a paper that ran such
  a test would have to say it was one-sided, and trying it by default would
  clear real flags (the book's paired-t example among them).
- `two-sided`: only the two-sided reading is tried. A p that fits only
  one-sided is not the stated test's p, and is flagged.
- `one-sided`: the paper says one-sided but not in which direction (or
  prints |t| or |Z|): both tails are tried, the opposite one included,
  no note.
- `greater` / `less`: one-sided in a stated direction, so only that tail,
  and p may be above .5 (data against the hypothesis). The direction is
  that of the statistic **as each check defines it** (mean1 - mean2,
  the sign of Z, of B, ...). Entered against the paper's ordering, a
  correct paper is flagged; so when a stated direction is flagged and the
  opposite one fits, the flag stays (the data may truly contradict the
  stated direction) and the result carries the note
  `fits-opposite-direction`, pointing at the likely cause
  (`notes_opposite_direction`).

**Tails over a signed statistic.** A check computes the range of its
signed statistic s (t, z, ...) over the rounding intervals of the inputs,
and a list of upper-tail functions sf (one per end of a df range: the
tail is monotone in df at any fixed s, so its extremes over a box of s
and df lie at the corners). Then

    two-sided:            p = 2 sf(|s|)
    one-sided (the data's direction): p = sf(|s|)
    one-sided, greater:   p = sf(s)
    one-sided, less:      p = sf(-s)

each monotone in s, so p ranges between the corners. When s can take
both signs, both tails are honest readings of "greater", and the range
says so (it holds .5).

**A statistic printed without its sign** may be |s|: its size is known,
not its sign, so it stands for two pieces, one of each sign
(`either_sign`), and narrows a recomputed s to those pieces
(`narrowed`).

**A printed statistic's p** (`printed_p_method`): the statistic's
rounding interval, mapped through an increasing function when the
statistic is not the one whose tail is read (r to t), then read under
one `Tail`. A Z or t printed without a minus sign may be |s|, so both
signs are tried; a correlation is printed with its sign, so its sign as
printed is kept.

**The note.** Each check names its p readings (variants) and maps each
name to its `Tail`; `one_sided_note` turns the readings that fit best into
the `one-sided-not-stated` note.

Pure: no I/O, no LLM.
"""

from __future__ import annotations

import dataclasses
import functools
from enum import Enum
from typing import Callable, Iterable, Mapping, ParamSpec, Sequence, TypeVar

from dtacheck.errors import InputError
from dtacheck.recompute import Fit, Method, MethodTried, Range, Reading
from dtacheck.reported import Reported
from dtacheck.result import CheckResult, Note, Tier

__all__ = [
    "GREATER",
    "LESS",
    "ONE_SIDED",
    "FITS_OPPOSITE_DIRECTION",
    "ONE_SIDED_NOT_STATED",
    "SIDEDNESS",
    "TWO_SIDED",
    "Tail",
    "abs_range",
    "check_sidedness",
    "either_sign",
    "narrowed",
    "notes_opposite_direction",
    "one_sided_note",
    "p_range",
    "printed_p_method",
    "readings_text",
    "tails",
]

TWO_SIDED, ONE_SIDED, GREATER, LESS = "two-sided", "one-sided", "greater", "less"
SIDEDNESS = (TWO_SIDED, ONE_SIDED, GREATER, LESS)
ONE_SIDED_NOT_STATED = Note(
    "one-sided-not-stated",
    "fits only as a one-sided test, and no sidedness was entered: check the paper's methods",
)
FITS_OPPOSITE_DIRECTION = Note(
    "fits-opposite-direction",
    "fits only in the other direction: check that the groups or the sign are not the other way round",
)

SF = Callable[[float], float]
P = ParamSpec("P")
R = TypeVar("R", bound=CheckResult)


class Tail(Enum):
    """One p reading of a signed statistic; the value names the variant."""

    TWO_SIDED = "two-sided"
    DATA = "one-sided"  # in the direction of the data: tail(|s|), at most .5
    GREATER = "one-sided (greater)"
    LESS = "one-sided (less)"


def check_sidedness(value: object, *, allowed: Sequence[str] = SIDEDNESS, why: str = "") -> str | None:
    """`value` if it is None or one of `allowed`; else an input error.
    `why` says why a value of `SIDEDNESS` outside `allowed` does not apply."""
    if value is None:
        return None
    if value not in SIDEDNESS:
        raise InputError(f"sidedness must be one of {', '.join(SIDEDNESS)} (got {value!r})")
    if value not in allowed:
        raise InputError(f"sidedness {value!r} does not apply here: {why}")
    assert isinstance(value, str)
    return value


def tails(sidedness: str | None) -> tuple[Tail, ...]:
    """The readings to try for an entered sidedness (None: not given)."""
    return {
        None: (Tail.TWO_SIDED, Tail.DATA),
        TWO_SIDED: (Tail.TWO_SIDED,),
        ONE_SIDED: (Tail.GREATER, Tail.LESS),
        GREATER: (Tail.GREATER,),
        LESS: (Tail.LESS,),
    }[sidedness]


def abs_range(s: Range) -> Range:
    """|s| over a signed range."""
    if s.lo <= 0 <= s.hi:
        return Range(0.0, max(-s.lo, s.hi))
    return Range(min(abs(s.lo), abs(s.hi)), max(abs(s.lo), abs(s.hi)))


def either_sign(size: Range) -> list[Range]:
    """The signed values whose size lies in `size` (read from 0 up): a
    piece of each sign, positive first."""
    lo, hi = max(size.lo, 0.0), size.hi
    return [Range(lo, hi), Range(-hi, -lo)]


def narrowed(recomputed: Range, size: Range) -> list[Range]:
    """The signed values in `recomputed` whose size lies in `size` (a
    statistic printed without its sign): up to two pieces, one of each
    sign. If there are none, all of `recomputed` (that variant fails on the
    statistic anyway)."""
    pieces = []
    for piece in either_sign(size):
        lo, hi = max(recomputed.lo, piece.lo), min(recomputed.hi, piece.hi)
        if lo <= hi:
            pieces.append(Range(lo, hi))
    return pieces or [recomputed]


def p_range(tail: Tail, s: Sequence[Range] | Range, sfs: Sequence[SF]) -> Range:
    """p under one reading, over one or more signed ranges of the statistic
    and every tail function in `sfs`. Several ranges (t of either sign, of
    a size a reported |t| fixes) may give disjoint p ranges: the result
    keeps them apart (`Range.union`)."""
    out: list[Range] = []
    for piece in [s] if isinstance(s, Range) else s:
        if tail in (Tail.TWO_SIDED, Tail.DATA):
            a = abs_range(piece)
            k = 2 if tail is Tail.TWO_SIDED else 1
            values = [k * sf(x) for sf in sfs for x in (a.lo, a.hi)]
        elif tail is Tail.GREATER:
            values = [sf(x) for sf in sfs for x in (piece.lo, piece.hi)]
        else:
            values = [sf(-x) for sf in sfs for x in (piece.lo, piece.hi)]
        out.append(Range(min(values), min(1.0, max(values))))
    return Range.union(out)


def printed_p_method(
    printed: Reported,
    tail: Tail,
    sfs: Sequence[SF],
    *,
    to_statistic: Callable[[float], float] | None = None,
    sign_as_printed: bool = False,
) -> Method:
    """p under one reading of a printed signed statistic: its interval (or,
    through the increasing `to_statistic`, the interval of the statistic
    whose tails `sfs` are), as a signed range. A minus sign gives the
    direction; without one, the value may be |s| and both signs are tried,
    unless `sign_as_printed` (then an unsigned value is positive)."""

    def method(reading: Reading) -> Range:
        interval = reading(printed)
        lo, hi = float(interval.lo), float(interval.hi)
        if to_statistic is not None:
            lo, hi = to_statistic(lo), to_statistic(hi)
        signed = Range(lo, hi)
        if printed.is_negative or sign_as_printed:
            return p_range(tail, signed, sfs)
        return p_range(tail, either_sign(abs_range(signed)), sfs)

    return method


def readings_text(tried: Iterable[MethodTried], tail_of: Mapping[str, Tail]) -> str:
    """Each p reading's own range, named by its tail ("0.035 to 0.037
    two-sided, 0.018 to 0.019 one-sided"): a two-sided and a one-sided
    range do not touch, so one span over both would show p values that
    neither reading gives."""
    return ", ".join(f"{m.recomputed} {tail_of[m.method].value}" for m in tried)


def one_sided_note(
    sidedness: str | None, tried: Iterable[MethodTried], tail_of: Mapping[str, Tail]
) -> tuple[Note, ...]:
    """The `one-sided-not-stated` note, when nothing was entered and the
    best fit of the p variants (rounded, else only if truncated or rounded
    twice; `tried`, with `tail_of` giving each p variant's reading) comes only
    from one-sided ones: no two-sided reading fits as well. So a two-sided
    reading that fits only that way does not hide a one-sided reading that fits
    as rounded. Whatever the tier (a flag on another value keeps it:
    docs/adr/0013). Variants not in `tail_of` (without a p) are ignored."""
    if sidedness is not None:
        return ()
    fits = [(tail_of[m.method], m.fit) for m in tried if m.method in tail_of]
    for best in (Fit.ROUNDED, Fit.UNUSUAL):
        found = {tail for tail, fit in fits if fit is best}
        if found:
            return () if Tail.TWO_SIDED in found else (ONE_SIDED_NOT_STATED,)
    return ()


def notes_opposite_direction(check: Callable[P, R]) -> Callable[P, R]:
    """Wrap a check that takes `sidedness` as a keyword: when a stated
    direction (greater or less) is flagged and the opposite one fits, keep
    the flag and add the `fits-opposite-direction` note."""
    opposite = {GREATER: LESS, LESS: GREATER}

    @functools.wraps(check)
    def wrapped(*args: P.args, **kwargs: P.kwargs) -> R:
        result = check(*args, **kwargs)
        stated = kwargs.get("sidedness")
        if result.tier is not Tier.INFEASIBLE or stated not in opposite:
            return result
        flipped = {**kwargs, "sidedness": opposite[stated]}
        other = check(*args, **flipped)  # type: ignore[arg-type]  # same keywords, one value changed
        if other.tier in (Tier.INFEASIBLE, Tier.NOT_CHECKABLE):
            return result
        return dataclasses.replace(result, notes=result.notes + (FITS_OPPOSITE_DIRECTION,))

    return wrapped
