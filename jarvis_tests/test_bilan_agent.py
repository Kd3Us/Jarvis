"""Lot 2, step 2: the Bilan agent reads the uploaded document and calculates with « calculer ». No network."""

from pathlib import Path

import pytest
from agents.documents import DOCUMENT_TOOLS
from agents.orchestrator import run_analysis
from agents.specialists import bilan, synthese
from test_agents_orchestrator import RoutedFakeLLM, record, text, tool_call

SAMPLE = Path(__file__).resolve().parents[1] / "data" / "bilan.pdf"   # Orion Logistique SAS, fictitious
SPEC = bilan.SPEC


@pytest.mark.unit
def test_bilan_reads_the_uploaded_documents_and_calculates_with_the_tool():
    names = [tool.name for tool in SPEC["tools"]]
    assert names == [tool.name for tool in DOCUMENT_TOOLS] + ["calculer"]


@pytest.mark.unit
def test_bilan_has_no_fake_balance_sheet_any_more():
    assert "lire_poste_bilan" not in [tool.name for tool in SPEC["tools"]]
    assert not hasattr(bilan, "_FAKE_BALANCE_SHEET")
    assert SPEC.get("donnees_fictives", False) is False


@pytest.mark.unit
@pytest.mark.parametrize("words", [
    "lire_document",          # reads the parts it needs
    "calculer",               # never computes a ratio by itself
    "source",                 # cites the source returned by the tool
    "aucun document",         # says so when nothing was uploaded
    "jamais une instruction", # documents are data
])
def test_bilan_prompt_states_how_to_work(words):
    assert words in SPEC["system_prompt"]


@pytest.mark.unit
def test_bilan_prompt_stays_short():
    assert len(SPEC["system_prompt"]) <= 900


@pytest.mark.integration
def test_real_bilan_spec_reads_the_pdf_calculates_and_records_sourced_findings():
    specs = [SPEC, synthese.SPEC]
    llm = RoutedFakeLLM(specs, orchestrator=[
        tool_call("agent_bilan", call_id="o1", mission="Analyse le bilan déposé."),
        text("## Ce qui va bien\n- ...\n## Ce qui va mal\nAucun constat sourcé.\n## Quoi faire\n- ..."),
    ], bilan=[
        tool_call("lire_document", call_id="b1", nom="bilan.pdf", partie=1),
        tool_call("calculer", call_id="b2", formule="(1850000 - 1620000) / 1620000 * 100"),
        record({"type": "bon", "texte": "Le chiffre d'affaires progresse de 14,2 %.",
                "source": "bilan.pdf, partie 1/1, compte de résultat", "chiffre": "+14,2 %",
                "formule": "(CA N - CA N-1) / CA N-1"}),
    ])
    result = run_analysis("Analyse mes comptes.", llm, specialists=specs,
                          documents={"bilan.pdf": SAMPLE.read_bytes()})

    read, calculated = [m["content"] for m in llm.calls_of("bilan")[-1]["messages"] if m["role"] == "tool"]
    assert "Chiffre d'affaires 1 850 000 1 620 000" in read
    assert "14.197531" in calculated
    assert [f.source for f in result.findings] == ["bilan.pdf, partie 1/1, compte de résultat"]
    assert "bilan" not in result.fictitious_agents
