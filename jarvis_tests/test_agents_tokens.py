"""Token budget, usage accounting and cut answers (finish_reason = length). No network."""

from types import SimpleNamespace

import pytest
from agents.agent import Agent, RunState
from agents.loop import AgentLoop
from agents.tools import Tool, ToolRegistry
from fakes import FakeLLMProvider
from providers.base import LLMResponse, ToolCall, Usage
from providers.groq_provider import AGENT_MAX_TOKENS, GroqLLMProvider
from services.params import DEFAULT_LIMITS, GenerationParams

USER = [{"role": "user", "content": "Analyse"}]


def groq_response(content, finish_reason):
    message = SimpleNamespace(role="assistant", content=content, tool_calls=None)
    choice = SimpleNamespace(message=message, finish_reason=finish_reason)
    return SimpleNamespace(choices=[choice], usage=SimpleNamespace(prompt_tokens=3, completion_tokens=4))


class FakeGroqClient:
    def __init__(self, response):
        self.response = response
        self.calls: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return self.response


def registry_with(*tools):
    registry = ToolRegistry()
    for tool in tools:
        registry.register(tool)
    return registry


READ = Tool(name="lire", description="Lit", func=lambda: {"valeur": 1})


# --- provider ---------------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize("reason", ["stop", "length", "tool_calls"])
def test_groq_finish_reason_is_read(reason):
    response = GroqLLMProvider(FakeGroqClient(groq_response("x", reason)), "m").complete(USER)
    assert response.finish_reason == reason


@pytest.mark.unit
def test_agent_max_tokens_is_above_the_old_default_and_inside_generation_params_limits():
    assert DEFAULT_LIMITS.default_max_tokens < AGENT_MAX_TOKENS <= DEFAULT_LIMITS.max_max_tokens
    assert GenerationParams.from_request({"max_tokens": AGENT_MAX_TOKENS}).max_tokens == AGENT_MAX_TOKENS


@pytest.mark.unit
def test_groq_provider_sends_agent_max_tokens_by_default():
    client = FakeGroqClient(groq_response("x", "stop"))
    GroqLLMProvider(client, "m").complete(USER)
    assert client.calls[0]["max_tokens"] == AGENT_MAX_TOKENS


# --- loop -----------------------------------------------------------------------------------------


@pytest.mark.unit
def test_a_cut_final_answer_is_flagged_not_treated_as_complete():
    llm = FakeLLMProvider(replies=[LLMResponse(text="Ce qui va bien : le", finish_reason="length")])
    result = AgentLoop(llm, registry_with()).run(USER)
    assert result.stop_reason == "length"
    assert result.text.startswith("Ce qui va bien : le")
    assert "coupée" in result.text


@pytest.mark.unit
def test_a_normal_final_answer_is_complete():
    llm = FakeLLMProvider(replies=[LLMResponse(text="fin", finish_reason="stop")])
    result = AgentLoop(llm, registry_with()).run(USER)
    assert (result.text, result.stop_reason) == ("fin", "final")


# --- RunState accounting ------------------------------------------------------------------------------


@pytest.mark.integration
def test_agent_adds_its_tokens_and_calls_to_the_state():
    llm = FakeLLMProvider(replies=[
        LLMResponse(tool_calls=[ToolCall(id="1", name="lire")], usage=Usage(10, 2)),
        LLMResponse(text="fin", usage=Usage(20, 3)),
    ])
    state = RunState(usage=Usage(100, 10), llm_calls=1)
    Agent("bilan", "p", registry_with(READ), llm).run("x", state)
    assert (state.usage.prompt_tokens, state.usage.completion_tokens, state.llm_calls) == (130, 15, 3)


@pytest.mark.integration
def test_agent_keeps_tokens_and_trace_when_the_provider_fails_mid_run():
    class FailsSecondTime(FakeLLMProvider):
        def complete(self, messages, params=None, tools=None):
            if self.calls:
                self.calls.append({})
                raise RuntimeError("panne")
            return super().complete(messages, params, tools)

    llm = FailsSecondTime(replies=[LLMResponse(tool_calls=[ToolCall(id="1", name="lire")], usage=Usage(10, 2))])
    state = RunState()
    with pytest.raises(RuntimeError):
        Agent("bilan", "p", registry_with(READ), llm).run("x", state)
    assert (state.usage.total_tokens, state.llm_calls) == (12, 1)
    assert [(s.agent, s.tool) for s in state.trace] == [("bilan", "lire")]


@pytest.mark.integration
@pytest.mark.parametrize("last", [
    LLMResponse(tool_calls=[ToolCall(id="1", name="lire")]),       # max turns
    LLMResponse(text="coupé", finish_reason="length"),              # cut answer
], ids=["max_turns", "length"])
def test_an_unfinished_agent_marks_the_state_incomplete(last):
    state = RunState()
    Agent("bilan", "p", registry_with(READ), FakeLLMProvider(replies=[last]), max_turns=2).run("x", state)
    assert state.incomplete is True


@pytest.mark.integration
def test_a_finished_agent_leaves_the_state_complete():
    state = RunState()
    Agent("bilan", "p", registry_with(), FakeLLMProvider(replies=[LLMResponse(text="fin")])).run("x", state)
    assert state.incomplete is False
