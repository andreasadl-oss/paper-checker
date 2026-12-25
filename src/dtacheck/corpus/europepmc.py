"""The sampling frame of ADR 0004, from Europe PMC, and full-text download.

**Population** (user decision, spec Pipeline v1): open-access DTA papers
with JATS full text, i.e. Europe PMC records indexed with the MeSH term
"Sensitivity and Specificity", published 2015-2025, open access, with
full text in Europe PMC. The frame is every such record's PMCID, as the
query returned it on the day it was run; the query string, that date and
the hit count are kept with it.

Everything here derives from real papers, so it is written under
`data/private/` (ADR 0010, 0011), never committed.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from dtacheck.adapters.jats import XLINK_HREF
from dtacheck.corpus.http import Http, HttpError

__all__ = [
    "FIRST_YEAR", "LAST_YEAR", "POPULATION", "Frame", "PaperDownload",
    "build_query", "download", "fetch_frame", "figure_hrefs",
]

REST = "https://www.ebi.ac.uk/europepmc/webservices/rest"
FIRST_YEAR, LAST_YEAR = 2015, 2025
MESH_TERM = "Sensitivity and Specificity"
POPULATION = (
    "Open-access diagnostic test accuracy (DTA) papers with JATS full text: Europe PMC records "
    f'indexed with the MeSH term "{MESH_TERM}", published {FIRST_YEAR}-{LAST_YEAR}, open access, '
    "with full text in Europe PMC. Results generalise to this population only, not to DTA papers "
    "in general (paywalled papers, and those without JATS full text, are outside it)."
)
_PAGE = 1000  # Europe PMC's largest page


def build_query(first_year: int = FIRST_YEAR, last_year: int = LAST_YEAR) -> str:
    """The Europe PMC search query for the frame (ADR 0004). `KW` is Europe
    PMC's field for MeSH terms and author keywords. It has no `MESH` field: it
    reads `MESH:"x"` as the word "mesh" and x anywhere in the text."""
    return (
        f'KW:"{MESH_TERM}" AND PUB_YEAR:[{first_year} TO {last_year}] '
        "AND OPEN_ACCESS:Y AND IN_EPMC:Y"
    )


@dataclass
class Frame:
    """The sampling frame: what was asked, when, and every PMCID returned."""

    query: str
    run_at: str  # UTC, ISO 8601
    hit_count: int  # as Europe PMC reported it
    population: str
    ids: list[str]  # PMCIDs, sorted, unique
    without_pmcid: int = 0  # hits with no PMCID, left out of the frame

    def digest(self) -> str:
        """A fingerprint of the ids, so a sample names the frame it came from."""
        return hashlib.sha256("\n".join(self.ids).encode()).hexdigest()

    def save(self, path: Path) -> None:
        write_atomic(path, json.dumps(asdict(self), indent=1).encode())

    @classmethod
    def load(cls, path: Path) -> Frame:
        return cls(**json.loads(path.read_text(encoding="utf-8")))


def fetch_frame(
    http: Http, query: str | None = None, now: Callable[[], datetime] = lambda: datetime.now(timezone.utc)
) -> Frame:
    """Every record the query returns, paged with Europe PMC's cursorMark."""
    query = query or build_query()
    run_at = now().isoformat(timespec="seconds")
    cursor, hit_count = "*", None
    ids: set[str] = set()
    without = 0
    while True:
        page = json.loads(http.get(f"{REST}/search", {
            "query": query, "resultType": "idlist", "format": "json", "pageSize": _PAGE, "cursorMark": cursor,
        }))
        if hit_count is None:
            hit_count = int(page["hitCount"])
        results = page.get("resultList", {}).get("result", [])
        for r in results:
            if r.get("pmcid"):
                ids.add(r["pmcid"])
            else:
                without += 1
        next_cursor = page.get("nextCursorMark")
        if not results or not next_cursor or next_cursor == cursor:
            break
        cursor = next_cursor
    return Frame(
        query=query, run_at=run_at, hit_count=hit_count or 0, population=POPULATION,
        ids=sorted(ids), without_pmcid=without,
    )


# --- Download ------------------------------------------------------------------

def figure_hrefs(xml: bytes) -> list[str]:
    """The image files a JATS article points to from figures and from
    tables printed as images (`<graphic>` in `<fig>` or `<table-wrap>`),
    in document order, without repeats. Inline graphics and supplements are
    left out: v1 does not read them."""
    root = ET.fromstring(xml)
    found: list[str] = []
    for parent in root.iter():
        if parent.tag not in ("fig", "table-wrap"):
            continue
        for g in parent.iter("graphic"):
            href = g.get(XLINK_HREF)
            if href and href not in found:
                found.append(href)
    return found


def fulltext_url(pmcid: str) -> str:
    return f"{REST}/{pmcid}/fullTextXML"


def figure_url(pmcid: str, href: str) -> str:
    """Where Europe PMC serves an article's image. JATS hrefs usually carry
    no extension; the rendered images are JPEGs.

    UNVERIFIED: in a smoke test on 2026-12-19 this URL returned 403 for
    every figure tried (full-text XML downloaded fine). Until the right
    source is found (europepmc.org's bin/ path, the REST
    supplementaryFiles zip, or the PMC OA package), `download` fetches
    figures only when asked (`--figures`)."""
    name = href if re.search(r"\.(jpe?g|png|gif|tiff?)$", href, re.I) else f"{href}.jpg"
    return f"https://europepmc.org/articles/{pmcid}/bin/{name}"


def write_atomic(path: Path, data: bytes) -> None:
    """Write to a temporary file and rename, so an interrupted run never
    leaves a half-written file that a later run would take as done."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def _figure_file(pmcid: str, href: str) -> str:
    """A file name of its own for each href: the name `figure_url` asks
    for, with the href's folders kept and any character a file name cannot
    hold replaced. When that changed the name, a short hash of the href is
    added, so `fig 1` and `fig_1` (or `a/fig1` and `a_fig1`) stay apart."""
    name = figure_url(pmcid, href).split("/bin/", 1)[1]
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    if safe == name:
        return safe
    stem, dot, ext = safe.rpartition(".")
    tag = hashlib.sha256(href.encode()).hexdigest()[:8]
    return f"{stem}-{tag}.{ext}" if dot else f"{safe}-{tag}"


def _well_formed(xml: bytes) -> str | None:
    """None if `xml` parses, else why not."""
    try:
        ET.fromstring(xml)
    except ET.ParseError as e:
        return str(e)
    return None


@dataclass
class PaperDownload:
    """What happened to one paper in one run."""

    pmcid: str
    xml: str  # "cached", "downloaded", "failed"
    figures: dict[str, str] = field(default_factory=dict)  # href -> same states
    errors: list[str] = field(default_factory=list)


def download(http: Http, ids: list[str], root: Path, figures: bool = False) -> list[PaperDownload]:
    """Fetch each paper's JATS XML, and with `figures` its figure images
    (off by default until their source is found: see `figure_url`), into
    `root/<PMCID>/`. A file already there is kept and not fetched again, so
    an interrupted or failed run is resumed by running it again; an XML
    file that does not parse is neither kept nor taken as done. Failures
    are recorded, not raised, and are retried on the next run."""
    report = []
    for pmcid in ids:
        folder = root / pmcid
        xml_path = folder / f"{pmcid}.xml"
        paper = PaperDownload(pmcid, "cached")
        if not xml_path.exists() or _well_formed(xml_path.read_bytes()) is not None:
            try:
                body = http.get(fulltext_url(pmcid))
            except HttpError as e:
                paper.xml = "failed"
                paper.errors.append(str(e))
            else:
                if (why := _well_formed(body)) is None:
                    write_atomic(xml_path, body)
                    paper.xml = "downloaded"
                else:
                    xml_path.unlink(missing_ok=True)
                    paper.xml = "failed"
                    paper.errors.append(f"{fulltext_url(pmcid)} gave XML that is not well-formed: {why}")
        if figures and paper.xml != "failed":
            for href in figure_hrefs(xml_path.read_bytes()):
                path = folder / "figures" / _figure_file(pmcid, href)
                if path.exists():
                    paper.figures[href] = "cached"
                    continue
                try:
                    write_atomic(path, http.get(figure_url(pmcid, href)))
                    paper.figures[href] = "downloaded"
                except HttpError as e:
                    paper.figures[href] = "failed"
                    paper.errors.append(str(e))
        report.append(paper)
    return report
