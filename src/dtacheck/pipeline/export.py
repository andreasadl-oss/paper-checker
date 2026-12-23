"""A verified paper record as a `paper.toml` (issue #46).

Manual mode's format (README, "Many checks for one paper"), so pipeline
output and hand labels share one format, and any paper can be re-run or
corrected by hand with `dtacheck run`. Each `[[check]]` entry is one of the
mapper's calls, its label naming the item (a comparison, summary, test, regression
row or frequency row) and the occurrences used;
each variant of a variant group is its own entry, labelled `variant i/n
of <field>`. A declaration a rule derived (ADR 0015) is written with a
comment naming the rule and its places. Units the mapper could not map, and variants that are input
errors, are listed as comments at the end.
"""

from __future__ import annotations

import json
from typing import Iterable

from dtacheck.cli import Entry
from dtacheck.pipeline.mapper import Call, Unmapped, VariantGroup, map_record
from dtacheck.pipeline.occurrences import where
from dtacheck.registry import REGISTRY
from dtacheck.schema.provenance import VerifiedRecord

__all__ = ["entries", "to_toml"]


def _string(text: str) -> str:
    # A JSON string is a TOML basic string (the same escapes).
    return json.dumps(text, ensure_ascii=False)


def _value(v: object) -> str:
    """A value as TOML: a count, a printed string, a list (a table's rows,
    the groups of a one-way ANOVA) or an inline table (one group)."""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, str):
        return _string(v)
    if isinstance(v, list):
        return "[" + ", ".join(_value(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{ " + ", ".join(f"{k} = {_value(x)}" for k, x in v.items()) + " }"
    raise TypeError(f"no TOML for {v!r}")


def entries(calls: Iterable[Call]) -> list[Entry]:
    """The calls as the entries `dtacheck run` makes of a paper.toml."""
    return [Entry(c.label, REGISTRY[c.check], dict(c.values), c.percent) for c in calls]


def to_toml(record: VerifiedRecord) -> str:
    """The paper.toml of a verified record: `paper` is its document id."""
    mapped = map_record(record)
    blocks = [f"paper = {_string(record.document)}\n"]
    for c in mapped.all_calls:
        lines = ["[[check]]", f"label = {_string(c.label)}", f"kind = {_string(c.check)}"]
        if c.percent:
            lines.append("percent = true")
        if c.declared:
            rests = "; ".join(f"{fact}: {', '.join(where(p) for p in places)}" for fact, places in c.declared.places.items())
            lines.append(f"# declared by rule {c.declared.rule} ({rests})")
        if c.check == "cutoff-table":
            lines.append("# loosest cutoff first; the pipeline flags it only if the reversed order does not fit either")
        lines += [f"{name} = {_value(v)}" for name, v in c.values.items()]
        blocks.append("\n".join(lines) + "\n")
    not_mapped: list[Unmapped] = []
    for u in mapped.units:
        if isinstance(u, Unmapped):
            not_mapped.append(u)
        elif isinstance(u, VariantGroup):
            not_mapped += [v for v in u.variants if isinstance(v, Unmapped)]
    if not_mapped:
        lines = ["# Not mapped:"]
        for u in not_mapped:
            unit = u.check + (f" {u.metric}" if u.metric else "") + (f", {u.variant.label}" if u.variant else "")
            lines.append(f"# {u.item}, {unit}: {u.reason} ({u.not_declared.blocker if u.not_declared else ', '.join(u.fields)})")
        blocks.append("\n".join(lines) + "\n")
    return "\n".join(blocks)
