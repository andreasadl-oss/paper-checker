"""The rules that derive a declaration from verified facts (issue #49;
src/dtacheck/pipeline/rules.py): rule 1, `n-percent` (`binary_data`), and
rule 2, `n-percent-complete` (categories that add up to n).

Seen through the mapper: an invented Table 1 is written as JATS, with the
paper record a faithful extractor would make of it (`paper`), and each cell
is either a `grim-percentage` call, run here to its tier, or not declared,
with the blocker's code. The examples are the ones agreed on issue #49
(worked in tests/test_grim_percentage_count.py) or invented here.
"""

import random
import re
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP
from fractions import Fraction
from html import escape

import pytest

from dtacheck.adapters.jats import parse_jats
from dtacheck.pipeline.mapper import Call, Unmapped, map_record
from dtacheck.pipeline.rules import BLOCKERS
from dtacheck.pipeline.runner import run_paper
from dtacheck.schema.provenance import verify
from dtacheck.schema.record import PaperRecord
from rounding import round_fraction

N_PERCENT = re.compile(r"n(?:/N)? \(%\)|% \(n\)|[Nn]umber \(percentage\)")


def paper(columns, rows, caption="Characteristics.", footnotes=(), text="", edit=None):
    """The document and record of a one-table paper. `columns`: the headers
    after the first, each a group. `rows`: (label, cells), a heading if there
    are no cells; a label starting with "- " is a category of the last heading,
    any other a variable of its own. `edit` changes the record's frequency
    table."""
    body, variables = [], []
    scale = [{"text": m[0], "source": {"kind": "cell", "table": "t1", "row": 0, "col": c}}
             for c, h in enumerate(columns, 1) if (m := N_PERCENT.search(h))]
    if m := N_PERCENT.search(caption):
        scale.append({"text": m[0], "source": {"kind": "caption", "table": "t1"}})
    scale += [{"text": m[0], "source": {"kind": "footnote", "table": "t1", "footnote": f"fn{k}"}}
              for k, note in enumerate(footnotes, 1) if (m := N_PERCENT.search(note))]

    def at(text, row, col):
        return {"text": text, "source": {"kind": "cell", "table": "t1", "row": row, "col": col}}

    for r, (label, *rest) in enumerate(rows, 1):
        cells = rest[0] if rest else [""] * len(columns)
        name = label.removeprefix("- ")
        body.append("<tr>" + "".join(f"<td>{re.sub(r'@(fn[0-9])', _xref, escape(t))}</td>" for t in (name, *cells))
                    + "</tr>")
        plain = re.sub(r"@fn\d", "", name)
        if m := N_PERCENT.search(plain):
            scale.append(at(m[0], r, 0))
        if label.startswith("- "):
            variables[-1]["rows"].append(r)
        else:
            variables.append({"name": [at(plain, r, 0)], "rows": [r] if rest else []})
    table = {"id": "f1", "table": "t1", "label": scale, "variables": variables, "groups": [
        {"qualifiers": [{"kind": "subgroup", "value": [at(h.split(" (")[0], 0, c)]}],
         "n": [at(m[1], 0, c)] if (m := re.search(r"n = (\d+)", h)) else [], "count_col": c, "percentage_col": c}
        for c, h in enumerate(columns, 1)]}
    if edit:
        edit(table)
    head = "".join(f"<th>{escape(t)}</th>" for t in ("Characteristic", *columns))
    notes = "".join(f'<fn id="fn{k}"><p>{escape(t)}</p></fn>' for k, t in enumerate(footnotes, 1))
    xml = (f'<article><front><article-meta><article-id pub-id-type="pmcid">P1</article-id></article-meta></front>'
           f'<body><sec id="s1"><p id="r1">{escape(text) or "See Table 1."}</p><table-wrap id="t1"><caption>'
           f"<p>{escape(caption)}</p></caption><table><thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody>"
           f"</table><table-wrap-foot>{notes}</table-wrap-foot></table-wrap></sec></body></article>")
    return (PaperRecord.model_validate({"document": "P1", "comparisons": [], "frequency_tables": [table]}),
            parse_jats(xml.encode()))


def _xref(m):
    return f'<xref ref-type="table-fn" rid="{m[1]}">{m[1][-1]}</xref>'


def names(rows):
    """Each unit's id -> "label/column"."""
    return {f"f1[{r},{c}]": re.sub(r"@fn\d", "", label.removeprefix("- ")) + f"/{c}"
            for r, (label, *rest) in enumerate(rows, 1) for c in range(1, len(rest[0]) + 1 if rest else 1)}


def outcomes(columns, rows, **kw):
    """{"label/column": the tier, or the blocker or reason nothing ran}."""
    record, document = paper(columns, rows, **kw)
    run = run_paper("p", record, document)
    assert not run.record.failures and not run.input_errors
    out = {u.item: u.not_declared.blocker if u.not_declared else u.reason for u in run.mapped.unmapped}
    out.update({c.item: o.result.tier.value for c, o in run.outcomes})
    out.update({g.group.item: "depends-on-occurrence" for g in run.groups if not g.agree})
    return {names(rows)[k]: v for k, v in out.items()}


def declared(columns, rows, **kw):
    record, document = paper(columns, rows, **kw)
    return {names(rows)[c.item]: c.declared for c in map_record(verify(record, document)).calls}


CASES = ["Cases (n = 150), n (%)"]
FEVER = ("Fever", ["60 (40.0)"])  # 60/150: a row that shows the column is of 150
OTHERS = [FEVER, ("Cough", ["75 (50.0)"])]  # two, so that each has another to show it
FINE = {"Fever/1": "feasible", "Cough/1": "feasible"}


# --- Rule 1: the agreed examples -------------------------------------------------------------

def test_rule_1_agreed_examples():
    rows = [FEVER, ("Asthma", ["45 (30.0)"]), ("Smoker", ["45 (31.2)"]), ("Diabetes", ["45 (29.0)"])]
    assert outcomes(CASES, rows) == {"Fever/1": "feasible", "Asthma/1": "feasible", "Smoker/1": "feasible",
                                     "Diabetes/1": "infeasible"}
    d = declared(CASES, rows)["Diabetes/1"]
    assert d.rule == "n-percent"
    assert d.inputs == {"max_n": 150, "binary_data": True}
    assert {k: [(p.row, p.col) for p in v] for k, v in d.places.items()} == {
        "n (%)": [(0, 1)], "cell": [(4, 1)], "n": [(0, 1)], "n confirmed by": [(1, 1), (2, 1)]}


def test_rule_1_accepts_the_row_total_and_the_whole_sample():
    # 45 (29.0) needs 155: the row total 45 + 110, or the whole sample 150 + 5.
    two = ["Cases (n = 150), n (%)", "Controls (n = 200), n (%)"]
    fever = ("Fever", ["60 (40.0)", "50 (25.0)"])
    assert outcomes(two, [fever, ("Diabetes", ["45 (29.0)", "110 (55.0)"])])["Diabetes/1"] == "feasible"
    assert outcomes(two, [fever, ("Diabetes", ["45 (29.0)", "100 (50.0)"])])["Diabetes/1"] == "infeasible"
    five = ["Cases (n = 150), n (%)", "Controls (n = 5), n (%)"]
    assert outcomes(five, [("Fever", ["60 (40.0)", "2 (40.0)"]), ("Diabetes", ["45 (29.0)", "1 (20.0)"])]
                    )["Diabetes/1"] == "feasible"


def test_rule_1_accepts_a_total_column_and_nested_groups():
    # Diabetes in 45 of the cases and 155 in all: the "All" column is the
    # row total, not a part of it.
    three = ["Cases (n = 150), n (%)", "Controls (n = 150), n (%)", "All (n = 300), n (%)"]
    rows = [("Fever", ["60 (40.0)", "60 (40.0)", "120 (40.0)"]), ("Diabetes", ["45 (29.0)", "110 (73.3)", "155 (51.7)"])]
    d = declared(three, rows)["Diabetes/1"]
    assert {155, 300} <= set(d.inputs["denominators"])
    assert outcomes(three, rows)["Diabetes/1"] == "feasible"


# --- Rule 2: the agreed example --------------------------------------------------------------

SEX = [("Sex",), ("- Women", ["45 (30.0)"]), ("- Men", ["105 (70.9)"])]


def test_rule_2_agreed_example():
    # 45 + 105 = 150: nobody is missing, so 105/148 = 70.9% is not open.
    assert outcomes(CASES, [FEVER, *SEX]) == {"Fever/1": "feasible", "Women/1": "feasible", "Men/1": "infeasible"}
    d = declared(CASES, [FEVER, *SEX])["Men/1"]
    assert (d.rule, d.inputs) == ("n-percent-complete", {"n": 150, "binary_data": True})
    assert [(p.row, p.col) for p in d.places["categories adding up to n"]] == [(3, 1), (4, 1)]


def test_rule_2_does_not_hold_when_the_counts_fall_short():
    # Men 103: two missing, 103/148 = 69.6%.
    assert outcomes(CASES, [*OTHERS, ("Sex",), ("- Women", ["45 (30.4)"]), ("- Men", ["103 (69.6)"])]) == {
        **FINE, "Women/1": "feasible", "Men/1": "feasible"}


@pytest.mark.parametrize("label", ["Unknown", "Not reported", "Missing data", "Other tests"])
def test_rule_2_does_not_hold_when_a_category_was_left_out_of_the_percentages(label):
    # 45 + 103 + 2 = 150, the percentages of the 148 with a known sex:
    # honest. By its name, or ("Other tests") because the others' percentages
    # are all of the total without it.
    rows = [*OTHERS, ("Sex",), ("- Women", ["45 (30.4)"]), ("- Men", ["103 (69.6)"]), (f"- {label}", ["2 (1.3)"])]
    assert set(outcomes(CASES, rows).values()) == {"feasible"}
    assert declared(CASES, rows)["Men/1"].rule == "n-percent"


# --- The words: n (%) or an equivalent, over the cell -----------------------------------------

@pytest.mark.parametrize("columns, caption, footnotes, rows", [
    (["Cases (n = 150)"], "Values are n (%).", (), [FEVER, ("Asthma", ["45 (30.0)"])]),
    (["Cases (n = 150)"], "Characteristics.", ("Data are number (percentage).",), [FEVER, ("Asthma", ["45 (30.0)"])]),
    (["Cases (n = 150)"], "Data are n (%) unless otherwise stated.", (), [FEVER, ("Asthma", ["45 (30.0)"])]),
    (["Cases (n = 150)"], "Characteristics.", (), [("Fever, n (%)", ["60 (40.0)"]), ("Asthma, n (%)", ["45 (30.0)"])]),
    (["Cases (n = 150)"], "Characteristics.", (), [("Illness, n (%)",), ("- Fever", ["60 (40.0)"]),
                                                   ("- Asthma", ["45 (30.0)"])]),
    (["Cases (n = 150)"], "Characteristics.", (), [("Illness, n (%)",), ("- Fever", ["60 (40.0%)"]),
                                                   ("- Asthma", ["45 (30.0%)"])]),
])
def test_n_percent_is_stated_by_a_header_label_heading_caption_or_footnote(columns, caption, footnotes, rows):
    assert outcomes(columns, rows, caption=caption, footnotes=footnotes) == {
        rows[-2][0].removeprefix("- ") + "/1": "feasible", rows[-1][0].removeprefix("- ") + "/1": "feasible"}


def words(text, quote=None):
    """The blocker (or tier) of 45 (30.0) under this header."""
    def edit(table):
        table["label"] = [{"text": quote or text, "source": {"kind": "cell", "table": "t1", "row": 0, "col": 1}}]
    return outcomes([f"Cases (n = 150), {text}"], [FEVER, ("Asthma", ["45 (30.0)"])], edit=edit)["Asthma/1"]


@pytest.mark.parametrize("text", ["n (%)", "N (%)", "No. (%)", "no (%)", "n, %", "n (percent)", "number (percentage)",
                                  "n/N (%)", "number of patients (%)", "frequency (%)", "counts and percentages", "n [%]"])
def test_equivalents_of_n_percent(text):
    assert words(text) == "feasible"


@pytest.mark.parametrize("text, quote", [
    ("mean (%)", None), ("value (%)", None), ("n (% change)", None), ("n (% of lesions)", None),
    ("n (% of lesions)", "n (%"),  # a quote cut short does not help: the whole header is read
    ("dose (%)", None),
])
def test_other_words_are_not_n_percent(text, quote):
    assert words(text, quote) == "no-n-percent"


def test_the_extractors_label_alone_declares_nothing():
    # "Age" printed as mean (SD), called a frequency row by the extractor:
    # no place says n (%), so nothing is declared.
    assert outcomes(["Cases (n = 150)"], [FEVER, ("Age", ["45 (12.3)"])]) == {
        "Fever/1": "no-n-percent", "Age/1": "no-n-percent"}


def test_a_place_naming_another_statistic_too_does_not_say_which_the_cell_is():
    # Honest: a mean age of 45 years (SD 12.3), misread as a count.
    caption = "Values are n (%) or mean (SD)."
    assert outcomes(["Cases (n = 150)"], [FEVER, ("Age, years", ["45 (12.3)"])], caption=caption)["Age, years/1"] == \
        "no-n-percent"
    # "Unless otherwise stated", and the row states otherwise.
    caption = "Values are n (%) unless otherwise stated."
    for label in ("Age, mean (SD)", "Median age (IQR)", "Age ± SD"):
        assert outcomes(["Cases (n = 150)"], [FEVER, (label, ["45 (12.3)"])], caption=caption)[f"{label}/1"] == \
            "other-statistic"
    # ... or says so in a footnote it cites.
    assert outcomes(["Cases (n = 150)"], [FEVER, ("Age@fn1", ["45 (12.3)"])], caption=caption,
                    footnotes=("Mean and SD.",))["Age/1"] == "footnote"


# --- The cell --------------------------------------------------------------------------------

@pytest.mark.parametrize("cell, outcome", [
    ("45 (30.0%)", "feasible"), ("45/144 (31.2)", "feasible"), ("45/150 (30.0)", "feasible"),
    ("45 (30.0) *", "cell-format"), ("45 (30.0) / 105 (70.0)", "cell-format"), ("45 (30.0–40.0)", None),
])
def test_the_cell_prints_the_count_and_the_percentage_and_nothing_else(cell, outcome):
    got = outcomes(CASES, [FEVER, ("Asthma", [cell])])
    assert got.get("Asthma/1") == outcome


def test_a_percentage_first_is_read_the_same():
    rows = [("Fever", ["40.0 (60)"]), ("Cough", ["50.0 (75)"]), ("Asthma", ["29.0 (45)"])]
    assert outcomes(["Cases (n = 150), % (n)"], rows) == {**FINE, "Asthma/1": "infeasible"}


def test_a_denominator_printed_with_the_count_is_accepted():
    # 45/210 (21.4), above the 150: its own denominator, 45/210 = 21.43%.
    rows = [*OTHERS, ("Lesions seen", ["45/210 (21.4)"]), ("Biopsied", ["45/210 (22.4)"])]
    assert outcomes(CASES, rows) == {**FINE, "Lesions seen/1": "feasible", "Biopsied/1": "infeasible"}
    # It narrows nothing: 45/144 (30.0) is of the group's 150, though 144 is
    # printed (rule 1 accepts any number up to n).
    assert outcomes(CASES, [FEVER, ("Asthma", ["45/144 (30.0)"])])["Asthma/1"] == "feasible"
    # It serves where the group's n is not printed.
    assert outcomes(["Cases, n (%)"], [("Asthma", ["45/144 (31.2)"]), ("Fever", ["45/144 (33.2)"])]) == {
        "Asthma/1": "feasible", "Fever/1": "infeasible"}


def test_categories_left_out_of_the_others_total_may_be_rounded_twice():
    # 61 + 4 + 85 = 150, but 61/65 = 93.846 -> 93.85 -> 93.9 and 4/65 = 6.2:
    # the 85 are left out of the 65, so 150 is not what each is a share of.
    rows = [*OTHERS, ("Result",), ("- Positive", ["61 (93.9)"]), ("- Negative", ["4 (6.2)"]), ("- Pending", ["85 (56.7)"])]
    got = declared(CASES, rows)
    assert all(d.rule != "n-percent-complete" for d in got.values() if d)
    assert outcomes(CASES, rows)["Positive/1"] == "unusual_rounding"


# --- Small percentages printed without a sign -------------------------------------------------
#
# Under "n (%)" a bare value below 1 could be a proportion (#66). The count
# beside it can settle that: it is read as a percentage if count/d prints it
# for a denominator rule 1 accepts, and as a proportion count/d never does.

@pytest.mark.parametrize("cell, outcome", [
    ("1 (0.7)", "feasible"),  # 1/150 = 0.67%; as a proportion 1/1 = 1.0 and 1/2 = 0.5, never 0.7
    ("2 (0.1)", "input-error"),  # 2/20 = 0.1; as a percentage it needs 1,334 or more
    ("1 (0.5)", "input-error"),  # 1/2 = 0.5; as a percentage it needs 182 or more
    ("3 (0.7)", "input-error"),  # 3/4 = 0.75, an exact half, or truncated; 3/d = 0.7% needs 400 or more
    ("1 (0.9)", "feasible"),  # 1/111 = 0.90%, 39 missing; 1/1 is 1.0
    ("5 (0.9)", "input-error"),  # neither: 5/5 = 1.0, 5/6 = 0.83; 5/527 = 0.95%
    ("0 (0.0)", "feasible"),  # 0 on either scale: 0/150 = 0 = 0.0%
    ("0 (0.4)", "input-error"),  # no share of 0 is 0.4 on either
    ("5 (0.0)", "input-error"),  # 5/d is 0.0 on neither
    ("1 (0.7%)", "feasible"),  # its own sign, as ever
    ("2 (1)", "feasible"),  # 2/150 = 1.3%: a proportion of 1 would be all 150
    ("9 (1)", "infeasible"),  # 9/150 = 6%
    ("150 (1)", "input-error"),  # everyone, or 1%
])
def test_a_small_percentage_is_read_as_one_if_only_that_is_possible(cell, outcome):
    assert outcomes(CASES, [*OTHERS, ("Rare", [cell])])["Rare/1"] == outcome


def test_a_small_value_that_may_be_a_proportion_rounded_twice_is_not_read_as_a_percentage():
    # 5/1,087 = 0.46%, but 5/11 = .45455 -> .455 -> .46 too (5/10 = .50).
    rows = [("Fever", ["480 (40.0)"]), ("Cough", ["600 (50.0)"]), ("Rare", ["5 (0.46)"])]
    assert outcomes(["Cases (n = 1200), n (%)"], rows)["Rare/1"] == "input-error"


def test_a_small_percentage_may_be_of_the_row_total_or_the_whole_sample():
    # 1/200 = 0.50% (0.45 to 0.55: 182 to 222); in 150 + 50 = 200. But 1/2 =
    # 0.5 too. 1 (0.4): 223 to 285, 1/250 = 0.4%, and no 1/d is 0.4 (1/2, 1/3).
    two = ["Cases (n = 150), n (%)", "Controls (n = 100), n (%)"]
    rows = [("Fever", ["60 (40.0)", "25 (25.0)"]), ("Cough", ["75 (50.0)", "50 (50.0)"]), ("Rare", ["1 (0.4)", "3 (3.0)"])]
    assert outcomes(two, rows)["Rare/1"] == "feasible"
    assert outcomes(CASES, [*OTHERS, ("Rare", ["1 (0.4)"])])["Rare/1"] == "input-error"
    # The other group's count is not known, so neither is the row total.
    assert outcomes(two, [*rows[:2], ("Rare", ["1 (0.7)", "–"])])["Rare/1"] == "input-error"


def test_a_small_percentage_counts_among_its_variables_categories():
    # 1 + 44 + 105 = 150: rule 2 holds for all three, and 1/150 is not 0.9%.
    rows = [*OTHERS, ("Stage",), ("- I", ["1 (0.7)"]), ("- II", ["44 (29.3)"]), ("- III", ["105 (70.0)"])]
    assert {d.rule for k, d in declared(CASES, rows).items() if k[0] == "I"} == {"n-percent-complete"}
    rows[-3] = ("- I", ["1 (0.9)"])
    assert outcomes(CASES, rows)["I/1"] == "infeasible"


def test_an_empty_category_counts_among_its_variables_categories():
    # 0 + 45 + 105 = 150: nobody is missing, so 45/150 = 30.0% is the only
    # share, and 45 (31.2), which is 45/144, no longer fits.
    rows = [*OTHERS, ("Stage",), ("- I", ["0 (0.0)"]), ("- II", ["45 (30.0)"]), ("- III", ["105 (70.0)"])]
    assert {d.rule for k, d in declared(CASES, rows).items() if k[0] == "I"} == {"n-percent-complete"}
    rows[-2] = ("- II", ["45 (31.2)"])
    assert outcomes(CASES, rows)["II/1"] == "infeasible"


# --- Count and percentage in separate columns --------------------------------------------------

def apart(rows, heads=("n", "%"), label=True, n="150", caption="Characteristics."):
    """The outcome per row label of a table whose one group prints each
    count and its percentage in two cells, under `heads`."""
    body = "".join(f"<tr><td>{name}</td><td>{a}</td><td>{b}</td></tr>" for name, a, b in rows)
    xml = (f"<article><body><sec id='s1'><table-wrap id='t1'><caption><p>{caption}</p></caption><table><thead>"
           f"<tr><th rowspan='2'>Characteristic</th><th colspan='2'>Cases (n = {n})</th></tr>"
           f"<tr><th>{heads[0]}</th><th>{heads[1]}</th></tr></thead><tbody>{body}</tbody></table></table-wrap></sec></body></article>")

    def at(text, row, col):
        return {"text": text, "source": {"kind": "cell", "table": "t1", "row": row, "col": col}}
    table = {"id": "f1", "table": "t1", "label": [at(heads[1], 1, 2)] if label else [],
             "groups": [{"n": [at(n, 0, 1)], "count_col": 1, "percentage_col": 2}],
             "variables": [{"name": [at(name, r, 0)], "rows": [r]} for r, (name, *_) in enumerate(rows, 2)]}
    record = PaperRecord.model_validate({"document": "p.xml", "comparisons": [], "frequency_tables": [table]})
    run = run_paper("p", record, parse_jats(xml.encode(), source="p.xml"))
    assert not run.record.failures and not run.input_errors
    label_of = {f"f1[{r},1]": name for r, (name, *_) in enumerate(rows, 2)}
    return {label_of[u.item]: u.not_declared.blocker for u in run.mapped.unmapped} | {
        label_of[c.item]: o.result.tier.value for c, o in run.outcomes}


APART = [("Fever", "60", "40.0"), ("Cough", "75", "50.0"), ("Diabetes", "45", "29.0")]


def test_count_and_percentage_in_separate_columns():
    # As in one cell: 60/150 = 40.0%, 75/150 = 50.0%, and 45 (29.0) needs 155.
    expected = {"Fever": "feasible", "Cough": "feasible", "Diabetes": "infeasible"}
    assert apart(APART) == expected
    assert apart(APART, heads=("No.", "Percent")) == expected
    assert apart([(a, b, f"({c}%)") for a, b, c in APART]) == expected


@pytest.mark.parametrize("heads", [("Mean", "%"), ("n", "% change"), ("n", "Weighted %"), ("Score", "%")])
def test_separate_columns_must_be_headed_n_and_percent(heads):
    assert set(apart(APART, heads=heads).values()) == {"no-n-percent"}


def test_separate_columns_without_a_label_or_with_more_in_a_cell():
    assert set(apart(APART, label=False).values()) == {"no-n-percent"}
    assert apart([*APART[:2], ("Diabetes", "45", "29.0 *")])["Diabetes"] == "cell-format"
    assert apart([*APART[:2], ("Diabetes", "45 *", "29.0")])["Diabetes"] == "cell-format"


# --- Blockers: the group's n -----------------------------------------------------------------

def test_no_group_n():
    assert outcomes(["Cases, n (%)"], [FEVER, ("Asthma", ["45 (30.0)"])]) == {"Fever/1": "no-group-n",
                                                                            "Asthma/1": "no-group-n"}


def test_another_columns_n_is_refused():
    def edit(table):
        table["groups"][0]["n"] = table["groups"][1]["n"]
    two = ["Cases (n = 150), n (%)", "Controls (n = 100), n (%)"]
    rows = [("Fever", ["60 (40.0)", "25 (25.0)"]), ("Diabetes", ["45 (30.0)", "30 (30.0)"])]
    assert outcomes(two, rows, edit=edit)["Diabetes/1"] == "n-of-other-column"


def test_an_n_printed_nearer_the_cell_goes_before_the_columns():
    # The heading's 210 lesions, not the column's 150, honest at 45/210.
    rows = [FEVER, ("Asthma", ["45 (30.0)"]), ("Findings (n = 210)",), ("- Calcified", ["45 (21.4)"]),
            ("Contrast (n = 180)", ["45 (25.0)"])]
    got = outcomes(CASES, rows)
    assert got["Calcified/1"] == got["Contrast (n = 180)/1"] == "n-of-other-column"
    assert got["Asthma/1"] == "feasible"


def test_a_count_above_n():
    assert outcomes(CASES, [FEVER, ("Asthma", ["45 (30.0)"]), ("Visits", ["160 (76.2)"])])["Visits/1"] == "count-above-n"


# --- Blockers: another unit than participants -------------------------------------------------

def test_no_other_row_of_the_column_fits_n():
    # A table of 210 lesions under the number of patients.
    rows = [("Solid", ["120 (57.1)"]), ("Calcified", ["45 (21.4)"])]
    assert outcomes(CASES, rows) == {"Solid/1": "n-not-confirmed", "Calcified/1": "n-not-confirmed"}
    # One row alone has nothing to confirm n with.
    assert outcomes(CASES, [("Diabetes", ["45 (29.0)"])]) == {"Diabetes/1": "n-not-confirmed"}


def test_small_counts_in_whole_percents_confirm_nothing():
    # 155 eyes of 150 patients, honest: 3/155 = 1.94% and 3/150 = 2% both
    # print as 2, so the small row fits 150 by chance; 45/155 = 29.0%.
    assert outcomes(CASES, [("Rare", ["3 (2)"]), ("Common", ["45 (29)"])])["Common/1"] == "n-not-confirmed"
    # 119/150 = 79.33% prints as 79 for 149 to 151; 120 (80) for 150 to 150.
    assert outcomes(CASES, [("Rare", ["3 (2)"]), ("Frequent", ["119 (79)"]), ("Common", ["45 (29)"])]
                    )["Common/1"] == "n-not-confirmed"
    assert outcomes(CASES, [("Frequent", ["120 (80)"]), ("Common", ["45 (29)"])])["Common/1"] == "infeasible"


def test_a_row_or_heading_named_for_another_unit():
    rows = [FEVER, ("Asthma", ["45 (30.0)"]), ("Solid lesion", ["45 (29.0)"]), ("Nodule features",),
            ("- Calcified", ["45 (29.0)"])]
    got = outcomes(CASES, rows)
    assert got["Solid lesion/1"] == got["Calcified/1"] == "other-unit"
    # The column itself counts eyes: then the n is of eyes.
    assert outcomes(["Eyes (n = 150), n (%)"], [FEVER, ("Asthma", ["45 (30.0)"]), ("Dry eye", ["45 (29.0)"])]
                    )["Dry eye/1"] == "infeasible"


def test_a_variable_split_over_more_than_the_participants():
    # 210 findings in 150 patients, no word saying so: 120, 60 and 30 of 210.
    rows = [FEVER, ("Asthma", ["45 (30.0)"]), ("Site",), ("- Left", ["120 (57.1)"]), ("- Right", ["60 (28.6)"]),
            ("- Both", ["30 (14.3)"])]
    got = outcomes(CASES, rows)
    assert {got[f"{k}/1"] for k in ("Left", "Right", "Both")} == {"other-denominator"}
    # Only two of the sites listed (160, of 210; 135 of 210): the counts add up
    # to more than n, or both percentages are of the same 210.
    for left, right in (("120 (57.1)", "40 (19.0)"), ("90 (42.9)", "45 (21.4)")):
        got = outcomes(CASES, [*rows[:3], ("- Left", [left]), ("- Right", [right])])
        assert {got["Left/1"], got["Right/1"]} == {"other-denominator"}
    # Several answers per patient, each of the 150: honest and tested.
    rows = [FEVER, ("Symptoms",), ("- Cough", ["120 (80.0)"]), ("- Pain", ["90 (60.0)"])]
    assert set(outcomes(CASES, rows).values()) == {"feasible"}


# --- Blockers: what the percentages are of, and weights ----------------------------------------

@pytest.mark.parametrize("note, outcome", [
    ("Percentages are based on the number of lesions.", "other-denominator"),
    ("Row percentages are shown.", "other-denominator"),
    ("Percentages are based on patients with available data.", "infeasible"),
    ("Percentages may not add up to 100 because of rounding.", "infeasible"),
    ("Percentages are weighted to the population.", "weighted"),
    ("Missing values were imputed.", "weighted"),
    ("P values were adjusted for age.", "infeasible"),
])
def test_a_note_about_the_percentages(note, outcome):
    assert outcomes(CASES, [FEVER, ("Diabetes", ["45 (29.0)"])], footnotes=(note,))["Diabetes/1"] == outcome


def test_weighted_images_are_no_weights():
    rows = [FEVER, ("T2-weighted signal", ["45 (30.0)"]), ("Weighted prevalence", ["45 (29.0)"])]
    got = outcomes(CASES, rows)
    assert (got["T2-weighted signal/1"], got["Weighted prevalence/1"]) == ("feasible", "weighted")


def test_another_columns_count_or_n_not_known():
    two = ["Cases (n = 150), n (%)", "Controls (n = 200), n (%)"]
    rows = [("Fever", ["60 (40.0)", "50 (25.0)"]), ("Diabetes", ["45 (29.0)", "–"])]
    assert outcomes(two, rows)["Diabetes/1"] == "total-unknown"
    two = ["Cases (n = 150), n (%)", "Controls, n (%)"]
    rows = [("Fever", ["60 (40.0)", "50 (25.0)"]), ("Diabetes", ["45 (29.0)", "50 (25.0)"])]
    assert outcomes(two, rows)["Diabetes/1"] == "total-unknown"


# --- Places that differ -----------------------------------------------------------------------

def test_every_n_printed_for_a_group_must_be_declared():
    # The text says 150 cases, then 144: 60/144 is 41.7%, so no row shows that
    # the percentages are of 144.
    def edit(table):
        table["groups"][0]["n"] = [{"text": n, "source": {"kind": "text", "paragraph": "r1"}} for n in ("150", "144")]
    got = outcomes(["Cases, n (%)"], [*OTHERS, ("Diabetes", ["45 (29.0)"])], text="Of 150 cases, 144 had an MRI.", edit=edit)
    assert set(got.values()) == {"n-not-confirmed"}


def test_every_blocker_is_named_in_a_unit_and_known():
    record, document = paper(CASES, [("Diabetes", ["45 (29.0)"])])
    (u,) = map_record(verify(record, document)).units
    assert isinstance(u, Unmapped) and u.reason == "not-declared"
    assert u.not_declared.rule == "n-percent" and u.not_declared.blocker in BLOCKERS
    assert "none fits 150" in u.detail
    assert not isinstance(u, Call)


# --- Property: an honest table never flags ----------------------------------------------------
# Whole Table 1s through the pipeline: one to three groups, perhaps a total
# column; each variable's percentages of its group, of the group without its
# missing, of the row, of the whole sample, or (named by no word) of some
# larger number of findings; a "missing" category or not.

def honest_table(rng):
    sizes = [rng.randint(5, 300) for _ in range(rng.randint(1, 3))]
    total = len(sizes) > 1 and rng.random() < .5
    decimals, mode = rng.choice([0, 1, 1, 2]), rng.choice([ROUND_HALF_UP, ROUND_HALF_EVEN])

    def pair(k, of):
        return f"{k} ({round_fraction(Fraction(100 * k, of), decimals, mode)}{sign})" if of else "–"

    sign = rng.choice(["", "%"])
    rows, base = [], rng.choice(["group", "group", "group", "row", "whole"])
    for v in range(rng.randint(2, 6)):
        categories = rng.choice([1, 2, 2, 3])
        kind = rng.choice([base, base, "missing"])
        findings = categories > 1 and rng.random() < .15
        pools = [rng.randint(n + 1, 2 * n) if findings else n for n in sizes]
        missing = [rng.randint(0, n // 10) if kind == "missing" else 0 for n in sizes]
        split = []
        for n, m in zip(pools, missing):
            cuts = sorted(rng.randint(0, n - m) for _ in range(categories - 1))
            split.append([b - a for a, b in zip([0, *cuts], [*cuts, n - m])] if categories > 1
                         else [rng.randint(0, n - m)])
        named = kind == "missing" and categories > 1 and rng.random() < .5
        if named:
            for parts, m in zip(split, missing):
                parts.append(m)
        if total:
            split.append([sum(ks) for ks in zip(*split)])
            pools, missing = [*pools, sum(pools)], [*missing, sum(missing)]
        if categories > 1:
            rows.append((f"Variable {v}",))
        whole = pools[-1] if total else sum(pools)
        for i in range(len(split[0])):
            row = [parts[i] for parts in split]
            of_row = row[-1] if total else sum(row)
            cells = [pair(k, {"row": of_row, "whole": whole}.get(kind, n - m))
                     for k, n, m in zip(row, pools, missing)]
            left_out = named and i == len(split[0]) - 1
            label = rng.choice(["Unknown", "Other"]) if left_out else f"Level {i}"
            rows.append((f"- {label} {v}" if categories > 1 else f"Item {v}", cells))
    columns = [f"G{k} (n = {n}), n (%)" for k, n in enumerate([*sizes, *([sum(sizes)] if total else [])])]
    return columns, rows


def test_property_an_honest_table_never_flags():
    rng = random.Random(20261223)
    ran = 0
    for _ in range(300):
        columns, rows = honest_table(rng)
        got = outcomes(columns, rows)
        assert "infeasible" not in got.values(), (columns, rows, got)
        assert "unusual_rounding" not in got.values(), (columns, rows, got)
        ran += sum(v == "feasible" for v in got.values())
    assert ran > 2000  # the rule does declare most honest rows


def test_a_wrong_count_in_an_honest_table_is_found():
    # The same tables with one variable's count raised by a tenth of its n:
    # the check keeps its power behind the rule's guards.
    rng = random.Random(7)
    flagged = tried = 0
    for _ in range(200):
        n = rng.randint(40, 300)
        ks = [rng.randint(n // 5, n // 2) for _ in range(5)]
        rows = [(f"Item {i}", [f"{k} ({round_fraction(Fraction(100 * k, n), 1, ROUND_HALF_UP)})"]) for i, k in enumerate(ks)]
        k = ks[0] + n // 10
        rows[0] = ("Item 0", [rows[0][1][0].replace(str(ks[0]), str(k), 1)])
        got = outcomes([f"Cases (n = {n}), n (%)"], rows)
        tried += 1
        flagged += got["Item 0/1"] == "infeasible"
    assert flagged > .9 * tried


def test_a_row_of_shoulders_under_a_number_of_patients():
    # Found in review (2026-12-31): 80 of 165 shoulders, under n = 150 patients.
    got = outcomes(CASES, [FEVER, ("Asthma", ["45 (30.0)"]), ("Shoulders with a tear", ["80 (48.5)"])])
    assert got["Shoulders with a tear/1"] == "other-unit"
