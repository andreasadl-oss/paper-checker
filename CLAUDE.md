# paper-checker

Read `README.md` (goals, design), `GLOSSARY.md` (domain terms) and
`docs/adr/` (settled decisions) before changing anything. Treat ADRs as
settled unless the user reopens one.

Test-first: each check starts from hand-worked examples (the book's where
possible), which become its tests.

## Agent skills

### Issue tracker

Issues are local markdown files under `.scratch/<feature>/`. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default roles, recorded as a `Status:` line in each issue file. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` plus `docs/adr/` at the root. See `docs/agents/domain.md`.
