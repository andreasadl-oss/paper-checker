"""Participant-flow reconciliation (catalogue check #2).

Question answered: do the counts a paper reports for its participant flow
(enrolled, excluded for each reason, analysed, n_pos / n_neg, ...) add up
the way the paper says they should?

The user names the counts and declares the relations between them, each a
total and the parts that should add up to it ("enrolled = excluded +
analysed"). Relations are never guessed. A relation that fails is reported
with its gap, (sum of parts) - total, the sign convention of the book: a
positive gap means the parts add up to more than the total, a negative one
that some participants are unaccounted for.

A failing relation is a fact about the numbers, not a judgement about the
authors: an unreported exclusion, a typo or a count taken from a different
analysis produces the same result.

Implements Heathers (2025) §4.1.3, "Sample and cell size mysteries".

This module is pure: no I/O, no LLM, whole-number arithmetic throughout.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping, Sequence

from dtacheck.errors import InputError
from dtacheck.registry import REGISTRY
from dtacheck.result import CheckResult, Tier

__all__ = ["Relation", "Gap", "FlowResult", "check_participant_flow"]

NAME = "participant-flow"
_FORM = "write a relation as TOTAL = PART + PART + ..."


def _valid_name(name: str) -> bool:
    return bool(name) and name == name.strip() and "=" not in name and "+" not in name


@dataclass(frozen=True)
class Relation:
    """A total and the parts that should add up to it, by count name."""

    total: str
    parts: tuple[str, ...]

    @classmethod
    def parse(cls, text: str) -> Relation:
        """Read "total = part + part + ...", spacing free."""
        sides = text.split("=")
        if len(sides) != 2:
            raise InputError(f"cannot read relation {text!r}: {_FORM}")
        total = sides[0].strip()
        parts = tuple(p.strip() for p in sides[1].split("+"))
        if not total or not all(parts):
            raise InputError(f"cannot read relation {text!r}: {_FORM}")
        return cls(total, parts)

    def __str__(self) -> str:
        return f"{self.total} = {' + '.join(self.parts)}"


@dataclass(frozen=True)
class Gap:
    """A relation that does not hold, and by how much."""

    relation: Relation
    parts_sum: int
    total_count: int  # the count named by relation.total
    gap: int  # parts_sum - total_count

    def __str__(self) -> str:
        return (
            f"{self.relation}: parts add up to {self.parts_sum}, "
            f"total is {self.total_count}, gap {self.gap:+d}"
        )


@dataclass(kw_only=True)
class FlowResult(CheckResult):
    failing: list[Gap] = field(default_factory=list)  # every relation that fails
    holding: list[Relation] = field(default_factory=list)  # every relation that holds


def _check_counts(counts: Mapping[str, int]) -> None:
    for name, value in counts.items():
        if not isinstance(name, str) or not _valid_name(name):
            raise InputError(
                f"{name!r} cannot be used as a count name: it must be non-empty "
                "text without '=' or '+' and without leading or trailing spaces"
            )
        if isinstance(value, bool) or not isinstance(value, int):
            raise InputError(f"count {name} must be a whole number, got {value!r}")
        if value < 0:
            raise InputError(f"count {name} must not be negative (got {value})")


def _read_relations(
    relations: Sequence[Relation | str], counts: Mapping[str, int]
) -> list[Relation]:
    if isinstance(relations, str):
        raise InputError("give relations as a list, one relation per item")
    read = []
    for item in relations:
        rel = item if isinstance(item, Relation) else Relation.parse(item)
        names = (rel.total, *rel.parts)
        twice = sorted({n for n in names if names.count(n) > 1})
        if twice:
            raise InputError(f"relation {str(rel)!r} names {', '.join(twice)} twice")
        missing = [n for n in names if n not in counts]
        if missing:
            raise InputError(
                f"relation {str(rel)!r} names {', '.join(missing)}, "
                "which is not among the counts given"
            )
        read.append(rel)
    return read


def check_participant_flow(
    *,
    counts: Mapping[str, int] | None = None,
    relations: Sequence[Relation | str] = (),
) -> FlowResult:
    """Return whether every declared relation between named counts holds.

    counts maps a name to a true whole number ("enrolled": 984). Each
    relation is a `Relation` or its text form "total = part + part + ...",
    naming only counts given. A relation that names a count not given is an
    input error, never a pass.

    Implements Heathers (2025) §4.1.3, "Sample and cell size mysteries".
    """
    counts = dict(counts or {})
    _check_counts(counts)
    rels = _read_relations(relations, counts)
    experimental = REGISTRY[NAME].experimental
    if not rels:
        return FlowResult(
            tier=Tier.NOT_CHECKABLE,
            experimental=experimental,
            explanation=(
                "No relation between the counts was declared, so there is nothing "
                "to test. Declare which counts should add up to which total."
            ),
        )
    tested = tuple(dict.fromkeys(n for r in rels for n in (r.total, *r.parts)))
    failing, holding = [], []
    for rel in rels:
        parts_sum = sum(counts[p] for p in rel.parts)
        total = counts[rel.total]
        if parts_sum == total:
            holding.append(rel)
        else:
            failing.append(Gap(rel, parts_sum, total, parts_sum - total))
    if failing:
        tier = Tier.INFEASIBLE
        explanation = (
            f"{len(failing)} of {len(rels)} declared relation(s) do not add up; "
            "each is listed with its gap, (sum of parts) - total."
        )
    else:
        tier = Tier.FEASIBLE
        explanation = f"All {len(rels)} declared relation(s) add up exactly."
    return FlowResult(
        tier=tier,
        inputs_tested=tested,
        experimental=experimental,
        explanation=explanation,
        failing=failing,
        holding=holding,
    )
