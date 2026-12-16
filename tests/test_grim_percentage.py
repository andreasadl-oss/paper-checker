"""Tests for GRIM on percentages (catalogue check #4).

Implements Heathers (2025) §4.4.2, "Reconstructing prevalence, and
introducing percentages": a percentage of n participants is k/n for some
whole count k, so it is GRIM on a mean of 0/1 data. A percentage printed
to one decimal ("49.1%") is a proportion printed to three (".491"), which
is why percentages are "more powerful than means" (p. 23).

The rule, worked out once for every example below. A printed percentage
is read as a proportion v with unit u (one unit in its last decimal, on
the proportion scale: "49.1%" is v = .491, u = .001). It stands for the
closed interval [v - u/2, v + u/2] (exact halves accepted, whichever way
they were rounded). A count k out of n fits if k/n is in that interval:

    ceil((v - u/2) * n) <= floor((v + u/2) * n).

A count fits only if truncated (tier 2) if k/n lies in [v, v + u) and no
count is in the closed interval. If n * u >= 1, the grain 1/n is no
coarser than the printed precision and every printed percentage is
possible: nothing can fail (NOT_CHECKABLE, docs/adr/0012). With n unknown
and a bound max_n, the same holds when max_n * u >= 1: n = ceil(1/u) is
always among the candidates.

Page numbers are the printed pages of the Zenodo PDF, checked against the
rendered pages (pp. 22-24). No slips: every grim() verdict and all three
lists of n on p. 24 agree with the rule above.
"""

import random
from fractions import Fraction

import pytest

from dtacheck.checks.grim_percentage import check_grim_percentage
from dtacheck.errors import InputError
from dtacheck.reported import Reported
from dtacheck.result import Tier


def pct(text: str, n: int | None = None, max_n: int | None = None, binary_data: bool = True):
    return check_grim_percentage(percentage=Reported(text), n=n, max_n=max_n, binary_data=binary_data)


# --- Book example, §4.4.2, pp. 23-24: Ballot et al. (1989), Table 2 ------------------
# Females, control, year 0: n = 161, Normal 49.1%. The book runs
# grim("0.491", n) for n = 161 down to 156: TRUE, FALSE, TRUE, FALSE, FALSE,
# FALSE. "49.1%" is v = .491, u = .001: [.4905, .4915].
# n = 161: [78.9705, 79.1315] holds 79: 79/161 = .490683 -> 49.07%.
# n = 160: [78.48, 78.64]: none. Truncated [.491, .492) * 160 =
#   [78.56, 78.72): none. Infeasible.
# n = 159: [77.9895, 78.1485] holds 78: 78/159 = .490566 -> 49.06%.
# n = 158: [77.499, 77.657]; truncated [77.578, 77.736): none.
# n = 157: [77.0085, 77.1655]; truncated [77.087, 77.244): none.
# n = 156: [76.518, 76.674]; truncated [76.596, 76.752): none.
def test_book_ballot_49_1_with_known_n():
    r = pct("49.1%", n=161)
    assert r.tier is Tier.FEASIBLE
    assert r.counts == ("79/161 ≈ 49.068%",)
    assert r.counts_if_truncated == ()
    assert r.inputs_tested == ("percentage", "n")
    assert pct("49.1%", n=159).tier is Tier.FEASIBLE
    for n in (160, 158, 157, 156):
        r = pct("49.1%", n=n)
        assert r.tier is Tier.INFEASIBLE, n
        assert r.counts == r.counts_if_truncated == ()
    # 78/160 = 48.75%, 79/160 = 49.375%: either side of 49.1%.
    r = pct("49.1%", n=160)
    assert (r.nearest_below, r.nearest_above) == ("78/160 = 48.75%", "79/160 = 49.375%")


# The book enters the proportion, "0.491": the same claim, shown as a
# proportion.
def test_book_ballot_as_a_proportion():
    r = pct("0.491", n=161)
    assert r.tier is Tier.FEASIBLE
    assert r.counts == ("79/161 ≈ 0.49068",)


# p. 24: sapply(1:161, ...) keeps the n where grim() is TRUE. The book's
# three lists, one per percentage in the row (49.1, 16.2, 17.4; 17.4
# appears twice). For 16.2% and n = 37: [.1615, .1625] * 37 =
# [5.9755, 6.0125] holds 6: 6/37 = .162162. For 17.4% and n = 23:
# [.1735, .1745] * 23 = [3.9905, 4.0135] holds 4: 4/23 = .173913.
# No n is in all three lists: "n=161, the cell size for the row, is
# incorrect".
BALLOT = {
    "49.1%": (53, 55, 57, 106, 108, 110, 112, 114, 116, 159, 161),
    "16.2%": (37, 68, 74, 80, 99, 105, 111, 117, 130, 136, 142, 148, 154, 160),
    "17.4%": (23, 46, 69, 86, 92, 109, 115, 121, 132, 138, 144, 149, 155, 161),
}


@pytest.mark.parametrize("text", BALLOT)
def test_book_ballot_feasible_ns_up_to_161(text):
    r = pct(text, max_n=161)
    assert r.tier is Tier.FEASIBLE
    assert r.ns == BALLOT[text]
    assert r.inputs_tested == ("percentage", "max_n")
    # u = .001 and 161 * .001 < 1: the search can fail, so it is a test.


def test_book_ballot_no_common_n():
    common = set.intersection(*(set(pct(t, max_n=161).ns) for t in BALLOT))
    assert common == set()


# The book does not list the n that fit only if a percentage was
# truncated. For 49.1%, n = 59: [.4905, .4915] * 59 = [28.9395, 28.9985]:
# none; truncated [.491, .492) * 59 = [28.969, 29.028) holds 29:
# 29/59 = .491525, which rounds to 49.2% but truncates to 49.1%.
def test_ns_that_fit_only_if_truncated_are_listed_apart():
    r = pct("49.1%", max_n=161)
    assert r.ns_if_truncated == (59, 61, 118, 120, 122, 124)
    r = pct("49.1%", n=59)
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert r.counts == ()
    assert r.counts_if_truncated == ("29/59 ≈ 49.153%",)


# --- Unknown n: infeasible and unusual-rounding searches ---------------------------
# 49.1% with n up to 52: the first n in the book's list is 53 and the first
# truncation-only n is 59, so nothing fits. By hand, for n <= 52 the counts
# near .491n are k = 25 (25/52 = .4808, 25/51 = .4902, 25/50 = .5, ...),
# none in [.4905, .492).
def test_unknown_n_with_nothing_up_to_the_bound_is_infeasible():
    r = pct("49.1%", max_n=52)
    assert r.tier is Tier.INFEASIBLE
    assert r.ns == r.ns_if_truncated == ()
    assert "52" in r.explanation


# "1.0%" = [.0095, .0105]. For n <= 95 the only candidates are k = 0 (0%)
# and k = 1, 1/n >= 1/95 = .010526 > .0105: none. Truncated [.010, .011):
# 1/n < .011 when n > 90.9, so n = 91..95 fit only if truncated
# (1/91 = .010989 rounds to 1.1%). n = 96: 1/96 = .010417 rounds to 1.0%.
def test_unknown_n_that_fits_only_if_truncated_is_unusual_rounding():
    r = pct("1.0%", max_n=95)
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert r.ns == ()
    assert r.ns_if_truncated == (91, 92, 93, 94, 95)
    r = pct("1.0%", max_n=96)
    assert r.tier is Tier.FEASIBLE
    assert r.ns == (96,)


# --- Not checkable: the grain is no coarser than the printed precision ---------------
# "49%" is [.485, .495], u = .01. n = 100: grain .01 = u, so every
# whole-percent value is reachable. n = 99 is checkable: [48.015, 49.005]
# holds 49: 49/99 = .4949 -> 49%.
def test_known_n_at_the_precision_is_not_checkable():
    r = pct("49%", n=100)
    assert r.tier is Tier.NOT_CHECKABLE
    assert r.inputs_tested == ()
    assert "every" in r.explanation
    assert r.counts == ("49/100 = 49%",)  # the evidence is still shown
    assert pct("49%", n=99).tier is Tier.FEASIBLE


# With max_n = 100, n = 100 is a candidate and always fits, so the search
# cannot fail. The ns are still listed, for inferring the denominator.
# With max_n = 99 it can fail, and n = 99 fits (above).
def test_unknown_n_with_a_bound_past_the_precision_is_not_checkable():
    r = pct("49%", max_n=100)
    assert r.tier is Tier.NOT_CHECKABLE
    assert r.inputs_tested == ()
    assert 100 in r.ns and 99 in r.ns
    assert pct("49%", max_n=99).tier is Tier.FEASIBLE


# --- Hand examples: the ends of the scale and exact halves ----------------------------
# "0.0%", n = 7: 0/7 = 0. "100.0%", n = 7: 7/7 = 1.
# "99.9%", n = 7: [.9985, .9995] * 7 = [6.9895, 6.9965]: none; truncated
# [.999, 1) * 7 = [6.993, 7): none, since 7/7 = 100% does not truncate to
# 99.9%. Infeasible.
def test_ends_of_the_scale():
    assert pct("0.0%", n=7).counts == ("0/7 = 0%",)
    assert pct("100.0%", n=7).counts == ("7/7 = 100%",)
    r = pct("99.9%", n=7)
    assert r.tier is Tier.INFEASIBLE
    assert (r.nearest_below, r.nearest_above) == ("6/7 ≈ 85.714%", "7/7 = 100%")


# n = 8: 1/8 = 12.5% exactly. Half-up prints "13%", half-even "12%":
# [.125, .135] * 8 = [1, 1.08] and [.115, .125] * 8 = [.92, 1] both hold
# 1 at their closed end.
def test_exact_halves_never_flag():
    assert pct("13%", n=8).tier is Tier.FEASIBLE
    assert pct("12%", n=8).tier is Tier.FEASIBLE
    assert pct("12%", n=8).counts == ("1/8 = 12.5%",)


# --- The declaration guards the scope ----------------------------------------------
# Without binary_data nothing runs: a mean percentage, a percent change or a
# weighted share is not a count out of n, and GRIM would flag it falsely.
# The book's infeasible 49.1% with n = 160 is not tested undeclared.
def test_missing_binary_declaration_is_not_checkable():
    for kwargs in (dict(n=160), dict(max_n=161)):
        r = pct("49.1%", binary_data=False, **kwargs)
        assert r.tier is Tier.NOT_CHECKABLE
        assert r.inputs_tested == ()
        assert "count" in r.explanation and "percent change" in r.explanation
        assert r.counts == r.ns == ()


def test_default_is_undeclared():
    r = check_grim_percentage(percentage=Reported("49.1%"), n=160)
    assert r.tier is Tier.NOT_CHECKABLE


# Input errors are still reported without the declaration.
def test_input_errors_come_before_the_declaration():
    with pytest.raises(InputError, match="n or max_n"):
        check_grim_percentage(percentage=Reported("49.1%"))


def test_experimental():
    assert pct("49.1%", n=161).experimental is True


# --- Input errors -------------------------------------------------------------------
@pytest.mark.parametrize(
    "kwargs, message",
    [
        (dict(percentage=Reported("49.1%")), "n or max_n"),
        (dict(percentage=Reported("49.1%"), n=161, max_n=200), "not both"),
        (dict(percentage=Reported("49.1%"), n=0), "at least 1"),
        (dict(percentage=Reported("49.1%"), max_n=0), "at least 1"),
        (dict(percentage=Reported("49.1%"), n=161.0), "whole number"),
        (dict(percentage=Reported("49.1%"), n=True), "whole number"),
        (dict(percentage=Reported("49.1%"), max_n=1_000_000), "at most"),
        (dict(percentage=Reported("-4.0%"), n=50), "between 0 and 100"),
        (dict(percentage=Reported("104.0%"), n=50), "between 0 and 100"),
        # "49.1" without % is read as a proportion, so it says what to do.
        (dict(percentage=Reported("49.1"), n=161), "49.1%"),
    ],
)
def test_input_errors(kwargs, message):
    with pytest.raises(InputError, match=message):
        check_grim_percentage(binary_data=True, **kwargs)


# =============================================================================
# Property: honest percentages, conventionally rounded, never flag
# =============================================================================
def _round(x: Fraction, decimals: int, mode: str) -> str:
    """x >= 0 rounded to text: half-up or half-even."""
    scaled = x * 10**decimals
    q, rem = divmod(scaled.numerator, scaled.denominator)
    if 2 * rem > scaled.denominator or (
        2 * rem == scaled.denominator and (mode == "up" or q % 2 == 1)
    ):
        q += 1
    s = str(q).rjust(decimals + 1, "0")
    return s if decimals == 0 else f"{s[:-decimals]}.{s[-decimals:]}"


def test_property_honest_percentages_never_flag():
    rng = random.Random(20261216)
    for _ in range(3000):
        n = rng.randint(1, 400)
        k = rng.randint(0, n)
        decimals = rng.choice([0, 1, 1, 2])
        mode = rng.choice(["up", "even"])
        if rng.random() < 0.5:
            text = _round(Fraction(100 * k, n), decimals, mode) + "%"
        else:
            text = _round(Fraction(k, n), decimals + 2, mode)
        r = pct(text, n=n)
        assert r.tier in (Tier.FEASIBLE, Tier.NOT_CHECKABLE), (text, k, n)
        assert r.counts, (text, k, n)
        # The true n is always among the candidates when n is not given.
        r = pct(text, max_n=n + rng.randint(0, 50))
        assert n in r.ns, (text, k, n)
        assert r.tier is not Tier.INFEASIBLE
