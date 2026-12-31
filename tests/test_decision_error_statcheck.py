"""The decision-error note against R `statcheck`'s decision errors (issue 33).

statcheck marks a "decision error" (its gross inconsistency) when the
reported p and the p it computes lie on different sides of alpha (.05,
with a p exactly at alpha significant: `pEqualAlphaSig = TRUE`). dtacheck's
note `decision-error` is stricter by design: it needs no reading to fit the
reported p, the whole claim on one side of alpha, and **every** reading
tried (two- and one-sided), over the printed statistic's whole rounding
interval, on the other side.

So on every row of tests/fixtures/statcheck/statcheck.csv (t, F, χ², r, Z
and Q), the rows with our note must be a subset of statcheck's decision
errors (both its two- and its one-tailed run, `pZeroError = FALSE`, as for
the error verdicts). Every statcheck decision error without our note must
be explained by one of these categories, each counted:

- `reading fits`: some reading fits the reported p (rounded, once or twice, or truncated),
  so the p is not part of a flag (e.g. it fits one-sided, which statcheck's
  two-tailed run does not try);
- `straddles alpha`: the reported claim itself straddles alpha ("= .05" is
  .045 to .055);
- `a reading keeps the conclusion`: some reading tried, one-sided included,
  lies wholly on the claim's side of alpha;
- `recomputed p touches alpha`: some reading's range, over the printed
  statistic's rounding interval, reaches alpha (statcheck reads one value).

R is not needed to run this test.
"""

import csv
from collections import Counter
from pathlib import Path

from dtacheck.checks.f_to_p import check_f_to_p
from dtacheck.checks.statistic_to_p import check_statistic_to_p
from dtacheck.checks.z_or_q import check_z_or_q
from dtacheck.recompute import ALPHA, Range, side_of
from dtacheck.reported import Reported, ReportedP

FIXTURE = Path(__file__).parent / "fixtures" / "statcheck" / "statcheck.csv"
CODE = "decision-error"


def _rows() -> list[dict[str, str]]:
    with FIXTURE.open(encoding="utf-8") as f:
        return list(csv.DictReader(line for line in f if not line.startswith("#")))


ROWS = _rows()


def result(row: dict[str, str]):
    stat, p = Reported(row["statistic"]), ReportedP(row["p"])
    kind = row["type"]
    if kind in ("t", "chi2", "r"):
        return check_statistic_to_p(**{kind: stat}, df=int(row["df"]), p=p, ordinary_p=True)
    if kind == "F":
        return check_f_to_p(f=stat, df1=int(row["df"]), df2=int(row["df2"]), p=p, ordinary_p=True)
    if kind == "Q":
        return check_z_or_q(q=stat, df=int(row["df"]), p=p, ordinary_p=True)
    return check_z_or_q(z=stat, p=p, ordinary_p=True)


def _theirs(row: dict[str, str]) -> bool:
    return row["decision_error_two_sided"] == "TRUE"


def _why_not(row: dict[str, str]) -> str:
    """The category that explains a statcheck decision error without our note."""
    r = result(row)
    claim = ReportedP(row["p"]).conventional()
    if r.matched:
        return "reading fits"
    if claim.lo < ALPHA < claim.hi:
        return "straddles alpha"
    significant = claim.hi <= ALPHA
    keeps = "below" if significant else "above"
    sides = [side_of(_range(m), float(ALPHA)) for m in r.methods_tried]
    if keeps in sides:
        return "a reading keeps the conclusion"
    assert None in sides, row["apa"]
    return "recomputed p touches alpha"


def _range(method) -> Range:
    """A method's recomputed p range, read back from its evidence text
    ("0.0357 to 0.0358", pieces joined by " or "). The text is rounded
    outwards, so a range read back is never narrower than the true one: a
    reading that keeps the conclusion may be counted as touching alpha,
    never the reverse."""
    pieces = [Range(*(float(x) for x in piece.split(" to "))) for piece in method.recomputed.split(" or ")]
    return Range.union(pieces)


def test_header_records_versions_and_options():
    header = FIXTURE.read_text(encoding="utf-8").splitlines()[0]
    assert header.startswith("# statcheck 1.6.1, R version 4.3.3")
    assert "alpha = 0.05, pEqualAlphaSig = TRUE" in header


def test_our_notes_are_a_subset_of_statchecks_decision_errors():
    ours = [row for row in ROWS if CODE in {n.code for n in result(row).notes}]
    assert len(ours) >= 100
    for row in ours:
        assert row["decision_error_two_sided"] == "TRUE", row["apa"]
        assert row["decision_error_one_sided"] == "TRUE", row["apa"]


def test_every_statcheck_decision_error_without_a_note_is_explained():
    missed = Counter()
    for row in ROWS:
        if _theirs(row) and CODE not in {n.code for n in result(row).notes}:
            missed[_why_not(row)] += 1
    # Nothing else occurs (_why_not asserts); the common categories do.
    assert set(missed) <= {"reading fits", "straddles alpha", "a reading keeps the conclusion", "recomputed p touches alpha"}
    assert missed["reading fits"] > 0 and missed["a reading keeps the conclusion"] > 0
    print(dict(missed))
