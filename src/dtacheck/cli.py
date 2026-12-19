"""The `dtacheck` command line: manual mode.

    dtacheck list                      what the tool can check
    dtacheck two-by-two --n-pos 50 ... one check, inputs as flags
    dtacheck run paper.toml            many labelled entries for one paper

Exit codes: 0 = ran, no tier-1 result; 1 = at least one tier-1 result;
2 = input or usage error.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
import tomllib
from enum import Enum
from fractions import Fraction
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from dtacheck.checks.contingency import CELLS
from dtacheck.errors import InputError
from dtacheck.registry import REGISTRY, SETTINGS, CheckSpec
from dtacheck.reported import CUTOFF_METRICS, CutoffRow, Group, Reported, ReportedP
from dtacheck.result import CheckResult, Tier

__all__ = ["Entry", "Outcome", "evaluate", "main", "read_paper", "results_document"]

EXIT_OK, EXIT_FLAGGED, EXIT_INPUT_ERROR = 0, 1, 2

# Version of the JSON output shape. Bump it whenever a field is renamed,
# removed or changes meaning; adding a field does not need a bump.
SCHEMA_VERSION = 1


FRAMING = (
    "An INFEASIBLE (tier 1) result means no reading of the numbers fits. It is "
    "a reason to verify, not evidence of misconduct.\n"
    "Common innocent explanations: a typo, a wrong denominator (e.g. a subgroup "
    "or the number analysed rather than enrolled), a mislabelled metric (e.g. "
    "PPV printed as sensitivity), or values taken from different analyses."
)
_SHOWN_ITEMS = 5  # list evidence shown in text; JSON carries it all


@dataclass(frozen=True)
class Entry:
    """One check to run: the inputs exactly as the user typed them."""

    label: str
    spec: CheckSpec
    values: Mapping[str, object]  # input name -> int or printed text
    percent: bool = False
    settings: Mapping[str, object] = dataclasses.field(default_factory=dict)  # run settings, as typed


@dataclass(frozen=True)
class Outcome:
    entry: Entry
    result: CheckResult


def _count(name: str, raw: object) -> int:
    if isinstance(raw, bool) or not isinstance(raw, (int, str)):
        raise InputError(f"{name} must be a whole number, got {raw!r}")
    if isinstance(raw, str):
        if not raw.strip().isdigit():
            raise InputError(f"{name} must be a whole number, got {raw!r}")
        return int(raw)
    return raw


def _reported(name: str, raw: object, percent: bool) -> Reported:
    if not isinstance(raw, str):
        raise InputError(
            f"{name} must be written as text in quotes, as printed in the paper, "
            f"so its printed precision is kept (got {raw!r})"
        )
    return Reported(raw, percent=percent)


def _reported_p(name: str, raw: object) -> ReportedP:
    if not isinstance(raw, str):
        raise InputError(f'{name} must be written as text in quotes, as printed, e.g. "< .001" (got {raw!r})')
    return ReportedP(raw)


def _named_counts(name: str, raw: object) -> dict[str, int]:
    if not isinstance(raw, Mapping):
        raise InputError(f"{name} must be a table of name = whole number, got {raw!r}")
    return {str(k): _count(f"count {k}", v) for k, v in raw.items()}


def _relations(name: str, raw: object) -> list[str]:
    if not isinstance(raw, list) or not all(isinstance(r, str) for r in raw):
        raise InputError(f'{name} must be a list of texts like "total = part + part", got {raw!r}')
    return raw


_GROUP_KEYS = ("mean", "sd", "n")


def _groups(name: str, raw: object) -> list[Group]:
    if not isinstance(raw, list):
        raise InputError(
            f'{name} must be a list of groups, e.g. [{{ mean = "1.52", sd = "2.5", n = 20 }}] (got {raw!r})'
        )
    groups = []
    for i, item in enumerate(raw, start=1):
        if not isinstance(item, Mapping) or set(item) != set(_GROUP_KEYS):
            raise InputError(f"group {i} must give exactly mean, sd and n, got {item!r}")
        groups.append(Group(
            mean=_reported(f"group {i} mean", item["mean"], percent=False),
            sd=_reported(f"group {i} sd", item["sd"], percent=False),
            n=_count(f"group {i} n", item["n"]),
        ))
    return groups


def _cutoff_rows(name: str, raw: object, percent: bool) -> list[CutoffRow]:
    example = '[{ cutoff = ">= 5", sensitivity = "90.0%", specificity = "50.0%" }]'
    if not isinstance(raw, list):
        raise InputError(f"{name} must be a list of rows, e.g. {example} (got {raw!r})")
    rows = []
    for i, item in enumerate(raw, start=1):
        if not isinstance(item, Mapping) or "cutoff" not in item:
            raise InputError(f"row {i} must give its cutoff and metrics, e.g. {example} (got {item!r})")
        cutoff = item["cutoff"]
        if not isinstance(cutoff, str):
            raise InputError(f'row {i}: cutoff must be text, as printed (e.g. ">= 5"), got {cutoff!r}')
        unknown = sorted(set(item) - {"cutoff", *CUTOFF_METRICS, *CELLS})
        if unknown:
            raise InputError(
                f"row {i} has {', '.join(unknown)}; a row takes cutoff, {', '.join(CUTOFF_METRICS)} "
                f"and the printed cells {', '.join(CELLS)}"
            )
        metrics = {k: _reported(f"row {i} {k}", v, percent) for k, v in item.items() if k in CUTOFF_METRICS}
        cells = {k: _count(f"row {i} {k}", v) for k, v in item.items() if k in CELLS}
        rows.append(CutoffRow(cutoff, metrics, cells))
    return rows


def _number(name: str, raw: object) -> str | int | float:
    """A number the user declares or reads off a figure: text, or a TOML
    number; the check reads it exactly."""
    if isinstance(raw, bool) or not isinstance(raw, (str, int, float)):
        raise InputError(f"{name} must be a number such as 0.02, got {raw!r}")
    return raw


def _points(name: str, raw: object) -> list[tuple[object, object]]:
    example = '[["0.0", "0.5"], ["0.2", "0.5"]]'
    if not isinstance(raw, list) or not all(isinstance(p, list) for p in raw):
        raise InputError(f"{name} must be a list of points, each [x, y], e.g. {example} (got {raw!r})")
    points: list[tuple[object, object]] = []
    for i, p in enumerate(raw, start=1):
        if len(p) != 2:
            raise InputError(f"point {i} of {name} must be [x, y], got {p!r}")
        points.append((_number(f"point {i} x", p[0]), _number(f"point {i} y", p[1])))
    return points


def _blobs(name: str, raw: object) -> list[tuple[object, object, object, object]]:
    example = '[["4", "40", "1.5", "2"]]'
    if not isinstance(raw, list) or not all(isinstance(b, list) for b in raw):
        raise InputError(
            f"{name} must be a list of blobs, each [x, y, half-width, half-height], e.g. {example} (got {raw!r})"
        )
    blobs: list[tuple[object, object, object, object]] = []
    for i, b in enumerate(raw, start=1):
        if len(b) != 4:
            raise InputError(f"blob {i} of {name} must be [x, y, half-width, half-height], got {b!r}")
        parts = ("x", "y", "half-width", "half-height")
        x, y, hx, hy = (_number(f"blob {i} {part}", v) for part, v in zip(parts, b))
        blobs.append((x, y, hx, hy))
    return blobs


def _table(name: str, raw: object) -> list[list[int]]:
    if not isinstance(raw, list):
        raise InputError(f"{name} must be a list of rows of counts, e.g. [[9, 57], [117, 325]] (got {raw!r})")
    rows = []
    for i, row in enumerate(raw, start=1):
        if not isinstance(row, list):
            raise InputError(f"row {i} of the {name} must be a list of counts, got {row!r}")
        rows.append([_count(f"each count in row {i}", x) for x in row])
    return rows


def _pairs(name: str, items: Sequence[str]) -> dict[str, str]:
    """Read NAME=N flag values into a mapping, as typed."""
    pairs: dict[str, str] = {}
    for item in items:
        key, sep, value = item.partition("=")
        key = key.strip()
        if not sep or not key:
            raise InputError(f"--{name} takes NAME=N items, got {item!r}")
        if key in pairs:
            raise InputError(f"--{name}: {key} is given twice")
        pairs[key] = value.strip()
    return pairs


def evaluate(entry: Entry) -> Outcome:
    """Run one entry; an input error if its inputs are wrong."""
    known = {i.name: i for i in entry.spec.inputs}
    unknown = sorted(set(entry.values) - set(known))
    if unknown:
        raise InputError(
            f"{entry.spec.name} has no input named {', '.join(unknown)}; "
            f"its inputs are {', '.join(known)}"
        )
    missing = [i.name for i in entry.spec.inputs if i.required and i.name not in entry.values]
    if missing:
        raise InputError(f"{entry.spec.name} needs {', '.join(missing)}")
    kwargs: dict[str, object] = {}
    for name, raw in entry.values.items():
        kind = known[name].kind
        if kind == "count":
            kwargs[name] = _count(name, raw)
        elif kind == "named-counts":
            kwargs[name] = _named_counts(name, raw)
        elif kind == "relations":
            kwargs[name] = _relations(name, raw)
        elif kind == "reported":
            kwargs[name] = _reported(name, raw, entry.percent)
        elif kind == "p":
            kwargs[name] = _reported_p(name, raw)
        elif kind == "p_list":
            if not isinstance(raw, list):
                raise InputError(f'{name} must be a list of p-values, e.g. ["= .012", "< .001"] (got {raw!r})')
            kwargs[name] = [_reported_p(f"each of {name}", item) for item in raw]
        elif kind == "groups":
            kwargs[name] = _groups(name, raw)
        elif kind == "table":
            kwargs[name] = _table(name, raw)
        elif kind == "cutoff_rows":
            kwargs[name] = _cutoff_rows(name, raw, entry.percent)
        elif kind == "points":
            kwargs[name] = _points(name, raw)
        elif kind == "blobs":
            kwargs[name] = _blobs(name, raw)
        elif kind == "counts":
            if not isinstance(raw, list):
                raise InputError(f"{name} must be a list of whole numbers, e.g. [155, 300] (got {raw!r})")
            kwargs[name] = [_count(f"each of {name}", item) for item in raw]
        elif kind == "number":
            kwargs[name] = _number(name, raw)
        elif kind == "reported_list":
            if not isinstance(raw, list):
                raise InputError(f"{name} must be a list of values, e.g. [\"40%\", \"60%\"] (got {raw!r})")
            kwargs[name] = [_reported(f"each of {name}", item, entry.percent) for item in raw]
        elif kind == "declaration":
            if not isinstance(raw, bool):
                raise InputError(f"{name} must be true or false (got {raw!r})")
            kwargs[name] = raw
        elif kind == "choice":
            choices = known[name].choices
            if raw not in choices:
                raise InputError(f"{name} must be one of {', '.join(choices)} (got {raw!r})")
            kwargs[name] = raw
        else:
            raise AssertionError(f"unknown input kind {kind!r}")
    for name, raw in entry.settings.items():
        if name in entry.spec.settings:
            kwargs[name] = _setting(name, raw)
    return Outcome(entry, entry.spec.load()(**kwargs))


def _setting(name: str, raw: object) -> object:
    """A run setting as typed (text from the command line, a TOML value),
    read; the check validates its range."""
    if name == "stalt_k":
        return _count(name, raw)
    if name == "alpha":
        if isinstance(raw, bool) or not isinstance(raw, (int, float, str)):
            raise InputError(f"alpha must be a number such as .01, got {raw!r}")
        return raw if isinstance(raw, str) else str(raw)  # the check reads the text exactly
    raise AssertionError(f"unknown setting {name!r}")


def _shown(value: object) -> str:
    if isinstance(value, Mapping):
        return " ".join(f"{k}={v}" for k, v in value.items())
    if isinstance(value, list):
        return "[" + ", ".join(map(_shown, value)) + "]"
    own_str = type(value).__str__ is not object.__str__
    if dataclasses.is_dataclass(value) and not isinstance(value, type) and not own_str:
        return " ".join(f"{f.name.upper()}={getattr(value, f.name)}" for f in dataclasses.fields(value))
    return str(value)


def read_paper(
    path: str, registry: Mapping[str, CheckSpec], overrides: Mapping[str, object]
) -> tuple[str | None, list[Entry]]:
    """Read a TOML file of labelled check entries for one paper."""
    try:
        with open(path, "rb") as f:
            doc = tomllib.load(f)
    except OSError as e:
        raise InputError(f"cannot read {path}: {e.strerror}") from None
    except tomllib.TOMLDecodeError as e:
        raise InputError(f"{path} is not valid TOML: {e}") from None
    extra = sorted(set(doc) - {"paper", "check", *SETTINGS})
    if extra:
        raise InputError(
            f"{path}: unknown top-level key(s) {', '.join(extra)}; expected paper, [[check]] "
            f"and the run settings {', '.join(SETTINGS)}"
        )
    settings = {name: doc[name] for name in SETTINGS if name in doc}
    settings.update(overrides)  # the command line wins
    paper = doc.get("paper")
    if paper is not None and not isinstance(paper, str):
        raise InputError(f"{path}: paper must be text")
    checks = doc.get("check")
    if not isinstance(checks, list) or not checks:
        raise InputError(f"{path} has no [[check]] entries")
    entries = []
    for n, table in enumerate(checks, start=1):
        if not isinstance(table, dict):
            raise InputError(f"{path}: entry {n} must be a [[check]] table, got {table!r}")
        values = dict(table)
        label = values.pop("label", f"entry {n}")
        kind = values.pop("kind", None)
        percent = values.pop("percent", False)
        where = f"{path}, {label!r}" if "label" in table else f"{path}, entry {n}"
        if not isinstance(label, str):
            raise InputError(f"{where}: label must be text")
        if kind not in registry:
            raise InputError(f"{where}: kind must be one of {', '.join(registry)} (got {kind!r})")
        if not isinstance(percent, bool):
            raise InputError(f"{where}: percent must be true or false")
        entries.append(Entry(label, registry[kind], values, percent, settings))
    return paper, entries


def _evaluate_all(entries: Sequence[Entry]) -> list[Outcome]:
    """Run every entry; if any input is wrong, report them all and run none."""
    outcomes, errors = [], []
    for entry in entries:
        try:
            outcomes.append(evaluate(entry))
        except InputError as e:
            errors.append(f"{entry.label}: {e}")
    if errors:
        raise InputError("\n  ".join(["the input has errors:", *errors]))
    return outcomes


def _notes_by_code(outcomes: Sequence[Outcome]) -> dict[str, list[str]]:
    """The labels of the results that carry each note code, codes sorted."""
    labels: dict[str, list[str]] = {}
    for o in outcomes:
        for code in dict.fromkeys(note.code for note in o.result.notes):
            labels.setdefault(code, []).append(o.entry.label)
    return dict(sorted(labels.items()))


def _tier_counts(outcomes: Sequence[Outcome]) -> dict[Tier, int]:
    """Results per tier, every tier included."""
    return {tier: sum(o.result.tier is tier for o in outcomes) for tier in Tier}


def _summary_text(outcomes: Sequence[Outcome]) -> str:
    lines = [f"Summary of {len(outcomes)} result{'s' if len(outcomes) != 1 else ''}:"]
    lines += [f"  {tier.name}: {n}" for tier, n in _tier_counts(outcomes).items()]
    notes = _notes_by_code(outcomes)
    if not notes:
        lines.append("  notes: none")
    else:
        lines.append("  notes:")
        lines += [f"    {code}: {len(labels)} ({'; '.join(labels)})" for code, labels in notes.items()]
    return "\n".join(lines)


def _summary_json(outcomes: Sequence[Outcome]) -> dict[str, object]:
    return {
        "results": len(outcomes),
        "tiers": {tier.value: n for tier, n in _tier_counts(outcomes).items()},
        "notes": {code: len(labels) for code, labels in _notes_by_code(outcomes).items()},
    }


def _text(outcomes: Sequence[Outcome], paper: str | None, summary: bool) -> str:
    blocks = [f"Paper: {paper}"] if paper else []
    for o in outcomes:
        r, spec = o.result, o.entry.spec
        status = "EXPERIMENTAL check" if r.experimental else "thesis core"
        lines = [f"{o.entry.label}: {spec.name} [{status}]: {r.tier.name}"]
        entered = ", ".join(f"{k}={_shown(v)}" for k, v in o.entry.values.items())
        lines.append(f"  entered: {entered}" + (" (values read as percent)" if o.entry.percent else ""))
        if r.inputs_tested:
            lines.append(f"  tested: {', '.join(r.inputs_tested)}")
        lines.append(f"  {r.explanation}")
        lines += [f"  note: {note}" for note in r.notes]
        for key, value in r.evidence().items():
            if value == "" or value == {}:  # evidence that does not apply to this result; JSON keeps it
                continue
            if isinstance(value, (list, tuple)):
                if not value:
                    continue
                more = len(value) - _SHOWN_ITEMS
                lines.append(f"  {key}:")
                lines += [f"    {_shown(v)}" for v in value[:_SHOWN_ITEMS]]
                if more > 0:
                    lines.append(f"    ... and {more} more")
            else:
                lines.append(f"  {key}: {_shown(value)}")
        blocks.append("\n".join(lines))
    if summary:
        blocks.append(_summary_text(outcomes))
    if any(o.result.tier is Tier.INFEASIBLE for o in outcomes):
        blocks.append(FRAMING)
    return "\n\n".join(blocks)


def _jsonable(value: object) -> object:
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {f.name: _jsonable(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Fraction):
        return str(value)
    if isinstance(value, Mapping):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    return value


def results_document(outcomes: Sequence[Outcome], paper: str | None, summary: bool) -> dict[str, object]:
    """The `--json` output of `run` (or of one check), as a dict."""
    results = [
        {
            "label": o.entry.label,
            "check": o.entry.spec.name,
            "inputs": dict(o.entry.values),
            "values_read_as_percent": o.entry.percent,
            "tier": o.result.tier.value,
            "inputs_tested": list(o.result.inputs_tested),
            "experimental": o.result.experimental,
            "explanation": o.result.explanation,
            "notes": _jsonable(o.result.notes),
            "evidence": _jsonable(o.result.evidence()),
        }
        for o in outcomes
    ]
    doc: dict[str, object] = {"schema_version": SCHEMA_VERSION, "paper": paper, "results": results}
    settings = {name: value for o in outcomes for name, value in o.entry.settings.items()}
    if settings:  # the run settings given (by the file or the command line), as typed
        doc["settings"] = settings
    if summary:
        doc["summary"] = _summary_json(outcomes)
    if any(o.result.tier is Tier.INFEASIBLE for o in outcomes):
        doc["framing"] = FRAMING
    return doc


def _json(outcomes: Sequence[Outcome], paper: str | None, summary: bool) -> str:
    return json.dumps(results_document(outcomes, paper, summary), indent=2)


def _report(outcomes: Sequence[Outcome], as_json: bool, paper: str | None = None, summary: bool = False) -> int:
    """Print the results; `summary` (for `run`) adds counts per tier and per note code."""
    print(_json(outcomes, paper, summary) if as_json else _text(outcomes, paper, summary))
    flagged = any(o.result.tier is Tier.INFEASIBLE for o in outcomes)
    return EXIT_FLAGGED if flagged else EXIT_OK


def _status(spec: CheckSpec) -> str:
    return "thesis core" if spec.thesis_core else "EXPERIMENTAL"


def _list(registry: Mapping[str, CheckSpec]) -> int:
    width = max(len(name) for name in registry)
    for spec in registry.values():
        print(f"{spec.name:<{width}}  [{_status(spec)}]  {spec.description}")
        print(f"{'':<{width}}  source: {spec.source}")
    return EXIT_OK


def _parser(registry: Mapping[str, CheckSpec]) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dtacheck",
        description="Can the numbers a paper reports all be true at once?",
    )
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    sub.add_parser("list", help="list the available checks")
    run = sub.add_parser(
        "run",
        help="run every check entry in a TOML file for one paper",
        description=(
            "Run every [[check]] entry in a TOML file. Each entry has a kind "
            "(a check name from `dtacheck list`), an optional label, an "
            "optional percent = true, and the check's inputs. Write reported "
            "values as strings (\"87.0\") so printed precision is kept, "
            "lists of them as [\"40%\", \"60%\"] (p-values likewise: [\"= .012\", \"< .001\"]), "
            "counts as whole numbers, "
            "a table of counts as [[9, 57], [117, 325]], "
            "points read from a figure as [[\"0.0\", \"0.5\"], [\"0.2\", \"0.5\"]], "
            "overlap blobs as [[\"4\", \"40\", \"1.5\", \"2\"]] (centre, half-width, half-height), "
            "a choice as one of its texts (sidedness = \"two-sided\") "
            "and declarations as true or false."
        ),
    )
    run.add_argument("file", help="path to the TOML file")
    _add_json_flag(run)
    _add_settings(run, tuple(SETTINGS), run_level=True)
    for spec in registry.values():
        _add_check_parser(sub, spec)
    return parser


def _add_settings(p: argparse.ArgumentParser, names: Sequence[str], run_level: bool = False) -> None:
    for name in names:
        help_ = SETTINGS[name].help
        if run_level:
            help_ += "; for every entry that takes it, overriding the file's top-level key"
        metavar = "ALPHA" if name == "alpha" else "N"
        p.add_argument("--" + name.replace("_", "-"), dest=name, metavar=metavar, help=help_.replace("%", "%%"))


def _settings_given(args: argparse.Namespace, names: Sequence[str]) -> dict[str, object]:
    return {name: getattr(args, name) for name in names if getattr(args, name, None) is not None}


def _add_json_flag(p: argparse.ArgumentParser) -> None:
    p.add_argument("--json", action="store_true", help=f"JSON output (schema version {SCHEMA_VERSION})")


def _add_check_parser(sub: Any, spec: CheckSpec) -> None:
    required = [i.name for i in spec.inputs if i.required]
    optional = [i.name for i in spec.inputs if not i.required]
    epilog = [f"Source: {spec.source}."]
    if spec.requires:
        epilog.append(f"Needs: {spec.requires}.")
    if required:
        epilog.append(f"Required inputs: {', '.join(required)}.")
    if optional:
        epilog.append(f"Optional inputs: {', '.join(optional)}.")
    if spec.experimental:
        epilog.append("This check is EXPERIMENTAL: outside the validated thesis core.")
    p = sub.add_parser(
        spec.name,
        help=spec.description,
        description=spec.description,
        epilog=" ".join(epilog).replace("%", "%%"),
    )
    metavars = {
        "count": "N", "reported": "TEXT", "reported_list": "TEXT", "p": "TEXT", "p_list": "TEXT",
        "named-counts": "NAME=N", "relations": "RELATION", "number": "NUMBER", "counts": "N",
    }
    for i in spec.inputs:
        flag = "--" + i.name.replace("_", "-")
        help_ = (i.help + (" (required)" if i.required else "")).replace("%", "%%")
        if i.kind == "declaration":
            p.add_argument(flag, dest=i.name, action="store_const", const=True, help=help_)
            continue
        if i.kind == "choice":
            p.add_argument(flag, dest=i.name, choices=i.choices, required=i.required, help=help_)
            continue
        if i.kind == "groups":
            p.add_argument(
                "--group", dest=i.name, nargs=3, action="append", metavar=("MEAN", "SD", "N"),
                required=i.required, help=help_ + "; give --group once per group",
            )
            continue
        if i.kind == "cutoff_rows":
            p.add_argument(
                "--cutoff", dest=i.name, nargs=3, action="append",
                metavar=("CUTOFF", "SENSITIVITY", "SPECIFICITY"), required=i.required,
                help=help_ + "; give --cutoff once per row, loosest first",
            )
            continue
        if i.kind in ("points", "blobs"):
            if not i.flag:
                raise AssertionError(f"{i.kind} input {i.name!r} needs a flag in the registry")
            each = ("X", "Y") if i.kind == "points" else ("X", "Y", "HX", "HY")
            p.add_argument(
                f"--{i.flag}", dest=i.name, nargs=len(each), action="append", metavar=each,
                required=i.required, help=help_ + f"; give --{i.flag} once per {i.flag}",
            )
            continue
        if i.kind == "table":
            p.add_argument(
                "--row", dest=i.name, nargs="+", action="append", metavar="N",
                required=i.required, help=help_ + "; give --row once per row",
            )
            continue
        many: dict[str, Any] = {}
        if i.kind in ("reported_list", "p_list", "counts"):
            many = {"nargs": "+"}
        elif i.kind in ("named-counts", "relations"):
            many = {"nargs": "+", "action": "extend"}
        p.add_argument(
            flag,
            dest=i.name,
            metavar=metavars[i.kind],
            required=i.required,
            help=help_,
            **many,
        )
    if any(i.kind in ("reported", "reported_list", "cutoff_rows") and i.percent_allowed for i in spec.inputs):
        p.add_argument("--percent", action="store_true", help="read values without a %% sign as percentages")
    p.add_argument("--label", default="command line", help="label to show with the result")
    _add_settings(p, spec.settings)
    _add_json_flag(p)
    p.set_defaults(spec=spec)


def main(
    argv: Sequence[str] | None = None, *, registry: Mapping[str, CheckSpec] = REGISTRY
) -> int:
    try:
        args = _parser(registry).parse_args(argv)
    except SystemExit as exit_:  # argparse: --help (0) or a usage error (2)
        return exit_.code if isinstance(exit_.code, int) else EXIT_INPUT_ERROR
    try:
        if args.command == "list":
            return _list(registry)
        if args.command == "run":
            paper, entries = read_paper(args.file, registry, _settings_given(args, tuple(SETTINGS)))
            return _report(_evaluate_all(entries), as_json=args.json, paper=paper, summary=True)
        spec: CheckSpec = args.spec
        values = {i.name: getattr(args, i.name) for i in spec.inputs if getattr(args, i.name) is not None}
        for i in spec.inputs:
            if i.kind == "named-counts" and i.name in values:
                values[i.name] = _pairs(i.name, values[i.name])
            if i.kind == "groups" and i.name in values:
                values[i.name] = [dict(zip(_GROUP_KEYS, triple)) for triple in values[i.name]]
            if i.kind in ("points", "blobs") and i.name in values:
                values[i.name] = [list(pair) for pair in values[i.name]]
            if i.kind == "cutoff_rows" and i.name in values:
                keys = ("cutoff", "sensitivity", "specificity")
                values[i.name] = [dict(zip(keys, triple)) for triple in values[i.name]]
        percent = getattr(args, "percent", False)
        outcomes = _evaluate_all([Entry(args.label, spec, values, percent, _settings_given(args, spec.settings))])
        return _report(outcomes, as_json=args.json)
    except InputError as e:
        print(f"dtacheck: error: {e}", file=sys.stderr)
        return EXIT_INPUT_ERROR


def console_main() -> None:
    """Console entry point."""
    sys.exit(main())
