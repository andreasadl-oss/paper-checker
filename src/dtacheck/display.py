"""Showing a computed value next to a printed one.

Evidence shows values a little past the printed precision, so a reader
can see how near a miss was: `EXTRA_DECIMALS` more than the printed value
has. How a value is rounded for display depends on what it is: a bound is
rounded outwards, so the shown span still holds the true one (sd-range
does that itself); an achievable value such as k/N is shown exactly when
it can be, else rounded to nearest and marked "≈" (`ratio_text`).

Display only: no check decides anything from these strings.
"""

from __future__ import annotations

from fractions import Fraction
from math import ceil, floor, isqrt

from dtacheck.reported import Reported, decimal_text

__all__ = ["EXTRA_DECIMALS", "bound_text", "number_text", "ratio_text", "root_text", "shown_decimals"]

EXTRA_DECIMALS = 2


def shown_decimals(printed: Reported) -> int:
    """Decimals to show a value compared with `printed`, on its own scale
    (a percentage's decimals are those of the percent as printed)."""
    return printed.decimals + EXTRA_DECIMALS


def ratio_text(k: int, n: int, decimals: int, *, scale: int = 1, suffix: str = "") -> str:
    """k/n (times `scale`) as "k/n = value" when exact at `decimals`
    places, else "k/n ≈ value" rounded half away from zero."""
    x = Fraction(k, n) * scale
    scaled = x * 10**decimals
    if scaled.denominator == 1:
        return f"{k}/{n} = {decimal_text(x)}{suffix}"
    q = floor(abs(scaled) + Fraction(1, 2))
    return f"{k}/{n} ≈ {decimal_text(Fraction(q if x > 0 else -q, 10**decimals))}{suffix}"


def root_text(square: Fraction, decimals: int) -> str:
    """√square (an SD from its variance) as "= x" when exact at `decimals`
    places, else "≈ x" rounded to nearest, exactly, by integer square roots."""
    y = square * 10 ** (2 * decimals)  # (root × 10^decimals)²
    root = isqrt(y.numerator // y.denominator)
    if y.denominator == 1 and root * root == y.numerator:
        return f"= {decimal_text(Fraction(root, 10**decimals))}"
    nearest = (isqrt(4 * y.numerator // y.denominator) + 1) // 2  # floor(sqrt(y) + 1/2)
    digits = str(nearest).rjust(decimals + 1, "0")  # trailing zeros kept: "≈ 1.9360"
    return f"≈ {digits[:-decimals]}.{digits[-decimals:]}" if decimals else f"≈ {digits}"


def number_text(x: Fraction) -> str:
    """A number the user entered (a declared tolerance, a read position):
    as decimal text when it has at most 9 decimals, else as a fraction."""
    return decimal_text(x) if (x * 10**9).denominator == 1 else str(x)


def bound_text(lo: Fraction, hi: Fraction) -> str:
    """"lo to hi", shown exactly when it can be (up to 6 decimals), else
    rounded outwards to 4 places and marked "≈", so the span shown still
    holds the true one."""
    def shown(x: Fraction, up: bool) -> str:
        if (x * 10**6).denominator == 1:
            return decimal_text(x)
        k = x * 10**4
        return "≈ " + decimal_text(Fraction(ceil(k) if up else floor(k), 10**4))
    return f"{shown(lo, False)} to {shown(hi, True)}"
