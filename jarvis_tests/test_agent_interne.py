"""MVP-07: the Interne specialist reads the internal data with real tools."""

import subprocess
import sys
from pathlib import Path

import pytest
from agents.agent import RunState
from agents.calculator_tool import CALCULATOR_TOOL
from agents.findings import FICTITIOUS_SOURCE_PREFIX
from agents.orchestrator import AgentTool
from agents.specialists.interne import SPEC
from providers.base import LLMResponse, ToolCall, Usage
from rag_fakes import fake_embed
from test_agents_orchestrator import RoutedFakeLLM, record, text, tool_results
from tools import rag

BACKEND = Path(__file__).resolve().parents[1] / "backend"
MAX_PROMPT_CHARS = 700  # agents/README.md, section 11: about 600 characters


def tools_by_name():
    return {tool.name: tool for tool in SPEC["tools"]}


@pytest.mark.unit
def test_interne_uses_rag_tables_and_the_shared_calculator():
    tools = tools_by_name()
    assert set(tools) == {"rechercher_rag", "lire_table", "calculer"}
    assert tools["calculer"] is CALCULATOR_TOOL


@pytest.mark.unit
def test_interne_data_is_still_marked_fictitious():
    # agents/README.md, section 14: keep it until the data is the company's
    assert SPEC["donnees_fictives"] is True


@pytest.mark.unit
def test_prompt_is_short_and_names_every_tool():
    prompt = SPEC["system_prompt"]
    assert len(prompt) <= MAX_PROMPT_CHARS
    for name in ("rechercher_rag", "lire_table", "calculer", "enregistrer_constats"):
        assert name in prompt


@pytest.mark.unit
def test_description_is_one_short_sentence():
    assert len(SPEC["description"]) <= 160
    assert SPEC["description"].count(". ") == 0


@pytest.mark.unit
def test_importing_interne_loads_no_model_and_no_vector_store():
    code = (
        "import sys, agents.specialists.interne; "
        "print('sentence_transformers' in sys.modules, 'chromadb' in sys.modules)"
    )
    out = subprocess.run(
        [sys.executable, "-c", code],
        cwd=BACKEND,
        capture_output=True,
        text=True,
        check=True,
    )
    assert out.stdout.split() == ["False", "False"]


def several_calls(*calls):
    tool_calls = [
        ToolCall(id=f"c{index}", name=name, arguments=arguments)
        for index, (name, arguments) in enumerate(calls)
    ]
    return LLMResponse(
        tool_calls=tool_calls, usage=Usage(prompt_tokens=100, completion_tokens=10)
    )


@pytest.fixture
def fake_rag(monkeypatch):
    tool = rag.build_rechercher_rag_tool(embed=fake_embed)
    monkeypatch.setattr(rag, "get_rechercher_rag_tool", lambda: tool)


@pytest.mark.integration
def test_interne_reads_tables_and_emails_then_records_a_sourced_finding(fake_rag):
    finding = {
        "type": "mauvais",
        "texte": "Restauval pèse 38 % du CA.",
        "source": "data/internal/crm_clients.csv, CL-001",
        "chiffre": "38 %",
        "formule": "1900000 / 5000000 * 100",
    }
    llm = RoutedFakeLLM(
        [SPEC],
        orchestrator=[text("x")],
        interne=[
            several_calls(
                ("lire_table", {"table": "crm_clients", "cle": "CL-001"}),
                ("rechercher_rag", {"requete": "remise Restauval", "client": "CL-001"}),
                ("calculer", {"formule": "1900000 / 5000000 * 100"}),
            ),
            record(finding),
        ],
    )
    state = RunState()
    AgentTool(SPEC, llm, state).execute({"mission": "Analyse les données internes"})

    events = {(step.tool, step.event) for step in state.trace}
    assert {
        ("lire_table", "ok"),
        ("rechercher_rag", "ok"),
        ("calculer", "ok"),
    } <= events
    table, search, calculation = tool_results(llm.calls_of("interne")[-1])
    assert table["lignes"][0][0] == "CL-001"
    assert search["resultats"]
    assert calculation["resultat"] == 38.0
    assert [f.source for f in state.findings] == [
        FICTITIOUS_SOURCE_PREFIX + finding["source"]
    ]
