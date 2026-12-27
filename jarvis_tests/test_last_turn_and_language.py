"""D19: the last allowed turn records, 8 turns, revenue required, closed list of English words."""

import json
import logging
import re

import pytest
from agents.agent import FINDINGS_TOOL_NAME, Agent, RunState
from agents.language import ENGLISH_WORDS, replace_english_words
from agents.loop import (
    LAST_TURN_NOTICE,
    STOP_FINAL,
    STOP_MAX_TURNS,
    AgentLoop,
    serialize_result,
)
from agents.orchestrator import DEFAULT_SPECIALIST_MAX_TURNS, AgentTool, run_analysis
from agents.specialists import benchmark, bilan, interne
from agents.tools import Tool, ToolRegistry
from fakes import FakeLLMProvider
from providers.base import LLMResponse, ToolCall, Usage
from tools.sector_benchmark import make_lire_reference_secteur_tool
from tools.tables import TABLES, read_table

GO = [{"role": "user", "content": "go"}]
FINDING = {"type": "mauvais", "texte": "Marge nette en baisse despite la hausse du CA, however stable.",
           "chiffre": "4.12 %", "formule": "185000 / 4500000 * 100",
           "source": "bilan.pdf, compte de résultat N : despite (titre conservé)"}


def call(name, call_id="c1", **arguments):
    return LLMResponse(tool_calls=[ToolCall(call_id, name, arguments)], usage=Usage(10, 5), finish_reason="tool_calls")


def text(answer):
    return LLMResponse(text=answer, usage=Usage(10, 5), finish_reason="stop")


def registry():
    tools = ToolRegistry()
    tools.register(Tool("lire", "lit", {"type": "object", "properties": {}}, lambda: "x"))
    tools.register(Tool("finir", "enregistre", {"type": "object", "properties": {}}, lambda: "ok"))
    return tools


def offered(llm):
    return [sorted(t["name"] for t in c["tools"]) for c in llm.calls]


# --- P1 b: last allowed turn = final mode ------------------------------------------------------------


@pytest.mark.unit
def test_the_last_allowed_turn_only_offers_recording(caplog):
    llm = FakeLLMProvider([call("lire"), call("lire", "c2"), call("finir", "c3")])
    with caplog.at_level(logging.INFO, logger="agents.loop"):
        result = AgentLoop(llm, registry(), max_turns=3, finalize_tools=["finir"],
                           stop_after_tools=["finir"]).run(GO)
    assert offered(llm) == [["finir", "lire"], ["finir", "lire"], ["finir"]]
    assert result.stop_reason == STOP_FINAL
    last_messages = llm.calls[-1]["messages"]
    assert [m["content"] for m in last_messages if m["role"] == "user"].count(LAST_TURN_NOTICE) == 1
    assert re.search(r"agent_last_turn agent=agent turn=3", caplog.text)


@pytest.mark.unit
def test_another_tool_on_the_last_turn_is_blocked():
    llm = FakeLLMProvider([call("lire"), call("lire", "c2")])
    result = AgentLoop(llm, registry(), max_turns=2, finalize_tools=["finir"]).run(GO)
    assert result.stop_reason == STOP_MAX_TURNS
    assert [step.event for step in result.trace] == ["ok", "bloqué"]


@pytest.mark.unit
def test_without_recording_tool_or_with_one_turn_nothing_changes():
    llm = FakeLLMProvider([call("lire"), call("lire", "c2"), call("lire", "c3")])
    AgentLoop(llm, registry(), max_turns=3).run(GO)   # no finalize_tools: the orchestrator
    assert offered(llm) == [["finir", "lire"]] * 3
    single = FakeLLMProvider([call("lire")])
    AgentLoop(single, registry(), max_turns=1, finalize_tools=["finir"]).run(GO)
    assert offered(single) == [["finir", "lire"]]


@pytest.mark.integration
def test_a_specialist_that_keeps_reading_records_on_its_last_turn():
    reads = [call("lire", f"c{i}") for i in range(DEFAULT_SPECIALIST_MAX_TURNS - 1)]
    finding = {**FINDING, "source": "bilan.pdf, compte de résultat N"}
    llm = FakeLLMProvider([*reads, call(FINDINGS_TOOL_NAME, "cf", constats=[finding])])
    tools = ToolRegistry()
    tools.register(Tool("lire", "lit", {"type": "object", "properties": {}}, lambda: "x"))
    state = RunState()
    result = Agent("interne", "prompt", tools, llm, max_turns=DEFAULT_SPECIALIST_MAX_TURNS).run_result("t", state)
    assert result.complete
    assert len(state.findings) == 1
    assert offered(llm)[-1] == [FINDINGS_TOOL_NAME]


@pytest.mark.unit
def test_specialists_get_8_turns():
    assert DEFAULT_SPECIALIST_MAX_TURNS == 8
    assert AgentTool(bilan.SPEC, FakeLLMProvider(), RunState()).max_turns == 8


# --- P1 c: whole tables ------------------------------------------------------------------------------


@pytest.mark.unit
def test_interne_reads_whole_tables_and_they_stay_small():
    prompt = interne.SPEC["system_prompt"]
    assert "sans colonnes : tables entières" in prompt and len(prompt) <= 700
    for name in TABLES:
        assert len(serialize_result(read_table(name))) < 4000   # never cut by the loop


# --- P2: revenue required ----------------------------------------------------------------------------


@pytest.mark.integration
def test_a_benchmark_call_without_revenue_goes_back_to_the_model():
    tools = ToolRegistry()
    tools.register(make_lire_reference_secteur_tool(fetch=lambda _naf_class: []))
    llm = FakeLLMProvider([call("lire_reference_secteur", code_naf="46.69C"), text("fin")])
    result = AgentLoop(llm, tools).run(GO)
    assert result.trace[0].event == "erreur"
    sent_back = json.loads(llm.calls[-1]["messages"][-1]["content"])
    assert "chiffre_affaires_euros" in sent_back["erreur"]


@pytest.mark.unit
def test_benchmark_prompt_names_the_revenue_argument():
    prompt = benchmark.SPEC["system_prompt"]
    assert "chiffre_affaires_euros = CA N des constats existants" in prompt
    assert "n'invente rien" in prompt and len(prompt) <= 950


# --- P3: English words -------------------------------------------------------------------------------


@pytest.mark.unit
def test_the_closed_list_is_replaced_whole_word_keeping_the_capital():
    assert ENGLISH_WORDS == {"despite": "malgré", "however": "cependant", "whereas": "alors que"}
    assert replace_english_words("baisse despite la hausse") == ("baisse malgré la hausse", 1)
    assert replace_english_words("Despite tout, WHEREAS rien") == ("Malgré tout, Alors que rien", 2)
    assert replace_english_words("despiteful nowhereas") == ("despiteful nowhereas", 0)


@pytest.mark.unit
def test_bilan_prompt_shows_a_french_turn_of_phrase():
    assert ("Exemple de tournure : « …, baisse de X points malgré la hausse du chiffre d'affaires »."
            in bilan.SPEC["system_prompt"])


@pytest.mark.unit
def test_only_the_finding_text_is_cleaned_and_logged_with_numbers_only(caplog):
    llm = FakeLLMProvider([call(FINDINGS_TOOL_NAME, constats=[FINDING])])
    state = RunState()
    with caplog.at_level(logging.INFO, logger="agents.agent"):
        Agent("bilan", "prompt", ToolRegistry(), llm).run("t", state)
    finding = state.findings[0]
    assert finding.texte == "Marge nette en baisse malgré la hausse du CA, cependant stable."
    assert (finding.chiffre, finding.formule, finding.source) == (FINDING["chiffre"], FINDING["formule"],
                                                                 FINDING["source"])
    lines = [r.getMessage() for r in caplog.records if r.getMessage().startswith("english_words_replaced")]
    assert lines == ["english_words_replaced agent=bilan count=2"]


@pytest.mark.integration
def test_the_orchestrator_answer_is_cleaned(caplog):
    llm = FakeLLMProvider([text("## Ce qui va mal\nBaisse despite la hausse du CA.")])
    with caplog.at_level(logging.INFO, logger="agents.orchestrator"):
        result = run_analysis("Analyse", llm, specialists=[])
    assert "Baisse malgré la hausse du CA." in result.answer and "despite" not in result.answer
    assert "english_words_replaced agent=orchestrateur count=1" in caplog.text
