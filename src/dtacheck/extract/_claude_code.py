"""Calls through the user's own Claude Code (issue #71; ADR 0008):
"claude-code:<model id>".

dtacheck starts the installed, unmodified `claude` command, which uses the
login the user gave it. Nothing here reads or passes on a credential; API
keys are taken out of the child process's environment, because `claude -p`
would bill them instead of using the subscription.

Our instructions replace Claude Code's own system prompt, but it still adds
a few lines (the date, the working directory, the account's email), so a
request is close to the API's, not the same.

Only the model's first answer is used. `--max-turns 1` keeps Claude Code
from asking again when an answer fails the schema; the answer is read from
the event stream, so a second one would not be taken either.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from typing import Any, Mapping

from pydantic import BaseModel
from pydantic_ai.messages import ModelMessagesTypeAdapter, ModelResponse, TextPart, ToolCallPart
from pydantic_ai.usage import RequestUsage

from dtacheck.extract._llm import Call, ModelCallError

__all__ = ["PREFIX", "call"]

PREFIX = "claude-code:"
TIMEOUT = 1800.0  # seconds for one paper

# Effort is pinned at the API's default: Claude Code's own is lower, and is
# inherited from the environment it is started in.
FLAGS = ("--max-turns", "1", "--effort", "high", "--tools", "", "--setting-sources", "", "--strict-mcp-config",
         "--disable-slash-commands", "--no-session-persistence", "--output-format", "stream-json", "--verbose")
_NOT_PASSED_ON = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_EFFORT", "CLAUDE_CODE_EFFORT_LEVEL")


def _schema(x: Any) -> Any:
    """The schema without pydantic's `discriminator` keyword, which Claude
    Code refuses. Our own validation keeps the full model."""
    if isinstance(x, dict):
        return {k: _schema(v) for k, v in x.items()
                if not (k == "discriminator" and isinstance(v, dict) and "propertyName" in v)}
    return [_schema(v) for v in x] if isinstance(x, list) else x


def _run(model: str, instructions: str, prompt: str, output_type: type[BaseModel]) -> list[dict[str, Any]]:
    """The events `claude` prints for one request."""
    exe = shutil.which("claude")
    if exe is None:
        raise ModelCallError(f"{PREFIX}{model}: Claude Code is not installed (no `claude` command found). "
                             "Install it and log in, or use an API key.")
    env = {k: v for k, v in os.environ.items() if k not in _NOT_PASSED_ON} | {"CLAUDE_CODE_MAX_RETRIES": "1"}
    command = [exe, "-p", "--model", model, "--system-prompt", instructions, *FLAGS,
               "--json-schema", json.dumps(_schema(output_type.model_json_schema()))]
    with tempfile.TemporaryDirectory() as empty:
        try:
            done = subprocess.run(command, input=prompt, capture_output=True, encoding="utf-8", cwd=empty, env=env,
                                  timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            raise ModelCallError(f"{PREFIX}{model}: no answer within {TIMEOUT:g} seconds") from None
    events = []
    for line in done.stdout.splitlines():
        try:
            events.append(json.loads(line))
        except ValueError:  # not an event
            continue
    if not any(e.get("type") == "result" for e in events):
        raise ModelCallError(f"{PREFIX}{model}: Claude Code ended with no result (exit code {done.returncode}): "
                             f"{done.stderr.strip()[-500:]}")
    return events


def _first_answer(events: list[dict[str, Any]]) -> tuple[list[ToolCallPart | TextPart], str | None]:
    """The first message the model wrote (it comes in one event per part),
    and the model that wrote it. Messages Claude Code writes itself name the
    model "<synthetic>"."""
    parts: list[ToolCallPart | TextPart] = []
    first = None
    for e in events:
        m = e.get("message") or {}
        if e.get("type") != "assistant" or m.get("model") == "<synthetic>":
            continue
        first = first or m
        if m["id"] != first["id"]:
            break
        for block in m["content"]:
            if block["type"] == "tool_use":
                # `wire_tool_inputs` has the input as the model wrote it.
                written = (e.get("wire_tool_inputs") or {}).get(block["id"], block["input"])
                parts.append(ToolCallPart(block["name"], written, tool_call_id=block["id"]))
            elif block["type"] == "text":
                parts.append(TextPart(block["text"]))
    return parts, first["model"] if first else None


def _error(model: str, result: dict[str, Any]) -> ModelCallError:
    said = str(result.get("result") or "; ".join(result.get("errors") or []) or result.get("subtype"))
    hint = ""
    if re.search(r"log ?in|authenticat", said, re.I):
        hint = "Claude Code is not logged in: start `claude` once and log in. "
    elif result.get("api_error_status") == 429 or re.search(r"\blimit\b", said, re.I):
        hint = "the subscription's usage limit is reached; run again after it resets. "
    return ModelCallError(f"{PREFIX}{model}: {hint}Claude Code said: {said}")


def call(model: str, instructions: str, prompt: str, output_type: type[BaseModel],
         settings: Mapping[str, Any] | None) -> Call:
    """One request for structured output. `model` is without the prefix."""
    if settings:
        raise ValueError(f"{PREFIX}{model}: Claude Code takes no sampling settings (given: {', '.join(settings)})")
    events = _run(model, instructions, prompt, output_type)
    result = next(e for e in events if e.get("type") == "result")
    parts, answered = _first_answer(events)
    complete = not result.get("is_error") or result.get("subtype") == "error_max_turns"
    if answered is None or not (complete or any(isinstance(p, ToolCallPart) for p in parts)):
        raise _error(model, result)
    u = result.get("usage") or {}
    written, read = u.get("cache_creation_input_tokens", 0), u.get("cache_read_input_tokens", 0)
    usage = RequestUsage(input_tokens=u.get("input_tokens", 0) + written + read, cache_write_tokens=written,
                         cache_read_tokens=read, output_tokens=u.get("output_tokens", 0))
    return Call(
        responses=ModelMessagesTypeAdapter.dump_python([ModelResponse(parts, usage=usage, model_name=answered)], mode="json"),
        model_reported=answered,
        settings_sent={"flags": list(FLAGS), "turns": result.get("num_turns")},
        output_mode="tool",
        failed_attempts=[f"HTTP {e.get('error_status')}" for e in events if e.get("subtype") == "api_retry"],
        library="claude-code",
        library_version=next((e["claude_code_version"] for e in events if "claude_code_version" in e), "unknown"),
    )
