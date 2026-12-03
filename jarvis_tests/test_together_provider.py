"""JAR-02: Together provider (backend/providers/together_provider.py) on a fake stream in memory.

No network: every test injects a fake transport; ``http.client`` is blocked by conftest.
"""

import json
import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest
from agents.loop import AgentLoop
from agents.tools import Tool, ToolRegistry
from providers.errors import (
    KIND_CONTEXT_LENGTH,
    KIND_STREAMING_REQUIRED,
    ProviderConnectionError,
    ProviderHTTPError,
    ProviderStreamError,
    ProviderTimeout,
)
from providers.together_provider import (
    StreamTimeouts,
    TogetherLLMProvider,
    http_transport,
)
from services.params import GenerationParams

SECRET = "tgp_v1_should_never_leak_42"
USER = [{"role": "user", "content": "Bonjour"}]
LOGGER = "providers.together_provider"


# --- fakes -------------------------------------------------------------------------------------


def sse(*chunks, done=True) -> list[bytes]:
    lines = [b": keep-alive\n"]
    for chunk in chunks:
        lines += [f"data: {json.dumps(chunk)}\n".encode(), b"\n"]
    if done:
        lines.append(b"data: [DONE]\n")
    return lines


def text(content, finish=None):
    return {"choices": [{"index": 0, "delta": {"content": content}, "finish_reason": finish}]}


def finish(reason="stop"):
    return {"choices": [{"index": 0, "delta": {}, "finish_reason": reason}]}


def usage(prompt=12, completion=3):
    return {"choices": [], "usage": {"prompt_tokens": prompt, "completion_tokens": completion}}


def tool(index, call_id=None, name=None, arguments=""):
    delta = {"index": index, "function": {"arguments": arguments}}
    if call_id:
        delta["id"] = call_id
        delta["type"] = "function"
    if name:
        delta["function"]["name"] = name
    return {"choices": [{"index": 0, "delta": {"tool_calls": [delta]}, "finish_reason": None}]}


def reasoning(field_name, content):
    return {"choices": [{"index": 0, "delta": {field_name: content}, "finish_reason": None}]}


class FakeStream:
    def __init__(self, status=200, lines=(), body=b"", headers=None, error_at=None, error=None):
        self.status = status
        self.lines = list(lines)
        self.body = body
        self.headers = headers or {}
        self.error_at, self.error = error_at, error
        self.closed = False

    def __iter__(self):
        for index, line in enumerate(self.lines):
            if index == self.error_at:
                raise self.error
            yield line
        if self.error_at is not None and self.error_at >= len(self.lines):
            raise self.error

    def read(self, _amount):
        return self.body

    def close(self):
        self.closed = True


class FakeTransport:
    """Returns the given outcomes in order (a FakeStream or an exception to raise)."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.payloads, self.headers, self.streams = [], [], []

    def __call__(self, url, body, headers, timeouts):
        self.payloads.append(json.loads(body.decode("utf-8")))
        self.headers.append(headers)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        self.streams.append(outcome)
        return outcome


def ok(*chunks):
    return FakeStream(lines=sse(*chunks))


def error(status, body=b'{"error": {"message": "nope"}}', headers=None):
    return FakeStream(status=status, body=body, headers=headers)


def provider(transport, **kwargs):
    sleeps = kwargs.pop("sleeps", [])
    kwargs.setdefault("max_retries", 3)
    return TogetherLLMProvider(SECRET, "org/main", transport=transport, sleep=sleeps.append, **kwargs)


# --- request -----------------------------------------------------------------------------------


@pytest.mark.unit
def test_every_call_is_streamed_with_usage_and_explicit_settings():
    transport = FakeTransport(ok(text("OK"), finish(), usage()))
    params = GenerationParams.from_request({"max_tokens": 2048, "temperature": 0.2})
    provider(transport).complete(USER, params=params, tools=[{"name": "calculer", "parameters": {}}])
    payload = transport.payloads[0]
    assert payload["stream"] is True
    assert payload["stream_options"] == {"include_usage": True}
    assert payload["model"] == "org/main"
    assert payload["max_tokens"] == 2048 and payload["temperature"] == 0.2
    assert payload["tools"] == [{"type": "function", "function": {"name": "calculer", "parameters": {}}}]
    assert payload["messages"] == USER
    assert "reasoning_effort" not in payload
    assert transport.headers[0]["Authorization"] == f"Bearer {SECRET}"


@pytest.mark.unit
def test_the_provider_params_are_used_by_default():
    transport = FakeTransport(ok(text("OK"), finish(), usage()))
    llm = provider(transport, params=GenerationParams.from_request({"max_tokens": 4096}))
    llm.complete(USER)
    assert transport.payloads[0]["max_tokens"] == 4096
    assert "tools" not in transport.payloads[0]


# --- reassembly --------------------------------------------------------------------------------


@pytest.mark.unit
def test_text_finish_reason_and_usage_are_put_back_together():
    transport = FakeTransport(ok(text("Bon"), text("jour"), finish("stop"), usage(20, 5)))
    response = provider(transport).complete(USER)
    assert response.text == "Bonjour"
    assert response.finish_reason == "stop"
    assert (response.usage.prompt_tokens, response.usage.completion_tokens) == (20, 5)
    assert response.tool_calls == []
    assert transport.streams[0].closed


@pytest.mark.unit
def test_tool_calls_are_merged_by_index():
    transport = FakeTransport(ok(
        tool(0, "call_a", "calculer", '{"formule": '),
        tool(1, "call_b", "lire_document", '{"partie"'),
        tool(0, arguments='"1 + 1"}'),
        tool(1, arguments=': "actif"}'),
        finish("tool_calls"), usage(),
    ))
    response = provider(transport).complete(USER)
    assert [(c.id, c.name, c.arguments, c.arguments_error) for c in response.tool_calls] == [
        ("call_a", "calculer", {"formule": "1 + 1"}, ""),
        ("call_b", "lire_document", {"partie": "actif"}, ""),
    ]
    assert response.finish_reason == "tool_calls"


@pytest.mark.unit
@pytest.mark.parametrize("raw", ['{"formule": ', "[1, 2]"])
def test_unreadable_arguments_are_flagged_not_raised(raw):
    transport = FakeTransport(ok(tool(0, "call_a", "calculer", raw), finish("tool_calls"), usage()))
    call = provider(transport).complete(USER).tool_calls[0]
    assert call.arguments == {}
    assert call.arguments_error


@pytest.mark.unit
def test_a_tool_call_without_id_gets_a_stable_one(caplog):
    transport = FakeTransport(ok(tool(0, None, "calculer", "{}"), finish("tool_calls"), usage()))
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        call = provider(transport).complete(USER).tool_calls[0]
    assert call.id == "call_0"
    assert "together_tool_call_without_id" in caplog.text


@pytest.mark.unit
def test_missing_usage_gives_zero_and_a_warning(caplog):
    transport = FakeTransport(ok(text("OK"), finish()))
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        response = provider(transport).complete(USER)
    assert (response.usage.prompt_tokens, response.usage.completion_tokens) == (0, 0)
    assert "llm_usage_missing" in caplog.text


@pytest.mark.unit
def test_a_cut_answer_keeps_finish_reason_length():
    transport = FakeTransport(ok(text("Début"), finish("length"), usage()))
    assert provider(transport).complete(USER).finish_reason == "length"


# --- reasoning ---------------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize("field_name", ["reasoning", "reasoning_content"])
def test_reasoning_is_counted_never_returned_nor_logged(caplog, field_name):
    transport = FakeTransport(ok(reasoning(field_name, "RAISONNEMENT_SECRET"), text("OK"), finish(), usage()))
    with caplog.at_level(logging.INFO, logger=LOGGER):
        response = provider(transport).complete(USER)
    assert response.text == "OK"
    assert "RAISONNEMENT_SECRET" not in repr(response)
    assert "RAISONNEMENT_SECRET" not in caplog.text
    assert "reasoning_chars=19" in caplog.text


@pytest.mark.unit
def test_a_think_block_is_removed_from_the_text():
    transport = FakeTransport(ok(text("<think>je calcule"), text("</think>Réponse."), finish(), usage()))
    assert provider(transport).complete(USER).text == "Réponse."


@pytest.mark.integration
def test_reasoning_never_goes_back_into_the_history():
    registry = ToolRegistry()
    registry.register(Tool("calculer", "calcul", {"type": "object", "properties": {}}, lambda: 2))
    transport = FakeTransport(
        ok(reasoning("reasoning", "PENSEE_PRIVEE"), tool(0, "call_a", "calculer", "{}"),
           finish("tool_calls"), usage()),
        ok(reasoning("reasoning_content", "AUTRE_PENSEE"), text("Résultat : 2"), finish(), usage()),
    )
    result = AgentLoop(provider(transport), registry).run(USER)
    assert result.text == "Résultat : 2"
    second = json.dumps(transport.payloads[1], ensure_ascii=False)
    assert "PENSEE_PRIVEE" not in second
    assert "reasoning" not in second


# --- stream errors -----------------------------------------------------------------------------


@pytest.mark.unit
def test_an_error_event_in_the_stream_is_a_stream_error():
    transport = FakeTransport(ok(text("Dé"), {"error": {"message": "overloaded"}}))
    with pytest.raises(ProviderStreamError) as caught:
        provider(transport, max_retries=0).complete(USER)
    assert caught.value.reason == "error_event"


@pytest.mark.unit
def test_a_stream_without_done_is_a_stream_error():
    transport = FakeTransport(FakeStream(lines=sse(text("Dé"), done=False)))
    with pytest.raises(ProviderStreamError) as caught:
        provider(transport, max_retries=0).complete(USER)
    assert caught.value.reason == "no_done"


@pytest.mark.unit
def test_a_malformed_fragment_is_a_stream_error():
    transport = FakeTransport(FakeStream(lines=[b"data: {pas du json\n", b"data: [DONE]\n"]))
    with pytest.raises(ProviderStreamError):
        provider(transport, max_retries=0).complete(USER)


@pytest.mark.unit
def test_a_connection_cut_in_the_middle_is_a_stream_error():
    stream = FakeStream(lines=sse(text("Dé"), text("but")), error_at=2, error=ConnectionResetError())
    with pytest.raises(ProviderStreamError) as caught:
        provider(FakeTransport(stream), max_retries=0).complete(USER)
    assert caught.value.reason == "cut"


@pytest.mark.unit
def test_a_silence_between_fragments_is_a_timeout():
    stream = FakeStream(lines=sse(text("Dé")), error_at=1, error=TimeoutError())
    with pytest.raises(ProviderTimeout) as caught:
        provider(FakeTransport(stream), max_retries=0).complete(USER)
    assert caught.value.stage == "idle"


@pytest.mark.unit
def test_an_answer_longer_than_the_total_limit_is_a_timeout():
    ticks = iter(range(0, 1000, 50))   # every reading of the clock: +50 s
    llm = TogetherLLMProvider(SECRET, "org/main", transport=FakeTransport(ok(text("a"), text("b"), finish())),
                              max_retries=0, clock=lambda: next(ticks), timeouts=StreamTimeouts(total_s=120))
    with pytest.raises(ProviderTimeout) as caught:
        llm.complete(USER)
    assert caught.value.stage == "total"


# --- HTTP errors, retries ----------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize("status", [400, 401, 402, 403, 404])
def test_client_errors_are_never_retried(status):
    transport = FakeTransport(error(status))
    sleeps = []
    with pytest.raises(ProviderHTTPError) as caught:
        provider(transport, sleeps=sleeps).complete(USER)
    assert caught.value.status == status
    assert len(transport.payloads) == 1 and sleeps == []


@pytest.mark.unit
def test_a_429_is_retried_then_succeeds():
    transport = FakeTransport(error(429), error(429), ok(text("OK"), finish(), usage()))
    sleeps = []
    assert provider(transport, sleeps=sleeps).complete(USER).text == "OK"
    assert len(transport.payloads) == 3
    assert sleeps == [1.0, 2.0]


@pytest.mark.unit
def test_retry_after_is_respected_within_a_cap():
    transport = FakeTransport(error(429, headers={"retry-after": "5"}), ok(text("OK"), finish(), usage()))
    sleeps = []
    provider(transport, sleeps=sleeps).complete(USER)
    assert sleeps == [5.0]


@pytest.mark.unit
@pytest.mark.parametrize("failure", [error(500), error(503), error(524), error(529), ProviderTimeout("connect"),
                                     ProviderConnectionError("OSError")])
def test_availability_errors_are_retried(failure):
    transport = FakeTransport(failure, ok(text("OK"), finish(), usage()))
    assert provider(transport).complete(USER).text == "OK"
    assert len(transport.payloads) == 2


@pytest.mark.unit
def test_retries_stop_after_max_retries():
    transport = FakeTransport(*[error(503) for _ in range(4)])
    with pytest.raises(ProviderHTTPError):
        provider(transport, max_retries=3).complete(USER)
    assert len(transport.payloads) == 4


@pytest.mark.unit
def test_the_error_kind_is_read_but_the_text_is_never_kept():
    body = json.dumps({"error": {"message": f'This model only supports streaming. Set "stream": true {SECRET}',
                                 "code": "streaming_required"}}).encode()
    with pytest.raises(ProviderHTTPError) as caught:
        provider(FakeTransport(error(400, body=body))).complete(USER)
    assert caught.value.kind == KIND_STREAMING_REQUIRED
    assert SECRET not in str(caught.value) and "supports" not in str(caught.value)


@pytest.mark.unit
def test_a_context_length_error_is_recognised():
    body = b'{"error": {"message": "Input validation error: inputs tokens + max_new_tokens must be <= context length"}}'
    with pytest.raises(ProviderHTTPError) as caught:
        provider(FakeTransport(error(400, body=body))).complete(USER)
    assert caught.value.kind == KIND_CONTEXT_LENGTH


@pytest.mark.unit
def test_stream_options_refused_is_sent_again_without_it_then_never_again(caplog):
    refused = error(400, body=b'{"error": {"message": "unknown field stream_options"}}')
    transport = FakeTransport(refused, ok(text("A"), finish()), ok(text("B"), finish()))
    llm = provider(transport)
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        assert llm.complete(USER).text == "A"
    assert llm.complete(USER).text == "B"
    assert "stream_options" in transport.payloads[0]
    assert "stream_options" not in transport.payloads[1]
    assert "stream_options" not in transport.payloads[2]
    assert "together_stream_options_refused" in caplog.text


# --- fallback ----------------------------------------------------------------------------------


@pytest.mark.unit
def test_the_fallback_model_answers_after_spent_retries(caplog):
    transport = FakeTransport(error(503), error(503), ok(text("Repli"), finish(), usage()))
    llm = provider(transport, max_retries=1, fallback_model="org/fallback")
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        assert llm.complete(USER).text == "Repli"
    assert [p["model"] for p in transport.payloads] == ["org/main", "org/main", "org/fallback"]
    assert "llm_fallback provider=together role=agents model=org/main fallback_model=org/fallback" in caplog.text


@pytest.mark.unit
def test_a_cut_stream_also_falls_back():
    cut = FakeStream(lines=sse(text("Dé"), done=False))
    transport = FakeTransport(cut, ok(text("Repli"), finish(), usage()))
    assert provider(transport, max_retries=0, fallback_model="org/fallback").complete(USER).text == "Repli"


@pytest.mark.unit
@pytest.mark.parametrize("status", [401, 402, 403, 404, 400, 429])
def test_no_fallback_on_key_credit_access_request_or_rate_errors(status):
    transport = FakeTransport(*[error(status) for _ in range(4)])
    with pytest.raises(ProviderHTTPError):
        provider(transport, fallback_model="org/fallback").complete(USER)
    assert {p["model"] for p in transport.payloads} == {"org/main"}


@pytest.mark.unit
def test_no_fallback_without_fallback_model():
    transport = FakeTransport(error(503))
    with pytest.raises(ProviderHTTPError):
        provider(transport, max_retries=0).complete(USER)
    assert len(transport.payloads) == 1


@pytest.mark.unit
def test_the_fallback_is_tried_once_per_failed_call():
    transport = FakeTransport(error(503), error(503), error(503), ok(text("Repli 2"), finish()))
    llm = provider(transport, max_retries=0, fallback_model="org/fallback")
    with pytest.raises(ProviderHTTPError):
        llm.complete(USER)
    assert llm.complete(USER).text == "Repli 2"
    assert [p["model"] for p in transport.payloads] == ["org/main", "org/fallback", "org/main", "org/fallback"]


# --- logs and secrets --------------------------------------------------------------------------


@pytest.mark.security
def test_one_llm_call_line_with_numbers_only(caplog):
    transport = FakeTransport(ok(text("CONTENU_PRIVE"), finish("stop"), usage(20, 5)))
    with caplog.at_level(logging.INFO, logger=LOGGER):
        provider(transport, role="recherche").complete(USER)
    lines = [r.getMessage() for r in caplog.records if r.getMessage().startswith("llm_call ")]
    assert len(lines) == 1
    line = lines[0]
    for part in ("provider=together", "role=recherche", "model=org/main", "ttft_ms=", "total_ms=",
                 "prompt_tokens=20", "completion_tokens=5", "finish_reason=stop"):
        assert part in line
    assert "CONTENU_PRIVE" not in caplog.text and "Bonjour" not in caplog.text


@pytest.mark.security
def test_the_key_never_appears_in_errors_logs_or_repr(caplog):
    body = json.dumps({"error": {"message": f"invalid api key {SECRET}"}}).encode()
    llm = provider(FakeTransport(error(401, body=body)))
    with caplog.at_level(logging.DEBUG, logger=LOGGER), pytest.raises(ProviderHTTPError) as caught:
        llm.complete(USER)
    assert SECRET not in str(caught.value)
    assert SECRET not in repr(llm)
    assert SECRET not in caplog.text


@pytest.mark.unit
def test_a_missing_key_is_refused_clearly():
    with pytest.raises(ValueError, match="TOGETHER_API_KEY"):
        TogetherLLMProvider("", "org/main")


@pytest.mark.unit
def test_stream_yields_the_whole_answer():
    transport = FakeTransport(ok(text("Bon"), text("jour"), finish()))
    assert list(provider(transport).stream(USER)) == ["Bonjour"]


@pytest.mark.unit
def test_the_real_transport_is_blocked_during_the_tests():
    with pytest.raises(ProviderConnectionError):
        http_transport("https://api.together.ai/v1/chat/completions", b"{}", {}, StreamTimeouts())


@pytest.mark.unit
def test_together_modules_import_without_any_api_key():
    backend = Path(__file__).resolve().parents[1] / "backend"
    env = {k: v for k, v in os.environ.items() if k not in {"GROQ_KEY", "TOGETHER_API_KEY"}}
    code = "import providers.together_provider, providers.factory, providers.openai_format, providers.errors"
    completed = subprocess.run([sys.executable, "-c", code], check=False, cwd=backend, env=env,
                               capture_output=True, text=True)
    assert completed.returncode == 0, completed.stderr
