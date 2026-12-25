"""Extract papers: `python -m dtacheck.extract PAPERS --model M`.

PAPERS holds JATS documents as `<document>.xml`. Each paper's record is
written as `<document>.json` under --out, where `python -m dtacheck.pipeline`
reads it. M is "anthropic:<model id>", "gemini:<model id>" or
"mistral:<model id>" (an API key), or "claude-code:<model id>" (your own
Claude subscription, through the Claude Code you have installed). A run that stops can be started again: papers
already answered come from the cache.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from dtacheck.adapters.jats import parse_jats
from dtacheck.extract import DEFAULT_CACHE_DIR, ModelCallError, extract

DEFAULT_OUT = Path("data/private/pipeline/records")  # git-ignored (ADR 0010, 0011)


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m dtacheck.extract", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("papers", type=Path, help="directory of JATS documents, <document>.xml")
    p.add_argument("--model", required=True, help='e.g. "claude-code:claude-sonnet-5-6"')
    p.add_argument("--temperature", type=float, help="sampling temperature (API models that take one)")
    p.add_argument("--out", type=Path, default=DEFAULT_OUT, help=f"where records go (default {DEFAULT_OUT})")
    p.add_argument("--cache", type=Path, default=DEFAULT_CACHE_DIR, help=f"the LLM cache (default {DEFAULT_CACHE_DIR})")
    args = p.parse_args(argv)
    settings = None if args.temperature is None else {"temperature": args.temperature}
    args.out.mkdir(parents=True, exist_ok=True)
    for path in sorted(args.papers.glob("*.xml")):
        try:
            r = extract(parse_jats(path.read_bytes(), source=path.name), model=args.model, settings=settings,
                        cache_dir=args.cache)
        except (ModelCallError, ValueError) as e:
            print(f"{path.stem}: {e}\nStopped. Run the same command again to go on.", file=sys.stderr)
            return 1
        out = args.out / f"{path.stem}.json"
        if r.output is None or r.record is None:
            out.unlink(missing_ok=True)
            print(f"{path.stem}: failed the schema, no record: {(r.schema_error or '').splitlines()[0]}")
            continue
        out.write_text(r.output.model_dump_json(indent=1) + "\n", encoding="utf-8")
        print(f"{path.stem}: {r.record.n_failures} extraction failures{' (from the cache)' if r.cached else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
