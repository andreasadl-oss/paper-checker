"""Scatter plots: medians, quartiles and means read off the points
(catalogue no. 26).

Implements Heathers (2025) §7.1, "Scatter plots (XY data)": a scatter plot
of the analysed sample holds the data behind the statistics a paper
reports, so a printed median, IQR or mean can be compared with the points.
The check takes points, not an image (ADR 0002): whoever read them (a
person, or the figure reader of docs/spikes/figure-reader.md, whose
adapter is issue 64), the check sees only what a read figure gives.

**What a read figure gives** (the model, deliberately conservative):

- distinct markers: positions in data units, each within a declared
  tolerance per axis of the true point (shown in the output as declared);
- overlap blobs: a centre and an extent (how far the blob's ink reaches
  from the centre on each axis, its half-width and half-height, in data
  units), each holding **at least one** point. Not two: the spike found a
  "distinct" marker hiding two more (Figure 11), so a blob's size says
  nothing a flag could rest on. Markers and blobs are both *marks*;
- the reported n. The k = n - marks points not seen are **hidden**: each
  lies under some mark. Which mark is unknown. When k < 0 the plot shows
  more marks than n: that is the flag of scatter-count (catalogue no. 25),
  and nothing is bounded here (NOT_CHECKABLE).

**How far a mark reaches.** A point at a marker lies within the tolerance
of the marker's centre, per axis. A point in a blob, or hidden at it, lies
within the blob's half-extent **plus** the tolerance of its centre, per
axis. A blob is the ink of the markers drawn there, so each marker centre
in it lies inside the blob's extent (indeed half a marker inside each
edge); the tolerance is added for the error of reading the extent (half a
pixel per edge, and more if the extent is read by eye). Centre +- the
tolerance alone is too narrow for a blob of three markers or an elongated
one: the true points spread further, and an honest plot could be flagged.
The extent is required: no default is conservative for every blob. Its
reach is never less than a marker's (half-extent >= 0).

**Medians, quartiles and means: tiers.** Each is nondecreasing in every
value, and so is each of R's nine quantile types (Hyndman and Fan 1996),
for fixed n and p. Its least value over every placement is therefore its
value on the lowest sample the marks allow (each mark at the low end of
its reach, the hidden points at the lowest such end), and its greatest on
the highest: exact bounds under that model, both reached. A printed value is flagged
(INFEASIBLE, ADR 0003) only when its rounding interval lies outside the
bounds under every quantile type 1-9; tier 2 when it fits only truncated.
An IQR is entered as its two ends, Q1 and Q3; an IQR printed as one width
is not taken.

**r: a note, never a tier** (ADR 0013). r is not monotone in the points,
and on the book's Figure 11 the hidden points alone move Pearson r from
0.80 to 0.91 (docs/spikes/figure-reader.md), too wide to rest a flag on.
The note gives Pearson and Spearman r over every placement of the hidden
points at mark centres (multisets of k marks), which is a range over those
placements, not an exact bound over every point within the tolerance, and
says whether the printed r's rounding interval meets either. At most
R_CAP placements are tried; the note says so when the cap is hit.

Out of scope: regression slope and intercept, SD. The user says which
reported value belongs to which axis (never guessed) and declares that the
plot shows one sample, the analysed one (`one_sample`); without the
declaration nothing is tested.

A flag rests on the declared tolerance: one smaller than the figure's real
error can flag an honest plot. The spike measured its reader on clean
rendered plots only, a best case; calibrate on published figures before a
flag rests on points read from an image (ADR 0014).

This module is pure: no I/O, no LLM. Bounds use exact rational arithmetic;
r, only ever a note, uses floats.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations_with_replacement, islice
from math import comb, floor, sqrt
from typing import Sequence

from dtacheck.checks.roc_curve import _bound_text, _overlaps, exact
from dtacheck.errors import InputError, whole_number
from dtacheck.registry import REGISTRY
from dtacheck.reported import Interval, Reported, decimal_text
from dtacheck.result import CheckResult, Note, Tier

__all__ = ["ScatterStatsResult", "check_scatter_stats", "mean_bounds", "quantile", "quantile_bounds"]

NAME = "scatter-stats"
R_CAP = 10_000  # most placements of the hidden points tried for the r note

# R's continuous quantile types 4-9: the position a + p (n + 1 - a - b)
# (Hyndman and Fan 1996), as (a, b).
_AB = {
    4: (Fraction(0), Fraction(1)),
    5: (Fraction(1, 2), Fraction(1, 2)),
    6: (Fraction(0), Fraction(0)),
    7: (Fraction(1), Fraction(1)),
    8: (Fraction(1, 3), Fraction(1, 3)),
    9: (Fraction(3, 8), Fraction(3, 8)),
}


def quantile(values: Sequence[Fraction], p: Fraction, qtype: int) -> Fraction:
    """R's `quantile(values, p, type = qtype)`, exactly."""
    x = sorted(values)
    n = len(x)

    def at(j: int) -> Fraction:  # x_j, 1-based, held at the ends
        return x[min(max(j, 1), n) - 1]

    if qtype in (1, 2, 3):
        pos = n * p - (Fraction(1, 2) if qtype == 3 else 0)
        j = floor(pos)
        g = pos - j
        if qtype == 1:
            h = Fraction(0) if g == 0 else Fraction(1)
        elif qtype == 2:
            h = Fraction(1, 2) if g == 0 else Fraction(1)
        else:
            h = Fraction(0) if g == 0 and j % 2 == 0 else Fraction(1)
    elif qtype in _AB:
        a, b = _AB[qtype]
        pos = a + p * (n + 1 - a - b)
        j = floor(pos)
        h = pos - j
    else:
        raise ValueError(f"quantile type must be 1 to 9, got {qtype!r}")
    return (1 - h) * at(j) + h * at(j + 1)


def _extremes(
    marks: Sequence[object], tolerance: object, n: int, blobs: Sequence[tuple[object, object]] = ()
) -> tuple[list[Fraction], list[Fraction]]:
    """The lowest and the highest sample the marks allow: each mark at its
    low (high) end, and the n - marks hidden points under the mark that
    reaches lowest (highest), at that end. A marker reaches its centre +-
    the tolerance; a blob (centre, half-extent) its centre +- (half-extent
    + tolerance). Every quantile type and the mean are nondecreasing in
    each value, so these give their least and greatest values over every
    placement."""
    t = exact(tolerance, "tolerance")
    reach = [(exact(m, "mark"), t) for m in marks]
    reach += [(exact(c, "blob"), exact(h, "blob half-extent") + t) for c, h in blobs]
    k = n - len(reach)
    low = [c - r for c, r in reach]
    high = [c + r for c, r in reach]
    return low + [min(low)] * k, high + [max(high)] * k


def quantile_bounds(
    marks: Sequence[object], tolerance: object, n: int, p: Fraction, qtype: int,
    blobs: Sequence[tuple[object, object]] = (),
) -> tuple[Fraction, Fraction]:
    """The least and the greatest R type-`qtype` p-quantile of n values: one
    within `tolerance` of each marker in `marks`, one within half-extent +
    `tolerance` of each blob's centre in `blobs` (centre, half-extent), and
    the other n - marks - blobs each within that reach of some marker or
    blob."""
    low, high = _extremes(marks, tolerance, n, blobs)
    return quantile(low, p, qtype), quantile(high, p, qtype)


def mean_bounds(
    marks: Sequence[object], tolerance: object, n: int, blobs: Sequence[tuple[object, object]] = ()
) -> tuple[Fraction, Fraction]:
    """The least and the greatest mean of the same n values."""
    low, high = _extremes(marks, tolerance, n, blobs)
    return sum(low, Fraction(0)) / n, sum(high, Fraction(0)) / n


# The statistics bounded, per axis: (input suffix, name, p for a quantile).
_STATISTICS = (("q1", "Q1", Fraction(1, 4)), ("median", "median", Fraction(1, 2)),
               ("q3", "Q3", Fraction(3, 4)), ("mean", "mean", None))
_TYPES = tuple(range(1, 10))
_ORDER = (Tier.INFEASIBLE, Tier.UNUSUAL_ROUNDING, Tier.FEASIBLE)


@dataclass(kw_only=True)
class ScatterStatsResult(CheckResult):
    tolerance: str = ""  # the declared tolerance per axis, in data units
    marks: str = ""  # markers and overlap blobs read, n, and the points hidden
    # Per reported statistic: as printed, its bounds over every placement
    # (any quantile type), and the types under which it fits.
    statistics: tuple[str, ...] = ()
    # Pearson and Spearman r over placements of the hidden points at mark
    # centres (a note, never a tier).
    r_from_placements: str = ""


def _number_text(x: Fraction) -> str:
    return decimal_text(x) if (x * 10**9).denominator == 1 else str(x)


def _types_text(types: Sequence[int]) -> str:
    """Quantile types as runs: 1, 2, 5-9."""
    runs: list[list[int]] = []
    for t in types:
        if runs and t == runs[-1][-1] + 1:
            runs[-1].append(t)
        else:
            runs.append([t])
    parts = [f"{r[0]}-{r[-1]}" if len(r) > 2 else ", ".join(map(str, r)) for r in runs]
    return ("type " if len(types) == 1 else "types ") + ", ".join(parts)


def _ranks(values: Sequence[float]) -> list[float]:
    """Ranks from 1, ties given their average rank."""
    order = sorted(range(len(values)), key=values.__getitem__)
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for m in order[i:j + 1]:
            ranks[m] = (i + j) / 2 + 1
        i = j + 1
    return ranks


def _pearson(x: Sequence[float], y: Sequence[float]) -> float | None:
    n = len(x)
    mx, my = sum(x) / n, sum(y) / n
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    sxx = sum((a - mx) ** 2 for a in x)
    syy = sum((b - my) ** 2 for b in y)
    if sxx == 0 or syy == 0:
        return None
    return sxy / sqrt(sxx * syy)


def _r_range(marks: Sequence[tuple[Fraction, Fraction]], k: int) -> tuple[int, int, list[float], list[float]]:
    """Pearson and Spearman r over placements of k hidden points at mark
    centres (multisets of k marks), at most R_CAP of them: (placements in
    all, placements tried, Pearson values, Spearman values)."""
    xs = [float(m[0]) for m in marks]
    ys = [float(m[1]) for m in marks]
    total = comb(len(marks) + k - 1, k)
    pearson: list[float] = []
    spearman: list[float] = []
    tried = 0
    for hidden in islice(combinations_with_replacement(range(len(marks)), k), R_CAP):
        tried += 1
        x = xs + [xs[i] for i in hidden]
        y = ys + [ys[i] for i in hidden]
        for found, value in ((pearson, _pearson(x, y)), (spearman, _pearson(_ranks(x), _ranks(y)))):
            if value is not None:
                found.append(value)
    return total, tried, pearson, spearman


def _r_text(values: Sequence[float]) -> str:
    """lo to hi, rounded outwards to 3 decimals."""
    lo, hi = min(values), max(values)
    return f"{floor(lo * 1000 + 1e-9) / 1000:.3f} to {-floor(-hi * 1000 + 1e-9) / 1000:.3f}"


def _meets(values: Sequence[float], i: Interval) -> bool:
    return bool(values) and min(values) <= float(i.hi) and max(values) >= float(i.lo)


def _r_note(marks: Sequence[tuple[Fraction, Fraction]], k: int, r: Reported) -> tuple[str, Note | None]:
    """The r note: Pearson and Spearman r over placements of the hidden
    points at mark centres, and whether the printed r's rounding interval
    meets either range. Evidence text, and the note (None when r is
    undefined everywhere)."""
    total, tried, pearson, spearman = _r_range(marks, k)
    where = (
        "the read marks (nothing hidden)" if k == 0 else
        f"{'the' if tried == total else f'{tried:,} of the'} {total:,} placement{'s' if total != 1 else ''} "
        f"of the {k} hidden point{'s' if k != 1 else ''} at mark centres"
    )
    if not (pearson or spearman):
        return f"undefined: an axis has no spread ({where})", None
    ranges = ", ".join(f"{name} {_r_text(v)}" for name, v in (("Pearson r", pearson), ("Spearman", spearman)) if v)
    interval = r.conventional()
    fits = _meets(pearson, interval) or _meets(spearman, interval)
    capped = (
        f" Only {tried:,} of the {total:,} placements were tried (a cap), so the range may be wider."
        if tried < total else ""
    )
    return f"{ranges} ({where})", Note(
        "r-within-placements" if fits else "r-outside-placements",
        f"r from the points: {ranges}, over {where}: a range over those placements, not an exact "
        "bound over every point within the tolerance."
        + capped
        + f" The printed r {r.text} ([{_number_text(interval.lo)}, {_number_text(interval.hi)}]) "
        + ("meets at least one." if fits else "meets neither range.")
        + " r is a note, never a flag: where the hidden points sit moves r too much to rest a "
        "flag on it (docs/spikes/figure-reader.md).",
    )


def check_scatter_stats(
    *,
    markers: Sequence[tuple[object, object]],
    tolerance_x: object,
    tolerance_y: object,
    n: int,
    overlaps: Sequence[tuple[object, object, object, object]] = (),
    one_sample: bool = False,
    x_median: Reported | None = None,
    x_q1: Reported | None = None,
    x_q3: Reported | None = None,
    x_mean: Reported | None = None,
    y_median: Reported | None = None,
    y_q1: Reported | None = None,
    y_q3: Reported | None = None,
    y_mean: Reported | None = None,
    r: Reported | None = None,
) -> ScatterStatsResult:
    """Can n points under the marks read from a scatter plot have the
    reported medians, quartiles and means?

    `markers` are the distinct markers read from the figure, each (x, y)
    in data units, and `overlaps` the overlap blobs, each (x, y, hx, hy):
    its centre and how far its ink reaches from it on each axis (half its
    width and height), in data units; `tolerance_x` and
    `tolerance_y` how far, in data units, a read position may lie from the
    true one (declared by the user); `n` the reported number of
    participants the plot shows. `one_sample` declares that the plot shows
    one sample, the one the statistics describe; without it nothing is
    tested (NOT_CHECKABLE). The x_ and y_ values are the reported median,
    quartiles and mean of each axis, as printed; `r` the reported
    correlation (Pearson or Spearman), only ever a note.

    INFEASIBLE when a printed median, quartile or mean lies, rounded,
    outside its bounds over every placement for every quantile type
    (R types 1-9); UNUSUAL_ROUNDING when it fits only truncated.

    Implements Heathers (2025) §7.1, Scatter plots (XY data).
    """
    n = whole_number(n, "n", minimum=1)
    tol = {}
    for axis, raw in (("x", tolerance_x), ("y", tolerance_y)):
        tol[axis] = exact(raw, f"tolerance_{axis}")
        if tol[axis] <= 0:
            raise InputError(f"tolerance_{axis} must be above 0 (a read position is never exact), got {raw!r}")
    marks: list[tuple[Fraction, Fraction]] = []  # every mark's centre: markers, then blobs
    for i, point in enumerate(markers, start=1):
        if len(point) != 2:
            raise InputError(f"marker {i} must be two numbers, x and y, got {point!r}")
        marks.append((exact(point[0], f"marker {i} x"), exact(point[1], f"marker {i} y")))
    extents: list[tuple[Fraction, Fraction]] = []  # each blob's half-width and half-height
    for i, blob in enumerate(overlaps, start=1):
        if len(blob) != 4:
            raise InputError(
                f"overlap {i} must be four numbers, x and y of its centre and its half-width and "
                f"half-height, got {blob!r}"
            )
        marks.append((exact(blob[0], f"overlap {i} x"), exact(blob[1], f"overlap {i} y")))
        extent = (exact(blob[2], f"overlap {i} half-width"), exact(blob[3], f"overlap {i} half-height"))
        for what, h in zip(("half-width", "half-height"), extent):
            if h < 0:
                raise InputError(f"overlap {i} {what} must not be negative, got {h}")
        extents.append(extent)
    if not markers:
        raise InputError("give at least one marker read from the plot")
    reported = {
        f"{axis}_{suffix}": value
        for axis, values in (("x", (x_q1, x_median, x_q3, x_mean)), ("y", (y_q1, y_median, y_q3, y_mean)))
        for (suffix, _, _), value in zip(_STATISTICS, values)
        if value is not None
    }
    if not reported and r is None:
        raise InputError("give at least one reported median, quartile, mean or r for the plot")
    if r is not None and (r.conventional().lo > 1 or r.conventional().hi < -1):
        raise InputError(f"r must be between -1 and 1, got {r.text!r}")

    experimental = REGISTRY[NAME].experimental
    k = n - len(marks)
    blobs = len(overlaps)
    tolerance = f"x {_number_text(tol['x'])}, y {_number_text(tol['y'])}"
    marks_text = (
        f"{len(markers)} distinct marker{'s' if len(markers) != 1 else ''}, "
        f"{blobs} overlap blob{'s' if blobs != 1 else ''}; n = {n}, "
        + (f"so {k} point{'s' if k != 1 else ''} hidden" if k >= 0 else f"{-k} more mark{'s' if k != -1 else ''} than n")
    )

    def result(
        tier: Tier, explanation: str, tested: tuple[str, ...] = (), statistics: tuple[str, ...] = (),
        r_text: str = "", notes: Sequence[Note] = (),
    ) -> ScatterStatsResult:
        return ScatterStatsResult(
            tier=tier, inputs_tested=tested, experimental=experimental, explanation=explanation,
            notes=tuple(notes), tolerance=f"{tolerance} (declared)", marks=marks_text,
            statistics=statistics, r_from_placements=r_text,
        )

    if not one_sample:
        return result(Tier.NOT_CHECKABLE, (
            "A plot can honestly differ from the reported statistics when it pools groups, repeats "
            "time points or shows another sample; declare one_sample (the plot shows one sample, the "
            "one the statistics describe) to run the check. Nothing was tested."
        ))
    if k < 0:
        return result(Tier.NOT_CHECKABLE, (
            f"The plot shows {len(marks)} marks (markers and overlap blobs) for n = {n}, so the marks "
            "cannot each hold a participant and nothing can be bounded. More marks than n is the flag "
            "of scatter-count (catalogue no. 25): run that check. Nothing was tested here."
        ))

    parts: list[tuple[Tier, str]] = []
    lines: list[str] = []
    for name, value in reported.items():
        axis, suffix = name.split("_")
        label, p = next((lab, q) for s, lab, q in _STATISTICS if s == suffix)
        what = f"{label} of {axis.upper()}"
        i = 0 if axis == "x" else 1
        values = [m[i] for m in marks[:len(markers)]]
        axis_blobs = [(m[i], e[i]) for m, e in zip(marks[len(markers):], extents)]
        if p is None:
            bounds = {0: mean_bounds(values, tol[axis], n, axis_blobs)}
        else:
            bounds = {t: quantile_bounds(values, tol[axis], n, p, t, axis_blobs) for t in _TYPES}
        lo, hi = min(b[0] for b in bounds.values()), max(b[1] for b in bounds.values())
        rounded = [t for t, b in bounds.items() if _overlaps(*b, value.conventional())]
        either = [t for t, b in bounds.items() if _overlaps(*b, value.rounded_or_truncated())]
        span = _bound_text(lo, hi) + (" (any quantile type, R types 1-9)" if p is not None else "")
        if rounded:
            tier = Tier.FEASIBLE
            fits = "fits" if p is None else f"fits {_types_text(rounded)}"
            parts.append((tier, f"the {what} {value.text} fits"))
        elif either:
            tier = Tier.UNUSUAL_ROUNDING
            fits = "fits only if truncated" if p is None else f"fits {_types_text(either)} only if truncated"
            parts.append((tier, f"the {what} {value.text} fits only if it was truncated instead of rounded"))
        else:
            tier = Tier.INFEASIBLE
            fits = "fits no placement" if p is None else "fits no type"
            parts.append((tier, (
                f"the {what} {value.text} lies outside {_bound_text(lo, hi)}, its bounds over every "
                "placement of the hidden points within the tolerance"
                + (" under every quantile type" if p is not None else "")
            )))
        lines.append(f"{what} {value.text}: {span}, {fits}")

    notes: list[Note] = []
    r_text = ""
    if r is not None:
        r_text, note = _r_note(marks, k, r)
        notes += [note] if note else []

    if not parts:
        return result(
            Tier.NOT_CHECKABLE,
            "Only r was given, and r is only ever a note, never a flag. Nothing was tested.",
            r_text=r_text, notes=notes,
        )
    tier = next(t for t in _ORDER if any(p[0] is t for p in parts))
    failed = [text for t, text in parts if t is not Tier.FEASIBLE]
    passed = [text for t, text in parts if t is Tier.FEASIBLE]
    sentences = []
    if failed:
        sentences.append("; ".join(failed))
    if passed:
        sentences.append(("but " if failed else "") + "; ".join(passed))
    hidden = f"{k} point{'s' if k != 1 else ''} hidden"
    explanation = f"At the declared tolerance ({tolerance}), with {hidden}: " + "; ".join(sentences) + "."
    return result(tier, explanation, tuple(reported), tuple(lines), r_text, notes)
