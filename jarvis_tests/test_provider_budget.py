"""JAR-02: request budget and max_tokens depending on the provider (Groq values unchanged).

QUA-09: on Together the last answer of an agent has as much room as the others.
"""

import logging

import config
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
from providers import factory
from providers.base import LLMResponse, ToolCall, Usage
from providers.openai_format import parse_arguments
from services.params import GenerationParams


def together_like(replies=None):
    """A fake provider with the settings of a Together role provider, but another limit for its last call: to tell them apart."""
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


# --- QUA-09: the last answer of an agent ----------------------------------------------------------------

LAST_ANSWER = 2405   # tokens measured for a last answer of the Interne agent, in a real analysis of 2026-12-28


class RealSize(FakeLLMProvider):
    """Its last answer, the findings, needs ``LAST_ANSWER`` tokens: with less room its JSON stops in the middle."""

    def complete(self, messages, params=None, tools=None):
        response = super().complete(messages, params, tools)
        if params is None or params.max_tokens >= LAST_ANSWER:   # params: only the last call has its own
            return response
        cut = ToolCall("c8", "finir", *parse_arguments('{"constats": [{"texte": "La marge brute recule'))
        return LLMResponse(tool_calls=[cut], usage=Usage(0, params.max_tokens), finish_reason="length")


def eight_turns(monkeypatch, prompt_tokens=0, **settings):
    """An agent that reads at every turn and records at the 8th, with the settings of config.py on Together."""
    for name in ("LLM_MAX_TOKENS_FINAL", "LLM_MAX_TOKENS_RECHERCHE", "TOGETHER_REQUEST_TOKEN_LIMIT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("TOGETHER_API_KEY", "test-key-not-real")
    for name, value in settings.items():
        monkeypatch.setenv(name, value)
    real = factory.build_together_llm("recherche")
    tools = big_tool()
    tools.register(Tool("page", "lit une page", {"type": "object", "properties": {"n": {"type": "integer"}}},
                        lambda n: "x" * 3900))
    replies = [LLMResponse(tool_calls=[ToolCall(f"c{n}", "page", {"n": n})], usage=Usage(0, 0), finish_reason="tool_calls")
               for n in range(1, 8)]
    replies[6].usage.prompt_tokens = prompt_tokens               # what the provider counted at the 7th turn
    llm = RealSize([*replies, call("finir", "c8")])
    llm.params, llm.final_max_tokens = real.params, real.final_max_tokens
    result = AgentLoop(llm, tools, max_turns=8, token_budget=real.request_token_limit, finalize_tools=["finir"],
                       stop_after_tools=["finir"]).run([{"role": "user", "content": "go"}])
    return result, llm.calls


@pytest.mark.integration
def test_the_last_answer_measured_on_a_real_analysis_is_not_cut(monkeypatch):
    result, calls = eight_turns(monkeypatch)
    assert result.complete, result.stop_reason
    assert [sent["params"] and sent["params"].max_tokens for sent in calls] == [None] * 7 + [4096]


@pytest.mark.integration
def test_the_variable_still_decides_and_2048_would_cut_it(monkeypatch):
    result, calls = eight_turns(monkeypatch, LLM_MAX_TOKENS_FINAL="2048")
    assert calls[-1]["params"].max_tokens == 2048
    assert (result.complete, result.truncated, result.stop_reason) == (False, True, "max_turns")
    assert result.trace[-1].error_code == "ARGUMENTS_UNREADABLE"


@pytest.mark.unit
def test_the_last_answer_never_takes_more_room_than_the_ones_before_it(monkeypatch):
    """So the last turn, which sends fewer tools, is not what makes a request pass its limit."""
    for role in config.MAX_TOKENS_ROLES:
        monkeypatch.delenv(f"LLM_MAX_TOKENS_{role.upper()}", raising=False)
    for provider in config.PROVIDERS:
        before = [config.max_tokens_for(role, provider) for role in ("agents", "recherche")]
        assert config.max_tokens_for("final", provider) <= min(before)


@pytest.mark.integration
@pytest.mark.parametrize(("prompt_tokens", "kept"), [(26_500, 7), (28_500, 1)])
def test_a_very_long_history_is_cut_before_the_last_call_and_the_call_is_sent(monkeypatch, caplog, prompt_tokens, kept):
    """32 000 tokens for a request: 27 904 for the prompt of the last one (29 952 with 2 048). Over it the old results
    are cut first: the agent still records, from what it wrote and from its last results."""
    with caplog.at_level(logging.INFO, logger="agents.loop"):
        result, calls = eight_turns(monkeypatch, prompt_tokens)
    results = [message["content"] for message in calls[-1]["messages"] if message["role"] == "tool"]
    assert len(results) == 7 and sum(len(content) > 3000 for content in results) == kept
    assert result.complete and calls[-1]["params"].max_tokens == 4096
    forecast = int(caplog.text.rsplit("turn=8 forecast=", 1)[1].split()[0])
    assert forecast <= config.DEFAULT_TOGETHER_REQUEST_TOKEN_LIMIT
