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
