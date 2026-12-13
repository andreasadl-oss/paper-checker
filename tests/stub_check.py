"""A test-only experimental check, so the CLI's experimental label can be
exercised before any experimental check exists."""

from dtacheck.reported import Reported
from dtacheck.result import CheckResult, Tier


def check_stub(*, n: int, value: Reported | None = None) -> CheckResult:
    return CheckResult(
        tier=Tier.FEASIBLE,
        inputs_tested=("value",) if value else (),
        experimental=True,
        explanation="stub",
    )
