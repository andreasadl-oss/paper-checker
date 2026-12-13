# Private repo until first release

The repo stays on a private remote until the first public release.
`data/private/` (paper-level outputs) and `notes/private/` (personal and
thesis-admin notes) are git-ignored, and a pre-commit hook (`.githooks/`)
blocks both. At first release, publish the history as it is if clean,
otherwise squash it. Licence: MIT as a placeholder, to confirm before
release.
