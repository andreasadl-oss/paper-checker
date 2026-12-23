"""Tests for `grim-percentage` with the printed count (issue #49, rules 1
and 2; catalogue check #4).

A cell "45 (30.0)" prints a count beside its percentage, so the count is
known and only the denominator is open. The percentage fits a denominator d
if count/d lies in the closed interval the printed value stands for:

    count / (v + u/2) <= d <= count / (v - u/2)

(v the printed value, u one unit of its last decimal, on the proportion
scale). Which d are accepted is an input: `n` is n alone, `max_n` is every
whole number from the count up to it (participants may be missing), and
`denominators` adds others (a row total, the whole sample).

Hand-worked for the count 45 (agreed on issue #49, invented):

- 30.0% is [.2995, .3005]: 45/.3005 = 149.75, 45/.2995 = 150.25: d = 150.
- 31.2% is [.3115, .3125]: 45/.3125 = 144 exactly, 45/.3115 = 144.46: d =
  144 (45/144 = 31.25%, an exact half).
- 29.0% is [.2895, .2905]: 154.905 to 155.44: d = 155.
And for 105: 70.9% is [.7085, .7095]: 147.99 to 148.20: d = 148.
"""

import random
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP
from fractions import Fraction

import pytest

from dtacheck.checks.grim_percentage import check_grim_percentage
from dtacheck.errors import InputError
from dtacheck.reported import Reported
from dtacheck.result import Tier
from rounding import round_fraction


def pct(text, count, binary_data=True, **kw):
    return check_grim_percentage(percentage=Reported(text), count=count, binary_data=binary_data, **kw)


# --- The agreed examples ---------------------------------------------------------------------

@pytest.mark.parametrize("text, tier, fit", [
    ("30.0%", Tier.FEASIBLE, ("150",)),
    ("31.2%", Tier.FEASIBLE, ("144",)),
    ("29.0%", Tier.INFEASIBLE, ()),
])
def test_agreed_examples_with_participants_possibly_missing(text, tier, fit):
    r = pct(text, 45, max_n=150)
    assert (r.tier, r.denominators_that_fit) == (tier, fit)
    assert r.denominators_tried == ("45 to 150",)
    assert r.inputs_tested == ("percentage", "count", "max_n")
    assert r.count == 45 and r.experimental


def test_another_accepted_denominator_clears_the_flag():
    r = pct("29.0%", 45, max_n=150, denominators=[155, 300])
    assert (r.tier, r.denominators_that_fit) == (Tier.FEASIBLE, ("155",))
    assert r.denominators_tried == ("45 to 150", "155", "300")
    assert r.inputs_tested == ("percentage", "count", "max_n", "denominators")


def test_n_accepts_n_alone():
    # Men 105 (70.9): 105/150 = 70.0%; 105/148 = 70.946% needs two missing.
    assert pct("70.9%", 105, max_n=150).tier is Tier.FEASIBLE
    r = pct("70.9%", 105, n=150)
    assert (r.tier, r.denominators_tried) == (Tier.INFEASIBLE, ("150",))
    assert pct("70.0%", 105, n=150).tier is Tier.FEASIBLE
    assert pct("70.9%", 105, n=150, denominators=[148]).tier is Tier.FEASIBLE


# --- Evidence --------------------------------------------------------------------------------

def test_a_flag_shows_the_nearest_shares():
    # 45/d is at least 45/150 = 30% within the range, so nothing lies below
    # 29.0%; with 300 accepted too, 45/300 = 15% does.
    r = pct("29.0%", 45, max_n=150)
    assert (r.nearest_below, r.nearest_above) == ("", "45/150 = 30%")
    r = pct("29.0%", 45, max_n=150, denominators=[300])
    assert (r.nearest_below, r.nearest_above) == ("45/300 = 15%", "45/150 = 30%")
    assert "45" in r.explanation and "29.0%" in r.explanation


def test_a_coarse_percentage_lists_a_span_of_denominators():
    # "30%" is [.295, .305]: 45/.305 = 147.5, 45/.295 = 152.5.
    assert pct("30%", 45, max_n=160).denominators_that_fit == ("148 to 152",)
    assert pct("30%", 45, max_n=150, denominators=[151, 152, 300]).denominators_that_fit == ("148 to 152",)


def test_truncation_is_unusual_rounding():
    # 2/3 = 66.67% truncates to 66.6%; [.6655, .6665] holds 2/d for no d.
    r = pct("66.6%", 2, n=3)
    assert (r.tier, r.denominators_that_fit, r.denominators_if_truncated) == (Tier.UNUSUAL_ROUNDING, (), ("3",))


def test_a_proportion_is_read_and_shown_as_one():
    r = pct("0.29", 45, n=150)
    assert (r.tier, r.nearest_above) == (Tier.INFEASIBLE, "45/150 = 0.3")


# --- The ends --------------------------------------------------------------------------------

def test_zero_and_all():
    assert pct("0.0%", 0, max_n=150).tier is Tier.FEASIBLE
    assert pct("0%", 0, n=150).tier is Tier.FEASIBLE
    assert pct("0.7%", 0, max_n=150).tier is Tier.INFEASIBLE
    assert pct("100.0%", 150, max_n=150).tier is Tier.FEASIBLE
    assert pct("0%", 1, n=150).tier is Tier.UNUSUAL_ROUNDING  # 0.67%, truncated
    assert pct("0%", 1, n=50).tier is Tier.INFEASIBLE  # 2%
    assert pct("0%", 1, n=200).tier is Tier.FEASIBLE  # 0.5%, an exact half


# ADR 0012: NOT_CHECKABLE only if no printed value could have failed. The
# count fixes the lowest share, count/max_n, so lower values almost always
# fail, however coarse the print: 45/150 = 30%, so "29%" would. To reach
# every whole percent, count/max_n must round to 0% and count be about 100
# or more: 200/40,000 = 0.5% prints as 0% and 200/202 = 99.0%.
def test_not_checkable_only_when_every_printed_value_fits():
    assert pct("30%", 45, max_n=150).tier is Tier.FEASIBLE
    assert pct("29%", 45, max_n=150).tier is Tier.INFEASIBLE
    r = pct("49%", 200, max_n=40_000)
    assert (r.tier, r.inputs_tested) == (Tier.NOT_CHECKABLE, ())
    assert pct("49%", 200, max_n=39_999).tier is Tier.FEASIBLE  # 0% can fail
    assert pct("49%", 200, n=40_000).tier is Tier.INFEASIBLE


# --- Declaration and input errors ------------------------------------------------------------

def test_undeclared_is_not_checkable():
    r = pct("29.0%", 45, max_n=150, binary_data=False)
    assert (r.tier, r.inputs_tested) == (Tier.NOT_CHECKABLE, ())
    assert pct("29.0%", 45, max_n=1_000_000).tier is Tier.FEASIBLE  # no search: no bound on max_n


@pytest.mark.parametrize("kw, message", [
    (dict(count=45), "n or max_n"),
    (dict(count=45, n=150, max_n=150), "not both"),
    (dict(count=-1, n=150), "count must not be negative"),
    (dict(count=True, n=150), "whole number"),
    (dict(count=160, n=150), "above every"),
    (dict(count=45, n=150, denominators=[0]), "at least 1"),
    (dict(count=45, n=150, denominators=[]), "at least one"),
    (dict(count=45, n=150, denominators=155), "list"),
    (dict(n=150, denominators=[155]), "needs the count"),
])
def test_input_errors(kw, message):
    with pytest.raises(InputError, match=message):
        check_grim_percentage(percentage=Reported("29.0%"), binary_data=True, **kw)


def test_a_count_above_n_is_tested_against_the_other_denominators():
    # 160 of 210 (76.2%): more than the group's 150, a share of the row.
    assert pct("76.2%", 160, max_n=150, denominators=[210]).tier is Tier.FEASIBLE


def test_without_a_count_nothing_changes():
    r = check_grim_percentage(percentage=Reported("49.1%"), n=161, binary_data=True)
    assert list(r.evidence()) == ["reported_percentage", "counts", "counts_if_truncated", "nearest_below",
                                  "nearest_above", "ns", "ns_if_truncated"]


# --- Property: honest "n (%)" cells never flag -----------------------------------------------
# A table of groups: each cell's percentage is of its group, of the group
# without the participants missing for that variable, of the row, or of the
# whole sample, rounded half up or half even.

def test_property_honest_counts_never_flag():
    rng = random.Random(20261223)
    for _ in range(6000):
        sizes = [rng.randint(1, 400) for _ in range(rng.randint(1, 4))]
        missing = [rng.choice([0, 0, rng.randint(0, n - 1)]) for n in sizes]
        counts = [rng.randint(0, n - m) for n, m in zip(sizes, missing)]
        n, m, k = sizes[0], missing[0], counts[0]
        share = rng.choice(["group", "missing", "row", "whole"])
        of = {"group": n, "missing": n - m, "row": sum(counts), "whole": sum(sizes)}[share]
        if of == 0:
            continue
        decimals, mode = rng.choice([0, 1, 1, 2]), rng.choice([ROUND_HALF_UP, ROUND_HALF_EVEN])
        text = (round_fraction(Fraction(100 * k, of), decimals, mode) + "%" if rng.random() < .7
                else round_fraction(Fraction(k, of), decimals + 2, mode))
        others = [d for d in (sum(counts), sum(sizes)) if d > 0]
        r = pct(text, k, max_n=n, denominators=others)
        assert r.tier in (Tier.FEASIBLE, Tier.NOT_CHECKABLE), (text, k, n, others)
        if share != "missing":  # nobody missing: n alone, and the others
            assert pct(text, k, n=n, denominators=others).tier in (Tier.FEASIBLE, Tier.NOT_CHECKABLE)


def test_property_agrees_with_trying_every_denominator():
    # An independent brute force: round and truncate count/d for every d.
    rng = random.Random(4949)

    def prints(k, d, decimals):
        x = Fraction(100 * k, d) * 10**decimals
        whole = x.numerator // x.denominator
        near = {whole, whole + 1} if x - whole == Fraction(1, 2) else {whole + (x - whole > Fraction(1, 2))}
        return near, whole

    seen = set()
    for _ in range(3000):
        n, decimals = rng.randint(1, 60), rng.choice([0, 1])
        k = rng.randint(0, n)
        v = rng.choice([rng.randint(0, 100 * 10**decimals), *prints(k, rng.randint(max(k, 1), n + 5), decimals)[0]])
        text = f"{v // 10**decimals}" + (f".{v % 10**decimals}" if decimals else "") + "%"
        tried = range(max(k, 1), n + 1)
        rounded = any(v in prints(k, d, decimals)[0] for d in tried)
        truncated = any(v == prints(k, d, decimals)[1] for d in tried)
        expected = Tier.FEASIBLE if rounded else Tier.UNUSUAL_ROUNDING if truncated else Tier.INFEASIBLE
        assert pct(text, k, max_n=n).tier is expected, (text, k, n)
        seen.add(expected)
    assert len(seen) == 3
