"""Hand labels (issue #51): `python -m dtacheck.validation practice|draw|pages|compare`.

    practice  write the practice paper's labelling page; with a file
              exported from it, list what differs from the answers
    draw      draw which papers of a sample are labelled, once
    pages     write one labelling page per drawn paper
    compare   score one or more extractions against the exported labels

Everything goes under data/private/labelling/<set>/ (git-ignored; ADR 0010,
0011): `draw.json`, `pages/`, `comparison.json`. Exported files are put in its
`labels/` folder. Run from the repository root. How to label:
docs/labelling-codebook.md.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from dtacheck.adapters.jats import Document, parse_jats
from dtacheck.corpus.europepmc import write_atomic
from dtacheck.corpus.sample import SET_ORDER, Samples, new_seed
from dtacheck.validation.draw import LabelDraw, draw_papers
from dtacheck.validation.labels import load_labels
from dtacheck.validation.page import page
from dtacheck.validation.practice import ANSWERS, PAPER, SEED

DEFAULT_ROOT = Path("data/private/labelling")
DEFAULT_CORPUS = Path("data/private/corpus")


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m dtacheck.validation", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--root", type=Path, default=DEFAULT_ROOT, help=f"where files go (default {DEFAULT_ROOT})")
    p.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS,
                   help=f"the corpus: samples.json and papers/ (default {DEFAULT_CORPUS})")
    sub = p.add_subparsers(dest="command", required=True)
    r = sub.add_parser("practice", help="the practice page, or a check of the file exported from it")
    r.add_argument("file", type=Path, nargs="?", help="your exported PRACTICE.labels.json")
    d = sub.add_parser("draw", help="draw the papers to label, once")
    d.add_argument("set", choices=SET_ORDER, help="which sample")
    d.add_argument("--labelled", type=int, default=25, help="papers to label (default 25)")
    d.add_argument("--full", type=int, help="of those, papers labelled in full (default 15%%)")
    d.add_argument("--seed", type=int, help="the seed; a new random one is drawn and saved if left out")
    g = sub.add_parser("pages", help="write the labelling pages of the drawn papers")
    g.add_argument("set", choices=SET_ORDER)
    c = sub.add_parser("compare", help="score extractions against the labels")
    c.add_argument("set", choices=SET_ORDER)
    c.add_argument("records", nargs="+", metavar="NAME=DIR", help="a name for a model, and its directory of paper records")
    return p


def _document(papers: Path, paper: str) -> Document:
    path = papers / f"{paper}.xml"
    return parse_jats(path.read_bytes(), source=path.name)


def _run(args: argparse.Namespace) -> int:
    if args.command == "practice":
        document = parse_jats(PAPER.read_bytes())
        if args.file is None:
            out = args.root / "practice.html"
            write_atomic(out, page(document, SEED, full=False).encode())
            print(f"open {out} in a browser")
            return 0
        from dtacheck.validation.compare import practice_report
        print(practice_report(load_labels(ANSWERS), load_labels(args.file), document))
        return 0

    folder = args.root / args.set
    if args.command == "draw":
        samples = Samples.load(args.corpus / "samples.json")
        seed = new_seed() if args.seed is None else args.seed
        draw = draw_papers(args.set, samples.sets[args.set], seed, args.labelled, args.full)
        draw.save(folder / "draw.json")
        print(f"{len(draw.labelled)} of {draw.papers} papers drawn, {len(draw.full)} of them in full; "
              f"seed and list saved to {folder / 'draw.json'}")
        return 0
    draw = LabelDraw.load(folder / "draw.json")
    papers = args.corpus / "papers"
    if args.command == "pages":
        failed = 0
        for paper in draw.labelled:
            try:
                html = page(_document(papers, paper), draw.seed, paper in draw.full)
            except (OSError, ValueError) as e:
                print(f"{paper}: no page: {e}", file=sys.stderr)
                failed += 1
                continue
            write_atomic(folder / "pages" / f"{paper}.html", html.encode())
        print(f"{len(draw.labelled) - failed} pages in {folder / 'pages'}")
        return 1 if failed else 0

    # Imported here: the pages are made without anything of the pipeline.
    from dtacheck.validation.compare import compare
    records = {}
    for given in args.records:
        name, eq, directory = given.partition("=")
        if not (name and eq and directory) or name in records:
            raise ValueError(f"{given!r}: write NAME=DIR, each name once")
        records[name] = Path(directory)
    text = compare(draw, folder, lambda paper: _document(papers, paper), records)
    print(text)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return _run(args)
    except (OSError, ValueError) as e:
        print(e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
