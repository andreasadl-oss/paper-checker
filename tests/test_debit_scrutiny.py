"""DEBIT agrees with R `scrutiny` (release gate, ADR 0007).

tests/fixtures/scrutiny/debit.csv holds DEBIT inputs and scrutiny's
verdicts, generated offline by tests/fixtures/scrutiny/debit.R (see
docs/scrutiny-fixtures.md). R is not needed to run this test.

scrutiny 1.0.0's `debit()` with `formula = "exact"` runs the same test as
`check_debit`: some whole count of ones k in 0..n with k/n in the mean's
interval and an SD in the SD's interval. It is asked, with
`data_type = "integer"`, once per SD denominator (`sd_meaning` "sd_sample",
n - 1, and "sd_pop", n) and under three readings:

    up_or_down  both values rounded (a tie either way)
    trunc       both truncated
    mixed       one rounded and the other truncated, either SD (see the R script)

Our tiers map onto them:

    FEASIBLE          <=>  sample or pop up_or_down TRUE
    UNUSUAL_ROUNDING  <=>  both up_or_down FALSE; a trunc or mixed TRUE
    INFEASIBLE        <=>  all FALSE

and, when FEASIBLE, `formulas` lists "n - 1" exactly when the sample
reading is TRUE and "n" exactly when the population one is.

DEBIT is never NOT_CHECKABLE with the declaration (ADR 0012: an SD above
what any 0/1 data reach always fails), so no row needs reading differently
from scrutiny, and no row needs an exception.
"""

import csv
from pathlib import Path

import pytest

from dtacheck.checks.debit import check_debit
from dtacheck.reported import Reported
from dtacheck.result import Tier

FIXTURE = Path(__file__).parent / "fixtures" / "scrutiny" / "debit.csv"


def _rows() -> list[dict[str, str]]:
    with FIXTURE.open(encoding="utf-8") as f:
        return list(csv.DictReader(line for line in f if not line.startswith("#")))


ROWS = _rows()


def _expected(row: dict[str, str]) -> Tier:
    if "TRUE" in (row["sample_up_or_down"], row["pop_up_or_down"]):
        return Tier.FEASIBLE
    if "TRUE" in (row["sample_trunc"], row["pop_trunc"], row["mixed"]):
        return Tier.UNUSUAL_ROUNDING
    return Tier.INFEASIBLE


def test_fixture_covers_every_tier_and_the_book():
    tiers = [_expected(r) for r in ROWS]
    for tier in (Tier.FEASIBLE, Tier.UNUSUAL_ROUNDING, Tier.INFEASIBLE):
        assert tiers.count(tier) >= 50, tier
    # Tier 2 through each kind of reading.
    unusual = [r for r, t in zip(ROWS, tiers) if t is Tier.UNUSUAL_ROUNDING]
    assert sum("TRUE" not in (r["sample_trunc"], r["pop_trunc"]) for r in unusual) >= 5
    assert sum("TRUE" in (r["sample_trunc"], r["pop_trunc"]) for r in unusual) >= 5
    # Each SD denominator fits alone somewhere.
    feasible = [r for r, t in zip(ROWS, tiers) if t is Tier.FEASIBLE]
    assert sum(r["pop_up_or_down"] == "FALSE" for r in feasible) >= 20
    assert sum(r["sample_up_or_down"] == "FALSE" for r in feasible) >= 20
    assert sum(r["source"].startswith("Heathers 2025") for r in ROWS) == 38 + 7
    assert len(ROWS) >= 900


@pytest.mark.parametrize("row", ROWS, ids=lambda r: f"{r['x']}-{r['sd']}-n{r['n']}")
def test_agrees_with_scrutiny(row):
    # The printed text keeps its decimals; scrutiny got them as digits_x, digits_sd.
    for value, digits in ((row["x"], row["digits_x"]), (row["sd"], row["digits_sd"])):
        assert (len(value.split(".")[1]) if "." in value else 0) == int(digits)
    r = check_debit(mean=Reported(row["x"]), sd=Reported(row["sd"]), n=int(row["n"]), binary_data=True)
    tier = _expected(row)
    assert r.tier is tier, row
    if tier is Tier.FEASIBLE:
        expected = tuple(f for f, col in (("n - 1", "sample_up_or_down"), ("n", "pop_up_or_down")) if row[col] == "TRUE")
        assert r.formulas == expected, row
