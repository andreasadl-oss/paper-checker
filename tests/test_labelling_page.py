"""The labelling page (issue #51): what it is made of, and what it exports.

The page itself is driven in a real browser by tests/browser/label_page.py
(not in this suite: it needs node, Playwright and Chromium). That test types
in the practice answers and must export the very file read here.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from dtacheck.adapters.jats import parse_jats
from dtacheck.schema.provenance import verify
from dtacheck.schema.record import (SCALE_FIELDS, Comparison, FrequencyTable, HypothesisTest, RegressionRow, Summary)
from dtacheck.validation.draw import ITEM_KINDS, LabelDraw
from dtacheck.validation.labels import Labels, load_labels
from dtacheck.validation.page import KINDS, page
from dtacheck.validation.practice import ANSWERS, PAPER, SEED

ROOT = Path(__file__).resolve().parents[1]
MODELS = dict(zip(ITEM_KINDS, (Comparison, Summary, FrequencyTable, HypothesisTest, RegressionRow)))


def practice():
    return parse_jats(PAPER.read_bytes())


def data_of(html):
    return json.loads(re.search(r'<script type="application/json" id="data">(.*?)</script>', html, re.S)[1])


def test_the_page_asks_for_every_field_of_the_record():
    # Left out: the stated percent scales, and the summaries a test compares.
    # A field added to the record must be added to the page (or here).
    assert [k.name for k in KINDS] == list(ITEM_KINDS)
    for k in KINDS:
        asked = {name for name, _, _ in k.fields}
        if k.name == "frequency_tables":  # its groups and variables have lines of their own
            assert asked == {"label"}
        else:
            assert asked == set(MODELS[k.name].OCCURRENCE_FIELDS) - set(SCALE_FIELDS)


def test_the_page_holds_the_whole_paper_and_loads_nothing():
    html = page(practice(), SEED, full=False)
    data = data_of(html)
    texts = [b["text"] for b in data["blocks"] if b["type"] == "text"]
    assert texts == [p.text for p in practice().paragraphs]
    tables = [b for b in data["blocks"] if b["type"] == "table"]
    assert [[(c["row"], c["col"], c["text"]) for row in b["rows"] for c in row] for b in tables] == [
        [(c.row, c.col, c.text) for c in t.cells] for t in practice().tables]
    assert "default-src 'none'" in html
    assert not re.search(r"https?://|<link|\bsrc=|@import|fetch\(|XMLHttp", html)


def test_text_of_the_paper_cannot_end_the_script():
    xml = PAPER.read_text().replace("Results</title>", "&lt;/script&gt;&lt;b&gt;</title>")
    html = page(parse_jats(xml.encode()), SEED, full=False)
    assert [b["text"] for b in data_of(html)["blocks"] if b["type"] == "heading"][-1] == "</script><b>"


def test_the_page_never_reads_or_imports_an_extraction(tmp_path):
    # `pages` runs in a process of its own beside an extraction of the same
    # paper; every file it opens and every module it loads is recorded.
    corpus, labelling = tmp_path / "corpus", tmp_path / "labelling"
    (corpus / "papers").mkdir(parents=True)
    (corpus / "papers" / "PRACTICE.xml").write_bytes(PAPER.read_bytes())
    for d in ("pipeline/records", "cache/extract", "labelling/pilot"):
        (tmp_path / d).mkdir(parents=True)
        (tmp_path / d / "PRACTICE.json").write_text('{"document": "PRACTICE", "text": "FROM-THE-PIPELINE"}')
    LabelDraw("pilot", 1, 1, ["PRACTICE"], []).save(labelling / "pilot" / "draw.json")
    code = f"""
import sys
opened = []
sys.addaudithook(lambda name, args: opened.append(str(args[0])) if name in ("open", "os.listdir", "os.scandir") else None)
from dtacheck.validation.__main__ import main
assert main(["--corpus", {str(corpus)!r}, "--root", {str(labelling)!r}, "pages", "pilot"]) == 0
print("OPENED", *sorted({{p for p in opened if p.startswith({str(tmp_path)!r})}}), sep="\\n")
print("LOADED", *sorted(m for m in sys.modules if m.startswith("dtacheck")), sep="\\n")
"""
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout
    opened, loaded = out.split("OPENED\n")[1].split("LOADED\n")
    made = labelling / "pilot" / "pages" / "PRACTICE.html"
    assert set(opened.split("\n")) - {""} == {
        str(labelling / "pilot" / "draw.json"), str(corpus / "papers" / "PRACTICE.xml"), f"{made}.part"}
    assert not [m for m in loaded.split() if m.startswith(("dtacheck.extract", "dtacheck.pipeline", "dtacheck.validation.compare"))]
    assert "FROM-THE-PIPELINE" not in made.read_text()


# --- The exported file -------------------------------------------------------------------------

def test_the_practice_answers_are_a_paper_record_with_no_failure():
    labels = load_labels(ANSWERS)
    assert labels.counts == {"comparisons": 3, "summaries": 6, "frequency_tables": 1, "tests": 5, "regressions": 2}
    assert {k: len(v) for k, v in labels.drawn.items()} == {
        "comparisons": 3, "summaries": 4, "frequency_tables": 1, "tests": 4, "regressions": 2}
    assert not labels.unfinished
    record = verify(labels.record, practice())
    assert not record.failures and not record.no_pair
    # 3 rows of 2 groups: women, men, smokers.
    assert [f"{r.count[0].text} ({r.percentage[0].text})" for r in record.frequencies] == [
        "18 (45.0)", "33 (55.0)", "22 (55.0)", "27 (45.0)", "14 (35.0)", "15 (25.0)"]


def edited(**change):
    return {**json.loads(ANSWERS.read_text()), **change}


def test_labels_of_items_that_were_not_drawn_are_refused():
    counts = {**edited()["counts"], "summaries": 5}  # so number 6 cannot be drawn
    with pytest.raises(ValidationError, match="summaries drawn"):
        Labels.model_validate(edited(counts=counts))
    drawn = {**edited()["drawn"], "summaries": [1, 2, 3, 4]}
    with pytest.raises(ValidationError, match="summaries drawn"):
        Labels.model_validate(edited(drawn=drawn))


def test_unfinished_items_are_named():
    record = {**edited()["record"], "regressions": []}
    assert Labels.model_validate(edited(record=record)).unfinished == ["b1", "b2"]


def test_labels_belong_to_the_draw(tmp_path):
    assert load_labels(ANSWERS, LabelDraw("p", SEED, 1, ["PRACTICE"], []))
    for other in (LabelDraw("p", SEED, 1, ["PMC1"], []), LabelDraw("p", SEED, 1, ["PRACTICE"], ["PRACTICE"]),
                  LabelDraw("p", SEED + 1, 1, ["PRACTICE"], [])):
        with pytest.raises(ValueError):
            load_labels(ANSWERS, other)
