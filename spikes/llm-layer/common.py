"""Shared parts of spike #40: the toy output schema, the prompt, recording
and scoring. Throwaway code: not part of the package, not tested.

The schema mimics what #43's paper record will hold: every value is the
string as printed plus a provenance pointer into the normalised document
(a table cell by table id + row + column, counted from 0 with header rows
included, or a character span inside one paragraph).
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import time
import unicodedata
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))  # the JATS adapter (#42), stdlib only

from dtacheck.adapters.jats import Document, parse_jats  # noqa: E402

FIXTURE = HERE / "fixture.xml"
OUT = REPO / "data" / "private" / "spike-40"

MISTRAL_MODEL = "mistral-large-2512"  # dated id, not an alias
CLAUDE_MODEL = "claude-opus-5-5"  # Claude 4.6+ ids carry no date suffix; this is the pinned id


# --- Output schema ----------------------------------------------------------------------------

class CellRef(BaseModel):
    kind: Literal["cell"]
    table: str = Field(description="Table id, e.g. 't1'.")
    row: int = Field(description="Row index from 0, header rows included.")
    col: int = Field(description="Column index from 0.")


class SpanRef(BaseModel):
    kind: Literal["span"]
    paragraph: str = Field(description="Paragraph id, e.g. 'p2'.")
    start: int = Field(description="Start offset (0-based) into that paragraph's text.")
    end: int = Field(description="End offset (exclusive) into that paragraph's text.")


class Value(BaseModel):
    printed: str = Field(description="The value exactly as printed in the source. Never computed or reformatted.")
    source: CellRef | SpanRef


class Estimate(BaseModel):
    point: Value
    ci_lower: Value | None
    ci_upper: Value | None


class IndexTestResult(BaseModel):
    index_test: Value = Field(description="The index test's name as printed.")
    tp: Value | None
    fp: Value | None
    fn: Value | None
    tn: Value | None
    n_with_condition: Value | None = Field(description="Participants with the target condition by the reference standard.")
    n_without_condition: Value | None
    n_total: Value | None
    sensitivity: Estimate | None
    specificity: Estimate | None


class Extraction(BaseModel):
    results: list[IndexTestResult] = Field(description="One entry per index test.")


# --- Prompt -----------------------------------------------------------------------------------

INSTRUCTIONS = """\
You extract reported numbers from a diagnostic test accuracy study. You do not judge,
check or compute anything.

For each index test compared against the reference standard, return the values that are
printed in the document: TP, FP, FN, TN, the number of participants with and without the
target condition and in total, and sensitivity and specificity with their 95% CI bounds.

For every value give:
- printed: the characters exactly as printed (copy them; do not compute, round, convert
  units or change the decimal mark);
- source: where it is printed, either a table cell {kind: "cell", table, row, col}
  (row and column counted from 0, header rows included, as labelled below) or a span of
  one paragraph {kind: "span", paragraph, start, end} (0-based character offsets into that
  paragraph's text, end exclusive).

Prefer a table cell when the value is printed in a table. If a value is not printed
anywhere, return null for it; never derive it from other numbers."""


def load_document() -> Document:
    return parse_jats(FIXTURE.read_bytes(), source=FIXTURE.name)


def render(doc: Document) -> str:
    """The normalised document as the model sees it."""
    titles = {s.id: s.title or s.part for s in doc.sections}
    out = [f"TITLE: {doc.title}", ""]
    for p in doc.paragraphs:
        out.append(f"PARAGRAPH {p.id} (section: {titles.get(p.section, p.section)}):")
        out.append(p.text)
        out.append("")
    for t in doc.tables:
        out.append(f"TABLE {t.id}: {t.label or ''} {t.caption}".strip())
        for r in range(t.n_rows):
            cells = " | ".join(f"[col {c.col}] {c.text}" for c in t.row(r))
            out.append(f"row {r}: {cells}")
        out.append("")
    return "\n".join(out)


def user_prompt() -> str:
    return "DOCUMENT\n\n" + render(load_document())


def sha(text: str | bytes) -> str:
    return hashlib.sha256(text.encode() if isinstance(text, str) else text).hexdigest()[:16]


def cache_key(model: str) -> dict[str, str]:
    """What extract/ will cache on (model id + prompt hash + document hash)."""
    return {"model": model, "prompt_sha": sha(INSTRUCTIONS + Extraction.__name__ + json.dumps(Extraction.model_json_schema(), sort_keys=True)),
            "document_sha": sha(FIXTURE.read_bytes())}


def record(library: str, provider: str, run: int, payload: dict) -> Path:
    path = OUT / library / provider / f"run-{run:02d}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str, ensure_ascii=False))
    return path


def run_loop(library: str, version: str, provider: str, model: str, runs: list[int], call) -> None:
    """call() -> dict with at least ok, parsed (dict|None), raw, model_reported, error.
    Runs one at a time with a pause: the Mistral key is rate-limited, and a 429 is
    not a schema failure (such runs were re-run)."""
    for i in runs:
        time.sleep(PAUSE)
        t0 = time.time()
        try:
            result = call()
        except Exception as e:  # first-try failure of any kind is data, not a crash
            result = {"ok": False, "parsed": None, "raw": None, "model_reported": None,
                      "error": f"{type(e).__name__}: {e}"[:4000]}
        result.update(library=library, library_version=version, provider=provider,
                      model_requested=model, run=i, seconds=round(time.time() - t0, 2),
                      cache_key=cache_key(model))
        path = record(library, provider, i, result)
        print(f"{library} {provider} run {i}: ok={result['ok']} {result.get('error') or ''}"[:300], "->", path.name, flush=True)


PAUSE = 3.0


def parse_args(argv: list[str]) -> tuple[str, list[int]]:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("provider", choices=["mistral", "claude"])
    ap.add_argument("-n", type=int, default=20)
    ap.add_argument("--runs", type=int, nargs="*", help="re-run only these run numbers")
    a = ap.parse_args(argv)
    return a.provider, a.runs or list(range(1, a.n + 1))
