"""The inventory's LLM call (issue #47): which quantities and statements a
paper prints, and where.

A separate call with its own prompt, not the extraction call (#45), so
that the inventory's misses are not extraction's misses: the inventory
gives the denominators extraction is measured against. The model points
to a place for each thing it finds; `dtacheck.pipeline.inventory` checks
each pointer mechanically and decides the categories in code. The model
is not shown any image and is not asked about figures: those are listed
from the JATS structure (no tokens spent on them).

Cached like extraction (ADR 0004), under its own directory and keyed on
its own prompt hash.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, Mapping, get_args

from pydantic import BaseModel, ConfigDict, Field

from dtacheck.adapters.jats import Document
from dtacheck.extract import _llm, cache
from dtacheck.extract.cache import CacheKey
from dtacheck.extract.prompt import render
from dtacheck.schema.record import Printed

if TYPE_CHECKING:
    from pydantic_ai.models import Model

__all__ = [
    "DEFAULT_CACHE_DIR", "INSTRUCTIONS", "QUANTITIES", "ModelArg", "STATEMENTS", "Answer", "Hint", "InventoryOutput",
    "ask", "cache_key", "prompt_sha", "user_prompt",
]

DEFAULT_CACHE_DIR = Path("data/private/cache/inventory")  # git-ignored (ADR 0011)

# The check input kinds (issue #47, signed off 2026-12-23; they may
# change until the preregistration is frozen).
# A model by "provider:model id", or a pydantic-ai model object (tests),
# for callers that must not import the library (ADR 0008).
ModelArg = Any

QuantityName = Literal[
    "two_by_two", "sens_spec", "sens_spec_ci", "group_sizes", "auc", "summary_order", "sd_range",
    "independent_t", "paired_t", "one_way_anova", "chi_squared", "f_to_p", "z_or_q", "statistic_to_p",
    "regression", "counts_with_percentages", "mean_sd", "cutoff_tables",
]
QUANTITIES: tuple[str, ...] = get_args(QuantityName)
# Statements the rule-declared checks (#49) would need.
STATEMENTS = ("scale_range", "integer_scoring", "eligibility_limits")


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Hint(_Model):
    """A table printed only as an image, or a supplement, whose caption
    says it holds these quantities."""
    id: str
    quantities: list[QuantityName] = Field(default_factory=list)


class InventoryOutput(_Model):
    """What the model returns: for each quantity and statement, the places
    it is printed in the abstract or the body (one place per table or paragraph is
    enough), and the image-only tables and supplements whose captions
    name a quantity."""
    two_by_two: list[Printed] = Field(default_factory=list)
    sens_spec: list[Printed] = Field(default_factory=list)
    sens_spec_ci: list[Printed] = Field(default_factory=list)
    group_sizes: list[Printed] = Field(default_factory=list)
    auc: list[Printed] = Field(default_factory=list)
    summary_order: list[Printed] = Field(default_factory=list)
    sd_range: list[Printed] = Field(default_factory=list)
    independent_t: list[Printed] = Field(default_factory=list)
    paired_t: list[Printed] = Field(default_factory=list)
    one_way_anova: list[Printed] = Field(default_factory=list)
    chi_squared: list[Printed] = Field(default_factory=list)
    f_to_p: list[Printed] = Field(default_factory=list)
    z_or_q: list[Printed] = Field(default_factory=list)
    statistic_to_p: list[Printed] = Field(default_factory=list)
    regression: list[Printed] = Field(default_factory=list)
    counts_with_percentages: list[Printed] = Field(default_factory=list)
    mean_sd: list[Printed] = Field(default_factory=list)
    cutoff_tables: list[Printed] = Field(default_factory=list)
    scale_range: list[Printed] = Field(default_factory=list)
    integer_scoring: list[Printed] = Field(default_factory=list)
    eligibility_limits: list[Printed] = Field(default_factory=list)
    image_tables: list[Hint] = Field(default_factory=list)
    supplements: list[Hint] = Field(default_factory=list)


INSTRUCTIONS = """\
You take an inventory of what a diagnostic test accuracy study prints. You do not extract
every value, judge or compute anything: for each kind of thing below, say where in the
document it is printed.

The document is the abstract and the body of one paper: their paragraphs (each with an id), its tables (each
cell with its row and column, counted from 0, header rows included), table footnotes, table
and figure captions, and the supplementary files it lists. Some tables are printed only as
an image: only their caption is shown.

Quantities (one entry per table or paragraph that prints it is enough):
- two_by_two: any of the 2x2 cells (true positives, false positives, false negatives, true
  negatives) as counts.
- sens_spec: a sensitivity or a specificity.
- sens_spec_ci: a confidence interval of a sensitivity or a specificity.
- group_sizes: the number of participants with, or without, the target condition by the
  reference standard.
- auc: an area under the ROC curve (AUC, AUROC, c statistic).
- summary_order: descriptive statistics of a variable that give at least two of its
  minimum, first quartile, median, third quartile and maximum (e.g. "median 34 (IQR
  28-40)", "range 23-45").
- sd_range: a standard deviation of a variable printed together with its minimum and
  maximum (its range).
- independent_t: a t statistic comparing two groups whose means, standard deviations and
  sizes are printed.
- paired_t: a paired (within-subjects) t statistic, with the means and standard deviations
  of both measurements and the number of pairs.
- one_way_anova: an F statistic from a one-way ANOVA whose groups' means, standard
  deviations and sizes are printed.
- chi_squared: a chi-squared or Fisher's exact test with its table of counts printed.
- f_to_p: an F statistic printed with its two degrees of freedom and a p value.
- z_or_q: a Z statistic, or a Q statistic with its degrees of freedom, printed with a p
  value.
- statistic_to_p: a t, chi-squared or r statistic printed with its degrees of freedom and a
  p value ("t(28) = 2.20, p = .036").
- regression: a regression coefficient (B, or an odds ratio from a logistic model) printed
  with its standard error, its test statistic (t, z, Wald) or its p value.
- counts_with_percentages: a count of participants printed with its percentage ("45 (30.0)"
  under "n (%)").
- mean_sd: a mean of a variable printed with its standard deviation and the number of
  participants it describes.
- cutoff_tables: a sensitivity or a specificity of one test at two or more of its cutoffs, in
  a table or in the text.

Statements (one entry per place):
- scale_range: the possible range of a scale or score ("ranges from 0 to 20").
- integer_scoring: a score that sums items each scored in whole numbers.
- eligibility_limits: a lowest or highest value of a variable for taking part ("aged 18 to
  75 years").

A place is {"text": <a short piece of the text exactly as printed there, e.g. the value
or the phrase>, "source": <where>}, the source one of
  {"kind": "cell", "table": "<table id>", "row": <row>, "col": <column>}
  {"kind": "text", "paragraph": "<paragraph id>"}
  {"kind": "footnote", "table": "<table id>", "footnote": "<footnote id>"}
  {"kind": "caption", "table": "<table id>"}
  {"kind": "figure-caption", "figure": "<figure id>"}

image_tables: for each table printed only as an image whose caption says it holds any of
the quantities, {"id": <table id>, "quantities": [their names]}. supplements: the same for
supplementary files, by their captions.

If something is not printed, leave its list empty. Never take anything from outside the
document below."""


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def prompt_sha() -> str:
    """The hash of what is asked: the instructions and the output schema."""
    schema = json.dumps(InventoryOutput.model_json_schema(), sort_keys=True, ensure_ascii=False)
    return _sha(INSTRUCTIONS + "\n" + schema)


def _render(document: Document) -> str:
    """The document as extraction shows it, plus the supplements."""
    lines = [render(document).rstrip("\n")]
    for s in document.supplements:
        head = f"SUPPLEMENT {s.id}" + (f" ({s.label})" if s.label else "") + (f", file type {s.file_type}" if s.file_type else "")
        lines.append(f"{head}\nCAPTION: {s.caption}")
    return "\n\n".join(lines) + "\n"


def user_prompt(document: Document) -> str:
    return "DOCUMENT\n\n" + _render(document)


def cache_key(document: Document, model: str | Model, settings: Mapping[str, Any] | None = None) -> CacheKey:
    return CacheKey(model=_llm.model_id(model), prompt_sha=_llm.prompt_sha(model, prompt_sha()),
                    document_sha=_sha(_render(document)),
                    settings=cache.canonical_settings(settings))


class Answer(_Model):
    """The model's answer, as cached: the parsed output, or why it failed
    the schema (recorded, not retried)."""
    key: CacheKey
    request: dict[str, Any]
    model_reported: str | None
    cached: bool
    output: InventoryOutput | None
    schema_error: str | None = None


def ask(document: Document, *, model: str | Model, settings: Mapping[str, Any] | None = None,
        cache_dir: Path | str = DEFAULT_CACHE_DIR) -> Answer:
    """The model's inventory answer for one paper, from the cache if stored.
    Raises ModelCallError if the model cannot be reached."""
    key = cache_key(document, model, settings)
    entry = cache.load(Path(cache_dir), key)
    cached = entry is not None
    if entry is None:
        c = _llm.call(model, INSTRUCTIONS, user_prompt(document), InventoryOutput, settings)
        request = {"model": key.model, "settings": dict(settings or {}), "settings_sent": c.settings_sent,
                   "output_mode": c.output_mode, "library": c.library, "library_version": c.library_version,
                   "failed_attempts": c.failed_attempts}
        entry = {"request": request, "model_reported": c.model_reported, "responses": c.responses}
        cache.store(Path(cache_dir), key, entry)
    try:
        output, error = InventoryOutput.model_validate(_llm.output_payload(entry["responses"])), None
    except ValueError as e:
        output, error = None, f"{type(e).__name__}: {e}"
    return Answer(key=key, request=entry["request"], model_reported=entry["model_reported"], cached=cached,
                  output=output, schema_error=error)
