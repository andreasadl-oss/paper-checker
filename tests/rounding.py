"""Rounding a true value to the text an honest paper would print, for the
property tests ("an honestly rounded value is never flagged").

`round_float` is for floats (simulated statistics), `round_fraction` for exact
fractions (counts, means of whole numbers), `round_sqrt` for the square root
of an exact fraction (an SD from its variance), half-up only. Both take Decimal's mode names,
`ROUND_HALF_UP` (half away from zero) or `ROUND_HALF_EVEN`, and keep
trailing zeros ("2.50" at 2 decimals).

`round_twice` rounds a value that was already rounded once more
(93.846 -> 93.85 -> 93.9), for tier 2 (docs/adr/0003); `ways_printed` names
every accepted way a true value could have become a printed text.
"""

from __future__ import annotations

from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal
from fractions import Fraction
from math import isqrt

__all__ = ["round_float", "round_fraction", "round_sqrt", "round_twice", "ways_printed"]


def round_float(x: float, decimals: int, mode: str = ROUND_HALF_UP) -> str:
    """The float x rounded to `decimals` places, as text."""
    return str(Decimal(x).quantize(Decimal(1).scaleb(-decimals), rounding=mode))


def round_fraction(x: Fraction, decimals: int, mode: str = ROUND_HALF_UP) -> str:
    """The fraction x rounded to `decimals` places, exactly, as text. A
    negative x that rounds to zero is printed without a minus sign."""
    if mode not in (ROUND_HALF_UP, ROUND_HALF_EVEN):
        raise ValueError(f"unsupported rounding mode {mode!r}")
    sign, x = ("-" if x < 0 else ""), abs(x)
    scaled = x * 10**decimals
    q, rem = divmod(scaled.numerator, scaled.denominator)
    if 2 * rem > scaled.denominator or (2 * rem == scaled.denominator and (mode == ROUND_HALF_UP or q % 2 == 1)):
        q += 1
    digits = str(q).rjust(decimals + 1, "0")
    text = f"{digits[:-decimals]}.{digits[-decimals:]}" if decimals else digits
    return sign + text if q else text


def round_sqrt(v: Fraction, decimals: int) -> str:
    """sqrt(v) rounded half-up to `decimals` places, exactly, as text.

    q = floor(sqrt(v) * s + 1/2) = floor((t + 1) / 2) with t = sqrt(4 v s^2),
    and floor((t + 1) / 2) = (floor(t) + 1) // 2.
    """
    s = 10**decimals
    y = 4 * v * s * s
    q = (isqrt(y.numerator // y.denominator) + 1) // 2
    text = str(q).rjust(decimals + 1, "0")
    return text if decimals == 0 else f"{text[:-decimals]}.{text[-decimals:]}"


def round_twice(x: float | Fraction, decimals: int, extra: int, mode: str = ROUND_HALF_UP) -> str:
    """x rounded to `decimals + extra` places and then to `decimals`, as text."""
    return round_fraction(Fraction(round_fraction(Fraction(x), decimals + extra, mode)), decimals, mode)


def ways_printed(x: Fraction, text: str) -> set[str]:
    """Which of "rounded", "truncated" and "twice" (with 1 to 3 extra
    decimals) turn x, not negative, into the printed `text`."""
    decimals = len(text.split(".")[1]) if "." in text else 0
    modes = (ROUND_HALF_UP, ROUND_HALF_EVEN)
    found = set()
    if any(round_fraction(x, decimals, m) == text for m in modes):
        found.add("rounded")
    if Fraction(int(x * 10**decimals), 10**decimals) == Fraction(text):
        found.add("truncated")
    if any(round_twice(x, decimals, extra, m) == text for extra in (1, 2, 3) for m in modes):
        found.add("twice")
    return found
