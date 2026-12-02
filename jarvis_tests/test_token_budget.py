"""MVP-20: request budget of a specialist (Groq 413 « Request too large »). No network.

Rule (step 2, after a live analysis): before every call the loop forecasts
prompt + max_tokens. Over the budget (``REQUEST_TOKEN_LIMIT`` = 7000 for the
Interne), the old tool results are truncated, then the agent only gets
``enregistrer_constats`` with ``max_tokens`` 900, so its findings are never lost.
The forecast itself is tested in ``test_request_forecast.py``.

Step 2 rewrote, with the user's agreement, the tests of step 1 that pinned the
old rule (5000 on the character estimate alone, final mode without truncation).
"""

import json

import pytest
from agents.agent import FINDINGS_TOOL_NAME, Agent, RunState
from agents.loop import (
    BUDGET_NOTICE,
    CHARS_PER_TOKEN,
    EVENT_BLOCKED,
    FALLBACK_MAX_TOKENS,
    FINAL_MAX_TOKENS,
    PROVIDER_BUDGET,
    REQUEST_TOKEN_LIMIT,
    STOP_BUDGET,
    AgentLoop,
    estimate_tokens,
)
from agents.orchestrator import (
    CALL_LIMITS_KEY,
    MAX_TOKENS_KEY,
    TOKEN_BUDGET_KEY,
    AgentTool,
    validate_spec,
)
from agents.specialists import interne
from agents.tools import Tool, ToolRegistry
from fakes import FakeLLMProvider
from providers.base import LLMResponse, ToolCall, Usage
from providers.groq_provider import AGENT_MAX_TOKENS
from test_agents_orchestrator import RoutedFakeLLM, record, spec

# Fake replies report prompt_tokens=100: from the 2nd call the forecast is
# 100 + 10 + new messages + max_tokens (4096 for a provider without params).
BUDGET = 5000
FINDING = {
    "type": "mauvais",
    "texte": "Restauval pèse 38 % du CA.",
    "source": "data/internal/crm_clients.csv, CL-001",
    "chiffre": "38 %",
}


def calls(*items: tuple[str, dict]) -> LLMResponse:
    """One model answer asking for several tools."""
    return LLMResponse(
        tool_calls=[ToolCall(id=f"c{i}", name=name, arguments=args) for i, (name, args) in enumerate(items)],
        usage=Usage(prompt_tokens=100, completion_tokens=10),
    )


def big_tool(chars: int = 3000) -> Tool:
    return Tool(name="lire", description="Lit", func=lambda: {"texte": "x" * chars})


FINISH = Tool(name="finir", description="Finit", func=lambda: "ok")


def registry_with(*tools: Tool) -> ToolRegistry:
    registry = ToolRegistry()
    for tool in tools:
        registry.register(tool)
    return registry


def tool_names(call: dict) -> list[str]:
    return [schema["name"] for schema in call["tools"] or []]


def max_tokens_of(call: dict) -> int:
    return call["params"].max_tokens if call["params"] is not None else FALLBACK_MAX_TOKENS


# --- estimate (unchanged since step 1) -----------------------------------------------------


@pytest.mark.unit
def test_estimate_is_the_json_size_divided_by_three_rounded_up():
    messages = [{"role": "user", "content": "a" * 100}]
    size = len(json.dumps([{"role": "user", "content": "a" * 100}], ensure_ascii=False))
    assert CHARS_PER_TOKEN == 3
    assert estimate_tokens(messages, None) == -(-size // 3)


@pytest.mark.unit
def test_estimate_counts_tool_schemas_tool_calls_and_tool_results():
    base = [{"role": "user", "content": "x"}]
    schema = [{"name": "lire", "description": "Lit" * 50, "parameters": {"type": "object"}}]
    call = {"role": "assistant", "content": "", "tool_calls": [ToolCall("1", "lire", {"q": "y" * 90})]}
    result = {"role": "tool", "tool_call_id": "1", "name": "lire", "content": "z" * 300}
    assert estimate_tokens(base, schema) > estimate_tokens(base, None)
    assert estimate_tokens([*base, call], None) > estimate_tokens(base, None) + 30
    assert estimate_tokens([*base, result], None) > estimate_tokens(base, None) + 100


# --- constants -----------------------------------------------------------------------------


@pytest.mark.unit
def test_limit_is_1000_under_the_8000_tokens_per_minute_of_groq():
    assert REQUEST_TOKEN_LIMIT == 7000
    assert FINAL_MAX_TOKENS == 900
    assert FALLBACK_MAX_TOKENS == AGENT_MAX_TOKENS


# --- loop ----------------------------------------------------------------------------------


@pytest.mark.unit
def test_without_budget_the_loop_never_restricts_the_tools():
    llm = FakeLLMProvider(replies=[calls(("lire", {})), calls(("lire", {})), LLMResponse(text="fin")])
    AgentLoop(llm, registry_with(big_tool(30000), FINISH), finalize_tools=["finir"]).run(
        [{"role": "user", "content": "go"}]
    )
    assert all(tool_names(call) == ["lire", "finir"] for call in llm.calls)
    assert all(call["params"] is None for call in llm.calls)  # provider settings untouched


@pytest.mark.unit
def test_over_budget_the_next_call_only_offers_the_finalize_tools_with_900_tokens_and_a_notice():
    llm = FakeLLMProvider(replies=[calls(("lire", {})), LLMResponse(text="fin")])
    loop = AgentLoop(llm, registry_with(big_tool(4000), FINISH), token_budget=BUDGET, finalize_tools=["finir"])
    loop.run([{"role": "user", "content": "go"}])

    assert tool_names(llm.calls[0]) == ["lire", "finir"]
    assert tool_names(llm.calls[1]) == ["finir"]
    assert max_tokens_of(llm.calls[1]) == FINAL_MAX_TOKENS
    assert llm.calls[1]["messages"][-1] == {"role": "user", "content": BUDGET_NOTICE}


@pytest.mark.unit
def test_under_budget_nothing_changes():
    llm = FakeLLMProvider(replies=[calls(("lire", {})), LLMResponse(text="fin")])
    AgentLoop(llm, registry_with(big_tool(100), FINISH), token_budget=BUDGET, finalize_tools=["finir"]).run(
        [{"role": "user", "content": "go"}]
    )
    assert all(tool_names(call) == ["lire", "finir"] for call in llm.calls)
    assert all(BUDGET_NOTICE not in str(call["messages"]) for call in llm.calls)


@pytest.mark.unit
def test_once_over_budget_a_read_tool_is_refused_and_the_notice_is_sent_once():
    executed = []
    reader = Tool(name="lire", description="Lit", func=lambda: executed.append(1) or {"texte": "x" * 4000})
    llm = FakeLLMProvider(replies=[calls(("lire", {})), calls(("lire", {})), LLMResponse(text="fin")])
    result = AgentLoop(llm, registry_with(reader, FINISH), token_budget=BUDGET, finalize_tools=["finir"]).run(
        [{"role": "user", "content": "go"}]
    )

    assert executed == [1]  # the second read is never run
    assert [step.event for step in result.trace] == ["ok", EVENT_BLOCKED]
    assert "budget" in llm.calls[2]["messages"][-1]["content"]
    assert tool_names(llm.calls[2]) == ["finir"]
    assert str(llm.calls[2]["messages"]).count(BUDGET_NOTICE) == 1


# --- agent ---------------------------------------------------------------------------------


@pytest.mark.unit
def test_agent_over_budget_still_records_its_findings():
    llm = FakeLLMProvider(replies=[calls(("lire", {})), record(FINDING)])
    state = RunState()
    agent = Agent("interne", "p", registry_with(big_tool(4000)), llm, token_budget=BUDGET)
    result = agent.run_result("x", state)

    assert tool_names(llm.calls[1]) == [FINDINGS_TOOL_NAME]
    assert max_tokens_of(llm.calls[1]) == FINAL_MAX_TOKENS
    assert [f.texte for f in state.findings] == [FINDING["texte"]]
    assert result.complete


@pytest.mark.unit
def test_agent_without_findings_tool_stops_instead_of_sending_an_oversized_request():
    llm = FakeLLMProvider(replies=[calls(("lire", {})), LLMResponse(text="fin")])
    state = RunState()
    agent = Agent("orchestrateur", "p", registry_with(big_tool(4000)), llm, record_findings=False,
                  token_budget=BUDGET)
    result = agent.run_result("x", state)

    assert len(llm.calls) == 1  # the oversized 2nd request is never sent
    assert result.stop_reason == STOP_BUDGET
    assert state.incomplete is True


# --- SPEC ----------------------------------------------------------------------------------


@pytest.mark.unit
def test_interne_uses_the_request_limit_1500_tokens_and_6_calculations_per_answer():
    assert interne.SPEC[TOKEN_BUDGET_KEY] == PROVIDER_BUDGET   # JAR-02: limit of the provider
    assert interne.SPEC[MAX_TOKENS_KEY] == 1500
    assert interne.SPEC[CALL_LIMITS_KEY] == {"calculer": 6}
    validate_spec(interne.SPEC)


@pytest.mark.unit
@pytest.mark.parametrize("value", [0, -1, True, "5000", 12.5])
def test_budget_must_be_a_positive_integer(value):
    with pytest.raises(ValueError, match=TOKEN_BUDGET_KEY):
        validate_spec({**spec("x"), TOKEN_BUDGET_KEY: value})


@pytest.mark.unit
@pytest.mark.parametrize("value", [0, 4097, True, "1500"])
def test_max_tokens_must_be_between_1_and_4096(value):
    with pytest.raises(ValueError, match=MAX_TOKENS_KEY):
        validate_spec({**spec("x"), MAX_TOKENS_KEY: value})


@pytest.mark.unit
@pytest.mark.parametrize("value", [6, [], {"calculer": 0}, {"calculer": True}, {"": 2}])
def test_call_limits_must_map_tool_names_to_positive_integers(value):
    with pytest.raises(ValueError, match=CALL_LIMITS_KEY):
        validate_spec({**spec("x"), CALL_LIMITS_KEY: value})


class ParamsRecordingLLM(RoutedFakeLLM):
    """RoutedFakeLLM that also records the settings of every call."""

    def complete(self, messages, params=None, tools=None):
        response = super().complete(messages, params, tools)
        self.calls[-1]["params"] = params
        return response


@pytest.mark.unit
def test_agent_tool_passes_the_spec_budget_max_tokens_and_limits_to_the_agent():
    # with max_tokens 1000 the 2nd request forecasts about 2400: over this budget of 2000
    s = {**spec("x", [big_tool(4000)]), TOKEN_BUDGET_KEY: 2000, MAX_TOKENS_KEY: 1000,
         CALL_LIMITS_KEY: {"lire": 1}}
    llm = ParamsRecordingLLM([s], orchestrator=[LLMResponse(text="o")],
                             x=[calls(("lire", {}), ("lire", {})), record(FINDING)])
    state = RunState()
    AgentTool(s, llm, state).execute({"mission": "m"})

    first, second = llm.calls_of("x")
    assert first["params"].max_tokens == 1000
    assert tool_names(second) == [FINDINGS_TOOL_NAME]
    assert [step.event for step in state.trace if step.tool == "lire"] == ["ok", EVENT_BLOCKED]
