"""Tests for ROC curves read from a figure (catalogue A5, a DTA addition).

An empirical ROC curve of one test on n_pos and n_neg participants moves up
in steps of 1/n_pos and across in steps of 1/n_neg: every corner is a grid
point (FP / n_neg, TP / n_pos), a 2x2 table at one cutoff. The check takes
the curve's corners as digitised, in data units (x = 1 - specificity, y =
sensitivity), with a tolerance the user declares (the figure reader states
it: half the line width plus half a pixel; docs/spikes/figure-reader.md).

Snapping rule (issue 39, kept in the go decision on issue 36): an axis
snaps only when its step is wider than twice the tolerance; then at most
one grid value lies within the tolerance of a corner. Otherwise the corner
is shown as the range of counts within the tolerance.

The book has no ROC example; every example here is invented (ADR 0010) and
worked by hand in the comments.
"""

import random
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP
from fractions import Fraction as F

import pytest
from scipy.stats import mannwhitneyu

from dtacheck.checks.roc_curve import check_roc_curve, snap_corners
from dtacheck.errors import InputError
from dtacheck.reported import Reported
from dtacheck.result import Tier
from rounding import round_fraction

# The invented table, n_pos = 4, n_neg = 5. Test scores from highest to
# lowest belong to P P N P N N P N N (no ties). Lowering the cutoff one
# participant at a time, (FP, TP) runs
#   (0,0) (0,1) (0,2) (1,2) (1,3) (2,3) (3,3) (3,4) (4,4) (5,4).
# The corners (where the staircase turns) are (FP, TP) = (0,2) (1,2) (1,3)
# (3,3) (3,4), between the ends (0,0) and (5,4); in data units
#   (0, .5) (.2, .5) (.2, .75) (.6, .75) (.6, 1).
# Digitised with small offsets, each within 0.02 of its grid point:
DIGITISED = [
    ("0.004", "0.493"),
    ("0.207", "0.508"),
    ("0.196", "0.744"),
    ("0.603", "0.757"),
    ("0.592", "0.991"),
]
SNAPPED = [(2, 0), (2, 1), (3, 1), (3, 3), (4, 3)]  # (TP, FP)


# Steps 1/5 = 0.2 and 1/4 = 0.25 are both wider than 2 × 0.02 = 0.04, so
# both axes snap. E.g. corner 1: FP/5 within 0.02 of 0.004 means FP/5 in
# [-0.016, 0.024], FP = 0; TP/4 in [0.473, 0.513], TP = 2 (0.5).
def test_snap_corners_small_table_snaps_exactly():
    corners = snap_corners(DIGITISED, n_pos=4, n_neg=5, tolerance=F("0.02"))
    assert [c.counts for c in corners] == SNAPPED


# n_pos = 200, tolerance 0.01: the TP step 1/200 = 0.005 is not wider than
# 2 × 0.01 = 0.02, so TP does not snap. A corner at (0.2, 0.5): TP/200 in
# [0.49, 0.51], TP 98 to 102 (a range); FP/5 in [0.19, 0.21], FP = 1.
def test_snap_corners_fine_grid_gives_ranges():
    [corner] = snap_corners([("0.2", "0.5")], n_pos=200, n_neg=5, tolerance=F("0.01"))
    assert corner.counts is None
    assert corner.tp == range(98, 103)
    assert corner.fp == range(1, 2)


def roc(corners=DIGITISED, **given):
    inputs = {"n_pos": 4, "n_neg": 5, "tolerance": "0.02", "empirical_curve": True, **given}
    for name in ("sensitivity", "specificity", "auc"):
        if name in inputs:
            inputs[name] = Reported(inputs[name])
    return check_roc_curve(corners=corners, **inputs)


# (i) Every part passes on the invented curve.
# (a) Every corner snaps to a grid point (above).
# (b) Along the curve the snapped (FP, TP) never fall: FP 0 0 1 1 3 3,
#     TP 2 2 3 3 4 (with the ends (0,0) and (5,4)).
# (c) Reported operating point 75% / 80%: sensitivity 75% of 4 is TP = 3
#     ([.745, .755] × 4 = [2.98, 3.02]), specificity 80% of 5 is TN = 4, FP = 1:
#     (FP, TP) = (1, 3), the third corner.
# (d) Trapezoid rule over (0,0) (0,.5) (.2,.5) (.2,.75) (.6,.75) (.6,1) (1,1):
#     0 + .2 × .5 + 0 + .4 × .75 + 0 + .4 × 1 = .1 + .3 + .4 = .8, exact
#     because every corner snaps. (Check: Mann-Whitney, the five negatives
#     have 2, 3, 3, 4, 4 positives above them: 16 / 20 = .8.) Printed ".80"
#     stands for [.795, .805], which holds .8.
def test_curve_from_small_table_passes_every_part():
    r = roc(sensitivity="75%", specificity="80%", auc=".80")
    assert r.tier is Tier.FEASIBLE
    assert r.inputs_tested == ("corners", "n_pos", "n_neg", "sensitivity", "specificity", "auc")
    assert r.auc_from_curve == "4/5 = 0.8 (trapezoid rule, exact: every corner snaps)"
    assert r.corners[2] == "corner 3 (0.196, 0.744): TP=3 FP=1"
    assert r.tolerance == "0.02 (declared)"
    assert r.experimental


# (c) A cutoff need not be a corner: sensitivity 75%, specificity 60% is
# (FP, TP) = (2, 3), on the horizontal run from corner 3 (1, 3) to corner 4
# (3, 3), so it is on the curve.
def test_operating_point_between_corners_is_on_the_curve():
    r = roc(sensitivity="75%", specificity="60%")
    assert r.tier is Tier.FEASIBLE
    assert "TP=3 FP=2" in r.operating_point and "on the curve" in r.operating_point


# (ii) Sensitivity 50%, specificity 60%: TP = 2 ([.495, .505] × 4), TN = 3,
# FP = 2. (FP, TP) = (2, 2). The curve's only points at FP = 2 are on the
# run from (1, 3) to (3, 3), at TP = 3; at TP = 2 it runs from FP 0 to 1. So
# (2, 2) is not on the curve; truncation gives the same counts. INFEASIBLE.
def test_operating_point_off_the_curve_is_infeasible():
    r = roc(sensitivity="50%", specificity="60%", auc=".80")
    assert r.tier is Tier.INFEASIBLE
    assert r.operating_point == "TP=2 FP=2 (sensitivity 50%, specificity 60%): none on the curve"
    assert "operating point" in r.explanation and "not on the curve" in r.explanation
    assert r.inputs_tested == ("corners", "n_pos", "n_neg", "sensitivity", "specificity", "auc")


# (ii-b) Sensitivity 60%, specificity 80%: TP / 4 would have to lie in
# [.595, .605], TP in [2.38, 2.42], or truncated in [.60, .61), TP in
# [2.4, 2.44): no whole TP. So the point fits no 2x2 table with n_pos = 4
# and n_neg = 5, whatever the curve: INFEASIBLE, as cutoff-table flags a
# row that fits no table (the operating point is entered only here).
def test_operating_point_that_fits_no_table_is_infeasible():
    r = roc(sensitivity="60%", specificity="80%")
    assert r.tier is Tier.INFEASIBLE
    assert r.operating_point == "sensitivity 60%, specificity 80% fits no 2x2 table with n_pos = 4 and n_neg = 5"
    assert "fits no 2x2 table" in r.explanation
    assert r.inputs_tested == ("corners", "n_pos", "n_neg", "sensitivity", "specificity")


# (iii) Corner 3 read at (0.3, 0.744) in place of (0.196, 0.744). FP / 5 is 0.2
# or 0.4; both are 0.1 from 0.3, beyond the tolerance 0.02. No grid point fits:
# the curve cannot be empirical on n_neg = 5. INFEASIBLE.
def test_corner_between_grid_points_is_infeasible():
    corners = [*DIGITISED[:2], ("0.3", "0.744"), *DIGITISED[3:]]
    r = roc(corners)
    assert r.tier is Tier.INFEASIBLE
    assert r.corners[2] == "corner 3 (0.3, 0.744): TP=3, no FP within the tolerance"
    assert "corner 3 lies on no grid point (FP / 5, TP / 4)" in r.explanation


# (iv) The AUC under the curve is exactly .8 (worked in (i)). A printed
# ".85" stands for [.845, .855], truncated [.85, .86), rounded twice
# [.8445, .8555]: none holds .8.
# INFEASIBLE. A printed ".8" ([.75, .85]) fits.
def test_printed_auc_outside_the_curve_area_is_infeasible():
    r = roc(auc=".85")
    assert r.tier is Tier.INFEASIBLE
    assert r.auc_from_curve == "4/5 = 0.8 (trapezoid rule, exact: every corner snaps)"
    assert "cannot give .85 under conventional rounding, truncation or rounding twice" in r.explanation
    assert roc(auc=".8").tier is Tier.FEASIBLE


# (v) A curve drawn going down: corners (0, .75) (.4, .75) (.4, .5) (1, .5),
# snapping to (FP, TP) = (0, 3) (2, 3) (2, 2) (5, 2). From corner 2 to 3 TP
# falls from 3 to 2: cutoff-table's monotone test (TP never rises at a
# stricter cutoff) fails. INFEASIBLE, corners 2 and 3 named.
def test_corners_that_fall_are_infeasible():
    r = roc([("0", "0.75"), ("0.4", "0.75"), ("0.4", "0.5"), ("1", "0.5")])
    assert r.tier is Tier.INFEASIBLE
    assert r.order == (
        "corners 2 and 3: TP 3 and FP 2 at corner 2, TP 2 and FP 2 at corner 3; "
        "along an empirical ROC curve neither TP nor FP ever falls"
    )
    assert "the curve falls (corners 2 and 3)" in r.explanation
    assert r.notes == ()  # reversed, TP 2 then 3 fits but FP 5 then 2 falls: no note


# The invented curve entered from (1, 1) down: reversed it fits, so the flag
# carries the note fits-reversed-order (as in cutoff-table).
def test_corners_entered_backwards_carry_a_note():
    r = roc(DIGITISED[::-1])
    assert r.tier is Tier.INFEASIBLE
    assert [n.code for n in r.notes] == ["fits-reversed-order"]


# (vi) Without the declaration the curve may be smoothed (binormal) or one of
# several: nothing tested.
def test_not_declared_empirical_is_not_checkable():
    r = roc(empirical_curve=False, auc=".85")
    assert r.tier is Tier.NOT_CHECKABLE
    assert r.inputs_tested == ()
    assert "empirical_curve" in r.explanation


# --- Corners that do not snap ------------------------------------------------
# n_pos = 4, n_neg = 50, tolerance 0.02. TP steps 0.25 > 0.04 snap; FP steps
# 1/50 = 0.02 are not wider than 0.04, so FP is a range. True curve:
# (0,0) up to (0, .5), across to (.5, .5), up to (.5, 1), across to (1, 1);
# AUC .5 × .5 + .5 × 1 = .75. Read corners (0, .5) (.5, .5) (.5, 1):
#   corner 1: FP/50 in [-.02, .02], FP 0 to 1; TP 2
#   corner 2: FP/50 in [.48, .52], FP 24 to 26; TP 2
#   corner 3: FP 24 to 26; TP 4
WIDE = [("0", "0.5"), ("0.5", "0.5"), ("0.5", "1")]


def wide(**given):
    return roc(WIDE, n_neg=50, **given)


# AUC bounds. With the ends (0,0) and (50,4) and corners (f1,2) (f2,2) (f3,4),
# f1 <= f2 <= f3, the area of a monotone path between two points lies between
# the lower staircase (y of the first × Δx) and the upper (y of the second ×
# Δx). In units of 1/(4 × 50) = 1/200:
#   least    0·f1 + 2(f2-f1) + 2(f3-f2) + 4(50-f3) = 200 - 2 f1 - 2 f3,
#            least at f1 = 1, f3 = 26: 146, so .73;
#   greatest 2 f1 + 2(f2-f1) + 4(f3-f2) + 4(50-f3) = 200 - 2 f2,
#            greatest at f2 = 24: 152, so .76.
# ".75" ([.745, .755]) and ".76" ([.755, .765]) fit; ".77" ([.765, .775],
# truncated [.77, .78)) and ".72" ([.715, .725], truncated [.72, .73), open at
# .73) are outside [.73, .76].
@pytest.mark.parametrize("printed, tier", [
    (".75", Tier.FEASIBLE), (".76", Tier.FEASIBLE), (".77", Tier.INFEASIBLE), (".72", Tier.INFEASIBLE),
])
def test_auc_bounds_when_corners_do_not_snap(printed, tier):
    r = wide(auc=printed)
    assert r.tier is tier
    assert r.auc_from_curve == "0.73 to 0.76 (bounds over every empirical curve within the tolerance)"
    assert r.corners[1] == "corner 2 (0.5, 0.5): TP=2, FP 24 to 26"
    assert [n.code for n in r.notes] == ["not-snapped"]


# Operating point with ranges: any cutoff between two corners lies in the box
# from the first's lowest to the second's highest counts.
#   Sensitivity 50%, specificity 80%: TP 2, TN 40, FP 10. Box from corner 1
#   to corner 2: FP 0 to 26, TP 2 to 2. Inside: fits.
#   Sensitivity 25%, specificity 90%: TP 1, FP 5. Boxes: (0,0)-corner 1 FP 0
#   to 1; corner 1-2 TP 2 only; corner 2-3 FP 24 to 26; corner 3-(50,4) TP 4
#   only. Outside every box: INFEASIBLE.
def test_operating_point_with_ranges():
    assert wide(sensitivity="50%", specificity="80%").tier is Tier.FEASIBLE
    r = wide(sensitivity="25%", specificity="90%")
    assert r.tier is Tier.INFEASIBLE
    assert "not within the tolerance of the curve" in r.explanation


# With n_pos = 200 and n_neg = 200 at tolerance 0.01 neither axis snaps: a
# single corner can fail nothing, and with no operating point or AUC nothing
# was tested (ADR 0012).
def test_nothing_can_fail_is_not_checkable():
    r = roc([("0.2", "0.5")], n_pos=200, n_neg=200, tolerance="0.01")
    assert r.tier is Tier.NOT_CHECKABLE
    assert r.inputs_tested == ()


@pytest.mark.parametrize("given, message", [
    ({"tolerance": "0"}, "tolerance must be above 0"),
    ({"tolerance": "abc"}, "tolerance must be a number"),
    ({"n_pos": 0}, "n_pos must be at least 1"),
    ({"corners": []}, "at least one corner"),
    ({"corners": [("0.5", "1.2")]}, "outside the unit square"),
    ({"corners": [("0.5",)]}, "corner 1 must be two numbers"),
    ({"sensitivity": "75%"}, "give both sensitivity and specificity"),
    ({"auc": "1.2"}, "auc must be between 0 and 1"),
])
def test_input_errors(given, message):
    with pytest.raises(InputError, match=message):
        roc(**given)


# --- Property test: an honest curve read within the tolerance is never flagged -----
# Scores on a coarse scale (ties: diagonal runs) or continuous; the curve's
# points at every distinct cutoff, collinear interior points dropped (the
# corners), each read with an error of at most the tolerance on each axis.
# The operating point is the 2x2 table at a random cutoff; the AUC is SciPy's
# Mann-Whitney U / (n_pos n_neg), independent of the code. Values are rounded
# conventionally, so the result must be FEASIBLE or NOT_CHECKABLE.
def _corners(pos, neg):
    points = [(0, 0)]
    for t in sorted(set(pos) | set(neg), reverse=True):
        points.append((sum(v >= t for v in neg), sum(v >= t for v in pos)))
    corners = [points[0]]
    for a, b in zip(points[1:], points[2:]):
        o = corners[-1]
        if (a[0] - o[0]) * (b[1] - o[1]) != (a[1] - o[1]) * (b[0] - o[0]):
            corners.append(a)
    corners.append(points[-1])
    return points, corners


def test_property_honest_curves_never_flag():
    rng = random.Random(20261220)
    for _ in range(400):
        n_pos, n_neg = rng.randint(1, 40), rng.randint(1, 40)
        levels = rng.choice([4, 8, 10_000])
        pos = [rng.randrange(levels) + rng.randrange(3) for _ in range(n_pos)]
        neg = [rng.randrange(levels) for _ in range(n_neg)]
        points, corners = _corners(pos, neg)
        if rng.random() < 0.5:
            corners = corners[1:-1] or corners  # the ends may be left out
        tol = F(rng.choice(["0.005", "0.01", "0.02"]))
        steps = int(tol * 10_000)

        def read(count, n):
            return F(count, n) + F(rng.randint(-steps, steps), 10_000)

        read_corners = [(read(fp, n_neg), read(tp, n_pos)) for fp, tp in corners]
        fp, tp = rng.choice(points)
        u = mannwhitneyu(pos, neg, alternative="two-sided").statistic
        auc = F(round(2 * u), 2 * n_pos * n_neg)
        mode = rng.choice([ROUND_HALF_UP, ROUND_HALF_EVEN])
        r = check_roc_curve(
            corners=read_corners, tolerance=tol, n_pos=n_pos, n_neg=n_neg, empirical_curve=True,
            sensitivity=Reported(round_fraction(F(100 * tp, n_pos), rng.randint(0, 2), mode) + "%"),
            specificity=Reported(round_fraction(F(100 * (n_neg - fp), n_neg), rng.randint(0, 2), mode) + "%"),
            auc=Reported(round_fraction(auc, rng.choice([2, 3]), mode)),
        )
        assert r.tier in (Tier.FEASIBLE, Tier.NOT_CHECKABLE), (pos, neg, read_corners, r)
