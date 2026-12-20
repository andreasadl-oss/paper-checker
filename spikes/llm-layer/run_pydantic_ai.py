# /// script
# requires-python = ">=3.12"
# dependencies = ["pydantic-ai-slim[mistral,anthropic]==2.83.0"]
# ///
"""Spike #40, pydantic-ai. Usage: uv run run_pydantic_ai.py {mistral|claude} [-n 20]

Default output mode (an output tool) on both providers; the provider is
swapped by the model string only. No retries (retries=0), so a
schema failure on the first answer counts as a failure.
"""

import sys
from importlib.metadata import version

from pydantic_ai import Agent, capture_run_messages
from pydantic_ai.messages import ModelMessagesTypeAdapter, ModelResponse

from common import CLAUDE_MODEL, INSTRUCTIONS, MISTRAL_MODEL, Extraction, parse_args, run_loop, user_prompt

provider, runs = parse_args(sys.argv[1:])
model = {"mistral": f"mistral:{MISTRAL_MODEL}", "claude": f"anthropic:{CLAUDE_MODEL}"}[provider]
# temperature 0 is sent to Mistral. Claude Opus 5.5 rejects sampling settings with a 400
# (thinking is always on); pydantic-ai drops them silently, so none is sent there.
settings = {"temperature": 0.0} if provider == "mistral" else {}
agent = Agent(model, output_type=Extraction, instructions=INSTRUCTIONS, retries=0, model_settings=settings)
prompt = user_prompt()


def call() -> dict:
    with capture_run_messages() as messages:
        try:
            result = agent.run_sync(prompt)
            ok, parsed, error = True, result.output.model_dump(), None
        except Exception as e:
            ok, parsed, error = False, None, f"{type(e).__name__}: {e}"
    responses = [m for m in messages if isinstance(m, ModelResponse)]
    return {"ok": ok, "parsed": parsed, "error": error, "settings_sent": settings,
            "model_reported": responses[-1].model_name if responses else None,
            "raw": ModelMessagesTypeAdapter.dump_python(messages, mode="json")}


run_loop("pydantic-ai", version("pydantic-ai-slim"), provider, model, runs, call)
