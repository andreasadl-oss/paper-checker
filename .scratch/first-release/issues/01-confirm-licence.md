# Confirm the licence before the first public release

**Status:** done

MIT is a placeholder (ADR-0011). Confirm it, or pick another,
before the repo goes public.

## Comments

**2026-12-18, decision (user).** MIT confirmed. `LICENSE` added at the
repo root; `pyproject.toml` already said MIT. The book PDF in `docs/book/`
keeps its own licence (CC BY 4.0), as its README says.

Pre-release audit, same day: the full history (every commit on every
branch) holds no private paths (`data/private/`, `notes/private/`), keys,
email addresses or local paths of ours; the one local path found is a
quote inside the book PDF. So the history is published as it is, no squash
(ADR-0011). Fixtures: every named paper in tests and docs is one of the
book's worked examples (ADR-0010); the rest are invented, plus R's `Job`
table (ticket 18). The 26 merged `claude/*` branches were deleted from
origin; two unmerged ones were kept (`gracious-brown-ro2fd4`: statcheck
comparison ticket; `lucid-galileo-yn5opu`: ticket 24 split).
