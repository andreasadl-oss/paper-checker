"""What the model is asked and shown (issue #45): the instructions, the
output schema, and the normalised document rendered as text.

Nothing here calls a model or imports the LLM library. The cache key's
prompt hash covers the instructions and the output schema; its document
hash covers the rendered document, exactly the text the model reads.
"""

from __future__ import annotations

import hashlib
import json

from pydantic import BaseModel, ConfigDict

from dtacheck.adapters.jats import Cell, Document, Table
from dtacheck.schema.record import Comparison, FrequencyTable, HypothesisTest, Printed, RegressionRow, Summary

__all__ = ["INSTRUCTIONS", "ExtractionOutput", "document_sha", "prompt_sha", "render", "user_prompt"]


class ExtractionOutput(BaseModel):
    """What the model returns: the paper record's comparisons, summaries,
    tests, regression rows and frequency tables (#43's, #67's, #68's, #69's
    and #49's models, unchanged). The document id is not asked for;
    it is the normalised document's own (`Document.id`)."""
    model_config = ConfigDict(extra="forbid", frozen=True)
    comparisons: list[Comparison[Printed]]
    summaries: list[Summary[Printed]] = []
    tests: list[HypothesisTest[Printed]] = []
    regressions: list[RegressionRow[Printed]] = []
    frequency_tables: list[FrequencyTable[Printed]] = []


INSTRUCTIONS = """\
You extract the numbers a diagnostic test accuracy study prints into a paper record. You
copy; you do not judge, check, compute, round or convert anything.

The document is the abstract and the body of one paper: their paragraphs (each with an id), its tables (each
cell with its row and column, counted from 0, header rows included), table footnotes (each
with an id), and table and figure captions.

Return a list of comparisons. A comparison is one index test against one reference
standard, singled out by qualifiers when the paper splits its results: a cutoff, a
subgroup, a reader, or something else (kind "other", e.g. "patients with a valid index
test result"). A paper that splits its results by cutoff and by subgroup has one
comparison per cell of the split, with both qualifiers. Number the comparisons "c1",
"c2", ...

For each comparison fill, where the paper prints them: index_test, reference_standard;
n_pos (participants with the target condition by the reference standard), n_neg
(participants without it), n_total; tp, fp, fn, tn (the 2x2 table); sensitivity,
specificity, ppv, npv, accuracy, prevalence, and the lower and upper limits of their 95%
confidence intervals (for example sensitivity_ci_lower and sensitivity_ci_upper).

Each field is a list of occurrences: every place in the document, the abstract included, where
that value is printed for that comparison, each place once. A result the abstract repeats
belongs to the comparison (or other item) the body prints it for: add the place there, also
if the numbers differ, and do not make a second one. An occurrence is
- text: the value exactly as printed at that place. Copy the characters: keep the decimal
  mark and a % sign as printed, do not turn a percentage into a proportion. Give each CI
  limit on its own: from "0.70 to 0.94" the lower limit is "0.70" and the upper "0.94".
- source: where it is printed, one of
  {"kind": "cell", "table": "<table id>", "row": <row>, "col": <column>}
  {"kind": "text", "paragraph": "<paragraph id>"}
  {"kind": "footnote", "table": "<table id>", "footnote": "<footnote id>"}
  {"kind": "caption", "table": "<table id>"}
  {"kind": "figure-caption", "figure": "<figure id>"}

prevalence is the share of the study's own participants who have the target condition. If PPV
or NPV were computed at another prevalence ("assuming a prevalence of 10%", a header "PPV at
10% prevalence"), list that one under ppv_npv_prevalence and never under prevalence. PPV and
NPV printed at one prevalence belong to the comparison whose sensitivity and specificity they
were computed from: do not make a comparison of their own for them. Only if the paper prints
the same PPV or NPV at two or more prevalences, return one comparison per prevalence, with
the prevalence as a qualifier of kind "other" and only the names, group sizes, sensitivity,
specificity, ppv, npv and ppv_npv_prevalence filled.

Words about how the values were made: for each comparison also list every place that says
the following about its values, the text exactly the few words that say it, not the whole
sentence. A statement made once for all values, for example in the statistics section or a
table footnote, belongs under every comparison it covers. Copy only what is said: if nothing
says it, leave the list empty, and never infer it. The words in quotation marks below are
examples from other papers: never return one that this paper does not print.
- ci_method: how the confidence intervals of sensitivity and specificity were computed, the
  words that name the method ("Wilson score method", "Clopper-Pearson", "exact binomial",
  "bootstrapping"). Not the method for the area under the curve or another quantity.
- ci_level: the level of those intervals ("95% CI", "90% confidence intervals").
- analysis_unit: what was counted, if the paper says it ("per patient", "per lesion",
  "both eyes", "accounting for clustering").
- ppv_npv_source: how PPV and NPV were computed ("from 2 x 2 tables", "Bayes' theorem",
  "assuming a prevalence of 10%").
- readers_folds: the several readers, cross-validation folds or repeats behind the index
  test's values, with their number ("three radiologists", "5-fold cross-validation"). Not
  those who set the reference standard.
- combined: how their results were made into one value ("mean of the three readers",
  "averaged over the folds", "predictions were pooled", "in consensus").
- accuracy_definition: what "accuracy" stands for, if the paper defines it ("balanced
  accuracy", "mean of sensitivity and specificity").
- design: how participants were recruited ("case-control study", "consecutive patients").

A qualifier is {"kind": "cutoff" | "subgroup" | "reader" | "other", "value": [occurrences
of its printed value, e.g. the cutoff "≥ 3"]}.

Stated scale: when a table's column or row header, its caption or a footnote states that a
field's values are percentages (a header "Sensitivity (%)" or "Sensitivity, %", a caption
"Values are percentages"), list that place under the field's name with "_scale" added
(sensitivity_scale, sensitivity_ci_lower_scale, prevalence_scale, ...), once for each field
it covers. A header covers only the values below it in its column, or across its row if
it is the row label: name the header over the value itself, not a "%" from another column
(such as "n (%)"). Its text is the marker exactly as printed there: "%" from "Sensitivity (%)",
"percentages" from "Values are percentages". Only a percent scale is recorded this way. If
nothing states the scale, leave the list empty: never infer it from what the numbers look
like, and never take it from a value's own % sign.

Summaries: also return a list of summaries, one per variable and group for which the
paper prints descriptive statistics (typically the participant characteristics of Table
1). Number them "s1", "s2", ... (never the same id as a comparison). For each fill, where
printed: variable (its name, e.g. "Age"); qualifiers, for the group (kind "subgroup", e.g.
"Cases" from a column header; none if the statistics are of the whole sample); n (the
number of participants the statistics describe, e.g. "20" from "Cases (n = 20)"); mean;
sd (standard deviation); median; q1 and q3 (the first and third quartiles: from "IQR
28.0-40.0" q1 is "28.0" and q3 "40.0"); minimum and maximum (from "range 23-45" the
minimum is "23" and the maximum "45"). Occurrences as above, each statistic on its own;
an interquartile range printed as one number (its width) is not a quartile, so leave it
out. A standard error is not an sd. limits: every place that states which values the
variable can have, the text exactly those words: the possible range of a scale or score
("ranges from 0 to 20", "possible range 0-20"), or an eligibility limit on the variable
("aged 18 or older", "aged 18 to 75 years"). Not the range of the values observed.
scoring: every place that states how many items a score has and how each is scored, the
text exactly those words ("10 items, each scored 0-3"); leave it empty for anything that
is not a score made of items. n: name the number printed in the row itself too, if there
is one, not only the column header's.

Tests: also return a list of tests, one per statistical test whose result the paper prints
(not the index test, and not a regression coefficient: those are regression rows, below).
Number them "h1", "h2", ... (never the same id as a comparison or a
summary). For each fill, where printed: variable (what is compared, e.g. "Age"); qualifiers
as above; the test statistic under the name of what it is printed as: t, f (an F), chi2 (a
chi-squared), z, q (e.g. Cochran's Q) or r (a correlation); df (its degrees of freedom: from
"t(58)" df is "58"), or for an F df1 and df2 (from "F(2, 57)" df1 is "2", df2 "57"); p, as
printed with its sign ("p = .032", "< .001", "n.s."). sidedness: every place that states the
test is two-sided or one-sided ("two-sided", "one-tailed", also a statement for all tests
such as "All tests were two-sided"), the text exactly those words; leave it empty if nothing
says. paired: every place that states the test is paired or within-subjects ("paired t
test"). test: every place that names the statistical test behind this p, for every kind of
test, the text exactly the name ("chi-squared test", "Fisher's exact test", "chi-squared or
Fisher's exact test", "Mann-Whitney U test"): from its table, a footnote, or the statistics
section where that says which variables the test was used for; not a test used for other
variables, and nothing if none is named. groups: the ids of the summaries whose means and SDs the test compares, in the
order printed, e.g. ["s1", "s2"] (a list of ids, not occurrences, and never the names of
the groups: "s1", not "controls"); add those summaries if they are not there yet; leave it
empty if the paper prints none. counts: for a test of a table of counts (chi-squared, Fisher's
exact test), the table as printed, a list of rows, each a list of cells, each cell a list
of occurrences of that count (empty if a count is not printed).

Regression rows: also return a list of regressions, one per coefficient of a fitted
regression model the paper prints (a row of a regression table, or the same values in the
text). Number them "b1", "b2", ... (never the same id as anything above). For each fill,
where printed: variable (the predictor, e.g. "Age"); qualifiers as above (kind "other" for
the model, e.g. "Model 2", if the paper prints several); coefficient (what the coefficient
column prints: B, or an odds ratio where B would be); se (its standard error);
ci_lower and ci_upper (the confidence interval limits printed in the row); statistic (the
test statistic as printed, whatever it is called: t, z, Wald, F); df (the model's residual
degrees of freedom, if printed; not the 1 df of a Wald test); p, as printed with its sign;
sidedness as for tests. Only one coefficient per row: if a table prints B beside an odds
ratio or a standardised beta, take B.

Frequency tables: also return a list of frequency_tables, one per table that prints counts of
participants with their percentages (typically the "n (%)" rows of Table 1; not a
sensitivity, specificity or other result of the index test). Number them "f1", "f2", ...
(never the same id as anything above). Say only where things are: do not copy the counts or
percentages of the cells, they are read from the table itself. Rows and columns are counted
as in a cell source. For each give
- table: the table's id.
- label: every place that states the cells are counts with percentages, the text exactly
  those words ("n (%)", "No. (%)", "% (n)", "number (percentage)"): each column header, row
  label, or label of a variable above its categories, the table's caption or a footnote. If
  counts and percentages stand in separate columns, the header "%" of each percentage
  column. Leave it empty if nothing states it.
- groups: one per group of participants, a total column too: qualifiers, for the group, as
  for summaries (none for the whole sample); n (every place that prints the number of
  participants in the group, e.g. "150" from the column header "Cases (n = 150)");
  count_col (the column of its counts); percentage_col (the column of its percentages: the
  same column if a cell prints both, as "45 (30.0)").
- variables: one per variable counted this way: name (every place in the table that prints
  what the categories split, e.g. "Sex"; for a yes/no characteristic its name, e.g.
  "Diabetes"); rows (the row of each category, e.g. those of "Women" and "Men", without the
  row that only names the variable; the one row for a characteristic such as "Male, n (%)").
  Leave out variables that are not counts with percentages (a mean with its standard
  deviation in parentheses is not).

If a value is not printed anywhere, leave its list empty. Never derive a value from other
numbers, and never take one from outside the document below."""


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def prompt_sha() -> str:
    """The hash of what is asked: the instructions and the output schema."""
    schema = json.dumps(ExtractionOutput.model_json_schema(), sort_keys=True, ensure_ascii=False)
    return _sha(INSTRUCTIONS + "\n" + schema)


def document_sha(document: Document) -> str:
    """The hash of what is shown: the rendered document."""
    return _sha(render(document))


def user_prompt(document: Document) -> str:
    return "DOCUMENT\n\n" + render(document)


# --- Rendering -------------------------------------------------------------------------------

def _cell(c: Cell) -> str:
    where = f"col {c.col}" if c.colspan == 1 else f"cols {c.col}-{c.col + c.colspan - 1}"
    for f in c.footnotes:
        where += f", footnote {f}"
    return f"[{where}]" + (f" {c.text}" if c.text else "")


def _table(t: Table) -> list[str]:
    head = f"TABLE {t.id}" + (f" ({t.label})" if t.label else "")
    if t.kind == "image":
        head += ": printed only as an image, no cells"
    out = [head, f"CAPTION: {t.caption}"]
    if t.kind == "xml":
        for r in range(t.n_rows):
            label = f"row {r} (header)" if r < t.header_rows else f"row {r}"
            out.append(f"{label}: " + " | ".join(_cell(c) for c in t.row(r)))
    for f in t.footnotes:
        out.append(f"FOOTNOTE {f.id}" + (f" ({f.label})" if f.label else "") + f": {f.text}")
    return out


def render(document: Document) -> str:
    """The normalised document as the model reads it: the paragraphs of
    the abstract and the body, marked which, the tables (cells by row and column, footnotes, captions) and figure
    captions, each with the id a pointer uses."""
    sections = {s.id: s for s in document.sections}
    blocks: list[list[str]] = [[f"TITLE: {document.title}"]]
    for p in document.paragraphs:
        s = sections[p.section]
        place = "abstract, section" if s.part == "abstract" else "section"
        blocks.append([f"PARAGRAPH {p.id} ({place}: {s.title or s.id}):", p.text])
    for t in document.tables:
        blocks.append(_table(t))
    for f in document.figures:
        blocks.append([f"FIGURE {f.id}" + (f" ({f.label})" if f.label else ""), f"CAPTION: {f.caption}"])
    return "\n\n".join("\n".join(b) for b in blocks) + "\n"
