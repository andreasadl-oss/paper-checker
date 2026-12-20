"""ROC curves read from a figure (catalogue A5).

A DTA addition, not in the book. It builds on Heathers (2025) §4.4.3,
"Reconstructing contingency tables" (`dtacheck.checks.contingency`), on the
cutoff tables (catalogue A4, `dtacheck.checks.cutoff_table`) and on §7.1,
reading data from figures.

An empirical ROC curve of one test on n_pos and n_neg participants moves up
in steps of 1/n_pos and across in steps of 1/n_neg, so every corner is a
grid point (FP / n_neg, TP / n_pos): a 2x2 table at one cutoff. The check
takes points, not an image (ADR 0002): every corner of the curve, in order
from (0, 0) to (1, 1), in data units, as a person or a figure reader read
them, and a tolerance in data units that the user declares (the reader of
the spike states it as half the line width plus half a pixel;
docs/spikes/figure-reader.md). A true corner lies within the tolerance of
its read corner on each axis.

**Snapping** (issue 39, kept in the go decision on issue 36). An axis snaps
when its step is wider than twice the tolerance: then at most one grid
value lies within the tolerance of a read corner, and the corner is that
count. Otherwise the corner is the range of counts within the tolerance.
Every test below asks whether **every** curve through those counts fails
(ADR 0003: a flag is a proven impossibility, at the declared tolerance):

- (a) Grid: a corner with no count within the tolerance on an axis that
  snaps is on no grid point. (On an axis that does not snap, some count is
  always within the tolerance, so nothing is tested there.)
- (b) Order: along the curve neither TP nor FP ever falls. The corners,
  loosest cutoff first, go to cutoff-table's monotone search
  (`cutoff_table.monotone_chain`); when they fit only in the reversed order
  the flag carries the note `fits-reversed-order`.
- (c) Operating point: the tables a reported sensitivity and specificity
  allow (`contingency.fitting_tables`, rounded, or truncated for tier 2)
  must include a cutoff on the curve. When every corner snaps the curve is
  one polyline and the point must lie on it (a cutoff need not be a
  corner: it may lie on a run between two). Otherwise the point must lie,
  for some two neighbouring corners, between the lowest counts of the first
  and the highest of the second: a monotone path never leaves that box.
  A point that fits no 2x2 table on n_pos and n_neg at all is INFEASIBLE
  here, as cutoff-table flags a row whose own values fit no table: the
  operating point is the claim under test and is entered only here, so
  no other result would carry the flag. auc-grain and sens-spec-ci differ:
  there the prevalence or the table only feeds the claim under test (the
  AUC, the CI), and its own misfit belongs to `two-by-two`, so they return
  NOT_CHECKABLE (ADR 0012).
- (d) AUC: when every corner snaps, the trapezoid rule over the snapped
  corners gives the AUC exactly. Otherwise the AUC lies between the least
  and the greatest area of a monotone path through one allowed count per
  corner, each stretch between two corners bounded by its lower and upper
  staircase (found by a dynamic programme over the corners). The printed
  AUC stands for its rounding interval (ADR 0003 rounding rule); a fit only
  truncated is tier 2.

The ends (0, 0) and (1, 1) belong to every empirical curve and are added.
When an axis does not snap the result carries the note `not-snapped`.
NOT_CHECKABLE without the declaration `empirical_curve` (one empirical
curve of one test on exactly these participants, every corner entered;
a smoothed or binormal curve, or one of several curves in a figure, is off
the grid), and when nothing could have failed (ADR 0012).

A flag rests on the declared tolerance: one smaller than the figure's real
error can flag an honest curve. The spike measured the reader on clean
rendered plots only, a best case; calibrate on published figures before a
flag rests on points read from an image (ADR 0014). AUC confidence intervals are out.

This module is pure: no I/O, no LLM, exact rational arithmetic throughout.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from math import ceil, floor
from typing import Sequence

from dtacheck.checks.contingency import fitting_tables
from dtacheck.checks.cutoff_table import Conflict, monotone_chain
from dtacheck.errors import InputError, whole_number
from dtacheck.registry import REGISTRY
from dtacheck.reported import Interval, Reported, decimal_text
from dtacheck.result import CheckResult, Note, Tier

__all__ = ["RocCurveResult", "SnappedCorner", "check_roc_curve", "snap_corners"]

NAME = "roc-curve"


def exact(value: object, name: str) -> Fraction:
    """A number read exactly: text ("0.203", "1/5"), an int, a Fraction, or
    a float (read as its shortest decimal text, as TOML writes it)."""
    if isinstance(value, bool):
        raise InputError(f"{name} must be a number, got {value!r}")
    try:
        if isinstance(value, float):
            return Fraction(repr(value))
        if isinstance(value, (int, Fraction)):
            return Fraction(value)
        if isinstance(value, str):
            return Fraction(value.strip().replace("−", "-"))
    except (ValueError, ZeroDivisionError):
        pass
    raise InputError(f"{name} must be a number such as 0.25, got {value!r}")


def _within(c: Fraction, tolerance: Fraction, n: int) -> range:
    """The counts k in 0..n with |k/n - c| <= tolerance."""
    lo = max(ceil((c - tolerance) * n), 0)
    hi = min(floor((c + tolerance) * n), n)
    return range(lo, hi + 1)


@dataclass(frozen=True)
class SnappedCorner:
    """One digitised corner and the grid counts within the tolerance of it.

    `fp` and `tp` are the counts whose grid value FP / n_neg (TP / n_pos)
    lies within the tolerance of the corner's x (y); an axis that snaps
    (its step wider than twice the tolerance) allows at most one, and may
    allow none: no grid point fits there. `counts` is the corner's (TP, FP)
    when both axes snap and both fit, else None (a range, or no fit)."""

    x: Fraction
    y: Fraction
    fp: range
    tp: range
    fp_snaps: bool
    tp_snaps: bool

    @property
    def counts(self) -> tuple[int, int] | None:
        if self.fp_snaps and self.tp_snaps and len(self.fp) == 1 and len(self.tp) == 1:
            return (self.tp[0], self.fp[0])
        return None


def snaps(n: int, tolerance: Fraction) -> bool:
    """The snapping rule: an axis with n steps snaps when its step 1/n is
    wider than twice the tolerance."""
    return Fraction(1, n) > 2 * tolerance


def snap_corners(
    corners: Sequence[tuple[object, object]], n_pos: int, n_neg: int, tolerance: Fraction
) -> list[SnappedCorner]:
    """Each corner (x, y) = (1 - specificity, sensitivity), in data units,
    with the FP and TP counts within `tolerance` of it."""
    tolerance = exact(tolerance, "tolerance")
    fp_snaps, tp_snaps = snaps(n_neg, tolerance), snaps(n_pos, tolerance)
    found = []
    for i, (x, y) in enumerate(corners, start=1):
        fx, fy = exact(x, f"corner {i} x"), exact(y, f"corner {i} y")
        found.append(SnappedCorner(
            fx, fy, _within(fx, tolerance, n_neg), _within(fy, tolerance, n_pos), fp_snaps, tp_snaps
        ))
    return found


@dataclass(kw_only=True)
class RocCurveResult(CheckResult):
    tolerance: str = ""  # the declared tolerance, in data units
    # Per axis: its step, and whether it snaps (wider than twice the tolerance).
    grid: tuple[str, ...] = ()
    # Per corner: as entered, with the (TP, FP) it snaps to, or the range of
    # counts within the tolerance, or the axis on which no count fits.
    corners: tuple[str, ...] = ()
    # When the corners cannot be ordered: the first two that fall.
    order: str = ""
    # The reported operating point's tables, and whether one is on the curve.
    operating_point: str = ""
    # The AUC under the curve: exact (every corner snaps) or bounds.
    auc_from_curve: str = ""
    reported_auc: str = ""


Point = tuple[int, int]  # (FP, TP)

_ORDER = (Tier.INFEASIBLE, Tier.UNUSUAL_ROUNDING, Tier.FEASIBLE)


def _value_text(x: Fraction) -> str:
    """x as an exact decimal when it has one (up to 6 places), else "≈" to 4."""
    if (x * 10**6).denominator == 1:
        return decimal_text(x)
    return "≈ " + decimal_text(Fraction(round(x * 10**4), 10**4))


def _bound_text(lo: Fraction, hi: Fraction) -> str:
    """[lo, hi] shown exactly when it can be, else rounded outwards to 4
    places, so the span shown still holds the true one."""
    def shown(x: Fraction, up: bool) -> str:
        if (x * 10**6).denominator == 1:
            return decimal_text(x)
        k = x * 10**4
        return "≈ " + decimal_text(Fraction(ceil(k) if up else floor(k), 10**4))
    return f"{shown(lo, False)} to {shown(hi, True)}"


def _exact_text(x: Fraction) -> str:
    if x.denominator == 1:
        return str(x.numerator)
    shown = _value_text(x)
    return f"{x.numerator}/{x.denominator} {'= ' + shown if not shown.startswith('≈') else shown}"


def _span(r: range) -> str:
    return str(r[0]) if len(r) == 1 else f"{r[0]} to {r[-1]}"


def _corner_text(i: int, c: SnappedCorner) -> str:
    where = f"corner {i + 1} ({decimal_text(c.x) if (c.x * 10**9).denominator == 1 else c.x}, " \
        f"{decimal_text(c.y) if (c.y * 10**9).denominator == 1 else c.y})"
    parts = []
    for name, counts in (("TP", c.tp), ("FP", c.fp)):
        if not counts:
            parts.append(f"no {name} within the tolerance")
        elif len(counts) == 1:
            parts.append(f"{name}={counts[0]}")
        else:
            parts.append(f"{name} {_span(counts)}")
    return f"{where}: {' '.join(parts) if all('=' in p for p in parts) else ', '.join(parts)}"


def _overlaps(lo: Fraction, hi: Fraction, i: Interval) -> bool:
    """[lo, hi] meets the interval i."""
    above = i.hi > lo or (i.hi == lo and i.hi_closed)
    below = i.lo < hi or (i.lo == hi and i.lo_closed)
    return above and below


def _on_segment(p: Point, a: Point, b: Point) -> bool:
    """p lies on the straight segment from a to b (exact, in counts)."""
    cross = (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
    return cross == 0 and min(a[0], b[0]) <= p[0] <= max(a[0], b[0]) and min(a[1], b[1]) <= p[1] <= max(a[1], b[1])


@dataclass(frozen=True)
class _Curve:
    """Every empirical curve within the tolerance of the corners: per
    position, from (0, 0) to (n_neg, n_pos), the grid points the true
    corner may be. `exact` when every corner snapped: one curve only."""

    sets: tuple[tuple[Point, ...], ...]
    exact: bool

    def has(self, p: Point) -> bool:
        """p = (FP, TP) can be a cutoff on some curve: on the polyline when
        exact; otherwise inside the box between one position's lowest and
        the next one's highest counts (a monotone path between two corners
        never leaves it)."""
        pairs = zip(self.sets, self.sets[1:])
        if self.exact:
            return any(_on_segment(p, a[0], b[0]) for a, b in pairs)
        return any(
            min(q[0] for q in a) <= p[0] <= max(q[0] for q in b)
            and min(q[1] for q in a) <= p[1] <= max(q[1] for q in b)
            for a, b in pairs
        )

    def area(self, n_pos: int, n_neg: int) -> tuple[Fraction, Fraction]:
        """The AUC: exact by the trapezoid rule when one curve; else the
        least and greatest area of any monotone path through one grid point
        per position (between two points, a monotone path's area lies
        between the lower and the upper staircase)."""
        cells = n_pos * n_neg
        if self.exact:
            pts = [s[0] for s in self.sets]
            twice = sum((b[0] - a[0]) * (a[1] + b[1]) for a, b in zip(pts, pts[1:]))
            return Fraction(twice, 2 * cells), Fraction(twice, 2 * cells)
        low: dict[Point, int] = {self.sets[0][0]: 0}
        high: dict[Point, int] = dict(low)
        for nxt in self.sets[1:]:
            new_low, new_high = {}, {}
            for p in nxt:
                before = [q for q in low if q[0] <= p[0] and q[1] <= p[1]]
                if before:
                    new_low[p] = min(low[q] + q[1] * (p[0] - q[0]) for q in before)
                    new_high[p] = max(high[q] + p[1] * (p[0] - q[0]) for q in before)
            low, high = new_low, new_high
        return Fraction(min(low.values()), cells), Fraction(max(high.values()), cells)


def _order_text(c: Conflict, n_neg: int) -> str:
    """The first two corners that fall, from the cutoff-table search run on
    the corners loosest first (the earlier corner along the curve is the
    `after` row there)."""
    a, b = c.after + 1, c.before + 1
    tp_a, fp_a = {p[0] for p in c.allowed}, {n_neg - p[1] for p in c.allowed}
    tp_b, fp_b = {p[0] for p in c.reach}, {n_neg - p[1] for p in c.reach}

    def span(v: set[int]) -> str:
        return str(min(v)) if min(v) == max(v) else f"{min(v)} to {max(v)}"

    return (
        f"corners {a} and {b}: TP {span(tp_a)} and FP {span(fp_a)} at corner {a}, TP {span(tp_b)} "
        f"and FP {span(fp_b)} at corner {b}; along an empirical ROC curve neither TP nor FP ever falls"
    )


def check_roc_curve(
    *,
    corners: Sequence[tuple[object, object]],
    tolerance: object,
    n_pos: int,
    n_neg: int,
    empirical_curve: bool = False,
    sensitivity: Reported | None = None,
    specificity: Reported | None = None,
    auc: Reported | None = None,
) -> RocCurveResult:
    """Can a digitised ROC curve be the empirical ROC curve of one test on
    n_pos and n_neg participants, with the reported operating point and AUC?

    `corners` are every corner of the curve, in order from (0, 0) to
    (1, 1), each (x, y) = (1 - specificity, sensitivity) in data units, as
    read from the figure; `tolerance` is how far, in data units on either
    axis, a read corner may lie from the true one (declared by the user; a
    figure reader states it). `empirical_curve` declares that the figure
    shows one empirical (step) ROC curve of one test on exactly these
    participants; without it nothing is tested (NOT_CHECKABLE).
    `sensitivity` and `specificity` are a reported operating point, `auc`
    the reported AUC, each as printed.

    INFEASIBLE when, for every curve within the tolerance: a corner is on
    no grid point (FP / n_neg, TP / n_pos), the corners fall, the operating
    point is not on the curve, or the AUC cannot round to the printed one.

    A DTA addition, building on Heathers (2025) §4.4.3 and §7.1.
    """
    n_pos = whole_number(n_pos, "n_pos", minimum=1, why="(an ROC curve needs both groups)")
    n_neg = whole_number(n_neg, "n_neg", minimum=1, why="(an ROC curve needs both groups)")
    tol = exact(tolerance, "tolerance")
    if tol <= 0:
        raise InputError(f"tolerance must be above 0 (a read corner is never exact), got {tolerance!r}")
    if not corners:
        raise InputError("give at least one corner of the curve")
    for i, corner in enumerate(corners, start=1):
        if len(corner) != 2:
            raise InputError(f"corner {i} must be two numbers, x (1 - specificity) and y (sensitivity), got {corner!r}")
    snapped = snap_corners(corners, n_pos, n_neg, tol)
    for i, c in enumerate(snapped, start=1):
        if not (-tol <= c.x <= 1 + tol and -tol <= c.y <= 1 + tol):
            raise InputError(
                f"corner {i} ({c.x}, {c.y}) lies outside the unit square by more than the tolerance; "
                "enter corners as proportions (x = 1 - specificity, y = sensitivity) and check the axis values"
            )
    if (sensitivity is None) != (specificity is None):
        raise InputError("give both sensitivity and specificity of the reported operating point, or neither")
    if auc is not None and (auc.is_negative or auc.conventional().lo > 1):
        raise InputError(f"auc must be between 0 and 1 (or 0% and 100%), got {auc.text!r}")

    experimental = REGISTRY[NAME].experimental
    fp_snaps, tp_snaps = snaps(n_neg, tol), snaps(n_pos, tol)
    grid = tuple(
        f"{axis} steps of 1/{n} = {_value_text(Fraction(1, n))}, "
        + (f"wider than twice the tolerance ({_value_text(2 * tol)}): corners snap"
           if snap else "not wider than twice the tolerance: corners shown as ranges")
        for axis, n, snap in (("FP", n_neg, fp_snaps), ("TP", n_pos, tp_snaps))
    )
    tolerance_text = decimal_text(tol) if (tol * 10**9).denominator == 1 else str(tol)
    evidence: dict[str, str] = {}

    def result(
        tier: Tier, explanation: str, tested: tuple[str, ...] = (), notes: Sequence[Note] = ()
    ) -> RocCurveResult:
        return RocCurveResult(
            tier=tier,
            inputs_tested=tested,
            experimental=experimental,
            explanation=explanation,
            notes=tuple(notes),
            tolerance=f"{tolerance_text} (declared)",
            grid=grid,
            corners=tuple(_corner_text(i, c) for i, c in enumerate(snapped)),
            order=evidence.get("order", ""),
            operating_point=evidence.get("operating_point", ""),
            auc_from_curve=evidence.get("auc_from_curve", ""),
            reported_auc=auc.text if auc is not None else "",
        )

    if not empirical_curve:
        return result(
            Tier.NOT_CHECKABLE,
            (
                "Only an empirical (step) ROC curve of one test on exactly these participants has its "
                "corners on the grid of n_pos and n_neg; declare empirical_curve to run the check. A "
                "smoothed (binormal) curve, or one of several curves in a figure, is off the grid. "
                "Nothing was tested."
            ),
        )

    parts: list[tuple[Tier, str]] = []  # (tier, sentence) per part tested
    tested: list[str] = []
    notes: list[Note] = []

    misfits = [i for i, c in enumerate(snapped) if not c.fp or not c.tp]
    if fp_snaps or tp_snaps:
        if misfits:
            names = ", ".join(str(i + 1) for i in misfits)
            parts.append((Tier.INFEASIBLE, (
                f"corner{'s' if len(misfits) > 1 else ''} {names} lie{'' if len(misfits) > 1 else 's'} on no "
                f"grid point (FP / {n_neg}, TP / {n_pos}) within the declared tolerance"
            )))
        else:
            parts.append((Tier.FEASIBLE, f"every corner fits the grid of n_pos = {n_pos} and n_neg = {n_neg}"))

    curve: _Curve | None = None
    if not misfits:
        rows = [
            (i, frozenset((tp, n_neg - fp) for tp in c.tp for fp in c.fp)) for i, c in enumerate(snapped)
        ][::-1]  # loosest cutoff first, as the cutoff-table search takes them
        chain = monotone_chain(rows) if len(rows) > 1 else []
        if isinstance(chain, Conflict):
            evidence["order"] = _order_text(chain, n_neg)
            parts.append((Tier.INFEASIBLE, f"the curve falls ({evidence['order'].split(':')[0]})"))
            if isinstance(monotone_chain(rows[::-1]), list):
                notes.append(Note(
                    "fits-reversed-order",
                    "The corners fit if entered in the reversed order: they may have been entered from "
                    "(1, 1) down. Check the order before reading this as an error; corners go from (0, 0) "
                    "to (1, 1).",
                ))
        else:
            if len(rows) > 1:
                parts.append((Tier.FEASIBLE, "the corners never fall along the curve"))
            sets = (
                ((0, 0),),
                *(tuple((fp, tp) for fp in c.fp for tp in c.tp) for c in snapped),
                ((n_neg, n_pos),),
            )
            curve = _Curve(sets, exact=all(c.counts is not None for c in snapped))

    if sensitivity is not None and specificity is not None:
        point = {"sensitivity": sensitivity, "specificity": specificity}
        claim = f"sensitivity {sensitivity.text}, specificity {specificity.text}"
        if curve is None:
            evidence["operating_point"] = f"{claim}: not tested, the corners fit no empirical curve"
        else:
            tested += ["sensitivity", "specificity"]
            rounded = [(n_neg - t.tn, t.tp) for t in fitting_tables(n_pos, n_neg, point, False)]
            either = [(n_neg - t.tn, t.tp) for t in fitting_tables(n_pos, n_neg, point, True)]
            on = [p for p in rounded if curve.has(p)] or [p for p in either if curve.has(p)]
            tables = ", ".join(f"TP={tp} FP={fp}" for fp, tp in (on or either)[:5])
            if not either:
                tier, text = Tier.INFEASIBLE, f"{claim} fits no 2x2 table with n_pos = {n_pos} and n_neg = {n_neg}"
                evidence["operating_point"] = text
            elif on:
                tier = Tier.FEASIBLE if on[0] in rounded else Tier.UNUSUAL_ROUNDING
                where = "on the curve" if curve.exact else "within the tolerance of the curve"
                evidence["operating_point"] = f"{tables} ({claim}): {where}"
                text = f"the reported operating point is {where}" + (
                    "" if tier is Tier.FEASIBLE else ", but only if a value was truncated instead of rounded"
                )
            else:
                tier = Tier.INFEASIBLE
                where = "on the curve" if curve.exact else "within the tolerance of the curve"
                evidence["operating_point"] = f"{tables} ({claim}): none {where}"
                text = f"the reported operating point ({claim}) is not {where}"
            parts.append((tier, text))

    if auc is not None:
        if curve is None:
            evidence["auc_from_curve"] = "not tested: the corners fit no empirical curve"
        else:
            tested.append("auc")
            lo, hi = curve.area(n_pos, n_neg)
            if curve.exact:
                evidence["auc_from_curve"] = f"{_exact_text(lo)} (trapezoid rule, exact: every corner snaps)"
                area = f"the AUC under the curve ({_value_text(lo)})"
            else:
                evidence["auc_from_curve"] = (
                    f"{_bound_text(lo, hi)} (bounds over every empirical curve within the tolerance)"
                )
                area = f"the AUC under any curve within the tolerance ({_bound_text(lo, hi)})"
            if _overlaps(lo, hi, auc.conventional()):
                parts.append((Tier.FEASIBLE, f"{area} can round to {auc.text}"))
            elif _overlaps(lo, hi, auc.rounded_or_truncated()):
                parts.append((Tier.UNUSUAL_ROUNDING, f"{area} fits {auc.text} only if it was truncated instead of rounded"))
            else:
                parts.append((Tier.INFEASIBLE, f"{area} cannot round or truncate to {auc.text}"))
    elif curve is not None:
        lo, hi = curve.area(n_pos, n_neg)
        evidence["auc_from_curve"] = (
            f"{_exact_text(lo)} (trapezoid rule, exact: every corner snaps)" if curve.exact
            else f"{_bound_text(lo, hi)} (bounds over every empirical curve within the tolerance)"
        )

    if not (fp_snaps and tp_snaps):
        axes = " and ".join(a for a, s in (("FP", fp_snaps), ("TP", tp_snaps)) if not s)
        notes.append(Note(
            "not-snapped",
            f"The {axes} grid is not wider than twice the tolerance, so corners are ranges and only what "
            "every curve within the tolerance fails is flagged; a sharper figure (a smaller tolerance) "
            "would let corners snap.",
        ))

    if not parts:
        return result(
            Tier.NOT_CHECKABLE,
            "Neither axis snaps, there is only one corner, and no operating point or AUC was given, "
            "so nothing could have failed. Nothing was tested.",
            notes=notes,
        )
    tier = next(t for t in _ORDER if any(p[0] is t for p in parts))
    failed = [text for t, text in parts if t is not Tier.FEASIBLE]
    passed = [text for t, text in parts if t is Tier.FEASIBLE]
    sentences = []
    if failed:
        sentences.append("; ".join(failed))
    if passed:
        sentences.append(("but " if failed else "") + "; ".join(passed))
    explanation = f"At the declared tolerance ({tolerance_text}): " + "; ".join(sentences) + "."
    return result(tier, explanation, ("corners", "n_pos", "n_neg", *tested), notes)
