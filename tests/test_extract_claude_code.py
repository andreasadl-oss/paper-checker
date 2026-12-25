"""Extraction through the user's own Claude Code (issue #71).

`claude` is a fake executable on PATH that prints canned stream-json events
and records what it was given, so the suite needs no login and spends
nothing. The events copy the shape Claude Code 2.1.358 printed for invented
prompts. One live test, skipped by default, at the end.
"""

import json
import os
import sys
from pathlib import Path

import pytest

from dtacheck.adapters.jats import parse_jats
from dtacheck.extract import ModelCallError, _claude_code, cache_key, extract
from dtacheck.extract import inventory as llm_inventory
from dtacheck.extract.__main__ import main
from dtacheck.extract.prompt import INSTRUCTIONS, user_prompt

FIXTURES = Path(__file__).parent / "fixtures"
MODEL = "claude-code:claude-haiku-5-5"
DOC = parse_jats((FIXTURES / "jats" / "table_and_text.xml").read_bytes(), source="table_and_text.xml")
RECORD = {"comparisons": json.loads((FIXTURES / "records" / "table_and_text.json").read_text())["comparisons"]}

INIT = {"type": "system", "subtype": "init", "claude_code_version": "2.1.358", "model": "claude-haiku-5-5"}


def answer(output, *, message="msg_1", model="claude-haiku-5-5", **event):
    """An assistant message calling the structured-output tool."""
    block = {"type": "tool_use", "id": f"tool_{message}", "name": "StructuredOutput", "input": output}
    return {"type": "assistant", "message": {"id": message, "model": model, "content": [block]}, **event}


def text(words, *, message="msg_1", model="claude-haiku-5-5"):
    return {"type": "assistant", "message": {"id": message, "model": model, "content": [{"type": "text", "text": words}]}}


def result(subtype="success", **fields):
    return {"type": "result", "subtype": subtype, "is_error": subtype != "success", "num_turns": 2,
            "usage": {"input_tokens": 2, "cache_creation_input_tokens": 700, "cache_read_input_tokens": 50,
                      "output_tokens": 90}, **fields}


def error(words, status=None):
    """How Claude Code reports a call that never reached the model."""
    return [INIT, text(words, message="local", model="<synthetic>"),
            {**result(is_error=True, result=words, api_error_status=status), "terminal_reason": "api_error"}]


@pytest.fixture
def claude(tmp_path, monkeypatch):
    """Install a fake `claude`; `claude(events)` sets what it prints."""
    folder = tmp_path / "bin"
    folder.mkdir()
    exe = folder / "claude"
    exe.write_text(f"#!{sys.executable}\n" + """
import json, os, pathlib, sys, time
here = pathlib.Path(__file__).parent
with (here / "calls.jsonl").open("a") as f:
    f.write(json.dumps({"argv": sys.argv[1:], "env": dict(os.environ), "stdin": sys.stdin.read(),
                        "files": os.listdir(".")}) + "\\n")
time.sleep(float((here / "sleep").read_text()) if (here / "sleep").exists() else 0)
print((here / "events").read_text())
""")
    exe.chmod(0o755)
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ['PATH']}")

    def set_events(events):
        (folder / "events").write_text("\n".join(json.dumps(e) for e in events))
    set_events.calls = lambda: [json.loads(line) for line in (folder / "calls.jsonl").read_text().splitlines()]
    set_events.folder = folder
    return set_events


def flag(call, name):
    return call["argv"][call["argv"].index(name) + 1]


def test_a_record_comes_back_verified_and_the_request_is_recorded(claude, tmp_path):
    claude([INIT, answer(RECORD), result()])
    r = extract(DOC, model=MODEL, cache_dir=tmp_path / "cache")

    assert not r.failed and r.failure_counts["absent"] == 0
    assert [v.found for v in r.record.values()["c1"]["tp"]] == ["34"]
    assert r.request.model == MODEL and r.model_reported == "claude-haiku-5-5"
    assert (r.request.library, r.request.library_version) == ("claude-code", "2.1.358")
    assert r.request.settings_sent["turns"] == 2
    assert "--max-turns" in r.request.settings_sent["flags"] and "--effort" in r.request.settings_sent["flags"]
    assert r.validated is False
    assert extract(DOC, model=MODEL, cache_dir=tmp_path / "cache").cached
    assert len(claude.calls()) == 1


def test_our_prompt_replaces_claude_codes_and_the_document_goes_in_on_stdin(claude, tmp_path):
    claude([INIT, answer(RECORD), result()])
    extract(DOC, model=MODEL, cache_dir=tmp_path / "cache")
    [call] = claude.calls()
    assert flag(call, "--system-prompt") == INSTRUCTIONS  # the same text as on the API route
    assert call["stdin"] == user_prompt(DOC)
    assert flag(call, "--model") == "claude-haiku-5-5"
    assert flag(call, "--tools") == "" and flag(call, "--setting-sources") == ""
    assert call["files"] == []  # run from an empty directory
    # Claude Code refuses pydantic's `discriminator` keyword.
    assert "propertyName" not in flag(call, "--json-schema") and "comparisons" in flag(call, "--json-schema")


def test_api_keys_and_an_inherited_effort_do_not_reach_claude(claude, tmp_path, monkeypatch):
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_EFFORT", "CLAUDE_CODE_EFFORT_LEVEL"):
        monkeypatch.setenv(name, "x")
    claude([INIT, answer(RECORD), result()])
    extract(DOC, model=MODEL, cache_dir=tmp_path / "cache")
    [call] = claude.calls()
    assert not {"ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_EFFORT", "CLAUDE_CODE_EFFORT_LEVEL"} & set(call["env"])
    assert os.environ["ANTHROPIC_API_KEY"] == "x"  # only the child process's


def test_a_first_answer_that_fails_the_schema_is_a_failed_extraction(claude, tmp_path):
    # Should Claude Code ask again all the same, the second answer is not used.
    claude([INIT, answer({"comparisons": "none"}),
            {"type": "user", "message": {"content": [{"type": "tool_result", "is_error": True, "content": "does not match"}]}},
            answer(RECORD, message="msg_2"), result(num_turns=3)])
    r = extract(DOC, model=MODEL, cache_dir=tmp_path / "cache")
    assert r.failed and "comparisons" in r.schema_error
    assert r.request.settings_sent["turns"] == 3


def test_the_answer_is_read_as_the_model_wrote_it_not_as_claude_code_changed_it(claude, tmp_path):
    claude([INIT, answer(RECORD, wire_tool_inputs={"tool_msg_1": {"comparisons": "none"}}), result()])
    assert extract(DOC, model=MODEL, cache_dir=tmp_path / "cache").failed


def test_an_answer_without_the_tool_is_a_failed_extraction(claude, tmp_path):
    claude([INIT, text("I cannot do this."), result("error_max_turns")])
    assert extract(DOC, model=MODEL, cache_dir=tmp_path / "cache").failed


def test_another_model_answering_shows_in_the_record(claude, tmp_path):
    claude([INIT, answer(RECORD, model="claude-sonnet-5-6"), result()])
    r = extract(DOC, model=MODEL, cache_dir=tmp_path / "cache")
    assert r.request.model == MODEL and r.model_reported == "claude-sonnet-5-6"


def test_a_retried_transport_error_is_recorded(claude, tmp_path):
    claude([INIT, {"type": "system", "subtype": "api_retry", "error_status": 529}, answer(RECORD), result()])
    assert extract(DOC, model=MODEL, cache_dir=tmp_path / "cache").request.failed_attempts == ["HTTP 529"]


@pytest.mark.parametrize("events, words", [
    (error("Not logged in · Please run /login"), "log in"),
    (error("You've hit your session limit · resets 3pm", 429), "usage limit"),
    (error("There's an issue with the selected model"), "issue with the selected model"),
    ([INIT, {"type": "assistant", "message": {"id": "msg_1", "model": "claude-haiku-5-5", "content": []}},
      {**result(is_error=True, result="Connection lost"), "terminal_reason": "api_error"}], "Connection lost"),
    ([INIT], "no result"),
])
def test_errors_are_clear_and_not_cached(claude, tmp_path, events, words):
    claude(events)
    with pytest.raises(ModelCallError, match=words):
        extract(DOC, model=MODEL, cache_dir=tmp_path / "cache")
    assert not list((tmp_path / "cache").rglob("*.json"))


def test_claude_not_installed(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(ModelCallError, match="not installed"):
        extract(DOC, model=MODEL, cache_dir=tmp_path / "cache")


def test_a_timeout_is_an_error(claude, tmp_path, monkeypatch):
    (claude.folder / "sleep").write_text("20")
    monkeypatch.setattr(_claude_code, "TIMEOUT", 0.5)
    claude([INIT, answer(RECORD), result()])
    with pytest.raises(ModelCallError, match="no answer within"):
        extract(DOC, model=MODEL, cache_dir=tmp_path / "cache")


def test_sampling_settings_are_an_error_not_ignored(claude, tmp_path):
    with pytest.raises(ValueError, match="temperature"):
        extract(DOC, model=MODEL, settings={"temperature": 0.0}, cache_dir=tmp_path / "cache")


def test_subscription_and_api_outputs_are_cached_apart():
    assert cache_key(DOC, MODEL) != cache_key(DOC, "anthropic:claude-haiku-5-5")


def test_the_inventory_call_takes_the_same_model_string(claude, tmp_path):
    claude([INIT, answer({}), result()])
    a = llm_inventory.ask(DOC, model=MODEL, cache_dir=tmp_path / "cache")
    assert a.output is not None and a.request["library"] == "claude-code"
    assert flag(claude.calls()[0], "--system-prompt") == llm_inventory.INSTRUCTIONS


# --- python -m dtacheck.extract ---------------------------------------------------------------

def papers(tmp_path, *names):
    folder = tmp_path / "papers"
    folder.mkdir()
    for n in names:
        (folder / f"{n}.xml").write_bytes((FIXTURES / "jats" / "table_and_text.xml").read_bytes().replace(b"PMC0000045", n.encode()))
    return folder


def test_the_command_writes_records_the_pipeline_reads(claude, tmp_path, capsys):
    from dtacheck.pipeline.runner import run_corpus
    folder = papers(tmp_path, "PMC0000045")
    claude([INIT, answer(RECORD), result()])
    out = tmp_path / "records"
    assert main([str(folder), "--model", MODEL, "--out", str(out), "--cache", str(tmp_path / "cache")]) == 0
    summary = run_corpus(out, folder, tmp_path / "results")
    assert summary["papers"]["read"] == 1


def test_a_run_stopped_by_the_usage_limit_goes_on_from_the_cache(claude, tmp_path, capsys):
    folder = papers(tmp_path, "PMC0000045")
    args = [str(folder), "--model", MODEL, "--out", str(tmp_path / "records"), "--cache", str(tmp_path / "cache")]
    claude([INIT, answer(RECORD), result()])
    assert main(args) == 0
    (folder / "PMC0000046.xml").write_bytes((folder / "PMC0000045.xml").read_bytes().replace(b"PMC0000045", b"PMC0000046").replace(b"0.85", b"0.86"))
    claude(error("You've hit your session limit · resets 3pm", 429))
    assert main(args) == 1
    assert "usage limit" in capsys.readouterr().err
    claude([INIT, answer(RECORD), result()])
    assert main(args) == 0
    assert len(claude.calls()) == 3  # the first paper was asked for once


def test_a_failed_extraction_leaves_no_record(claude, tmp_path, capsys):
    folder = papers(tmp_path, "PMC0000045")
    out = tmp_path / "records"
    out.mkdir()
    (out / "PMC0000045.json").write_text("{}")  # an earlier run's
    claude([INIT, answer({"comparisons": "none"}), result("error_max_turns")])
    assert main([str(folder), "--model", MODEL, "--out", str(out), "--cache", str(tmp_path / "cache")]) == 0
    assert "failed the schema" in capsys.readouterr().out
    assert list(out.glob("*.json")) == []


@pytest.mark.skipif(os.environ.get("DTACHECK_LIVE_CLAUDE_CODE") != "1",
                    reason="live Claude Code test: set DTACHECK_LIVE_CLAUDE_CODE=1, with claude logged in")
def test_live_the_users_own_claude_code_extracts_the_invented_fixture(tmp_path):
    r = extract(DOC, model=MODEL, cache_dir=tmp_path)
    assert not r.failed, r.schema_error
    assert r.model_reported == "claude-haiku-5-5"
    assert "34" in [v.found for v in r.record.values()["c1"]["tp"]]
