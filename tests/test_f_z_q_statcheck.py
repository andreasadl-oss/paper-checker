"""f-to-p and z-or-q agree with R `statcheck` on F, Z and Q (release gate, ADR 0007).

The F, Z and Q rows of tests/fixtures/statcheck/statcheck.csv (400 each,
invented, generated offline by tests/fixtures/statcheck/statcheck.R with
statcheck 1.6.1 and R 4.3.3) are compared reading by reading, as
tests/test_statistic_to_p_statcheck.py does for t, χ² and r, and with the
same deliberate differences (each only ever means fewer flags):

    F: our "F upper tail" fits rounded   <=>  statcheck error FALSE
       (one tail: statcheck's one-tailed run gives the same verdict)
    Q: our "Q upper tail" fits rounded   <=>  statcheck error FALSE (likewise)
    Z: our "Z two-sided" fits rounded    <=>  error_two_sided FALSE
       our "Z one-sided" fits rounded    <=>  error_one_sided FALSE

- statcheck's default flags a Z that fits only one-sided unless the text
  says one-tailed; we accept it with the note `one-sided-not-stated`, so
  both readings are compared, not the default verdict.
- "= .000" is read as p below .0005 (statcheck run with pZeroError = FALSE).
- A statistic printed as 0: statcheck takes |0 ± half a unit|, both ends the
  same, so it misses the values between (an F or Q of "0.00" gives p = 1 at
  0 and less at .005; a Z of "0.00" p from .996 to 1). On those rows we may
  only be more lenient.
- No reading in statcheck for a truncated or twice-rounded value: a reading
  that fits only that way is a statcheck error (tier 2 is tested by hand in test_f_to_p.py and
  test_z_or_q.py).

R is not needed to run this test.
"""

import csv
from pathlib import Path

import pytest

from dtacheck.checks.f_to_p import check_f_to_p
from dtacheck.checks.z_or_q import check_z_or_q
from dtacheck.recompute import Fit
from dtacheck.reported import Reported, ReportedP
from dtacheck.result import Tier

FIXTURE = Path(__file__).parent / "fixtures" / "statcheck" / "statcheck.csv"
TYPES = ("F", "Z", "Q")


def _rows() -> list[dict[str, str]]:
    with FIXTURE.open(encoding="utf-8") as f:
        return [r for r in csv.DictReader(line for line in f if not line.startswith("#")) if r["type"] in TYPES]


ROWS = _rows()


def _zero(row: dict[str, str]) -> bool:
    return float(row["statistic"]) == 0


def _expected(row: dict[str, str]) -> dict[str, bool]:
    """statcheck's verdict per reading: does it fit (no error)?"""
    two, one = row["error_two_sided"] == "FALSE", row["error_one_sided"] == "FALSE"
    if row["type"] == "Z":
        return {"Z two-sided": two, "Z one-sided": one}
    assert two == one  # F and Q have one tail
    return {f"{row['type']} upper tail": two}


def result(row: dict[str, str]):
    p = ReportedP(row["p"])
    if row["type"] == "F":
        return check_f_to_p(f=Reported(row["statistic"]), df1=int(row["df"]), df2=int(row["df2"]), p=p, ordinary_p=True)
    if row["type"] == "Q":
        return check_z_or_q(q=Reported(row["statistic"]), df=int(row["df"]), p=p, ordinary_p=True)
    return check_z_or_q(z=Reported(row["statistic"]), p=p, ordinary_p=True)


def _ours(row: dict[str, str]) -> dict[str, bool]:
    """Our readings: does each fit under conventional rounding?"""
    r = result(row)
    assert r.tier is not Tier.NOT_CHECKABLE, row["apa"]
    return {m.method: m.fit is Fit.ROUNDED for m in r.methods_tried}


def test_fixture_covers_every_type_and_verdict():
    for kind in TYPES:
        rows = [r for r in ROWS if r["type"] == kind]
        assert len(rows) == 400, kind
        assert sum(r["error_two_sided"] == "FALSE" for r in rows) >= 100, kind
        assert sum(r["error_two_sided"] == "TRUE" for r in rows) >= 50, kind
        assert sum(r["p"].startswith("<") for r in rows) >= 30, kind
        assert sum(r["p"] in ("n.s.", "> .05") for r in rows) >= 30, kind
    z = [r for r in ROWS if r["type"] == "Z"]
    assert sum(r["error_two_sided"] == "TRUE" and r["error_one_sided"] == "FALSE" for r in z) >= 20


@pytest.mark.parametrize("row", [r for r in ROWS if not _zero(r)], ids=lambda r: r["id"])
def test_agrees_with_statcheck(row):
    assert _ours(row) == _expected(row), row["apa"]


ZERO_STATISTIC = [r for r in ROWS if _zero(r)]


@pytest.mark.parametrize("row", ZERO_STATISTIC, ids=lambda r: r["id"])
def test_zero_statistic_never_stricter_than_statcheck(row):
    ours, theirs = _ours(row), _expected(row)
    assert all(ours[reading] for reading, fits in theirs.items() if fits), row["apa"]
