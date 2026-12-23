"""Pixel <-> data mapping from two ticks per axis (hand-worked)."""

import pytest

from reader import calibrate


def test_x_axis_maps_linearly_between_two_ticks():
    # Ticks at px 100 -> 0 and px 500 -> 1000: 2.5 data units per pixel,
    # so px 300 is halfway, 500; px 20 is 80 px left of 0, i.e. -200.
    axis = calibrate(100, 500, 0, 1000)
    assert axis.to_data(300) == pytest.approx(500)
    assert axis.to_data(20) == pytest.approx(-200)
    assert axis.units_per_px == pytest.approx(2.5)
    assert axis.to_px(750) == pytest.approx(400)


def test_y_axis_inverted_rows_grow_downward():
    # Row 400 -> 0 and row 100 -> 30: going up 300 rows adds 30, so row 250
    # is 15 and row 410 is -1. Units per pixel is a size, so positive (0.1).
    axis = calibrate(400, 100, 0, 30)
    assert axis.to_data(250) == pytest.approx(15)
    assert axis.to_data(410) == pytest.approx(-1)
    assert axis.units_per_px == pytest.approx(0.1)


def test_same_pixel_for_both_ticks_is_rejected():
    with pytest.raises(ValueError):
        calibrate(100, 100, 0, 1)
