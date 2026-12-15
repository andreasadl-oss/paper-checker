# paper-checker

Read `README.md` (goals, design), `GLOSSARY.md` (domain terms) and
`docs/adr/` (settled decisions) before changing anything. Treat ADRs as
settled unless the user reopens one.

Test-first: each check starts from hand-worked examples (the book's where
possible), which become its tests.

When a book example has a slip (it contradicts itself or its own
arithmetic), record it in `docs/book-errata.md` and point to the entry from
the test comment. Check against the rendered PDF page, not only extracted
text.

Getting the book PDF. It is not in the repo, and a copy in a session's
scratchpad is gone in the next session. Zenodo record 14871843, one file,
"Heathers J An Introduction to Forensic Metascience (2025).pdf",
md5 a40821fedeaf373fa0c82fb86828df89. Don't probe the sites first:

- From a cloud session, `curl` to zenodo.org gets a 403 ("unusual traffic
  from your network"), and jamesheathers.curve.space gets a 429 behind a
  bot checkpoint.
- What works: ask the web-fetch agent for
  `https://zenodo.org/records/14871843/files/Heathers%20J%20An%20Introduction%20to%20Forensic%20Metascience%20(2025).pdf?download=1`.
  The harness note after its report names the saved PDF. Copy it to the
  scratchpad and check the md5.
- Then use `pdftotext -layout` to search it, and
  `pdftoppm -f N -l N -r 110 -png` to render page N. Printed page numbers
  match the PDF's page index.

## Agent skills

### Issue tracker

Issues are local markdown files under `.scratch/<feature>/`. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default roles, recorded as a `Status:` line in each issue file. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` plus `docs/adr/` at the root. See `docs/agents/domain.md`.
