"""A small figure reader (spike for ticket #36; not part of dtacheck).

Reads filled scatter markers and an empirical (step) ROC line from a raster
image of a plot with linear axes. The user supplies two tick values per axis
(four numbers); the reader finds the plot frame and the tick marks, or takes
them as given. Pixel coordinates are (column, row), rows growing downward.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import ndimage


@dataclass(frozen=True)
class Axis:
    """A linear map between pixel positions and data values on one axis."""

    px_a: float
    px_b: float
    val_a: float
    val_b: float

    @property
    def _slope(self) -> float:
        return (self.val_b - self.val_a) / (self.px_b - self.px_a)

    @property
    def units_per_px(self) -> float:
        return abs(self._slope)

    def to_data(self, px: float) -> float:
        return self.val_a + (px - self.px_a) * self._slope

    def to_px(self, value: float) -> float:
        return self.px_a + (value - self.val_a) / self._slope


def calibrate(px_a: float, px_b: float, val_a: float, val_b: float) -> Axis:
    """Two tick pixel positions and their typed values -> the axis map."""
    if px_a == px_b:
        raise ValueError("the two ticks must be at different pixel positions")
    if val_a == val_b:
        raise ValueError("the two ticks must have different values")
    return Axis(float(px_a), float(px_b), float(val_a), float(val_b))


@dataclass(frozen=True)
class Calibration:
    """The two axis maps of one figure."""

    x: Axis
    y: Axis


@dataclass(frozen=True)
class Frame:
    """The plot frame: pixel column/row of the left, top, right, bottom lines.

    Only pixels strictly inside it (and ``margin`` px away from it) are read.
    """

    left: int
    top: int
    right: int
    bottom: int


@dataclass(frozen=True)
class Point:
    """One distinct marker: data position and pixel position (provenance)."""

    x: float
    y: float
    col: float
    row: float
    area: int


@dataclass(frozen=True)
class ScatterResult:
    points: list[Point]
    overlaps: list[Point]  # blobs much larger than a marker: never counted
    tolerance_x: float
    tolerance_y: float
    marker_px: float  # typical marker width in pixels
    calibration: Calibration


def to_gray(image) -> np.ndarray:
    """2-D array of grey levels 0 (black) .. 255 (white)."""
    a = np.asarray(image, dtype=float)
    if a.ndim == 3:
        if a.shape[2] == 4:  # RGBA on white
            alpha = a[..., 3:4] / 255.0
            a = a[..., :3] * alpha + 255.0 * (1 - alpha)
        a = a[..., :3] @ np.array([0.299, 0.587, 0.114])
    return a


def _interior(shape, frame: Frame, margin: int) -> np.ndarray:
    mask = np.zeros(shape, dtype=bool)
    mask[
        frame.top + 1 + margin : frame.bottom - margin,
        frame.left + 1 + margin : frame.right - margin,
    ] = True
    return mask


def read_scatter(
    image,
    frame: Frame,
    calibration: Calibration,
    *,
    ink_below: float = 128,
    opening: int = 3,
    margin: int = 1,
    overlap_factor: float = 1.8,
    speck_factor: float = 0.3,
) -> ScatterResult:
    """Find filled markers inside the frame, one centroid each.

    Ink is any pixel darker than ``ink_below``. A binary opening with a
    square of ``opening`` px removes lines thinner than that (a fitted line,
    gridlines) and keeps filled markers. Components of more than
    ``overlap_factor`` times the median area are overlaps; below
    ``speck_factor`` times it, specks.
    """
    gray = to_gray(image)
    ink = (gray < ink_below) & _interior(gray.shape, frame, margin)
    if opening > 1:
        ink = ndimage.binary_opening(ink, structure=np.ones((opening, opening)))
    labels, n = ndimage.label(ink)
    if n == 0:
        return ScatterResult([], [], 0.0, 0.0, 0.0, calibration)
    idx = np.arange(1, n + 1)
    areas = ndimage.sum_labels(ink, labels, idx)
    centres = ndimage.center_of_mass(ink, labels, idx)
    slices = ndimage.find_objects(labels)
    typical = float(np.median(areas))
    points, overlaps, widths = [], [], []
    for area, (row, col), sl in zip(areas, centres, slices):
        if area < speck_factor * typical:
            continue
        p = Point(
            calibration.x.to_data(col), calibration.y.to_data(row), col, row, int(area)
        )
        if area > overlap_factor * typical:
            overlaps.append(p)
        else:
            points.append(p)
            widths.append(max(sl[0].stop - sl[0].start, sl[1].stop - sl[1].start))
    marker = float(np.median(widths)) if widths else 0.0
    half = marker / 2 + 0.5
    return ScatterResult(
        points,
        overlaps,
        half * calibration.x.units_per_px,
        half * calibration.y.units_per_px,
        marker,
        calibration,
    )


@dataclass(frozen=True)
class Corner:
    """A corner of a step line: data position and pixel position."""

    x: float
    y: float
    col: float
    row: float


@dataclass(frozen=True)
class StepLineResult:
    corners: list[Corner]
    tolerance_x: float
    tolerance_y: float
    line_px: float  # estimated line width in pixels
    calibration: Calibration


def _top_runs(ink: np.ndarray):
    """Per column with ink: (column, top row, bottom row) of the topmost run."""
    runs = []
    for col in np.flatnonzero(ink.any(axis=0)):
        column = ink[:, col]
        top = int(np.argmax(column))
        gaps = np.flatnonzero(~column[top:])
        bottom = top + (int(gaps[0]) if gaps.size else column.size - top) - 1
        runs.append((int(col), top, bottom))
    return runs


def read_step_line(
    image,
    frame: Frame,
    calibration: Calibration,
    *,
    ink_below: float = 128,
    margin: int = 1,
) -> StepLineResult:
    """Corners of an empirical ROC (a monotone staircase) inside the frame.

    Per column, the topmost contiguous run of ink is taken as the curve, so
    marks below it (a chance diagonal under a curve above it) are ignored.
    Columns whose run is taller than the line is wide are a vertical step;
    the others give the level of a horizontal step.
    """
    gray = to_gray(image)
    ink = (gray < ink_below) & _interior(gray.shape, frame, margin)
    runs = _top_runs(ink)
    if not runs:
        return StepLineResult([], 0.0, 0.0, 0.0, calibration)
    spans = np.array([b - t + 1 for _, t, b in runs])
    width = float(np.median(spans))
    half_w = (width - 1) / 2

    # Group consecutive vertical columns into one vertical segment each.
    segments: list[list[tuple[int, int, int]]] = []
    for run in runs:
        col, top, bottom = run
        if bottom - top + 1 > width + 1:
            if segments and segments[-1][-1][0] == col - 1:
                segments[-1].append(run)
            else:
                segments.append([run])

    verticals = []
    for seg in segments:
        x = float(np.mean([c for c, _, _ in seg]))
        upper = min(t for _, t, _ in seg) + half_w
        lower = max(b for _, _, b in seg) - half_w
        verticals.append((x, lower, upper))

    pts: list[tuple[float, float]] = []
    first_col, first_top, first_bottom = runs[0]
    if not (verticals and verticals[0][0] - first_col <= width):
        pts.append((first_col + half_w, (first_top + first_bottom) / 2))
    for x, lower, upper in verticals:
        pts.append((x, lower))
        pts.append((x, upper))
    last_col, last_top, last_bottom = runs[-1]
    if not (verticals and last_col - verticals[-1][0] <= width):
        pts.append((last_col - half_w, (last_top + last_bottom) / 2))

    corners: list[Corner] = []
    for col, row in pts:
        if corners and abs(corners[-1].col - col) < 1 and abs(corners[-1].row - row) < 1:
            continue
        corners.append(
            Corner(calibration.x.to_data(col), calibration.y.to_data(row), col, row)
        )
    half = half_w + 1  # half the line width ((w - 1)/2 + 1/2) plus half a pixel
    return StepLineResult(
        corners,
        half * calibration.x.units_per_px,
        half * calibration.y.units_per_px,
        width,
        calibration,
    )


def _longest_run(line: np.ndarray) -> tuple[int, int, int]:
    """(length, start, stop) of the longest run of True in a 1-D array."""
    padded = np.concatenate(([False], line, [False])).astype(np.int8)
    edges = np.flatnonzero(np.diff(padded))
    if edges.size == 0:
        return 0, 0, 0
    starts, stops = edges[::2], edges[1::2]
    i = int(np.argmax(stops - starts))
    return int(stops[i] - starts[i]), int(starts[i]), int(stops[i])


def _groups(indices) -> list[list[int]]:
    out: list[list[int]] = []
    for i in indices:
        if out and out[-1][-1] == i - 1:
            out[-1].append(int(i))
        else:
            out.append([int(i)])
    return out


def find_frame(image, *, ink_below: float = 128, min_fraction: float = 0.4) -> Frame:
    """The plot frame from its spines: long straight dark lines.

    A spine is a row (column) whose longest dark run covers at least
    ``min_fraction`` of the image width (height). The frame is the inner
    line of each spine. Without a top or right spine, the frame closes at
    the end of the left or bottom spine.
    """
    dark = to_gray(image) < ink_below
    h, w = dark.shape
    row_runs = [_longest_run(dark[r]) for r in range(h)]
    col_runs = [_longest_run(dark[:, c]) for c in range(w)]
    rows = _groups([r for r in range(h) if row_runs[r][0] >= min_fraction * w])
    cols = _groups([c for c in range(w) if col_runs[c][0] >= min_fraction * h])
    if not rows or not cols:
        raise ValueError("no plot frame found (no long horizontal and vertical lines)")
    bottom = rows[-1][0]
    left = cols[0][-1]
    top = rows[0][-1] if len(rows) > 1 else col_runs[left][1]
    right = cols[-1][0] if len(cols) > 1 else row_runs[bottom][2] - 1
    return Frame(left=left, top=top, right=right, bottom=bottom)


def _tick_centres(strip: np.ndarray) -> list[float]:
    return [float(np.mean(g)) for g in _groups(np.flatnonzero(strip))]


def find_ticks(
    image, frame: Frame, *, ink_below: float = 128
) -> tuple[list[float], list[float]]:
    """Outward tick marks: (x tick columns left to right, y tick rows bottom
    to top), read in the first pixel line outside each axis spine."""
    dark = to_gray(image) < ink_below
    below = frame.bottom
    while below + 1 < dark.shape[0] and dark[below + 1, frame.left + 1 : frame.right].mean() > 0.5:
        below += 1  # step over the rest of a thick spine
    left = frame.left
    while left - 1 >= 0 and dark[frame.top + 1 : frame.bottom, left - 1].mean() > 0.5:
        left -= 1
    x_strip = np.zeros(dark.shape[1], dtype=bool)
    x_strip[frame.left : frame.right + 1] = dark[below + 1, frame.left : frame.right + 1]
    y_strip = np.zeros(dark.shape[0], dtype=bool)
    y_strip[frame.top : frame.bottom + 1] = dark[frame.top : frame.bottom + 1, left - 1]
    xt = _tick_centres(x_strip)
    yt = sorted(_tick_centres(y_strip), reverse=True)
    return xt, yt
