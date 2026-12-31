"""The sampling frame of ADR 0004, from Europe PMC, and download: the full
text from Europe PMC, images from PMC's open-data bucket.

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
import urllib.parse
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Collection

from dtacheck.adapters.jats import XLINK_HREF
from dtacheck.corpus.http import Http, HttpError

__all__ = [
    "FIRST_YEAR", "LAST_YEAR", "OPEN_DATA", "POPULATION", "Frame", "PaperDownload",
    "build_query", "download", "fetch_frame", "figure_hrefs", "figure_urls",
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
# NCBI's public bucket of PMC's open-access articles
# (https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/): one folder per article
# version, `PMC123.1/`, with the XML and every image it names.
OPEN_DATA = "https://pmc-oa-opendata.s3.amazonaws.com/"
_S3 = "{http://s3.amazonaws.com/doc/2006-03-01/}"
_IMAGES = (".jpg", ".jpeg", ".png", ".gif", ".tif", ".tiff")  # tried in this order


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
    in document order, without repeats. One image in several formats (Europe
    PMC's XML often names a JPEG and a small GIF of it in one figure) counts
    once. Inline graphics and supplements are left out: v1 does not read them."""
    root = ET.fromstring(xml)
    found: list[str] = []
    for parent in root.iter():
        if parent.tag not in ("fig", "table-wrap"):
            continue
        formats: dict[str, list[str]] = {}
        for g in parent.iter("graphic"):
            if href := g.get(XLINK_HREF):
                formats.setdefault(_split_image(href)[0], []).append(href)
        for hrefs in formats.values():
            best = min(hrefs, key=lambda h: ("", *_IMAGES).index(_split_image(h)[1].lower()))
            if best not in found:
                found.append(best)
    return found


def fulltext_url(pmcid: str) -> str:
    return f"{REST}/{pmcid}/fullTextXML"


def _split_image(name: str) -> tuple[str, str]:
    """A name without its image extension, and that extension ("" if none)."""
    m = re.search(r"\.(jpe?g|png|gif|tiff?)$", name, re.I)
    return (name[:m.start()], m.group()) if m else (name, "")


def _version(xml: bytes, pmcid: str) -> int | None:
    """The version of the article this XML is, if it says so."""
    for e in ET.fromstring(xml).iterfind("front//article-id[@pub-id-type='pmcid-ver']"):
        if m := re.fullmatch(rf"{pmcid}\.(\d+)", (e.text or "").strip()):
            return int(m.group(1))
    return None


def figure_urls(
    http: Http, pmcid: str, hrefs: list[str], version: int | None = None, named: Collection[str] = ()
) -> dict[str, str]:
    """Where each image is, for those the open-data bucket holds: in
    `version` of the article, else in the newest version that has it. The
    file named exactly so, else the same name with another image extension
    (JATS hrefs may carry none). Upper and lower case count as the same if
    no file has the exact name. A file that is itself in `named`, the
    article's other image names, is another figure's.

    Checked on 2026-12-31 on 90 papers of the corpus query, 2015-2025: all 429
    images named in the bucket's own XML were there, and all 60 named in
    Europe PMC's XML of 18 more. europepmc.org's `bin/`
    path answers 403 (a page against bots), so it is not used."""
    versions: dict[int, set[str]] = {}
    params: dict[str, str | int] = {"list-type": 2, "prefix": f"{pmcid}."}
    while True:
        page = ET.fromstring(http.get(OPEN_DATA, params))
        for key in page.iter(f"{_S3}Key"):
            folder, _, name = (key.text or "").partition("/")
            number = folder.rpartition(".")[2]
            if name and number.isdigit():
                versions.setdefault(int(number), set()).add(name)
        token = page.findtext(f"{_S3}NextContinuationToken")
        if not token:
            break
        params = {**params, "continuation-token": token}
    found = {}
    for href in hrefs:
        others = (_split_image(href)[0] + ext for ext in _IMAGES)
        names = (href, *(n for n in others if n not in named))
        for v in sorted(versions, key=lambda v: (v == version, v), reverse=True):
            files = {f.lower(): f for f in versions[v]} | {f: f for f in versions[v]}
            name = next((files.get(n, files.get(n.lower())) for n in names
                         if n.lower() in files and _split_image(n)[1]), None)
            if name:
                found[href] = f"{OPEN_DATA}{pmcid}.{v}/{urllib.parse.quote(name)}"
                break
    return found


def write_atomic(path: Path, data: bytes) -> None:
    """Write to a temporary file and rename, so an interrupted run never
    leaves a half-written file that a later run would take as done."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def _figure_file(href: str, ext: str) -> str:
    """A file name of its own for each href, ending in the extension of the
    image fetched (`fig1.tif` fetched as a JPEG is `fig1.tif.jpg`, apart from
    `fig1.jpg`): the href's folders kept and any character a file name cannot
    hold replaced. When that changed the name, a short hash of the href is
    added, so `fig 1` and `fig_1` (or `a/fig1` and `a_fig1`) stay apart."""
    stem, own = _split_image(href)
    if own != ext:
        stem = href
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", stem)
    return f"{safe}{ext}" if safe == stem else f"{safe}-{hashlib.sha256(href.encode()).hexdigest()[:8]}{ext}"


def _download_figures(http: Http, paper: PaperDownload, xml: bytes, folder: Path) -> None:
    """The images not there yet; the bucket is asked only if there are any."""
    hrefs, missing = figure_hrefs(xml), []
    own = {_figure_file(h, ext): h for h in hrefs if (ext := _split_image(h)[1])}
    for href in hrefs:
        files = {_figure_file(href, ext) for ext in {_split_image(href)[1], *_IMAGES} - {""}}
        if any((folder / f).exists() for f in files if own.get(f, href) == href):
            paper.figures[href] = "cached"
        else:
            paper.figures[href] = "failed"
            missing.append(href)
    if not missing:
        return
    try:
        urls = figure_urls(http, paper.pmcid, missing, _version(xml, paper.pmcid), hrefs)
    except (HttpError, ET.ParseError) as e:
        paper.errors.append(f"no list of images: {e}")
        return
    for href in missing:
        if href not in urls:
            paper.errors.append(f"image {href} is not in {OPEN_DATA}")
            continue
        try:
            body = http.get(urls[href])
        except HttpError as e:
            paper.errors.append(str(e))
            continue
        ext = _split_image(urls[href])[1]
        write_atomic(folder / _figure_file(href, ext if href.endswith(ext) else ext.lower()), body)
        paper.figures[href] = "downloaded"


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
    (off by default: nothing in the pipeline reads an image), into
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
            _download_figures(http, paper, xml_path.read_bytes(), folder / "figures")
        report.append(paper)
    return report
