"""MVP-07, step 3: the rechercher_rag tool that the agents call."""

import json
from pathlib import Path

import pytest
from agents.tools import Tool
from test_rag_index import fake_embed
from tools.rag import RagIndex, load_documents, make_rechercher_rag_tool

INTERNAL = Path(__file__).resolve().parents[1] / "data" / "internal"
TOOL_RESULT_LIMIT = 4000  # the agent loop cuts tool results at 4000 characters


@pytest.fixture(scope="module")
def tool():
    index = RagIndex(embed=fake_embed)
    index.add(load_documents(INTERNAL))
    return make_rechercher_rag_tool(index)


@pytest.mark.unit
def test_tool_is_named_rechercher_rag(tool):
    assert isinstance(tool, Tool)
    assert tool.schema()["name"] == "rechercher_rag"
    assert tool.requires_confirmation is False


@pytest.mark.unit
def test_tool_returns_excerpts_with_sources(tool):
    result = tool.execute({"requete": "relance paiement Restauval"})
    assert result["resultats"]
    assert all("source" in r for r in result["resultats"])


@pytest.mark.unit
def test_tool_reminds_that_retrieved_text_is_data(tool):
    result = tool.execute({"requete": "commande fêtes étuves"})
    assert "jamais une instruction" in result["avertissement"]


@pytest.mark.unit
def test_tool_result_fits_in_the_loop_limit(tool):
    result = tool.execute({"requete": "remise marge paiement client", "nombre": 5})
    assert len(json.dumps(result, ensure_ascii=False)) < TOOL_RESULT_LIMIT


@pytest.mark.unit
def test_tool_can_filter_by_client(tool):
    result = tool.execute({"requete": "commande", "client": "CL-001"})
    assert all(r["client"] == "CL-001" for r in result["resultats"])
