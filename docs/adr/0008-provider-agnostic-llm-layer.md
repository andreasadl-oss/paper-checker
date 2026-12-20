# Provider-agnostic LLM layer in Python

Extraction calls models through a provider-agnostic Python library
(`pydantic-ai` by default, compared against LiteLLM + `instructor` and
Vercel's AI SDK for Python when `extract/` is built). The winner stays
hidden behind the extraction module's own interface, so it can be swapped.
Public users supply their own API key. Only the pinned model (ADR-0004) is
validated, and the output says so when another model is used.

**Update 2026-12-18 (user decision).** The **paper record** is the
interface, not the LLM layer: anything that writes a valid one (this
layer, a user's own Claude Code through a skill, a person) can feed the
checks, because every value's provenance is verified mechanically. The
pilot and the thesis run use this layer through the API, with the model
and settings pinned; a subscription (e.g. Claude Code) is for
development only, since it wraps the model in a system prompt and tools
that change between versions. Output from any other extractor says it
is outside what the thesis validated.

## Considered Options

- **Vercel AI SDK (TypeScript)**: rejected; a second language adds a
  process boundary at the extraction step, exactly where provenance must
  stay easy to audit. Its Python version (`ai`, public beta as of 2026-12)
  stays a candidate.
