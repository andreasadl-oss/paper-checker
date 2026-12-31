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
from test_mapper import record, verified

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


def test_each_variant_is_its_own_entry():
    # occurrences_differ: reader-a's sensitivity "86.0" / "86%" agree
    # (#63), so its three units are one call each; reader-b's sensitivity
    # CI is a group of two variants (upper limit "90.0" / "90.5"); with
    # reader-b's two other calls, seven entries, every one read as percent.
    # Nothing is left unmapped.
    text = to_toml(verified("occurrences_differ"))
    assert text.count("[[check]]") == 7
    assert text.count("percent = true") == 7
    assert text.count("| variant 1/2 of sensitivity_ci_upper |") == 1
    assert text.count("| variant 2/2 of sensitivity_ci_upper |") == 1
    assert "# Not mapped" not in text
    assert text.split("\n\n")[1] == (
        "[[check]]\n"
        'label = "reader-a | n_pos: m1 | n_neg: m1 | n_total: m1 | '
        'sensitivity: t1[1,1], r1 | specificity: t1[1,2]"\n'
        'kind = "two-by-two"\n'
        "percent = true\n"
        "n_pos = 50\n"
        "n_neg = 40\n"
        "n_total = 90\n"
        'sensitivity = "86.0"\n'
        'specificity = "90.0"'
    )


def test_a_variant_that_is_an_input_error_is_listed_as_not_mapped():
    # Sensitivity "86.0" / "0.86", specificity "90.0": variant 2 mixes
    # scales (0.86 and 90.0), so only variant 1 is an entry.
    assert to_toml(record(n_total=["90"], sensitivity=["86.0", "0.86"], specificity=["90.0"])) == (
        'paper = "D"\n'
        "\n"
        "[[check]]\n"
        'label = "c1 | variant 1/2 of sensitivity | n_total: x0 | sensitivity: x1 | specificity: x3"\n'
        'kind = "two-by-two"\n'
        "percent = true\n"
        "n_total = 90\n"
        'sensitivity = "86.0"\n'
        'specificity = "90.0"\n'
        "\n"
        "# Not mapped:\n"
        "# c1, two-by-two, variant 2/2 of sensitivity: input-error (sensitivity, specificity)\n"
    )


def test_unmapped_units_are_comments():
    # Two fields differ ("86.0" / "88%" and "90.0" / "92%" disagree):
    # occurrences-differ, no call.
    assert to_toml(record(n_total=["90"], sensitivity=["86.0", "88%"], specificity=["90.0", "92%"])).endswith(
        "# Not mapped:\n"
        "# c1, two-by-two: occurrences-differ (sensitivity, specificity)\n"
    )


@pytest.mark.parametrize("name", ["single_2x2", "cutoffs", "cutoff_subgroup", "table_and_text", "occurrences_differ",
                                  "table1", "tests", "regression", "frequencies"])
def test_round_trip(name, tmp_path):
    # record -> toml -> the entries `dtacheck run` loads = the mapper's
    # calls, each variant of a group included
    verified_record = verified(name)
    path = tmp_path / "paper.toml"
    path.write_text(to_toml(verified_record), encoding="utf-8")
    paper, loaded = read_paper(str(path), REGISTRY, {})
    assert paper == verified_record.document
    assert loaded == entries(map_record(verified_record).all_calls)


def test_dtacheck_run_accepts_a_summary_export(tmp_path, capsys):
    # table1 (tests/test_summaries.py): s3's SD 6.5 and 6.6 are each above
    # the largest SD of 20 values in [10, 20], and s5's median 6 is below
    # its minimum 8: flags, so exit code 1.
    path = tmp_path / "paper.toml"
    path.write_text(to_toml(verified("table1")), encoding="utf-8")
    assert main(["run", str(path)]) == 1
    out = capsys.readouterr().out
    assert out.count(": INFEASIBLE") == 3
    assert "s5 | minimum: t1[5,1] | median: t1[5,1] | maximum: t1[5,1]: summary-order" in out


def test_a_test_export_writes_groups_and_tables_as_dtacheck_run_takes_them(tmp_path, capsys):
    # tests (tests/test_hypothesis_tests.py): h1's p fits neither its groups nor
    # its t(58), but no test is named, so it is not declared the ordinary p (ADR
    # 0021, 0022): no flag, so exit code 0.
    toml = to_toml(verified("tests"))
    assert 'groups = [{ mean = "1.52", sd = "2.5", n = 20 }, { mean = "1.86", sd = "2.1", n = 21 }, ' \
           '{ mean = "1.33", sd = "0.94", n = 19 }]' in toml
    assert "table = [[9, 57], [117, 325]]" in toml
    path = tmp_path / "paper.toml"
    path.write_text(toml, encoding="utf-8")
    assert 'df1 = "2"\ndf2 = "57"' in toml  # as printed: a Welch df has decimals
    assert main(["run", str(path)]) == 0
    assert "independent-t [EXPERIMENTAL check]: FEASIBLE" in capsys.readouterr().out


def test_a_regression_export_runs_in_dtacheck_run(tmp_path, capsys):
    # regression (tests/test_regression_rows.py): b2's p = .15 fits no
    # reading: one flag, so exit code 1.
    toml = to_toml(verified("regression"))
    assert 'coefficient = "0.52"\nse = "0.21"\nstatistic = "2.48"\ndf = 96\np = ".015"\nsidedness = "two-sided"' in toml
    path = tmp_path / "paper.toml"
    path.write_text(toml, encoding="utf-8")
    assert main(["run", str(path)]) == 1
    assert capsys.readouterr().out.count(": INFEASIBLE") == 1


def test_a_frequency_export_names_the_rule_and_runs_in_dtacheck_run(tmp_path, capsys):
    # grim-percentage (tests/test_frequency_rows.py): Men 105 (70.9) of 150
    # and Diabetes 45 (29.0) flag.
    toml = to_toml(verified("frequencies"))
    assert ('# declared by rule n-percent (n (%): t1[0,1]; cell: t1[5,1]; n: t1[0,1]; n confirmed by: t1[2,1], t1[6,1])\n'
            'percentage = "29.0%"\ncount = 45\nmax_n = 150\ndenominators = [250]\nbinary_data = true\n') in toml
    assert "# f2[2,1], grim-percentage: not-declared (other-denominator)" in toml
    path = tmp_path / "paper.toml"
    path.write_text(toml, encoding="utf-8")
    assert main(["run", str(path)]) == 1
    assert capsys.readouterr().out.count(": INFEASIBLE") == 2


def test_dtacheck_run_accepts_the_export(tmp_path, capsys):
    path = tmp_path / "paper.toml"
    path.write_text(to_toml(verified("single_2x2")), encoding="utf-8")
    # 43/50 = 86.0% and 36/40 = 90.0%: the printed table fits.
    assert main(["run", str(path)]) == 0
    assert ": two-by-two [thesis core]: FEASIBLE" in capsys.readouterr().out
