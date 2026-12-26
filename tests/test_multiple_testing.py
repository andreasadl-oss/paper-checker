"""Tests for the multiple-testing consistency check (catalogue check A2).

A DTA addition, not in the book (the book's "Q-value (pFDR)" gloss in
§4.2.7 points here; docs/book-errata.md, entry 10). The examples are
hand-worked, with the arithmetic in each comment.

Two questions about a family of raw p-values and their adjusted values,
each entered as printed ("= .032", "< .001", ...):

1. Is every adjusted value at least its raw value? True of every common
   adjustment (Bonferroni, Holm, Hochberg, BH, BY), so it is always tested.
   A pair is flagged only if every adjusted value in the adjusted claim is
   below every raw value in the raw claim.

2. Does a Benjamini-Hochberg recomputation from the raw values give the
   reported adjusted values? Tested only when the user declares the values
   are BH over exactly these tests (Bonferroni, Holm or Storey q-values are
   honestly different, and a family shown in part has other ranks). BH, as
   R's p.adjust(method = "BH"):

       adjusted p_(i) = min over j >= i of min(1, m p_(j) / j)

   for the raw values in increasing order, m of them. Each adjusted value
   rises with every raw value, so over the raw intervals it runs from BH of
   all the lower ends to BH of all the upper ends. A value is flagged only
   if that range misses its claim.
"""

from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP

import numpy as np
import pytest

from dtacheck.checks.multiple_testing import check_multiple_testing
from dtacheck.errors import InputError
from dtacheck.recompute import Fit
from dtacheck.reported import ReportedP
from dtacheck.result import Tier
from rounding import round_float


def mt(raw, adjusted, bh=True):
    return check_multiple_testing(
        raw=[ReportedP(p) for p in raw],
        adjusted=[ReportedP(p) for p in adjusted],
        benjamini_hochberg=bh,
    )


# --- BH: feasible -------------------------------------------------------------
# Raw .010, .020, .030, .040 (m = 4). Exactly, m p / rank = .04 each, so
# every adjusted value is .040. Over the printed intervals:
#   test 4: p4                    -> [.0395, .0405]
#   test 3: min(4 p3 / 3, adj 4)  -> [min(.039333, .0395), min(.040667, .0405)] = [.039333, .0405]
#   test 2: min(2 p2, adj 3)      -> [min(.039, .039333), min(.041, .0405)]   = [.039, .0405]
#   test 1: min(4 p1, adj 2)      -> [min(.038, .039), min(.042, .0405)]      = [.038, .0405]
# Each meets ".040" = [.0395, .0405]. Feasible.
RAW = ["= .010", "= .020", "= .030", "= .040"]


def test_bh_hand_example_is_feasible():
    r = mt(RAW, [".040"] * 4)
    assert r.tier is Tier.FEASIBLE
    assert r.inputs_tested == ("raw", "adjusted")
    assert [v.fit for v in r.bh_values] == [Fit.ROUNDED] * 4
    # The recomputed range per value, rounded outwards to 4 significant digits.
    assert [v.recomputed for v in r.bh_values] == [
        "0.038 to 0.0405", "0.039 to 0.0405", "0.03933 to 0.0405", "0.0395 to 0.0405",
    ]
    assert r.below_raw == ()


# --- BH: infeasible -----------------------------------------------------------
# The same raw values with the raw values printed again as "adjusted" (no
# correction applied). Adjusted >= raw holds, but BH misses tests 1 to 3:
# [.038, .0405] vs [.0095, .0105], [.039, .0405] vs [.0195, .0205],
# [.039333, .0405] vs [.0295, .0305]. Truncation widens only the upper
# ends (raw ".010" becomes [.0095, .011), adjusted [.0095, .011) too), and
# each BH lower bound already lies above the adjusted upper end (.038 >
# .011), so it cannot help. Test 4 (p4 itself) fits.
def test_uncorrected_values_are_infeasible_and_named():
    r = mt(RAW, RAW)
    assert r.tier is Tier.INFEASIBLE
    assert r.below_raw == ()
    assert [v.fit for v in r.bh_values] == [Fit.NONE, Fit.NONE, Fit.NONE, Fit.ROUNDED]
    assert str(r.bh_values[0]) == "test 1: raw = .010, BH 0.038 to 0.0405, reported = .010 (fits: no)"
    assert "tests 1, 2, 3" in r.explanation


# Bonferroni values (m p: .040, .080, .120, .160) declared as BH: test 2
# needs [.0795, .0805] but BH gives [.039, .0405]. Flagged: the declaration
# says BH. Without it, only adjusted >= raw is tested, and that holds.
def test_bonferroni_declared_as_bh_is_infeasible_but_fine_undeclared():
    bonferroni = ["= .040", "= .080", "= .120", "= .160"]
    assert mt(RAW, bonferroni).tier is Tier.INFEASIBLE
    r = mt(RAW, bonferroni, bh=False)
    assert r.tier is Tier.FEASIBLE
    assert r.bh_values == ()
    assert "Benjamini-Hochberg was not tested" in r.explanation


# --- BH with "< .001" ---------------------------------------------------------
# Raw "< .001" [0, .001], ".012" [.0115, .0125], ".030" [.0295, .0305]; m = 3.
#   test 3: p3                   -> [.0295, .0305]
#   test 2: min(3 p2 / 2, adj 3) -> [.01725, .01875]
#   test 1: min(3 p1, adj 2)     -> [0, .003]
# Adjusted ".002", ".018", ".030" all meet. ".004" for test 1 ([.0035,
# .0045]; truncated [.004, .005)) cannot: infeasible.
def test_bh_with_below_threshold_raw_p():
    raw = ["< .001", "= .012", "= .030"]
    r = mt(raw, ["= .002", "= .018", "= .030"])
    assert r.tier is Tier.FEASIBLE
    assert r.bh_values[0].recomputed == "0 to 0.003"
    assert mt(raw, ["= .004", "= .018", "= .030"]).tier is Tier.INFEASIBLE
    # "< .01" for test 1 is a claim [0, .01]: it meets [0, .003].
    assert mt(raw, ["< .01", "= .018", "= .030"]).tier is Tier.FEASIBLE


# The order of entry does not matter: BH sorts the raw values.
def test_bh_order_of_entry_does_not_matter():
    r = mt(["= .030", "< .001", "= .012"], ["= .030", "= .002", "= .018"])
    assert r.tier is Tier.FEASIBLE


# Capped at 1: raw .60 and .90, m = 2. test 2: min(1, p2) = [.895, .905];
# test 1: min(2 p1 / 1, adj 2) = [min(1.19, .895), min(1.21, .905)] =
# [.895, .905]. Adjusted ".90" and ".90" fit; ".99" for test 1 does not.
def test_bh_takes_the_cumulative_minimum_from_the_top():
    assert mt(["= .60", "= .90"], ["= .90", "= .90"]).tier is Tier.FEASIBLE
    assert mt(["= .60", "= .90"], ["= .99", "= .90"]).tier is Tier.INFEASIBLE


# --- BH: unusual rounding -----------------------------------------------------
# Raw .010, .040 (m = 2): test 1 is min(2 p1, p2) = [.019, .021]. Reported
# ".022" ([.0215, .0225]) misses it. Truncated, raw ".010" is [.010, .011),
# so 2 p1 reaches up to .022, and ".022" truncated is [.022, .023) and
# rounded down to .0215: they meet. Rounded twice, 2 p1 stays below .0211 and
# ".022" starts at .02145. Fits only if truncated: tier 2.
def test_bh_fits_only_if_truncated():
    r = mt(["= .010", "= .040"], ["= .022", "= .040"])
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert [v.fit for v in r.bh_values] == [Fit.UNUSUAL, Fit.ROUNDED]
    # The range under both is shown too: 2 p1 over [.00945, .011).
    assert "only if a value was truncated instead of rounded (test 1)" in r.explanation
    assert r.bh_values[0].recomputed == "0.019 to 0.021 (truncated or rounded twice: 0.0189 to 0.022)"


# --- Adjusted >= raw ----------------------------------------------------------
# Raw ".041" is [.0405, .0415]; adjusted ".030" is [.0295, .0305], all
# below. Even truncated ([.030, .031) against [.041, .042)) it is below.
# Flagged, naming the pair, without the BH declaration.
def test_adjusted_below_raw_is_infeasible_and_names_the_pair():
    r = mt(["= .010", "= .041"], ["= .020", "= .030"], bh=False)
    assert r.tier is Tier.INFEASIBLE
    assert r.inputs_tested == ("raw", "adjusted")
    assert r.below_raw == ("test 2: adjusted = .030 is below raw = .041",)
    assert "test 2" in r.explanation


# Exactly at the boundary: raw ".041" [.0405, .0415], adjusted ".040"
# [.0395, .0405]. Both may be .0405 (closed ends): not flagged.
def test_adjusted_equal_at_rounding_boundary_is_not_flagged():
    assert mt(["= .010", "= .041"], ["= .020", "= .040"], bh=False).tier is Tier.FEASIBLE


# Raw ".0460" [.04595, .04605]; adjusted ".04" [.035, .045] is below it.
# Truncated, ".04" is [.04, .05), which reaches above .046: tier 2.
def test_adjusted_below_raw_unless_truncated():
    r = mt(["= .010", "= .0460"], ["= .02", "= .04"], bh=False)
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert r.below_raw == ("test 2: adjusted = .04 is below raw = .0460 unless truncated or rounded twice",)


# Inequalities: raw "< .001" [0, .001] can sit below any adjusted value;
# adjusted "< .001" [0, .001] against raw ".005" [.0045, .0055] is below.
def test_adjusted_below_raw_with_inequalities():
    assert mt(["< .001", "= .02"], ["< .001", "= .04"], bh=False).tier is Tier.FEASIBLE
    r = mt(["= .005", "= .02"], ["< .001", "= .04"], bh=False)
    assert r.tier is Tier.INFEASIBLE
    assert r.below_raw == ("test 1: adjusted < .001 is below raw = .005",)


# Both questions flag: the result lists both.
def test_both_questions_flag():
    r = mt(["= .010", "= .041"], ["= .020", "= .030"])
    assert r.tier is Tier.INFEASIBLE
    assert r.below_raw
    assert any(v.fit is Fit.NONE for v in r.bh_values)


# --- Not checkable and input errors -------------------------------------------
@pytest.mark.parametrize("raw, adjusted", [([], []), (["= .01"], ["= .01"])])
def test_fewer_than_two_tests_is_not_checkable(raw, adjusted):
    r = mt(raw, adjusted)
    assert r.tier is Tier.NOT_CHECKABLE
    assert r.inputs_tested == ()
    assert "at least two tests" in r.explanation


# Every adjusted claim allows every p (">= 0.000", from a p near zero
# printed "≥"; or "<= 1"): no value could fail. Likewise every raw claim:
# BH then runs from 0 (all lower ends) to 1 (all upper ends), and any
# adjusted value is at least a raw value of 0.
@pytest.mark.parametrize("raw, adjusted", [
    (["= .01", "= .02"], [">= 0.000", "<= 1"]),
    ([">= 0.000", "<= 1"], ["= .01", "= .02"]),
])
def test_claims_that_allow_every_p_are_not_checkable(raw, adjusted):
    r = mt(raw, adjusted)
    assert r.tier is Tier.NOT_CHECKABLE
    assert "allows every p" in r.explanation


# Without the declaration only adjusted >= raw is asked, and a raw value
# that may be 0 ("< .001") is below any adjusted value: nothing can fail.
# Declared, BH can still fail (BH of two "< .001" is at most .002).
def test_raw_values_that_may_be_zero_are_not_checkable_without_bh():
    r = mt(["< .001", "= .000"], ["= .002", "= .9"], bh=False)
    assert r.tier is Tier.NOT_CHECKABLE
    assert mt(["< .001", "= .000"], ["= .002", "= .9"]).tier is Tier.INFEASIBLE


def test_mismatched_lengths_are_an_input_error():
    with pytest.raises(InputError, match="3 raw p-values but 2 adjusted"):
        mt(["= .01", "= .02", "= .03"], ["= .03", "= .03"])


# --- Property: honest BH never flags ------------------------------------------
def _printed(p: float, rng: np.random.Generator) -> str:
    """p as a paper might print it, honestly."""
    decimals = int(rng.integers(2, 5))
    rounded = round_float(p, decimals, str(rng.choice([ROUND_HALF_UP, ROUND_HALF_EVEN])))
    forms = [f"= {rounded}"]
    if p < 0.001:
        forms.append("< .001")
    return forms[int(rng.integers(len(forms)))]


def test_property_honest_bh_never_flags():
    from scipy.stats import false_discovery_control  # SciPy's own BH, as p.adjust

    rng = np.random.default_rng(20261217)
    for _ in range(1500):
        m = int(rng.integers(2, 25))
        share = rng.uniform(0, 1)  # share of true effects, with small p
        p = np.where(rng.uniform(size=m) < share, rng.beta(0.3, 8, size=m), rng.uniform(size=m))
        adjusted = false_discovery_control(p, method="bh")
        raw_text = [_printed(float(x), rng) for x in p]
        adjusted_text = [_printed(float(x), rng) for x in adjusted]
        r = mt(raw_text, adjusted_text)
        assert r.tier is Tier.FEASIBLE, (list(p), raw_text, adjusted_text)


def test_property_honest_bonferroni_and_holm_never_flag_undeclared():
    """Adjusted >= raw holds for every adjustment, so honest Bonferroni and
    Holm values are never flagged without the BH declaration."""
    rng = np.random.default_rng(20261218)
    for _ in range(1500):
        m = int(rng.integers(2, 25))
        p = np.sort(rng.beta(0.5, 3, size=m))
        bonferroni = np.minimum(1, m * p)
        holm = np.minimum(1, np.maximum.accumulate((m - np.arange(m)) * p))
        raw_text = [_printed(float(x), rng) for x in p]
        for adjusted in (bonferroni, holm):
            adjusted_text = [_printed(float(x), rng) for x in adjusted]
            r = mt(raw_text, adjusted_text, bh=False)
            assert r.tier in (Tier.FEASIBLE, Tier.NOT_CHECKABLE), (list(p), raw_text, adjusted_text)
