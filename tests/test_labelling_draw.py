"""Which papers and items are labelled by hand (issue #51)."""

from collections import Counter

import pytest

from dtacheck.validation.draw import ITEM_KINDS, LabelDraw, draw_papers, drawn

PAPERS = [f"PMC{k}" for k in range(1, 51)]


def test_25_of_50_papers_and_4_of_those_in_full():
    # 15% of 25 is 3.75: 4.
    draw = draw_papers("pilot", PAPERS, seed=7, labelled=25)
    assert (len(draw.labelled), len(set(draw.labelled)), len(draw.full), draw.papers) == (25, 25, 4, 50)
    assert set(draw.full) < set(draw.labelled) < set(PAPERS)


def test_the_seed_fixes_the_draw_whatever_the_order_of_the_papers():
    draw = draw_papers("pilot", PAPERS, seed=7, labelled=25)
    assert draw_papers("pilot", PAPERS[::-1], seed=7, labelled=25) == draw
    assert draw_papers("pilot", PAPERS, seed=8, labelled=25) != draw


def test_a_draw_is_never_overwritten(tmp_path):
    path = tmp_path / "draw.json"
    draw = draw_papers("pilot", PAPERS, seed=7, labelled=25)
    draw.save(path)
    with pytest.raises(FileExistsError):
        draw_papers("pilot", PAPERS, seed=8, labelled=25).save(path)
    assert LabelDraw.load(path) == draw


def test_more_papers_than_there_are_is_refused():
    with pytest.raises(ValueError):
        draw_papers("pilot", PAPERS[:20], seed=7, labelled=25)


def test_four_items_per_kind_all_if_fewer_and_all_in_a_full_paper():
    assert drawn(7, "PMC1", "summaries", 3, full=False) == [1, 2, 3]
    assert drawn(7, "PMC1", "summaries", 0, full=False) == []
    assert drawn(7, "PMC1", "summaries", 12, full=True) == list(range(1, 13))
    chosen = drawn(7, "PMC1", "summaries", 12, full=False)
    assert len(chosen) == 4 and chosen == sorted(set(chosen)) and set(chosen) <= set(range(1, 13))
    assert len({tuple(drawn(7, p, k, 12, full=False)) for p in PAPERS[:3] for k in ITEM_KINDS}) > 10


def test_a_corrected_count_keeps_the_items_already_drawn():
    # One item more either stays out or takes the place of one.
    for paper in PAPERS:
        assert len(set(drawn(7, paper, "tests", 10, full=False)) & set(drawn(7, paper, "tests", 11, full=False))) >= 3


def test_every_item_is_as_likely():
    # 4 of 8 items in 2,000 papers: each item about 1,000 times (SD 22).
    times = Counter(k for p in range(2000) for k in drawn(7, f"P{p}", "tests", 8, full=False))
    assert all(900 < times[k] < 1100 for k in range(1, 9))
