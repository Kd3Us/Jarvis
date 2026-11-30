"""Agent, RunState, reserved findings tool, approve / reject."""

import pytest
from agents.agent import FINDINGS_TOOL_NAME, Agent, RunState, approve, reject
from agents.errors import ApprovalNotPendingError
from agents.findings import Finding
from agents.tools import Tool, ToolRegistry
from fakes import FakeLLMProvider
from providers.base import LLMResponse, ToolCall


def revenue_tool(calls=None):
    calls = [] if calls is None else calls

    def get_revenue(annee):
        calls.append(annee)
        return {"annee": annee, "chiffre_affaires": 1000}

    return Tool(
        name="lire_chiffre_affaires",
        description="Chiffre d'affaires fictif",
        parameters={"type": "object", "properties": {"annee": {"type": "string"}}, "required": ["annee"]},
        func=get_revenue,
    )


def send_tool(calls):
    return Tool(
        name="envoyer_rapport",
        description="Envoie le rapport",
        parameters={"type": "object", "properties": {"to": {"type": "string"}}},
        func=lambda to: calls.append(to) or f"envoyé à {to}",
        requires_confirmation=True,
    )


def make_agent(llm, *tools, name="bilan", max_turns=6):
    registry = ToolRegistry()
    for tool in tools:
        registry.register(tool)
    return Agent(name=name, system_prompt="Tu analyses un bilan.", registry=registry, llm=llm, max_turns=max_turns)


def findings_call(constats, call_id="f1"):
    return LLMResponse(tool_calls=[ToolCall(id=call_id, name=FINDINGS_TOOL_NAME, arguments={"constats": constats})])


GOOD = {"type": "bon", "texte": "Trésorerie positive", "source": "bilan, actif"}
ACTION = {"type": "action", "texte": "Relancer les clients", "source": "bilan, créances", "chiffre": "90 j"}


# --- run ------------------------------------------------------------------------------


@pytest.mark.integration
def test_run_sends_system_prompt_then_task_and_returns_the_final_text():
    llm = FakeLLMProvider(replies=[LLMResponse(text="Analyse terminée")])
    answer = make_agent(llm).run("Analyse ce bilan", RunState())
    assert answer == "Analyse terminée"
    assert llm.calls[0]["messages"] == [
        {"role": "system", "content": "Tu analyses un bilan."},
        {"role": "user", "content": "Analyse ce bilan"},
    ]


@pytest.mark.integration
def test_run_appends_its_trace_to_the_state():
    llm = FakeLLMProvider(replies=[
        LLMResponse(tool_calls=[ToolCall(id="1", name="lire_chiffre_affaires", arguments={"annee": "N"})]),
        LLMResponse(text="fin"),
    ])
    state = RunState()
    make_agent(llm, revenue_tool()).run("x", state)
    assert [(s.agent, s.tool, s.event) for s in state.trace] == [("bilan", "lire_chiffre_affaires", "ok")]


@pytest.mark.integration
def test_run_returns_an_incomplete_message_at_max_turns():
    llm = FakeLLMProvider(replies=[
        LLMResponse(tool_calls=[ToolCall(id="1", name="lire_chiffre_affaires", arguments={"annee": "N"})])
    ])
    answer = make_agent(llm, revenue_tool()).run("x", RunState())
    assert len(llm.calls) == 6
    assert "incomplète" in answer


# --- reserved findings tool ---------------------------------------------------------------


@pytest.mark.integration
def test_findings_tool_is_exposed_automatically_with_the_user_tools():
    llm = FakeLLMProvider(replies=[LLMResponse(text="fin")])
    make_agent(llm, revenue_tool()).run("x", RunState())
    names = [schema["name"] for schema in llm.calls[0]["tools"]]
    assert sorted(names) == sorted(["lire_chiffre_affaires", FINDINGS_TOOL_NAME])


@pytest.mark.integration
def test_findings_tool_is_not_added_to_the_user_registry():
    registry = ToolRegistry()
    registry.register(revenue_tool())
    agent = Agent(name="bilan", system_prompt="p", registry=registry, llm=FakeLLMProvider(replies=["fin"]))
    agent.run("x", RunState())
    assert registry.names() == ["lire_chiffre_affaires"]


@pytest.mark.integration
def test_recorded_findings_carry_the_agent_name():
    llm = FakeLLMProvider(replies=[findings_call([GOOD, ACTION]), LLMResponse(text="fin")])
    state = RunState()
    make_agent(llm, name="benchmark").run("x", state)

    assert all(isinstance(f, Finding) for f in state.findings)
    assert [(f.type, f.texte, f.agent) for f in state.findings] == [
        ("bon", "Trésorerie positive", "benchmark"),
        ("action", "Relancer les clients", "benchmark"),
    ]
    assert state.findings[1].chiffre == "90 j"


@pytest.mark.integration
@pytest.mark.parametrize(
    "bad",
    [
        {"type": "neutre", "texte": "t", "source": "s"},
        {"type": "bon", "texte": "", "source": "s"},
        {"type": "bon", "texte": "t"},
        {"type": "bon", "texte": "t", "source": "s", "agent": "usurpé"},
    ],
    ids=["bad-type", "empty-text", "missing-source", "agent-field"],
)
def test_findings_are_all_or_nothing(bad):
    llm = FakeLLMProvider(replies=[findings_call([GOOD, bad]), LLMResponse(text="fin")])
    state = RunState()
    make_agent(llm).run("x", state)

    assert state.findings == []
    content = next(m for m in llm.calls[1]["messages"] if m["role"] == "tool")["content"]
    assert "erreur" in content.lower()


@pytest.mark.integration
def test_findings_from_several_agents_accumulate_in_the_same_state():
    state = RunState()
    make_agent(FakeLLMProvider(replies=[findings_call([GOOD]), "fin"]), name="bilan").run("x", state)
    make_agent(FakeLLMProvider(replies=[findings_call([ACTION]), "fin"]), name="interne").run("x", state)
    assert [f.agent for f in state.findings] == ["bilan", "interne"]


@pytest.mark.unit
def test_a_user_tool_cannot_take_the_reserved_name():
    reserved = Tool(name=FINDINGS_TOOL_NAME, description="pirate", func=lambda: None)
    with pytest.raises(ValueError):
        make_agent(FakeLLMProvider(), reserved)


# --- pending actions, approve / reject --------------------------------------------------


def run_with_pending(sent):
    llm = FakeLLMProvider(replies=[
        LLMResponse(tool_calls=[ToolCall(id="p1", name="envoyer_rapport", arguments={"to": "dg@exemple.fr"})]),
        LLMResponse(text="En attente de ta validation"),
    ])
    state = RunState()
    make_agent(llm, send_tool(sent)).run("x", state)
    return state


@pytest.mark.integration
@pytest.mark.security
def test_pending_actions_are_kept_in_the_state_without_running():
    sent = []
    state = run_with_pending(sent)
    assert sent == []
    assert len(state.pending) == 1
    assert (state.pending[0].status, state.pending[0].agent) == ("en attente", "bilan")


@pytest.mark.integration
def test_approve_runs_the_action_returns_its_result_and_is_traced():
    sent = []
    state = run_with_pending(sent)
    result = approve(state, 0)

    assert sent == ["dg@exemple.fr"]
    assert result == "envoyé à dg@exemple.fr"
    assert state.pending[0].status == "approuvée"
    assert state.pending[0].result == result
    assert (state.trace[-1].event, state.trace[-1].tool) == ("approuvée", "envoyer_rapport")


@pytest.mark.integration
def test_reject_drops_the_action_and_is_traced():
    sent = []
    state = run_with_pending(sent)
    reject(state, 0)

    assert sent == []
    assert state.pending[0].status == "rejetée"
    assert (state.trace[-1].event, state.trace[-1].tool) == ("rejetée", "envoyer_rapport")


@pytest.mark.integration
def test_pending_list_is_never_emptied_so_indexes_stay_stable():
    state = run_with_pending([])
    approve(state, 0)
    assert len(state.pending) == 1


@pytest.mark.integration
@pytest.mark.security
@pytest.mark.parametrize("first, second", [(approve, approve), (approve, reject), (reject, approve), (reject, reject)])
def test_a_decision_cannot_be_taken_twice(first, second):
    sent = []
    state = run_with_pending(sent)
    first(state, 0)
    with pytest.raises(ApprovalNotPendingError):
        second(state, 0)
    assert len(sent) <= 1


@pytest.mark.unit
@pytest.mark.parametrize("decide", [approve, reject])
def test_deciding_an_unknown_index_is_an_error(decide):
    with pytest.raises(ApprovalNotPendingError):
        decide(RunState(), 0)
