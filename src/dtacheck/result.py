"""The part of a result that every check shares.

Each check returns its own result type, a subclass of `CheckResult` that
adds that check's evidence (witness tables, recomputed ranges, ...). The
common part is what lets results be tabulated across checks.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from enum import Enum
from typing import Any

__all__ = ["Tier", "Note", "CheckResult"]


class Tier(Enum):
    """How a check's result counts (docs/adr/0003). Only INFEASIBLE is a flag."""

    INFEASIBLE = "infeasible"  # tier 1: no reading of the numbers fits
    UNUSUAL_ROUNDING = "unusual_rounding"  # tier 2: fits only if a value was truncated or rounded twice
    FEASIBLE = "feasible"  # tier 3: fits under conventional rounding
    NOT_CHECKABLE = "not_checkable"  # nothing to test against


@dataclass(frozen=True)
class Note:
    """A caveat a reader should see next to a result. Not a tier: it never
    changes whether the numbers can all be true, and it does not count as
    a flag (docs/adr/0003). `code` is a short fixed name, for counting;
    `text` says what to do."""

    code: str
    text: str

    def __str__(self) -> str:
        return f"{self.text} [{self.code}]"


@dataclass(kw_only=True)
class CheckResult:
    tier: Tier
    inputs_tested: tuple[str, ...] = ()  # names of the reported values actually tested
    experimental: bool = True  # outside the thesis core (docs/adr/0001)
    explanation: str = ""
    notes: tuple[Note, ...] = ()  # caveats that are not flags

    def evidence(self) -> dict[str, Any]:
        """The check-specific fields, by name."""
        common = {f.name for f in fields(CheckResult)}
        return {f.name: getattr(self, f.name) for f in fields(self) if f.name not in common}
