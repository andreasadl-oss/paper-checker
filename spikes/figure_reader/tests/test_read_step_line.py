"""Empirical ROC staircases drawn here by hand.

White 200x200 image, 1-px black frame at rows/columns 10 and 190.
Calibration: x px 30 -> 0, px 170 -> 1; y row 170 -> 0, row 30 -> 1.
So data (fpr, sens) sits at column 30 + 140 fpr, row 170 - 140 sens.
"""

import numpy as np
import pytest

from reader import Calibration, Frame, calibrate, read_step_line

FRAME = Frame(left=10, top=10, right=190, bottom=190)
CAL = Calibration(x=calibrate(30, 170, 0, 1), y=calibrate(170, 30, 0, 1))


def blank():
    img = np.full((200, 200), 255, dtype=np.uint8)
    img[10, 10:191] = 0
    img[190, 10:191] = 0
    img[10:191, 10] = 0
    img[10:191, 190] = 0
    return img


def px(fpr, sens):
    return 30 + 140 * fpr, 170 - 140 * sens


def draw_path(img, corners, width=1):
    """Axis-aligned segments between data corners, ``width`` px thick."""
    h = width // 2
    for (x0, y0), (x1, y1) in zip(corners, corners[1:]):
        c0, r0 = (round(v) for v in px(x0, y0))
        c1, r1 = (round(v) for v in px(x1, y1))
        img[min(r0, r1) - h : max(r0, r1) + h + 1, min(c0, c1) - h : max(c0, c1) + h + 1] = 0


def flat(corners):
    return [v for c in corners for v in c]


STAIR = [(0, 0), (0, 0.5), (0.5, 0.5), (0.5, 1), (1, 1)]  # n_pos = 2, n_neg = 2


def test_staircase_n_pos_2_n_neg_2_one_px_line():
    img = blank()
    draw_path(img, STAIR)
    result = read_step_line(img, FRAME, CAL)
    assert flat((c.x, c.y) for c in result.corners) == pytest.approx(flat(STAIR))


def test_three_px_line_gives_the_same_corners():
    img = blank()
    draw_path(img, STAIR, width=3)
    result = read_step_line(img, FRAME, CAL)
    assert flat((c.x, c.y) for c in result.corners) == pytest.approx(flat(STAIR))
    # Half the line width (1.5 px) plus half a pixel = 2 px; 1/140 per px.
    assert result.tolerance_x == pytest.approx(2 / 140)
    assert result.tolerance_y == pytest.approx(2 / 140)


def test_curve_that_starts_by_going_right():
    path = [(0, 0), (0.5, 0), (0.5, 1), (1, 1)]  # n_pos = 1, n_neg = 2
    img = blank()
    draw_path(img, path)
    result = read_step_line(img, FRAME, CAL)
    assert flat((c.x, c.y) for c in result.corners) == pytest.approx(flat(path))


def test_chance_diagonal_below_the_curve_is_ignored():
    path = [(0, 0), (0, 0.5), (0.25, 0.5), (0.25, 1), (1, 1)]  # n_pos 2, n_neg 4
    img = blank()
    for c in range(30, 171):
        img[200 - c, c] = 0  # (0,0) to (1,1): row = 170 - (c - 30)
    draw_path(img, path)
    result = read_step_line(img, FRAME, CAL)
    assert flat((c.x, c.y) for c in result.corners) == pytest.approx(flat(path))


# Axes exactly 0..1: the frame lines are the axes, so the curve's first
# vertical step runs on the left spine and its last horizontal on the top.
TIGHT = Calibration(x=calibrate(10, 190, 0, 1), y=calibrate(190, 10, 0, 1))


def tight_px(fpr, sens):
    return 10 + 180 * fpr, 190 - 180 * sens


def draw_tight(img, corners, width):
    h = width // 2
    for (x0, y0), (x1, y1) in zip(corners, corners[1:]):
        c0, r0 = (round(v) for v in tight_px(x0, y0))
        c1, r1 = (round(v) for v in tight_px(x1, y1))
        img[min(r0, r1) - h : max(r0, r1) + h + 1, min(c0, c1) - h : max(c0, c1) + h + 1] = 0


def test_curve_on_the_spines_of_tight_axes():
    img = blank()
    draw_tight(img, STAIR, width=3)
    result = read_step_line(img, FRAME, TIGHT)
    assert flat((c.x, c.y) for c in result.corners) == pytest.approx(flat(STAIR))


def test_curve_along_the_bottom_spine_then_up_the_right_one():
    path = [(0, 0), (0.5, 0), (0.5, 0.5), (1, 0.5), (1, 1)]
    img = blank()
    draw_tight(img, path, width=3)
    result = read_step_line(img, FRAME, TIGHT)
    assert flat((c.x, c.y) for c in result.corners) == pytest.approx(flat(path))


def test_thick_curve_that_starts_near_but_clear_of_the_spine():
    # 3-px line whose left end is centred at column 15, 4 px from the left
    # spine at column 10 with white between: it does not run into the spine.
    # Pixel path (15,100) -> (100,100) -> (100,40) -> (165,40); with
    # x = column - 15 and y = 190 - row: (0,90), (85,90), (85,150), (150,150).
    img = blank()
    img[99:102, 14:102] = 0
    img[39:102, 99:102] = 0
    img[39:42, 99:167] = 0
    cal = Calibration(x=calibrate(15, 165, 0, 150), y=calibrate(190, 10, 0, 180))
    result = read_step_line(img, FRAME, cal)
    assert flat((c.x, c.y) for c in result.corners) == pytest.approx(
        [0, 90, 85, 90, 85, 150, 150, 150]
    )
