"""The inventory (issue #47; GLOSSARY): for every sampled paper, what it
contains, recorded apart from extraction and from whether anything is
checked. It gives the denominators: present -> extracted -> checked -> tier.

Categories (signed off on #47, 2026-12-23; free to change until the
preregistration is frozen, a documented deviation after):

- **quantities**, per check input kind (`two_by_two`, `sens_spec`,
  `sens_spec_ci`, `group_sizes`, `auc`; `summary_order`, two or more of a
  min, Q1, median, Q3 and max; `sd_range`, an SD printed with its range,
  #67; one per test-statistic check, as it is named, #68: `independent_t`,
  `paired_t`, `one_way_anova`, `chi_squared`, `f_to_p`, `z_or_q`,
  `statistic_to_p`; `regression`, a coefficient with its SE, statistic or
  p, #69; `counts_with_percentages`, "45 (30.0)", #49; `mean_sd`;
  `cutoff_tables`, one test's results at two or more cutoffs, #49): its **form**, the first that
  holds of `table` (printed in a table's cells), `text` (in a paragraph,
  footnote or caption), `image` (only named in the caption of a table
  printed as an image), `supplement` (only named in a supplement's
  caption), `absent`;
- **figures**, each by kind: `roc`, `scatter`, `flow-diagram`, or `other`;
- **statements** the rule-declared checks (#49) would need
  (`scale_range`, `integer_scoring`, `eligibility_limits`):
  present or not, with their places.

A quantity printed only in the abstract is present too (#56).

Mechanical where the JATS structure tells: tables as markup or only as
images, supplements, figures and their kinds, from label and caption. A
ROC curve is "present" from its figure's label or caption ("ROC",
"receiver operating characteristic"): no LLM call and no image. Whether
it is empirical (a step curve) or smoothed is not classified here; it is
labelled by hand on the pilot (ADR 0004 update, 2026-12-20).

The rest from a separate LLM call with its own prompt
(`dtacheck.extract.inventory`), not the extraction call. Each place the
model gives is checked mechanically like a paper record's occurrence
(`dtacheck.schema.provenance`); a place that fails is dropped and listed
in `failures`, never repaired, and the form is decided in code from the
places that pass. A table or supplement the model names must be one the
document lists as an image table or a supplement, or it is dropped too.

`roc_without_printed_values`: a ROC curve is present and neither the 2×2
cells nor a sensitivity or specificity is printed (as table or text).
That count decides whether reading ROC figures would add anything.

Per-paper inventories are written as `<document>.json` under
`data/private/pipeline/inventory/` (git-ignored, ADR 0010, 0011):
`python -m dtacheck.pipeline.inventory PAPERS --model M`.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Literal, Mapping, Sequence

from pydantic import BaseModel, ConfigDict, model_validator

from dtacheck.adapters.jats import Document, Figure, parse_jats
from dtacheck.extract import inventory as llm
from dtacheck.extract.cache import CacheKey
from dtacheck.schema.provenance import REASONS, Reason, Verified, check_occurrence
from dtacheck.schema.record import CellPointer, Pointer

__all__ = [
    "DEFAULT_OUT", "FIGURE_KINDS", "FORMS", "Inventory", "figure_kinds", "load", "main", "run_inventory",
    "summarise", "take_inventory",
]

DEFAULT_OUT = Path("data/private/pipeline/inventory")  # git-ignored (ADR 0010, 0011)

Form = Literal["table", "text", "image", "supplement", "absent"]
FORMS: tuple[Form, ...] = ("table", "text", "image", "supplement", "absent")
FigureKind = Literal["roc", "scatter", "flow-diagram", "other"]
FIGURE_KINDS: tuple[FigureKind, ...] = ("roc", "scatter", "flow-diagram", "other")

# A figure's kind from its label and caption. "ROC" (also "SROC") as a
# word in capitals, so "roc" inside a word does not count.
_KIND_PATTERNS: tuple[tuple[FigureKind, re.Pattern[str]], ...] = (
    ("roc", re.compile(r"\bS?ROC\b|(?i:receiver[\s-]+operat\w*[\s-]+characteristic)")),
    ("scatter", re.compile(r"(?i)scatter\s*-?\s*(plot|diagram|graph|gram)")),
    ("flow-diagram", re.compile(r"(?i)flow\s*-?\s*(diagram|chart)|\bSTARD\b|participant\s+flow|patient\s+flow")),
)


def figure_kinds(figure: Figure) -> list[FigureKind]:
    """A figure's kinds, from its label and caption: every kind it names
    (a panelled figure can be several), else `other`."""
    text = f"{figure.label or ''} {figure.caption}"
    kinds = [kind for kind, pattern in _KIND_PATTERNS if pattern.search(text)]
    return kinds or ["other"]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Tables(_Model):
    markup: list[str]  # table ids, printed as markup
    image: list[str]  # printed only as an image


class SupplementEntry(_Model):
    id: str
    label: str | None
    file_type: str | None


class FigureEntry(_Model):
    id: str
    label: str | None
    kinds: list[FigureKind]


class QuantityEntry(_Model):
    form: Form
    places: list[Verified] = []  # in the abstract or the body, verified
    image_tables: list[str] = []  # image-only tables whose caption names it
    supplements: list[str] = []  # supplements whose caption names it


class Failure(_Model):
    """A place or a table or supplement the model named that did not pass:
    dropped, never repaired."""
    item: str  # the quantity or statement, or "image_tables" / "supplements"
    text: str
    source: Pointer | None = None
    reason: Reason | Literal["not-an-image-table", "not-a-supplement"]


class LLMCall(_Model):
    key: CacheKey
    request: dict[str, Any]
    model_reported: str | None
    cached: bool
    schema_error: str | None = None


class Inventory(_Model):
    schema_version: Literal[1] = 1
    document: str
    tables: Tables
    supplements: list[SupplementEntry]
    figures: list[FigureEntry]
    # None when the LLM's output failed the schema: unknown, not absent.
    quantities: dict[str, QuantityEntry] | None
    statements: dict[str, list[Verified]] | None
    failures: list[Failure] = []
    llm: LLMCall

    @model_validator(mode="after")
    def _complete(self) -> Inventory:
        """Refuses one stored before a quantity or statement was asked for:
        it cannot say whether that is printed."""
        for given, asked in ((self.quantities, llm.QUANTITIES), (self.statements, llm.STATEMENTS)):
            if given is not None and (lacking := [q for q in asked if q not in given]):
                raise ValueError(f"the inventory of {self.document} does not say whether {', '.join(lacking)} is printed: "
                                 "it is from an older version; take the inventory again")
        return self

    @property
    def roc_curve(self) -> bool:
        return any("roc" in f.kinds for f in self.figures)

    def printed(self, quantity: str) -> bool | None:
        """Whether a quantity is printed in the abstract or the body (table or text); None
        if unknown (the LLM output failed the schema)."""
        if self.quantities is None:
            return None
        return self.quantities[quantity].form in ("table", "text")

    @property
    def roc_without_printed_values(self) -> bool | None:
        """A ROC curve, and neither 2×2 cells nor a sensitivity or
        specificity printed; None if unknown."""
        if not self.roc_curve:
            return False
        if self.quantities is None:
            return None
        return not (self.printed("two_by_two") or self.printed("sens_spec"))


def _form(places: list[Verified], image_tables: list[str], supplements: list[str]) -> Form:
    if any(isinstance(p.source, CellPointer) for p in places):
        return "table"
    if places:
        return "text"
    if image_tables:
        return "image"
    if supplements:
        return "supplement"
    return "absent"


def take_inventory(document: Document, *, model: llm.ModelArg, settings: Mapping[str, Any] | None = None,
                   cache_dir: Path | str = llm.DEFAULT_CACHE_DIR) -> Inventory:
    """One paper's inventory. Raises ModelCallError if the model cannot be
    reached."""
    answer = llm.ask(document, model=model, settings=settings, cache_dir=cache_dir)
    failures: list[Failure] = []
    quantities: dict[str, QuantityEntry] | None = None
    statements: dict[str, list[Verified]] | None = None
    if answer.output is not None:
        out = answer.output

        def verified(item: str, places, words: bool = False) -> list[Verified]:
            kept: list[Verified] = []
            seen: set = set()
            for p in places:
                # The same text at the same place twice is a duplicate; two
                # pieces of one paragraph are two places.
                result = "duplicate" if p in seen else check_occurrence(p, document, words)
                seen.add(p)
                if isinstance(result, Verified):
                    kept.append(result)
                else:
                    failures.append(Failure(item=item, text=p.text, source=p.source, reason=result))
            return kept

        image_ids = {t.id for t in document.tables if t.kind == "image"}
        supplement_ids = {s.id for s in document.supplements}
        named: dict[str, dict[str, list[str]]] = {q: {"image_tables": [], "supplements": []} for q in llm.QUANTITIES}
        for field, ids, reason in (("image_tables", image_ids, "not-an-image-table"),
                                   ("supplements", supplement_ids, "not-a-supplement")):
            for hint in getattr(out, field):
                if hint.id not in ids:
                    failures.append(Failure(item=field, text=hint.id, reason=reason))  # type: ignore[arg-type]
                    continue
                for q in hint.quantities:
                    if hint.id not in named[q][field]:
                        named[q][field].append(hint.id)
        quantities = {}
        for q in llm.QUANTITIES:
            places = verified(q, getattr(out, q))
            quantities[q] = QuantityEntry(form=_form(places, **named[q]), places=places, **named[q])
        statements = {s: verified(s, getattr(out, s), words=True) for s in llm.STATEMENTS}

    return Inventory(
        document=document.id,
        tables=Tables(markup=[t.id for t in document.tables if t.kind == "xml"],
                      image=[t.id for t in document.tables if t.kind == "image"]),
        supplements=[SupplementEntry(id=s.id, label=s.label, file_type=s.file_type) for s in document.supplements],
        figures=[FigureEntry(id=f.id, label=f.label, kinds=figure_kinds(f)) for f in document.figures],
        quantities=quantities, statements=statements, failures=failures,
        llm=LLMCall(key=answer.key, request=answer.request, model_reported=answer.model_reported,
                    cached=answer.cached, schema_error=answer.schema_error),
    )


# --- A corpus --------------------------------------------------------------------------------

def summarise(inventories: list[Inventory]) -> dict[str, object]:
    """Counts of papers over a corpus's inventories: per quantity and form
    (of the papers whose LLM answer passed the schema; the others are
    `unknown`), per statement, per figure kind (papers with at least one),
    tables as images, supplements, ROC curves, ROC curves without printed
    values, and the failed places."""
    known = [(i.quantities, i.statements) for i in inventories
             if i.quantities is not None and i.statements is not None]
    reasons = REASONS + ("not-an-image-table", "not-a-supplement")
    failures = [f for i in inventories for f in i.failures]
    return {
        "papers": len(inventories),
        "unknown": len(inventories) - len(known),
        "quantities": {
            q: {form: sum(1 for qs, _ in known if qs[q].form == form) for form in FORMS}
            for q in llm.QUANTITIES
        },
        "statements": {s: sum(1 for _, ss in known if ss[s]) for s in llm.STATEMENTS},
        "figures": {k: sum(1 for i in inventories if any(k in f.kinds for f in i.figures)) for k in FIGURE_KINDS},
        "tables_as_images": sum(1 for i in inventories if i.tables.image),
        "supplements": sum(1 for i in inventories if i.supplements),
        "roc_curve": sum(1 for i in inventories if i.roc_curve),
        "roc_without_printed_values": {
            "papers": sum(1 for i in inventories if i.roc_without_printed_values),
            "unknown": sum(1 for i in inventories if i.roc_without_printed_values is None),
        },
        "failures": {
            "papers": sum(1 for i in inventories if i.failures),
            "places": len(failures),
            "by_reason": {r: sum(f.reason == r for f in failures) for r in reasons},
        },
    }


def load(directory: Path) -> list[Inventory]:
    """The per-paper inventories stored in a directory (summary.json aside)."""
    return [Inventory.model_validate_json(p.read_text(encoding="utf-8"))
            for p in sorted(directory.glob("*.json")) if p.name != "summary.json"]


def run_inventory(papers: Path, out: Path = DEFAULT_OUT, *, model: llm.ModelArg,
                  settings: Mapping[str, Any] | None = None,
                  cache_dir: Path | str = llm.DEFAULT_CACHE_DIR) -> dict[str, object]:
    """Take the inventory of every `<document>.xml` in `papers`: write
    `<document>.json` per paper and `summary.json` under `out`; return the
    summary. Raises ModelCallError if the model cannot be reached."""
    out.mkdir(parents=True, exist_ok=True)
    inventories = []
    for path in sorted(papers.glob("*.xml")):
        inv = take_inventory(parse_jats(path.read_bytes(), source=path.name), model=model, settings=settings,
                             cache_dir=cache_dir)
        (out / f"{path.stem}.json").write_text(inv.model_dump_json(indent=1) + "\n", encoding="utf-8")
        inventories.append(inv)
    summary = summarise(inventories)
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def _model(name: str) -> llm.ModelArg:
    """The model to call, by "provider:model id" (a seam for tests)."""
    return name


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="python -m dtacheck.pipeline.inventory",
        description="Take the inventory (issue #47) of every <document>.xml in PAPERS.")
    p.add_argument("papers", type=Path, help="directory of JATS documents, <document>.xml")
    p.add_argument("--model", required=True, help='"provider:model id", e.g. "anthropic:claude-opus-5-5"')
    p.add_argument("--out", type=Path, default=DEFAULT_OUT, help=f"where inventories go (default {DEFAULT_OUT})")
    p.add_argument("--cache", type=Path, default=llm.DEFAULT_CACHE_DIR,
                   help=f"the LLM cache (default {llm.DEFAULT_CACHE_DIR})")
    args = p.parse_args(argv)
    summary = run_inventory(args.papers, args.out, model=_model(args.model), cache_dir=args.cache)
    roc = summary["roc_without_printed_values"]
    print(f"{summary['papers']} papers ({summary['unknown']} unknown); inventories and summary.json in {args.out}")
    print(f"  ROC curve: {summary['roc_curve']}; ROC curve without printed values: {roc['papers']}"  # type: ignore[index]
          f" ({roc['unknown']} unknown)")  # type: ignore[index]
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
