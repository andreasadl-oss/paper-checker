"""Build the corpus: `python -m dtacheck.corpus frame|sample|download`.

    frame     query Europe PMC and save the sampling frame
    sample    draw the seeded held-out, pilot and full samples from it
    download  fetch JATS XML for a sample, resumably (with --figures also
              the images, from PMC's open-data bucket; no model reads them)

Everything is written under data/private/corpus/ (git-ignored; ADR 0010,
0011). Run from the repository root, or pass --root.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path
from typing import Sequence

from dtacheck.corpus.europepmc import Frame, build_query, download, fetch_frame
from dtacheck.corpus.http import Http, PoliteHttp
from dtacheck.corpus.sample import SET_ORDER, Samples, draw_samples, new_seed

DEFAULT_ROOT = Path("data/private/corpus")


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m dtacheck.corpus", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--root", type=Path, default=DEFAULT_ROOT, help=f"where files go (default {DEFAULT_ROOT})")
    sub = p.add_subparsers(dest="command", required=True)
    f = sub.add_parser("frame", help="query Europe PMC and save frame.json")
    f.add_argument("--query", help=f"override the query (default: {build_query()})")
    s = sub.add_parser("sample", help="draw samples.json from frame.json")
    s.add_argument("--seed", type=int, help="the seed; a new random one is drawn and saved if left out")
    s.add_argument("--held-out", type=int, default=150, help="held-out papers, for validation only (default 150)")
    s.add_argument("--pilot", type=int, default=50, help="pilot papers (default 50)")
    s.add_argument("--full", type=int, default=1000, help="full-run papers (default 1000)")
    s.add_argument("--force", action="store_true", help="replace an existing samples.json")
    d = sub.add_parser("download", help="fetch the papers of one sample")
    d.add_argument("set", choices=SET_ORDER, help="which sample")
    d.add_argument("--figures", action="store_true",
                   help="also fetch the images of figures and image tables (off by default: nothing reads them yet)")
    return p


def main(argv: Sequence[str] | None = None, http: Http | None = None) -> int:
    args = _parser().parse_args(argv)
    root: Path = args.root
    frame_path, samples_path = root / "frame.json", root / "samples.json"
    if args.command == "frame":
        frame = fetch_frame(http or PoliteHttp(), args.query)
        frame.save(frame_path)
        print(f"{frame.hit_count} hits; {len(frame.ids)} PMCIDs in the frame "
              f"({frame.without_pmcid} without one); saved to {frame_path}")
        return 0
    if args.command == "sample":
        if samples_path.exists() and not args.force:
            print(f"{samples_path} exists. A sample, the held-out set above all, is drawn once; "
                  "pass --force only if you mean to replace it.", file=sys.stderr)
            return 2
        frame = Frame.load(frame_path)
        seed = new_seed() if args.seed is None else args.seed
        try:
            samples = draw_samples(frame, seed, held_out=args.held_out, pilot=args.pilot, full=args.full)
        except ValueError as e:
            print(e, file=sys.stderr)
            return 2
        samples.save(samples_path, overwrite=args.force)
        print(f"seed and samples saved to {samples_path}: "
              + ", ".join(f"{k} {len(v)}" for k, v in samples.sets.items()))
        return 0
    samples = Samples.load(samples_path)
    if samples.frame_digest != Frame.load(frame_path).digest():
        print(f"{samples_path} was drawn from another frame than {frame_path}", file=sys.stderr)
        return 2
    report = download(http or PoliteHttp(), samples.sets[args.set], root / "papers",
                      figures=args.figures)
    xml = Counter(r.xml for r in report)
    figs = Counter(state for r in report for state in r.figures.values())
    print(f"XML: {dict(xml)}; figures: {dict(figs)}")
    failed = [r for r in report if r.errors]
    for r in failed:
        print(f"{r.pmcid}: " + "; ".join(r.errors), file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
