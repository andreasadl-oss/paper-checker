"""The labelling page in a real browser (issue #51). Not collected by
`pytest` alone, since it needs node, Playwright and Chromium:

    uv run pytest tests/browser/label_page.py

The practice answers are typed in with the mouse, and the file the page
exports must be the answer file (which the normal suite reads), plus the
count changed on the way.
"""

import json
import os
import subprocess
from pathlib import Path

from dtacheck.adapters.jats import parse_jats
from dtacheck.validation.labels import load_labels
from dtacheck.validation.page import page
from dtacheck.validation.practice import ANSWERS, PAPER, SEED


def test_labelling_the_practice_paper_exports_its_answers(tmp_path):
    html, out = tmp_path / "practice.html", tmp_path / "out.json"
    html.write_text(page(parse_jats(PAPER.read_bytes()), SEED, full=False), encoding="utf-8")
    modules = os.environ.get("NODE_PATH") or subprocess.run(["npm", "root", "-g"], capture_output=True, text=True, check=True).stdout.strip()
    shot = os.environ.get("LABEL_PAGE_SCREENSHOT")
    run = subprocess.run(["node", str(Path(__file__).with_suffix(".cjs")), str(html), str(ANSWERS), str(out), *([shot] if shot else [])],
                         env={**os.environ, "NODE_PATH": modules}, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    load_labels(out)  # valid
    made, answers = json.loads(out.read_text()), json.loads(ANSWERS.read_text())
    (change,) = made.pop("count_changes")
    assert (change["kind"], change["old"], change["new"], change["reason"]) == ("summaries", 5, 6, "missed one")
    answers.pop("count_changes")
    assert {**made, "saved_at": None} == {**answers, "saved_at": None}


FULL = """
const { chromium } = require("playwright");
(async () => {
  const b = await chromium.launch(require("fs").existsSync("/opt/pw-browsers/chromium") ? { executablePath: "/opt/pw-browsers/chromium" } : {});
  const p = await b.newPage();
  await p.goto("file://" + process.argv[1]);
  for (const k of ["comparisons", "summaries", "frequency_tables", "tests", "regressions"]) await p.fill("#count-" + k, "6");
  await p.click("#lock");
  if (await p.locator("[id^=item-s]").count() !== 6) throw "not every item";
  await p.click("#item-s1");
  for (const cell of [[1, 1], [1, 2]]) {
    await p.locator(`#paper table >> nth=0 >> tr >> nth=${cell[0]} >> td >> nth=${cell[1]}`).click();
    await p.locator("button.part").first().click();
    await p.click('button[data-field="mean"]');
  }
  if (await p.locator(".value").count() !== 2) throw "one place only";
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def test_a_full_paper_takes_every_item_and_several_places(tmp_path):
    html = tmp_path / "full.html"
    html.write_text(page(parse_jats(PAPER.read_bytes()), SEED, full=True), encoding="utf-8")
    modules = os.environ.get("NODE_PATH") or subprocess.run(["npm", "root", "-g"], capture_output=True, text=True, check=True).stdout.strip()
    run = subprocess.run(["node", "-e", FULL, str(html)], env={**os.environ, "NODE_PATH": modules}, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
