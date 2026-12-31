"""The rules for Table 1 summaries (issue #49; src/dtacheck/pipeline/summary_rules.py):
rule 3, `stated-limits` (a stated range or age limit, for `sd-or-se` and
`summary-order`), and rule 4, `integer-items` (a score of items each scored
in whole numbers, for `grim` and `grimmer`).

Seen through the runner: an invented paper is written as JATS (a methods
paragraph and one Table 1), with the record a faithful extractor would make
of it (`paper`); each check on a summary gives its tier, or the blocker's
code.
"""

import random
import re
from decimal import ROUND_HALF_UP
from fractions import Fraction
from html import escape

import pytest

from dtacheck.adapters.jats import parse_jats
from dtacheck.pipeline.runner import run_paper, summarise
from dtacheck.schema.record import PaperRecord
from rounding import round_fraction

N = re.compile(r"n = (\d+)")
MEAN_SD = re.compile(r"(-?[\d.]+%?)(?: (?:\(|± )([\d.]+)\)?)?")
RANGE = re.compile(r"([\d.]+)–([\d.]+)")


def paper(rows, methods="", limits=(), scoring=(), columns=("Cases (n = 50)",), caption="Characteristics.",
          footnotes=(), edit=None):
    """The document and record of a paper with one Table 1. `rows`: (label,
    cells); a label with "range" prints a minimum and maximum, any other a
    mean, perhaps with its SD; no cells: a heading. A column or cell headed
    "n" holds sizes. Rows of one variable (the label up to its first comma)
    and column are one summary, "<variable>/<column>". `limits`,
    `scoring`: the words quoted from the methods, for every summary."""
    summaries, body = {}, []

    def at(text, row, col):
        return {"text": text, "source": {"kind": "cell", "table": "t1", "row": row, "col": col}}

    def quotes(words):
        return [{"text": w, "source": {"kind": "text", "paragraph": "m1"}} for w in words]

    for r, (label, *rest) in enumerate(rows, 1):
        cells = rest[0] if rest else [""] * len(columns)
        body.append("<tr>" + "".join(f"<td>{escape(t)}</td>" for t in (label, *cells)) + "</tr>")
        sizes = [c for c, h in enumerate(columns, 1) if h == "n"]
        for c, cell in enumerate(cells, 1):
            if c in sizes or not rest:
                continue
            name = label.split(",")[0]
            s = summaries.setdefault(f"{name}/{c}", {
                "id": f"{name}/{c}", "variable": [], "limits": quotes(limits), "scoring": quotes(scoring), "n": [],
                "qualifiers": [{"kind": "subgroup", "value": [at(columns[c - 1].split(" (")[0], 0, c)]}]})
            s["variable"].append(at(name, r, 0))
            own = [at(cells[k - 1], r, k) for k in sizes if k < c][-1:] or (
                [at(m[1], r, c)] if (m := N.search(cell)) else [at(m[1], r, 0)] if (m := N.search(label)) else [])
            head = [at(m[1], 0, c)] if (m := N.search(columns[c - 1])) else []
            s["n"] = s["n"] or own or head
            if "range" in label:
                m = RANGE.search(cell)
                s["minimum"], s["maximum"] = [at(m[1], r, c)], [at(m[2], r, c)]
            elif m := MEAN_SD.match(cell):
                s["mean"] = [at(m[1], r, c)]
                if m[2]:
                    s["sd"] = [at(m[2], r, c)]
    if edit:
        edit(summaries)
    head = "".join(f"<th>{escape(t)}</th>" for t in ("Characteristic", *columns))
    notes = "".join(f'<fn id="fn{k}"><p>{escape(t)}</p></fn>' for k, t in enumerate(footnotes, 1))
    xml = (f'<article><front><article-meta><article-id pub-id-type="pmcid">P1</article-id></article-meta></front>'
           f'<body><sec id="s1"><p id="m1">{escape(methods) or "Methods."}</p><table-wrap id="t1"><caption>'
           f"<p>{escape(caption)}</p></caption><table><thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody>"
           f"</table><table-wrap-foot>{notes}</table-wrap-foot></table-wrap></sec></body></article>")
    return (PaperRecord.model_validate({"document": "P1", "comparisons": [], "summaries": list(summaries.values())}),
            parse_jats(xml.encode()))


def run(rows, methods="", **kw):
    record, document = paper(rows, methods, **kw)
    result = run_paper("p", record, document)
    assert not result.record.failures
    return result


def outcomes(rows, methods="", check="sd-or-se", **kw):
    """{summary id: the check's tier, or what stopped it}."""
    r = run(rows, methods, **kw)
    out = {u.item: u.not_declared.blocker if u.not_declared else u.reason for u in r.mapped.unmapped if u.check == check}
    out.update({c.item: "input-error" for c, _ in r.input_errors if c.check == check})
    out.update({c.item: o.result.tier.value for c, o in r.outcomes if c.check == check})
    return out


SCALE = "The symptom score ranges from 0 to 20."
SCALE_Q = ("ranges from 0 to 20",)
AGED = "Patients aged 18 or older were eligible."
AGED_Q = ("aged 18 or older",)


def spread(cell="4.0 (12.0)", methods=SCALE, limits=SCALE_Q, label="Symptom score, mean (SD)", **kw):
    (got,) = outcomes([(label, [cell])], methods, limits=limits, **kw).values()
    return got


def age(printed="16–70", methods=AGED, limits=AGED_Q, label="Age, years, range", **kw):
    """summary-order's tier for a range of ages, and the inputs a rule gave it."""
    r = run([(label, [printed])], methods, limits=limits, **kw)
    ((call, outcome),) = [(c, o) for c, o in r.outcomes if c.check == "summary-order"]
    given = {k: v for k, v in call.values.items() if k.endswith("_bound")}
    assert call.declaration_source == ("rule" if given else "none")
    return outcome.result.tier.value, given


# --- Rule 3: the agreed examples -------------------------------------------------------------

def test_a_stated_scale_bounds_the_sd():
    # n = 50 in [0, 20] with mean 4.0: the variance is at most about
    # 4 x 16 x 50/49 = 65.3, an SD of 8.08 (8.13 at a mean of 4.05). 12.0 is
    # above it, 6.0 below.
    assert spread("4.0 (12.0)") == "infeasible"
    assert spread("4.0 (6.0)") == "feasible"


def test_the_result_names_the_rule_and_its_places():
    r = run([("Symptom score, mean (SD)", ["4.0 (12.0)"])], SCALE, limits=SCALE_Q)
    (result,) = [x for x in r.to_json()["results"] if x["check"] == "sd-or-se"]
    assert result["declaration_source"] == "rule"
    assert result["declaration"] == {"rule": "stated-limits", "places": {"limits": ["m1"], "SD stated": ["t1[1,1]"]}}
    (call,) = [c for c in r.mapped.calls if c.check == "sd-or-se"]
    assert call.values == {"mean": "4.0", "spread": "12.0", "n": 50, "labelled": "sd", "lower_bound": "0",
                           "upper_bound": "20", "bounds": "stated"}


def test_an_age_limit_bounds_the_minimum():
    assert age("16–70") == ("infeasible", {"lower_bound": "18"})
    assert age("18–70") == ("feasible", {"lower_bound": "18"})


def test_an_upper_age_limit_includes_the_whole_year():
    # "Aged 18 to 75" includes someone aged 75.8.
    text, quote = "Patients aged 18 to 75 years were eligible.", ("aged 18 to 75 years",)
    assert age("19.0–75.8", text, quote) == ("feasible", {"lower_bound": "18", "upper_bound": "76"})
    assert age("19–76", text, quote)[0] == "feasible"  # 75.8 printed whole
    assert age("19–77", text, quote)[0] == "infeasible"
    # sd-or-se takes the same limits: within [18, 76], mean 47, the SD is at most about 29.3.
    assert spread("47.0 (31.0)", text, quote, label="Age, years, mean (SD)") == "infeasible"
    assert spread("47.0 (29.0)", text, quote, label="Age, years, mean (SD)") == "feasible"


def test_a_strict_limit_is_taken_as_the_inclusive_one():
    assert age("18–70", "Patients older than 18 years of age were eligible.", ("older than 18 years of age",)) == (
        "feasible", {"lower_bound": "18"})
    assert age("20–75.5", "Patients aged under 75 were eligible.", ("aged under 75",)) == (
        "feasible", {"upper_bound": "76"})


def test_one_limit_is_not_enough_for_an_sd():
    assert spread("47.0 (31.0)", AGED, AGED_Q, label="Age, years, mean (SD)") == "one-limit"


# --- The words -------------------------------------------------------------------------------

@pytest.mark.parametrize("text, quote", [
    ("Symptom scores range from 0 to 20.", "range from 0 to 20"),
    ("The total symptom score (SS) ranges from 0 (none) to 20 (worst).", "ranges from 0 (none) to 20"),
    ("We used the symptom score (possible range 0–20).", "possible range 0–20"),
    ("The possible range of the symptom score is 0 to 20.", "possible range of the symptom score is 0 to 20"),
    ("Scores on the symptom score range from 0 to 20.", "range from 0 to 20"),
    ("The 10-item symptom score can range from 0 to 20.", "can range from 0 to 20"),
    ("The symptom score ranges from 0 to 20, with higher scores indicating more severe disease.", "ranges from 0 to 20"),
    ("The pain index ranges from 0 to 10 and the symptom score ranges from 0 to 20.", "ranges from 0 to 20"),
])
def test_a_possible_range(text, quote):
    assert spread(methods=text, limits=(quote,)) == "infeasible"


@pytest.mark.parametrize("text, quote, blocker", [
    ("Symptom scores ranged from 0 to 10.", "ranged from 0 to 10", "observed-range"),
    ("In our sample the symptom score ranges from 0 to 10.", "ranges from 0 to 10", "observed-range"),
    ("In controls, the symptom score ranges from 0 to 10.", "ranges from 0 to 10", "one-group"),
    ("Each item is scored 0–3.", "scored 0–3", "no-pattern"),
    ("Each item of the symptom score ranges from 0 to 3.", "ranges from 0 to 3", "per-item"),
    ("The pain subscale of the symptom score ranges from 0 to 5.", "ranges from 0 to 5", "per-item"),
    ("Disease is mild when the symptom score ranges from 0 to 4.", "ranges from 0 to 4", "per-item"),
    ("The symptom score ranges from 0 to 4 in mild disease.", "ranges from 0 to 4", "per-item"),
    ("The pain index ranges from 0 to 10.", "ranges from 0 to 10", "not-named"),
    ("The pain part of the symptom score ranges from 0 to 5.", "ranges from 0 to 5", "not-named"),
    ("Patients completed the symptom score and the pain index, which ranges from 0 to 10.", "ranges from 0 to 10",
     "not-named"),
    ("The WOMAC symptom score ranges from 0 to 8.", "ranges from 0 to 8", "not-named"),
    ("The pain index and the symptom score range from 0 to 10 and from 0 to 20, respectively.",
     "range from 0 to 10", "several-limits"),
    ("The symptom score ranges from 0 to 10 cm.", "ranges from 0 to 10", "other-scale"),
])
def test_words_that_give_no_range(text, quote, blocker):
    assert spread(methods=text, limits=(quote,)) == blocker


def test_no_place_stated():
    assert spread(limits=()) == "not-stated"


@pytest.mark.parametrize("label, blocker", [
    ("Symptom score change, mean (SD)", "weighted"), ("Symptom z-score, mean (SD)", "weighted"),
    ("Symptom score at 6 months, mean (SD)", "not-named"), ("Pain, mean (SD)", "not-named"), ("Adjusted symptom score, mean (SD)", "weighted"),
    ("Symptom score (%), mean (SD)", "other-scale"), ("Score, mean (SD)", "not-named"),
])
def test_the_row_must_be_the_same_variable(label, blocker):
    assert spread(label=label) == blocker


def test_a_change_from_baseline_in_the_header_is_another_variable():
    assert spread("-4.0 (12.0)", columns=("Change from baseline (n = 50)",)) == "weighted"


@pytest.mark.parametrize("text, quote", [
    ("Controls were aged 18 or older.", "aged 18 or older"),
    ("Eligible were women aged 50 or older and men aged 60 or older.", "aged 50 or older"),
    ("We included 150 patients, of whom 40 were aged 65 or older.", "aged 65 or older"),
    ("Sensitivity was higher in patients aged 65 or older.", "aged 65 or older"),
    ("Patients aged 75 or older were excluded.", "aged 75 or older"),
    ("The included patients were aged 23 to 45 years.", "aged 23 to 45 years"),
    ("We included 150 patients aged 23 to 45 years.", "aged 23 to 45 years"),
    ("Smokers aged 50 or older or aged 40 with a family history were eligible.", "aged 50 or older"),
    ("Patients aged 18 months or older were eligible.", "aged 18 months or older"),
    ("Patients aged 6 to 12 months were eligible.", "aged 6 to 12"),
    ("Patients aged 6 months to 17 years were eligible.", "aged 6 months to 17 years"),
    ("Included patients had a mean age of 18 to 75 years.", "age of 18 to 75 years"),
    ("The age range of the included patients was 20 to 75 years old.", "20 to 75 years old"),
    ("Included patients had a cough for 18 years or older.", "18 years or older"),
    ("Patients seen between 2 and 5 years after surgery were eligible.", "between 2 and 5 years"),
    ("Patients with onset when aged 40 or older were eligible; age at diagnosis was recorded.", "aged 40 or older"),
])
def test_age_words_that_are_no_limit_for_everyone(text, quote):
    # The undeclared call still runs: an underived limit never stops it.
    assert age("16–80", text, (quote,)) == ("feasible", {})


@pytest.mark.parametrize("text, quote", [
    ("Inclusion criteria were age ≥ 18 years and a cough.", "age ≥ 18 years"),
    ("Eligible participants were adults (≥18 years old) with a cough.", "≥18 years old"),
    ("Patients were eligible if they were aged 18 years and above.", "aged 18 years and above"),
    ("Patients aged at least 18 years were invited.", "aged at least 18 years"),
    ("Consecutive patients aged 18–95 years were enrolled.", "aged 18–95 years"),
    ("Patients between 18 and 95 years of age were recruited.", "between 18 and 95 years of age"),
])
def test_age_limits_for_everyone(text, quote):
    tier, limits = age("16–80", text, (quote,))
    assert (tier, limits["lower_bound"]) == ("infeasible", "18")


def test_the_rows_own_range_rounded_is_no_limit():
    # Honest: ages 19.8 to 75.3 seen, told as "20-75" in the text.
    text, quote = "We included patients aged 20–75 years.", ("aged 20–75 years",)
    assert age("19.8–75.3", text, quote) == ("feasible", {})
    assert age("19.8–60.1", text, quote) == ("feasible", {})  # one group; the oldest is in another
    assert age("18.8–75.3", text, quote)[0] == "infeasible"
    # The youngest is 19.45, told as 19.5 and then as 20.
    assert age("19.45–75.31", text, quote) == ("feasible", {})
    assert age("19.44–75.31", text, quote)[0] == "infeasible"


def test_patients_are_one_group_where_there_are_healthy_controls():
    two = {"columns": ("Patients (n = 50)", "Healthy controls (n = 40)")}
    r = run([("Age, years, range", ["19–70", "16–60"])], AGED, limits=AGED_Q, **two)
    assert all(c.declared is None for c in r.mapped.calls)
    everyone = AGED.replace("Patients", "Participants")
    assert outcomes([("Age, years, range", ["19–70", "16–60"])], everyone, "summary-order", limits=AGED_Q, **two) == {
        "Age/1": "feasible", "Age/2": "infeasible"}


def test_a_row_in_another_unit():
    assert age("30–300", "Patients aged 18 to 75 years were eligible.", ("aged 18 to 75 years",),
               label="Age, months, range") == ("feasible", {})
    # The unit in the header or a note.
    for kw in ({"columns": ("Months (n = 50)",)}, {"footnotes": ("Age is given in months.",)}):
        assert age("10–300", "Patients aged 18 to 75 years were eligible.", ("aged 18 to 75 years",),
                   label="Age, range", **kw) == ("feasible", {})
    assert age("10–70", label="Age at diagnosis, years, range") == ("feasible", {})


def test_places_that_state_different_limits():
    text = "Patients aged 18 or older were eligible. Patients aged 21 or older were recruited."
    assert age("16–70", text, ("aged 18 or older", "aged 21 or older")) == ("feasible", {})
    # The same, or one end each, are no conflict.
    text = "Patients aged 18 or older were eligible. Patients aged under 75 were recruited."
    assert age("19–80", text, ("aged 18 or older", "aged under 75")) == (
        "infeasible", {"lower_bound": "18", "upper_bound": "76"})


# --- The spread's label ----------------------------------------------------------------------

@pytest.mark.parametrize("label, kw, outcome", [
    ("Symptom score, mean ± SD", {}, "infeasible"),
    ("Symptom score", {"caption": "Values are mean (standard deviation)."}, "infeasible"),
    ("Symptom score", {}, "no-sd-label"),
    ("Symptom score, mean (SE)", {}, "no-sd-label"),
    ("Symptom score, mean (SE)", {"caption": "Values are mean (SD) unless stated."}, "no-sd-label"),
])
def test_the_spread_must_be_labelled_sd(label, kw, outcome):
    assert spread(label=label, **kw) == outcome


# --- Counting --------------------------------------------------------------------------------

def test_the_corpus_summary_counts_the_rule():
    r = run([("Symptom score, mean (SD)", ["4.0 (12.0)"]), ("Pain, mean (SD)", ["4.0 (1.0)"]),
             ("Symptom score, range", ["0–24"])], SCALE, limits=SCALE_Q)
    checks = summarise([r], [])["checks"]
    one = {"papers": 1, "summaries": 1, "calls": 1}
    assert checks["sd-or-se"]["rules"] == {"stated-limits": one}
    assert checks["sd-or-se"]["not_declared_by"] == {"not-named": one}
    assert checks["sd-or-se"]["flags"] == one
    order = checks["summary-order"]
    assert (order["declaration_source"], order["rules"], order["flags"]) == ("none or rule", {"stated-limits": one}, one)


# --- Property: honest data never flag --------------------------------------------------------

def test_property_honest_scores_and_ages_never_flag():
    rng = random.Random(20261223)
    ran = 0
    for _ in range(400):
        lo = rng.randint(0, 40)
        hi = lo + rng.randint(5, 60)
        n, d = rng.randint(2, 60), rng.choice([0, 1, 2])
        aged = rng.random() < .5
        top = hi + 1 if aged else hi  # someone aged hi may be hi + 0.99
        draw = [rng.choice([lo, top - .01 if aged else top, rng.uniform(lo, top - .01)]) for _ in range(n)]
        mean = sum(draw) / n
        sd = (sum((x - mean) ** 2 for x in draw) / (n - 1)) ** .5
        name = "Age, years" if aged else "Symptom score"
        text, quote = ((f"Patients aged {lo} to {hi} years were eligible.", f"aged {lo} to {hi} years") if aged
                       else (f"The symptom score ranges from {lo} to {hi}.", f"ranges from {lo} to {hi}"))
        rows = [(f"{name}, mean (SD)", [f"{mean:.{d}f} ({sd:.{d}f})"]),
                (f"{name}, range", [f"{min(draw):.{d}f}–{max(draw):.{d}f}"])]
        r = run(rows, text, limits=(quote,), columns=(f"Cases (n = {n})",))
        assert all(o.result.tier.value == "feasible" for _, o in r.outcomes), (rows, text)
        ran += sum(c.declared is not None for c, _ in r.outcomes)
    assert ran == 800  # both checks, every time


# --- Rule 4: whole-number items, with n in the row --------------------------------------------

SUM = "The symptom score is the sum of 10 items, each scored 0–3."
SUM_Q = ("10 items, each scored 0–3",)
OWN_N = ("n", "Cases")  # the size in a column of its own


def score(mean="3.51", n="28", methods=SUM, scoring=SUM_Q, label="Symptom score, mean", check="grim", **kw):
    (got,) = outcomes([(label, [n, mean])], methods, check, scoring=scoring, columns=OWN_N, **kw).values()
    return got


def items(methods, quote="10 items, each scored 0–3", **kw):
    """The number of items in the grim call made, else what stopped it."""
    r = run([("Symptom score, mean", ["28", "3.51"])], methods, scoring=(quote,), columns=OWN_N, **kw)
    calls = [c for c in r.mapped.calls if c.check == "grim"]
    return calls[0].values.get("items") if calls else r.mapped.unmapped[0].not_declared.blocker


def test_the_books_mean_flags_when_the_items_are_stated_and_n_is_in_the_row():
    # Heathers (2025) §4.4.1, p. 21: 98/28 = 3.50, 99/28 = 3.54, so no 3.51.
    assert score("3.51") == "infeasible"
    assert score("3.54") == "feasible"
    r = run([("Symptom score, mean", ["28", "3.51"])], SUM, scoring=SUM_Q, columns=OWN_N)
    (call,) = [c for c in r.mapped.calls if c.check == "grim"]
    assert call.values == {"mean": "3.51", "n": 28, "items": 1, "integer_data": True}
    assert (call.declared.rule, call.declaration_source) == ("integer-items", "rule")
    assert {k: [str(p.kind) for p in v] for k, v in call.declared.places.items()} == {
        "items": ["text"], "n in the row": ["cell"]}


def test_n_only_in_the_column_header_is_not_enough():
    assert outcomes([("Symptom score, mean", ["3.51"])], SUM, "grim", scoring=SUM_Q, columns=("Cases (n = 28)",)) == {
        "Symptom score/1": "n-not-in-row"}


def test_n_in_the_values_cell_or_the_row_label():
    for rows in ([("Symptom score, mean", ["3.51 (n = 28)"])], [("Symptom score, mean (n = 28)", ["3.51"])]):
        assert outcomes(rows, SUM, "grim", scoring=SUM_Q, columns=("Cases (n = 30)",)) == {"Symptom score/1": "infeasible"}


def test_an_n_that_may_be_anothers():
    # A label's or a column's n for two groups: of which, or of both?
    two = {"scoring": SUM_Q, "check": "grim"}
    assert set(outcomes([("Symptom score, mean (n = 28)", ["3.51", "3.54"])], SUM, columns=("Cases", "Controls"), **two)
               .values()) == {"n-of-other-column"}
    assert set(outcomes([("Symptom score, mean", ["28", "3.51", "3.54"])], SUM, columns=("n", "Cases", "Controls"), **two)
               .values()) == {"n-of-other-column"}
    # Each its own.
    assert outcomes([("Symptom score, mean", ["28", "3.51", "28", "3.54"])], SUM, columns=("n", "Cases", "n", "Controls"),
                    **two) == {"Symptom score/2": "infeasible", "Symptom score/4": "feasible"}

    def not_a_size(summaries):  # a number the table does not call n
        s = summaries["Symptom score/2"]
        s["n"] = [{"text": "28", "source": {"kind": "cell", "table": "t1", "row": 1, "col": 1}}]
    assert outcomes([("Symptom score, mean", ["28", "3.51"])], SUM, columns=("Median", "Cases"),
                    edit=lambda s: (s.pop("Symptom score/1"), not_a_size(s)), **two) == {"Symptom score/2": "n-not-in-row"}


def test_grimmer_needs_the_spread_labelled_sd():
    # The book's .90 with n = 30 (§4.6, pp. 27-28): S = 27, and Q = 127 gives
    # an SD of 1.8819: 1.88 fits. 1.48 fits with neither denominator (tests/test_grimmer.py).
    for sd, outcome in (("1.88", "feasible"), ("1.48", "infeasible")):
        assert score(f"0.90 ({sd})", "30", label="Symptom score, mean (SD)", check="grimmer") == outcome
    assert score("0.90 (1.87)", "30", label="Symptom score, mean (SE)", check="grimmer") == "no-sd-label"
    assert score("0.90 (1.87)", "30", label="Symptom score, mean (SE)", check="grim") == "feasible"


@pytest.mark.parametrize("text, quote, k", [
    # A sum, in words: whole numbers per participant.
    ("The symptom score sums 10 items, each scored 0–3.", "10 items, each scored 0–3", 1),
    ("The symptom score is the sum of ten items scored from 0 (never) to 3 (always).", "ten items scored from 0 (never) to 3", 1),
    # Not said to be a sum, or also an average: the finer grid.
    ("The symptom score has 10 items, each scored 0–3.", "10 items, each scored 0–3", 10),
    ("The pain index is the sum of 5 items, each scored 0–1; the symptom score has 10 items, each scored 0–3.",
     "10 items, each scored 0–3", 10),  # the sum is another score's
    ("The symptom score has 10 items, each scored 0–3, and the total score ranges from 0 to 30.",
     "10 items, each scored 0–3", 1),
    ("The symptom score consists of a total of 10 items, each scored 0–3.", "10 items, each scored 0–3", 10),
    ("The 12 items of the symptom score are each rated from 1 to 5.", "12 items of the symptom score are each rated from 1 to 5", 12),
    ("The symptom score (10 items, each scored in whole numbers) was used.", "10 items, each scored in whole numbers", 10),
    (SUM + " Item averages are reported.", "10 items, each scored 0–3", 10),
    (SUM + " The mean of the items was used.", "10 items, each scored 0–3", 10),
])
def test_the_grain(text, quote, k):
    assert items(text, quote) == k


@pytest.mark.parametrize("text, quote, blocker", [
    ("The symptom score has 10 items.", "10 items", "no-pattern"),
    ("The symptom score ranges from 0 to 30.", "ranges from 0 to 30", "no-pattern"),
    ("The symptom score has 10 items, each scored 0–2.5.", "10 items, each scored 0–2.5", "not-whole"),
    ("The symptom score has 10 items, each scored 0–100.", "10 items, each scored 0–100", "not-whole"),
    ("The symptom score has 10 items, each scored 0–10 on a visual analogue scale.", "10 items, each scored 0–10", "not-whole"),
    # Something else goes into the score: 27 points and a temperature of 38.4.
    ("The symptom score is the sum of 10 items, each scored 0–3, and the temperature.", "10 items, each scored 0–3", "not-whole"),
    ("The symptom score has 10 items, each scored 0–3, plus the CRP level.", "10 items, each scored 0–3", "not-whole"),
    (SUM + " Half points were allowed.", "10 items, each scored 0–3", "not-whole"),
    (SUM + " Missing items were imputed.", "10 items, each scored 0–3", "weighted"),
    (SUM + " Scores were prorated.", "10 items, each scored 0–3", "weighted"),
    (SUM + " It was converted to a T-score.", "10 items, each scored 0–3", "weighted"),
    ("The weighted symptom score is the sum of 10 items, each scored 0–3.", "10 items, each scored 0–3", "weighted"),
    (SUM + " Scores were averaged over two raters.", "10 items, each scored 0–3", "raters"),
    ("The pain index has 10 items, each scored 0–3.", "10 items, each scored 0–3", "not-named"),
    ("The symptom score has 5 subscales; the pain index has 10 items, each scored 0–3.", "10 items, each scored 0–3", "not-named"),
    ("The pain part of the symptom score has 10 items, each scored 0–3.", "10 items, each scored 0–3", "not-named"),
])
def test_words_that_do_not_give_whole_numbers(text, quote, blocker):
    assert items(text, quote) == blocker


def test_places_that_state_different_items():
    text = "The symptom score has 10 items, each scored 0–3. The symptom score has 9 items, each scored 0–3."
    r = run([("Symptom score, mean", ["28", "3.51"])], text, columns=OWN_N,
            scoring=("10 items, each scored 0–3", "9 items, each scored 0–3"))
    assert [u.not_declared.blocker for u in r.mapped.unmapped if u.check == "grim"] == ["items-differ"]


@pytest.mark.parametrize("kw", [
    {"label": "Adjusted symptom score, mean"}, {"label": "Symptom score, T-score, mean"},
    {"footnotes": ("Mean scores were adjusted for age.",)}, {"caption": "Scores are standardised."},
    {"footnotes": ("Missing scores were imputed.",)},
])
def test_a_row_that_is_adjusted_or_transformed(kw):
    assert score(**kw) == "weighted"


def test_nothing_stated_about_the_scoring():
    assert score(scoring=()) == "not-stated"


def test_the_means_grim_could_fail_are_counted_whatever_is_stated():
    # ADR 0012: at two decimals a mean can fail below n = 100, at one below
    # 10. The header's n serves; nothing needs to be stated.
    def count(cell, header):
        r = run([("Age, mean", [cell])], columns=(header,))
        return summarise([r], [])["checks"]["grim"]["mean_could_fail"]
    for cell, header, n in [("3.51", "Cases (n = 28)", 1), ("3.51", "Cases (n = 99)", 1), ("3.51", "Cases (n = 100)", 0),
                            ("3.5", "Cases (n = 28)", 0), ("3.5", "Cases (n = 9)", 1), ("3.51", "Cases", 0),
                            ("51.25%", "Cases (n = 28)", 0)]:
        assert count(cell, header) == {"papers": n, "summaries": n}


def test_property_honest_scores_never_flag():
    rng = random.Random(4)
    ran = 0
    for _ in range(400):
        k, top, n, d = rng.randint(2, 12), rng.randint(1, 5), rng.randint(2, 60), rng.choice([1, 2, 3])
        people = [sum(rng.randint(0, top) for _ in range(k)) for _ in range(n)]
        said, averaged = rng.random() < .5, rng.random() < .5
        if averaged:
            said = False  # an average is reported, and the words do not say a sum
        draw = [Fraction(x, k if averaged else 1) for x in people]
        mean = sum(draw) / n
        sd = float(sum((x - mean) ** 2 for x in draw) / (n - 1)) ** .5
        text = f"The symptom score {'is the sum of' if said else 'has'} {k} items, each scored 0–{top}."
        cell = f"{round_fraction(mean, d, ROUND_HALF_UP)} ({sd:.{d}f})"
        r = run([("Symptom score, mean (SD)", [str(n), cell])], text, columns=OWN_N,
                scoring=(f"{k} items, each scored 0–{top}",))
        tiers = {c.check: o.result.tier.value for c, o in r.outcomes}
        assert set(tiers) == {"grim", "grimmer"} and not {"infeasible", "unusual_rounding"} & set(tiers.values()), (text, cell, n)
        ran += list(tiers.values()).count("feasible")
    assert ran > 300


@pytest.mark.parametrize("text, quote, printed", [  # found in review (2026-12-31)
    ("Participants aged 40 to 70 years at enrolment were followed for ten years.", "aged 40 to 70 years", "42–80"),
    ("Participants were recruited from a cohort of people aged 40 to 70 years at baseline.", "aged 40 to 70 years", "40–75"),
    ("Women aged 50 to 69 years were invited at the first screening round.", "aged 50 to 69 years", "50–74"),
    ("Patients aged ≥18 years (≥16 years in centre B) were included.", "aged ≥18 years", "16–80"),
])
def test_an_age_limit_of_another_time_or_place(text, quote, printed):
    (got,) = outcomes([("Age, years, range", [printed])], text, limits=(quote,), check="summary-order").values()
    assert got == "feasible"
