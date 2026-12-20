"""Tests for statistics read off a scatter plot (Heathers 2025 §7.1).

A read figure gives distinct markers and overlap blobs, each at a position
in data units known to within a declared tolerance per axis, and the paper
gives n. Each mark holds at least one point; the k = n - marks points not
seen lie under some mark. A median, quartile or mean is bounded over every
placement of the hidden points and every point within its tolerance.
Invented examples are worked by hand in the comments (ADR 0010).
"""

import random
import tomllib
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP
from fractions import Fraction as F
from pathlib import Path

import pytest
from rounding import round_fraction

from dtacheck.checks.scatter_stats import (
    check_scatter_stats,
    mean_bounds,
    quantile,
    quantile_bounds,
)
from dtacheck.errors import InputError
from dtacheck.reported import Reported
from dtacheck.result import Tier


# Marks x = 1, 2, 3, 4, tolerance 0.1, n = 5: k = 1 hidden point.
# Lowest sample: every mark at its low end, the hidden point at the lowest
# low end: 0.9, 0.9, 1.9, 2.9, 3.9; the median (3rd of 5) is 1.9.
# Highest sample: 1.1, 2.1, 3.1, 4.1, 4.1; the median is 3.1.
# Types 1, 2 and 5-9 give the 3rd value for an odd n and p = 1/2 (type 7:
# 1 + (5 - 1)/2 = 3; type 1: np = 2.5, j = 2, g > 0, x_3). Two do not:
# type 3 takes the nearest even order statistic (np - 1/2 = 2, j = 2 even,
# g = 0: x_2), so 0.9 and 2.1; type 4 sits at np = 2.5, halfway between
# x_2 and x_3, so (0.9 + 1.9)/2 = 1.4 and (2.1 + 3.1)/2 = 2.6. (R:
# quantile(1:5, .5, type = 3) is 2, type = 4 is 2.5.)
def test_median_bounds_one_hidden_point():
    for qtype in (1, 2, 5, 6, 7, 8, 9):
        assert quantile_bounds([1, 2, 3, 4], F("0.1"), 5, F(1, 2), qtype) == (F("1.9"), F("3.1"))
    assert quantile_bounds([1, 2, 3, 4], F("0.1"), 5, F(1, 2), 3) == (F("0.9"), F("2.1"))
    assert quantile_bounds([1, 2, 3, 4], F("0.1"), 5, F(1, 2), 4) == (F("1.4"), F("2.6"))


# Same marks: the mean lies in [(10 + 1) - 5 x 0.1, (10 + 4) + 5 x 0.1] / 5
# = [10.5, 14.5] / 5 = [2.1, 2.9].
def test_mean_bounds_one_hidden_point():
    assert mean_bounds([1, 2, 3, 4], F("0.1"), 5) == (F("2.1"), F("2.9"))


# R's nine quantile types on 1, 2, 3, 4 (tolerance 0, nothing hidden: the
# bounds collapse to one value), Hyndman and Fan (1996), worked by hand:
# p = 1/4. Types 1-3 (discontinuous): type 1, np = 1, g = 0, x_1 = 1;
# type 2, g = 0, mean of x_1 and x_2 = 1.5; type 3, np - 1/2 = 1/2, j = 0,
# g > 0, x_1 = 1. Continuous types, position a + p(n + 1 - a - b):
# type 4 (a = 0, b = 1) 1, x_1 = 1; type 5 (1/2, 1/2) 1.5; type 6 (0, 0)
# 1.25; type 7 (1, 1) 1.75; type 8 (1/3, 1/3) 1/3 + 13/12 = 17/12;
# type 9 (3/8, 3/8) 3/8 + 17/16 = 23/16. (R prints 1, 1.5, 1, 1, 1.5,
# 1.25, 1.75, 1.416667, 1.4375.)
# p = 1/2: type 1 x_2 = 2 (g = 0); type 2 2.5; type 3 (1.5: x_2) 2;
# type 4 (position 2) 2; types 5-9 position 2.5, 2.5.
def test_quantile_types_on_one_to_four():
    q1 = [F(1), F(3, 2), F(1), F(1), F(3, 2), F(5, 4), F(7, 4), F(17, 12), F(23, 16)]
    med = [F(2), F(5, 2), F(2), F(2), *[F(5, 2)] * 5]
    for qtype in range(1, 10):
        assert quantile_bounds([4, 2, 3, 1], 0, 4, F(1, 4), qtype) == (q1[qtype - 1],) * 2
        assert quantile_bounds([4, 2, 3, 1], 0, 4, F(1, 2), qtype) == (med[qtype - 1],) * 2


# Two marks 10 and 20, tolerance 1, n = 4: k = 2 hidden. Lowest sample
# 9, 19 and two at 9: 9, 9, 9, 19; highest 11, 21 and two at 21: 11, 21,
# 21, 21. Type 7 median, position 2.5: 9 and 21; type 7 Q3, position
# 1 + 3 x 3/4 = 3.25: 9 + 0.25 x 10 = 11.5 and 21. Mean (9 + 9 + 9 + 19)/4
# = 11.5 and (11 + 63)/4 = 18.5.
def test_bounds_two_hidden_points():
    assert quantile_bounds([20, 10], 1, 4, F(1, 2), 7) == (9, 21)
    assert quantile_bounds([20, 10], 1, 4, F(3, 4), 7) == (F("11.5"), 21)
    assert mean_bounds([20, 10], 1, 4) == (F("11.5"), F("18.5"))


# Overlap blobs reach to their extent. A blob read at centre c with half-
# extent h (in data units) on an axis holds points whose centres lie inside
# its drawn extent, so each lies within h + tolerance of c (the tolerance
# covers reading the extent); a hidden point placed at the blob likewise.
# Markers 1, 2, 3 and an elongated blob at 4 with half-extent 1, tolerance
# 0.1, n = 5 (k = 1). Lowest sample: 0.9, 1.9, 2.9, the blob at 4 - 1.1 =
# 2.9, the hidden point at the lowest low end 0.9; sum 9.5, mean 1.9.
# Highest: 1.1, 2.1, 3.1, the blob at 4 + 1.1 = 5.1, hidden at 5.1; sum
# 16.5, mean 3.3. (Bounded at the blob's centre +- 0.1 only, they were
# 2.1 and 2.9: too narrow.)
def test_blob_and_points_hidden_at_it_reach_its_extent():
    assert mean_bounds([1, 2, 3], F("0.1"), 5, blobs=[(4, 1)]) == (F("1.9"), F("3.3"))


# --- The check, end to end ---------------------------------------------------
# Invented plot: markers (1, 10), (2, 20), (3, 30), (4, 40), tolerance x 0.1,
# y 0.4, n = 5 (k = 1 hidden). X median bounds per type: worked above,
# types 1, 2, 5-9 [1.9, 3.1], type 3 [0.9, 2.1], type 4 [1.4, 2.6]; so any
# type: [0.9, 3.1]. Y mean: lowest (10 + 20 + 30 + 40 + 10)/5 - 0.4 = 21.6,
# highest (10 + 20 + 30 + 40 + 40)/5 + 0.4 = 28.4.
MARKERS = [("1", "10"), ("2", "20"), ("3", "30"), ("4", "40")]


def stats(markers=MARKERS, **given):
    inputs = {"tolerance_x": "0.1", "tolerance_y": "0.4", "n": 5, "one_sample": True, **given}
    for name, value in inputs.items():
        if name.startswith(("x_", "y_")) or name == "r":
            inputs[name] = Reported(value)
    return check_scatter_stats(markers=markers, **inputs)


# A printed median 2.5 ([2.45, 2.55]) lies inside [1.9, 3.1]: fits.
def test_median_inside_bounds_fits():
    r = stats(x_median="2.5")
    assert r.tier is Tier.FEASIBLE
    assert r.inputs_tested == ("x_median",)
    assert r.tolerance == "x 0.1, y 0.4 (declared)"
    assert r.marks == "4 distinct markers, 0 overlap blobs; n = 5, so 1 point hidden"


# A printed median 3.5 ([3.45, 3.55], truncated [3.5, 3.6)) lies above
# 3.1, the highest median under any type: no placement gives it.
def test_median_outside_bounds_for_every_type_flags():
    r = stats(x_median="3.5", x_mean="2.5")
    assert r.tier is Tier.INFEASIBLE
    assert "median of X" in r.explanation
    assert any(line.startswith("median of X 3.5: 0.9 to 3.1") and "fits no type" in line for line in r.statistics)


# A median 1.0 ([0.95, 1.05]) lies in type 3's bounds [0.9, 2.1] only:
# fits, and the evidence says which type.
def test_median_fitting_one_type_only_is_not_flagged():
    r = stats(x_median="1.0")
    assert r.tier is Tier.FEASIBLE
    assert any("fits type 3" in line for line in r.statistics)


# The Y mean printed 21 ([20.5, 21.5]) misses [21.6, 28.4]; truncated it is
# [21, 22), which meets it: tier 2.
def test_mean_fitting_only_truncated_is_tier_2():
    r = stats(y_mean="21")
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert any(line.startswith("mean of Y 21: 21.6 to 28.4") for line in r.statistics)


# Six marks for n = 5: k = -1. More marks than n is scatter-count's flag
# (catalogue no. 25), so nothing is bounded here.
def test_more_marks_than_n_is_not_checkable():
    r = stats(markers=MARKERS, overlaps=[("5", "50", "0", "0"), ("6", "60", "0", "0")], x_median="2.5")
    assert r.tier is Tier.NOT_CHECKABLE
    assert "scatter-count" in r.explanation
    assert r.inputs_tested == ()


def test_without_one_sample_nothing_is_tested():
    r = stats(one_sample=False, x_median="3.5")
    assert r.tier is Tier.NOT_CHECKABLE
    assert "one_sample" in r.explanation


# Overlap blobs count like markers: each holds at least one point. Marks
# 1, 2, 3 as markers and 4 as an overlap of no extent (it reaches only the
# tolerance) give the same bounds as above.
def test_overlap_counts_as_a_mark():
    r = stats(markers=MARKERS[:3], overlaps=[(*MARKERS[3], "0", "0")], x_median="3.5")
    assert r.tier is Tier.INFEASIBLE
    assert r.marks == "3 distinct markers, 1 overlap blob; n = 5, so 1 point hidden"


# Markers (1, 10), (2, 20), (4, 40), (5, 50) and an elongated blob at
# (3, 30), half-extent x 1, y 0: n = 5, nothing hidden. X, tolerance 0.1:
# lowest sample 0.9, 1.9, 3.9, 4.9 and the blob at 3 - 1.1 = 1.9, sorted
# 0.9, 1.9, 1.9, 3.9, 4.9; highest 1.1, 2.1, 4.1, 5.1 and 3 + 1.1 = 4.1,
# sorted 1.1, 2.1, 4.1, 4.1, 5.1. Types 1, 2, 5-9 take x_3: [1.9, 4.1];
# type 3 x_2, [1.9, 2.1]; type 4 (x_2 + x_3)/2, [1.9, 3.1]; any type
# [1.9, 4.1].
# A printed median 3.5 ([3.45, 3.55]) lies inside. Bounded at the blob's
# centre +- 0.1, x_3 ran only from 2.9 to 3.1, and type 3 (x_2, [1.9,
# 2.1]) and type 4 ((x_2 + x_3)/2, [2.4, 2.6]) less still: 3.5, truncated
# [3.5, 3.6) too, was outside every type and flagged. It must not be.
def test_value_reached_only_through_a_blob_extent_is_not_flagged():
    r = stats(
        markers=[("1", "10"), ("2", "20"), ("4", "40"), ("5", "50")],
        overlaps=[("3", "30", "1", "0")], x_median="3.5",
    )
    assert r.tier is Tier.FEASIBLE
    assert any(line.startswith("median of X 3.5: 1.9 to 4.1") for line in r.statistics)


# --- r: a note, never a tier ---------------------------------------------------
# Marks (1, 1), (2, 3), (3, 2), n = 4: one hidden point, at one of the three
# centres. Pearson r, by hand:
#   duplicate (1, 1): x 1 1 2 3, y 1 1 3 2; Sxy = 1.75, Sxx = Syy = 2.75,
#     r = 7/11 = 0.636;
#   duplicate (2, 3): x 1 2 2 3, y 1 3 3 2; Sxy = 1, Sxx = 2, Syy = 2.75,
#     r = 1/sqrt(5.5) = 0.426;
#   duplicate (3, 2): by symmetry (x and y swapped roles) also 0.426.
# Spearman (average ranks for ties, Pearson on the ranks):
#   duplicate (1, 1): ranks x 1.5 1.5 3 4, y 1.5 1.5 4 3: 3.5/4.5 = 7/9 = 0.778;
#   duplicate (2, 3): x 1 2.5 2.5 4, y 1 3.5 3.5 2: 1.5/4.5 = 1/3;
#   duplicate (3, 2): 1/3 likewise.
# So Pearson 0.426 to 0.636, Spearman 0.333 to 0.778 (shown rounded outwards).
TRIANGLE = [("1", "1"), ("2", "3"), ("3", "2")]


def test_r_inside_the_range_is_a_note_not_a_tier():
    r = stats(markers=TRIANGLE, n=4, r="0.5")
    assert r.tier is Tier.NOT_CHECKABLE  # r alone can fail nothing (ADR 0012, 0013)
    assert r.inputs_tested == ()
    [note] = r.notes
    assert note.code == "r-within-placements"
    assert "Pearson r 0.426 to 0.637" in note.text and "Spearman 0.333 to 0.778" in note.text
    assert "3 placements" in note.text and "mark centres" in note.text
    assert r.r_from_placements.startswith("Pearson r 0.426 to 0.637, Spearman 0.333 to 0.778")


# r = 0.9 ([0.85, 0.95]) misses both ranges: still a note, and the tier
# comes from the median alone. X marks 1, 2, 3, tolerance 0.1, one hidden:
# lowest sample 0.9, 0.9, 1.9, 2.9, highest 1.1, 2.1, 3.1, 3.1; type 7,
# position 2.5: [1.4, 2.6], which holds 2 ([1.95, 2.05]).
def test_r_outside_the_range_is_still_only_a_note():
    r = stats(markers=TRIANGLE, n=4, r="0.9", x_median="2")
    assert r.tier is Tier.FEASIBLE
    assert r.inputs_tested == ("x_median",)
    assert [n.code for n in r.notes] == ["r-outside-placements"]


# Twelve marks and k = 8 hidden: C(12 + 8 - 1, 8) = 75,582 placements,
# above the cap of 10,000, so the note says the range covers only some.
def test_r_enumeration_is_capped():
    marks = [(str(i), str((i * 7) % 12)) for i in range(12)]
    r = stats(markers=marks, n=20, r="0.1")
    assert "10,000 of the 75,582 placements" in r.notes[0].text


def test_input_errors():
    with pytest.raises(InputError, match="tolerance_x must be above 0"):
        stats(tolerance_x="0", x_median="2")
    with pytest.raises(InputError, match="give at least one reported"):
        stats()
    with pytest.raises(InputError, match="at least one marker"):
        stats(markers=[], x_median="2")
    with pytest.raises(InputError, match="r must be between -1 and 1"):
        stats(r="1.2")
    with pytest.raises(InputError, match="overlap 1 must be four numbers"):
        stats(overlaps=[("4", "40")], x_median="2")
    with pytest.raises(InputError, match="overlap 1 half-width must not be negative"):
        stats(overlaps=[("4", "40", "-1", "0")], x_median="2")


# --- The book's Figure 11 (Heathers 2025, pp. 43-44) ---------------------------
# The paper prints the median of X (dietary calcium) as 438 (IQR 354-555)
# and r = 0.8. The book digitised the figure with a tool: "Using Plot
# Digitizer, we can upload the image above, and use the tools to manually
# identify each point" (p. 44), and from those data (n = 25) gets 441
# (355-575) and r = 0.89. It calls the medians "very close" ("a certain
# degree of imprecision is inevitable") and says r = 0.8 against 0.89
# "would serve as a flag". The fixture is the figure reader's read (20
# markers, 2 blobs with their extents, tolerance x 5.97, y 0.820), n = 25,
# so k = 3 points are hidden.
FIGURE11 = tomllib.loads(
    (Path(__file__).parent / "fixtures" / "figures" / "book-figure11.toml").read_text(encoding="utf-8")
)
FIG11_X = [F(m[0]) for m in FIGURE11["markers"]]
FIG11_BLOBS_X = [(F(b[0]), F(b[2])) for b in FIGURE11["overlaps"]]


def figure11(**given):
    inputs = {k: v for k, v in FIGURE11.items()}
    inputs["markers"] = [tuple(m) for m in inputs["markers"]]
    inputs["overlaps"] = [tuple(m) for m in inputs["overlaps"]]
    return check_scatter_stats(one_sample=True, **inputs, **{k: Reported(v) for k, v in given.items()})


# The 22 mark x-centres sorted: 1 229.1, 2 278.8, 3 320.9, 4 329.8,
# 5 334.0, 6 352.5, 7 355.8, 8 358.3, 9 375.3, 10 415.9, 11 422.5 (blob,
# half-width 8.94), 12 437.9, 13 449.6 (blob, half-width 7.93), 14 458.1,
# 15 509.4, 16 519.1, 17 535.3, 18 575.1, 19 627.1, 20 677.5, 21 680.7,
# 22 865.9.
# A marker reaches +-5.97; blob 11 +-(8.94 + 5.97) = +-14.91, to 407.59 and
# 437.41; blob 13 +-(7.93 + 5.97) = +-13.90, to 435.70 and 463.50.
# Type 7 at n = 25: the median is x_13 (1 + 24/2), Q1 x_7 (1 + 24/4), Q3
# x_19 (1 + 72/4).
# Lowest sample: the 3 hidden points at the lowest low end, 229.1 - 5.97
# = 223.13, below every mark; then the marks' low ends, sorted:
#   x_4 223.13, x_5 272.83, x_6 314.93, x_7 323.83, x_8 328.03, x_9 346.53,
#   x_10 349.83, x_11 352.33, x_12 369.33, x_13 407.59 (blob 11, now below
#   415.9 - 5.97 = 409.93), x_14 409.93, x_15 431.93, x_16 435.70 (blob 13),
#   x_17 452.13, x_18 503.43, x_19 513.13.
# Highest sample: the hidden points at 865.9 + 5.97 = 871.87, above every
# mark; the marks' high ends sorted:
#   x_1 235.07, x_2 284.77, x_3 326.87, x_4 335.77, x_5 339.97, x_6 358.47,
#   x_7 361.77, x_8 364.27, x_9 381.27, x_10 421.87, x_11 437.41 (blob 11),
#   x_12 443.87, x_13 463.50 (blob 13, just below 458.1 + 5.97 = 464.07),
#   x_14 464.07, x_15 515.37, x_16 525.07, x_17 541.27, x_18 581.07,
#   x_19 633.07.
# So, type 7:
#   median [407.59, 463.50] (bounded at the blob centres +-5.97 it was
#          [409.93, 455.57]: too narrow);
#   Q1     [323.83, 361.77] (unchanged: no blob reaches x_7);
#   Q3     [513.13, 633.07] (unchanged).
def test_figure11_type_7_bounds():
    def bounds(p):
        return quantile_bounds(FIG11_X, F("5.97"), 25, p, 7, FIG11_BLOBS_X)

    assert bounds(F(1, 2)) == (F("407.59"), F("463.50"))
    assert bounds(F(1, 4)) == (F("323.83"), F("361.77"))
    assert bounds(F(3, 4)) == (F("513.13"), F("633.07"))


# The printed median 438 ([437.5, 438.5]), Q1 354 and Q3 555 lie inside
# those bounds: not flagged, as the book judges them. Over every type the
# median's bounds widen: type 3 takes x_12 (np - 1/2 = 12, even), whose
# lowest is 375.3 - 5.97 = 369.33 (the 12th low end above); type 4
# averages x_12 and x_13; the highest stays x_13's 463.50. 438 fits every
# type (type 3's bounds are [369.33, 437.9 + 5.97 = 443.87]; type 4's
# [(369.33 + 407.59)/2, (443.87 + 463.50)/2] = [388.46, 453.685]).
def test_figure11_printed_median_and_iqr_fit():
    r = figure11(x_median="438", x_q1="354", x_q3="555")
    assert r.tier is Tier.FEASIBLE
    assert r.marks == "20 distinct markers, 2 overlap blobs; n = 25, so 3 points hidden"
    assert "median of X 438: 369.33 to 463.5 (any quantile type, R types 1-9), fits types 1-9" in r.statistics


# The book's own digitised values (ticket #38: the book's figures as
# tests): median 441 ([440.5, 441.5]) lies in the type-7 bounds
# [407.59, 463.50], Q1 355 ([354.5, 355.5]) in [323.83, 361.77], Q3 575
# ([574.5, 575.5]) in [513.13, 633.07]: the points read here and the
# book's digitising agree.
def test_figure11_book_digitised_median_and_iqr_lie_within_type_7_bounds():
    for printed, p, (lo, hi) in (
        ("441", F(1, 2), ("407.59", "463.50")), ("355", F(1, 4), ("323.83", "361.77")),
        ("575", F(3, 4), ("513.13", "633.07")),
    ):
        interval = Reported(printed).conventional()
        assert F(lo) <= interval.lo and interval.hi <= F(hi)
        assert quantile_bounds(FIG11_X, F("5.97"), 25, p, 7, FIG11_BLOBS_X) == (F(lo), F(hi))
    r = figure11(x_median="441", x_q1="355", x_q3="575")
    assert r.tier is Tier.FEASIBLE
    assert all(line.endswith("fits types 1-9") for line in r.statistics)


# r: the printed 0.8 reads as [0.75, 0.85]. The spike placed the 3 hidden
# points at the 22 mark centres in every way, C(24, 3) = 2,024 placements,
# and found Pearson r from 0.795 to 0.907 (docs/spikes/figure-reader.md,
# "The book's Figure 11"). The r note uses mark centres only, and the
# blobs' centres are the spike's, so the blob extents leave it as it was.
# 0.8 meets that range, so the note says it fits; the book's "would serve
# as a flag" does not survive the hidden points: its 0.89 rests on where
# they sit, which the figure cannot show. Never a tier either way.
def test_figure11_r_is_a_note_that_fits():
    r = figure11(x_median="438", r="0.8")
    assert r.tier is Tier.FEASIBLE
    [note] = r.notes
    assert note.code == "r-within-placements"
    assert "the 2,024 placements of the 3 hidden points" in note.text
    # Shown rounded outwards to 3 decimals; the spike rounded to nearest.
    lo, hi = map(float, r.r_from_placements.split(",")[0].removeprefix("Pearson r ").split(" to "))
    assert 0.794 <= lo <= 0.795 and 0.907 <= hi <= 0.908


# The book's own r = 0.89 ([0.885, 0.895]) lies inside the same Pearson
# range, 0.795 to 0.907: some placements of the hidden points give it.
def test_figure11_book_r_lies_within_the_range_over_placements():
    r = figure11(x_median="441", r="0.89")
    [note] = r.notes
    assert note.code == "r-within-placements"
    lo, hi = map(float, r.r_from_placements.split(",")[0].removeprefix("Pearson r ").split(" to "))
    assert lo <= 0.885 and 0.895 <= hi


# Honest plots never flag: true points, of which some lie under the read
# position of another mark, so they are hidden (within the tolerance of a
# marker on each axis, or within a blob's half-extent plus the tolerance);
# each mark read within the tolerance of its true point; the median,
# quartiles and mean of the true points, under a random R type, rounded
# half up or half even. No placement may be ruled out.
def test_property_honest_plots_never_flag():
    rng = random.Random(20261220)
    for _ in range(300):
        tol = F(rng.choice(["0.5", "1", "2"]))
        steps = int(tol * 10)
        m = rng.randint(1, 15)
        k = rng.randint(0, 6)
        truth = [(F(rng.randint(0, 1000), 10), F(rng.randint(0, 1000), 10)) for _ in range(m)]
        read = [(x + F(rng.randint(-steps, steps), 10), y + F(rng.randint(-steps, steps), 10)) for x, y in truth]
        cut = rng.randint(1, m)  # read[:cut] are markers, the rest overlap blobs
        extent = [(0, 0)] * cut + [(rng.randint(0, 40), rng.randint(0, 40)) for _ in range(m - cut)]  # tenths
        for _ in range(k):
            i = rng.randrange(m)
            (x, y), (hx, hy) = read[i], extent[i]
            truth.append((
                x + F(rng.randint(-steps - hx, steps + hx), 10), y + F(rng.randint(-steps - hy, steps + hy), 10)
            ))
        markers = read[:cut]
        overlaps = [(x, y, F(hx, 10), F(hy, 10)) for (x, y), (hx, hy) in zip(read[cut:], extent[cut:])]
        qtype = rng.randint(1, 9)
        mode = rng.choice([ROUND_HALF_UP, ROUND_HALF_EVEN])
        xs, ys = [t[0] for t in truth], [t[1] for t in truth]

        def printed(v, mode=mode):
            return Reported(round_fraction(v, rng.randint(0, 2), mode))

        r = check_scatter_stats(
            markers=markers, overlaps=overlaps, tolerance_x=tol, tolerance_y=tol, n=len(truth), one_sample=True,
            x_median=printed(quantile(xs, F(1, 2), qtype)), x_q1=printed(quantile(xs, F(1, 4), qtype)),
            y_q3=printed(quantile(ys, F(3, 4), qtype)), y_mean=printed(sum(ys) / len(ys)),
        )
        assert r.tier is Tier.FEASIBLE, (truth, read, r)
