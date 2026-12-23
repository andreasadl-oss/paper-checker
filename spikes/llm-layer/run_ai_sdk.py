# /// script
# requires-python = ">=3.12"
# dependencies = ["ai[openai,anthropic]==0.12.0"]
# ///
"""Spike #40, Vercel's AI SDK for Python (PyPI `ai`). Usage: uv run run_ai_sdk.py {mistral|claude} [-n 20]

`ai` has no Mistral provider: `ai.get_model("mistral:...")` raises
UnsupportedProviderError (models.dev lists Mistral under @ai-sdk/mistral,
which the Python port does not implement). Mistral is reached through the
OpenAI-compatible provider pointed at api.mistral.ai, so the swap is not a
model-string change. output_type is sent as a strict JSON schema
(response_format) on the OpenAI path and as Claude's native structured output
on the Anthropic path. `ai` has no validation retry: the first answer counts.
"""

import asyncio
import os
import sys
from importlib.metadata import version

import ai
from ai.models.core.params import InferenceRequestParams, TemperatureSamplerParams

from common import CLAUDE_MODEL, INSTRUCTIONS, MISTRAL_MODEL, Extraction, parse_args, run_loop, user_prompt

provider, runs = parse_args(sys.argv[1:])
if provider == "mistral":
    p = ai.get_provider("openai", base_url="https://api.mistral.ai/v1", api_key=os.environ["MISTRAL_API_KEY"])
    model = ai.Model(id=MISTRAL_MODEL, provider=p)
    params = InferenceRequestParams(sampling={TemperatureSamplerParams: TemperatureSamplerParams(temperature=0.0)})
    settings = {"temperature": 0.0}
else:
    model = ai.get_model(f"anthropic:{CLAUDE_MODEL}")
    params, settings = None, {}  # Claude Opus 5.5 rejects temperature (400); `ai` would send it as given
prompt = user_prompt()


async def once() -> dict:
    msg = await ai.generate(model, [ai.system_message(INSTRUCTIONS), ai.user_message(prompt)],
                            output_type=Extraction, params=params)
    raw = msg.model_dump(mode="json")
    meta = msg.provider_metadata or {}
    try:
        out = msg.get_output(Extraction)
        ok, parsed, error = True, out.model_dump(), None
    except Exception as e:
        ok, parsed, error = False, None, f"{type(e).__name__}: {e}"
    return {"ok": ok, "parsed": parsed, "error": error, "settings_sent": settings,
            "model_reported": _find_model(meta), "raw": raw}


def _find_model(meta) -> str | None:
    if isinstance(meta, dict):
        for k, v in meta.items():
            if k in ("model", "response_model") and isinstance(v, str):
                return v
            if (found := _find_model(v)) is not None:
                return found
    return None


run_loop("ai-sdk-python", version("ai"), provider, f"{provider}:{MISTRAL_MODEL if provider == 'mistral' else CLAUDE_MODEL}",
         runs, lambda: asyncio.run(once()))
