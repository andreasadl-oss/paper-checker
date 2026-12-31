"""An item's printed values as the mapper and the rules read them: the kind
of each field, the scale each occurrence is on (#66), and a short name for
each place. Shared by mapper.py, rules.py and agreement.py.
"""

from __future__ import annotations

from dtacheck.errors import InputError
from dtacheck.pipeline.read import Kind, agree, decided, most_precise, read, scale_contradicted
from dtacheck.schema.provenance import Verified, normalise
from dtacheck.schema.record import FIELD_KINDS, FrequencyGroup, FrequencyRow, Item, Pointer

__all__ = ["covers", "field_kind", "printed_values", "scale_beside", "scale_covers", "scale_places", "stated_percent", "where"]


def where(p: Pointer) -> str:
    """A short name for a place: `t1[1,2]` (a cell), `p3` (a paragraph),
    `t1 caption`, `t1 footnote fn1`, `f1 caption` (a figure)."""
    if p.kind == "cell":
        return f"{p.table}[{p.row},{p.col}]"
    if p.kind == "text":
        return p.paragraph
    if p.kind == "caption":
        return f"{p.table} caption"
    if p.kind == "footnote":
        return f"{p.table} footnote {p.footnote}"
    return f"{p.figure} caption"


def field_kind(field: str) -> Kind:
    """How a record field's printed strings are read (read.py): a count, a
    proportion (a DTA metric or CI limit), a measure (a summary's statistic,
    #67, a test statistic, #68, or a regression row's coefficient, SE, CI
    limit or statistic, #69), a p or a sidedness (#68). A field of a
    summary a test compares is named `<summary id>.<field>` ("s1.mean"), a
    cell of a test's counts `counts[i][j]`. Kinds are declared per item
    type (`KINDS` on the record's models); a field none declares is an
    error, never a guess."""
    name = field.rsplit(".", 1)[-1]
    if name.startswith("counts["):
        return "count"
    try:
        return FIELD_KINDS[name]
    except KeyError:
        raise ValueError(f"no item type declares a kind for the field {field!r}") from None


def covers(scale: Verified, occurrence: Pointer) -> bool:
    """Whether a stated scale covers a value printed at `occurrence`. A
    header cell's covers a cell below it in a column it spans; a row
    label's (a body cell in the table's leading label columns, #66) covers
    a cell to its right in a row it spans; any other cell's covers nothing
    else. A table's caption or footnote covers all its cells; a scale
    elsewhere covers its own place."""
    at = scale.source
    if at.kind in ("caption", "footnote"):
        return occurrence.kind == "cell" and occurrence.table == at.table
    if at.kind == "cell":
        if occurrence.kind != "cell" or occurrence.table != at.table or scale.slots is None:
            return False
        row, col, rowspan, colspan = scale.slots
        above = scale.header and row + rowspan <= occurrence.row and col <= occurrence.col < col + colspan
        beside = scale.row_label and row <= occurrence.row < row + rowspan and occurrence.col >= col + colspan
        return above or beside
    return occurrence == at


def scale_covers(c: Item, scale: Verified, o: Verified) -> bool:
    """Whether an item's stated scale covers one of its values (`covers`).
    For a frequency row (#49) so does a heading above its row that prints
    its variable ("Sex, n (%)" above "Women" and "Men")."""
    if covers(scale, o.source):
        return True
    return (isinstance(c, FrequencyRow) and o.around is not None
            and o.source.kind == "cell" and scale.source.kind == "cell" and scale.source.table == o.source.table
            and any(row == scale.source.row for row, _ in o.around.headings)
            and any(v.source == scale.source for v in c.variable))


def stated_percent(c: Item, field: str) -> list[bool]:
    """For each occurrence of a field, whether a verified stated scale
    covers it (always false for a count)."""
    scales = c.scales().get(field, [])
    return [any(scale_covers(c, s, o) for s in scales) for o in getattr(c, field)]


def scale_beside(c: Item, field: str) -> list[tuple[Verified, Verified]]:
    """Each value of a proportion field printed without its own "%" that no
    stated scale covers, though one stands in its table row, with that scale
    (#66, decided 2026-12-23). Whether the "%" is about the value is not
    sure, so its scale is an input error, not left to the guess."""
    def beside(s: Verified, o: Verified) -> bool:
        if s.source.kind != "cell" or o.source.kind != "cell" or s.source.table != o.source.table:
            return False
        if s.slots is None or o.slots is None:
            return False
        (a, _, high, _), (b, _, tall, _) = s.slots, o.slots
        return a < b + tall and b < a + high

    scales = c.scales().get(field, [])
    return [(o, s) for o in getattr(c, field)
            if not normalise(o.text).endswith("%") and not any(scale_covers(c, s, o) for s in scales)
            for s in [s for s in scales if beside(s, o)][:1]]


def scale_places(c: Item, field: str, places: tuple[Pointer, ...]) -> tuple[Pointer, ...]:
    """The stated scales covering any of these places of the field."""
    covered = [o for o in getattr(c, field) if o.source in places]
    return tuple(s.source for s in c.scales().get(field, []) if any(scale_covers(c, s, o) for o in covered))


def printed_values(c: Item | FrequencyGroup[Verified], field: str) -> list[str]:
    """A field's distinct printed values, read and on their decided scale:
    one (the most precise) if its places agree, several if they differ,
    none if it is absent or cannot be read (an input error of its own
    unit). For values of another item than the one being mapped."""
    occurrences: list[Verified] = getattr(c, field)
    if not occurrences:
        return []
    kind = field_kind(field)
    try:
        values = [read(o.text, kind) for o in occurrences]
    except InputError:
        return []
    if kind == "proportion":
        assert not isinstance(c, FrequencyGroup)
        stated = stated_percent(c, field)
        if scale_contradicted(values, stated) or scale_beside(c, field):
            return []
        values = decided(values, stated)
    if agree(values, kind) == "agree":
        return [values[most_precise(values, kind, [o.source.kind == "cell" for o in occurrences])]]
    return list(dict.fromkeys(values))
