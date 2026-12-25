// Labels a paper on its page as a person would: node label_page.cjs PAGE ANSWERS OUT [SCREENSHOT]
// Real clicks and mouse drags. OUT gets the exported file.
const { chromium } = require("playwright");
const fs = require("fs");
const assert = require("assert");
const [, , pageFile, answersFile, outFile, shot] = process.argv;
const answers = JSON.parse(fs.readFileSync(answersFile, "utf8"));
const LISTS = Object.keys(answers.drawn);

(async () => {
  const browser = await chromium.launch(fs.existsSync("/opt/pw-browsers/chromium") ? { executablePath: "/opt/pw-browsers/chromium" } : {});
  const context = await browser.newContext({ viewport: { width: 1360, height: 900 }, deviceScaleFactor: 2, acceptDownloads: true });
  const requests = [], errors = [], dialogs = [];
  let page = await context.newPage();
  const watch = p => {
    p.on("request", r => { if (!/^(file|blob):/.test(r.url())) requests.push(r.url()); });
    p.on("pageerror", e => errors.push(String(e)));
    p.on("dialog", d => d.accept(dialogs.shift()));
  };
  watch(page);
  const url = "file://" + pageFile;
  await page.goto(url);

  const message = () => page.locator("#message").innerText();
  const key = s => JSON.stringify([s.kind, s.table || s.paragraph || s.figure, s.row, s.col, s.footnote]);
  const at = s => page.locator(`[data-at='${key(s)}']`);
  async function drag(source, text) {
    const e = at(source);
    await e.scrollIntoViewIfNeeded();
    const [a, b] = await e.evaluate((e, text) => {
      const n = e.firstChild, i = n.data.search(new RegExp("(?<![\\d.])" + text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "(?!\\.?\\d)"));
      const box = (from, to) => { const r = document.createRange(); r.setStart(n, from); r.setEnd(n, to); const q = r.getClientRects(); return q[0]; };
      const p = box(i, i + 1), q = box(i + text.length - 1, i + text.length);
      return [[p.left + 0.5, p.top + p.height / 2], [q.right - 0.5, q.top + q.height / 2]];
    }, text);
    await page.mouse.move(...a); await page.mouse.down(); await page.mouse.move(...b, { steps: 4 }); await page.mouse.up();
  }
  async function choose({ text, source }) {
    if (source.kind !== "cell") return drag(source, text);
    await page.evaluate(() => getSelection().removeAllRanges());
    const cell = at(source);
    await cell.click();
    if (await page.locator("#pick b").innerText() === text) return;
    const part = page.locator("#pick button.part").getByText(text, { exact: true }).first();
    if (await part.count()) await part.click(); else await drag(source, text);
  }
  async function put(field, o, last = false) {
    await choose(o);
    assert.equal(await page.locator("#pick b").innerText(), o.text);
    const slot = page.locator(`button[data-field="${field}"]`);
    await (last ? slot.last() : slot.first()).click();
    assert.equal(await message(), "", field);
  }
  const anyCell = (table, row, col) => ({ kind: "cell", table, row, col });

  // 1. Counts: all five are needed; one is wrong at first.
  await page.click("#lock");
  assert.match(await message(), /all five counts/);
  for (const k of LISTS) await page.fill(`#count-${k}`, String(k === "summaries" ? 5 : answers.counts[k]));
  await page.click("#lock");
  dialogs.push("6", "missed one");
  await page.click("#change-summaries");
  assert.equal(await page.locator("#item-s6").count(), 1);

  // A cut number and a second place are refused.
  await page.click("#item-c1");
  await drag({ kind: "text", paragraph: "r2" }, "87.5");
  await page.evaluate(() => {  // "7.5" of "87.5"
    const n = document.querySelector(`[data-at*='"r2"']`).firstChild, i = n.data.indexOf("7.5%"), r = document.createRange();
    r.setStart(n, i); r.setEnd(n, i + 3);
    getSelection().removeAllRanges(); getSelection().addRange(r);
    n.parentElement.dispatchEvent(new MouseEvent("mouseup", { bubbles: true }));
  });
  assert.match(await message(), /only part of a number/);

  // 2. Every item, field by field.
  const items = LISTS.flatMap(k => answers.record[k]);
  for (const [i, item] of items.entries()) {
    await page.click(`#item-${item.id}`);
    for (const [name, value] of Object.entries(item)) {
      if (["id", "table", "groups", "variables", "qualifiers"].includes(name)) continue;
      await put(name, value[0]);
    }
    for (const q of item.qualifiers || []) await put(q.kind, q.value[0]);
    for (const [k, g] of (item.groups || []).entries()) {
      if (k) await page.getByText("Add a group").click();
      await put(`groups[${k}].n`, g.n[0]);
      for (const q of g.qualifiers) await put(`groups[${k}].${q.kind}`, q.value[0]);
      for (const f of ["count_col", "percentage_col"]) {
        await at(anyCell(item.table, item.variables[0].rows[0], g[f])).click();
        await page.click(`button[data-field="groups[${k}].${f}"]`);
      }
    }
    for (const [k, v] of (item.variables || []).entries()) {
      if (k) await page.getByText("Add a variable").click();
      await put(`variables[${k}].name`, v.name[0]);
      for (const r of [...v.rows].reverse()) {
        await at(anyCell(item.table, r, item.groups[0].count_col)).click();
        await page.click(`button[data-field="variables[${k}].rows"]`);
      }
    }
    if (item.id === "c1") {
      await choose({ text: "88%", source: { kind: "text", paragraph: "a1" } });
      await page.locator(`button[data-field="sensitivity"]`).click();
      assert.match(await message(), /already has a place/);
      if (shot) { await page.locator("#item-c1").click(); }
    }
    if (item.id === "c2") {  // Work survives closing the tab.
      await page.close();
      page = await context.newPage(); watch(page);
      await page.goto(url);
      await page.click("#item-c2");
      assert.equal(await page.locator(".value").count(), 15);
    }
    if (shot && item.id === "s4") {
      await page.click("#item-s4");
      await at(anyCell("t1", 2, 2)).click();
      await page.evaluate(() => { document.getElementById("paper").scrollTop = 0; document.getElementById("panel").scrollTop = 260; });
      await page.screenshot({ path: shot });
    }
    // Not sure, then sure again.
    const ask = page.locator(".ask").first();
    await ask.click(); await page.locator(".unsure input").fill("why"); await ask.click();
    await page.click("#finish");
    assert.equal(await page.locator(`#item-${item.id}.done`).count(), 1, `${item.id}: ${await message()}`);
  }

  // 3. Export; import into an empty browser; export the same again.
  const save = async p => {
    const [d] = await Promise.all([p.waitForEvent("download"), p.click("#export")]);
    assert.equal(d.suggestedFilename(), `${answers.record.document}.labels.json`);
    return JSON.parse(fs.readFileSync(await d.path(), "utf8"));
  };
  const first = await save(page);
  fs.writeFileSync(outFile, JSON.stringify(first));
  const other = await (await browser.newContext({ acceptDownloads: true })).newPage();
  watch(other);
  await other.goto(url);
  await other.setInputFiles("#file", outFile);
  await other.waitForSelector("#export");
  const second = await save(other);
  assert.deepEqual({ ...second, saved_at: 0 }, { ...first, saved_at: 0 });

  assert.deepEqual(requests, []);
  assert.deepEqual(errors, []);
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
