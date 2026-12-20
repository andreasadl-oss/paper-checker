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
from dtacheck.schema.record import Comparison, Printed, Summary

__all__ = ["INSTRUCTIONS", "ExtractionOutput", "document_sha", "prompt_sha", "render", "user_prompt"]


class ExtractionOutput(BaseModel):
    """What the model returns: the paper record's comparisons and summaries
    (#43's and #67's models, unchanged). The document id is not asked for;
    it is the normalised document's own (`Document.id`)."""
    model_config = ConfigDict(extra="forbid", frozen=True)
    comparisons: list[Comparison[Printed]]
    summaries: list[Summary[Printed]] = []


INSTRUCTIONS = """\
You extract the numbers a diagnostic test accuracy study prints into a paper record. You
copy; you do not judge, check, compute, round or convert anything.

The document is the body of one paper: its paragraphs (each with an id), its tables (each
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

Each field is a list of occurrences: every place in the document where that value is
printed for that comparison, each place once. An occurrence is
- text: the value exactly as printed at that place. Copy the characters: keep the decimal
  mark and a % sign as printed, do not turn a percentage into a proportion. Give each CI
  limit on its own: from "0.70 to 0.94" the lower limit is "0.70" and the upper "0.94".
- source: where it is printed, one of
  {"kind": "cell", "table": "<table id>", "row": <row>, "col": <column>}
  {"kind": "text", "paragraph": "<paragraph id>"}
  {"kind": "footnote", "table": "<table id>", "footnote": "<footnote id>"}
  {"kind": "caption", "table": "<table id>"}
  {"kind": "figure-caption", "figure": "<figure id>"}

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
out. A standard error is not an sd.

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
    """The normalised document as the model reads it: the body's paragraphs,
    tables (cells by row and column, footnotes, captions) and figure
    captions, each with the id a pointer uses. The abstract is left out
    (v1 reads the JATS body only)."""
    sections = {s.id: s for s in document.sections}
    body = {s.id for s in document.sections if s.part == "body"}
    blocks: list[list[str]] = [[f"TITLE: {document.title}"]]
    for p in document.paragraphs:
        if p.section in body:
            blocks.append([f"PARAGRAPH {p.id} (section: {sections[p.section].title or p.section}):", p.text])
    for t in document.tables:
        if t.section is None or t.section in body:
            blocks.append(_table(t))
    for f in document.figures:
        blocks.append([f"FIGURE {f.id}" + (f" ({f.label})" if f.label else ""), f"CAPTION: {f.caption}"])
    return "\n\n".join("\n".join(b) for b in blocks) + "\n"
