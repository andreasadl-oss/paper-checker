"""The labelling page of one paper: one HTML file, no server, no network
(issue #51).

The page shows a paper as the adapter reads it, and takes the labels. It is
made from the **normalised document and the draw only**: this module and what
it imports read no extraction output, so the labeller cannot see any
(tests/test_labelling_page.py proves it). What the labeller reads on the page
is written here (`KINDS`) and in `page.html`, in plain words; the page's code
is in `page.html`. What it exports is read by `labels.py`.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from html import escape
from pathlib import Path

from dtacheck.adapters.jats import Document, Table
from dtacheck.validation.draw import MAX_ITEMS, PER_KIND, ItemKind, item_order
from dtacheck.validation.labels import PREFIX

__all__ = ["KINDS", "page"]

_TEMPLATE = Path(__file__).with_name("page.html")


@dataclass(frozen=True)
class Kind:
    """A kind of item as the labeller sees it: `fields` are the record's
    names, each with what it is called on the page and a hint."""
    name: ItemKind
    title: str  # plural
    one: str
    count: str  # what to count, with an example
    fields: tuple[tuple[str, str, str], ...]


_METRICS = (
    ("sensitivity", "Sensitivity", ""), ("specificity", "Specificity", ""),
    ("ppv", "PPV", "positive predictive value"), ("npv", "NPV", "negative predictive value"),
    ("accuracy", "Accuracy", "share of all people the test gets right"),
    ("prevalence", "Prevalence", "share of people with the disease"))
_VARIABLE = ("variable", "Name of the variable", "for example Age")
_P = ("p", "p-value", "with its sign if it has one: < .001")
_SIDED = ("sidedness", "Words saying one- or two-sided", "for example “two-sided”, also if said once for all tests")

KINDS = (
    Kind("comparisons", "Test results", "test result",
         "One test against one best available test, at one cutoff, in one group of patients, for one reader. "
         "A table with results at 3 cutoffs has 3.",
         (("index_test", "Name of the test studied", ""), ("reference_standard", "Name of the best available test", "for example biopsy"),
          ("n_pos", "Number with the disease", ""), ("n_neg", "Number without the disease", ""), ("n_total", "Number in total", ""),
          ("tp", "True positives", "with the disease, test positive"), ("fp", "False positives", "without the disease, test positive"),
          ("fn", "False negatives", "with the disease, test negative"), ("tn", "True negatives", "without the disease, test negative"),
          *(f for name, title, hint in _METRICS for f in (
              (name, title, hint), (f"{name}_ci_lower", f"{title}: lower end of its 95% CI", ""),
              (f"{name}_ci_upper", f"{title}: upper end of its 95% CI", ""))),
          ("ppv_npv_prevalence", "Prevalence that PPV and NPV were computed for", "“assuming a prevalence of 10%”: 10%"),
          ("ci_method", "Words naming how the CIs were computed", "“Wilson”, “exact”, “bootstrapping”"),
          ("ci_level", "Words giving the level of the CIs", "“95% CI”"),
          ("analysis_unit", "Words saying what was counted", "“per patient”, “per lesion”, “both eyes”"),
          ("ppv_npv_source", "Words saying how PPV and NPV were computed", "“from 2 × 2 tables”, “Bayes’ theorem”"),
          ("readers_folds", "Words saying that several readers or folds did the test", "“three radiologists”, “5-fold cross-validation”"),
          ("combined", "Words saying how their results became one", "“mean of the readers”, “pooled”, “in consensus”"),
          ("accuracy_definition", "Words saying what “accuracy” means", "“balanced accuracy”"),
          ("design", "Words saying how people were recruited", "“case-control study”, “consecutive patients”"))),
    Kind("summaries", "Descriptive rows", "descriptive row",
         "One variable in one group, given as a mean, a median, an SD, a range. "
         "“Age, mean (SD)” for cases and for controls is 2.",
         (_VARIABLE, ("n", "Number of people in the group", "often in the column heading: n = 40"),
          ("mean", "Mean", ""), ("sd", "SD", "not a standard error (SE)"), ("median", "Median", ""),
          ("q1", "IQR: lower number", "not if the IQR is given as one number"), ("q3", "IQR: upper number", ""),
          ("minimum", "Range: lowest", ""), ("maximum", "Range: highest", ""),
          ("limits", "Words saying which values are possible", "“ranges from 0 to 20”, “aged 18 or older”"),
          ("scoring", "Words saying how a score is made", "“10 items, each scored 0–2”"))),
    Kind("frequency_tables", "Tables with percentages", "table with percentages",
         "A whole table that gives numbers of people with their percentages, like “18 (45.0)”. "
         "One table is 1, however many rows it has.",
         (("label", "Words saying “n (%)”", ""),)),
    Kind("tests", "Statistical tests", "statistical test",
         "One comparison with its p-value or its test statistic (t, F, chi-squared, ...). "
         "A p-value column with 5 values has 5. Rows of a regression table are not counted here.",
         (_VARIABLE, ("t", "t", "from t(98) = 1.20: 1.20"), ("f", "F", ""), ("chi2", "Chi-squared (χ²)", ""), ("z", "z", ""),
          ("q", "Q", "for example Cochran’s Q"), ("r", "Correlation r", ""),
          ("df", "Degrees of freedom", "from t(98) = 1.20: 98"), ("df1", "F: first degrees of freedom", "from F(2, 57): 2"),
          ("df2", "F: second degrees of freedom", "from F(2, 57): 57"), _P, _SIDED,
          ("paired", "Words saying “paired”", ""),
          ("test", "Words naming the test", "“chi-squared test”, also if said once for all variables of its kind"))),
    Kind("regressions", "Regression rows", "regression row",
         "One variable in one regression model. A regression table with 2 variables has 2.",
         (_VARIABLE, ("coefficient", "Coefficient", "B; the odds ratio only if no B is given"), ("se", "Its standard error (SE)", ""),
          ("ci_lower", "95% CI in the row: lower end", ""), ("ci_upper", "95% CI in the row: upper end", ""),
          ("statistic", "Test statistic", "t, z, Wald or F"), ("df", "Residual degrees of freedom", "seldom given"), _P, _SIDED)),
)


def _table(t: Table) -> dict[str, object]:
    notes = {f.id: f.label or "*" for f in t.footnotes}
    return {
        "type": "table", "id": t.id, "label": t.label, "caption": t.caption, "image": t.kind == "image",
        "rows": [[{"row": c.row, "col": c.col, "rowspan": c.rowspan, "colspan": c.colspan, "text": c.text,
                   "header": c.header or r < t.header_rows, "notes": [notes[f] for f in c.footnotes if f in notes]}
                  for c in t.cells if c.row == r] for r in range(t.n_rows)],
        "footnotes": [{"id": f.id, "label": f.label, "text": f.text} for f in t.footnotes]}


def _blocks(document: Document) -> list[dict[str, object]]:
    """The paper top to bottom: each section's heading, paragraphs and
    tables, then the tables outside any section, then the figures' captions."""
    out: list[dict[str, object]] = []
    for s in document.sections:
        if s.title:
            out.append({"type": "heading", "text": s.title})
        out += [{"type": "text", "id": p.id, "text": p.text} for p in document.paragraphs if p.section == s.id]
        out += [_table(t) for t in document.tables if t.section == s.id]
    out += [_table(t) for t in document.tables if t.section is None]
    out += [{"type": "figure", "id": f.id, "label": f.label, "caption": f.caption} for f in document.figures]
    return out


def page(document: Document, seed: int, full: bool) -> str:
    """The labelling page of a paper, as HTML."""
    data = {
        "document": document.id, "title": document.title, "blocks": _blocks(document),
        "seed": seed, "full": full, "per_kind": PER_KIND, "max_items": MAX_ITEMS,
        "kinds": [{**asdict(k), "prefix": PREFIX[k.name], "order": item_order(seed, document.id, k.name)} for k in KINDS]}
    # "<" escaped: no text of the paper can end the script element.
    text = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    before, after = _TEMPLATE.read_text(encoding="utf-8").replace("{{TITLE}}", escape(document.id)).split("{{DATA}}")
    return before + text + after
