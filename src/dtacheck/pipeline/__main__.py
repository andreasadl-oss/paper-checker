"""Run the pipeline over a corpus: `python -m dtacheck.pipeline RECORDS PAPERS`.

RECORDS is a directory of paper records (`*.json`, docs/paper-record.md);
PAPERS holds their JATS documents as `<document>.xml`, as the corpus
download names them. Each record is verified (#43), mapped and run; one
JSON result file per paper and `summary.json` go under --out (default
data/private/pipeline/results, git-ignored: results on real papers stay
private, ADR 0010, 0011). With --inventory DIR (the per-paper inventories
of `python -m dtacheck.pipeline.inventory`, #47) the summary also counts
what is present, over the papers with both a record and an inventory.

A module entry point, not a `dtacheck` subcommand: `dtacheck` is manual
mode, the public tool; this runs the thesis pipeline over corpus files
whose results stay private, like `python -m dtacheck.corpus`.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Sequence

from dtacheck.pipeline.runner import DEFAULT_OUT, run_corpus


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m dtacheck.pipeline", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("records", type=Path, help="directory of paper record JSON files")
    p.add_argument("papers", type=Path, help="directory of JATS documents, <document>.xml")
    p.add_argument("--out", type=Path, default=DEFAULT_OUT, help=f"where results go (default {DEFAULT_OUT})")
    p.add_argument("--inventory", type=Path, default=None,
                   help="directory of stored inventories (#47), for the 'present' counts")
    args = p.parse_args(argv)
    summary = run_corpus(args.records, args.papers, args.out, inventory=args.inventory)
    papers = summary["papers"]
    print(f"{papers['read']} of {papers['records']} records read; results and summary.json in {args.out}")  # type: ignore[index]
    if "counted" in papers:  # type: ignore[operator]
        print(f"  {papers['counted']} papers counted, {len(summary['left_out'])} left out "  # type: ignore[index,arg-type]
              "(no usable inventory or no usable record)")
    print(f"  papers with at least one flag: {summary['flags']['papers']}; "  # type: ignore[index]
          f"flagged items: {summary['flags']['items']}")  # type: ignore[index]
    for check, s in summary["checks"].items():  # type: ignore[attr-defined]
        tiers = ", ".join(f"{t} {c['calls']}" for t, c in s["tiers"].items())
        print(f"  {check}: extracted {s['extracted']['calls']}, mapped {s['mapped']['calls']}, "
              f"results {s['results']['calls']} ({tiers}); flags {s['flags']['calls']}")
    if summary["inventory"] is not None:
        inv = summary["inventory"]
        print(f"  inventory: {inv['papers']} papers; ROC curve {inv['roc_curve']}, "  # type: ignore[index]
              f"without printed values {inv['roc_without_printed_values']['papers']}")  # type: ignore[index]
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
