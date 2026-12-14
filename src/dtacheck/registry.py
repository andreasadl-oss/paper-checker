"""The single registry of checks.

One entry per check: its name, a one-line description, where it comes from
(catalogue number and book section), whether it is thesis core, its public
function and its inputs. The CLI lists and dispatches from this registry,
and each check reads its own experimental label from it, so picking the
thesis core later changes only this file (docs/adr/0001).

Functions are named by import path, not imported here, so check modules can
import the registry without a cycle.
"""

from __future__ import annotations

from dataclasses import dataclass
from importlib import import_module
from typing import Callable, Literal, Mapping

from dtacheck.result import CheckResult

__all__ = ["Input", "CheckSpec", "REGISTRY"]


@dataclass(frozen=True)
class Input:
    """One keyword argument of a check's public function.

    kind "count" is a true whole number (an int); kind "reported" is a value
    as printed (a `Reported`, built from text so precision is kept); kind
    "named-counts" is a mapping from a name the user chooses to a true whole
    number; kind "relations" is a list of relation texts ("a = b + c").
    """

    name: str
    kind: Literal["count", "reported", "named-counts", "relations"]
    help: str
    required: bool = False


@dataclass(frozen=True)
class CheckSpec:
    name: str
    description: str  # one line
    source: str  # catalogue number and book section
    thesis_core: bool
    function: str  # "module:attribute"
    inputs: tuple[Input, ...]
    requires: str = ""  # which inputs are needed, when that is not one fixed set

    @property
    def experimental(self) -> bool:
        return not self.thesis_core

    def load(self) -> Callable[..., CheckResult]:
        module, attr = self.function.split(":")
        fn: Callable[..., CheckResult] = getattr(import_module(module), attr)
        return fn


def _metric(name: str, what: str) -> Input:
    return Input(name, "reported", f"reported {what}, as printed (e.g. 87, 87.0%, .87)")


_SPECS = (
    CheckSpec(
        name="two-by-two",
        description="Is there a whole-number 2x2 table that reproduces every reported metric?",
        source="catalogue #1; Heathers (2025) §4.4.3, Reconstructing contingency tables",
        thesis_core=True,
        function="dtacheck.checks.contingency:check_two_by_two",
        inputs=(
            Input("n_pos", "count", "participants with the target condition (reference standard)"),
            Input("n_neg", "count", "participants without the target condition"),
            Input("n_total", "count", "total participants; if group sizes are unknown, every split is tried"),
            _metric("sensitivity", "sensitivity"),
            _metric("specificity", "specificity"),
            _metric("ppv", "positive predictive value"),
            _metric("npv", "negative predictive value"),
            _metric("accuracy", "accuracy"),
            _metric("prevalence", "prevalence"),
        ),
        requires="n_pos and n_neg, or n_total; at least one metric to test",
    ),
    CheckSpec(
        name="participant-flow",
        description="Do the participant-flow counts add up the way the paper says they should?",
        source="catalogue #2; Heathers (2025) §4.1.3, Sample and cell size mysteries",
        thesis_core=False,
        function="dtacheck.checks.participant_flow:check_participant_flow",
        inputs=(
            Input(
                "counts",
                "named-counts",
                "named whole-number counts from the flow, e.g. enrolled=984 excluded=45",
            ),
            Input(
                "relations",
                "relations",
                "totals and the parts that should add up to them, "
                "e.g. 'enrolled = excluded + analysed'",
            ),
        ),
        requires="the counts, and at least one relation naming only those counts",
    ),
)

REGISTRY: Mapping[str, CheckSpec] = {spec.name: spec for spec in _SPECS}
