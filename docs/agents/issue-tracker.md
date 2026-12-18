# Issue tracker: GitHub

Issues and specs for this repo live as GitHub issues on
`andreasadl-oss/paper-checker`. Until 2026-12-18 they were markdown files
under `.scratch/`; they were moved to issues #2–#39 (closed ones kept for
reference) and the folder removed. Git history still has the files.

In Claude Code cloud sessions only `gh api` (REST) works, not `gh issue`;
the commands below use it. `R=repos/andreasadl-oss/paper-checker`.

## Conventions

- **Spec**: an issue labelled `spec`, its tickets linked as sub-issues and
  grouped under a milestone of the same name (e.g. *Checks v0.2*, #32).
- **Ticket**: one issue per ticket, with one category label (`bug`,
  `enhancement`) and one state label (see `triage-labels.md`). Closed when
  done (`state_reason: completed`) or as `wontfix` (`not_planned`).
- **Blocking**: GitHub's native issue dependencies, plus a
  `**Blocked by:** #N` line in the body for readers.
- **Catalogue numbers**: `docs/check-catalogue.md` numbers checks `#1`,
  `#2`, … A bare `#3` in an issue links to issue 3. Write catalogue numbers
  as "catalogue no. 3" or in code (`` `#3` ``).
- **What may be public (ADR 0010)**: every issue becomes public when the
  repo does, history included. Never put results on specific papers
  (other than the book's examples and published corrections) in an issue,
  a comment or a title.

## Operations

- **Create**: `gh api $R/issues -X POST --input issue.json` with
  `{"title", "body", "labels": [...], "milestone": <number>}`
- **Read**: `gh api $R/issues/<n>` and `gh api $R/issues/<n>/comments`
- **List**: `gh api "$R/issues?state=open&labels=ready-for-agent&per_page=100"`
  (drop entries with a `pull_request` key: PRs share the number space)
- **Comment**: `gh api $R/issues/<n>/comments -X POST -F body=@file.md`
- **Labels**: `gh api $R/issues/<n>/labels -X POST -f 'labels[]=ready-for-agent'`;
  remove with `gh api -X DELETE $R/issues/<n>/labels/<name>`
- **Close**: `gh api $R/issues/<n> -X PATCH -f state=closed -f state_reason=completed`
- **Sub-issue**: `gh api $R/issues/<spec>/sub_issues -X POST -F sub_issue_id=<id>`,
  where `<id>` is the database id (`gh api $R/issues/<n> --jq .id`), not the number
- **Blocked by**: `gh api $R/issues/<n>/dependencies/blocked_by -X POST -F issue_id=<blocker id>`

## Pull requests as a triage surface

**PRs as a request surface: no.**

## When a skill says "publish to the issue tracker"

Create a GitHub issue.

## When a skill says "fetch the relevant ticket"

Read the issue and its comments.

## Wayfinding operations

Used by `/wayfinder`. The **map** is an issue labelled `wayfinder:map`
(Notes / Decisions-so-far / Fog body); **child tickets** are its
sub-issues, labelled `wayfinder:<type>` (`research`/`prototype`/`grilling`/`task`).
Blocking uses native dependencies; a ticket is unblocked when every
blocker is closed. **Frontier**: open, unblocked, unassigned children,
first in map order. **Claim**: assign it, the session's first write.
**Resolve**: comment the answer, close it, then append a gist and link to
the map's Decisions-so-far.
