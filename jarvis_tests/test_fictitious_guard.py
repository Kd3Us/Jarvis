"""Lot 2, point 2: fictitious data is never presented as the analysed company's. Fake LLM, no network.

1. Findings of an agent flagged donnees_fictives get a source prefix added by the code.
2. Orchestrator rule: such findings only go to « Limites ».
3. Final line added by the code when a flagged agent was called.
4. Synthese (and any agent not flagged) never sees, nor records, a « DONNÉES FICTIVES » finding.
"""

import importlib
import json

import pytest
from agents.agent import RunState
from agents.findings import Finding
from agents.orchestrator import (
    FICTITIOUS_SOURCE_PREFIX,
    AgentTool,
    load_orchestrator_prompt,
    run_analysis,
)
from test_agents_orchestrator import (
    BAD_MARGIN,
    GOOD_REVENUE,
    RoutedFakeLLM,
    rate_limit_error,
    record,
    spec,
    text,
    tool_call,
)

FICTIVE = {**spec("interne"), "donnees_fictives": True}
REAL = spec("bilan")
SYNTHESE = {**spec("synthese"), "continuer_apres_constats": True}


def fictitious_finding():
    return Finding("mauvais", "Client Alpha à 45 % du CA.", FICTITIOUS_SOURCE_PREFIX + "annexe FICTIVE",
                   agent="interne")


# --- 1. source prefix added by the code --------------------------------------------------------------


@pytest.mark.unit
def test_the_prefix_says_fictitious_and_not_the_analysed_company():
    assert FICTITIOUS_SOURCE_PREFIX.startswith("DONNÉES FICTIVES")
    assert "pas l'entreprise analysée" in FICTITIOUS_SOURCE_PREFIX


@pytest.mark.integration
def test_findings_of_a_flagged_agent_get_the_prefix():
    llm = RoutedFakeLLM([FICTIVE], orchestrator=[text("x")], interne=[record(BAD_MARGIN)])
    state = RunState()
    result = AgentTool(FICTIVE, llm, state).execute({"mission": "m"})

    assert state.findings[0].source == FICTITIOUS_SOURCE_PREFIX + BAD_MARGIN["source"]
    assert result["nouveaux_constats"][0]["source"].startswith("DONNÉES FICTIVES")
    assert result["donnees_fictives"] is True


@pytest.mark.integration
def test_findings_of_an_agent_on_real_data_are_left_untouched():
    llm = RoutedFakeLLM([REAL], orchestrator=[text("x")], bilan=[record(GOOD_REVENUE)])
    state = RunState()
    result = AgentTool(REAL, llm, state).execute({"mission": "m"})

    assert state.findings[0].source == GOOD_REVENUE["source"]
    assert "donnees_fictives" not in result


# --- 2. orchestrator rule ---------------------------------------------------------------------------------


@pytest.mark.unit
def test_orchestrator_prompt_keeps_fictitious_findings_in_limites_only():
    prompt = load_orchestrator_prompt()
    assert "DONNÉES FICTIVES" in prompt
    rule = next(line for line in prompt.splitlines() if "DONNÉES FICTIVES" in line)
    assert "Limites" in rule
    assert len(prompt) <= 1300


# --- 3. final line added by the code ----------------------------------------------------------------------


def run_with(orchestrator, specs=(REAL, FICTIVE)):
    llm = RoutedFakeLLM(list(specs), orchestrator=orchestrator,
                        bilan=[record(GOOD_REVENUE)], interne=[record(BAD_MARGIN)])
    return run_analysis("Analyse", llm, specialists=list(specs))


@pytest.mark.integration
def test_the_answer_ends_with_a_fictitious_data_line_when_a_flagged_agent_was_called():
    result = run_with([tool_call("agent_bilan", call_id="o1", mission="m"),
                       tool_call("agent_interne", call_id="o2", mission="m"), text("## Ce qui va bien")])
    last = result.answer.splitlines()[-1]
    assert last.startswith("Données fictives :")
    assert "interne" in last and "pas de l'entreprise analysée" in last
    assert result.answer.startswith("## Ce qui va bien")


@pytest.mark.integration
def test_no_fictitious_line_without_a_flagged_agent():
    result = run_with([tool_call("agent_bilan", mission="m"), text("## Ce qui va bien")])
    assert "Données fictives" not in result.answer


@pytest.mark.integration
def test_no_fictitious_line_is_added_to_an_error_message():
    result = run_with([tool_call("agent_interne", mission="m"), rate_limit_error()])
    assert result.error_code == "RATE_LIMIT"
    assert "Données fictives" not in result.answer


# --- 4. synthese never builds on fictitious findings --------------------------------------------------------


@pytest.mark.integration
def test_an_agent_on_real_data_does_not_receive_fictitious_findings():
    llm = RoutedFakeLLM([SYNTHESE], orchestrator=[text("x")], synthese=[text("s")])
    state = RunState(findings=[Finding(**GOOD_REVENUE, agent="bilan"), fictitious_finding()])
    AgentTool(SYNTHESE, llm, state).execute({"mission": "Synthèse"})

    user = llm.calls[0]["messages"][1]["content"]
    assert GOOD_REVENUE["texte"] in user
    assert "Client Alpha" not in user and "DONNÉES FICTIVES" not in user


@pytest.mark.integration
def test_a_flagged_agent_still_receives_every_finding():
    benchmark = {**spec("benchmark"), "donnees_fictives": True}
    llm = RoutedFakeLLM([benchmark], orchestrator=[text("x")], benchmark=[text("b")])
    state = RunState(findings=[Finding(**GOOD_REVENUE, agent="bilan"), fictitious_finding()])
    AgentTool(benchmark, llm, state).execute({"mission": "Compare"})
    assert "Client Alpha" in llm.calls[0]["messages"][1]["content"]


@pytest.mark.integration
def test_an_agent_on_real_data_cannot_record_a_finding_based_on_fictitious_data():
    based_on_fiction = {"type": "action", "texte": "Diversifier les clients.",
                        "source": FICTITIOUS_SOURCE_PREFIX + "annexe FICTIVE"}
    llm = RoutedFakeLLM([SYNTHESE], orchestrator=[text("x")], synthese=[
        record({"type": "action", "texte": "Garder la marge.", "source": "bilan.pdf, partie 1/1"},
               based_on_fiction),
        record({"type": "action", "texte": "Garder la marge.", "source": "bilan.pdf, partie 1/1"}),
        text("s"),
    ])
    state = RunState()
    AgentTool(SYNTHESE, llm, state).execute({"mission": "Synthèse"})

    error = next(m for m in llm.calls[1]["messages"] if m["role"] == "tool")["content"]
    assert "DONNÉES FICTIVES" in json.loads(error)["erreur"]
    assert [f.texte for f in state.findings] == ["Garder la marge."]       # whole first batch refused


@pytest.mark.unit
def test_synthese_prompt_forbids_actions_based_on_fictitious_findings():
    prompt = importlib.import_module("agents.specialists.synthese").SPEC["system_prompt"]
    rule = next(line for line in prompt.splitlines() if "DONNÉES FICTIVES" in line)
    assert "aucune action" in rule
