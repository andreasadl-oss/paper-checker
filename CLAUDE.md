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

The book PDF is in the repo: `docs/book/` (see its README for the
source and licence). Use `pdftotext -layout` to search it, and
`pdftoppm -f N -l N -r 110 -png` to render page N. Printed page numbers
match the PDF's page index.

## Agent skills

### Issue tracker

Issues are local markdown files under `.scratch/<feature>/`. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default roles, recorded as a `Status:` line in each issue file. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` plus `docs/adr/` at the root. See `docs/agents/domain.md`.
