"""The truth the renders are scored against, and the scoring itself."""

import numpy as np

from measure import measure_scatter
from reader import Calibration, Frame, calibrate
from render import empirical_roc


def test_empirical_roc_corners_and_auc_by_hand():
    # Scores high to low: 3 (pos), 2 (neg), 1 (pos), 0 (neg): up, right,
    # up, right. AUC: pos > neg in 3 of the 4 pairs (1 < 2 is the miss).
    corners, auc = empirical_roc([3, 1], [2, 0])
    assert corners == [(0, 0), (0, 1), (1, 1), (1, 2), (2, 2)]
    assert auc == 0.75


def test_empirical_roc_with_runs_keeps_only_turns():
    # 4, 3 pos; 2, 1 neg: straight up twice, then right twice.
    corners, auc = empirical_roc([4, 3], [2, 1])
    assert corners == [(0, 0), (0, 2), (2, 2)]
    assert auc == 1.0


def test_harness_counts_misses_and_pickups_against_the_truth():
    # Truth: three markers at pixel centres (50, 150), (100, 100), (150, 60);
    # x = column - 10, y = 190 - row. The image shows the first two, plus a
    # mark that is not data at (170, 30).
    img = np.full((200, 200), 255, dtype=np.uint8)
    img[10, 10:191] = img[190, 10:191] = 0
    img[10:191, 10] = img[10:191, 190] = 0
    for c, r in ((50, 150), (100, 100), (170, 30)):
        img[r - 2 : r + 3, c - 2 : c + 3] = 0
    truth = {
        "x": [40, 90, 140],
        "y": [40, 90, 130],
        "col": [50, 100, 150],
        "row": [150, 100, 60],
        "marker_px": 5.0,
    }
    cal = Calibration(x=calibrate(10, 190, 0, 180), y=calibrate(190, 10, 0, 180))
    row = measure_scatter(img, truth, Frame(10, 10, 190, 190), cal)
    assert row["n_read"] == 3
    assert row["isolated_missed"] == 1
    assert row["false_pickups"] == 1
    assert row["count_exact"] == 0
    assert row["pos_err_px_max"] == 0
