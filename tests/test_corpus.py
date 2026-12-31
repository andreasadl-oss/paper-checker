"""Tests for corpus/ (issue #41): query, frame, seeded samples, download.

No test touches the network: `FakeHttp` answers from a dict and records
every request. Ids are invented and cannot exist (PMC0000001 ...: real PMCIDs
have no leading zero) and the XML is
hand-written (ADR 0010).
"""

import http.client
import json
import ssl
from datetime import datetime, timezone

import pytest

from dtacheck.corpus.__main__ import main
from dtacheck.corpus.europepmc import (
    OPEN_DATA, POPULATION, Frame, build_query, download, fetch_frame, figure_hrefs, figure_urls, fulltext_url,
)
from dtacheck.corpus.http import HttpError, PoliteHttp
from dtacheck.corpus.sample import draw_samples


class FakeHttp:
    def __init__(self, answers=None, fail=()):
        self.answers = answers or {}
        self.fail = set(fail)
        self.calls = []

    def get(self, url, params=None):
        self.calls.append((url, dict(params or {})))
        if url in self.fail:
            raise HttpError(url, 404, "Not Found")
        if callable(self.answers.get(url)):
            return self.answers[url](params)
        return self.answers[url]


SEARCH = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"


def search_pages(pages, hit_count):
    """Europe PMC idlist pages: each a list of (pmcid or None); cursors c1, c2, ..."""
    def answer(params):
        i = 0 if params["cursorMark"] == "*" else int(params["cursorMark"][1:])
        results = [{"id": str(k), "source": "MED", **({"pmcid": p} if p else {})}
                   for k, p in enumerate(pages[i] if i < len(pages) else [])]
        nxt = f"c{i + 1}" if i < len(pages) else params["cursorMark"]
        return json.dumps({"hitCount": hit_count, "nextCursorMark": nxt,
                           "resultList": {"result": results}}).encode()
    return {SEARCH: answer}


# --- Query and frame -------------------------------------------------------------
def test_query_is_adr_0004():
    assert build_query() == (
        'KW:"Sensitivity and Specificity" AND PUB_YEAR:[2015 TO 2025] AND OPEN_ACCESS:Y AND IN_EPMC:Y'
    )


def test_frame_pages_through_every_hit_and_records_the_query():
    http = FakeHttp(search_pages([["PMC0000003", "PMC0000001"], ["PMC0000002", None]], hit_count=4))
    frame = fetch_frame(http, now=lambda: datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc))
    assert frame.ids == ["PMC0000001", "PMC0000002", "PMC0000003"]  # sorted
    assert frame.hit_count == 4
    assert frame.without_pmcid == 1
    assert frame.query == build_query()
    assert frame.run_at == "2026-12-19T12:00:00+00:00"
    assert "JATS full text" in frame.population and frame.population == POPULATION
    cursors = [params["cursorMark"] for _, params in http.calls]
    assert cursors == ["*", "c1", "c2"]
    assert all(p["resultType"] == "idlist" and p["query"] == build_query() for _, p in http.calls)


def test_frame_round_trips(tmp_path):
    frame = Frame("q", "2026-12-19T12:00:00+00:00", 2, POPULATION, ["PMC1", "PMC2"])
    frame.save(tmp_path / "frame.json")
    assert Frame.load(tmp_path / "frame.json") == frame


# --- Samples -----------------------------------------------------------------------
FRAME = Frame("q", "2026-12-19", 500, POPULATION, [f"PMC{9000000 + i}" for i in range(500)])


def test_same_seed_same_samples():
    a = draw_samples(FRAME, 42, held_out=50, pilot=20, full=100)
    b = draw_samples(FRAME, 42, held_out=50, pilot=20, full=100)
    assert a == b
    assert draw_samples(FRAME, 43, held_out=50, pilot=20, full=100).sets != a.sets


def test_samples_are_disjoint_and_sized():
    s = draw_samples(FRAME, 7, held_out=150, pilot=50, full=300)
    assert {k: len(v) for k, v in s.sets.items()} == {"held_out": 150, "pilot": 50, "full": 300}
    every = [i for ids in s.sets.values() for i in ids]
    assert len(set(every)) == len(every) == 500
    assert set(every) <= set(FRAME.ids)
    assert s.frame_digest == FRAME.digest() and s.seed == 7


# Growing the pilot or the full sample never moves a held-out paper.
def test_held_out_does_not_depend_on_other_sizes():
    a = draw_samples(FRAME, 7, held_out=100, pilot=10, full=50)
    b = draw_samples(FRAME, 7, held_out=100, pilot=60, full=300)
    assert a.sets["held_out"] == b.sets["held_out"]
    assert b.sets["pilot"][:10] == a.sets["pilot"]


# The frame's order as returned does not matter, only its ids.
def test_samples_do_not_depend_on_frame_order():
    shuffled = Frame("q", "x", 500, POPULATION, list(reversed(FRAME.ids)))
    assert draw_samples(shuffled, 3, held_out=5, pilot=5, full=5).sets == \
        draw_samples(FRAME, 3, held_out=5, pilot=5, full=5).sets


def test_samples_larger_than_frame_refused():
    with pytest.raises(ValueError, match="frame has 500"):
        draw_samples(FRAME, 1, held_out=200, pilot=200, full=200)


def test_a_drawn_sample_is_not_overwritten(tmp_path):
    s = draw_samples(FRAME, 1, held_out=5, pilot=5, full=5)
    s.save(tmp_path / "samples.json")
    with pytest.raises(FileExistsError):
        draw_samples(FRAME, 2, held_out=5, pilot=5, full=5).save(tmp_path / "samples.json")
    s.save(tmp_path / "samples.json", overwrite=True)


# --- Download ------------------------------------------------------------------------
# An invented article: one figure, one table printed as an image, one table
# in XML, an inline graphic and a supplement (neither fetched).
ARTICLE = b"""<?xml version="1.0"?>
<article xmlns:xlink="http://www.w3.org/1999/xlink"><body>
<p>Text <inline-graphic xlink:href="inl1"/></p>
<fig id="f1"><label>Figure 1</label><graphic xlink:href="fig1"/></fig>
<table-wrap id="t1"><graphic xlink:href="tab1.png"/></table-wrap>
<table-wrap id="t2"><table><tr><td>1</td></tr></table></table-wrap>
<supplementary-material><media xlink:href="supp.docx"/></supplementary-material>
</body></article>"""


def test_figure_hrefs_from_figures_and_table_images():
    assert figure_hrefs(ARTICLE) == ["fig1", "tab1.png"]


# Europe PMC's XML names one image twice in its figure, as a JPEG and as a
# small GIF: one image, the JPEG. The same name in another figure is another.
def test_one_image_in_two_formats_is_fetched_once():
    article = b"""<article xmlns:xlink="http://www.w3.org/1999/xlink"><body>
    <fig><alternatives><graphic xlink:href="g1.gif"/><graphic xlink:href="g1.jpg"/></alternatives></fig>
    <fig><graphic xlink:href="g2a.jpg"/><graphic xlink:href="g2b.jpg"/></fig>
    <fig><graphic xlink:href="g1.png"/></fig></body></article>"""
    assert figure_hrefs(article) == ["g1.jpg", "g2a.jpg", "g2b.jpg", "g1.png"]


def listing(files):
    """PMC's open-data bucket: `files` (key -> body), listed two keys a page."""
    def answer(params):
        keys = sorted(k for k in files if k.startswith(params["prefix"]))
        start = int(params.get("continuation-token", 0))
        more = start + 2 < len(keys)
        return ('<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
                + "".join(f"<Contents><Key>{k}</Key></Contents>" for k in keys[start:start + 2])
                + f"<IsTruncated>{str(more).lower()}</IsTruncated>"
                + (f"<NextContinuationToken>{start + 2}</NextContinuationToken>" if more else "")
                + "</ListBucketResult>").encode()
    return {OPEN_DATA: answer} | {OPEN_DATA + k.replace(" ", "%20"): v for k, v in files.items()}


def figure_url(pmcid, name):
    return f"{OPEN_DATA}{pmcid}.1/{name}"


def answers_for(*pmcids):
    files = {}
    for p in pmcids:
        files |= {f"{p}.1/fig1.jpg": b"JPEG", f"{p}.1/tab1.png": b"PNG", f"{p}.1/{p}.1.xml": ARTICLE}
    return {fulltext_url(p): ARTICLE for p in pmcids} | listing(files)


# The file of that very name; without one, the same name with an image's
# extension, a JPEG first (Europe PMC's hrefs often have no extension). A
# paper with several versions: the newest that has it, 10 after 9. PMC10 is not PMC1.
def test_figure_urls_from_the_open_data_bucket():
    http = FakeHttp(listing(dict.fromkeys([
        "PMC1.9/fig1.jpg", "PMC1.9/old.jpg", "PMC1.10/fig1.gif", "PMC1.10/fig1.jpg", "PMC1.10/tab1.png",
        "PMC1.10/fig2.tif", "PMC1.10/fig2.jpg", "PMC1.10/fig3.pdf", "PMC1.10/fig 4.jpg", "PMC10.1/other.jpg"], b"")))
    new = OPEN_DATA + "PMC1.10/"
    assert figure_urls(http, "PMC1", ["fig1", "tab1.png", "fig2.tif", "fig1.tif", "fig3", "fig 4", "old", "other"]) == {
        "fig1": new + "fig1.jpg", "tab1.png": new + "tab1.png", "fig2.tif": new + "fig2.tif",
        "fig1.tif": new + "fig1.jpg", "fig 4": new + "fig%204.jpg",
        "old": OPEN_DATA + "PMC1.9/old.jpg"}
    assert figure_urls(http, "PMC2", ["fig1"]) == {}
    http = FakeHttp(listing({"PMC1.1/Fig1.JPG": b""}))  # upper and lower case
    assert figure_urls(http, "PMC1", ["fig1", "Fig1.jpg"]) == dict.fromkeys(
        ["fig1", "Fig1.jpg"], OPEN_DATA + "PMC1.1/Fig1.JPG")


def test_download_writes_xml_and_figures(tmp_path):
    http = FakeHttp(answers_for("PMC1"))
    [r] = download(http, ["PMC1"], tmp_path, figures=True)
    assert r.xml == "downloaded" and r.figures == {"fig1": "downloaded", "tab1.png": "downloaded"}
    assert (tmp_path / "PMC1" / "PMC1.xml").read_bytes() == ARTICLE
    assert (tmp_path / "PMC1" / "figures" / "fig1.jpg").read_bytes() == b"JPEG"
    assert (tmp_path / "PMC1" / "figures" / "tab1.png").read_bytes() == b"PNG"
    assert not list(tmp_path.rglob("*.part"))


# A second run fetches nothing already there.
def test_download_is_cached(tmp_path):
    download(FakeHttp(answers_for("PMC1")), ["PMC1"], tmp_path, figures=True)
    http = FakeHttp(answers_for("PMC1"))
    [r] = download(http, ["PMC1"], tmp_path, figures=True)
    assert http.calls == []
    assert r.xml == "cached" and set(r.figures.values()) == {"cached"}


# A failure is recorded, the rest goes on, and the next run retries only
# what is missing.
def test_download_resumes_after_failures(tmp_path):
    answers = answers_for("PMC1", "PMC2")
    first = download(FakeHttp(answers, fail={fulltext_url("PMC1"), figure_url("PMC2", "fig1.jpg")}),
                     ["PMC1", "PMC2"], tmp_path, figures=True)
    assert first[0].xml == "failed" and first[0].errors
    assert first[1].figures == {"fig1": "failed", "tab1.png": "downloaded"}
    http = FakeHttp(answers)
    second = download(http, ["PMC1", "PMC2"], tmp_path, figures=True)
    fetched = {url for url, _ in http.calls}
    assert fetched == {OPEN_DATA, fulltext_url("PMC1"), figure_url("PMC1", "fig1.jpg"), figure_url("PMC1", "tab1.png"),
                       figure_url("PMC2", "fig1.jpg")}
    assert all(not r.errors for r in second)


# An image the bucket does not hold, or a listing that fails, costs the
# images only; the saved file keeps the extension of what was fetched.
def test_download_figures_missing_at_the_source(tmp_path):
    answers = {fulltext_url("PMC1"): ARTICLE} | listing({"PMC1.1/fig1.png": b"PNG"})
    [r] = download(FakeHttp(answers), ["PMC1"], tmp_path, figures=True)
    assert r.figures == {"fig1": "downloaded", "tab1.png": "failed"} and len(r.errors) == 1
    assert [f.name for f in (tmp_path / "PMC1" / "figures").iterdir()] == ["fig1.png"]
    [r] = download(FakeHttp(answers), ["PMC1"], tmp_path, figures=True)
    assert r.figures["fig1"] == "cached"
    [r] = download(FakeHttp(answers, fail={OPEN_DATA}), ["PMC1"], tmp_path / "b", figures=True)
    assert r.xml == "downloaded" and set(r.figures.values()) == {"failed"} and len(r.errors) == 1


# Two images that differ only in their extension: one that failed is not taken
# as done because the other is there, and neither overwrites the other.
def test_download_images_that_differ_in_extension(tmp_path):
    article = ARTICLE.replace(b'"fig1"', b'"tab1.jpg"')
    answers = {fulltext_url("PMC1"): article} | listing({"PMC1.1/tab1.jpg": b"JPEG", "PMC1.1/tab1.png": b"PNG"})
    [r] = download(FakeHttp(answers, fail={figure_url("PMC1", "tab1.png")}), ["PMC1"], tmp_path, figures=True)
    assert r.figures == {"tab1.jpg": "downloaded", "tab1.png": "failed"}
    [r] = download(FakeHttp(answers), ["PMC1"], tmp_path, figures=True)
    assert r.figures == {"tab1.jpg": "cached", "tab1.png": "downloaded"}
    folder = tmp_path / "PMC1" / "figures"
    assert {f.name: f.read_bytes() for f in folder.iterdir()} == {"tab1.jpg": b"JPEG", "tab1.png": b"PNG"}


# An image is never taken from another figure: not at the source (g1.png is
# missing, g1.jpg is another figure's), nor on disk (g1.png is there, g1 is not).
def test_download_never_takes_another_figures_image(tmp_path):
    def article(*hrefs):
        figs = "".join(f'<fig><graphic xlink:href="{h}"/></fig>' for h in hrefs)
        return f'<article xmlns:xlink="http://www.w3.org/1999/xlink"><body>{figs}</body></article>'.encode()

    answers = {fulltext_url("PMC1"): article("g1.jpg", "g1.png")} | listing({"PMC1.1/g1.jpg": b"1"})
    [r] = download(FakeHttp(answers), ["PMC1"], tmp_path, figures=True)
    assert r.figures == {"g1.jpg": "downloaded", "g1.png": "failed"}
    answers = {fulltext_url("PMC2"): article("g1", "g1.png")} | listing({"PMC2.1/g1.jpg": b"1", "PMC2.1/g1.png": b"2"})
    [r] = download(FakeHttp(answers, fail={figure_url("PMC2", "g1.jpg")}), ["PMC2"], tmp_path, figures=True)
    assert r.figures == {"g1": "failed", "g1.png": "downloaded"}
    [r] = download(FakeHttp(answers), ["PMC2"], tmp_path, figures=True)
    assert r.figures == {"g1": "downloaded", "g1.png": "cached"}


# Two versions of an article may use one name for different images: the XML's
# own version goes first, if the XML states it, else the newest.
@pytest.mark.parametrize("stated, image", [("PMC1.1", b"v1"), ("PMC1.3", b"v2"), (None, b"v2")])
def test_download_takes_the_images_of_the_xmls_version(tmp_path, stated, image):
    article = ARTICLE.replace(b"<body>", b'<front><article-id pub-id-type="pmcid-ver">%s</article-id></front><body>'
                              % stated.encode()) if stated else ARTICLE
    answers = {fulltext_url("PMC1"): article} | listing({"PMC1.1/fig1.jpg": b"v1", "PMC1.2/fig1.jpg": b"v2"})
    download(FakeHttp(answers), ["PMC1"], tmp_path, figures=True)
    assert (tmp_path / "PMC1" / "figures" / "fig1.jpg").read_bytes() == image


# Figures are opt-in: nothing in the pipeline reads an image (#57).
def test_download_xml_only_by_default(tmp_path):
    http = FakeHttp(answers_for("PMC1"))
    [r] = download(http, ["PMC1"], tmp_path)
    assert r.figures == {} and len(http.calls) == 1


# A body that is not well-formed XML (an error page served with 200) is not
# saved, so the next run fetches it again; one already saved by an older run
# is fetched again too.
def test_download_does_not_keep_xml_that_does_not_parse(tmp_path):
    [r] = download(FakeHttp({fulltext_url("PMC1"): b"<html>busy"}), ["PMC1"], tmp_path)
    assert r.xml == "failed" and "not well-formed" in r.errors[0]
    assert not (tmp_path / "PMC1" / "PMC1.xml").exists()
    (tmp_path / "PMC1").mkdir()
    (tmp_path / "PMC1" / "PMC1.xml").write_bytes(b"")
    [r] = download(FakeHttp(answers_for("PMC1")), ["PMC1"], tmp_path)
    assert r.xml == "downloaded" and (tmp_path / "PMC1" / "PMC1.xml").read_bytes() == ARTICLE


# Hrefs that differ only in folder or in characters a file name cannot hold
# get files of their own.
def test_figure_files_do_not_collide(tmp_path):
    article = ARTICLE.replace(b'"fig1"', b'"a/fig1"').replace(b'"tab1.png"', b'"b/fig1"')
    article = article.replace(b'</body>', b'<fig><graphic xlink:href="fig 2"/></fig>'
                              b'<fig><graphic xlink:href="fig_2"/></fig></body>')
    hrefs = ["a/fig1", "b/fig1", "fig 2", "fig_2"]
    answers = {fulltext_url("PMC1"): article} | listing({f"PMC1.1/{h}.jpg": h.encode() for h in hrefs})
    [r] = download(FakeHttp(answers), ["PMC1"], tmp_path, figures=True)
    assert r.figures == dict.fromkeys(hrefs, "downloaded")
    contents = {f.read_bytes() for f in (tmp_path / "PMC1" / "figures").iterdir()}
    assert contents == {h.encode() for h in hrefs}


# --- Polite HTTP ------------------------------------------------------------------------
def test_polite_http_spaces_requests(monkeypatch):
    slept, now = [], [0.0]
    http = PoliteHttp(min_interval=0.5, sleep=lambda s: (slept.append(s), now.__setitem__(0, now[0] + s)),
                      clock=lambda: now[0])

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b"ok"

    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout: Response())
    assert http.get("https://example.invalid/a") == b"ok"
    assert http.get("https://example.invalid/b", {"q": "x y"}) == b"ok"
    assert slept == [0.5]


# A 429 or 503 with Retry-After waits at least that long before retrying.
def test_polite_http_honours_retry_after(monkeypatch):
    import email.message
    import urllib.error

    slept = []
    http = PoliteHttp(min_interval=0, sleep=slept.append)
    headers = email.message.Message()
    headers["Retry-After"] = "7"
    answers = [urllib.error.HTTPError("u", 429, "Too Many Requests", headers, None)]

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b"ok"

    def urlopen(req, timeout):
        if answers:
            raise answers.pop()
        return Response()

    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    assert http.get("https://example.invalid/a") == b"ok"
    assert slept == [7.0]


# A connection cut in mid-body is retried, then reported like any failure: it
# must not stop the run.
@pytest.mark.parametrize("error", [http.client.IncompleteRead(b"abc", 97), ssl.SSLEOFError(8, "EOF")])
def test_polite_http_retries_a_cut_connection(monkeypatch, error):
    class Cut:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): raise error

    calls = []
    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: calls.append(1) or Cut())
    with pytest.raises(HttpError):
        PoliteHttp(retries=2, sleep=lambda s: None).get("https://example.org/x")
    assert len(calls) == 3


# --- Command line ----------------------------------------------------------------------
def test_cli_frame_sample_download(tmp_path, capsys):
    root = ["--root", str(tmp_path)]
    pmcids = [f"PMC{i:07d}" for i in range(30)]
    http = FakeHttp(search_pages([pmcids], hit_count=30) | answers_for(*pmcids))
    assert main([*root, "frame"], http=http) == 0
    assert main([*root, "sample", "--seed", "5", "--held-out", "10", "--pilot", "5", "--full", "10"]) == 0
    samples = json.loads((tmp_path / "samples.json").read_text())
    assert samples["seed"] == 5
    # Drawing again would replace the held-out set: refused without --force.
    assert main([*root, "sample", "--seed", "6"]) == 2
    assert main([*root, "download", "pilot"], http=http) == 0
    assert sorted(p.name for p in (tmp_path / "papers").iterdir()) == sorted(samples["sets"]["pilot"])
