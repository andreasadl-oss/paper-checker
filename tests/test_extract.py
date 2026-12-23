"""Extraction: a normalised document to a verified paper record (issue #45).

The model is faked with pydantic-ai's `FunctionModel` returning canned
output, so the suite makes no network call. The canned outputs are the
invented example records of #43 (tests/fixtures/records/), pointing into
the invented JATS fixtures (tests/fixtures/jats/; ADR 0010). Expected
values are worked out by hand from those files.
"""

import json
from pathlib import Path

import pytest
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from dtacheck.adapters.jats import parse_jats
from dtacheck.extract import VALIDATED_MODEL, ModelCallError, cache_key, extract

FIXTURES = Path(__file__).parent / "fixtures"


def document(name: str):
    path = FIXTURES / "jats" / name
    return parse_jats(path.read_bytes(), source=path.name)


def canned_comparisons(name: str) -> list[dict]:
    return json.loads((FIXTURES / "records" / name).read_text())["comparisons"]


class Canned:
    """A fake model answering every request with `output` (a dict, sent as
    the structured output), counting the calls."""

    def __init__(self, output: dict, name: str = "canned"):
        self.output = output
        self.calls = 0
        self.model = FunctionModel(self.answer, model_name=name)

    def answer(self, messages, info: AgentInfo) -> ModelResponse:
        self.calls += 1
        if info.output_tools:
            return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, self.output)])
        return ModelResponse(parts=[TextPart(json.dumps(self.output))])


# table_and_text.xml, paragraph r1 (body), counted by hand:
#   "Test Y had a sensitivity of 0·85 (95% CI 0·70–0·94) and a specificity of 0·91 ..."
#    0         1         2         3
#    0123456789012345678901234567890123
# "0·85" starts at 28. Table t1: row 1 is Sensitivity (0.85 | 0.70 to 0.94),
# row 3 True positives (34), row 4 True negatives (73).


def test_a_canned_record_comes_back_verified_with_no_failures(tmp_path):
    fake = Canned({"comparisons": canned_comparisons("table_and_text.json")})
    result = extract(document("table_and_text.xml"), model=fake.model, cache_dir=tmp_path)

    assert result.document == "PMC0000045"
    assert not result.failed
    assert result.failure_counts == {"absent": 0, "no-such-target": 0, "not-body": 0, "image-table": 0, "duplicate": 0, "not-a-scale": 0}
    values = result.record.values()["c1"]
    assert [(v.found, v.start, v.end) for v in values["sensitivity"]] == [("0.85", 0, 4), ("0·85", 28, 32)]
    assert [v.found for v in values["tp"]] == ["34"]
    assert len(values["index_test"]) == 3  # m1, r1 and the caption
    assert "fp" not in values  # not printed, not extracted


def test_table_1_summaries_come_back_verified(tmp_path):
    # Issue #67: the model also returns summaries (Table 1 rows), verified
    # like the comparisons. table1.json has none of the latter.
    summaries = json.loads((FIXTURES / "records" / "table1.json").read_text())["summaries"]
    fake = Canned({"comparisons": [], "summaries": summaries})
    result = extract(document("table1.xml"), model=fake.model, cache_dir=tmp_path)

    assert not result.failed and result.record.failures == []
    assert [s.id for s in result.record.summaries] == ["s1", "s2", "s3", "s4", "s5", "s6"]
    assert [v.found for v in result.record.values()["s3"]["sd"]] == ["6.5", "6.6"]


def test_hypothesis_tests_come_back_verified(tmp_path):
    # Issue #68: the model also returns tests, verified like the rest; a
    # test's groups name the summaries it compares.
    d = json.loads((FIXTURES / "records" / "tests.json").read_text())
    fake = Canned({"comparisons": [], "summaries": d["summaries"], "tests": d["tests"]})
    result = extract(document("tests.xml"), model=fake.model, cache_dir=tmp_path)

    assert not result.failed and result.record.failures == []
    assert [h.id for h in result.record.tests] == ["h1", "h2", "h3", "h4", "h5", "h6"]
    assert result.record.tests[1].groups == ["s3", "s4"]
    assert [v.found for v in result.record.values()["h4"]["counts[1][1]"]] == ["325"]


def test_regression_rows_come_back_verified(tmp_path):
    # Issue #69: the model also returns regression rows, verified like the
    # rest.
    d = json.loads((FIXTURES / "records" / "regression.json").read_text())
    fake = Canned({"comparisons": [], "regressions": d["regressions"]})
    result = extract(document("regression.xml"), model=fake.model, cache_dir=tmp_path)

    assert not result.failed and result.record.failures == []
    assert [b.id for b in result.record.regressions] == ["b1", "b2", "b3", "b4", "b5"]
    assert [v.found for v in result.record.values()["b3"]["ci_upper"]] == ["3.86"]


def test_frequency_rows_come_back_verified(tmp_path):
    # Issue #49: counts with their percentages, verified like the rest.
    d = json.loads((FIXTURES / "records" / "frequencies.json").read_text())
    fake = Canned({"comparisons": [], "frequencies": d["frequencies"]})
    result = extract(document("frequencies.xml"), model=fake.model, cache_dir=tmp_path)
    assert not result.failed and result.record.failures == []
    assert [v.found for v in result.record.values()["f11"]["denominator"]] == ["144"]


def test_the_prompt_asks_for_frequency_rows():
    from dtacheck.extract.prompt import INSTRUCTIONS
    assert "Frequency rows:" in INSTRUCTIONS and '"f1"' in INSTRUCTIONS and "percentage_scale" in INSTRUCTIONS


def test_the_prompt_asks_for_regression_rows():
    from dtacheck.extract.prompt import INSTRUCTIONS
    assert "Regression rows:" in INSTRUCTIONS and '"b1"' in INSTRUCTIONS


def test_an_output_without_summaries_has_none(tmp_path):
    fake = Canned({"comparisons": canned_comparisons("table_and_text.json")})
    result = extract(document("table_and_text.xml"), model=fake.model, cache_dir=tmp_path)
    assert result.record.summaries == [] and result.record.tests == [] and result.record.regressions == []


def test_one_bad_pointer_is_exactly_one_extraction_failure(tmp_path):
    comparisons = canned_comparisons("table_and_text.json")
    # tp "34" pointed at row 2, column 1 (Specificity, "0.91") instead of row 3.
    comparisons[0]["tp"] = [{"text": "34", "source": {"kind": "cell", "table": "t1", "row": 2, "col": 1}}]
    fake = Canned({"comparisons": comparisons})
    result = extract(document("table_and_text.xml"), model=fake.model, cache_dir=tmp_path)

    assert result.failure_counts == {"absent": 1, "no-such-target": 0, "not-body": 0, "image-table": 0, "duplicate": 0, "not-a-scale": 0}
    [failure] = result.record.failures
    assert (failure.item, failure.field, failure.text) == ("c1", "tp", "34")
    assert "tp" not in result.record.values()["c1"]
    assert [v.found for v in result.record.values()["c1"]["tn"]] == ["73"]  # the rest stays


def test_a_repeated_pointer_is_dropped_as_a_duplicate_not_a_failed_extraction(tmp_path):
    comparisons = canned_comparisons("table_and_text.json")
    # tp "34" listed twice at row 3, column 1 (issue #65).
    comparisons[0]["tp"] = [{"text": "34", "source": {"kind": "cell", "table": "t1", "row": 3, "col": 1}}] * 2
    fake = Canned({"comparisons": comparisons})
    result = extract(document("table_and_text.xml"), model=fake.model, cache_dir=tmp_path)

    assert not result.failed and result.schema_error is None
    assert result.failure_counts == {"absent": 0, "no-such-target": 0, "not-body": 0, "image-table": 0, "duplicate": 1, "not-a-scale": 0}
    [failure] = result.record.failures
    assert (failure.item, failure.field, failure.text, failure.reason) == ("c1", "tp", "34", "duplicate")
    assert [v.found for v in result.record.values()["c1"]["tp"]] == ["34"]


def test_a_repeated_comparison_id_is_a_failed_extraction(tmp_path):
    comparisons = canned_comparisons("table_and_text.json")
    comparisons.append({"id": comparisons[0]["id"]})
    fake = Canned({"comparisons": comparisons})
    result = extract(document("table_and_text.xml"), model=fake.model, cache_dir=tmp_path)

    assert result.failed
    assert "unique" in result.schema_error


def test_a_schema_invalid_output_is_a_failed_extraction_not_retried(tmp_path):
    comparisons = canned_comparisons("table_and_text.json")
    comparisons[0]["tp"] = [{"text": "34", "source": {"kind": "row", "table": "t1", "row": 3}}]  # no such kind
    fake = Canned({"comparisons": comparisons})
    result = extract(document("table_and_text.xml"), model=fake.model, cache_dir=tmp_path)

    assert fake.calls == 1  # no retry
    assert result.failed
    assert result.record is None and result.failure_counts is None
    assert "tp" in result.schema_error
    # Recorded: a re-run gives the same failed extraction without a call.
    again = extract(document("table_and_text.xml"), model=fake.model, cache_dir=tmp_path)
    assert fake.calls == 1
    assert again.failed and again.cached


def test_a_cache_hit_makes_no_call_and_is_verified_again(tmp_path):
    fake = Canned({"comparisons": canned_comparisons("table_and_text.json")})
    first = extract(document("table_and_text.xml"), model=fake.model, cache_dir=tmp_path)
    second = extract(document("table_and_text.xml"), model=fake.model, cache_dir=tmp_path)

    assert fake.calls == 1
    assert (first.cached, second.cached) == (False, True)
    assert second.record == first.record
    assert second.request == first.request


def test_the_key_changes_with_the_model_the_prompt_or_the_document(tmp_path, monkeypatch):
    output = {"comparisons": canned_comparisons("table_and_text.json")}
    doc = document("table_and_text.xml")
    a, b = Canned(output, name="model-a"), Canned(output, name="model-b")
    extract(doc, model=a.model, cache_dir=tmp_path)
    extract(doc, model=b.model, cache_dir=tmp_path)  # another model: a call
    assert (a.calls, b.calls) == (1, 1)

    # Another document (same canned output; its pointers then fail): a call.
    extract(document("simple_table.xml"), model=a.model, cache_dir=tmp_path)
    assert a.calls == 2

    # Another prompt: a call, for the document already cached.
    keys = {cache_key(doc, a.model)}
    monkeypatch.setattr("dtacheck.extract.prompt.INSTRUCTIONS", "Copy every number.")
    keys.add(cache_key(doc, a.model))
    extract(doc, model=a.model, cache_dir=tmp_path)
    assert a.calls == 3
    assert len(keys) == 2
    assert cache_key(doc, "mistral:x") != cache_key(doc, "mistral:y")
    assert cache_key(doc, "mistral:x") != cache_key(document("simple_table.xml"), "mistral:x")


def test_the_key_changes_with_the_settings(tmp_path):
    # Issue #65: the sampling settings as passed join the key.
    fake = Canned({"comparisons": canned_comparisons("table_and_text.json")})
    doc = document("table_and_text.xml")
    extract(doc, model=fake.model, settings={"temperature": 0.0}, cache_dir=tmp_path)
    extract(doc, model=fake.model, settings={"temperature": 0.7}, cache_dir=tmp_path)  # other value: a call
    extract(doc, model=fake.model, cache_dir=tmp_path)                                # none given: a call
    assert fake.calls == 3

    # The same settings again: a hit for each.
    again = extract(doc, model=fake.model, settings={"temperature": 0.7}, cache_dir=tmp_path)
    extract(doc, model=fake.model, cache_dir=tmp_path)
    assert fake.calls == 3
    assert again.cached and again.request.settings == {"temperature": 0.7}
    # The same settings given in another order: one key.
    both = {"temperature": 0.0, "seed": 1}
    extract(doc, model=fake.model, settings=both, cache_dir=tmp_path)
    extract(doc, model=fake.model, settings={"seed": 1, "temperature": 0.0}, cache_dir=tmp_path)
    assert fake.calls == 4
    assert cache_key(doc, "mistral:x", {"temperature": 0.0}) != cache_key(doc, "mistral:x", {"temperature": 0.7})
    assert cache_key(doc, "mistral:x") == cache_key(doc, "mistral:x", {})


def test_no_model_is_validated_yet_so_every_output_is_marked_outside(tmp_path):
    fake = Canned({"comparisons": canned_comparisons("table_and_text.json")})
    result = extract(document("table_and_text.xml"), model=fake.model, cache_dir=tmp_path)
    assert VALIDATED_MODEL is None  # set by the pilot (ADR 0004), not before
    assert result.validated is False
    assert result.validated_model is None


def test_a_model_other_than_the_validated_one_is_marked_outside(tmp_path, monkeypatch):
    output = {"comparisons": canned_comparisons("table_and_text.json")}
    monkeypatch.setattr("dtacheck.extract.VALIDATED_MODEL", "function:pinned")
    pinned = extract(document("table_and_text.xml"), model=Canned(output, "pinned").model, cache_dir=tmp_path)
    other = extract(document("table_and_text.xml"), model=Canned(output, "other").model, cache_dir=tmp_path)
    assert (pinned.validated, other.validated) == (True, False)
    assert other.validated_model == "function:pinned"


def test_the_request_as_sent_is_recorded(tmp_path):
    fake = Canned({"comparisons": canned_comparisons("table_and_text.json")}, name="canned")
    result = extract(document("table_and_text.xml"), model=fake.model, settings={"temperature": 0.0},
                     cache_dir=tmp_path)
    request = result.request
    assert request.model == "function:canned"
    assert request.settings == {"temperature": 0.0}
    assert request.settings_sent["temperature"] == 0.0
    assert request.settings_sent["max_retries"] == 0  # no unrecorded SDK retries
    assert request.output_mode == "tool"  # FunctionModel's default structured-output mode
    assert (request.library, request.library_version) == ("pydantic-ai-slim", "2.83.0")  # pyproject pin
    assert result.model_reported == "canned"
    assert request.failed_attempts == []


class Flaky(Canned):
    """Answers with HTTP errors first (status codes in `errors`), then as Canned."""

    def __init__(self, output: dict, errors: list[int]):
        super().__init__(output)
        self.errors = list(errors)

    def answer(self, messages, info):
        if self.errors:
            self.calls += 1
            raise ModelHTTPError(self.errors.pop(0), "canned")
        return super().answer(messages, info)


def test_one_transport_error_is_retried_once_and_recorded(tmp_path, monkeypatch):
    monkeypatch.setattr("dtacheck.extract._llm.TRANSPORT_RETRY_WAIT", 0)
    fake = Flaky({"comparisons": canned_comparisons("table_and_text.json")}, errors=[429])
    result = extract(document("table_and_text.xml"), model=fake.model, cache_dir=tmp_path)
    assert fake.calls == 2
    assert result.request.failed_attempts == ["HTTP 429"]
    assert not result.failed


def test_a_second_transport_error_raises_and_caches_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr("dtacheck.extract._llm.TRANSPORT_RETRY_WAIT", 0)
    fake = Flaky({"comparisons": canned_comparisons("table_and_text.json")}, errors=[503, 503])
    with pytest.raises(ModelCallError):
        extract(document("table_and_text.xml"), model=fake.model, cache_dir=tmp_path)
    assert fake.calls == 2
    assert not any(tmp_path.rglob("*.json"))


def test_a_client_error_is_not_retried(tmp_path, monkeypatch):
    monkeypatch.setattr("dtacheck.extract._llm.TRANSPORT_RETRY_WAIT", 0)
    fake = Flaky({"comparisons": canned_comparisons("table_and_text.json")}, errors=[400])
    with pytest.raises(ModelCallError):
        extract(document("table_and_text.xml"), model=fake.model, cache_dir=tmp_path)
    assert fake.calls == 1


def test_only_extract_imports_the_llm_library():
    # ADR 0008: the library stays behind extract/'s interface, so it can be swapped.
    src = Path(__file__).parents[1] / "src" / "dtacheck"
    outside = [p for p in src.rglob("*.py")
               if "pydantic_ai" in p.read_text() and src / "extract" not in p.parents]
    assert outside == []
