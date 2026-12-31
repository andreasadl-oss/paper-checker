"""statistic-to-p agrees with R `statcheck` (release gate, ADR 0007).

tests/fixtures/statcheck/statcheck.csv holds results with a p, the APA
string statcheck read ("t(28) = 2.20, p = .036") and its verdicts,
generated offline by tests/fixtures/statcheck/statcheck.R (see
docs/scrutiny-fixtures.md). R is not needed to run this test. This file
checks its t, χ² and r rows; F, Z and Q are tests/test_f_z_q_statcheck.py.

statcheck 1.6.1 reads each statistic as its rounding interval, as
`check_statistic_to_p` does, and asks whether the reported p fits the p
range it gives. It is asked with `pZeroError = FALSE` (see below), once
two-tailed (`error_two_sided`) and once with `OneTailedTests = TRUE`
(`error_one_sided`: tail(|t|), the one-sided reading in the data's
direction; χ² is the same either way). With nothing entered about
sidedness, we try the same readings, so they are compared one by one:

    our "t two-sided" (or "r two-sided") fits rounded  <=>  error_two_sided FALSE
    our "t one-sided" (or "r one-sided") fits rounded  <=>  error_one_sided FALSE
    our "χ² upper tail" fits rounded                   <=>  both FALSE

statcheck has no reading for a truncated or twice-rounded value, so it does
not separate tier 2 from tier 1, and a reading that fits only that way is a
statcheck error.
The tier and the note follow from the readings (tests/test_statistic_to_p.py).
Where we differ on purpose, the difference only ever means fewer flags
from dtacheck:

- **One-sided without "one-tailed" in the text.** statcheck's default
  flags a p that fits only one-sided unless the text says one-tailed; we
  accept it, with the note `one-sided-not-stated` (ticket 23). That is why
  both readings are compared, not statcheck's default verdict.
- **"= .000".** statcheck's default (`pZeroError = TRUE`) counts it an
  error always; we read it as p below .0005, as software prints it. So we
  compare with `pZeroError = FALSE`, and `error_default` differs from
  `error_two_sided` only on such rows (asserted below).
- **A statistic printed as 0.** statcheck takes the interval
  |0 ± half a unit|, both ends the same size, so it misses the values
  between: for "t(5) = 0.00" it gives p = .9962 only, where the true t may
  be anywhere in [-.005, .005], p .9962 to 1. On those rows
  (`ZERO_STATISTIC`) we may only be more lenient.
- **Closed intervals.** We accept an exact half either way; statcheck
  rounds with R's `round`. The p-values come from continuous
  distributions, so a tie is vanishingly unlikely; any row on one would
  fail here and be listed with its reason.

Tier 2 (a reading that fits only if truncated or rounded twice) has no statcheck
counterpart, so it is tested by hand (tests/test_statistic_to_p.py).
The test was checked to fail: reading r with df = n instead of n − 2
fails 92 rows, the t tail at df + 1 fails 71.
"""

import csv
from pathlib import Path

import pytest

from dtacheck.checks.statistic_to_p import check_statistic_to_p
from dtacheck.recompute import Fit
from dtacheck.reported import Reported, ReportedP
from dtacheck.result import Tier

FIXTURE = Path(__file__).parent / "fixtures" / "statcheck" / "statcheck.csv"
TYPES = ("t", "chi2", "r")


def _rows() -> list[dict[str, str]]:
    with FIXTURE.open(encoding="utf-8") as f:
        return [r for r in csv.DictReader(line for line in f if not line.startswith("#")) if r["type"] in TYPES]


ROWS = _rows()


def _zero(row: dict[str, str]) -> bool:
    return float(row["statistic"]) == 0


def _expected(row: dict[str, str]) -> dict[str, bool]:
    """statcheck's verdict per reading: does it fit (no error)?"""
    two, one = row["error_two_sided"] == "FALSE", row["error_one_sided"] == "FALSE"
    if row["type"] == "chi2":
        assert two == one  # χ² has one tail
        return {"χ² upper tail": two}
    return {f"{row['type']} two-sided": two, f"{row['type']} one-sided": one}


def _ours(row: dict[str, str]) -> dict[str, bool]:
    """Our readings: does each fit under conventional rounding?"""
    r = check_statistic_to_p(
        **{row["type"]: Reported(row["statistic"])}, df=int(row["df"]), p=ReportedP(row["p"]), ordinary_p=True
    )
    assert r.tier is not Tier.NOT_CHECKABLE, row["apa"]
    return {m.method: m.fit is Fit.ROUNDED for m in r.methods_tried}


def _verdict(row: dict[str, str]) -> str:
    """"two-sided" (fits so), "one-sided" (fits only so) or "error"."""
    if row["error_two_sided"] == "FALSE":
        return "two-sided"
    return "one-sided" if row["error_one_sided"] == "FALSE" else "error"


def test_fixture_covers_every_verdict_and_the_book():
    verdicts = [_verdict(r) for r in ROWS]
    for kind in ("t", "chi2", "r"):
        kinds = [v for r, v in zip(ROWS, verdicts) if r["type"] == kind]
        assert kinds.count("two-sided") >= 50 and kinds.count("error") >= 50, kind
        if kind != "chi2":
            assert kinds.count("one-sided") >= 20, kind
    assert sum(r["source"].startswith("Heathers 2025") for r in ROWS) == 4
    assert sum(r["p"].startswith("<") for r in ROWS) >= 50
    assert sum(r["p"] in ("n.s.", "> .05") for r in ROWS) >= 50
    assert len(ROWS) >= 1000


# statcheck's pZeroError: its default flags "= .000" (any number of zeros)
# whatever the statistic; that is the only place the default differs.
def test_default_differs_only_on_p_zero():
    differ = [r for r in ROWS if r["error_default"] != r["error_two_sided"]]
    assert differ
    assert all(float(r["p"].removeprefix("= ")) == 0 and r["error_default"] == "TRUE" for r in differ)


@pytest.mark.parametrize("row", [r for r in ROWS if not _zero(r)], ids=lambda r: r["id"])
def test_agrees_with_statcheck(row):
    assert _ours(row) == _expected(row), row["apa"]


ZERO_STATISTIC = [r for r in ROWS if _zero(r)]


# Where statcheck misses the values around 0, we may only be more lenient.
@pytest.mark.parametrize("row", ZERO_STATISTIC, ids=lambda r: r["id"])
def test_zero_statistic_never_stricter_than_statcheck(row):
    ours, theirs = _ours(row), _expected(row)
    assert all(ours[reading] for reading, fits in theirs.items() if fits), row["apa"]


def test_zero_statistic_rows_exist_and_some_differ():
    assert len(ZERO_STATISTIC) >= 5
    assert any(_ours(r) != _expected(r) for r in ZERO_STATISTIC)
