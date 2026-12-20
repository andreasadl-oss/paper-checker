"""paper.toml export (issue #46): a verified paper record -> the manual-mode
format, so pipeline output and hand labels share one format and any paper
can be re-run with `dtacheck run`. Its entries are the mapper's calls.

The expected TOML is written by hand from tests/fixtures/records/single_2x2.json
(invented, ADR 0010).
"""

from pathlib import Path

import pytest

from dtacheck.cli import main, read_paper
from dtacheck.pipeline.export import entries, to_toml
from dtacheck.pipeline.mapper import map_record
from dtacheck.registry import REGISTRY
from test_mapper import verified

SINGLE_2X2 = '''\
paper = "PMC0000001"

[[check]]
label = "c1 | n_pos: p1, s2.1.p1 | n_neg: s2.1.p1 | n_total: p1 | sensitivity: s2.1.p1 | specificity: s2.1.p1 | tp: t1[1,1], s2.1.p1 | fp: t1[1,2] | fn: t1[2,1] | tn: t1[2,2], s2.1.p1"
kind = "two-by-two"
n_pos = 50
n_neg = 40
n_total = 90
sensitivity = "86.0%"
specificity = "90.0%"
tp = 43
fp = 4
fn = 7
tn = 36
'''


def test_single_2x2_toml():
    assert to_toml(verified("single_2x2")) == SINGLE_2X2


def test_percent_and_unmapped_units():
    # occurrences_differ: reader-b's calls are read as percent; reader-a's
    # units and reader-b's sensitivity CI are listed as comments.
    text = to_toml(verified("occurrences_differ"))
    assert text.count("[[check]]") == 2
    assert text.count("percent = true") == 2
    assert text.endswith(
        "# Not mapped:\n"
        "# reader-a, two-by-two: occurrences-differ (sensitivity)\n"
        "# reader-a, sens-spec-ci sensitivity: occurrences-differ (sensitivity)\n"
        "# reader-a, sens-spec-ci specificity: occurrences-differ (sensitivity)\n"
        "# reader-b, sens-spec-ci sensitivity: occurrences-differ (sensitivity_ci_upper)\n"
    )


@pytest.mark.parametrize("name", ["single_2x2", "cutoffs", "cutoff_subgroup", "table_and_text", "occurrences_differ"])
def test_round_trip(name, tmp_path):
    # record -> toml -> the entries `dtacheck run` loads = the mapper's calls
    record = verified(name)
    path = tmp_path / "paper.toml"
    path.write_text(to_toml(record), encoding="utf-8")
    paper, loaded = read_paper(str(path), REGISTRY, {})
    assert paper == record.document
    assert loaded == entries(map_record(record).calls)


def test_dtacheck_run_accepts_the_export(tmp_path, capsys):
    path = tmp_path / "paper.toml"
    path.write_text(to_toml(verified("single_2x2")), encoding="utf-8")
    # 43/50 = 86.0% and 36/40 = 90.0%: the printed table fits.
    assert main(["run", str(path)]) == 0
    assert ": two-by-two [thesis core]: FEASIBLE" in capsys.readouterr().out
