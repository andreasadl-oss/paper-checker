"""Tests for GRIMMER (catalogue check #8).

Implements Heathers (2025) §4.6, GRIMMER (Anaya's idea, in Allard's 2018
derivation): the sum of squares of whole numbers is a whole number, so
(n - 1) × SD² + n × mean² must be one too.

The rule, worked out once for every example below. Each participant's
score is s_i / k, with s_i a whole number (the sum of their k items; k = 1
for a single item or a sum score). With S = Σ s_i and Q = Σ s_i²:

    mean = S / (n k),    (n - 1) k² SD² = Q - S² / n.

So (1) S is a whole number whose S/(n k) rounds to the printed mean (GRIM);
(2) Q is a whole number in

    [(n - 1) k² lo² + S²/n,  (n - 1) k² hi² + S²/n],

where [lo, hi] is the printed SD's rounding interval (lo clipped at 0;
closed, so exact halves fit either way); and (3) Q has the parity of S,
since s² and s are both odd or both even. The interval for Q has length
L = (n - 1) k² (hi² - lo²), the same for every S, so once L >= 2 a Q of
either parity always fits and the SD can test nothing (ADR 0012).

Tier 2 (UNUSUAL_ROUNDING) if the numbers fit only when the mean or the SD
(or both) was truncated or rounded twice: S from the mean's interval
[v - .55u, v + u) as well, the SD from the same.

The SD may also have been computed with n as its denominator (issue #81):
then n k² takes the place of (n - 1) k² throughout. Such a fit is accepted
with the note `fits-population-sd`; a flag needs both to fail.

Page numbers are the printed pages of the Zenodo PDF, checked against the
rendered pages.
"""

import random
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP
from fractions import Fraction
from itertools import combinations_with_replacement
from math import isqrt

import pytest

from dtacheck.checks.grimmer import check_grimmer
from dtacheck.errors import InputError
from dtacheck.reported import Reported
from dtacheck.result import Tier
from rounding import round_fraction


def grimmer(mean: str, sd: str, n: int, items: int = 1, integer_data: bool = True):
    return check_grimmer(mean=Reported(mean), sd=Reported(sd), n=n, items=items, integer_data=integer_data)


# --- Book example, §4.6, pp. 27-28: Zhong & Liljenquist (2006), Study 1 -----------
# Words completed, ethical recall: mean .90, "SEM" 1.88 read as the SD, n = 30.
# The book: (n - 1) SD² + n mean² = 29 × 1.88² + 30 × .9² = 126.7976, "overwhelmingly
# likely to be 127".
# GRIM: [.895, .905] × 30 = [26.85, 27.15] holds S = 27 only; S²/n = 729/30 = 24.3.
# SD [1.875, 1.885]: 29 × 1.875² = 101.953125, 29 × 1.885² = 103.043525.
# Q in [126.253125, 127.343525]: Q = 127, odd like S = 27. Feasible.
def test_book_example_sum_of_squares_127():
    r = grimmer(".90", "1.88", 30)
    assert r.tier is Tier.FEASIBLE
    assert r.inputs_tested == ("mean", "sd", "n", "items")
    # Q = 127: SD² = (127 - 24.3) / 29 = 3.5413..., SD = 1.881855...
    assert r.witnesses == ("sum 27, sum of squares 127: SD (n - 1) ≈ 1.8819",)
    assert r.granularity == "1/30"


# The table's other column, same n: mean 1.43, "SEM" 1.77 read as the SD. The
# book does not work it; it is a near miss at the top of the SD's interval.
# GRIM: [1.425, 1.435] × 30 = [42.75, 43.05] holds S = 43; S²/n = 1849/30 = 61.6333...
# SD [1.765, 1.775]: 29 × 1.765² = 90.341525, 29 × 1.775² = 91.368125.
# Q in [151.97486, 153.00146]: 152 is even, 153 is odd like 43. Feasible, by
# 0.0015. SD² = (153 - 61.6333) / 29 = 3.15057, SD = 1.774986.
def test_book_table_other_column_fits_at_the_edge():
    r = grimmer("1.43", "1.77", 30)
    assert r.tier is Tier.FEASIBLE
    assert r.witnesses == ("sum 43, sum of squares 153: SD (n - 1) ≈ 1.7750",)


# --- Hand examples: the parity test alone decides ---------------------------------
# Mean .90, n = 30 as in the book (S = 27, S²/n = 24.3), SD "1.48":
# [1.475, 1.485]: 29 × 1.475² = 63.093125, 29 × 1.485² = 63.951525, so
# Q in [87.393125, 88.251525]: only 88, which is even; S = 27 is odd.
# A whole-number Q exists (Allard's first test passes), but no sum of odd
# and even squares with an odd sum can be even.
# Truncated: SD [1.48, 1.49): Q in [87.8216, 88.6829): 88 again. Rounded
# twice, from 1.4745: 29 × 1.4745² = 63.0504, Q from 87.3504: 88 again.
# With the denominator n: 30 × 1.475² = 65.26875, 30 × 1.485² = 66.15675:
# Q in [89.56875, 90.45675]: 90, even. Truncated [90.012, 90.903): none.
# Rounded twice, from 30 × 1.4745² = 65.2245, Q from 89.5245: 90 again.
# The mean, truncated: [.895, .91) × 30 = [26.85, 27.3): S = 27 again.
# Infeasible.
# Nearest below: Q = 87 over 29, SD² = 62.7/29, SD = 1.470398 (over 30, Q = 89:
# 1.468559); above: Q = 91 over 30, SD² = 66.7/30, SD = 1.491085 (over 29,
# Q = 89: 1.493665).
def test_parity_rules_out_an_sd_with_a_whole_sum_of_squares():
    r = grimmer(".90", "1.48", 30)
    assert r.tier is Tier.INFEASIBLE
    assert r.witnesses == () and r.notes == ()
    assert r.nearest_sd_below == "sum 27, sum of squares 87: SD (n - 1) ≈ 1.4704"
    assert r.nearest_sd_above == "sum 27, sum of squares 91: SD (n) ≈ 1.4911"
    assert "SD of 1.48" in r.explanation
    assert "n - 1 or n" in r.explanation


# --- Hand examples: the denominator n (issue #81) ----------------------------------
# The same mean, SD "1.87". Over n - 1: [1.865, 1.875]: 29 × 1.865² = 100.868525,
# 29 × 1.875² = 101.953125, Q in [125.168525, 126.253125]: 126, even: no.
# Truncated: 29 × [1.87², 1.88²) = [101.4101, 102.4976), Q = 126 again.
# Over n: 30 × 1.865² = 104.34675, 30 × 1.875² = 105.46875, Q in [128.64675,
# 129.76875]: 129, odd. SD² = 104.7/30 = 3.49, SD = 1.868154.
def test_sd_that_fits_only_with_denominator_n_is_accepted_with_a_note():
    r = grimmer(".90", "1.87", 30)
    assert r.tier is Tier.FEASIBLE
    assert r.inputs_tested == ("mean", "sd", "n", "items")
    assert r.witnesses == ("sum 27, sum of squares 129: SD (n) ≈ 1.8682",)
    (note,) = r.notes
    assert note.code == "fits-population-sd"
    assert "truncated" not in note.text


# The denominator n is tried before unusual rounding. SD "1.80" over n - 1:
# [1.795, 1.805]: 29 × 3.222025 = 93.438725, 29 × 3.258025 = 94.482725, Q in
# [117.738725, 118.782725]: 118, even: no; truncated, 29 × [3.24, 3.2761) =
# [93.96, 95.0069), Q in [118.26, 119.3069): 119, odd: tier 2 on its own.
# Over n: 30 × 3.222025 = 96.66075, 30 × 3.258025 = 97.74075, Q in [120.96075,
# 122.04075]: 121, odd, as rounded. SD² = 96.7/30, SD = 1.795364.
def test_denominator_n_as_rounded_goes_before_n_minus_1_truncated():
    r = grimmer(".90", "1.80", 30)
    assert r.tier is Tier.FEASIBLE
    assert r.witnesses == ("sum 27, sum of squares 121: SD (n) ≈ 1.7954",)
    (note,) = r.notes
    assert note.code == "fits-population-sd"
    assert "truncated or rounded twice" in note.text


# Both: SD "1.46" over n - 1: [1.455, 1.465]: 29 × 2.117025 = 61.393725,
# 29 × 2.146225 = 62.240525, Q in [85.693725, 86.540525]: 86, even; truncated
# 29 × [2.1316, 2.1609) + 24.3 = [86.1164, 86.9661): none; rounded twice from
# 1.4545: 29 × 2.11557 = 61.3515, Q from 85.6515: 86. Over n: 30 × 2.117025 =
# 63.51075, 30 × 2.146225 = 64.38675, Q in [87.81075, 88.68675]: 88, even;
# truncated 30 × [2.1316, 2.1609) + 24.3 = [88.248, 89.127): 89, odd: tier 2
# with the note. SD² = 64.7/30, SD = 1.468559, cut to 1.46.
def test_denominator_n_truncated_is_unusual_rounding_with_the_note():
    r = grimmer(".90", "1.46", 30)
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert r.witnesses == ("sum 27, sum of squares 89: SD (n) ≈ 1.4686",)
    assert [x.code for x in r.notes] == ["fits-population-sd"]


# --- Hand examples: fits only if truncated (tier 2) -------------------------------
# Mean .90, n = 30, SD "1.93": [1.925, 1.935]: 29 × 1.925² = 107.463125,
# 29 × 1.935² = 108.582525; Q in [131.763125, 132.882525]: 132, even: no.
# Truncated [1.93, 1.94): 29 × 1.93² = 108.0221, 29 × 1.94² = 109.1444;
# Q in [132.3221, 133.4444): 133, odd. SD² = 108.7/29 = 3.748276,
# SD = 1.936046: printed 1.94 if rounded, 1.93 if truncated.
def test_sd_that_fits_only_truncated_is_unusual_rounding():
    r = grimmer(".90", "1.93", 30)
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert r.witnesses == ("sum 27, sum of squares 133: SD (n - 1) ≈ 1.9360",)


# The other path to tier 2: the mean fits only truncated. The book's GRIM
# example "3.51" with n = 29 (§4.4.1, p. 21): no whole S rounds to it
# ([101.645, 101.935]), but S = 102 truncates to it (102/29 = 3.5172;
# [3.505, 3.52) × 29 = [101.645, 102.08)). S²/n = 10404/29 = 358.7586; the
# least Q (fifteen 4s and fourteen 3s): 15 × 16 + 14 × 9 = 366.
# SD "1.21", rounded: [1.205, 1.215]: 28 × 1.452025 = 40.6567,
# 28 × 1.476225 = 41.3343; Q in [399.4153, 400.0929]: 400, even like 102.
# SD² = (400 - 358.7586) / 28 = 1.472906, SD = 1.213633.
def test_mean_that_fits_only_truncated_is_unusual_rounding():
    r = grimmer("3.51", "1.21", 29)
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert r.witnesses == ("sum 102, sum of squares 400: SD (n - 1) ≈ 1.2136",)


# --- Hand examples: the mean fails GRIM first --------------------------------------
# The book's GRIM example (§4.4.1, p. 21): 3.51 with n = 30 has no whole sum
# ([105.15, 105.45], truncated [105.15, 105.6)), so no SD can fit.
def test_mean_that_fails_grim_is_infeasible_whatever_the_sd():
    r = grimmer("3.51", "1.00", 30)
    assert r.tier is Tier.INFEASIBLE
    assert "fails GRIM" in r.explanation
    assert r.witnesses == ()
    assert r.nearest_sd_below == r.nearest_sd_above == ""


# --- Hand examples: the least sum of squares (scrutiny 1.0.0's example) -------------
# x = 3.6, sd = 0.2, n = 11 (invented; from scrutiny's source comments).
# GRIM: [3.55, 3.65] × 11 = [39.05, 40.15]: S = 40; S²/n = 145.4545...
# SD [.15, .25]: 10 × .0225 = .225, 10 × .0625 = .625: Q in [145.68, 146.08]:
# 146, even like 40. But 11 whole numbers with sum 40 are at best seven 4s and
# four 3s: 7 × 16 + 4 × 9 = 148 > 146. Truncated: SD [.2, .3): Q in
# [145.85, 146.35): 146 again; the mean [3.55, 3.7) × 11 = [39.05, 40.7): 40.
# Over n: 11 × .0225 + 145.4545 = 145.7, 11 × .09 + 145.4545 = 146.44: 146 at
# most. Infeasible. The least SD, over n: SD² = (148 - 145.4545) / 11 = .231405,
# SD = .481046, shown to 3 decimals (the printed 1, plus 2).
def test_sd_below_the_least_that_whole_numbers_allow_is_infeasible():
    r = grimmer("3.6", "0.2", 11)
    assert r.tier is Tier.INFEASIBLE
    assert r.nearest_sd_below == ""
    assert r.nearest_sd_above == "sum 40, sum of squares 148: SD (n) ≈ 0.481"


# --- Hand examples: two numbers reach only some sums of squares --------------------
# n = 2, mean "1.5": S = 3 ([2.9, 3.1]; truncated [3, 3.2)). Two whole
# numbers k and 3 - k have SD |3 - 2k| / √2: .7071, 2.1213, 3.5355, ...
# SD "1.58": [1.575, 1.585], scale n - 1 = 1: Q in [2.480625 + 4.5,
# 2.512225 + 4.5] = [6.980625, 7.012225]: Q = 7, odd like 3 and above the
# least (5: 1 and 2). But a² + b² = 7 with a + b = 3 needs (a - b)² =
# 2 × 7 - 9 = 5, not a square. Truncated [1.58, 1.59): Q in [6.9964, 7.0281):
# 7 again. Over n the SDs are |3 - 2k| / 2: .5, 1.5, 2.5: none prints as 1.58.
# Infeasible. The nearest: Q = 9 (0, 3), SD 1.5 over n, 2.1213 over n - 1.
def test_two_numbers_reach_only_some_sums_of_squares():
    r = grimmer("1.5", "1.58", 2)
    assert r.tier is Tier.INFEASIBLE
    assert r.nearest_sd_below == "sum 3, sum of squares 9: SD (n) = 1.5"
    assert r.nearest_sd_above == "sum 3, sum of squares 9: SD (n - 1) ≈ 2.1213"
    assert grimmer("1.5", "2.12", 2).tier is Tier.FEASIBLE


# Four numbers have gaps too. Mean "0.50", n = 4: S = 2 ([1.98, 2.02];
# truncated [2, 2.04)). SD "1.53", scale 3, S²/n = 1: Q in [3 × 2.325625 + 1,
# 3 × 2.356225 + 1] = [7.976875, 8.068675]: 8, even like 2, above the least
# (two 1s: 2). Truncated [1.53, 1.54): [8.0227, 8.1148): 8 again. But 8 as a
# sum of four squares is only 4 + 4 + 0 + 0, and ±2 ± 2 + 0 + 0 is never 2.
# Over n: 4 × 2.325625 + 1 = 10.3025 to 4 × 1.54² + 1 = 10.4864: none.
# Infeasible. Nearest, over n: Q = 10 (2, 2, -1, -1), SD² = 9/4, SD = 1.5;
# Q = 12 (3, 1, -1, -1), SD² = 11/4, SD = 1.658312.
def test_four_numbers_reach_only_some_sums_of_squares():
    r = grimmer("0.50", "1.53", 4)
    assert r.tier is Tier.INFEASIBLE
    assert r.nearest_sd_below == "sum 2, sum of squares 10: SD (n) = 1.5"
    assert r.nearest_sd_above == "sum 2, sum of squares 12: SD (n) ≈ 1.6583"


# --- Hand examples: items ------------------------------------------------------------
# "2.45", n = 10 with two items averaged per participant (as in test_grim):
# S = 49 over N = 20; scale (n - 1) k² = 9 × 4 = 36; S²/n = 240.1. The least Q
# for 10 numbers summing to 49: nine 5s and one 4: 9 × 25 + 16 = 241.
# SD "0.37": [.365, .375]: 36 × .133225 = 4.7961, 36 × .140625 = 5.0625:
# Q in [244.8961, 245.1625]: 245, odd like 49. SD² = 4.9/36, SD = .368932.
# SD "0.33": [.325, .335]: Q in [243.9025, 244.1401]: 244, even. Truncated
# [.33, .34): [244.0204, 244.2616): none. Mean truncated [2.445, 2.46) × 20 =
# [48.9, 49.2): 49 only. Over n, 40 for 36: 40 × .325² + 240.1 = 244.325 to
# 40 × .34² + 240.1 = 244.724: none. Infeasible.
def test_items_scale_the_sum_of_squares():
    r = grimmer("2.45", "0.37", 10, items=2)
    assert r.tier is Tier.FEASIBLE
    assert r.granularity == "1/20"
    assert r.witnesses == ("sum 49, sum of squares 245: SD (n - 1) ≈ 0.3689",)
    assert grimmer("2.45", "0.33", 10, items=2).tier is Tier.INFEASIBLE


# --- Hand examples: exact halves never flag ------------------------------------------
# Data: one 1 and fifteen 0s. n = 16, S = 1, Q = 1: mean 1/16 = .0625, printed
# ".06"; SD² = (1 - 1/16) / 15 = 1/16, SD = .25 exactly, printed "0.2" or
# "0.3" depending on the rounding rule. Both are accepted, at a closed end:
# "0.3": [.25, .35]: Q in [15 × .0625 + .0625, 15 × .1225 + .0625] = [1, 1.9].
# "0.2": [.15, .25]: Q in [.4, 1].
def test_exact_halves_never_flag():
    for sd in ("0.2", "0.3"):
        r = grimmer(".06", sd, 16)
        assert r.tier is Tier.FEASIBLE
        assert r.witnesses == ("sum 1, sum of squares 1: SD (n - 1) = 0.25",)


# --- What can fail (ADR 0012) ----------------------------------------------------------
# Mean .90, n = 30 (testable: 30 × .01 < 1) with SD "10.30": the Q interval
# is 29 × (10.305² - 10.295²) = 29 × .01 × 20.6 = 5.974 long, at least 2, and
# far above the least Q, so a Q of either parity always fits: every SD from
# 10.30 up is possible. Only the mean was tested.
# (The book, p. 27, calls an SD of about 10.3 for these word counts "clearly
# impossible". That rests on how many words the task allows, which GRIMMER
# does not know: it knows no scale limits. Not a slip; SPRITE territory.)
def test_large_sd_tests_only_the_mean():
    r = grimmer(".90", "10.30", 30)
    assert r.tier is Tier.FEASIBLE
    assert r.inputs_tested == ("mean", "n", "items")
    assert "Only the mean was tested" in r.explanation


# Mean "5.3" with n = 20 cannot fail GRIM (20 × .1 >= 1; the book's Bauer and
# Francis row), and SD "2.1" cannot fail either: 19 × (2.15² - 2.05²) =
# 19 × .42 = 7.98 >= 2. Nothing was tested.
def test_neither_value_can_fail_is_not_checkable():
    r = grimmer("5.3", "2.1", 20)
    assert r.tier is Tier.NOT_CHECKABLE
    assert r.inputs_tested == ()
    assert "Nothing was tested" in r.explanation


# Few values at coarse precision (the spec review's example). n = 2 with two
# items: mean "3" allows S in [2.5 × 4, 3.5 × 4] = [10, 14], both parities.
# Two scores a, b give SD |a - b| / (√2 k) = t / (2√2): .3536, .7071, 1.0607,
# ..., one every .3536, so any SD interval of width 1 ([4.5, 5.5] for "5")
# holds one, from the least up. Nothing could fail: NOT_CHECKABLE.
# The same mean and SD with n = 3 stay tested: three numbers reach only some
# sums of squares, with gaps that keep growing, so no width guarantees a fit.
# With n = 4, mean "3", items 1: S in [10, 14]; SD "5": Q range
# 3 × (5.5² - 4.5²) = 30 long, at least 4 (reachable Q of one parity for four
# numbers are never more than 4 apart): NOT_CHECKABLE. SD "5.0": 3 × (5.05² -
# 4.95²) = 3 over n - 1, but 4 × (5.05² - 4.95²) = 4 over n: some data always fit
# with one of the two, so NOT_CHECKABLE. SD "4.9": 4 × (4.95² - 4.85²) = 3.92: tested.
def test_few_values_at_coarse_precision():
    r = grimmer("3", "5", 2, items=2)
    assert r.tier is Tier.NOT_CHECKABLE
    assert r.inputs_tested == ()
    assert grimmer("3", "5", 3, items=2).inputs_tested == ("mean", "sd", "n", "items")
    assert grimmer("3", "5", 4).tier is Tier.NOT_CHECKABLE
    assert grimmer("3", "5.0", 4).tier is Tier.NOT_CHECKABLE
    assert grimmer("3", "4.9", 4).inputs_tested == ("mean", "sd", "n", "items")


# The same untestable mean still constrains a small SD. "5.3", n = 20 allows
# S = 105, 106, 107 ([105, 107]). The least Q: 105 = 20 × 5 + 5: 20 × 25 +
# 2 × 5 × 5 + 5 = 555; 106: 566; 107: 577. Least SDs: √((555 - 551.25)/19) =
# .4443, √((566 - 561.8)/19) = .470163, √((577 - 572.45)/19) = .4894.
# SD "0.47": [.465, .475]: 19 × .216225 = 4.108275, 19 × .225625 = 4.286875;
# with S = 106, Q in [565.908, 566.087]: 566, even, the least: fourteen 5s
# and six 6s. Feasible, and the SD was tested.
# SD "0.30": below every least SD, even truncated ([.30, .31)) and over n
# (S = 105: √(3.75/20) = .4330). Infeasible.
def test_untestable_mean_still_constrains_a_small_sd():
    r = grimmer("5.3", "0.47", 20)
    assert r.tier is Tier.FEASIBLE
    assert r.inputs_tested == ("mean", "sd", "n", "items")
    assert r.witnesses == ("sum 106, sum of squares 566: SD (n - 1) ≈ 0.4702",)
    r = grimmer("5.3", "0.30", 20)
    assert r.tier is Tier.INFEASIBLE
    assert r.nearest_sd_above == "sum 105, sum of squares 555: SD (n) ≈ 0.4330"


# --- A bug in a published variant, not reproduced ------------------------------------
# R scrutiny up to 0.6.1 (the last release before 1.0.0) took one sum,
# round(mean × n × items), and warned that its parity test ("test 3") could
# flag consistent values (scrutiny issue #80). Honest data it flags: four
# each of 1, 2 and 3, eleven 4s and one 5, n = 24. S = 4 + 8 + 12 + 44 + 5 =
# 73, Q = 4 + 16 + 36 + 176 + 25 = 257. Mean 73/24 = 3.0417, printed "3.0";
# SD² = (257 - 73²/24) / 23 = 34.9583 / 23 = 1.51993, SD = 1.232853, "1.23".
# 0.6.1 took S = round(3.0 × 24) = 72 only: S²/n = 216, Q in
# [23 × 1.225² + 216, 23 × 1.235² + 216] = [250.514, 251.080]: 251, odd, and
# 72 is even: "GRIMMER inconsistent (test 3)" (checked with 0.6.1 itself).
# The mean allows S in [2.95 × 24, 3.05 × 24] = [70.8, 73.2]: 71, 72, 73.
# With S = 73: [23 × 1.225² + 222.0417, ...] = [256.556, 257.122]: 257, odd. Fits.
# (0.6.1 also accepted three cases above that cannot be: 3.6/0.2 with n = 11,
# below the least sum of squares; 1.5/1.58 with n = 2 and .50/1.53 with
# n = 4, unreachable. scrutiny 1.0.0 agrees with us on all four.)
def test_every_sum_the_mean_allows_is_tried():
    r = grimmer("3.0", "1.23", 24)
    assert r.tier is Tier.FEASIBLE
    assert "sum 73, sum of squares 257: SD (n - 1) ≈ 1.2329" in r.witnesses


# --- Negative means (e.g. a -3..3 scale) ----------------------------------------------
# Mirror the book's data: mean -.90, S = -27, odd; S² and Q as before.
def test_negative_mean():
    assert grimmer("-.90", "1.88", 30).tier is Tier.FEASIBLE
    assert grimmer("-.90", "1.48", 30).tier is Tier.INFEASIBLE


# --- The declaration guards the scope ----------------------------------------------
# Without integer_data, GRIMMER never runs (as GRIM): on age, BMI or lab values
# it would flag honest SDs.
def test_missing_integer_declaration_is_not_checkable():
    r = grimmer(".90", "1.87", 30, integer_data=False)
    assert r.tier is Tier.NOT_CHECKABLE
    assert r.inputs_tested == ()
    assert "integer" in r.explanation and "age" in r.explanation
    assert r.witnesses == () and r.nearest_sd_below == r.nearest_sd_above == ""


def test_default_is_undeclared():
    assert check_grimmer(mean=Reported(".90"), sd=Reported("1.87"), n=30).tier is Tier.NOT_CHECKABLE


def test_experimental():
    assert grimmer(".90", "1.88", 30).experimental is True


# --- Input errors -------------------------------------------------------------------
@pytest.mark.parametrize(
    "kwargs, message",
    [
        (dict(n=1), "at least 2"),  # an SD with n - 1 = 0 in its denominator
        (dict(n=30, items=0), "at least 1"),
        (dict(n=30.0), "whole number"),
        (dict(n=True), "whole number"),
        (dict(n=30, sd=Reported("-1.88")), "negative"),
        (dict(n=30, sd=Reported("18.8%")), "percent"),
        (dict(n=30, mean=Reported("90%")), "percent"),
    ],
)
def test_input_errors(kwargs, message):
    args = dict(mean=Reported(".90"), sd=Reported("1.88"), integer_data=True) | kwargs
    with pytest.raises(InputError, match=message):
        check_grimmer(**args)


# =============================================================================
# Property: honest integer data, mean and SD conventionally rounded, never flag
# =============================================================================
def _sd_text(variance: Fraction, decimals: int, mode: str) -> str:
    """The SD sqrt(variance) rounded to `decimals`, exactly. Round the square
    root down to many more places first: no exact tie is lost, since a
    square root that ends in 5 at `decimals + 1` places is exact there."""
    extra = decimals + 12
    y = variance * 10 ** (2 * extra)
    floor_root = isqrt(y.numerator // y.denominator)
    return round_fraction(Fraction(floor_root, 10**extra), decimals, mode)


@pytest.mark.parametrize("over_n", [False, True], ids=["over n - 1", "over n"])
def test_property_honest_data_never_flag(over_n):
    rng = random.Random(20261216)
    for _ in range(3000):
        n = rng.choice([2, 3, 4, rng.randint(5, 30), rng.randint(5, 120)])
        items = rng.choice([1, 1, 1, 2, 3, 5])
        lo = rng.randint(-3, 3)
        hi = lo + rng.randint(0, 6) * items  # sums of items: whole numbers
        scores = [rng.randint(lo, hi) for _ in range(n)]
        s, q = sum(scores), sum(x * x for x in scores)
        variance = Fraction(q * n - s * s, n * (n if over_n else n - 1) * items * items)
        mode = rng.choice([ROUND_HALF_UP, ROUND_HALF_EVEN])
        mean = round_fraction(Fraction(s, n * items), rng.choice([0, 1, 2, 3]), mode)
        sd = _sd_text(variance, rng.choice([0, 1, 2, 3]), mode)
        r = grimmer(mean, sd, n, items)
        assert r.tier in (Tier.FEASIBLE, Tier.NOT_CHECKABLE), (mean, sd, n, items, scores)
        if not over_n:
            assert r.notes == ()


# Every (mean, SD) that three or four whole numbers can give, by listing them:
# up to a shift, those with sum 0..n-1 and an SD below 3. The check must agree
# on each printed SD from "0.00" to "2.50", with the note exactly when only the
# denominator n gives it as rounded.
@pytest.mark.parametrize("n", [3, 4])
def test_agrees_with_listing_every_small_data_set(n):
    printed: dict[tuple[int, int], set[str]] = {}
    for xs in combinations_with_replacement(range(-7, 9), n):
        s = sum(xs)
        if not 0 <= s < n:
            continue
        ss = Fraction(sum(x * x for x in xs) * n - s * s, n)
        for over in (n - 1, n):
            for mode in (ROUND_HALF_UP, ROUND_HALF_EVEN):
                printed.setdefault((s, over), set()).add(_sd_text(ss / over, 2, mode))
    for s in range(n):
        mean = round_fraction(Fraction(s, n), 2, ROUND_HALF_UP)
        for hundredths in range(251):
            sd = f"{hundredths // 100}.{hundredths % 100:02}"
            r = grimmer(mean, sd, n)
            usual, other = sd in printed[s, n - 1], sd in printed[s, n]
            assert (r.tier is Tier.FEASIBLE) == (usual or other), (mean, sd)
            if usual or other:
                assert [x.code for x in r.notes] == ([] if usual else ["fits-population-sd"]), (mean, sd)
