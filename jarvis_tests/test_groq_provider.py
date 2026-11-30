"""GroqLLMProvider: Groq format conversion, tool_use_failed retry. Fake client, no network."""

import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import groq
import httpx
import pytest
from agents.loop import AgentLoop
from agents.tools import Tool, ToolRegistry
from providers.base import ToolCall
from providers.groq_provider import GroqLLMProvider
from services.params import GenerationParams

SCHEMA = {
    "name": "lire",
    "description": "Lit une valeur",
    "parameters": {"type": "object", "properties": {"x": {"type": "integer"}}},
}


def groq_call(call_id, name, arguments):
    return SimpleNamespace(id=call_id, type="function", function=SimpleNamespace(name=name, arguments=arguments))


def groq_response(content=None, tool_calls=None):
    message = SimpleNamespace(role="assistant", content=content, tool_calls=tool_calls)
    usage = SimpleNamespace(prompt_tokens=12, completion_tokens=7)
    return SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=usage)


class FakeGroqClient:
    """Mimics client.chat.completions.create(...). Items are responses or exceptions."""

    def __init__(self, *items):
        self.items = list(items)
        self.calls: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        self.calls.append(kwargs)
        item = self.items.pop(0) if len(self.items) > 1 else self.items[0]
        if isinstance(item, Exception):
            raise item
        return item


def api_error(status, code):
    request = httpx.Request("POST", "https://example.invalid/chat")
    response = httpx.Response(status, request=request)
    body = {"error": {"message": "erreur", "type": "invalid_request_error", "code": code}}
    error_class = {400: groq.BadRequestError, 429: groq.RateLimitError}[status]
    return error_class("erreur", response=response, body=body)


USER = [{"role": "user", "content": "Bonjour"}]


# --- request ---------------------------------------------------------------------------


@pytest.mark.unit
def test_complete_sends_model_messages_and_tools_in_groq_format():
    client = FakeGroqClient(groq_response(content="Salut"))
    GroqLLMProvider(client, "model-x").complete(USER, tools=[SCHEMA])
    sent = client.calls[0]
    assert sent["model"] == "model-x"
    assert sent["messages"] == USER
    assert sent["tools"] == [{"type": "function", "function": SCHEMA}]


@pytest.mark.unit
def test_no_tools_key_is_sent_when_there_are_no_tools():
    client = FakeGroqClient(groq_response(content="Salut"))
    GroqLLMProvider(client, "model-x").complete(USER)
    assert "tools" not in client.calls[0]


@pytest.mark.unit
def test_max_tokens_is_always_sent_explicitly():
    client = FakeGroqClient(groq_response(content="Salut"))
    provider = GroqLLMProvider(client, "model-x")
    provider.complete(USER)
    provider.complete(USER, params=GenerationParams(temperature=0.2, max_tokens=300))
    assert "max_tokens" in client.calls[0]
    assert (client.calls[1]["temperature"], client.calls[1]["max_tokens"]) == (0.2, 300)


# --- response ----------------------------------------------------------------------------


@pytest.mark.unit
def test_text_answer_and_usage_are_read():
    client = FakeGroqClient(groq_response(content="Salut"))
    response = GroqLLMProvider(client, "m").complete(USER)
    assert response.text == "Salut"
    assert response.tool_calls == []
    assert (response.usage.prompt_tokens, response.usage.completion_tokens) == (12, 7)


@pytest.mark.unit
def test_tool_calls_are_parsed_into_dicts():
    client = FakeGroqClient(groq_response(tool_calls=[
        groq_call("a", "lire", '{"x": 1}'),
        groq_call("b", "lire", '{"x": 2}'),
    ]))
    response = GroqLLMProvider(client, "m").complete(USER, tools=[SCHEMA])
    assert response.text == ""
    assert response.tool_calls == [ToolCall("a", "lire", {"x": 1}), ToolCall("b", "lire", {"x": 2})]


@pytest.mark.unit
@pytest.mark.parametrize("raw", ['{"x": ', "[1, 2]", "nul"], ids=["broken", "not-an-object", "not-json"])
def test_bad_json_arguments_are_flagged_not_raised(raw):
    client = FakeGroqClient(groq_response(tool_calls=[groq_call("a", "lire", raw)]))
    call = GroqLLMProvider(client, "m").complete(USER, tools=[SCHEMA]).tool_calls[0]
    assert call.arguments == {}
    assert call.arguments_error != ""


@pytest.mark.unit
def test_empty_arguments_mean_no_arguments():
    client = FakeGroqClient(groq_response(tool_calls=[groq_call("a", "lire", "")]))
    call = GroqLLMProvider(client, "m").complete(USER, tools=[SCHEMA]).tool_calls[0]
    assert (call.arguments, call.arguments_error) == ({}, "")


# --- history conversion ------------------------------------------------------------------


@pytest.mark.unit
def test_history_with_several_tool_calls_is_converted_to_groq_format():
    history = [
        {"role": "system", "content": "Tu es un analyste."},
        {"role": "user", "content": "Analyse"},
        {"role": "assistant", "content": "", "tool_calls": [
            ToolCall("a", "lire", {"x": 1}),
            ToolCall("b", "lire", {"x": 2}),
        ]},
        {"role": "tool", "tool_call_id": "a", "name": "lire", "content": "10"},
        {"role": "tool", "tool_call_id": "b", "name": "lire", "content": "20"},
        {"role": "assistant", "content": "Terminé"},
    ]
    converted = GroqLLMProvider(FakeGroqClient(groq_response()), "m").to_groq_messages(history)

    assert converted[:2] == history[:2]
    assistant = converted[2]
    assert assistant["role"] == "assistant"
    assert [c["id"] for c in assistant["tool_calls"]] == ["a", "b"]
    assert all(c["type"] == "function" for c in assistant["tool_calls"])
    assert [c["function"]["name"] for c in assistant["tool_calls"]] == ["lire", "lire"]
    assert [json.loads(c["function"]["arguments"]) for c in assistant["tool_calls"]] == [{"x": 1}, {"x": 2}]
    assert converted[3] == {"role": "tool", "tool_call_id": "a", "content": "10"}
    assert converted[4] == {"role": "tool", "tool_call_id": "b", "content": "20"}
    assert converted[5] == {"role": "assistant", "content": "Terminé"}


@pytest.mark.integration
def test_round_trip_through_the_loop_with_two_calls_in_one_response():
    client = FakeGroqClient(
        groq_response(tool_calls=[groq_call("a", "lire", '{"x": 1}'), groq_call("b", "lire", '{"x": 2}')]),
        groq_response(content="Total : 30"),
    )
    registry = ToolRegistry()
    registry.register(Tool(**{k: SCHEMA[k] for k in ("name", "description", "parameters")}, func=lambda x: x * 10))
    result = AgentLoop(llm=GroqLLMProvider(client, "m"), registry=registry).run(list(USER))

    assert result.text == "Total : 30"
    second = client.calls[1]["messages"]
    assert [m["role"] for m in second] == ["user", "assistant", "tool", "tool"]
    assert [c["id"] for c in second[1]["tool_calls"]] == ["a", "b"]
    assert [(m["tool_call_id"], m["content"]) for m in second[2:]] == [("a", "10"), ("b", "20")]


# --- errors ---------------------------------------------------------------------------------


@pytest.mark.unit
def test_tool_use_failed_is_retried_once():
    client = FakeGroqClient(api_error(400, "tool_use_failed"), groq_response(content="ok"))
    assert GroqLLMProvider(client, "m").complete(USER, tools=[SCHEMA]).text == "ok"
    assert len(client.calls) == 2


@pytest.mark.unit
def test_tool_use_failed_twice_is_raised_to_the_caller():
    client = FakeGroqClient(api_error(400, "tool_use_failed"))
    with pytest.raises(groq.BadRequestError):
        GroqLLMProvider(client, "m").complete(USER, tools=[SCHEMA])
    assert len(client.calls) == 2


@pytest.mark.unit
@pytest.mark.parametrize("error", [api_error(400, "invalid_request"), api_error(429, "rate_limit_exceeded")])
def test_other_api_errors_are_raised_raw_without_retry(error):
    client = FakeGroqClient(error)
    with pytest.raises(type(error)):
        GroqLLMProvider(client, "m").complete(USER, tools=[SCHEMA])
    assert len(client.calls) == 1


# --- import without keys ----------------------------------------------------------------------


@pytest.mark.unit
def test_packages_import_without_any_api_key():
    backend = Path(__file__).resolve().parents[1] / "backend"
    env = {k: v for k, v in os.environ.items() if k not in {"GROQ_KEY", "TOGETHER_API_KEY", "GROQ_API_KEY"}}
    code = "import agents.agent, agents.loop, agents.tools, agents.findings, agents.approval, providers.groq_provider"
    completed = subprocess.run(
        [sys.executable, "-c", code], check=False, cwd=backend, env=env, capture_output=True, text=True
    )
    assert completed.returncode == 0, completed.stderr
