# /// script
# requires-python = ">=3.12"
# dependencies = ["instructor==1.18.0", "litellm==1.114.2"]
# ///
"""Spike #40, instructor over LiteLLM. Usage: uv run run_instructor_litellm.py {mistral|claude} [-n 20]

Mistral uses instructor's default mode (Mode.TOOLS: a forced function call).
Claude Opus 5.5 rejects a forced tool_choice, and LiteLLM refuses to send one
(UnsupportedParamsError) unless drop_params downgrades it to "auto", so the
Claude path uses Mode.JSON_SCHEMA (response_format, which LiteLLM maps to
Claude's native structured output). So the swap is model string + mode.
max_retries=0: the first answer counts.
"""

import os
import sys
from importlib.metadata import version

os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")  # no fetch of the cost map at import

import instructor
import litellm

from common import CLAUDE_MODEL, INSTRUCTIONS, MISTRAL_MODEL, Extraction, parse_args, run_loop, user_prompt

provider, runs = parse_args(sys.argv[1:])
model = {"mistral": f"mistral/{MISTRAL_MODEL}", "claude": f"anthropic/{CLAUDE_MODEL}"}[provider]
mode = instructor.Mode.TOOLS if provider == "mistral" else instructor.Mode.JSON_SCHEMA
# Claude Opus 5.5 rejects temperature (400), so it is not sent there.
settings = {"temperature": 0.0} if provider == "mistral" else {}
client = instructor.from_litellm(litellm.completion, mode=mode)
prompt = user_prompt()

raw: list = []
client.on("completion:response", lambda resp: raw.append(resp.model_dump() if hasattr(resp, "model_dump") else str(resp)))


def call() -> dict:
    raw.clear()
    try:
        obj = client.chat.completions.create(
            model=model, response_model=Extraction, max_retries=0, max_tokens=8000,
            messages=[{"role": "system", "content": INSTRUCTIONS}, {"role": "user", "content": prompt}],
            **settings)
        ok, parsed, error = True, obj.model_dump(), None
    except Exception as e:
        ok, parsed, error = False, None, f"{type(e).__name__}: {e}"
    last = raw[-1] if raw else None
    return {"ok": ok, "parsed": parsed, "error": error, "mode": mode.value, "settings_sent": settings,
            "model_reported": last.get("model") if isinstance(last, dict) else None, "raw": raw[:]}


run_loop("instructor-litellm", f"instructor {version('instructor')}, litellm {version('litellm')}", provider, model, runs, call)
