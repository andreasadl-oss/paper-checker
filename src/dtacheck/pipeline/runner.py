"""The pipeline runner and the corpus summary (issue #46).

For each paper record (JSON) in a directory, with its JATS document named
`<document>.xml` (the corpus download's naming) in another: verify (#43),
map, run each call, and write the paper's results as JSON in the schema of
`dtacheck run --json`, with these fields added (new fields need no schema
bump):

- per result: `comparison` (its id), `declaration_source` (ADR 0014;
  `none` for two-by-two and sens-spec-ci) and `sources` (each record field
  used -> the places its occurrences came from);
- per paper: `extraction_failures` (each occurrence dropped by the
  provenance check), `not_mapped` (each extracted unit no call was made
  for, and why) and `input_errors` (calls the check refused).

Then a **corpus summary**, per check and stage, each counted as papers,
comparisons and calls (a unit is one potential call: a comparison for
two-by-two, a comparison's CI for one metric for sens-spec-ci):

    present        from the inventory (#47, not built yet): null
    extracted      units with a value that passed the provenance check
    not_mapped     per reason: input-error, occurrences-differ, missing-group-size
    mapped         units that became a call
    input_errors   calls the check refused as an input error
    results        calls that gave a result (any tier)
    checked        results other than NOT_CHECKABLE (something was tested)
    tiers          results per tier, every tier listed
    notes          results per note code
    flags          tier-1 results only (GLOSSARY: result vs flag)

and the extraction failures, overall and per check (occurrences in the
fields the check takes).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from pydantic import ValidationError

from dtacheck.adapters.jats import Document, parse_jats
from dtacheck.cli import Outcome, evaluate, results_document
from dtacheck.errors import InputError
from dtacheck.pipeline.export import entries
from dtacheck.pipeline.mapper import CHECKS, DECLARATION_SOURCE, Call, Mapped, map_record, where
from dtacheck.result import Tier
from dtacheck.schema.provenance import REASONS, VerifiedRecord, verify
from dtacheck.schema.record import CI_FIELDS, PaperRecord

__all__ = ["DEFAULT_OUT", "PaperRun", "run_corpus", "run_paper", "summarise"]

DEFAULT_OUT = Path("data/private/pipeline/results")  # git-ignored (ADR 0010, 0011)
SUMMARY_VERSION = 1

_TWO_BY_TWO_FIELDS = (
    "n_pos", "n_neg", "n_total", "sensitivity", "specificity", "ppv", "npv", "accuracy", "prevalence",
    "tp", "fp", "fn", "tn",
)
# The record fields each check takes, for its extraction-failure count.
_FIELDS = {
    "two-by-two": set(_TWO_BY_TWO_FIELDS),
    "sens-spec-ci": set(_TWO_BY_TWO_FIELDS) | {f for f in CI_FIELDS if f.split("_ci_")[0] in ("sensitivity", "specificity")},
}


@dataclass(frozen=True)
class PaperRun:
    """One paper through the pipeline."""

    name: str  # the record file's stem
    record: VerifiedRecord
    mapped: Mapped
    outcomes: tuple[tuple[Call, Outcome], ...]
    input_errors: tuple[tuple[Call, str], ...]

    def to_json(self) -> dict[str, object]:
        doc = results_document([o for _, o in self.outcomes], self.record.document, summary=True)
        for result, (call, _) in zip(doc["results"], self.outcomes):  # type: ignore[call-overload]
            result["comparison"] = call.comparison
            result["declaration_source"] = call.declaration_source
            result["sources"] = {f: [where(p) for p in places] for f, places in call.sources.items()}
        doc["extraction_failures"] = [f.model_dump(mode="json") for f in self.record.failures]
        doc["not_mapped"] = [
            {"comparison": u.comparison, "check": u.check, "metric": u.metric, "reason": u.reason,
             "fields": list(u.fields), "detail": u.detail}
            for u in self.mapped.unmapped
        ]
        doc["input_errors"] = [
            {"comparison": c.comparison, "check": c.check, "label": c.label, "message": message}
            for c, message in self.input_errors
        ]
        return doc


def run_paper(name: str, record: PaperRecord, document: Document) -> PaperRun:
    """Verify, map and run one paper. A call the check refuses (an input
    error) is kept apart; the others still run."""
    verified = verify(record, document)
    mapped = map_record(verified)
    outcomes: list[tuple[Call, Outcome]] = []
    errors: list[tuple[Call, str]] = []
    for call, entry in zip(mapped.calls, entries(mapped.calls)):
        try:
            outcomes.append((call, evaluate(entry)))
        except InputError as e:
            errors.append((call, str(e)))
    return PaperRun(name, verified, mapped, tuple(outcomes), tuple(errors))


# --- Summary ---------------------------------------------------------------------------------

Unit = tuple[str, str, str | None]  # (paper, comparison, metric)


def _count(units: Iterable[Unit]) -> dict[str, int]:
    units = set(units)
    return {
        "papers": len({u[0] for u in units}),
        "comparisons": len({u[:2] for u in units}),
        "calls": len(units),
    }


def _check_summary(check: str, runs: list[PaperRun]) -> dict[str, object]:
    def unit(run: PaperRun, obj: Call | object) -> Unit:
        return (run.name, obj.comparison, obj.metric)  # type: ignore[attr-defined]

    calls = [(run, c) for run in runs for c in run.mapped.calls if c.check == check]
    unmapped = [(run, u) for run in runs for u in run.mapped.unmapped if u.check == check]
    errors = [(run, c) for run in runs for c, _ in run.input_errors if c.check == check]
    results = [(run, c, o) for run in runs for c, o in run.outcomes if c.check == check]
    failures = [f for run in runs for f in run.record.failures if f.field in _FIELDS[check]]
    notes: dict[str, set[Unit]] = {}
    for run, c, o in results:
        for code in {n.code for n in o.result.notes}:
            notes.setdefault(code, set()).add(unit(run, c))
    return {
        "declaration_source": DECLARATION_SOURCE[check],
        "present": None,  # from the inventory (#47), not built yet
        "extraction_failures": {r: sum(f.reason == r for f in failures) for r in REASONS},
        "extracted": _count([unit(r, c) for r, c in calls] + [unit(r, u) for r, u in unmapped]),
        "not_mapped": {
            reason: _count(unit(r, u) for r, u in unmapped if u.reason == reason)
            for reason in ("input-error", "occurrences-differ", "missing-group-size")
        },
        "mapped": _count(unit(r, c) for r, c in calls),
        "input_errors": _count(unit(r, c) for r, c in errors),
        "results": _count(unit(r, c) for r, c, _ in results),
        "checked": _count(unit(r, c) for r, c, o in results if o.result.tier is not Tier.NOT_CHECKABLE),
        "tiers": {
            tier.value: _count(unit(r, c) for r, c, o in results if o.result.tier is tier) for tier in Tier
        },
        "notes": {code: _count(units) for code, units in sorted(notes.items())},
        "flags": _count(unit(r, c) for r, c, o in results if o.result.tier is Tier.INFEASIBLE),
    }


def summarise(runs: list[PaperRun], not_read: list[dict[str, str]]) -> dict[str, object]:
    """The corpus summary of the papers run, and of the records not read."""
    failures = [f for run in runs for f in run.record.failures]
    return {
        "summary_version": SUMMARY_VERSION,
        "papers": {"records": len(runs) + len(not_read), "read": len(runs), "not_read": len(not_read)},
        "present_from": "the inventory (#47), not built yet: every 'present' is null",
        "extraction_failures": {
            "papers": sum(1 for run in runs if run.record.failures),
            "occurrences": len(failures),
            "by_reason": {r: sum(f.reason == r for f in failures) for r in REASONS},
        },
        "checks": {check: _check_summary(check, runs) for check in CHECKS},
        "not_read": not_read,
    }


# --- Corpus ----------------------------------------------------------------------------------

def run_corpus(records: Path, papers: Path, out: Path = DEFAULT_OUT) -> dict[str, object]:
    """Run every `*.json` record in `records` against `papers/<document>.xml`;
    write `<record>.json` per paper and `summary.json` under `out`; return
    the summary. A record that cannot be read, or whose document is
    missing or does not match, is listed as not read."""
    runs: list[PaperRun] = []
    not_read: list[dict[str, str]] = []
    out.mkdir(parents=True, exist_ok=True)
    for path in sorted(records.glob("*.json")):
        try:
            record = PaperRecord.model_validate_json(path.read_text(encoding="utf-8"))
        except (OSError, ValidationError) as e:
            not_read.append({"record": path.name, "reason": f"not a paper record: {e}"})
            continue
        xml = papers / f"{record.document}.xml"
        if not xml.exists():
            not_read.append({"record": path.name, "reason": f"no document {xml.name}"})
            continue
        try:
            run = run_paper(path.stem, record, parse_jats(xml.read_bytes(), source=xml.name))
        except ValueError as e:  # not well-formed XML; a record for another document
            not_read.append({"record": path.name, "reason": str(e)})
            continue
        runs.append(run)
        (out / f"{path.stem}.json").write_text(json.dumps(run.to_json(), indent=2, ensure_ascii=False) + "\n",
                                               encoding="utf-8")
    summary = summarise(runs, not_read)
    (out / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return summary
