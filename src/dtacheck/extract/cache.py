"""The extraction cache (issue #45; ADR 0004: every output cached).

An entry is keyed on (model id, prompt hash, document hash, sampling
settings as passed) and holds the raw model output as it came back, with
the request as sent. A re-run with the same key makes no call; parsing and
the provenance check run again on the stored output. A re-run with other
settings makes a call (issue #65). Layout, one JSON file per entry:

    <cache_dir>/<model id, made path-safe>/<prompt hash>/<settings hash>/<document hash>.json

The settings are held as canonical JSON (keys sorted, no spaces), so the
same settings in another order are the same key; the settings hash is the
SHA-256 of that JSON. Entries written before the settings joined the key
(directly under the prompt hash) are no longer found and are not migrated:
none was ever cached in the repository, and a stale one only costs a call.

The default directory is under `data/private/` (git-ignored, ADR 0011):
the entries hold paper-level output.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Mapping

from pydantic import BaseModel, ConfigDict

__all__ = ["DEFAULT_CACHE_DIR", "CacheKey", "canonical_settings", "load", "path", "store"]

DEFAULT_CACHE_DIR = Path("data/private/cache/extract")


class CacheKey(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    model: str  # the model id as requested, e.g. "mistral:mistral-large-2512"
    prompt_sha: str  # instructions + output schema + what the provider is told besides (_llm.prompt_sha)
    document_sha: str  # the rendered document
    settings: str = "{}"  # the sampling settings as passed, canonical JSON (canonical_settings)


def canonical_settings(settings: Mapping[str, Any] | None) -> str:
    """The settings as passed, as canonical JSON: keys sorted, no spaces.
    None and {} are the same (no settings)."""
    return json.dumps(dict(settings or {}), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def path(cache_dir: Path, key: CacheKey) -> Path:
    safe_model = re.sub(r"[^A-Za-z0-9._-]", "_", key.model)
    settings_sha = hashlib.sha256(key.settings.encode()).hexdigest()
    return Path(cache_dir) / safe_model / key.prompt_sha / settings_sha / f"{key.document_sha}.json"


def load(cache_dir: Path, key: CacheKey) -> dict[str, Any] | None:
    """The stored entry for this key, or None."""
    p = path(cache_dir, key)
    if not p.exists():
        return None
    entry = json.loads(p.read_text(encoding="utf-8"))
    if CacheKey.model_validate(entry["key"]) != key:  # two model ids made the same path
        return None
    return entry


def store(cache_dir: Path, key: CacheKey, entry: dict[str, Any]) -> None:
    p = path(cache_dir, key)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"key": key.model_dump(), **entry}, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)
