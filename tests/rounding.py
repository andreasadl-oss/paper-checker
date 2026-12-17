"""Rounding a true value to the text an honest paper would print, for the
property tests ("an honestly rounded value is never flagged").

`round_float` is for floats (simulated statistics), `round_fraction` for exact
fractions (counts, means of whole numbers), `round_sqrt` for the square root
of an exact fraction (an SD from its variance), half-up only. Both take Decimal's mode names,
`ROUND_HALF_UP` (half away from zero) or `ROUND_HALF_EVEN`, and keep
trailing zeros ("2.50" at 2 decimals).
"""

from __future__ import annotations

from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal
from fractions import Fraction
from math import isqrt

__all__ = ["round_float", "round_fraction", "round_sqrt"]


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
