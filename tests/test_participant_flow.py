"""Tests for participant-flow reconciliation (catalogue check #2).

Implements Heathers (2025) §4.1.3, "Sample and cell size mysteries". Each
example is worked out in the comment above it, so a reader can verify the
expected answer without running any code.

Gaps are signed as (sum of parts) - total, the book's convention: its note
"70+29+15+32 = 146 (+7)" is four subgroups adding up to 7 more than the
n = 139 they are subgroups of.
"""

import random

import pytest

from dtacheck.checks.participant_flow import Relation, check_participant_flow
from dtacheck.errors import InputError
from dtacheck.result import Tier


# --- Book example 1: Ballot et al. (1989), enrolment and dropouts ----------
# Heathers (2025) §4.1.3, the analyst's notes on the participant flow:
#   984 individuals, 45 excluded for low Hb  -> 984 = 45 + 939   (JH: n=939)
#   672 remained after 2 y, 267 dropped out  -> 939 = 672 + 267  (JH: OK)
#   129 moved + 115 refused + 23 died        -> 129 + 115 = 244, + 23 = 267 (OK)
#   (The book's note reads "129+117+23 = 267"; the printed count is 115.
#   See docs/book-errata.md, entry 1.)
# Every declared relation holds exactly, so the flow reconciles. (939 is the
# analyst's inference from 984 - 45, not a count the paper prints, so the
# first relation holds by construction; it shows how an exclusion step is
# entered.)
BALLOT_COUNTS = {
    "individuals": 984,
    "excluded_low_hb": 45,
    "eligible": 939,
    "remained": 672,
    "dropped_out": 267,
    "moved": 129,
    "refused": 115,
    "died": 23,
}
BALLOT_RELATIONS = [
    "individuals = excluded_low_hb + eligible",
    "eligible = remained + dropped_out",
    "dropped_out = moved + refused + died",
]


def test_book_enrolment_and_dropouts_reconcile():
    r = check_participant_flow(counts=BALLOT_COUNTS, relations=BALLOT_RELATIONS)
    assert r.tier is Tier.FEASIBLE
    assert r.failing == []
    assert [str(h) for h in r.holding] == BALLOT_RELATIONS
    assert set(r.inputs_tested) == set(BALLOT_COUNTS)
    assert r.experimental is True


# --- Book example 1, mistyped: one dropout reason off by two ---------------
# The book's own margin note writes "129+117+23 = 267"; the paper says 115
# refused. Typed with 117: 129 + 117 = 246, + 23 = 269. 269 - 267 = +2,
# so the dropout breakdown fails by +2. The other two relations still hold.
def test_one_wrong_reason_fails_by_its_gap():
    r = check_participant_flow(
        counts={**BALLOT_COUNTS, "refused": 117}, relations=BALLOT_RELATIONS
    )
    assert r.tier is Tier.INFEASIBLE
    [gap] = r.failing
    assert str(gap.relation) == "dropped_out = moved + refused + died"
    assert (gap.parts_sum, gap.total_count, gap.gap) == (269, 267, 2)
    assert len(r.holding) == 2


# --- Book example 2: Ballot et al. (1989), Table 4 -------------------------
# Heathers (2025) §4.1.3: female fortified group, n = 139. Four breakdowns of
# that group into subgroups, none of which adds up to 139:
#   70 + 29 + 15 + 32 = 146   146 - 139 = +7
#   126 + 29          = 155   155 - 139 = +16
#   51 + 49 + 53      = 153   153 - 139 = +14
#   53 + 65 + 34      = 152   152 - 139 = +13
# Every relation fails, and each is named with its own gap.
TABLE_4_COUNTS = {
    "female_fortified": 139,
    "a1": 70, "a2": 29, "a3": 15, "a4": 32,
    "b1": 126, "b2": 29,
    "c1": 51, "c2": 49, "c3": 53,
    "d1": 53, "d2": 65, "d3": 34,
}
TABLE_4_RELATIONS = [
    "female_fortified = a1 + a2 + a3 + a4",
    "female_fortified = b1 + b2",
    "female_fortified = c1 + c2 + c3",
    "female_fortified = d1 + d2 + d3",
]


def test_book_table_4_every_breakdown_fails_with_its_gap():
    r = check_participant_flow(counts=TABLE_4_COUNTS, relations=TABLE_4_RELATIONS)
    assert r.tier is Tier.INFEASIBLE
    assert [(str(g.relation), g.parts_sum, g.gap) for g in r.failing] == [
        ("female_fortified = a1 + a2 + a3 + a4", 146, 7),
        ("female_fortified = b1 + b2", 155, 16),
        ("female_fortified = c1 + c2 + c3", 153, 14),
        ("female_fortified = d1 + d2 + d3", 152, 13),
    ]
    assert r.holding == []
    assert "4 of 4" in r.explanation


# --- Invented example: parts falling short give a negative gap -------------
# 120 enrolled; 12 excluded, 100 analysed. 12 + 100 = 112. 112 - 120 = -8:
# eight participants are unaccounted for.
def test_parts_short_of_total_give_negative_gap():
    r = check_participant_flow(
        counts={"enrolled": 120, "excluded": 12, "analysed": 100},
        relations=["enrolled = excluded + analysed"],
    )
    assert r.tier is Tier.INFEASIBLE
    [gap] = r.failing
    assert gap.gap == -8
    assert "-8" in str(gap)


# --- Relations as objects, and a one-part relation -------------------------
# "analysed in abstract = analysed in flow diagram": 88 = 88 holds. A relation
# with one part is how two places in the paper that should agree are compared.
def test_relation_objects_and_single_part():
    r = check_participant_flow(
        counts={"analysed_abstract": 88, "analysed_flow": 88},
        relations=[Relation(total="analysed_abstract", parts=("analysed_flow",))],
    )
    assert r.tier is Tier.FEASIBLE


# 10 = 4 + 6 holds however the relation is spaced; it is shown back tidied.
def test_relation_text_is_read_with_free_spacing():
    r = check_participant_flow(
        counts={"enrolled": 10, "excluded": 4, "analysed": 6},
        relations=["  enrolled=excluded+  analysed "],
    )
    assert r.tier is Tier.FEASIBLE
    assert r.holding == [Relation(total="enrolled", parts=("excluded", "analysed"))]
    assert str(r.holding[0]) == "enrolled = excluded + analysed"


# --- Counts not used by any relation are not tested ------------------------
def test_inputs_tested_are_the_counts_in_relations():
    r = check_participant_flow(
        counts={"enrolled": 10, "a": 4, "b": 6, "unused": 99},
        relations=["enrolled = a + b"],
    )
    assert r.tier is Tier.FEASIBLE
    assert r.inputs_tested == ("enrolled", "a", "b")


# --- Not checkable: no relations declared ----------------------------------
# Relations are never guessed: with counts alone there is nothing to test.
@pytest.mark.parametrize("counts", [BALLOT_COUNTS, {}, None])
def test_no_relations_is_not_checkable(counts):
    r = check_participant_flow(counts=counts, relations=[])
    assert r.tier is Tier.NOT_CHECKABLE
    assert "relation" in r.explanation
    assert r.inputs_tested == ()


def test_defaults_are_not_checkable():
    assert check_participant_flow().tier is Tier.NOT_CHECKABLE


# --- Input errors: never a pass --------------------------------------------
@pytest.mark.parametrize(
    "counts, relations, message",
    [
        # A relation naming a count that was not supplied.
        ({"enrolled": 10, "a": 4}, ["enrolled = a + b"], "b"),
        ({"a": 4, "b": 6}, ["enrolled = a + b"], "enrolled"),
        # Malformed relation text.
        ({"a": 1, "b": 1}, ["a + b"], "cannot read relation"),
        ({"a": 1, "b": 1}, ["a = "], "cannot read relation"),
        ({"a": 1, "b": 1}, ["a = b = b"], "cannot read relation"),
        ({"a": 1, "b": 1}, ["a = b + + b"], "cannot read relation"),
        # A count named twice in one relation is almost surely a typing slip.
        ({"a": 2, "b": 1}, ["a = b + b"], "twice"),
        ({"a": 2, "b": 1}, ["a = a + b"], "twice"),
        # Counts must be whole, non-negative numbers.
        ({"a": -1, "b": 1}, ["b = a"], "negative"),
        ({"a": 1.0, "b": 1}, ["b = a"], "whole number"),
        ({"a": True, "b": 1}, ["b = a"], "whole number"),
        ({"": 1, "b": 1}, ["b = a"], "name"),
        ({"a = b": 1, "b": 1}, ["b = b"], "name"),
    ],
)
def test_bad_input_is_an_input_error(counts, relations, message):
    with pytest.raises(InputError, match=message):
        check_participant_flow(counts=counts, relations=relations)


def test_a_single_relation_string_is_an_input_error():
    # A bare string would be read letter by letter; ask for a list instead.
    with pytest.raises(InputError, match="list"):
        check_participant_flow(counts={"a": 1, "b": 1}, relations="a = b")


# --- Property: honest flows never fail -------------------------------------
# Build random flows top-down from true counts: each node's count is split
# into a random number of whole parts that add up to it exactly, a few
# levels deep. Declare every split as a relation, in random order and
# random spacing. A flow built this way must never come out INFEASIBLE.
def _random_flow(rng: random.Random):
    counts: dict[str, int] = {"n0": rng.randint(0, 2000)}
    relations: list[str] = []
    frontier = ["n0"]
    while frontier and len(counts) < 40:
        node = frontier.pop(rng.randrange(len(frontier)))
        k = rng.randint(1, 4)
        cuts = sorted(rng.randint(0, counts[node]) for _ in range(k - 1))
        sizes = [b - a for a, b in zip([0, *cuts], [*cuts, counts[node]])]
        names = []
        for size in sizes:
            name = f"n{len(counts)}"
            counts[name] = size
            names.append(name)
            if rng.random() < 0.5:
                frontier.append(name)
        sep = rng.choice([" + ", "+", "  +  "])
        relations.append(f"{node}{rng.choice([' = ', '='])}{sep.join(names)}")
    rng.shuffle(relations)
    return counts, relations


def test_property_honest_flows_never_flagged():
    rng = random.Random(20261214)
    for _ in range(500):
        counts, relations = _random_flow(rng)
        r = check_participant_flow(counts=counts, relations=relations)
        assert r.tier is Tier.FEASIBLE, (counts, relations, r.failing)
