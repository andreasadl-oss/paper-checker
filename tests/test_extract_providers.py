"""What each provider needs in the request (ADR 0008, update 2026-12-25).

"gemini:<model id>" goes to Google's OpenAI-style endpoint, with the output
schema in the prompt: Google refuses our schema as a strict one ("too many
states"). Mistral gets a strict output tool: without it its answers did not
fit the schema. No network: the HTTP transport or the model is faked.
"""

import json

import httpx2 as httpx
import pytest
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from dtacheck.extract import ModelCallError, _llm, cache_key, extract
from test_extract import canned_comparisons, document

OUTPUT = {"comparisons": canned_comparisons("table_and_text.json")}


@pytest.fixture
def google(monkeypatch):
    """Google's server, faked: answers from `replies` (status, text), the
    last one again and again. The requests it got are in `.got`."""
    class Server:
        replies = [(200, json.dumps(OUTPUT))]
        got: list[httpx.Request] = []

        def __call__(self, request: httpx.Request) -> httpx.Response:
            self.got.append(request)
            status, text = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
            if status != 200:
                return httpx.Response(status, json=[{"error": {"code": status, "message": text}}])
            return httpx.Response(200, json={
                "id": "x", "object": "chat.completion", "created": 0, "model": "gemini-4-hydrogen",
                "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": text}}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})

    server = Server()
    server.got = []
    monkeypatch.setenv("GEMINI_API_KEY", "a-key")
    monkeypatch.setattr(_llm, "_http_client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(server)))
    monkeypatch.setattr(_llm, "TRANSPORT_RETRY_WAIT", 0)
    return server


def test_gemini_answers_become_a_verified_record(google, tmp_path):
    result = extract(document("table_and_text.xml"), model="gemini:gemini-4-hydrogen", cache_dir=tmp_path)
    assert not result.failed and result.record.failures == []
    assert result.model_reported == "gemini-4-hydrogen"
    assert result.key.model == "gemini:gemini-4-hydrogen"
    assert result.request.output_mode == "prompted"


def test_the_gemini_request_has_the_schema_in_the_prompt_and_no_tool(google, tmp_path):
    extract(document("table_and_text.xml"), model="gemini:gemini-4-hydrogen", cache_dir=tmp_path)
    [request] = google.got
    assert str(request.url) == "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    assert request.headers["authorization"] == "Bearer a-key"
    body = json.loads(request.content)
    assert body["model"] == "gemini-4-hydrogen"
    assert not body.get("tools")
    assert (body.get("response_format") or {}).get("type") != "json_schema"
    assert any("frequency_tables" in m["content"] and '"properties"' in m["content"] for m in body["messages"])


def test_a_stored_gemini_answer_needs_no_key_and_no_call(google, tmp_path, monkeypatch):
    d = document("table_and_text.xml")
    extract(d, model="gemini:gemini-4-hydrogen", cache_dir=tmp_path)
    monkeypatch.delenv("GEMINI_API_KEY")
    assert extract(d, model="gemini:gemini-4-hydrogen", cache_dir=tmp_path).cached
    assert len(google.got) == 1


def test_gemini_without_a_key_says_which_variable_to_set(google, tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY")
    with pytest.raises(ModelCallError, match="GEMINI_API_KEY"):
        extract(document("table_and_text.xml"), model="gemini:gemini-4-hydrogen", cache_dir=tmp_path)


def test_a_busy_gemini_server_is_asked_once_more_and_that_is_recorded(google, tmp_path):
    google.replies = [(503, "high demand"), (200, json.dumps(OUTPUT))]
    result = extract(document("table_and_text.xml"), model="gemini:gemini-4-hydrogen", cache_dir=tmp_path)
    assert not result.failed and result.request.failed_attempts == ["HTTP 503"]
    assert len(google.got) == 2  # the SDK's own retries are off


def test_a_gemini_server_that_stays_busy_is_an_error_and_nothing_is_stored(google, tmp_path):
    google.replies = [(503, "high demand")]
    with pytest.raises(ModelCallError, match="503"):
        extract(document("table_and_text.xml"), model="gemini:gemini-4-hydrogen", cache_dir=tmp_path)
    assert len(google.got) == 2 and not list(tmp_path.rglob("*.json"))


@pytest.mark.parametrize("model, strict", [("mistral:mistral-large-4", True), ("anthropic:claude-opus-5-6", None)])
def test_only_mistral_gets_a_strict_output_tool(model, strict, tmp_path, monkeypatch):
    seen = []

    def answer(messages, info):
        seen.append(info.output_tools[0].strict)
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, OUTPUT)])

    monkeypatch.setattr(_llm, "infer_model", lambda name: FunctionModel(answer))
    assert not extract(document("table_and_text.xml"), model=model, cache_dir=tmp_path).failed
    assert seen == [strict]


def test_the_prompt_says_groups_are_ids_and_not_names():
    from dtacheck.extract.prompt import INSTRUCTIONS
    text = " ".join(INSTRUCTIONS.split())
    assert "never the names of the groups" in text


def test_gemini_is_told_to_write_compactly_and_to_link_groups_by_id(google, tmp_path):
    # Its answers are cut off at 65,536 tokens, and indentation took up to a
    # third of one; it also wrote groups' names where ids belong.
    extract(document("table_and_text.xml"), model="gemini:gemini-4-hydrogen", cache_dir=tmp_path)
    body = json.loads(google.got[0].content)
    told = " ".join(" ".join(m["content"] for m in body["messages"]).split())
    assert "no line breaks and no indentation" in told
    assert "exactly equal to the `id` of an entry in `summaries`" in told
    assert "Each cell of a test's `counts` is a list" in told and '"94.0%", not "94.0"' in told


def test_what_a_provider_is_told_besides_is_part_of_the_cache_key(monkeypatch):
    d = document("table_and_text.xml")
    before = {m: cache_key(d, m).prompt_sha for m in ("gemini:g", "mistral:m", "anthropic:a", "claude-code:a")}
    assert before["anthropic:a"] == before["claude-code:a"]
    assert len(set(before.values())) == 3
    monkeypatch.setattr(_llm, "GEMINI_TEMPLATE", _llm.GEMINI_TEMPLATE + " More.")
    assert cache_key(d, "gemini:g").prompt_sha != before["gemini:g"]
    assert cache_key(d, "anthropic:a").prompt_sha == before["anthropic:a"]
