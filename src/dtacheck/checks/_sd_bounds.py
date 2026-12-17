"""The largest and smallest sample SD that n values within bounds can have.

Shared by `sd-range` (catalogue #9, Heathers 2025 §4.1.5) and `sd-or-se`
(catalogue #10, §4.1.4). Everything is a sample variance (n - 1 in the
denominator), in exact rational arithmetic; the square root is taken only
to show a value (`sqrt_text`).

Largest. n values in [lo, hi] with sum n m have the largest sum of squares
at a vertex of that set: all but one value at an end, k at hi, n - k - 1 at
lo and one in between, whatever the mean needs. With y = (x - lo)/R in
[0, 1] (R = hi - lo) and t = n (m - lo)/R, the sum of the y, k = floor(t)
and f = t - k:

    largest variance = R^2 * g(t) / (n - 1),  g(t) = k + f^2 - t^2/n.

Since k + f^2 <= k + f = t, g(t) <= t (1 - t/n): never above Bhatia-Davis.
Without a mean, g is largest at t = floor(n/2), which gives sd-range's
c(n) = floor(n/2) ceil(n/2) / (n (n - 1)). Over a mean interval, g is
convex between integers (g'' = 2 - 2/n > 0), so its largest value is at an
end of the interval or at an integer inside it; g(j) = j (n - j)/n is
concave, so the integer nearest n/2 is the only one to try besides the
integers next to each end. Wider bounds only add samples, so the largest
variance over rounding intervals of the bounds is at their widest.

Smallest (both ends observed, so present in the sample). With deviations
a = m - L of the minimum and b = U - m of the maximum, the other n - 2
values are spread least when they are all equal, at (a - b)/(n - 2) from
the mean, which must lie in [-a, b]:

    smallest sum of squares = a^2 + b^2 + (a - b)^2 / (n - 2),
    feasible when b <= (n - 1) a and a <= (n - 1) b.

(n = 2 forces a = b.) Over the rounding intervals of m, L and U, the pairs
(a, b) form a convex polygon, and the sum of squares is convex in (a, b),
so its least value is at the origin, if the polygon holds it, or on an
edge, between two vertices.

This module is pure: no I/O, no LLM, exact rational arithmetic throughout.
"""

from __future__ import annotations

from fractions import Fraction
from itertools import combinations
from math import ceil, floor, isqrt

from dtacheck.reported import Interval

__all__ = ["largest_variance", "least_largest_variance", "smallest_variance_with_extremes", "sqrt_text"]


def _g(t: Fraction, n: int) -> Fraction:
    k = min(floor(t), n - 1)
    f = t - k
    return k + f * f - t * t / n


def largest_variance(n: int, lo: Fraction, hi: Fraction, mean: Interval | None = None) -> Fraction:
    """Largest sample variance of n >= 2 values in [lo, hi], with the mean
    anywhere in `mean` (or anywhere at all, if None).

    A mean interval is clipped to [lo, hi]; if none of it is left, the
    values sit at one end and the result is 0 (the bound's infimum, which
    the caller shows as the low end of a span).
    """
    if hi <= lo:
        return Fraction(0)
    r = hi - lo
    if mean is None:
        return Fraction((n // 2) * ((n + 1) // 2), n * (n - 1)) * r * r
    ts = _t_range(n, lo, hi, mean)
    if ts is None:
        return Fraction(0)
    t_lo, t_hi = ts
    inner = [Fraction(j) for j in (ceil(t_lo), floor(t_hi), n // 2, (n + 1) // 2)]
    candidates = [t_lo, t_hi, *(j for j in inner if t_lo <= j <= t_hi)]
    return r * r * max(_g(t, n) for t in candidates) / (n - 1)


def least_largest_variance(n: int, lo: Fraction, hi: Fraction, mean: Interval) -> Fraction:
    """The least, over the mean interval, of `largest_variance` at one
    mean: the low end of the bound as the true mean varies (display only).

    Between integers k and k + 1, g is convex with its stationary point at
    t = k n/(n - 1), where g = k (n - 1 - k)/(n - 1); both that and g(j) at
    the integers are concave in k (j), so only the pieces at each end of
    the interval need trying, besides its ends.
    """
    if hi <= lo:
        return Fraction(0)
    ts = _t_range(n, lo, hi, mean)
    if ts is None:
        return Fraction(0)
    t_lo, t_hi = ts
    ks = {floor(t_lo), floor(t_lo) + 1, floor(t_hi) - 1, floor(t_hi)}
    inner = [Fraction(j) for j in (ceil(t_lo), floor(t_hi))] + [Fraction(k * n, n - 1) for k in ks]
    candidates = [t_lo, t_hi, *(t for t in inner if t_lo <= t <= t_hi)]
    r = hi - lo
    return r * r * min(_g(t, n) for t in candidates) / (n - 1)


def _t_range(n: int, lo: Fraction, hi: Fraction, mean: Interval) -> tuple[Fraction, Fraction] | None:
    """The sums t = n (m - lo)/(hi - lo) of the mean interval clipped to
    [lo, hi]; None if none of it is left (the values sit at one end)."""
    m_lo, m_hi = max(mean.lo, lo), min(mean.hi, hi)
    if m_lo > m_hi:
        return None
    r = hi - lo
    return n * (m_lo - lo) / r, n * (m_hi - lo) / r


Point = tuple[Fraction, Fraction]


def smallest_variance_with_extremes(
    n: int, lower: Interval, upper: Interval, mean: Interval
) -> Fraction | None:
    """Least sample variance of n >= 2 values whose minimum is in `lower`,
    whose maximum is in `upper` (both present in the sample) and whose mean
    is in `mean`; None if no such sample exists. Interval ends are taken
    as closed (an edge is accepted)."""
    w = Fraction(1, n - 2) if n > 2 else Fraction(0)
    # Half-planes p a + q b >= r over (a, b) = (m - L, U - m).
    zero = Fraction(0)
    planes: list[tuple[int, int, Fraction]] = [
        (1, 0, mean.lo - lower.hi), (-1, 0, lower.lo - mean.hi),
        (0, 1, upper.lo - mean.hi), (0, -1, mean.lo - upper.hi),
        (1, 1, upper.lo - lower.hi), (-1, -1, lower.lo - upper.hi),
        (1, 0, zero), (0, 1, zero), (n - 1, -1, zero), (-1, n - 1, zero),
    ]

    def inside(pt: Point) -> bool:
        return all(p * pt[0] + q * pt[1] >= r for p, q, r in planes)

    def ss(x: Point, y: Point) -> Fraction:  # the bilinear form of the sum of squares
        return x[0] * y[0] + x[1] * y[1] + w * (x[0] - x[1]) * (y[0] - y[1])

    vertices = set()
    for (p1, q1, r1), (p2, q2, r2) in combinations(planes, 2):
        det = p1 * q2 - p2 * q1
        if det:
            pt = (Fraction(r1 * q2 - r2 * q1) / det, Fraction(p1 * r2 - p2 * r1) / det)
            if inside(pt):
                vertices.add(pt)
    if not vertices:
        return None
    origin = (zero, zero)
    if inside(origin):
        return Fraction(0)
    best = min(ss(v, v) for v in vertices)
    for a, b in combinations(vertices, 2):
        d = (b[0] - a[0], b[1] - a[1])
        s = -ss(a, d) / ss(d, d)  # the edge's stationary point; ss(d, d) > 0 for d != 0
        if 0 < s < 1:
            pt = (a[0] + s * d[0], a[1] + s * d[1])
            best = min(best, ss(pt, pt))
    return best / (n - 1)


def sqrt_text(y: Fraction, decimals: int, up: bool) -> str:
    """sqrt(y) to `decimals` places, rounded down (or up), as text."""
    scaled = y * 10 ** (2 * decimals)
    q = isqrt(scaled.numerator // scaled.denominator)  # floor(sqrt(scaled))
    if up and q * q != scaled:
        q += 1
    digits = str(q).rjust(decimals + 1, "0")
    return f"{digits[:-decimals]}.{digits[-decimals:]}" if decimals else digits
