"""JAR-02: request budget and max_tokens depending on the provider (Groq values unchanged)."""

import logging

import pytest
from agents.agent import RunState
from agents.loop import (
    FINAL_MAX_TOKENS,
    PROVIDER_BUDGET,
    REQUEST_TOKEN_LIMIT,
    AgentLoop,
)
from agents.orchestrator import AgentTool, validate_spec
from agents.specialists import benchmark, interne
from agents.tools import Tool, ToolRegistry
from fakes import FakeLLMProvider
from providers.base import LLMResponse, ToolCall, Usage
from services.params import GenerationParams


def together_like(replies=None):
    """A fake provider with the settings of a Together role provider."""
    llm = FakeLLMProvider(replies or ["Fin."])
    llm.params = GenerationParams.from_request({"max_tokens": 4096})
    llm.final_max_tokens = 2048
    llm.request_token_limit = 32000
    llm.overrides_spec_max_tokens = True
    return llm


@pytest.mark.unit
def test_the_budgeted_specialists_take_the_provider_limit():
    assert interne.SPEC["budget_tokens"] == PROVIDER_BUDGET
    assert benchmark.SPEC["budget_tokens"] == PROVIDER_BUDGET
    validate_spec(interne.SPEC)
    validate_spec(benchmark.SPEC)


@pytest.mark.unit
def test_an_unknown_budget_word_is_refused():
    spec = {**interne.SPEC, "budget_tokens": "illimité"}
    with pytest.raises(ValueError, match="budget_tokens"):
        validate_spec(spec)


@pytest.mark.unit
def test_together_limits_replace_the_groq_ones():
    tool = AgentTool(interne.SPEC, together_like(), RunState())
    assert tool._token_budget() == 32000
    assert tool._max_tokens() is None   # the research role's 4096, not the SPEC's 1500


@pytest.mark.unit
def test_groq_and_fakes_keep_7000_and_the_spec_max_tokens():
    tool = AgentTool(interne.SPEC, FakeLLMProvider(), RunState())
    assert tool._token_budget() == REQUEST_TOKEN_LIMIT == 7000
    assert tool._max_tokens() == interne.INTERNE_MAX_TOKENS
    assert AgentTool(benchmark.SPEC, FakeLLMProvider(), RunState())._max_tokens() == 1000


@pytest.mark.unit
def test_a_fixed_integer_budget_is_kept_whatever_the_provider():
    spec = {**interne.SPEC, "budget_tokens": 5000}
    assert AgentTool(spec, together_like(), RunState())._token_budget() == 5000


def big_tool() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(Tool("lire", "lit", {"type": "object", "properties": {}}, lambda: "x" * 3900))
    registry.register(Tool("finir", "enregistre", {"type": "object", "properties": {}}, lambda: "ok"))
    return registry


def call(name, call_id):
    return LLMResponse(tool_calls=[ToolCall(call_id, name, {})], usage=Usage(0, 0), finish_reason="tool_calls")


@pytest.mark.integration
def test_the_final_call_uses_the_provider_final_max_tokens(caplog):
    llm = together_like([call("lire", "c1"), call("lire", "c2"), call("finir", "c3")])
    with caplog.at_level(logging.INFO, logger="agents.loop"):
        AgentLoop(llm, big_tool(), token_budget=5000, finalize_tools=["finir"],
                  stop_after_tools=["finir"]).run([{"role": "user", "content": "go"}])
    finals = [c["params"] for c in llm.calls if c["params"] is not None]
    assert finals and all(p.max_tokens == 2048 for p in finals)
    assert "max_tokens=4096" in caplog.text   # the forecast of the normal calls uses the role value


@pytest.mark.integration
def test_without_provider_value_the_final_call_keeps_900():
    llm = FakeLLMProvider([call("lire", "c1"), call("lire", "c2"), call("finir", "c3")])
    AgentLoop(llm, big_tool(), token_budget=5000, finalize_tools=["finir"],
              stop_after_tools=["finir"]).run([{"role": "user", "content": "go"}])
    finals = [c["params"] for c in llm.calls if c["params"] is not None]
    assert finals and all(p.max_tokens == FINAL_MAX_TOKENS == 900 for p in finals)
