"""Tests for the `dtacheck` command line, called in-process.

These cover parsing, output and exit codes. They do not retest check logic:
the 2x2 inputs used here are the hand examples from test_contingency.py
(50 diseased / 40 healthy: 87%/91% is impossible, 86%/90% fits).
"""

import json
import re

import pytest

from dtacheck.cli import main


def run(capsys, *argv, **kwargs):
    code = main(list(argv), **kwargs)
    out, err = capsys.readouterr()
    return code, out, err


def test_list_shows_registry(capsys):
    code, out, _ = run(capsys, "list")
    assert code == 0
    assert "two-by-two" in out
    assert "whole-number 2x2 table" in out
    assert "thesis core" in out


FEASIBLE_FLAGS = ["--n-pos", "50", "--n-neg", "40", "--sensitivity", "86%", "--specificity", "90%"]
INFEASIBLE_FLAGS = ["--n-pos", "50", "--n-neg", "40", "--sensitivity", "87%", "--specificity", "91%"]


def test_flags_feasible_exits_zero_with_witness(capsys):
    code, out, _ = run(capsys, "two-by-two", *FEASIBLE_FLAGS)
    assert code == 0
    assert "FEASIBLE" in out
    assert "TP=43 FP=4 FN=7 TN=36" in out
    assert "not evidence of misconduct" not in out


def test_flags_infeasible_exits_one_with_framing(capsys):
    code, out, _ = run(capsys, "two-by-two", *INFEASIBLE_FLAGS)
    assert code == 1
    assert "INFEASIBLE" in out
    # The framing wording closes the output and names innocent explanations.
    tail = out.strip().split("\n\n")[-1]
    assert "a reason to verify, not evidence of misconduct" in tail
    for explanation in ("typo", "wrong denominator", "mislabelled metric"):
        assert explanation in tail


def test_flags_keep_printed_precision_and_percent_option(capsys):
    # "87" with --percent is the same claim as "87%"; the text is echoed as typed.
    code, out, _ = run(
        capsys, "two-by-two", "--percent",
        "--n-pos", "50", "--n-neg", "40", "--sensitivity", "87.0", "--specificity", "91",
    )
    assert code == 1
    assert "sensitivity=87.0" in out


def test_json_output_has_schema_version_and_common_fields(capsys):
    code, out, _ = run(capsys, "two-by-two", "--json", *FEASIBLE_FLAGS)
    assert code == 0
    doc = json.loads(out)
    assert doc["schema_version"] == 2
    [result] = doc["results"]
    assert result["label"] == "command line"
    assert result["check"] == "two-by-two"
    assert result["tier"] == "feasible"
    assert result["experimental"] is False
    assert result["inputs_tested"] == ["sensitivity", "specificity"]
    assert result["inputs"]["sensitivity"] == "86%"  # as typed
    assert result["evidence"]["n_witnesses"] == 1
    assert result["evidence"]["witnesses"] == [{"tp": 43, "fp": 4, "fn": 7, "tn": 36}]
    assert result["notes"] == []  # every result carries its notes, here none
    assert "notes" not in result["evidence"]
    assert "framing" not in doc


def test_json_infeasible_exits_one(capsys):
    code, out, _ = run(capsys, "two-by-two", "--json", *INFEASIBLE_FLAGS)
    assert code == 1
    doc = json.loads(out)
    assert doc["results"][0]["tier"] == "infeasible"
    assert "not evidence of misconduct" in doc["framing"]


PAPER = """\
paper = "Invented example study"

[[check]]
label = "Abstract"
kind = "two-by-two"
n_pos = 50
n_neg = 40
sensitivity = "86%"
specificity = "90%"

[[check]]
label = "Table 2, row 3"
kind = "two-by-two"
percent = true
n_pos = 50
n_neg = 40
sensitivity = "87.0"
specificity = "91"
"""


def write(tmp_path, text):
    path = tmp_path / "paper.toml"
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_run_toml_shows_each_result_with_its_label(capsys, tmp_path):
    code, out, _ = run(capsys, "run", write(tmp_path, PAPER))
    assert code == 1  # the second entry is infeasible
    assert "Invented example study" in out
    assert "Abstract: two-by-two [thesis core]: FEASIBLE" in out
    assert "Table 2, row 3: two-by-two [thesis core]: INFEASIBLE" in out
    assert "sensitivity=87.0" in out  # kept as printed
    assert "not evidence of misconduct" in out


def test_run_toml_json(capsys, tmp_path):
    code, out, _ = run(capsys, "run", "--json", write(tmp_path, PAPER))
    assert code == 1
    doc = json.loads(out)
    assert doc["schema_version"] == 2
    assert doc["paper"] == "Invented example study"
    assert [(r["label"], r["tier"]) for r in doc["results"]] == [
        ("Abstract", "feasible"),
        ("Table 2, row 3", "infeasible"),
    ]
    assert doc["results"][1]["inputs"]["sensitivity"] == "87.0"


def test_run_toml_all_feasible_exits_zero(capsys, tmp_path):
    code, _, _ = run(capsys, "run", write(tmp_path, PAPER.split("[[check]]\nlabel = \"Table")[0]))
    assert code == 0


# --- Experimental label -------------------------------------------------------
# A test-only registry adds a stub experimental check, so the label is tested
# independently of any real check (which may later join the thesis core).
from dtacheck.registry import REGISTRY, CheckSpec, Input  # noqa: E402

STUB = CheckSpec(
    name="stub",
    description="A stub experimental check",
    source="test only",
    thesis_core=False,
    function="stub_check:check_stub",
    inputs=(Input("n", "count", "a count", required=True), Input("value", "reported", "a value")),
)
WITH_STUB = {**REGISTRY, "stub": STUB}


def test_experimental_label_in_list_text_json_and_help(capsys, tmp_path):
    _, out, _ = run(capsys, "list", registry=WITH_STUB)
    assert "stub" in out and "EXPERIMENTAL" in out

    code, out, _ = run(capsys, "stub", "--n", "3", "--value", "1.5", registry=WITH_STUB)
    assert code == 0
    assert "stub [EXPERIMENTAL check]: FEASIBLE" in out

    _, out, _ = run(capsys, "stub", "--json", "--n", "3", registry=WITH_STUB)
    assert json.loads(out)["results"][0]["experimental"] is True

    path = write(tmp_path, '[[check]]\nkind = "stub"\nn = 3\n')
    _, out, _ = run(capsys, "run", path, registry=WITH_STUB)
    assert "EXPERIMENTAL" in out

    code, out, _ = run(capsys, "stub", "--help", registry=WITH_STUB)
    assert code == 0
    assert "EXPERIMENTAL" in out


# --- Printed cells (issue #44) ------------------------------------------------
# Flags --tp etc. and TOML keys tp etc. TP 43 + FN 8 = 51, not n_pos = 50
# (test_contingency.py): a flag, with the sum in the output.
def test_printed_cells_as_flags_and_toml(capsys, tmp_path):
    code, out, _ = run(capsys, "two-by-two", "--n-pos", "50", "--n-neg", "40", "--tp", "43", "--fn", "8")
    assert code == 1
    assert "TP + FN = 43 + 8 = 51, but n_pos = 50" in out
    toml = '[[check]]\nkind = "two-by-two"\ntp = 43\nfp = 4\nfn = 7\ntn = 36\nsensitivity = "86%"\n'
    code, out, _ = run(capsys, "run", write(tmp_path, toml))
    assert code == 0
    assert "TP=43 FP=4 FN=7 TN=36" in out
    code, out, _ = run(capsys, "two-by-two", "--help")
    assert "--tp" in out and "true positives" in " ".join(out.split())


# --- Help ---------------------------------------------------------------------
# argparse reads some help texts as %-formats and not others: "95% CI" in a
# check's description must be escaped in the list of checks only.
@pytest.mark.parametrize("command", [[], ["run"], *([name] for name in REGISTRY)])
def test_help_shows_percent_signs_as_written(capsys, command):
    code, out, _ = run(capsys, *command, "--help")
    assert code == 0
    assert "%%" not in out
    if command in ([], ["sens-spec-ci"]):
        assert "the reported 95% CI for" in " ".join(out.split())


def test_check_help_names_inputs_and_cites_the_book(capsys):
    code, out, _ = run(capsys, "two-by-two", "--help")
    assert code == 0
    flat = " ".join(out.split())
    assert "§4.4.3" in flat
    assert "Needs: n_pos and n_neg, or n_total" in flat
    assert "Optional inputs: n_pos, n_neg, n_total, sensitivity" in flat


def test_required_inputs_named_in_help(capsys):
    _, out, _ = run(capsys, "stub", "--help", registry=WITH_STUB)
    assert "Required inputs: n." in " ".join(out.split())


# --- Bad input: a clear message and exit code 2, never a traceback -------------
@pytest.mark.parametrize(
    "argv, message",
    [
        (["two-by-two", "--sensitivity", "86%"], "n_pos and n_neg, or n_total"),
        (["two-by-two", "--n-pos", "fifty", "--n-neg", "40", "--sensitivity", "86%"], "whole number"),
        (["two-by-two", "--n-pos", "-5", "--n-neg", "40", "--sensitivity", "86%"], "whole number"),
        (["two-by-two", "--n-pos", "50", "--n-neg", "40", "--sensitivity", "eighty"], "'eighty'"),
        (["two-by-two", "--n-pos", "50", "--bogus", "1"], "unrecognized arguments"),
        (["frobnicate"], "invalid choice"),
        ([], "required"),
        (["run", "/no/such/file.toml"], "cannot read"),
    ],
)
def test_bad_flags_exit_two_with_message(capsys, argv, message):
    code, out, err = run(capsys, *argv)
    assert code == 2
    assert message in err
    assert "Traceback" not in out + err


@pytest.mark.parametrize(
    "toml, message",
    [
        ("this is not toml", "not valid TOML"),
        ('paper = "x"\n', "no [[check]] entries"),
        ('[[check]]\nkind = "nope"\n', "kind must be one of"),
        ('[[check]]\nlabel = "T2"\nkind = "two-by-two"\nn_pos = 50\nn_neg = 40\nsensitivity = 0.87\n',
         "must be written as text in quotes"),
        ('[[check]]\nlabel = "T2"\nkind = "two-by-two"\nn_pos = 50\nsens = "87"\n', "no input named sens"),
        ('[[check]]\nlabel = "T2"\nkind = "two-by-two"\nsensitivity = "87%"\n', "T2: "),
        ('[[check]]\nkind = "stub"\n', "stub needs n"),
        ('check = ["a"]\n', "must be a [[check]] table"),
        ('check = [1]\n', "must be a [[check]] table"),
        ('check = "x"\n', "no [[check]] entries"),
    ],
)
def test_bad_toml_exits_two_with_message(capsys, tmp_path, toml, message):
    code, out, err = run(capsys, "run", write(tmp_path, toml), registry=WITH_STUB)
    assert code == 2
    assert message in err
    assert out == ""
    assert "Traceback" not in err


def test_one_bad_entry_runs_nothing(capsys, tmp_path):
    bad = PAPER + '\n[[check]]\nlabel = "Broken"\nkind = "two-by-two"\nsensitivity = "1"\n'
    code, out, err = run(capsys, "run", write(tmp_path, bad))
    assert code == 2
    assert out == ""
    assert "Broken:" in err


# --- List inputs and declarations (simple numerical errors, #3) ----------------
# Hand examples from test_simple_errors.py: 40% + 40% + 25% cannot sum to 100%
# (true sum in [103.5%, 106.5%]); median 42 above Q3 40 is out of order.
def test_percentage_sum_flags_list_and_declaration(capsys):
    code, out, _ = run(
        capsys, "percentage-sum", "--percentages", "40%", "40%", "25%", "--mutually-exclusive",
    )
    assert code == 1
    assert "percentage-sum [EXPERIMENTAL check]: INFEASIBLE" in out
    assert "percentages=[40%, 40%, 25%]" in out
    assert "sum_low: 103.5%" in out and "sum_high: 106.5%" in out
    assert "not evidence of misconduct" in out


def test_percentage_sum_without_declaration_is_not_checkable(capsys):
    code, out, _ = run(capsys, "percentage-sum", "--percent", "--percentages", "40", "40", "25")
    assert code == 0
    assert "NOT_CHECKABLE" in out
    assert "mutually exclusive" in out


def test_percentage_sum_and_order_in_toml(capsys, tmp_path):
    toml = """\
[[check]]
label = "Table 1, ethnicity"
kind = "percentage-sum"
percent = true
mutually_exclusive = true
percentages = ["33.3", "33.3", "33.3"]

[[check]]
label = "Table 1, age"
kind = "summary-order"
minimum = "18"
q1 = "30"
median = "42"
q3 = "40"
maximum = "80"
"""
    code, out, _ = run(capsys, "run", "--json", write(tmp_path, toml))
    assert code == 1
    first, second = json.loads(out)["results"]
    assert first["tier"] == "feasible"
    assert first["inputs"]["percentages"] == ["33.3", "33.3", "33.3"]  # as typed
    assert first["inputs"]["mutually_exclusive"] is True
    assert first["evidence"] == {"sum_low": "99.75%", "sum_high": "100.05%", "target": "100%"}
    assert second["tier"] == "infeasible"
    assert second["experimental"] is True
    assert second["evidence"]["out_of_order"] == ["median 42 > q3 40"]


def test_summary_order_help_cites_the_book(capsys):
    code, out, _ = run(capsys, "summary-order", "--help")
    assert code == 0
    flat = " ".join(out.split())
    assert "§4.1.2" in flat and "EXPERIMENTAL" in flat


# --- Participant flow: named counts and relations ------------------------------
# Inputs are the book's Ballot et al. (1989) flow from test_participant_flow.py;
# check logic is not retested here, only how counts and relations get in.
FLOW_TOML = """\
[[check]]
label = "Figure 1"
kind = "participant-flow"
relations = [
  "eligible = remained + dropped_out",
  "dropped_out = moved + refused + died",
]
counts = { eligible = 939, remained = 672, dropped_out = 267, moved = 129, refused = 117, died = 23 }
"""


def test_participant_flow_from_toml_names_failing_relation(capsys, tmp_path):
    code, out, _ = run(capsys, "run", write(tmp_path, FLOW_TOML))
    assert code == 1
    assert "Figure 1: participant-flow [EXPERIMENTAL check]: INFEASIBLE" in out
    assert "dropped_out = moved + refused + died: parts add up to 269, total is 267, gap +2" in out
    assert "not evidence of misconduct" in out


def test_participant_flow_from_flags_and_json(capsys):
    code, out, _ = run(
        capsys, "participant-flow", "--json",
        "--counts", "eligible=939", "remained=672", "dropped_out=267",
        "--relations", "eligible = remained + dropped_out",
    )
    assert code == 0
    [result] = json.loads(out)["results"]
    assert result["tier"] == "feasible"
    assert result["experimental"] is True
    assert result["inputs"]["counts"] == {"eligible": "939", "remained": "672", "dropped_out": "267"}
    assert result["evidence"]["holding"] == [{"total": "eligible", "parts": ["remained", "dropped_out"]}]


@pytest.mark.parametrize(
    "argv, message",
    [
        (["--counts", "a=1", "--relations", "a = b"], "b, which is not among the counts given"),
        (["--counts", "a=1", "a=2", "--relations", "a = a"], "a is given twice"),
        (["--counts", "a", "--relations", "a = a"], "NAME=N"),
        (["--counts", "a=x", "--relations", "a = a"], "whole number"),
    ],
)
def test_participant_flow_bad_flags_exit_two(capsys, argv, message):
    code, out, err = run(capsys, "participant-flow", *argv)
    assert code == 2
    assert message in err
    assert "Traceback" not in out + err


@pytest.mark.parametrize(
    "toml, message",
    [
        ('[[check]]\nkind = "percentage-sum"\npercentages = "40%"\nmutually_exclusive = true\n',
         "percentages must be a list"),
        ('[[check]]\nkind = "percentage-sum"\npercentages = [40, 60]\nmutually_exclusive = true\n',
         "must be written as text in quotes"),
        ('[[check]]\nkind = "percentage-sum"\npercentages = ["40%", "60%"]\nmutually_exclusive = "yes"\n',
         "mutually_exclusive must be true or false"),
        ('[[check]]\nkind = "percentage-sum"\npercentages = ["40", "60"]\nmutually_exclusive = true\n',
         "above 1"),
    ],
)
def test_bad_list_and_declaration_inputs(capsys, tmp_path, toml, message):
    code, out, err = run(capsys, "run", write(tmp_path, toml))
    assert code == 2
    assert message in err
    assert "Traceback" not in err


# The book's §4.1.2 example (BMI > 30 stated, minimum 23.0 reported) via flags.
def test_summary_order_with_eligibility_limit(capsys):
    code, out, _ = run(
        capsys, "summary-order", "--lower-bound", "30",
        "--minimum", "23.0", "--median", "34.0", "--maximum", "45.0",
    )
    assert code == 1
    assert "summary-order [EXPERIMENTAL check]: INFEASIBLE" in out
    assert "lower_bound 30 > minimum 23.0" in out


@pytest.mark.parametrize(
    "toml, message",
    [
        ('[[check]]\nkind = "participant-flow"\ncounts = 3\nrelations = []\n', "counts must be a table"),
        ('[[check]]\nkind = "participant-flow"\ncounts = { a = 1 }\nrelations = "a = a"\n',
         "relations must be a list"),
        ('[[check]]\nkind = "participant-flow"\ncounts = { a = 1 }\nrelations = [1]\n',
         "relations must be a list"),
    ],
)
def test_participant_flow_bad_toml_exits_two(capsys, tmp_path, toml, message):
    code, _, err = run(capsys, "run", write(tmp_path, toml))
    assert code == 2
    assert message in err


def test_percent_flag_only_for_checks_with_printed_values(capsys):
    _, out, _ = run(capsys, "participant-flow", "--help")
    assert "--percent" not in out
    _, out, _ = run(capsys, "two-by-two", "--help")
    assert "--percent" in out


# --- SD bounded by range ---------------------------------------------------------
# Inputs are the book's §4.1.5 sample (min 10, max 20, n = 20) from
# test_sd_range.py: an SD printed "6.5" is out of reach, "5.130" fits.
def test_sd_range_from_flags_shows_bound_next_to_sd(capsys):
    code, out, _ = run(
        capsys, "sd-range", "--sd", "6.5", "--minimum", "10", "--maximum", "20", "--n", "20",
    )
    assert code == 1
    assert "sd-range [EXPERIMENTAL check]: INFEASIBLE" in out
    assert "reported_sd: 6.5" in out
    assert "max_sd_low: 4.616" in out and "max_sd_high: 5.643" in out
    assert "not evidence of misconduct" in out


def test_sd_range_from_toml_json(capsys, tmp_path):
    toml = (
        '[[check]]\nlabel = "Table 1, age"\nkind = "sd-range"\n'
        'sd = "5.130"\nminimum = "10"\nmaximum = "20"\nn = 20\n'
    )
    code, out, _ = run(capsys, "run", "--json", write(tmp_path, toml))
    assert code == 0
    [result] = json.loads(out)["results"]
    assert result["tier"] == "feasible"
    assert result["experimental"] is True
    assert result["evidence"]["max_sd_high"] == "5.64289"


@pytest.mark.parametrize(
    "argv, message",
    [
        (["--sd", "1", "--minimum", "0", "--maximum", "5"], "--n"),
        (["--sd", "1", "--minimum", "7", "--maximum", "5", "--n", "10"], "summary-order"),
        (["--sd", "1", "--minimum", "0", "--maximum", "5", "--n", "0"], "at least 1"),
    ],
)
def test_sd_range_bad_input_exits_two(capsys, argv, message):
    code, out, err = run(capsys, "sd-range", *argv)
    assert code == 2
    assert message in err
    assert "Traceback" not in out + err


def test_sd_range_help_cites_the_book(capsys):
    code, out, _ = run(capsys, "sd-range", "--help")
    assert code == 0
    flat = " ".join(out.split())
    assert "§4.1.5" in flat and "EXPERIMENTAL" in flat
    assert "Required inputs: sd, minimum, maximum, n" in flat
    assert "Optional inputs: mean" in flat  # the mean came with ticket 29


# test_sd_range.py: with mean "11.0" the book's "5.130" is out of reach.
def test_sd_range_with_mean_flag(capsys):
    code, out, _ = run(
        capsys, "sd-range", "--sd", "5.130", "--mean", "11.0", "--minimum", "10", "--maximum", "20", "--n", "20",
    )
    assert code == 1
    assert "max_sd_high: 3.80409" in out


# --- SD or SE ----------------------------------------------------------------------
# Inputs are the book's §4.1.4 example from test_sd_or_se.py: PASI 14.0 ± 6.6
# (SE), n = 42, scale 0 to 72 (stated): impossible as an SE, fits as an SD.
SD_OR_SE_FLAGS = [
    "--mean", "14.0", "--spread", "6.6", "--labelled", "se", "--n", "42",
    "--lower-bound", "0", "--upper-bound", "72", "--bounds", "stated",
]


def test_sd_or_se_from_flags(capsys):
    code, out, _ = run(capsys, "sd-or-se", *SD_OR_SE_FLAGS)
    assert code == 1
    assert "sd-or-se [EXPERIMENTAL check]: INFEASIBLE" in out
    assert "largest_sd: 28.541" in out
    assert "bounds: stated" in out and "limits: 0 to 72" in out
    assert "other_label_fits: yes" in out
    assert "mislabel" in out and "not evidence of misconduct" in out


def test_sd_or_se_from_toml_json(capsys, tmp_path):
    toml = (
        '[[check]]\nlabel = "Table 1, age"\nkind = "sd-or-se"\n'
        'mean = "41.6"\nspread = "13.0"\nlabelled = "se"\nn = 43\n'
        'lower_bound = "0"\nupper_bound = "120"\nbounds = "declared"\n'
        '[[check]]\nlabel = "Table 1, PASI"\nkind = "sd-or-se"\n'
        'mean = "13.4"\nspread = "3.6"\nlabelled = "se"\nn = 43\n'
    )
    code, out, _ = run(capsys, "run", "--json", write(tmp_path, toml))
    assert code == 1
    age, pasi = json.loads(out)["results"]
    assert age["tier"] == "infeasible"
    assert age["evidence"]["bounds"] == "declared"
    assert pasi["tier"] == "not_checkable"


@pytest.mark.parametrize(
    "argv, message",
    [
        (SD_OR_SE_FLAGS[:-2], "where the bounds come from"),
        (["--mean", "14.0", "--spread", "6.6", "--n", "42"], "--labelled"),
        ([*SD_OR_SE_FLAGS[:-1], "guessed"], "invalid choice"),
    ],
)
def test_sd_or_se_bad_input_exits_two(capsys, argv, message):
    code, out, err = run(capsys, "sd-or-se", *argv)
    assert code == 2
    assert message in err
    assert "Traceback" not in out + err


def test_sd_or_se_help(capsys):
    code, out, _ = run(capsys, "sd-or-se", "--help")
    assert code == 0
    flat = " ".join(out.split())
    assert "§4.1.4" in flat and "EXPERIMENTAL" in flat
    assert "Required inputs: mean, spread, labelled, n" in flat
    assert "observed" in flat and "declared" in flat


# --- F to p ------------------------------------------------------------------------
# Inputs are the book's §4.2.4 example from test_f_to_p.py: F(1,23) = 6.193
# gives p from 0.02049 to 0.02051, so "p = .021" fits and "p = .012" does not.
def test_f_to_p_from_flags_shows_recomputed_next_to_reported(capsys):
    code, out, _ = run(
        capsys, "f-to-p", "--f", "6.193", "--df1", "1", "--df2", "23", "--p", "= .012", "--ordinary-p",
    )
    assert code == 1
    assert "f-to-p [EXPERIMENTAL check]: INFEASIBLE" in out
    assert "reported: = .012" in out
    assert "reported_interval: 0.0115 to 0.0125" in out
    assert "recomputed: 0.02049 to 0.02051" in out
    assert "F upper tail: 0.02049 to 0.02051 (fits: no)" in out
    assert "not evidence of misconduct" in out


def test_f_to_p_from_toml_json(capsys, tmp_path):
    toml = (
        '[[check]]\nlabel = "Gino and Moore (2007)"\nkind = "f-to-p"\n'
        'f = "6.193"\ndf1 = 1\ndf2 = 23\np = "< .05"\nordinary_p = true\n'
    )
    code, out, _ = run(capsys, "run", "--json", write(tmp_path, toml))
    assert code == 0
    [result] = json.loads(out)["results"]
    assert result["tier"] == "feasible"
    assert result["experimental"] is True
    assert result["evidence"]["matched"] == ["F upper tail"]
    assert result["evidence"]["methods_tried"] == [
        {"method": "F upper tail", "recomputed": "0.02049 to 0.02051", "fit": "rounded"}
    ]


@pytest.mark.parametrize(
    "argv, message",
    [
        (["--f", "6.193", "--df1", "1", "--p", "= .02"], "--df2"),
        (["--f", "6.193", "--df1", "1", "--df2", "23", "--p", "= 1.2"], "p-value"),
        (["--f", "6.193", "--df1", "0", "--df2", "23"], "at least 1"),
    ],
)
def test_f_to_p_bad_input_exits_two(capsys, argv, message):
    code, out, err = run(capsys, "f-to-p", *argv)
    assert code == 2
    assert message in err
    assert "Traceback" not in out + err


def test_f_to_p_p_must_be_text_in_toml(capsys, tmp_path):
    toml = '[[check]]\nkind = "f-to-p"\nf = "6.193"\ndf1 = 1\ndf2 = 23\np = 0.021\n'
    code, _, err = run(capsys, "run", write(tmp_path, toml))
    assert code == 2
    assert "p must be written as text" in err


def test_f_to_p_help_cites_the_book_and_reads_p_forms(capsys):
    code, out, _ = run(capsys, "f-to-p", "--help")
    assert code == 0
    flat = " ".join(out.split())
    assert "§4.2.4" in flat and "EXPERIMENTAL" in flat
    assert "Required inputs: f, df1, df2" in flat
    assert "n.s." in flat and "< .001" in flat
    assert "--percent" not in flat  # an F statistic is never a percentage


# --- Independent-samples t ------------------------------------------------------------
# Inputs are the book's §4.2.1 example from test_independent_t.py (Afsharpour
# et al. 2019): no variant reproduces p = 0.311 (one-sided .3134, two-sided
# .6269). The split example (10.00 ± 2.00, n 10 vs 12.00 ± 6.00, n 40)
# fits t = -1.75, p = .086 only as Welch two-sided.
BOOK_T = ["--mean1", "2060.10", "--sd1", "411.40", "--n1", "30",
          "--mean2", "2115.03", "--sd2", "457.96", "--n2", "30"]


def test_independent_t_from_flags_shows_variants(capsys):
    code, out, _ = run(capsys, "independent-t", *BOOK_T, "--p", "0.311", "--test", "student", "--ordinary-p")
    assert code == 1
    assert "independent-t [EXPERIMENTAL check]: INFEASIBLE" in out
    assert "reported: p: 0.311" in out
    assert "recomputed: p: 0.3134 to 0.6270" in out
    assert "Student one-sided: 0.3134 to 0.3135 (fits: no)" in out
    assert "not evidence of misconduct" in out


def test_independent_t_negative_t_flag(capsys):
    code, out, _ = run(
        capsys, "independent-t", "--mean1", "10.00", "--sd1", "2.00", "--n1", "10",
        "--mean2", "12.00", "--sd2", "6.00", "--n2", "40", "--t", "-1.75", "--df", "43.8", "--p", ".086", "--ordinary-p",
    )
    assert code == 0
    assert "FEASIBLE" in out and "Reproduced by: t: Welch, p: Welch two-sided." in out


def test_independent_t_from_toml_json(capsys, tmp_path):
    toml = (
        '[[check]]\nlabel = "Table 2, energy"\nkind = "independent-t"\n'
        'mean1 = "2060.10"\nsd1 = "411.40"\nn1 = 30\n'
        'mean2 = "2115.03"\nsd2 = "457.96"\nn2 = 30\nt = "0.4887"\ndf = "58"\np = "= .6269"\nordinary_p = true\n'
    )
    code, out, _ = run(capsys, "run", "--json", write(tmp_path, toml))
    assert code == 0
    [result] = json.loads(out)["results"]
    assert result["tier"] == "feasible"
    assert result["evidence"]["matched"] == [
        "t: Student", "t: Welch", "p: Student two-sided", "p: Welch two-sided"]
    assert [m["method"] for m in result["evidence"]["methods_tried"]] == [
        "t: Student", "t: Welch",
        "p: Student two-sided", "p: Student one-sided", "p: Welch two-sided", "p: Welch one-sided"
    ]


def test_independent_t_help(capsys):
    code, out, _ = run(capsys, "independent-t", "--help")
    assert code == 0
    flat = " ".join(out.split())
    assert "§4.2.1" in flat and "EXPERIMENTAL" in flat
    assert "Required inputs: mean1, sd1, n1, mean2, sd2, n2" in flat
    assert "Optional inputs: t, p, sidedness, df, test, ordinary_p" in flat
    assert "mean1 - mean2" in flat
    assert "--percent" not in flat


def test_independent_t_bad_n_exits_two(capsys):
    argv = [a if a != "30" else "1" for a in BOOK_T]
    code, out, err = run(capsys, "independent-t", *argv, "--p", ".3")
    assert code == 2
    assert "at least 2" in err


# --- Paired t ---------------------------------------------------------------------------
# Inputs are the book's §4.2.2 example from test_paired_t.py (Afsharpour et
# al. 2019, propolis group, Time 1 vs Time 2, n = 30): p = 0.604 needs a
# correlation of 1.002 to 1.004 read two-sided, and cannot be one-sided in
# the data's direction. Only a test stated one-sided the other way fits (r .53).
BOOK_PAIRED = ["--mean1", "2060.10", "--sd1", "411.40", "--mean2", "2089.85", "--sd2", "724.97", "--n", "30"]


def test_paired_t_from_flags_shows_implied_correlation(capsys):
    code, out, _ = run(capsys, "paired-t", *BOOK_PAIRED, "--p", "0.604", "--test", "paired-t", "--ordinary-p")
    assert code == 1
    assert "paired-t [EXPERIMENTAL check]: INFEASIBLE" in out
    assert "reported: p: 0.604" in out
    assert "two-sided: r 1.002 to 1.004" in out
    assert "one-sided: r none" in out
    assert "outside [-1, 1]" in out
    assert "not evidence of misconduct" in out


def test_paired_t_stated_opposite_direction(capsys):
    code, out, _ = run(capsys, "paired-t", *BOOK_PAIRED, "--p", "0.604", "--sidedness", "greater",
                       "--test", "paired-t", "--ordinary-p")
    assert code == 0
    assert "paired-t [EXPERIMENTAL check]: FEASIBLE" in out
    assert "one-sided (greater): r 0.5298 to 0.5431" in out
    assert "note:" not in out


def test_paired_t_from_toml_json(capsys, tmp_path):
    toml = (
        '[[check]]\nlabel = "Book worked example"\nkind = "paired-t"\n'
        'mean1 = "14.5"\nsd1 = "3.03"\nmean2 = "13.3"\nsd2 = "5.46"\nn = 10\nt = "-0.92"\ndf = "9"\np = "= .382"\nordinary_p = true\n'
    )
    code, out, _ = run(capsys, "run", "--json", write(tmp_path, toml))
    assert code == 0
    [result] = json.loads(out)["results"]
    assert result["tier"] == "feasible"
    assert result["evidence"]["matched"] == ["t: paired t", "p: two-sided"]
    assert result["evidence"]["implied_correlation"][0] == {"variant": "two-sided", "r": "0.5713 to 0.7479"}


def test_paired_t_help(capsys):
    code, out, _ = run(capsys, "paired-t", "--help")
    assert code == 0
    flat = " ".join(out.split())
    assert "§4.2.2" in flat and "EXPERIMENTAL" in flat
    assert "Required inputs: mean1, sd1, mean2, sd2, n" in flat
    assert "Optional inputs: t, p, sidedness, df, test, ordinary_p" in flat
    assert "mean1 - mean2" in flat
    assert "--percent" not in flat


# --- One-way ANOVA -------------------------------------------------------------------
# Inputs are the book's §4.2.3 example from test_one_way_anova.py: means
# 1.52, 1.86, 1.33, SDs 2.5, 2.1, 0.94, n 20, 21, 19; F = 0.3716, p = .6913.
# p alone ranges .5572 to .7115 (Welch's ANOVA to the classic one), so
# p = .021 is infeasible.
BOOK_ANOVA = ["--group", "1.52", "2.5", "20", "--group", "1.86", "2.1", "21",
              "--group", "1.33", "0.94", "19"]


def test_one_way_anova_from_flags(capsys):
    code, out, _ = run(capsys, "one-way-anova", *BOOK_ANOVA, "--p", "= .021", "--test", "anova", "--ordinary-p")
    assert code == 1
    assert "one-way-anova [EXPERIMENTAL check]: INFEASIBLE" in out
    assert "entered: groups=[mean=1.52 sd=2.5 n=20, mean=1.86 sd=2.1 n=21, mean=1.33 sd=0.94 n=19]" in out
    assert "recomputed: p: 0.5572 to 0.7115" in out
    assert "not evidence of misconduct" in out


def test_one_way_anova_from_toml_json(capsys, tmp_path):
    toml = (
        '[[check]]\nlabel = "§4.2.3 calculator"\nkind = "one-way-anova"\n'
        'groups = [\n'
        '  { mean = "1.52", sd = "2.5", n = 20 },\n'
        '  { mean = "1.86", sd = "2.1", n = 21 },\n'
        '  { mean = "1.33", sd = "0.94", n = 19 },\n'
        ']\nf = "0.3716"\ndf1 = "2"\ndf2 = "57"\np = "0.6913"\nordinary_p = true\n'
    )
    code, out, _ = run(capsys, "run", "--json", write(tmp_path, toml))
    assert code == 0
    [result] = json.loads(out)["results"]
    assert result["tier"] == "feasible"
    assert result["inputs"]["groups"][0] == {"mean": "1.52", "sd": "2.5", "n": 20}
    assert result["evidence"]["matched"][0] == "F: classic (pooled variance)"


@pytest.mark.parametrize("toml_groups, message", [
    ('"1.52"', "groups must be a list"),
    ('[{ mean = "1.52", sd = "2.5" }]', "mean, sd and n"),
    ('[{ mean = "1.52", sd = "2.5", n = 20, extra = 1 }]', "mean, sd and n"),
    ('[{ mean = 1.52, sd = "2.5", n = 20 }]', "as text in quotes"),
    ('[{ mean = "1.52", sd = "2.5", n = 1 }, { mean = "1.86", sd = "2.1", n = 21 }]', "at least 2"),
])
def test_one_way_anova_bad_groups_in_toml(capsys, tmp_path, toml_groups, message):
    toml = f'[[check]]\nkind = "one-way-anova"\ngroups = {toml_groups}\np = ".5"\n'
    code, _, err = run(capsys, "run", write(tmp_path, toml))
    assert code == 2
    assert message in err


def test_one_way_anova_bad_n_flag_exits_two(capsys):
    code, _, err = run(capsys, "one-way-anova", "--group", "1.52", "2.5", "x", "--group", "1.86", "2.1", "21")
    assert code == 2
    assert "whole number" in err


def test_one_way_anova_help(capsys):
    code, out, _ = run(capsys, "one-way-anova", "--help")
    assert code == 0
    flat = " ".join(out.split())
    assert "§4.2.3" in flat and "EXPERIMENTAL" in flat
    assert "--group MEAN SD N" in flat
    assert "Required inputs: groups" in flat
    assert "Optional inputs: f, p, df1, df2, test, ordinary_p" in flat
    assert "--percent" not in flat


# --- Chi-squared ------------------------------------------------------------------------
# Inputs are the book's §4.2.5 example from test_chi_squared.py: rows
# [9, 57] and [117, 325]. Pearson p .02432, Yates .0358, Fisher .02247
# (one-sided .01445); p = .05 is infeasible, p = 0.0225 is Fisher's.
BOOK_CHI2 = ["--row", "9", "57", "--row", "117", "325"]


def test_chi_squared_from_flags(capsys):
    code, out, _ = run(capsys, "chi-squared", *BOOK_CHI2, "--p", "= .05", "--test", "chi-squared")
    assert code == 1
    assert "chi-squared [EXPERIMENTAL check]: INFEASIBLE" in out
    assert "entered: table=[[9, 57], [117, 325]], p== .05, test=chi-squared" in out
    assert "Yates (continuity-corrected): 0.03579 to 0.03580 (fits: no)" in out
    assert "not evidence of misconduct" in out


def test_chi_squared_from_toml_json(capsys, tmp_path):
    toml = (
        '[[check]]\nlabel = "§4.2.5 water source"\nkind = "chi-squared"\n'
        'table = [[9, 57], [117, 325]]\np = "0.0225"\ntest = "chi-squared"\n'
    )
    code, out, _ = run(capsys, "run", "--json", write(tmp_path, toml))
    assert code == 0
    [result] = json.loads(out)["results"]
    assert result["tier"] == "feasible"
    assert result["inputs"]["table"] == [[9, 57], [117, 325]]
    assert result["evidence"]["matched"] == ["Fisher's exact, two-sided"]


@pytest.mark.parametrize("toml_table, message", [
    ('"9 57 117 325"', "table must be a list of rows"),
    ('[9, 57, 117, 325]', "row 1 of the table must be a list"),
    ('[[9, 57], [117, 32.5]]', "whole number"),
    ('[[9, 57], [117]]', "same number"),
])
def test_chi_squared_bad_table_in_toml(capsys, tmp_path, toml_table, message):
    toml = f'[[check]]\nkind = "chi-squared"\ntable = {toml_table}\np = ".5"\n'
    code, _, err = run(capsys, "run", write(tmp_path, toml))
    assert code == 2
    assert message in err


def test_chi_squared_bad_count_flag_exits_two(capsys):
    code, _, err = run(capsys, "chi-squared", "--row", "9", "x", "--row", "117", "325", "--p", ".02")
    assert code == 2
    assert "whole number" in err


def test_chi_squared_help(capsys):
    code, out, _ = run(capsys, "chi-squared", "--help")
    assert code == 0
    flat = " ".join(out.split())
    assert "§4.2.5" in flat and "EXPERIMENTAL" in flat
    assert "--row N [N ...]" in flat
    assert "Required inputs: table" in flat
    assert "Optional inputs: chi2, p, sidedness, test" in flat
    assert "--sidedness {two-sided,one-sided}" in flat
    assert "--test {chi-squared,fisher,other}" in flat
    assert "--percent" not in flat


# --- Regression statistics ------------------------------------------------------------
# Inputs are the hand examples from test_regression.py: B = 0.52, SE = 0.21,
# t = 2.48, df = 96, p = .015 fits (B / SE: 2.395 to 2.561); t = 3.48 fits
# no reading. OR = 2.10, SE = 0.31, z = 2.39, p = .017 fits as an odds ratio
# only (z, and t with df not given).
def test_regression_from_flags(capsys):
    code, out, _ = run(
        capsys, "regression", "--coefficient", "0.52", "--se", "0.21",
        "--statistic", "-3.48", "--p", "= .015", "--df", "96",
        "--statistic-name", "t", "--ordinary-p",
    )
    assert code == 1
    assert "regression [EXPERIMENTAL check]: INFEASIBLE" in out
    assert "coefficient = B, t(96) two-sided: statistic: 2.395 to 2.561" in out
    assert "not evidence of misconduct" in out


def test_regression_from_toml_json(capsys, tmp_path):
    toml = (
        '[[check]]\nlabel = "Table 3, age"\nkind = "regression"\n'
        'coefficient = "2.10"\nse = "0.31"\nstatistic = "2.39"\np = "= .017"\n'
        'statistic_name = "z"\nordinary_p = true\n'
    )
    code, out, _ = run(capsys, "run", "--json", write(tmp_path, toml))
    assert code == 0
    [result] = json.loads(out)["results"]
    assert result["tier"] == "feasible"
    assert result["evidence"]["matched"][0] == "coefficient = OR (SE of ln OR), z two-sided"


def test_regression_undeclared_is_noted_not_flagged(capsys):
    code, out, _ = run(capsys, "regression", "--coefficient", "0.52", "--se", "0.21", "--statistic", "3.48", "--p", "= .015")
    assert code == 0
    assert "NOT_CHECKABLE" in out and "[fits-no-computed-test]" in out and "[fits-ordinary-p]" in out


def test_regression_help(capsys):
    code, out, _ = run(capsys, "regression", "--help")
    assert code == 0
    flat = " ".join(out.split())
    assert "§4.2.6" in flat and "EXPERIMENTAL" in flat
    assert "Optional inputs: coefficient, se, statistic, p, df, sidedness, statistic_name, ordinary_p" in flat
    assert "greater: B > 0, or OR > 1" in flat
    assert "--percent" not in flat


# --- Odds-ratio CI symmetry -----------------------------------------------------------
# From test_odds_ratio_ci.py: OR 2.10 (1.14 to 3.86) is a Wald CI (geometric
# midpoint 2.0918 to 2.1037); OR 2.10 (1.50 to 3.86) fits neither reading.
def test_odds_ratio_ci_from_flags(capsys):
    code, out, _ = run(
        capsys, "odds-ratio-ci", "--estimate", "2.10", "--lower", "1.50", "--upper", "3.86", "--wald",
    )
    assert code == 1
    assert "odds-ratio-ci [EXPERIMENTAL check]: INFEASIBLE" in out
    assert "Wald" in out


def test_odds_ratio_ci_from_toml_json(capsys, tmp_path):
    toml = (
        '[[check]]\nlabel = "Table 3, age"\nkind = "odds-ratio-ci"\n'
        'estimate = "2.10"\nlower = "1.14"\nupper = "3.86"\nwald = true\n'
    )
    code, out, _ = run(capsys, "run", "--json", write(tmp_path, toml))
    assert code == 0
    [result] = json.loads(out)["results"]
    assert result["tier"] == "feasible"
    assert result["evidence"]["matched"] == ["odds ratio: sqrt(lower × upper)"]


def test_odds_ratio_ci_help(capsys):
    code, out, _ = run(capsys, "odds-ratio-ci", "--help")
    assert code == 0
    flat = " ".join(out.split())
    assert "§4.2.6" in flat and "EXPERIMENTAL" in flat
    assert "--estimate TEXT" in flat
    assert "--wald" in flat and "profile likelihood" in flat


# --- Z or Q against p ----------------------------------------------------------------
# Inputs are the hand examples from test_z_or_q.py: Z = 2.10 gives two-sided
# p .03529 to .03618, one-sided .01764 to .01809 (in the data's direction);
# p = .010 is infeasible.
# Q(2) = 6.00 gives p .04966 to .04992 (exp(-Q/2)); p = .050 fits.
def test_z_or_q_from_flags(capsys):
    code, out, _ = run(capsys, "z-or-q", "--z", "-2.10", "--p", "= .010", "--ordinary-p")
    assert code == 1
    assert "z-or-q [EXPERIMENTAL check]: INFEASIBLE" in out
    assert "Z two-sided: 0.03529 to 0.03618 (fits: no)" in out
    assert "Z one-sided: 0.01764 to 0.01809 (fits: no)" in out
    assert "not evidence of misconduct" in out
    assert "note:" not in out


# Not declared the ordinary p, it is no flag: one note says what p fits (ADR 0021).
def test_a_p_not_declared_ordinary_is_no_flag(capsys):
    code, out, _ = run(capsys, "z-or-q", "--z", "-2.10", "--p", "= .010")
    assert code == 0
    assert "NOT_CHECKABLE" in out and "[fits-no-computed-test]" in out


# --- Sidedness and notes (ticket 23) --------------------------------------------------
# Z = 2.10 with p = .018 fits only one-sided: with nothing entered, the
# result is FEASIBLE with a note; declared two-sided, it is INFEASIBLE.
def test_one_sided_note_in_text(capsys):
    code, out, _ = run(capsys, "z-or-q", "--z", "2.10", "--p", "= .018", "--ordinary-p")
    assert code == 0
    assert "z-or-q [EXPERIMENTAL check]: FEASIBLE" in out
    assert (
        "  note: fits only as a one-sided test, and no sidedness was entered: "
        "check the paper's methods [one-sided-not-stated]"
    ) in out


def test_sidedness_flag(capsys):
    code, out, _ = run(capsys, "z-or-q", "--z", "2.10", "--p", "= .018", "--ordinary-p", "--sidedness", "two-sided")
    assert code == 1
    assert "INFEASIBLE" in out
    assert "sidedness=two-sided" in out
    assert "note:" not in out
    code, out, _ = run(capsys, "z-or-q", "--z", "2.10", "--p", "= .018", "--ordinary-p", "--sidedness", "greater")
    assert code == 0 and "FEASIBLE" in out and "note:" not in out


def test_sidedness_and_notes_in_toml_json(capsys, tmp_path):
    toml = (
        '[[check]]\nlabel = "AUC comparison"\nkind = "z-or-q"\nz = "2.10"\np = "= .018"\nordinary_p = true\n'
        '[[check]]\nlabel = "Stated one-sided"\nkind = "z-or-q"\nz = "2.10"\np = "= .018"\nordinary_p = true\n'
        'sidedness = "one-sided"\n'
    )
    code, out, _ = run(capsys, "run", "--json", write(tmp_path, toml))
    assert code == 0
    unstated, stated = json.loads(out)["results"]
    assert unstated["notes"] == [{
        "code": "one-sided-not-stated",
        "text": "fits only as a one-sided test, and no sidedness was entered: check the paper's methods",
    }]
    assert stated["notes"] == []
    assert stated["inputs"]["sidedness"] == "one-sided"


@pytest.mark.parametrize("toml_value, message", [
    ('"both"', "sidedness must be one of two-sided, one-sided, greater, less"),
    ("1", "sidedness must be one of"),
])
def test_bad_sidedness_in_toml_exits_two(capsys, tmp_path, toml_value, message):
    toml = f'[[check]]\nkind = "z-or-q"\nz = "2.10"\np = "= .018"\nordinary_p = true\nsidedness = {toml_value}\n'
    code, _, err = run(capsys, "run", write(tmp_path, toml))
    assert code == 2
    assert message in err


def test_bad_sidedness_flag_exits_two(capsys):
    code, _, err = run(capsys, "z-or-q", "--z", "2.10", "--p", ".018", "--ordinary-p", "--sidedness", "both")
    assert code == 2
    assert "invalid choice" in err


def test_sidedness_with_q_exits_two(capsys):
    code, _, err = run(capsys, "z-or-q", "--q", "6.00", "--df", "2", "--p", ".05", "--sidedness", "greater")
    assert code == 2
    assert "does not apply" in err


def test_sidedness_help_names_values_and_direction(capsys):
    code, out, _ = run(capsys, "z-or-q", "--help")
    assert code == 0
    flat = " ".join(out.split())
    assert "--sidedness {two-sided,one-sided,greater,less}" in flat
    assert "the sign of Z as printed" in flat
    assert "a correct paper is flagged, with the note fits-opposite-" in flat  # argparse breaks at the hyphen


# Checks whose p is an upper tail (F) or that read no p have no sidedness input.
@pytest.mark.parametrize("check", [
    "f-to-p", "one-way-anova", "odds-ratio-ci", "two-by-two", "sd-range",
    "percentage-sum", "summary-order", "participant-flow",
])
def test_no_sidedness_where_it_does_not_apply(capsys, check):
    code, out, _ = run(capsys, check, "--help")
    assert code == 0
    assert "--sidedness" not in out


def test_z_or_q_from_toml_json(capsys, tmp_path):
    toml = '[[check]]\nlabel = "Heterogeneity"\nkind = "z-or-q"\nq = "6.00"\ndf = 2\np = "= .050"\nordinary_p = true\n'
    code, out, _ = run(capsys, "run", "--json", write(tmp_path, toml))
    assert code == 0
    [result] = json.loads(out)["results"]
    assert result["tier"] == "feasible"
    assert result["evidence"]["matched"] == ["Q upper tail"]
    assert result["evidence"]["recomputed"] == "0.04966 to 0.04992"


# --- t, χ² or r against p (statistic-to-p) ------------------------------------------
# Inputs are the hand examples from test_statistic_to_p.py: r(48) = .31 gives
# two-sided p .02587 to .03127, so p = .05 is infeasible; χ²(2) = 7.81 gives
# p .02009 to .02020, so p = .020 fits.
def test_statistic_to_p_from_flags_toml_and_help(capsys, tmp_path):
    code, out, _ = run(capsys, "statistic-to-p", "--r", ".31", "--df", "48", "--p", "= .05", "--ordinary-p")
    assert code == 1
    assert "statistic-to-p [EXPERIMENTAL check]: INFEASIBLE" in out
    assert "r two-sided: 0.02587 to 0.03127 (fits: no)" in out

    toml = '[[check]]\nlabel = "Table 3"\nkind = "statistic-to-p"\nchi2 = "7.81"\ndf = 2\np = "= .020"\nordinary_p = true\n'
    code, out, _ = run(capsys, "run", "--json", write(tmp_path, toml))
    assert code == 0
    [result] = json.loads(out)["results"]
    assert result["tier"] == "feasible"
    assert result["evidence"]["matched"] == ["χ² upper tail"]

    code, out, _ = run(capsys, "statistic-to-p", "--help")
    assert code == 0
    flat = " ".join(out.split())
    assert "§4.3" in flat and "EXPERIMENTAL" in flat
    assert "Optional inputs: t, chi2, r, df, p, sidedness, ordinary_p" in flat
    assert "one of t, chi2 or r, with df" in flat
    assert "--percent" not in flat


def test_z_or_q_both_statistics_exits_two(capsys):
    code, _, err = run(capsys, "z-or-q", "--z", "2.10", "--q", "6.00", "--df", "2", "--p", ".05")
    assert code == 2
    assert "either a Z or a Q" in err


def test_z_or_q_help(capsys):
    code, out, _ = run(capsys, "z-or-q", "--help")
    assert code == 0
    flat = " ".join(out.split())
    assert "§4.2.7" in flat and "EXPERIMENTAL" in flat
    assert "Optional inputs: z, q, df, p, sidedness, ordinary_p" in flat
    assert "either z, or q with df" in flat
    assert "--percent" not in flat


# --- GRIM ------------------------------------------------------------------------------
# Inputs are the book's §4.4.1 example from test_grim.py: 3.51 with n = 30
# is impossible (105/30 = 3.5, 106/30 = 3.5333); with a two-item scale
# averaged per participant, 2.45 with n = 10 is possible (49/20).
def test_grim_from_flags_shows_nearest_means(capsys):
    code, out, _ = run(capsys, "grim", "--mean", "3.51", "--n", "30", "--integer-data")
    assert code == 1
    assert "grim [EXPERIMENTAL check]: INFEASIBLE" in out
    assert "nearest_below: 105/30 = 3.5" in out
    assert "nearest_above: 106/30 ≈ 3.5333" in out
    assert "not evidence of misconduct" in out


def test_grim_without_declaration_is_not_checkable(capsys):
    code, out, _ = run(capsys, "grim", "--mean", "3.51", "--n", "30")
    assert code == 0
    assert "grim [EXPERIMENTAL check]: NOT_CHECKABLE" in out
    assert "never for age, BMI or lab values" in out


def test_grim_from_toml_json(capsys, tmp_path):
    toml = (
        '[[check]]\nlabel = "Table 2, mood"\nkind = "grim"\n'
        'mean = "2.45"\nn = 10\nitems = 2\ninteger_data = true\n'
    )
    code, out, _ = run(capsys, "run", "--json", write(tmp_path, toml))
    assert code == 0
    [result] = json.loads(out)["results"]
    assert result["tier"] == "feasible"
    assert result["experimental"] is True
    assert result["evidence"]["granularity"] == "1/20"


@pytest.mark.parametrize(
    "argv, message",
    [
        (["--mean", "3.51", "--integer-data"], "--n"),
        (["--mean", "3.51", "--n", "30", "--items", "0", "--integer-data"], "at least 1"),
        (["--mean", "3.51", "--n", "3.5"], "whole number"),
    ],
)
def test_grim_bad_input_exits_two(capsys, argv, message):
    code, out, err = run(capsys, "grim", *argv)
    assert code == 2
    assert message in err
    assert "Traceback" not in out + err


def test_grim_help(capsys):
    code, out, _ = run(capsys, "grim", "--help")
    assert code == 0
    flat = " ".join(out.split())
    assert "§4.4.1" in flat and "EXPERIMENTAL" in flat
    assert "Required inputs: mean, n" in flat
    assert "Optional inputs: items, integer_data" in flat
    assert "--integer-data" in flat
    assert "--percent" not in flat


# --- GRIMMER -----------------------------------------------------------------------------
# Inputs from test_grimmer.py: the book's §4.6 mean .90 with n = 30 fits an SD
# of 1.88 (sum of squares 127) but not 1.48 (the only whole sums of squares,
# 88 over n - 1 and 90 over n, are even and the sum, 27, odd). 1.87 fits only over n.
def test_grimmer_from_flags_shows_nearest_sds(capsys):
    code, out, _ = run(capsys, "grimmer", "--mean", ".90", "--sd", "1.48", "--n", "30", "--integer-data")
    assert code == 1
    assert "grimmer [EXPERIMENTAL check]: INFEASIBLE" in out
    assert "nearest_sd_below: sum 27, sum of squares 87: SD (n - 1) ≈ 1.4704" in out
    assert "nearest_sd_above: sum 27, sum of squares 91: SD (n) ≈ 1.4911" in out
    assert "not evidence of misconduct" in out


def test_grimmer_shows_the_note_on_a_population_sd(capsys):
    code, out, _ = run(capsys, "grimmer", "--mean", ".90", "--sd", "1.87", "--n", "30", "--integer-data")
    assert code == 0
    assert "grimmer [EXPERIMENTAL check]: FEASIBLE" in out
    assert "[fits-population-sd]" in out


def test_grimmer_from_toml_json(capsys, tmp_path):
    toml = (
        '[[check]]\nlabel = "Study 1, ethical recall"\nkind = "grimmer"\n'
        'mean = ".90"\nsd = "1.88"\nn = 30\ninteger_data = true\n'
    )
    code, out, _ = run(capsys, "run", "--json", write(tmp_path, toml))
    assert code == 0
    [result] = json.loads(out)["results"]
    assert result["tier"] == "feasible"
    assert result["experimental"] is True
    assert result["evidence"]["witnesses"] == ["sum 27, sum of squares 127: SD (n - 1) ≈ 1.8819"]


def test_grimmer_without_declaration_is_not_checkable(capsys):
    code, out, _ = run(capsys, "grimmer", "--mean", ".90", "--sd", "1.87", "--n", "30")
    assert code == 0
    assert "grimmer [EXPERIMENTAL check]: NOT_CHECKABLE" in out


@pytest.mark.parametrize(
    "argv, message",
    [
        (["--mean", ".90", "--n", "30", "--integer-data"], "--sd"),
        (["--mean", ".90", "--sd", "1.88", "--n", "1", "--integer-data"], "at least 2"),
        (["--mean", ".90", "--sd", "-1.88", "--n", "30", "--integer-data"], "negative"),
    ],
)
def test_grimmer_bad_input_exits_two(capsys, argv, message):
    code, out, err = run(capsys, "grimmer", *argv)
    assert code == 2
    assert message in err
    assert "Traceback" not in out + err


def test_grimmer_help(capsys):
    code, out, _ = run(capsys, "grimmer", "--help")
    assert code == 0
    flat = " ".join(out.split())
    assert "§4.6" in flat and "EXPERIMENTAL" in flat
    assert "Required inputs: mean, sd, n" in flat
    assert "Optional inputs: items, integer_data" in flat
    assert "--percent" not in flat


# Inputs are the book's §4.4.2 example from test_grim_percentage.py:
# Ballot et al.'s 49.1% cannot be a share of 160 (78/160 = 48.75%,
# 79/160 = 49.375%), and up to n = 161 eleven n fit, from 53 to 161.
def test_grim_percentage_from_flags_known_n(capsys):
    code, out, _ = run(capsys, "grim-percentage", "--percentage", "49.1%", "--n", "160", "--binary-data")
    assert code == 1
    assert "grim-percentage [EXPERIMENTAL check]: INFEASIBLE" in out
    assert "nearest_below: 78/160 = 48.75%" in out
    assert "not evidence of misconduct" in out


def test_grim_percentage_from_flags_unknown_n_lists_ns(capsys):
    code, out, _ = run(
        capsys, "grim-percentage", "--percentage", "49.1", "--percent", "--max-n", "161", "--binary-data"
    )
    assert code == 0
    assert "grim-percentage [EXPERIMENTAL check]: FEASIBLE" in out
    assert "ns:" in out and "... and 6 more" in out
    # Evidence that only applies with n known is empty here, and not shown.
    assert "nearest_below" not in out


def test_grim_percentage_from_toml_json(capsys, tmp_path):
    toml = (
        '[[check]]\nlabel = "Table 2, females control, normal"\nkind = "grim-percentage"\n'
        'percentage = "49.1%"\nmax_n = 161\nbinary_data = true\n'
    )
    code, out, _ = run(capsys, "run", "--json", write(tmp_path, toml))
    assert code == 0
    [result] = json.loads(out)["results"]
    assert result["tier"] == "feasible"
    assert result["experimental"] is True
    assert result["evidence"]["ns"] == [53, 55, 57, 106, 108, 110, 112, 114, 116, 159, 161]


def test_grim_percentage_without_declaration_is_not_checkable(capsys):
    code, out, _ = run(capsys, "grim-percentage", "--percentage", "49.1%", "--n", "160")
    assert code == 0
    assert "grim-percentage [EXPERIMENTAL check]: NOT_CHECKABLE" in out


@pytest.mark.parametrize(
    "argv, message",
    [
        (["--percentage", "49.1%"], "n or max_n"),
        (["--percentage", "49.1%", "--n", "161", "--max-n", "200"], "not both"),
        (["--percentage", "49.1", "--n", "161"], "49.1%"),
        (["--n", "161"], "--percentage"),
    ],
)
def test_grim_percentage_bad_input_exits_two(capsys, argv, message):
    code, out, err = run(capsys, "grim-percentage", *argv)
    assert code == 2
    assert message in err
    assert "Traceback" not in out + err


def test_grim_percentage_help(capsys):
    code, out, _ = run(capsys, "grim-percentage", "--help")
    assert code == 0
    flat = " ".join(out.split())
    assert "§4.4.2" in flat and "EXPERIMENTAL" in flat
    assert "Required inputs: percentage" in flat
    assert "Optional inputs: n, max_n, count, denominators, binary_data" in flat
    assert "--binary-data" in flat
    assert "n or max_n (not both)" in flat
    assert "--max-n" in flat and "--percent" in flat


# With the count (tests/test_grim_percentage_count.py): 45 (29.0) needs 155,
# above the group's 150: a flag unless 155 is accepted.
def test_grim_percentage_with_the_count(capsys, tmp_path):
    argv = ["grim-percentage", "--percentage", "29.0%", "--count", "45", "--max-n", "150", "--binary-data"]
    code, out, _ = run(capsys, *argv)
    assert code == 1
    assert "denominators_tried:" in out and "45 to 150" in out
    code, out, _ = run(capsys, *argv, "--denominators", "155", "300")
    assert code == 0 and "FEASIBLE" in out
    toml = ('[[check]]\nkind = "grim-percentage"\npercentage = "29.0%"\ncount = 45\nmax_n = 150\n'
            'denominators = [155, 300]\nbinary_data = true\n')
    code, out, _ = run(capsys, "run", "--json", write(tmp_path, toml))
    [result] = json.loads(out)["results"]
    assert (code, result["tier"], result["evidence"]["denominators_that_fit"]) == (0, "feasible", ["155"])
    assert result["inputs"]["denominators"] == [155, 300]


@pytest.mark.parametrize("value, message", [('"155"', "must be a list"), ('["155.5"]', "whole number")])
def test_grim_percentage_denominators_must_be_whole_numbers(capsys, tmp_path, value, message):
    toml = ('[[check]]\nkind = "grim-percentage"\npercentage = "29.0%"\ncount = 45\nmax_n = 150\n'
            f'denominators = {value}\nbinary_data = true\n')
    code, _, err = run(capsys, "run", write(tmp_path, toml))
    assert code == 2 and message in err


# Inputs are the hand examples from test_sens_spec_ci.py: 80% of 50 is
# 40/50, whose Wald CI prints as 68.9% to 91.1%; 60.0% to 95.0% is no
# method's CI for it. Without the three declarations (ADR 0016) neither is tested.
def test_sens_spec_ci_from_flags(capsys):
    code, out, _ = run(
        capsys, "sens-spec-ci", "--metric", "sensitivity", "--lower", "68.9%", "--upper", "91.1%",
        "--n-pos", "50", "--n-neg", "40", "--sensitivity", "80%",
        "--method", "wald", "--level-95", "--one-result-per-patient",
    )
    assert code == 0
    assert "sens-spec-ci [EXPERIMENTAL check]: FEASIBLE" in out
    assert "Wald, 40/50" in out


def test_sens_spec_ci_undeclared_is_not_checkable(capsys):
    code, out, _ = run(
        capsys, "sens-spec-ci", "--metric", "sensitivity", "--lower", "60.0%", "--upper", "95.0%",
        "--n-pos", "50", "--n-neg", "40", "--sensitivity", "80%", "--method", "other", "--level-95",
    )
    assert code == 0
    assert "sens-spec-ci [EXPERIMENTAL check]: NOT_CHECKABLE" in out
    assert "[fits-no-computed-method]" in out


def test_sens_spec_ci_from_toml_json_infeasible(capsys, tmp_path):
    toml = (
        '[[check]]\nlabel = "Table 3, sensitivity"\nkind = "sens-spec-ci"\nmetric = "sensitivity"\n'
        'lower = "60.0%"\nupper = "95.0%"\nn_pos = 50\nn_neg = 40\nsensitivity = "80%"\n'
        'method = "wald"\nlevel_95 = true\none_result_per_patient = true\n'
    )
    code, out, _ = run(capsys, "run", "--json", write(tmp_path, toml))
    assert code == 1
    [result] = json.loads(out)["results"]
    assert result["tier"] == "infeasible"
    assert result["evidence"]["counts"] == ["40/50"]
    assert len(result["evidence"]["methods_tried"]) == 4


def test_sens_spec_ci_help(capsys):
    code, out, _ = run(capsys, "sens-spec-ci", "--help")
    assert code == 0
    flat = " ".join(out.split())
    assert "§4.4.3" in flat and "EXPERIMENTAL" in flat
    assert "Required inputs: metric" in flat
    assert "--metric {sensitivity,specificity}" in flat
    assert "--method" in flat and "--level-95" in flat and "--one-result-per-patient" in flat


# --- DEBIT -----------------------------------------------------------------------------
# Inputs from test_debit.py: the book's §6.1 Regnerus (2012) rows. A binary mean of
# .01 with n = 2988 allows an SD of .10 (k = 28: SD .0964) but never .75 (at most
# .1205, at k = 44).
def test_debit_from_flags_shows_nearest_sd(capsys):
    code, out, _ = run(capsys, "debit", "--mean", "0.01", "--sd", "0.75", "--n", "2988", "--binary-data")
    assert code == 1
    assert "debit [EXPERIMENTAL check]: INFEASIBLE" in out
    assert "nearest_sd_below: 44/2988 ≈ 0.0147, SD (n - 1) ≈ 0.1205" in out
    assert "not evidence of misconduct" in out


def test_debit_from_toml_json(capsys, tmp_path):
    toml = (
        '[[check]]\nlabel = "Table 1, mother had same-sex relationship"\nkind = "debit"\n'
        'mean = "0.01"\nsd = "0.10"\nn = 2988\nbinary_data = true\n'
    )
    code, out, _ = run(capsys, "run", "--json", write(tmp_path, toml))
    assert code == 0
    [result] = json.loads(out)["results"]
    assert result["tier"] == "feasible"
    assert result["experimental"] is True
    assert result["evidence"]["formulas"] == ["n - 1", "n"]
    assert result["evidence"]["witnesses"][0] == "28/2988 ≈ 0.0094, SD (n - 1) ≈ 0.0964"


def test_debit_without_declaration_is_not_checkable(capsys):
    code, out, _ = run(capsys, "debit", "--mean", "0.01", "--sd", "0.75", "--n", "2988")
    assert code == 0
    assert "debit [EXPERIMENTAL check]: NOT_CHECKABLE" in out


@pytest.mark.parametrize(
    "argv, message",
    [
        (["--mean", "0.01", "--n", "2988", "--binary-data"], "--sd"),
        (["--mean", "0.01", "--sd", "0.10", "--n", "1", "--binary-data"], "at least 2"),
        (["--mean", "1.5", "--sd", "0.10", "--n", "30", "--binary-data"], "between 0 and 1"),
    ],
)
def test_debit_bad_input_exits_two(capsys, argv, message):
    code, out, err = run(capsys, "debit", *argv)
    assert code == 2
    assert message in err
    assert "Traceback" not in out + err


def test_debit_help(capsys):
    code, out, _ = run(capsys, "debit", "--help")
    assert code == 0
    flat = " ".join(out.split())
    assert "§6.1" in flat and "EXPERIMENTAL" in flat


# --- AUC grain -----------------------------------------------------------------------
# Inputs from test_auc_grain.py: with n_pos = n_neg = 10 and ties possible, AUCs step
# by 1/200, so .873 is impossible and .875 fits.
def test_auc_grain_from_flags(capsys):
    code, out, _ = run(capsys, "auc-grain", "--auc", ".873", "--n-pos", "10", "--n-neg", "10", "--empirical-auc")
    assert code == 1
    assert "auc-grain [EXPERIMENTAL check]: INFEASIBLE" in out
    assert "nearest_above: 175/200 = 0.875" in out


def test_auc_grain_from_toml_json(capsys, tmp_path):
    toml = (
        '[[check]]\nlabel = "Table 3, AUC"\nkind = "auc-grain"\nauc = ".874"\n'
        'n_total = 20\nprevalence = "0.5"\nempirical_auc = true\n'
    )
    code, out, _ = run(capsys, "run", "--json", write(tmp_path, toml))
    assert code == 0
    [result] = json.loads(out)["results"]
    assert result["tier"] == "feasible"
    assert len(result["evidence"]["splits"]) == 3


def test_auc_grain_help_names_off_grid_aucs(capsys):
    code, out, _ = run(capsys, "auc-grain", "--help")
    assert code == 0
    flat = " ".join(out.split())
    assert "Bamber 1975" in flat and "EXPERIMENTAL" in flat and "is ours" in flat
    for off_grid in ("binormal", "partial AUC", "bootstrap", "cross-validated", "imputed", "fewer patients"):
        assert off_grid in flat
    assert "--no-ties" in flat


# --- Cutoff table ------------------------------------------------------------------------
# Inputs from test_cutoff_table.py: with n_pos = 40, TP is 36, 34, 35 at stricter
# cutoffs (rises from row 2 to 3); with row 3 at 82.5%, TP 33, it fits.
CUTOFFS = ["--cutoff", ">= 5", "90.0%", "50.0%", "--cutoff", ">= 6", "85.0%", "66.7%"]


def test_cutoff_table_from_flags(capsys):
    code, out, _ = run(
        capsys, "cutoff-table", "--n-pos", "40", "--n-neg", "60", *CUTOFFS, "--cutoff", ">= 7", "87.5%", "80.0%"
    )
    assert code == 1
    assert "cutoff-table [EXPERIMENTAL check]: INFEASIBLE" in out
    assert "rows 2 (>= 6) and 3 (>= 7): TP 34 at row 2 but 35 at row 3; TP cannot rise" in out


def test_cutoff_table_percent_flag(capsys):
    code, out, _ = run(
        capsys, "cutoff-table", "--percent", "--n-pos", "40", "--n-neg", "60",
        "--cutoff", ">= 5", "90.0", "50.0", "--cutoff", ">= 6", "85.0", "66.7",
    )
    assert code == 0 and "FEASIBLE" in out


# Printed cells in a file row (test_cutoff_table.py: rows of cells only, TP 36, 34, 35).
def test_cutoff_table_rows_with_printed_cells(capsys, tmp_path):
    toml = (
        '[[check]]\nkind = "cutoff-table"\nn_pos = 40\nn_neg = 60\n'
        'rows = [\n'
        '  { cutoff = ">= 5", sensitivity = "90.0%", tp = 36, tn = 30 },\n'
        '  { cutoff = ">= 6", tp = 34, tn = 40 },\n'
        '  { cutoff = ">= 7", tp = 35, tn = 48 },\n'
        ']\n'
    )
    code, out, _ = run(capsys, "run", write(tmp_path, toml))
    assert code == 1
    assert "rows 2 (>= 6) and 3 (>= 7): TP 34 at row 2 but 35 at row 3; TP cannot rise" in out


@pytest.mark.parametrize(
    "extra, message",
    [('tq = 3', "row 2 has tq; a row takes cutoff, .* tp, fp, fn, tn"), ('tp = "3.5"', "row 2 tp must be a whole number")],
)
def test_cutoff_table_bad_cell_in_file(capsys, tmp_path, extra, message):
    toml = (
        '[[check]]\nkind = "cutoff-table"\nn_pos = 40\nn_neg = 60\n'
        f'rows = [{{ cutoff = ">= 5", tp = 36 }}, {{ cutoff = ">= 6", {extra} }}]\n'
    )
    code, _, err = run(capsys, "run", write(tmp_path, toml))
    assert code == 2
    assert re.search(message, err)


def test_cutoff_table_from_toml_json_with_note(capsys, tmp_path):
    toml = (
        '[[check]]\nlabel = "Table 4"\nkind = "cutoff-table"\nn_total = 100\nprevalence = "40%"\n'
        'rows = [\n'
        '  { cutoff = ">= 7", sensitivity = "82.5%", specificity = "80.0%" },\n'
        '  { cutoff = ">= 6", sensitivity = "85.0%", specificity = "66.7%", ppv = "63.0%" },\n'
        '  { cutoff = ">= 5", sensitivity = "90.0%", specificity = "50.0%" },\n'
        ']\n'
    )
    code, out, _ = run(capsys, "run", "--json", write(tmp_path, toml))
    assert code == 1
    doc = json.loads(out)
    [result] = doc["results"]
    assert result["tier"] == "infeasible"
    assert [n["code"] for n in result["notes"]] == ["fits-reversed-order"]
    assert doc["summary"]["notes"] == {"fits-reversed-order": 1}


@pytest.mark.parametrize(
    "rows, message",
    [
        ('[{ sensitivity = "90%" }, { cutoff = "b", sensitivity = "80%" }]', "row 1 must give its cutoff"),
        ('[{ cutoff = 5, sensitivity = "90%" }, { cutoff = "b", sensitivity = "80%" }]', "cutoff must be text"),
        ('[{ cutoff = "a", sens = "90%" }, { cutoff = "b", sensitivity = "80%" }]', "row 1 has sens"),
        ('[{ cutoff = "a", sensitivity = 0.9 }, { cutoff = "b", sensitivity = "80%" }]', "as printed"),
        ('[{ cutoff = "a", sensitivity = "90%" }]', "at least two rows"),
    ],
)
def test_cutoff_table_bad_rows_in_toml(capsys, tmp_path, rows, message):
    toml = f'[[check]]\nkind = "cutoff-table"\nn_pos = 40\nn_neg = 60\nrows = {rows}\n'
    code, _, err = run(capsys, "run", write(tmp_path, toml))
    assert code == 2
    assert message in err


def test_cutoff_table_help(capsys):
    code, out, _ = run(capsys, "cutoff-table", "--help")
    assert code == 0
    flat = " ".join(out.split())
    assert "§4.4.3" in flat and "EXPERIMENTAL" in flat and "LOOSEST cutoff first" in flat
    assert "--cutoff CUTOFF SENSITIVITY SPECIFICITY" in flat


# --- Scatter-plot marker count --------------------------------------------------------
# Inputs from test_scatter_count.py: 26 markers with n = 25 is one too many.
def test_scatter_count_from_flags(capsys):
    code, out, _ = run(capsys, "scatter-count", "--markers", "26", "--n", "25", "--one-sample")
    assert code == 1
    assert "scatter-count [EXPERIMENTAL check]: INFEASIBLE" in out
    assert "excess: 1" in out


def test_scatter_count_from_toml_json(capsys, tmp_path):
    toml = '[[check]]\nlabel = "Figure 2"\nkind = "scatter-count"\nmarkers = 22\nn = 25\none_sample = true\n'
    code, out, _ = run(capsys, "run", "--json", write(tmp_path, toml))
    assert code == 0
    [result] = json.loads(out)["results"]
    assert result["tier"] == "feasible"
    assert result["evidence"] == {"markers": 22, "n": 25, "excess": 0}


def test_scatter_count_help_and_bad_input(capsys):
    code, out, _ = run(capsys, "scatter-count", "--help")
    assert code == 0
    flat = " ".join(out.split())
    assert "§7.1" in flat and "EXPERIMENTAL" in flat
    assert "blob is one marker" in flat and "legend symbols are not data" in flat
    code, _, err = run(capsys, "scatter-count", "--markers", "2.5", "--n", "25", "--one-sample")
    assert code == 2 and "markers must be a whole number" in err


# --- ROC curve from a figure ---------------------------------------------------------
# Inputs from test_roc_curve.py: corners read from the invented curve on n_pos = 4,
# n_neg = 5 (AUC exactly .8); sensitivity 50%, specificity 60% is (FP, TP) = (2, 2),
# off the curve.
ROC_CORNERS = [
    "--corner", "0.004", "0.493", "--corner", "0.207", "0.508", "--corner", "0.196", "0.744",
    "--corner", "0.603", "0.757", "--corner", "0.592", "0.991",
]


def test_roc_curve_from_flags(capsys):
    code, out, _ = run(
        capsys, "roc-curve", *ROC_CORNERS, "--tolerance", "0.02", "--n-pos", "4", "--n-neg", "5",
        "--sensitivity", "50%", "--specificity", "60%", "--auc", ".80", "--empirical-curve",
    )
    assert code == 1
    assert "roc-curve [EXPERIMENTAL check]: INFEASIBLE" in out
    assert "tolerance: 0.02 (declared)" in out
    assert "TP=2 FP=2 (sensitivity 50%, specificity 60%): none on the curve" in out


def test_roc_curve_from_toml_json(capsys, tmp_path):
    toml = (
        '[[check]]\nlabel = "Figure 3"\nkind = "roc-curve"\nn_pos = 4\nn_neg = 5\ntolerance = "0.02"\n'
        'corners = [["0.004", "0.493"], ["0.207", "0.508"], [0.196, 0.744], ["0.603", "0.757"], ["0.592", "0.991"]]\n'
        'sensitivity = "75%"\nspecificity = "80%"\nauc = ".80"\nempirical_curve = true\n'
    )
    code, out, _ = run(capsys, "run", "--json", write(tmp_path, toml))
    assert code == 0
    [result] = json.loads(out)["results"]
    assert result["tier"] == "feasible"
    assert result["evidence"]["auc_from_curve"] == "4/5 = 0.8 (trapezoid rule, exact: every corner snaps)"


def test_roc_curve_help_and_bad_input(capsys, tmp_path):
    code, out, _ = run(capsys, "roc-curve", "--help")
    assert code == 0
    flat = " ".join(out.split())
    assert "EXPERIMENTAL" in flat and "--corner X Y" in flat and "--tolerance NUMBER" in flat
    code, _, err = run(capsys, "roc-curve", "--corner", "0.2", "x", "--tolerance", "0.02",
                       "--n-pos", "4", "--n-neg", "5", "--empirical-curve")
    assert code == 2 and "corner 1 y must be a number" in err
    toml = '[[check]]\nkind = "roc-curve"\nn_pos = 4\nn_neg = 5\ntolerance = "0.02"\ncorners = [0.2, 0.5]\n'
    code, _, err = run(capsys, "run", write(tmp_path, toml))
    assert code == 2 and "corners must be a list of points" in err


# --- Scatter-plot statistics --------------------------------------------------------
# Inputs from test_scatter_stats.py: markers (1, 10), (2, 20), (3, 30) and an
# overlap blob at (4, 40) of no extent (it reaches only the tolerance),
# tolerance x 0.1, y 0.4, n = 5 (1 hidden). The X median lies in [0.9, 3.1]
# under any quantile type, so 3.5 is flagged.
SCATTER = ["--marker", "1", "10", "--marker", "2", "20", "--marker", "3", "30", "--overlap", "4", "40", "0", "0",
           "--tolerance-x", "0.1", "--tolerance-y", "0.4", "--n", "5", "--one-sample"]


def test_scatter_stats_from_flags(capsys):
    code, out, _ = run(capsys, "scatter-stats", *SCATTER, "--x-median", "3.5", "--r", ".9")
    assert code == 1
    assert "scatter-stats [EXPERIMENTAL check]: INFEASIBLE" in out
    assert "tolerance: x 0.1, y 0.4 (declared)" in out
    assert "median of X 3.5: 0.9 to 3.1 (any quantile type, R types 1-9), fits no type" in out
    # The marks lie on y = 10x, so every placement gives r = 1: .9 misses it.
    assert "meets neither range" in out and "[r-outside-placements]" in out


def test_scatter_stats_from_toml_json(capsys, tmp_path):
    toml = (
        '[[check]]\nlabel = "Figure 2"\nkind = "scatter-stats"\nn = 5\ntolerance_x = "0.1"\n'
        'tolerance_y = 0.4\nmarkers = [["1", "10"], ["2", "20"], [3, 30]]\noverlaps = [["4", "40", "0", 0]]\n'
        'x_median = "2.5"\none_sample = true\n'
    )
    code, out, _ = run(capsys, "run", "--json", write(tmp_path, toml))
    assert code == 0
    [result] = json.loads(out)["results"]
    assert result["tier"] == "feasible"
    assert result["evidence"]["marks"] == "3 distinct markers, 1 overlap blob; n = 5, so 1 point hidden"


# An overlap blob without its extent is refused: no extent is conservative
# for every blob, so none is assumed.
def test_scatter_stats_overlap_needs_its_extent(capsys, tmp_path):
    code, out, _ = run(capsys, "scatter-stats", "--help")
    assert code == 0 and "--overlap X Y HX HY" in " ".join(out.split())
    toml = (
        '[[check]]\nkind = "scatter-stats"\nn = 5\ntolerance_x = "0.1"\ntolerance_y = 0.4\n'
        'markers = [["1", "10"]]\noverlaps = [["4", "40"]]\nx_median = "2.5"\none_sample = true\n'
    )
    code, _, err = run(capsys, "run", write(tmp_path, toml))
    assert code == 2 and "blob 1 of overlaps must be [x, y, half-width, half-height]" in err


# --- Multiple testing ------------------------------------------------------------
# Inputs from test_multiple_testing.py: raw .010, .020, .030, .040 give BH .040
# each; the raw values printed again as "adjusted" are not BH for tests 1 to 3.
RAW_P = ["= .010", "= .020", "= .030", "= .040"]


def test_multiple_testing_from_flags(capsys):
    code, out, _ = run(
        capsys, "multiple-testing", "--raw", *RAW_P, "--adjusted", *RAW_P, "--benjamini-hochberg",
    )
    assert code == 1
    assert "multiple-testing [EXPERIMENTAL check]: INFEASIBLE" in out
    assert "test 1: raw = .010, BH 0.038 to 0.0405, reported = .010 (fits: no)" in out
    assert "not evidence of misconduct" in out


def test_multiple_testing_from_toml_json(capsys, tmp_path):
    toml = (
        '[[check]]\nlabel = "Table 4"\nkind = "multiple-testing"\n'
        'raw = ["= .010", "= .041"]\nadjusted = ["= .020", "= .030"]\n'
    )
    code, out, _ = run(capsys, "run", "--json", write(tmp_path, toml))
    assert code == 1
    [result] = json.loads(out)["results"]
    assert result["tier"] == "infeasible"
    assert result["evidence"]["below_raw"] == ["test 2: adjusted = .030 is below raw = .041"]
    assert result["evidence"]["bh_values"] == []


def test_multiple_testing_bh_values_in_json(capsys, tmp_path):
    toml = (
        '[[check]]\nkind = "multiple-testing"\nbenjamini_hochberg = true\n'
        'raw = ["= .010", "= .020", "= .030", "= .040"]\nadjusted = [".040", ".040", ".040", ".040"]\n'
    )
    code, out, _ = run(capsys, "run", "--json", write(tmp_path, toml))
    assert code == 0
    [result] = json.loads(out)["results"]
    assert result["tier"] == "feasible"
    assert result["evidence"]["bh_values"][0] == {
        "test": 1, "raw": "= .010", "recomputed": "0.038 to 0.0405", "reported": ".040", "fit": "rounded",
    }


@pytest.mark.parametrize(
    "toml_value, message",
    [
        ('"= .010"', "raw must be a list of p-values"),
        ('[0.01, 0.02]', "must be written as text in quotes"),
        ('["= .01", "1.5"]', "is not a p-value"),
    ],
)
def test_multiple_testing_bad_toml_exits_two(capsys, tmp_path, toml_value, message):
    toml = f'[[check]]\nkind = "multiple-testing"\nraw = {toml_value}\nadjusted = ["= .02", "= .03"]\n'
    code, out, err = run(capsys, "run", write(tmp_path, toml))
    assert code == 2
    assert message in err
    assert "Traceback" not in out + err


def test_multiple_testing_mismatched_lengths_exit_two(capsys):
    code, _, err = run(capsys, "multiple-testing", "--raw", "= .01", "= .02", "--adjusted", "= .02")
    assert code == 2
    assert "2 raw p-values but 1 adjusted" in err


def test_multiple_testing_help(capsys):
    code, out, _ = run(capsys, "multiple-testing", "--help")
    assert code == 0
    flat = " ".join(out.split())
    assert "catalogue A2" in flat and "EXPERIMENTAL" in flat
    assert "Required inputs: raw, adjusted" in flat
    assert "--benjamini-hochberg" in flat
    assert "--percent" not in flat


# --- Run summary -------------------------------------------------------------------
# `run` ends with a count of results per tier (NOT_CHECKABLE included, every
# tier shown even at 0) and per note code, naming the entries that carry
# each note, so a FEASIBLE result with a note (a p printed at half its
# two-sided value passes with only `one-sided-not-stated`) is not lost
# among the rest. Inputs are the hand examples used above: 86%/90% fits and
# 87%/91% does not; Z = 2.10 with p = .018 fits only one-sided, and
# Z = -2.10 with p = .018 fits "less", not the stated "greater"
# (test_z_or_q.py); R's Fisher p of .7827 for its 4×4 `Job` table
# (test_chi_squared.py) is not Pearson's, and the table is above the size
# cap for Fisher's test, so with no χ² the p is set aside; and it is not
# tested anyway, with no test named.
SUMMARY_PAPER = """\
[[check]]
label = "Abstract"
kind = "two-by-two"
n_pos = 50
n_neg = 40
sensitivity = "86%"
specificity = "90%"

[[check]]
label = "Table 2, row 3"
kind = "two-by-two"
n_pos = 50
n_neg = 40
sensitivity = "87%"
specificity = "91%"

[[check]]
label = "AUC comparison"
kind = "z-or-q"
z = "2.10"
p = "= .018"
ordinary_p = true

[[check]]
label = "Stated greater"
kind = "z-or-q"
z = "-2.10"
p = "= .018"
ordinary_p = true
sidedness = "greater"

[[check]]
label = "Table 3"
kind = "chi-squared"
table = [[1, 3, 10, 6], [2, 3, 10, 7], [1, 6, 14, 12], [0, 1, 9, 11]]
p = "= .7827"
"""


def test_run_text_ends_with_summary_of_tiers_and_notes(capsys, tmp_path):
    code, out, _ = run(capsys, "run", write(tmp_path, SUMMARY_PAPER))
    assert code == 1
    blocks = out.strip().split("\n\n")
    assert "not evidence of misconduct" in blocks[-1]  # the framing still closes the output
    assert blocks[-2] == (
        "Summary of 5 results:\n"
        "  INFEASIBLE: 2\n"
        "  UNUSUAL_ROUNDING: 0\n"
        "  FEASIBLE: 2\n"
        "  NOT_CHECKABLE: 1\n"
        "  notes:\n"
        "    decision-error: 1 (Stated greater)\n"
        "    fits-opposite-direction: 1 (Stated greater)\n"
        "    one-sided-not-stated: 1 (AUC comparison)\n"
        "    p-set-aside: 1 (Table 3)\n"
        "    test-not-named: 1 (Table 3)"
    )


def test_run_text_summary_without_notes(capsys, tmp_path):
    code, out, _ = run(capsys, "run", write(tmp_path, PAPER))
    assert code == 1
    summary = out.strip().split("\n\n")[-2]
    assert summary.startswith("Summary of 2 results:\n  INFEASIBLE: 1\n")
    assert summary.endswith("  notes: none")


def test_run_json_has_summary(capsys, tmp_path):
    code, out, _ = run(capsys, "run", "--json", write(tmp_path, SUMMARY_PAPER))
    assert code == 1
    doc = json.loads(out)
    assert doc["schema_version"] == 2
    assert doc["summary"] == {
        "results": 5,
        "tiers": {"infeasible": 2, "unusual_rounding": 0, "feasible": 2, "not_checkable": 1},
        "notes": {"decision-error": 1, "fits-opposite-direction": 1, "one-sided-not-stated": 1, "p-set-aside": 1,
                  "test-not-named": 1},
    }


# A single check from flags is one result: it gets no summary.
def test_single_check_has_no_summary(capsys):
    _, out, _ = run(capsys, "two-by-two", *FEASIBLE_FLAGS)
    assert "Summary" not in out
    _, out, _ = run(capsys, "two-by-two", "--json", *FEASIBLE_FLAGS)
    assert "summary" not in json.loads(out)


# --- Run settings: STALT's k -----------------------------------------------------------
# Inputs from test_stalt.py: F(1, 100) = 120.5 gives p ≈ 7e-19, 15 orders of magnitude
# below "< .001": the note at k = 6, none at k = 20.
F_FAR_BELOW = ["f-to-p", "--f", "120.5", "--df1", "1", "--df2", "100", "--p", "< .001", "--ordinary-p"]


def test_stalt_note_and_k_option(capsys):
    code, out, _ = run(capsys, *F_FAR_BELOW)
    assert code == 0
    assert "[p-far-below-threshold]" in out
    assert "threshold_gap: every fitting reading recomputes p at most 7.30e-19" in out
    code, out, _ = run(capsys, *F_FAR_BELOW, "--stalt-k", "20")
    assert code == 0
    assert "p-far-below-threshold" not in out


@pytest.mark.parametrize("k, message", [("0", "must be at least 1"), ("x", "stalt_k must be a whole number")])
def test_bad_stalt_k_exits_two(capsys, k, message):
    code, _, err = run(capsys, *F_FAR_BELOW, "--stalt-k", k)
    assert code == 2
    assert message in err


def test_stalt_k_only_where_a_p_is_recomputed(capsys):
    code, out, _ = run(capsys, "f-to-p", "--help")
    assert "--stalt-k" in out and "STALT" in out
    code, out, _ = run(capsys, "grim", "--help")
    assert "--stalt-k" not in out


STALT_PAPER = """
paper = "Invented"
stalt_k = 20

[[check]]
label = "Table 2"
kind = "f-to-p"
f = "120.5"
df1 = 1
df2 = 100
p = "< .001"
ordinary_p = true

[[check]]
label = "Table 1"
kind = "grim"
mean = "3.5"
n = 10
integer_data = true
"""


def test_stalt_k_in_toml_and_run_option(capsys, tmp_path):
    path = write(tmp_path, STALT_PAPER)
    code, out, _ = run(capsys, "run", "--json", path)
    assert code == 0
    doc = json.loads(out)
    assert doc["settings"] == {"stalt_k": 20}
    assert doc["summary"]["notes"] == {}
    # The command line overrides the file; the note is counted in the summary.
    code, out, _ = run(capsys, "run", "--stalt-k", "6", path)
    assert "p-far-below-threshold: 1 (Table 2)" in out


def test_unknown_top_level_key_names_settings(capsys, tmp_path):
    code, _, err = run(capsys, "run", write(tmp_path, 'stalt = 3\n[[check]]\nkind = "grim"\n'))
    assert code == 2
    assert "stalt_k" in err


# --- Run settings: alpha ---------------------------------------------------------------
# Inputs from test_decision_error.py: F(1, 100) = 4.00 gives p ≈ .048: "< .01" is
# a misfit either way, but crosses alpha only at alpha = .01.
F_NEAR = ["f-to-p", "--f", "4.00", "--df1", "1", "--df2", "100", "--p", "< .01", "--ordinary-p"]


def test_alpha_option(capsys):
    code, out, _ = run(capsys, *F_NEAR)
    assert code == 1
    assert "decision-error" not in out
    code, out, _ = run(capsys, *F_NEAR, "--alpha", ".01")
    assert code == 1
    assert "[decision-error]" in out and "alpha = 0.01" in out


@pytest.mark.parametrize("alpha", ["0", "1.5", "x"])
def test_bad_alpha_exits_two(capsys, alpha):
    code, _, err = run(capsys, *F_NEAR, "--alpha", alpha)
    assert code == 2
    assert "alpha" in err


def test_alpha_in_toml(capsys, tmp_path):
    body = 'alpha = 0.01\n[[check]]\nlabel = "Table 3"\nkind = "f-to-p"\nf = "4.00"\ndf1 = 1\ndf2 = 100\np = "< .01"\nordinary_p = true\n'
    code, out, _ = run(capsys, "run", "--json", write(tmp_path, body))
    doc = json.loads(out)
    assert doc["settings"] == {"alpha": 0.01}
    assert doc["summary"]["notes"] == {"decision-error": 1}
    code, out, _ = run(capsys, "run", "--alpha", ".05", write(tmp_path, body))
    assert "decision-error" not in out
