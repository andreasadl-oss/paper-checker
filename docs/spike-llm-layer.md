# Spike #40: the LLM layer (pydantic-ai vs LiteLLM + instructor vs AI SDK for Python)

> Written by an AI agent on 2026-12-20 for the user to decide on. Results are
> on one invented document (ADR 0010), so aggregate numbers are given here.

## Which "AI SDK for Python"

It is the PyPI package [`ai`](https://pypi.org/project/ai/) ("AI SDK for
Python", `import ai`), by Vercel (author email at vercel.com; repository
`vercel-labs/ai-python`; Apache-2.0). Its README says "public beta"; version
0.12.0 (2026-12-14), first release 0.2.0 on 2026-05-14. Its predecessor on
PyPI, `vercel-ai-sdk` (same `import ai`, dev releases up to 2026-04-13),
carried the warning "experimental … not guaranteed to be maintained". Other
names on PyPI are not it: `ai-sdk-python` (0.1.1, "inspired by the Vercel AI
SDK", unrelated author) and `vercel-ai` (one 2025 release, an adapter). This
matches ADR 0008's note (`ai`, public beta). GitHub itself could not be read
from this session; the facts above come from PyPI metadata and the installed
package.

## Method

- **Document.** `spikes/llm-layer/fixture.xml`: invented JATS, one results
  table (two index tests × TP/FP/FN/TN, sensitivity and specificity with
  exact 95% CIs), counts printed only in the text, and a text sentence that
  quotes a value with a mid-dot decimal mark (`85·8%`). It goes through the
  real JATS adapter (#42) and is rendered with paragraph ids and
  row/column-labelled cells.
- **Output model** (`common.py`): every value is `printed` (the string as
  printed) plus `source`, either a cell (table id, row, column, counted from
  0 with header rows) or a span (paragraph id, start, end). Same shape as
  #43 will need; not a proposal for #43's schema.
- **Scorer** (`score.py`): schema-valid on the first answer (each library set
  to no retries); provenance: the printed string, after normalising
  whitespace, unicode minus/dashes and the decimal mark, occurs as a whole
  number in the cell or span pointed to (a bad pointer fails); field
  correctness against 26 expected strings written by hand
  (`expected.py`).
- **Runs.** Mistral `mistral-large-2512` (dated id), temperature 0, 20 runs
  per library, each library in its default structured-output mode. Raw
  outputs are in `data/private/spike-40/` (git-ignored). 63 billed calls (3
  debugging + 60); calls that got a 429 or a transient 401 from the proxy
  were not billed and were re-run one at a time.
- **Claude.** `claude-opus-5-5`, 20 runs per library, run on GitHub Actions
  with the repository's key (`.github/workflows/spike-40-claude.yml`; no
  Anthropic key can be used from the cloud session). Aggregate scores in
  `spikes/llm-layer/results-claude.md`.

Run: `MISTRAL_API_KEY=dummy uv run spikes/llm-layer/run_<library>.py mistral`,
then `uv run spikes/llm-layer/score.py`.

## Comparison

| | pydantic-ai | instructor + LiteLLM | AI SDK for Python (`ai`) |
|---|---|---|---|
| Tested | `pydantic-ai-slim[mistral,anthropic]` 2.83.0 | `instructor` 1.18.0 + `litellm` 1.114.2 | `ai[openai,anthropic]` 0.12.0 |
| Schema-valid first try, Mistral | 20/20 | 20/20 | 20/20 |
| Provenance pass, Mistral (values) | 480/560 (86%) | 480/566 (85%) | 460/560 (82%) |
| of which cells / spans | 100% / 33% | 100% / 32% | 100% / 29% |
| Field correctness, Mistral | 520/520 | 520/520 | 520/520 |
| Distinct outputs in 20 runs at temp 0 | 2 | 4 | 2 |
| Extra (spurious) index-test entry | 0 runs | 2 runs | 0 runs |
| Schema-valid on first try, Claude | 20/20 | **0/20** (API rejects the schema, below) | 20/20 |
| Provenance pass, Claude (spans) | 98% (90%) | n/a | 99% (97%) |
| Field correctness, Claude | 520/520 | n/a | 520/520 |
| Model id recorded from the Claude response | yes | n/a | **no** (None) |
| How structured output is sent | Mistral: forced output tool. Claude Opus 5.5: switches itself to native JSON-schema output (forced tool choice is rejected there) | Mistral: forced function call (`Mode.TOOLS`). Claude Opus 5.5: must use `Mode.JSON_SCHEMA` (LiteLLM maps it to native structured output); `Mode.TOOLS` raises client-side | Strict JSON schema (`response_format`) on the OpenAI-compatible path; native `output_format` on Anthropic. No tool-based option |
| Provenance fields | Ordinary nested pydantic fields in all three; none has a provenance concept, so the check stays ours | same | same |
| Retry / validation hooks | Output validators, `ModelRetry`, retry budgets per category (`retries=0` here) | `max_retries` re-asks with the validation error; event hooks (`completion:kwargs`, `completion:response`, `parse:error`) | None for output: `get_output()` validates once; a retry loop would be ours |
| Model id in response | Yes (`model_name`) | Yes (`model`) | Yes (provider metadata) |
| Sampling settings in response | No (record from request) | No | No |
| Sampling on Claude Opus 5.5 (API rejects any `temperature`) | Dropped silently | Raises unless `drop_params=True`, which drops it | Sent as given → API 400 |
| Caching hooks | None for responses | instructor `AutoCache`/`DiskCache`; LiteLLM disk/Redis cache | Provider prompt caching only |
| Licence | MIT | MIT, MIT | Apache-2.0 |
| Dependencies (fresh venv, packages / size) | 27 / 71 MB (full `pydantic-ai`: 94 / 170 MB) | 71 / 292 MB | 19 / 53 MB |
| Maintenance (PyPI, to 2026-12-20) | last 2026-12-19; 187 releases in 12 months; 1.x still patched beside 2.x | instructor last 2026-11-26, 12 releases in 12 months; LiteLLM last 2026-12-19, 294 releases in 12 months | last 2026-12-14; 20 releases since 2026-05; public beta |
| Swap provider by model string only (ADR 0008) | Yes (`mistral:…` → `anthropic:…`) | No for Claude Opus 5.5 (mode and temperature change too) | No: no Mistral provider (`UnsupportedProviderError`); Mistral goes through the OpenAI-compatible provider with a base URL |
| Pushes the LLM towards deciding (ADR 0002) | Agent loops and a "decisions" API (yes/no, choice, score questions), opt-in | Same: agent-style use and an `instructor.decisions` module, opt-in | Same: `Agent` loop and `decide()`, opt-in |
| Network side effects | Banner and a daily PyPI version check unless `PYDANTIC_AI_NO_BANNER` / `PYDANTIC_AI_NO_VERSION_CHECK` | LiteLLM fetches its cost map at import unless `LITELLM_LOCAL_MODEL_COST_MAP=True` | None seen |

What the numbers do and do not show:

- On this easy document Mistral is equally good through all three:
  schema-valid every time and every value right. The libraries do not
  separate on reliability here; they separate on the rows below it.
- **Character offsets are the weak point, in every library.** Cell pointers
  passed 100%; span pointers passed about 30%, but the printed string was
  always in the pointed paragraph. The model counts offsets badly past the
  first words of a paragraph. This is a finding for #43, not for the
  library choice: a span pointer could be a paragraph id plus the printed
  string (plus an occurrence number if it repeats), with offsets found by
  code. That is the user's call on #43.
- Temperature 0 is not deterministic (2 to 4 distinct outputs in 20), so the
  cache on model id + prompt hash + document hash is needed, as planned.

## Claude results

Run on GitHub Actions (2026-12-20), 20 runs per library, same document,
prompt and scorer.

- **instructor + LiteLLM failed every run.** In `Mode.JSON_SCHEMA` the
  Anthropic API rejected the output schema as too complex (HTTP 400,
  "Schemas contains too …", cut off in the log). Another mode or a
  flattened schema might work, but that is exactly the per-provider tuning
  ADR 0008 wants the library to absorb.
- **pydantic-ai and `ai` both scored 20/20 schema-valid and 520/520 fields.**
  Spans were far better than on Mistral (90% and 97% against about 30%); the
  printed string was always in the pointed paragraph. Cell pointers stayed
  near 100%.
- **`ai` reported no model id** on the Claude responses, so the model that
  answered could not be recorded from the response (ADR 0008 needs it).
  pydantic-ai reported `claude-opus-5-5`.
- Opus 5.5 rejects any `temperature`, so on Claude reproducibility rests on
  the cache alone.

## Recommendation

**pydantic-ai** (the slim package with the `mistral` and `anthropic` extras).

- It is the only one where the provider swap was a model-string change on
  both providers, including Opus 5.5's two restrictions, which it handles
  itself (ADR 0008).
- Its validation and retry hooks are the richest, and they can be turned
  off, which a first-try measurement and a no-repair rule both need.
- Its dependency weight is moderate (27 packages), MIT, and it is very
  actively maintained.
- LiteLLM + instructor is four times heavier, needs a different mode for
  Claude, and in that mode failed all 20 Claude runs on our schema. `ai` is the lightest, but it is a 0.x public beta with no Mistral
  provider, no validation retries and no model id in its Claude responses,
  and it passes a sampling setting Opus 5.5 rejects.

**Main risk: it changes what it sends, silently and often.** It picks the
output mode per model (tool on Mistral, native schema on Opus 5.5) and
drops sampling settings the model rejects without saying so, and it ships
several releases a week. A version bump can change the request behind an
unchanged call. Mitigation: pin the exact version, and record the request
as sent (output mode, settings, library version) next to each cached
output, behind `extract/`'s own interface (ADR 0008), so a swap stays
possible.
