"""The provenance check: is each printed value where its pointer says?
(issue #43; docs/paper-record.md)

A value is kept only if its printed string, normalised, occurs as a token in
exactly the cell, paragraph or table footnote it points to, normalised the
same way. Otherwise it is dropped as an **extraction failure**, with a
reason, and counted. It is never repaired and never looked for elsewhere.
Only the JATS body is read (spec #54): a pointer into the abstract fails.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import Field, field_validator

from dtacheck.adapters.jats import Document
from dtacheck.schema.record import (
    SCHEMA_VERSION, VALUE_FIELDS, CellPointer, Comparison, FootnotePointer, PaperRecord, Printed,
    Qualifier, TextPointer, _Model, _unique_ids,
)

__all__ = ["REASONS", "Failure", "Verified", "VerifiedRecord", "normalise", "verify"]

# --- Normalisation ---------------------------------------------------------------------------

# Whitespace, including the no-break, thin and narrow spaces typesetters use.
_SPACE_CHARS = " \t\n\r\f\v\u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u202f\u205f\u3000"
_SPACE = re.compile(f"[{_SPACE_CHARS}]+")
# Minus-sign variants, and the en dash (as a minus sign or in a range; see
# docs/paper-record.md, "The en dash"), all read as ASCII "-".
_MINUS = dict.fromkeys(map(ord, "\u2212\u2012\u2013\ufe63\uff0d"), "-")
_MIDDLE_DOT = "\u00b7"


def _normalise(text: str) -> tuple[str, list[int]]:
    """The normalised text, and for each of its characters the index in
    `text` it comes from, plus one last entry: the end of the kept text."""
    out: list[str] = []
    where: list[int] = []
    pos = len(text) - len(text.lstrip(_SPACE_CHARS))
    end = len(text.rstrip(_SPACE_CHARS))
    while pos < end:
        if m := _SPACE.match(text, pos):
            if text[m.end():m.end() + 1] != "%":  # "87 %" reads as "87%"
                out.append(" ")
                where.append(pos)
            pos = m.end()
            continue
        ch = text[pos].translate(_MINUS)
        if ch == _MIDDLE_DOT or (ch == "," and out and out[-1].isdigit() and text[pos + 1:pos + 2].isdigit()):
            ch = "."
        out.append(ch)
        where.append(pos)
        pos += 1
    where.append(end)
    return "".join(out), where


def normalise(text: str) -> str:
    """Whitespace runs to one space (ends stripped), and none right before
    "%"; minus-sign variants and the en dash to "-"; a middle dot, and a
    comma between digits, to "."."""
    return _normalise(text)[0]


def _is_token(target: str, start: int, end: int, printed: str) -> bool:
    """Whether target[start:end] (normalised) stands alone as printed: no
    digit or decimal mark right before it, no digit or decimal mark plus
    digit right after it, and no minus sign right before it that the printed
    value leaves out. A "-" right after a digit joins a range ("82-90")."""
    before = target[start - 1] if start else ""
    if before.isdigit() or before == ".":
        return False
    if before == "-" and not printed.startswith("-") and not (start >= 2 and target[start - 2].isdigit()):
        return False
    after = target[end:end + 2]
    return not (after[:1].isdigit() or (after[:1] == "." and after[1:2].isdigit()))


def _find(printed: str, target: str) -> tuple[int, int] | None:
    """The first token match of `printed` in `target`, as offsets into the
    target as given (not normalised); None if there is none."""
    needle = normalise(printed)
    hay, where = _normalise(target)
    start = hay.find(needle) if needle else -1
    while start >= 0:
        end = start + len(needle)
        if _is_token(hay, start, end, needle):
            return where[start], where[end - 1] + 1
        start = hay.find(needle, start + 1)
    return None


# --- Results ---------------------------------------------------------------------------------

Reason = Literal["absent", "no-such-target", "not-body"]
REASONS: tuple[Reason, ...] = ("absent", "no-such-target", "not-body")


class Verified(Printed):
    """A printed value found where its pointer says: `found` is exactly what
    the target has at [start, end), offsets into the cell's, paragraph's or
    footnote's text."""
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    found: str


class Failure(_Model):
    """An extraction failure: a value dropped because it is not where its
    pointer says. `field` names it in its comparison ("sensitivity",
    "qualifiers[0]")."""
    comparison: str
    field: str
    text: str
    source: CellPointer | TextPointer | FootnotePointer = Field(discriminator="kind")
    reason: Reason


class VerifiedRecord(_Model):
    """A paper record after the provenance check: only verified values, and
    every value dropped, with its reason."""
    schema_version: Literal[1] = 1  # SCHEMA_VERSION
    document: str
    comparisons: list[Comparison[Verified]]
    failures: list[Failure] = []

    _ids = field_validator("comparisons")(_unique_ids)

    def failure_counts(self) -> dict[str, int]:
        """Extraction failures in this paper, per reason (every reason listed)."""
        return {r: sum(f.reason == r for f in self.failures) for r in REASONS}

    @property
    def n_failures(self) -> int:
        return len(self.failures)


# --- The check -------------------------------------------------------------------------------

def _target(source: CellPointer | TextPointer | FootnotePointer, doc: Document) -> str | Reason:
    """The text a pointer points to, or why there is none to read."""
    parts = {s.id: s.part for s in doc.sections}
    try:
        if isinstance(source, TextPointer):
            p = doc.paragraph(source.paragraph)
            return p.text if parts.get(p.section) == "body" else "not-body"
        table = doc.table(source.table)
        # A table outside any section (floats-group, back) counts as body.
        if table.section is not None and parts.get(table.section) != "body":
            return "not-body"
        if isinstance(source, CellPointer):
            return table.cell(source.row, source.col).text
        return table.footnote(source.footnote).text
    except KeyError:
        return "no-such-target"


def _check(value: Printed, doc: Document) -> Verified | Reason:
    target = _target(value.source, doc)
    if target in REASONS:
        return target  # type: ignore[return-value]
    span = _find(value.text, target)
    if span is None:
        return "absent"
    start, end = span
    return Verified(text=value.text, source=value.source, start=start, end=end, found=target[start:end])


def verify(record: PaperRecord, document: Document) -> VerifiedRecord:
    """Check every value of a paper record against its normalised document.
    A value that is not where it points is dropped and recorded as an
    extraction failure; nothing is repaired or searched for elsewhere."""
    if record.document != document.id:
        raise ValueError(f"the record is for {record.document!r}, the document is {document.id!r}")
    failures: list[Failure] = []

    def check(c: Comparison, name: str, value: Printed) -> Verified | None:
        result = _check(value, document)
        if isinstance(result, Verified):
            return result
        failures.append(Failure(comparison=c.id, field=name, text=value.text, source=value.source, reason=result))
        return None

    comparisons: list[Comparison[Verified]] = []
    for c in record.comparisons:
        kept: dict[str, object] = {"id": c.id}
        for name in ("index_test", "reference_standard") + VALUE_FIELDS:
            if (value := getattr(c, name)) is not None:
                kept[name] = check(c, name, value)
        # A qualifier that fails is dropped from the list; its failure keeps
        # the comparison id, so a mapper can tell the comparison is incomplete.
        kept["qualifiers"] = [
            Qualifier[Verified](kind=q.kind, value=v)
            for k, q in enumerate(c.qualifiers)
            if (v := check(c, f"qualifiers[{k}]", q.value)) is not None
        ]
        comparisons.append(Comparison[Verified].model_validate(kept))
    return VerifiedRecord(document=record.document, comparisons=comparisons, failures=failures)
