"""Scatter markers from tiny synthetic images drawn here by hand.

Every image is white (255) with a 1-px black frame at rows/columns 10 and
190. Calibration: x px 10 -> 0, px 190 -> 180, so x = column - 10;
y row 190 -> 0, row 10 -> 180, so y = 190 - row. One data unit per pixel.
"""

import numpy as np
import pytest

from reader import Calibration, Frame, calibrate, read_scatter

FRAME = Frame(left=10, top=10, right=190, bottom=190)
CAL = Calibration(x=calibrate(10, 190, 0, 180), y=calibrate(190, 10, 0, 180))


def flat(pairs):
    return [v for pair in sorted(pairs) for v in pair]


def blank():
    img = np.full((200, 200), 255, dtype=np.uint8)
    img[10, 10:191] = 0
    img[190, 10:191] = 0
    img[10:191, 10] = 0
    img[10:191, 190] = 0
    return img


def square(img, col, row, size, value=0):
    h = size // 2
    img[row - h : row + h + 1, col - h : col + h + 1] = value


def test_three_markers_and_one_overlap_blob():
    img = blank()
    square(img, 50, 150, 5)   # data (40, 40)
    square(img, 100, 100, 5)  # data (90, 90)
    square(img, 150, 60, 5)   # data (140, 130)
    square(img, 60, 60, 15)   # 9x the area of a marker: data (50, 130)
    result = read_scatter(img, FRAME, CAL)

    assert flat((p.x, p.y) for p in result.points) == pytest.approx(
        [40, 40, 90, 90, 140, 130]
    )
    assert flat((p.col, p.row) for p in result.points) == pytest.approx(
        [50, 150, 100, 100, 150, 60]
    )
    # The blob is reported, never counted as several points.
    assert len(result.overlaps) == 1
    assert (result.overlaps[0].x, result.overlaps[0].y) == pytest.approx((50, 130))
    # Half a marker (5 px wide -> 2.5) plus half a pixel (0.5), at 1 unit/px.
    assert result.tolerance_x == pytest.approx(3.0)
    assert result.tolerance_y == pytest.approx(3.0)


def test_calibration_scales_points_and_tolerance():
    # Same marker, x axis now 10 units per pixel: px 10 -> 0, px 190 -> 1800.
    img = blank()
    square(img, 50, 150, 5)
    square(img, 100, 100, 5)
    cal = Calibration(x=calibrate(10, 190, 0, 1800), y=CAL.y)
    result = read_scatter(img, FRAME, cal)
    assert sorted(p.x for p in result.points) == pytest.approx([400, 900])
    assert result.tolerance_x == pytest.approx(30.0)


def test_thin_line_through_the_plot_is_not_a_point():
    # A fitted line (1 px wide) crossing the frame and touching a marker.
    img = blank()
    for c in range(11, 190):
        img[200 - c, c] = 0  # diagonal from bottom-left to top-right
    square(img, 100, 100, 5)  # sits on the line
    square(img, 50, 120, 5)   # off the line: data (40, 70)
    result = read_scatter(img, FRAME, CAL)
    assert flat((p.x, p.y) for p in result.points) == pytest.approx([40, 70, 90, 90])
    assert result.overlaps == []


def test_specks_smaller_than_a_marker_are_ignored():
    img = blank()
    square(img, 50, 150, 5)
    square(img, 100, 100, 5)
    square(img, 150, 60, 5)
    img[80, 80] = 0  # a 1-px speck (JPEG noise, a text dot)
    img[120:122, 30:32] = 0  # 2x2
    result = read_scatter(img, FRAME, CAL)
    assert len(result.points) == 3


def ring(img, col, row, size):
    """An open square marker: a 1-px outline, ``size`` px across."""
    h = size // 2
    img[row - h : row + h + 1, col - h : col + h + 1] = 0
    img[row - h + 1 : row + h, col - h + 1 : col + h] = 255


def test_open_markers_are_read_as_filled():
    img = blank()
    ring(img, 50, 150, 7)   # data (40, 40)
    ring(img, 100, 100, 7)  # data (90, 90)
    ring(img, 150, 60, 7)   # data (140, 130)
    result = read_scatter(img, FRAME, CAL)
    assert flat((p.x, p.y) for p in result.points) == pytest.approx(
        [40, 40, 90, 90, 140, 130]
    )
    assert result.overlaps == []


def test_gridline_cells_are_not_filled_as_markers():
    # Dark gridlines every 45 px enclose 44x44 cells: holes, but far larger
    # than a marker's, so they stay empty.
    img = blank()
    for k in (55, 100, 145):
        img[k, 11:190] = 0
        img[11:190, k] = 0
    square(img, 30, 170, 7)   # data (20, 20), clear of the grid
    square(img, 120, 80, 7)   # data (110, 110)
    result = read_scatter(img, FRAME, CAL)
    assert flat((p.x, p.y) for p in result.points) == pytest.approx([20, 20, 110, 110])


def test_lines_thicker_than_three_px_are_removed_when_markers_are_large():
    # 11-px markers (a high-resolution image) and a 5-px-thick fitted line.
    # The opening scales with the marker (0.6 x 11 -> 7 px), so the line goes.
    img = blank()
    for c in range(12, 189):
        img[200 - c - 2 : 200 - c + 3, c] = 0
    square(img, 50, 120, 11)  # data (40, 70)
    square(img, 140, 150, 11)  # data (130, 40)
    square(img, 160, 40, 11)   # on the line: data (150, 150)
    result = read_scatter(img, FRAME, CAL)
    assert flat((p.x, p.y) for p in result.points) == pytest.approx(
        [40, 70, 130, 40, 150, 150]
    )
    assert result.overlaps == []
    assert result.marker_px == 11


def test_marks_inside_an_excluded_box_are_ignored():
    # A legend symbol in the top-left corner, boxed out by the user as
    # (col0, row0, col1, row1), inclusive.
    img = blank()
    square(img, 30, 25, 5)    # legend symbol
    square(img, 50, 150, 5)   # data (40, 40)
    square(img, 100, 100, 5)  # data (90, 90)
    result = read_scatter(img, FRAME, CAL, exclude=[(15, 15, 80, 40)])
    assert flat((p.x, p.y) for p in result.points) == pytest.approx([40, 40, 90, 90])


def test_two_heavily_overlapping_markers_are_an_overlap_not_a_point():
    # Two 7x7 markers 3 px apart make a 10x7 blob: only 70/49 = 1.4 times a
    # marker's area, but 3 px longer than a marker is wide, so an overlap.
    img = blank()
    square(img, 50, 150, 7)   # data (40, 40)
    square(img, 100, 100, 7)  # data (90, 90)
    square(img, 150, 60, 7)   # data (140, 130)
    square(img, 57, 120, 7)
    square(img, 60, 120, 7)   # union: columns 54-63, rows 117-123
    result = read_scatter(img, FRAME, CAL)
    assert flat((p.x, p.y) for p in result.points) == pytest.approx(
        [40, 40, 90, 90, 140, 130]
    )
    assert len(result.overlaps) == 1
    assert (result.overlaps[0].x, result.overlaps[0].y) == pytest.approx((48.5, 70))
