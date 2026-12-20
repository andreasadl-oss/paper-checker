"""One live extraction (issue #45), opt-in: skipped unless
DTACHECK_LIVE_LLM=1, with MISTRAL_API_KEY set. It sends only an invented
fixture (tests/fixtures/jats/table_and_text.xml; ADR 0010), never a corpus
paper. Its output goes to a temporary directory and is not kept.
"""

import os
from pathlib import Path

import pytest

from dtacheck.adapters.jats import parse_jats
from dtacheck.extract import extract

MODEL = "mistral:mistral-large-2512"  # the dated id of spike #40, not an alias

pytestmark = pytest.mark.skipif(os.environ.get("DTACHECK_LIVE_LLM") != "1",
                                reason="live LLM test: set DTACHECK_LIVE_LLM=1 and MISTRAL_API_KEY")


def test_mistral_extracts_the_invented_fixture(tmp_path):
    path = Path(__file__).parent / "fixtures" / "jats" / "table_and_text.xml"
    doc = parse_jats(path.read_bytes(), source=path.name)
    result = extract(doc, model=MODEL, settings={"temperature": 0.0}, cache_dir=tmp_path)

    assert not result.failed, result.schema_error
    assert result.model_reported and result.model_reported.startswith("mistral-large")
    assert result.validated is False  # no model is validated before the pilot
    assert result.request.settings_sent["temperature"] == 0.0
    [comparison] = result.record.values().values()
    assert "0.85" in [v.found for v in comparison["sensitivity"]]  # Table 1, row 1
    assert "34" in [v.found for v in comparison["tp"]]  # Table 1, row 3
