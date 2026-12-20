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
