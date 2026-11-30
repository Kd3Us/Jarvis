"""Lot 2, step 5: try_orchestrator.py --document passes a PDF, read in memory, to run_analysis. No network."""

from pathlib import Path

import pytest
import try_orchestrator
from agents.orchestrator import AnalysisResult

SAMPLE = Path(__file__).resolve().parents[1] / "data" / "bilan.pdf"


@pytest.mark.unit
def test_document_option_can_be_repeated():
    args = try_orchestrator.parse_args(["--document", "a.pdf", "--document", "b.pdf", "--save", "x.json"])
    assert args.document == ["a.pdf", "b.pdf"]
    assert args.save == "x.json"


@pytest.mark.unit
def test_documents_are_read_in_memory_by_file_name():
    assert try_orchestrator.read_documents([str(SAMPLE)]) == {"bilan.pdf": SAMPLE.read_bytes()}


@pytest.mark.unit
def test_a_missing_document_gives_a_readable_message(tmp_path):
    with pytest.raises(ValueError, match="introuvable"):
        try_orchestrator.read_documents([str(tmp_path / "absent.pdf")])


@pytest.mark.integration
def test_main_passes_the_documents_to_run_analysis(monkeypatch, capsys):
    import agents.orchestrator
    import providers.groq_provider

    seen = {}

    def fake_run_analysis(request, llm, **kwargs):
        seen.update(kwargs)
        return AnalysisResult(answer="ok")

    monkeypatch.setenv("GROQ_KEY", "test-key-not-real")
    monkeypatch.setattr(providers.groq_provider, "build_groq_client", lambda api_key=None: object())
    monkeypatch.setattr(agents.orchestrator, "run_analysis", fake_run_analysis)

    try_orchestrator.main(["--document", str(SAMPLE)])
    assert seen["documents"] == {"bilan.pdf": SAMPLE.read_bytes()}
    assert "bilan.pdf" in capsys.readouterr().out


@pytest.mark.integration
def test_main_stops_with_a_readable_message_when_a_document_is_missing(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GROQ_KEY", "test-key-not-real")
    assert try_orchestrator.main(["--document", str(tmp_path / "absent.pdf")]) == 2
    assert "introuvable" in capsys.readouterr().out
