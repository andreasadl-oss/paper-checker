"""The one place that talks to the LLM library (ADR 0008: pydantic-ai,
pinned in pyproject.toml). Nothing outside `dtacheck.extract` imports it, so
the library can be swapped behind `extract()`.

pydantic-ai picks the structured-output mode per model and drops sampling
settings a model rejects, silently (spike #40). So every call records the
request as pydantic-ai prepared it for the model: the output mode and the
settings after that preparation, with the library version.

No output is repaired: the agent gets no output retries, and its output is
not used. The raw responses are returned and parsed by `output_payload`,
the same way for a fresh call and for a cache hit. One retry is allowed
for a transport error (HTTP 429 or 5xx) only, and it is recorded; the
providers' own SDK retries are turned off (`max_retries=0`) so that none
happens unrecorded.

"claude-code:<model id>" goes to the user's own Claude Code instead
(`_claude_code`, issue #71); its answer comes back in the same form.
"gemini:<model id>" goes to Google's OpenAI-style endpoint (`_gemini`).

How a model is asked for the record depends on the provider (`_asked_for`;
trial of 2026-12-25): Mistral needs a strict output tool, or its answers do
not fit the schema; Google refuses our schema as a strict one, so there it
goes into the prompt.
"""

from __future__ import annotations

import os

# Before the import: no banner, no daily PyPI version check (spike #40).
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1")

import asyncio  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
from dataclasses import dataclass, field  # noqa: E402
from importlib.metadata import version  # noqa: E402
from typing import Any, Mapping  # noqa: E402

import httpx2  # noqa: E402
from openai import AsyncOpenAI  # noqa: E402
from pydantic_ai import Agent, PromptedOutput, ToolOutput, capture_run_messages  # noqa: E402
from pydantic_ai.exceptions import ModelHTTPError  # noqa: E402
from pydantic_ai.messages import (  # noqa: E402
    ModelMessage,
    ModelResponse,
    ModelMessagesTypeAdapter,
    TextPart,
    ToolCallPart,
)
from pydantic_ai.models import Model, ModelRequestParameters, infer_model  # noqa: E402
from pydantic_ai.models.openai import OpenAIChatModel  # noqa: E402
from pydantic_ai.models.wrapper import WrapperModel  # noqa: E402
from pydantic_ai.providers.openai import OpenAIProvider  # noqa: E402

__all__ = ["LIBRARY", "LIBRARY_VERSION", "Call", "ModelCallError", "call", "model_id", "output_payload", "prompt_sha"]

LIBRARY = "pydantic-ai-slim"
LIBRARY_VERSION = version(LIBRARY)

# Seconds before the one retry of a transport error.
TRANSPORT_RETRY_WAIT = 10.0

GEMINI = "gemini:"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
GEMINI_TIMEOUT = 1800.0  # seconds for one paper; the trial's took up to 10 minutes
# Compact, because an answer is cut off at 65,536 tokens and indentation took
# up to a third of one. The ids are repeated here, next to the schema: in the
# trial the instructions alone did not keep names out of `groups`.
GEMINI_TEMPLATE = """
Always respond with a JSON object that's compatible with this schema:

{schema}

Write it compactly, on one line: no line breaks and no indentation, and leave out empty
lists the schema does not require. If you are asked for items with ids, number them as told above
("c1", "s1", "h1", "b1", "f1"), and every entry of a test's `groups` is exactly equal to the `id` of an entry in `summaries`, such as "s1"; never a group's name.
Each cell of a test's `counts` is a list, also when it holds one occurrence. Copy a value's "%" with
it where one is printed directly after it ("94.0%", not "94.0").
Don't include any text or Markdown fencing before or after.
"""


class ModelCallError(RuntimeError):
    """The model gave no response (an error, also after the one retry of a
    transport error): there is nothing to record or cache."""


def model_id(model: str | Model) -> str:
    """"provider:name", as given, or built from a model object."""
    if isinstance(model, str):
        return model
    return f"{model.system}:{model.model_name}"


def _http_client() -> httpx2.AsyncClient | None:
    """The transport of `_gemini`: None is the library's own. Tests replace it."""
    return None


def _gemini(name: str) -> Model:
    """A Gemini model, through the endpoint that takes the key as a bearer
    token, with the user's own key."""
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise ModelCallError(f"{GEMINI}{name}: no API key; set GEMINI_API_KEY")
    client = AsyncOpenAI(base_url=GEMINI_URL, api_key=key, max_retries=0, timeout=GEMINI_TIMEOUT,
                         http_client=_http_client())
    return OpenAIChatModel(name, provider=OpenAIProvider(openai_client=client))


def _asked_for(model: str | Model, output_type: type) -> Any:
    """The output type as this provider has to be asked for it."""
    if isinstance(model, str) and model.startswith(GEMINI):
        return PromptedOutput(output_type, template=GEMINI_TEMPLATE)
    if isinstance(model, str) and model.startswith("mistral:"):
        return ToolOutput(output_type, strict=True)
    return output_type


def prompt_sha(model: str | Model, sha: str) -> str:
    """The prompt hash for the cache key: `sha`, of the instructions and the
    schema, with what this provider's request has besides them."""
    name = model_id(model)
    besides = GEMINI_TEMPLATE if name.startswith(GEMINI) else "strict tool" if name.startswith("mistral:") else ""
    return hashlib.sha256((sha + besides).encode()).hexdigest() if besides else sha


def _retryable(e: ModelHTTPError) -> bool:
    return e.status_code == 429 or e.status_code >= 500


class _Recording(WrapperModel):
    """Records what is sent (as the model prepares it) and retries one
    transport error."""

    def __init__(self, wrapped: Model):
        super().__init__(wrapped)
        self.sent: list[tuple[dict[str, Any], str]] = []
        self.failed_attempts: list[str] = []

    async def request(self, messages: list[ModelMessage], model_settings: Any,
                      model_request_parameters: ModelRequestParameters) -> ModelResponse:
        settings, params = self.wrapped.prepare_request(model_settings, model_request_parameters)
        self.sent.append((dict(settings or {}), params.output_mode))
        try:
            return await self.wrapped.request(messages, model_settings, model_request_parameters)
        except ModelHTTPError as e:
            if not _retryable(e) or self.failed_attempts:
                raise
            self.failed_attempts.append(f"HTTP {e.status_code}")
            await asyncio.sleep(TRANSPORT_RETRY_WAIT)
            return await self.wrapped.request(messages, model_settings, model_request_parameters)


@dataclass
class Call:
    """What one extraction call produced."""
    responses: list[dict[str, Any]]  # the raw model responses, as JSON
    model_reported: str | None  # the model id the response names
    settings_sent: dict[str, Any]  # after pydantic-ai's preparation for this model
    output_mode: str | None
    failed_attempts: list[str] = field(default_factory=list)  # transport errors retried
    library: str = LIBRARY
    library_version: str = LIBRARY_VERSION


def call(model: str | Model, instructions: str, prompt: str, output_type: type,
         settings: Mapping[str, Any] | None) -> Call:
    """One request for structured output, without output retries."""
    from dtacheck.extract import _claude_code  # it imports Call from here
    if isinstance(model, str) and model.startswith(_claude_code.PREFIX):
        return _claude_code.call(model.removeprefix(_claude_code.PREFIX), instructions, prompt, output_type, settings)
    if not isinstance(model, str):
        chosen = model
    elif model.startswith(GEMINI):
        chosen = _gemini(model.removeprefix(GEMINI))
    else:
        chosen = infer_model(model)
    recording = _Recording(chosen)
    run_settings = {**(settings or {}), "max_retries": 0}
    agent = Agent(recording, output_type=_asked_for(model, output_type), instructions=instructions, retries=0,
                  model_settings=run_settings)  # type: ignore[arg-type]
    with capture_run_messages() as messages:
        try:
            agent.run_sync(prompt)
        except Exception as e:
            # An output that fails the schema ends the run here (no output
            # retries): a failed extraction, recorded from the raw response.
            # A run with no response at all has nothing to record.
            if not any(isinstance(m, ModelResponse) for m in messages):
                status = f"HTTP {e.status_code}: " if isinstance(e, ModelHTTPError) else ""
                raise ModelCallError(f"{model_id(model)}: {status}{type(e).__name__}: {e}") from e
    responses = [m for m in messages if isinstance(m, ModelResponse)]
    settings_sent, mode = recording.sent[-1] if recording.sent else ({}, None)
    return Call(
        responses=ModelMessagesTypeAdapter.dump_python(responses, mode="json"),
        model_reported=responses[-1].model_name if responses else None,
        settings_sent=json.loads(json.dumps(settings_sent, default=str)),
        output_mode=mode,
        failed_attempts=recording.failed_attempts,
    )


_FENCE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.S)


def output_payload(responses: list[dict[str, Any]]) -> Any:
    """The structured output in the last raw response, as JSON data: an
    output tool's arguments, or the text of a native or prompted output.
    Raises ValueError if there is none."""
    if not responses:
        raise ValueError("no model response")
    last = ModelMessagesTypeAdapter.validate_python(responses[-1:])[0]
    for part in last.parts:
        if isinstance(part, ToolCallPart):
            return part.args_as_dict()
    text = "".join(p.content for p in last.parts if isinstance(p, TextPart)).strip()
    if not text:
        raise ValueError("the response has neither an output tool call nor text")
    if m := _FENCE.match(text):
        text = m.group(1)
    return json.loads(text)
