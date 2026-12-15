"""GRIM agrees with R `scrutiny` (release gate, ADR 0007).

tests/fixtures/scrutiny/grim.csv holds GRIM inputs and scrutiny's verdicts,
generated offline by tests/fixtures/scrutiny/grim.R (see
docs/scrutiny-fixtures.md). R is not needed to run this test.

scrutiny is asked twice per row, with `data_type = "integer"`:
`rounding = "up_or_down"` (its default: a tie rounded either way) and
`rounding = "trunc"`. Our tiers map onto the pair:

    FEASIBLE or NOT_CHECKABLE  <=>  up_or_down TRUE
    UNUSUAL_ROUNDING           <=>  up_or_down FALSE, trunc TRUE
    INFEASIBLE                 <=>  up_or_down FALSE, trunc FALSE

NOT_CHECKABLE here is only ever the "every printed mean is possible" case
(n * items at least 10^decimals), where scrutiny says TRUE: consistent,
but untested. There are no documented exceptions: every row agrees.
"""

import csv
from pathlib import Path

import pytest

from dtacheck.checks.grim import check_grim
from dtacheck.reported import Reported
from dtacheck.result import Tier

FIXTURE = Path(__file__).parent / "fixtures" / "scrutiny" / "grim.csv"


def _rows() -> list[dict[str, str]]:
    with FIXTURE.open(encoding="utf-8") as f:
        return list(csv.DictReader(line for line in f if not line.startswith("#")))


ROWS = _rows()


def _expected(row: dict[str, str]) -> set[Tier]:
    if row["up_or_down"] == "TRUE":
        return {Tier.FEASIBLE, Tier.NOT_CHECKABLE}
    if row["trunc"] == "TRUE":
        return {Tier.UNUSUAL_ROUNDING}
    return {Tier.INFEASIBLE}


def test_fixture_covers_every_tier_and_the_book():
    seen = {frozenset(_expected(r)) for r in ROWS}
    assert len(seen) == 3
    assert sum(r["source"].startswith("Heathers 2025") for r in ROWS) == 10
    assert len(ROWS) >= 600


@pytest.mark.parametrize("row", ROWS, ids=lambda r: f"{r['x']}-n{r['n']}-i{r['items']}")
def test_agrees_with_scrutiny(row):
    # The printed text keeps its decimals; scrutiny got them as digits_x.
    x = row["x"]
    decimals = len(x.split(".")[1]) if "." in x else 0
    assert decimals == int(row["digits_x"])
    r = check_grim(mean=Reported(x), n=int(row["n"]), items=int(row["items"]), integer_data=True)
    assert r.tier in _expected(row), row
