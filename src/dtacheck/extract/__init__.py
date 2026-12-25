"""Extraction: a normalised document to a verified paper record (issue #45;
ADR 0002, ADR 0008).

`extract(document, model=..., settings=..., cache_dir=...)` asks the model
to fill the paper record (#43) with every place each value is printed,
then runs the provenance check on it: occurrences not printed where they
point are dropped and counted as extraction failures, per paper. The LLM
only copies values with their pointers; it decides no tier and no check
(ADR 0002).

The LLM library (pydantic-ai, ADR 0008) stays behind this interface: no
module outside `dtacheck.extract` imports it. Callers name the model by a
string, "provider:model id" (e.g. "anthropic:claude-opus-5-5",
"gemini:gemini-4-hydrogen" or "mistral:mistral-large-4"), or "claude-code:model id" for the user's own
Claude subscription through their installed Claude Code (issue #71).

Every result names the model and the request as sent, and says whether
the model is the one the thesis validated. No model is validated yet:
the pilot chooses it (ADR 0004) and then sets `VALIDATED_MODEL`.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any, Mapping

from pydantic import BaseModel, ConfigDict

from dtacheck.adapters.jats import Document
from dtacheck.extract import _llm, cache, prompt
from dtacheck.extract.cache import DEFAULT_CACHE_DIR, CacheKey
from dtacheck.extract.prompt import ExtractionOutput, document_sha, prompt_sha, render, user_prompt
from dtacheck.schema.provenance import VerifiedRecord, verify
from dtacheck.schema.record import PaperRecord

if TYPE_CHECKING:
    from pydantic_ai.models import Model

__all__ = [
    "DEFAULT_CACHE_DIR", "VALIDATED_MODEL", "CacheKey", "Extraction", "Request", "ModelCallError",
    "cache_key", "extract", "render",
]

# The model id the thesis validated, set once the pilot has chosen it
# (ADR 0004). Empty until then: every output is outside what was validated.
VALIDATED_MODEL: str | None = None

ModelCallError = _llm.ModelCallError


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Request(_Model):
    """The request as sent. pydantic-ai picks the output mode per model and
    drops settings a model rejects, so both are recorded as it prepared
    them, beside the settings asked for. For "claude-code:" models the
    library is Claude Code, and `settings_sent` its flags and turn count."""
    model: str
    settings: dict[str, Any]  # as passed to extract()
    settings_sent: dict[str, Any]  # after the library's preparation for this model
    output_mode: str | None  # "tool", "native", "prompted", ...
    library: str
    library_version: str
    failed_attempts: list[str] = []  # transport errors (429/5xx) before the one retry


class Extraction(_Model):
    """The outcome of extracting one paper.

    `record` is the paper record after the provenance check. It is None
    when the model's output did not fit the schema on the first try: a
    failed extraction, recorded (`schema_error`) and not retried."""
    document: str  # Document.id
    key: CacheKey
    request: Request
    model_reported: str | None  # the model id the provider's response names
    validated_model: str | None  # VALIDATED_MODEL when this ran
    validated: bool  # False: outside what the thesis validated (ADR 0008)
    cached: bool  # True: the stored output was used, no call was made
    record: VerifiedRecord | None
    output: PaperRecord | None = None  # as the model gave it, before the provenance check
    schema_error: str | None = None

    @property
    def failed(self) -> bool:
        """Whether the output failed the schema (no record at all)."""
        return self.record is None

    @property
    def failure_counts(self) -> dict[str, int] | None:
        """Extraction failures in this paper, per reason; None if the
        output failed the schema."""
        return None if self.record is None else self.record.failure_counts()


def cache_key(document: Document, model: str | Model, settings: Mapping[str, Any] | None = None) -> CacheKey:
    """What a cached output is found by: model id, prompt hash (instructions
    + output schema), document hash (the rendered document), and the
    sampling settings as passed (canonical JSON; None is {})."""
    return CacheKey(model=_llm.model_id(model), prompt_sha=_llm.prompt_sha(model, prompt_sha()),
                    document_sha=document_sha(document),
                    settings=cache.canonical_settings(settings))


def _parse(responses: list[dict[str, Any]], document: Document) -> tuple[PaperRecord | None, str | None]:
    try:
        output = ExtractionOutput.model_validate(_llm.output_payload(responses))
        record = PaperRecord(document=document.id, comparisons=output.comparisons, summaries=output.summaries,
                             tests=output.tests, regressions=output.regressions, frequency_tables=output.frequency_tables)
    except ValueError as e:  # includes pydantic's ValidationError and JSON errors
        return None, f"{type(e).__name__}: {e}"
    return record, None


def extract(document: Document, *, model: str | Model, settings: Mapping[str, Any] | None = None,
            cache_dir: Path | str = DEFAULT_CACHE_DIR) -> Extraction:
    """Extract one paper's record from its normalised document.

    `model` is "provider:model id" (a pydantic-ai model object also works,
    for tests). `settings` are the sampling settings (e.g. `{"temperature":
    0.0}`), recorded with the output. A stored output for the same model,
    prompt, document and settings is used instead of a call. Raises ModelCallError
    if the model cannot be reached."""
    key = cache_key(document, model, settings)
    entry = cache.load(Path(cache_dir), key)
    cached = entry is not None
    if entry is None:
        c = _llm.call(model, prompt.INSTRUCTIONS, user_prompt(document), ExtractionOutput, settings)
        request = Request(model=key.model, settings=dict(settings or {}), settings_sent=c.settings_sent,
                          output_mode=c.output_mode, library=c.library, library_version=c.library_version,
                          failed_attempts=c.failed_attempts)
        entry = {"request": request.model_dump(), "model_reported": c.model_reported, "responses": c.responses}
        cache.store(Path(cache_dir), key, entry)
    output, error = _parse(entry["responses"], document)
    return Extraction(
        document=document.id, key=key, request=Request.model_validate(entry["request"]),
        model_reported=entry["model_reported"], validated_model=VALIDATED_MODEL,
        validated=VALIDATED_MODEL is not None and key.model == VALIDATED_MODEL,
        cached=cached, record=None if output is None else verify(output, document), output=output, schema_error=error,
    )
