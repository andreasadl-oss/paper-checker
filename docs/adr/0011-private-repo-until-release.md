# Private repo until first release

The repo stays on a private remote until the first public release.
`data/private/` (paper-level outputs) and `notes/private/` (personal and
thesis-admin notes) are git-ignored, and a pre-commit hook (`.githooks/`)
blocks both. At first release, publish the history as it is if clean,
otherwise squash it. Licence: MIT, confirmed by the user on 2026-12-18
(`LICENSE`).

**Update 2026-12-18.** Manual mode v0.1.0 was the first release. The
history was audited and found clean, so it is published as it is.

**Update 2026-12-19.** The user made the GitHub repo public on
2026-12-19; until then it stayed private, although the update above
already cleared it.
