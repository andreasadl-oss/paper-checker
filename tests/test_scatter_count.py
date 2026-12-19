"""Tests for the scatter-plot marker count (catalogue no. 25, book §7.1).

Heathers (2025) §7.1 (p. 43) treats scatter plots as a data source: each
marker is a participant's (x, y). The cheapest thing a plot can show is how
many markers it has. Overplotting and identical values only ever hide
markers, so a plot of one sample, one marker per participant, can show at
most n distinct markers: more than n is impossible; n or fewer is not.

The examples are invented (ADR 0010); the book has no worked count.
"""

import pytest

from dtacheck.checks.scatter_count import check_scatter_count
from dtacheck.errors import InputError
from dtacheck.result import Tier


def count(markers: int, n: int, one_sample: bool = True):
    return check_scatter_count(markers=markers, n=n, one_sample=one_sample)


# 26 markers, n = 25: one marker more than there are participants. Hidden
# markers can only lower the count, so no reading gives 26: INFEASIBLE.
def test_more_markers_than_n_is_infeasible():
    r = count(26, 25)
    assert r.tier is Tier.INFEASIBLE
    assert (r.markers, r.n, r.excess) == (26, 25, 1)
    assert r.inputs_tested == ("markers", "n")
    assert "26" in r.explanation and "25" in r.explanation


# 25 markers, n = 25: every participant visible. 22 markers: three hidden
# by overplotting or identical values. Both fit: FEASIBLE (the count could
# have exceeded n, so it was tested).
@pytest.mark.parametrize("markers", [25, 22, 0])
def test_n_or_fewer_markers_is_feasible(markers):
    r = count(markers, 25)
    assert r.tier is Tier.FEASIBLE
    assert r.excess == 0
    assert r.inputs_tested == ("markers", "n")


# Without the declaration the plot may pool groups, repeat time points or
# plot summaries, and then more markers than n is honest: nothing tested.
def test_without_one_sample_declaration_not_checkable():
    r = count(26, 25, one_sample=False)
    assert r.tier is Tier.NOT_CHECKABLE
    assert r.inputs_tested == ()
    assert "one_sample" in r.explanation or "one sample" in r.explanation


@pytest.mark.parametrize(
    "markers, n, message",
    [
        (-1, 25, "markers must not be negative"),
        (25, -1, "n must be at least 1"),
        (25, 0, "n must be at least 1"),
        (2.5, 25, "markers must be a whole number"),
        (25, 24.0, "n must be a whole number"),
        (True, 25, "markers must be a whole number"),
    ],
)
def test_input_errors(markers, n, message):
    with pytest.raises(InputError, match=message):
        count(markers, n)


def test_is_experimental():
    assert count(25, 25).experimental
