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

**Update 2026-12-20 (user decision, spike #40).** The library is
**pydantic-ai** (`pydantic-ai-slim` with the provider extras), pinned to an
exact version. In the spike (`docs/spike-llm-layer.md`) it was the only one
of the three that worked on both Mistral and Claude with only the model
string changed, and that reported the answering model's id. LiteLLM +
instructor failed every Claude run on our schema; `ai` has no Mistral
provider and reported no model id. Because pydantic-ai picks the output
mode per model and silently drops sampling settings a model rejects, the
request as actually sent (output mode, settings, library version) is
recorded next to every cached output. Claude Opus 5.5 accepts no
`temperature`, so reproducibility there rests on the cache.

**Update 2026-12-23 (user decision, #71).** A user brings either an API key
or their own Claude subscription; nobody runs on somebody else's account.
`claude-code:<model id>` starts the user's own unmodified `claude` command.
dtacheck has no login of its own and never reads, stores or passes on Claude
credentials. Anthropic's terms do not let a third-party tool offer claude.ai
login or route requests through users' plan credentials; that starting the
user's own `claude` is allowed is our reading, not something they state.

- Its output is always outside what the thesis validated. The pilot and the
  thesis run stay on the API, unless the API turns out infeasible (affordable
  models extract too poorly, or the run costs too much). That is decided
  before the pilot starts (#52).
- The instructions are the same text as on the API, but the request is not
  identical: Claude Code adds the date, the working directory, the account's
  email and a note on git commits (seen with 2.1.358).
- Only the model's first answer counts, as on the API. Claude Code would ask
  again after an answer that fails the schema; `--max-turns 1` prevents it.
- Effort is pinned to "high", the API's default. Claude Code's own default is
  "medium", and it is inherited from the session that starts it.

**Update 2026-12-25 (user decision, after the model trial).** The second
company's model, which cross-checks Claude's extraction, is **Gemini 4
Hydrogen**; Mistral Large 4 is the fallback. In the trial Hydrogen agreed with
Claude Opus 5.6 on far more numbers than Mistral did. That is agreement, not
accuracy, and a model from another company is less likely to share Claude's
mistakes.

- `gemini:<model id>` uses Google's OpenAI-style endpoint and the user's own
  `GEMINI_API_KEY`. Google refuses our schema as a strict one ("too many
  states"), so the schema goes into the prompt; our own validation is the same.
- `mistral:<model id>` now asks for a strict output tool: without one no
  trial paper's answer fitted the schema.
- The prompt says that a test's `groups` are ids, never the groups' names,
  which Hydrogen wrote in some papers.

## Considered Options

- **Vercel AI SDK (TypeScript)**: rejected; a second language adds a
  process boundary at the extraction step, exactly where provenance must
  stay easy to audit. Its Python version (`ai`, public beta as of 2026-12)
  stays a candidate.
- **LiteLLM + `instructor`**, **`ai` (Vercel AI SDK for Python)**: compared
  in spike #40 and not chosen (see the update above).
