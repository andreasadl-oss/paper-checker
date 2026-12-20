"""Agreement between the occurrences of a value: the experimental
diagnostic (issue #63).

Per paper: how many fields (a comparison's value field) are printed two or
more times, how many of those agree, disagree or are undecidable (read.py,
`agree`), and each disagreement with its occurrences. A pipeline
diagnostic kept apart from the results: never a tier, flag or note (ADR
0003, 0013). The first assumption on a disagreement is an extraction error.

The paper below is invented (ADR 0010); its counts are worked by hand from
the rounding intervals (percentage scale):

c1
- n_total "90": printed once, not counted.
- tp "43", "43": agree.
- fn "7", "8": counts that differ: disagree.
- sensitivity "86%", "0.86", "86.0%": [85.5, 86.5], [85.5, 86.5] (0.86 is
  the only value without %, at most 1: a proportion), [85.95, 86.05]:
  agree.
- specificity "90", "0.90": both without %, one above 1 and one at most 1:
  undecidable.
- sensitivity_ci_lower "73.3", "73.8": percentages (both above 1),
  [73.25, 73.35] and [73.75, 73.85]: disagree.
- index_test printed twice: a name, not a value; not counted.

c2
- n_pos "1,234", "1234": both read 1234: agree.
- npv "0,95", "95%": 0.95 (comma decimal) is [94.5, 95.5], as is 95%: agree.
- tn "1,23", "123": "1,23" cannot be read as a count: undecidable.

Several: 5 + 3 = 8; agree 4 (tp, sensitivity, n_pos, npv); disagree 2 (fn,
sensitivity_ci_lower); undecidable 2 (specificity, tn).
"""

from dtacheck.pipeline.agreement import diagnose
from dtacheck.schema.provenance import VerifiedRecord


def _occ(text: str, paragraph: str) -> dict:
    return {"text": text, "source": {"kind": "text", "paragraph": paragraph},
            "start": 0, "end": len(text), "found": text}


def _comparison(cid: str, **fields: list[str]) -> dict:
    return {"id": cid, **{f: [_occ(t, f"{cid}-{f}-{i}") for i, t in enumerate(v)] for f, v in fields.items()}}


PAPER = VerifiedRecord.model_validate({"document": "D", "comparisons": [
    _comparison("c1", index_test=["test X", "test X"], n_total=["90"], tp=["43", "43"], fn=["7", "8"],
                sensitivity=["86%", "0.86", "86.0%"], specificity=["90", "0.90"],
                sensitivity_ci_lower=["73.3", "73.8"]),
    _comparison("c2", n_pos=["1,234", "1234"], npv=["0,95", "95%"], tn=["1,23", "123"]),
]})


def test_counts():
    d = diagnose(PAPER)
    assert (d.several, d.agree, d.disagree, d.undecidable) == (8, 4, 2, 2)


def test_each_disagreement_with_its_occurrences():
    assert diagnose(PAPER).to_json()["disagreements"] == [
        {"comparison": "c1", "field": "fn", "occurrences": [
            {"text": "7", "place": "c1-fn-0"}, {"text": "8", "place": "c1-fn-1"}]},
        {"comparison": "c1", "field": "sensitivity_ci_lower", "occurrences": [
            {"text": "73.3", "place": "c1-sensitivity_ci_lower-0"},
            {"text": "73.8", "place": "c1-sensitivity_ci_lower-1"}]},
    ]


def test_marked_experimental():
    doc = diagnose(PAPER).to_json()
    assert doc["experimental"] is True
    assert (doc["several"], doc["agree"], doc["disagree"], doc["undecidable"]) == (8, 4, 2, 2)


def test_a_paper_with_every_value_printed_once_has_nothing_to_compare():
    d = diagnose(VerifiedRecord.model_validate({"document": "D", "comparisons": [
        _comparison("c1", n_total=["90"], sensitivity=["86%"])]}))
    assert (d.several, d.agree, d.disagree, d.undecidable, d.disagreements) == (0, 0, 0, 0, ())


def test_a_test_count_cell_printed_twice_is_compared():
    """A hypothesis test's counts cell printed in a table and in the text:
    "5" and "5" agree, "12" and "13" disagree (counts that differ). The
    cell names `counts[i][j]` are no record attribute; a count has no
    stated scale, so the diagnostic must not look for one."""
    d = diagnose(VerifiedRecord.model_validate({"document": "D", "comparisons": [], "tests": [
        {"id": "h1", "counts": [[[_occ("5", "h1-a"), _occ("5", "h1-b")], [_occ("12", "h1-c"), _occ("13", "h1-d")]]]},
    ]}))
    assert (d.several, d.agree, d.disagree, d.undecidable) == (2, 1, 1, 0)
    assert [(x.field, [o.text for o in x.occurrences]) for x in d.disagreements] == [
        ("counts[0][1]", ["12", "13"])]


def test_two_prints_in_one_paragraph_that_disagree_are_counted():
    """"sensitivity 86% ... (87%)" in one paragraph: one pointer, two
    places (#65). The verified record keeps both, and they disagree."""
    record = VerifiedRecord.model_validate({"document": "D", "comparisons": [
        {"id": "c1", "sensitivity": [_occ("86%", "p1"), _occ("87%", "p1")]}]})
    d = diagnose(record)
    assert (d.several, d.disagree) == (1, 1)
