# Provider-agnostic LLM layer in Python

Extraction calls models through a provider-agnostic Python library
(`pydantic-ai` by default, compared against LiteLLM + `instructor` and
Vercel's AI SDK for Python when `extract/` is built). The winner stays
hidden behind the extraction module's own interface, so it can be swapped.
Public users supply their own API key. Only the pinned model (ADR-0004) is
validated, and the output says so when another model is used.

## Considered Options

- **Vercel AI SDK (TypeScript)**: rejected; a second language adds a
  process boundary at the extraction step, exactly where provenance must
  stay easy to audit. Its Python version (`ai`, public beta as of 2026-12)
  stays a candidate.
