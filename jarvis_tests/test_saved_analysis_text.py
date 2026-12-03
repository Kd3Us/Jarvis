"""Lot 2, step 6: save / load an analysis as text (download and upload on screen, no temporary file)."""

import pytest
from agents.saved_analysis import (
    SAVED_NOTICE,
    dumps_analysis,
    load_analysis,
    loads_analysis,
    save_analysis,
)
from test_saved_analysis import successful_analysis


@pytest.mark.integration
def test_an_analysis_dumped_as_text_loads_back_with_the_notice():
    result, specs = successful_analysis([])
    loaded = loads_analysis(dumps_analysis(result), specialists=specs)

    assert loaded.answer.lstrip("> *").startswith(SAVED_NOTICE)
    assert loaded.findings == result.findings
    assert [(p.tool.name, p.status) for p in loaded.pending] == [("exporter_rapport", "en attente")]


@pytest.mark.integration
def test_text_and_file_versions_are_the_same_format(tmp_path):
    result, specs = successful_analysis([])
    path = save_analysis(result, tmp_path / "a.json")
    from_file = load_analysis(path, specialists=specs)
    from_text = loads_analysis(path.read_text(encoding="utf-8"), specialists=specs)
    assert from_file.findings == from_text.findings
    assert from_file.answer == from_text.answer


@pytest.mark.integration
def test_a_failed_analysis_cannot_be_dumped():
    from agents.orchestrator import AnalysisResult

    with pytest.raises(ValueError):
        dumps_analysis(AnalysisResult(answer="Trop de requêtes", error_code="RATE_LIMIT", incomplete=True))


@pytest.mark.unit
@pytest.mark.parametrize("content", ["pas du json", "[]", '{"answer": "x"}'])
def test_unreadable_text_raises_value_error(content):
    with pytest.raises(ValueError):
        loads_analysis(content)
