"""UX-08: the chat answer arrives word by word, and a dropped connection never leaves half an answer behind.

- ``POST /api/analysis/chat`` with ``Accept: text/event-stream`` answers with events: ``delta`` (a piece of text),
  ``restart`` (forget the pieces: the model uses a tool, or its call starts again), then ``done`` (the same body as
  without streaming) or ``error``. Without this header nothing changes.
- A failure before the first word keeps its HTTP status. The question runs in its own thread: the client can leave.
- The memory gets the whole answer at the end, or nothing.

The application is called directly (ASGI), to see each piece when it leaves. Fake models, no network.
"""

from __future__ import annotations

import asyncio
import json
import threading
from types import SimpleNamespace

import chat_events
import pytest
from agents import chat
from agents.chat_stream import LiveLLM
from fakes import FakeLLMProvider
from providers.base import LLMProvider, LLMResponse
from providers.errors import ProviderConnectionError, ProviderHTTPError
from providers.together_provider import TogetherLLMProvider, VisibleText
from test_agents_orchestrator import text, tool_call
from test_api import BASE_URL, no_real_client, post  # noqa: F401 - autouse fixture
from test_api_chat import CHAT, QUESTION, ready, state
from test_chat import analysis, fake_rag
from test_together_provider import (
    FakeStream,
    FakeTransport,
    finish,
    reasoning,
    sse,
    usage,
)
from test_together_provider import text as piece
from test_together_provider import tool as tool_piece

WAIT = 10


# --- 1. the provider ---------------------------------------------------------------------------


def together(*outcomes, **options):
    transport = FakeTransport(*outcomes)
    options = {"max_retries": 1, "sleep": lambda _seconds: None, **options}
    return TogetherLLMProvider("compte-de-test", "modele", transport=transport, **options), transport


def stream_of(*chunks, **options) -> FakeStream:
    return FakeStream(lines=sse(*chunks, **options))


def live(llm):
    """Runs one call. Returns ``(answer, pieces)``."""
    pieces: list[str | None] = []
    answer = llm.complete_live([{"role": "user", "content": "x"}], on_text=pieces.append)
    return answer, pieces


@pytest.mark.unit
def test_together_gives_each_piece_as_it_comes_and_the_same_answer_at_the_end():
    chunks = (piece("La marge "), piece("est de "), piece("20 %."), finish(), usage())
    answer, pieces = live(together(stream_of(*chunks))[0])
    assert pieces == ["La marge ", "est de ", "20 %."]
    assert vars(answer) == vars(together(stream_of(*chunks))[0].complete([{"role": "user", "content": "x"}]))


@pytest.mark.security
def test_the_reasoning_of_the_model_never_leaves():
    llm, _transport = together(stream_of(reasoning("reasoning", "secret A"), piece("<thi"), piece("nk>secret B</th"),
                                         piece("ink>La "), piece("marge."), finish()))
    answer, pieces = live(llm)
    assert pieces == ["La ", "marge."]
    assert answer.text == "La marge."


@pytest.mark.unit
@pytest.mark.parametrize(("sent", "shown"), [
    (["a < b"], "a < b"), (["a <", " b"], "a < b"), (["fin <"], "fin <"), (["<think>x"], ""),
    (["a<think>x</think>b<think>y</think>c"], "abc"), (list("un<think>x</think>deux"), "undeux"), (["<th", "é"], "<thé"),
])
def test_a_mark_cut_between_two_pieces_is_recognised(sent, shown):
    pieces: list[str] = []
    visible = VisibleText(pieces.append)
    for part in sent:
        visible.feed(part)
    visible.end()
    assert "".join(pieces) == shown
    assert "" not in pieces


@pytest.mark.unit
def test_when_the_call_starts_again_the_first_pieces_are_taken_back():
    cut = stream_of(piece("La mar"), done=False)
    llm, transport = together(cut, stream_of(piece("La marge."), finish()))
    answer, pieces = live(llm)
    assert pieces == ["La mar", None, "La marge."]
    assert answer.text == "La marge." and len(transport.payloads) == 2


@pytest.mark.unit
def test_the_fallback_model_also_takes_back_what_was_said():
    llm, transport = together(stream_of(piece("La mar"), done=False), stream_of(piece("Une marge."), finish()),
                              max_retries=0, fallback_model="repli")
    assert live(llm)[1] == ["La mar", None, "Une marge."]
    assert transport.payloads[1]["model"] == "repli"


@pytest.mark.unit
def test_nothing_is_taken_back_when_nothing_was_said():
    llm, _transport = together(ProviderConnectionError("dns"), stream_of(piece("Oui."), finish()))
    assert live(llm)[1] == ["Oui."]


@pytest.mark.unit
def test_a_provider_without_streaming_gives_its_text_at_once():
    assert live(FakeLLMProvider(["Oui."]))[1] == ["Oui."]
    assert live(FakeLLMProvider([LLMResponse(text="")]))[1] == []


@pytest.mark.unit
def test_half_a_character_never_blocks_the_chat():
    """An emoji cut between two fragments: two halves that UTF-8 refuses. They are put back together; a half that stays
    alone is lost, and the answer goes on."""
    answer, pieces = live(together(stream_of(piece("Bien \ud83d"), piece("\ude00 !"), finish()))[0])
    assert pieces == ["Bien ", "\U0001f600 !"] and answer.text == "Bien \U0001f600 !"
    for alone in (["Bien \ud83d", " !"], ["Bien ", "\ude00 !"], ["Bien !", "\ud83d"]):
        answer, pieces = live(together(stream_of(*map(piece, alone), finish()))[0])
        assert answer.text == "".join(pieces)
        assert answer.text.encode("utf-8").decode("utf-8").startswith("Bien")


# --- 2. one question ----------------------------------------------------------------------------


class Listener:
    def __init__(self):
        self.events: list[tuple] = []

    def text(self, part):
        self.events.append(("text", part))

    def restart(self, tools):
        self.events.append(("restart", tools))


def ask_live(*replies, **options):
    listener, memory = Listener(), chat.ChatMemory()
    answer = chat.answer_question("Quelle est la marge ?", analysis(), LiveLLM(FakeLLMProvider(list(replies)), listener), memory,
                                  **options)
    return answer, listener.events, memory


@pytest.mark.integration
def test_the_text_that_comes_with_a_tool_call_is_not_the_answer():
    with_text = tool_call("calculer", formule="1+1")
    with_text.text = "Je calcule."
    answer, events, memory = ask_live(with_text, text("Le résultat est 2."))
    assert events == [("text", "Je calcule."), ("restart", ["calculer"]), ("text", "Le résultat est 2.")]
    assert answer.text == "Le résultat est 2."
    assert memory.display()[-1]["text"] == "Le résultat est 2."


@pytest.mark.integration
def test_the_same_with_the_pieces_of_together():
    provider, _transport = together(
        stream_of(piece("Je calcule."), tool_piece(0, "c1", "calculer", '{"formule": '), tool_piece(0, arguments='"1+1"}'),
                  finish("tool_calls")),
        stream_of(piece("Deux"), piece("."), finish()))
    listener = Listener()
    answer = chat.answer_question("1+1 ?", analysis(), LiveLLM(provider, listener), chat.ChatMemory())
    assert listener.events == [("text", "Je calcule."), ("restart", ["calculer"]), ("text", "Deux"), ("text", ".")]
    assert (answer.text, answer.tools) == ("Deux.", ["calculer"])


@pytest.mark.integration
def test_a_tool_without_text_is_still_announced_and_an_unknown_name_is_not_shown():
    _answer, events, _memory = ask_live(tool_call("rechercher_rag", requete="retards"), tool_call("nom inventé"),
                                        text("Voilà."), rag_tool=fake_rag())
    assert events == [("restart", ["rechercher_rag"]), ("restart", []), ("text", "Voilà.")]


@pytest.mark.unit
def test_the_settings_of_the_chat_do_not_change():
    provider, _transport = together(stream_of(piece("Oui."), finish()))
    assert chat.chat_params(LiveLLM(provider, Listener())) == chat.chat_params(provider)
    assert chat.chat_params(LiveLLM(FakeLLMProvider(["x"]), Listener())) == chat.chat_params(FakeLLMProvider(["x"]))


@pytest.mark.unit
def test_the_model_gets_the_settings_and_the_tools_of_the_call():
    provider = FakeLLMProvider([text("Oui.")])
    settings, tools, messages = object(), [object()], [{"role": "user", "content": "x"}]
    LiveLLM(provider, Listener()).complete(messages, settings, tools)
    call = provider.calls[0]
    assert (call["messages"], call["params"], call["tools"]) == (messages, settings, tools)


@pytest.mark.integration
def test_a_call_that_starts_again_takes_back_its_words():
    provider, _transport = together(stream_of(piece("La mar"), done=False), stream_of(piece("La marge."), finish()))
    listener = Listener()
    answer = chat.answer_question("La marge ?", analysis(), LiveLLM(provider, listener), chat.ChatMemory())
    assert listener.events == [("text", "La mar"), ("restart", []), ("text", "La marge.")]
    assert answer.text == "La marge."


@pytest.mark.unit
def test_the_time_of_the_first_word_is_the_one_of_the_answer_not_of_what_was_taken_back(monkeypatch):
    clock = iter([0.0, 1.0, 3.0, 4.0])
    monkeypatch.setattr(chat_events, "time", SimpleNamespace(perf_counter=lambda: next(clock)))
    heard: list[tuple] = []
    listener = chat_events.EventListener(lambda name, data: heard.append((name, data)))
    listener.text("Je calcule.")
    listener.restart(["calculer"])
    listener.text("Deux.")
    listener.done({})
    assert heard[-1] == ("done", {"first_text_ms": 3000, "total_ms": 4000})


# --- 3. the route ---------------------------------------------------------------------------------


class SlowLLM(LLMProvider):
    """Gives its pieces one by one; before the piece ``wait_before``, waits until ``go_on`` is set."""

    def __init__(self, pieces, wait_before=1, error=None):
        self.pieces, self.wait_before, self.error = pieces, wait_before, error
        self.go_on = threading.Event()

    def complete(self, messages, params=None, tools=None):
        return self.complete_live(messages, params, tools)

    def complete_live(self, messages, params=None, tools=None, on_text=None):
        for index, part in enumerate(self.pieces):
            if index == self.wait_before:
                assert self.go_on.wait(WAIT)
                if self.error is not None:
                    raise self.error
            if on_text is not None:
                on_text(part)
        return LLMResponse(text="".join(self.pieces))

    def stream(self, messages, params=None):
        raise NotImplementedError


def events_of(body: bytes) -> list[tuple[str, dict]]:
    found = []
    for block in body.decode("utf-8").split("\n\n"):
        lines = [line for line in block.split("\n") if line and not line.startswith(":")]
        if lines:
            assert [line.split(": ", 1)[0] for line in lines] == ["event", "data"], block
            found.append((lines[0][len("event: "):], json.loads(lines[1][len("data: "):])))
    return found


def stream(app, body, on_part=lambda _part: None, leave_after=None, accept="text/event-stream"):
    """Calls the application itself. ``on_part`` sees each part of the body when it leaves; the client goes away
    after ``leave_after`` parts. Returns ``(status, headers, body)``."""
    async def run():
        parts, start = [], {}
        gone = asyncio.Event()
        request = [{"type": "http.request", "body": json.dumps(body).encode(), "more_body": False}]

        async def receive():
            if request:
                return request.pop()
            await gone.wait()
            return {"type": "http.disconnect"}

        async def send(message):
            if message["type"] == "http.response.start":
                start.update(status=message["status"], headers={k.decode(): v.decode() for k, v in message["headers"]})
            elif message.get("body"):
                parts.append(message["body"])
                on_part(message["body"])
                if leave_after is not None and len(parts) >= leave_after:
                    gone.set()

        headers = [(b"host", b"127.0.0.1"), (b"x-echo", b"1"), (b"content-type", b"application/json"),
                   (b"accept", accept.encode())]
        scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST", "scheme": "http",
                 "path": CHAT, "raw_path": CHAT.encode(), "query_string": b"", "headers": headers,
                 "client": ("127.0.0.1", 1), "server": ("127.0.0.1", 8000)}
        await asyncio.wait_for(app(scope, receive, send), WAIT)
        return start["status"], start["headers"], b"".join(parts)

    return asyncio.run(run())


def wait_idle(client) -> dict:
    for _attempt in range(200):
        shown = state(client)
        if not shown["busy"]:
            return shown
        threading.Event().wait(0.05)
    raise AssertionError("the question never ended")


@pytest.mark.contract
def test_the_pieces_leave_before_the_answer_is_complete():
    llm = SlowLLM(["La marge ", "est de 20 %."])
    seen: list[bytes] = []

    def on_part(part):
        seen.append(part)
        llm.go_on.set()   # the model goes on only once the first piece has left

    client = ready(llm)
    status, headers, body = stream(client.app, {"question": QUESTION}, on_part)
    assert status == 200
    assert headers["content-type"].startswith("text/event-stream")
    assert headers["cache-control"] == "no-store" and headers["x-content-type-options"] == "nosniff"
    assert events_of(seen[0]) == [("delta", {"text": "La marge "})]
    events = events_of(body)
    assert events[:-1] == [("delta", {"text": "La marge "}), ("delta", {"text": "est de 20 %."})]
    assert events[-1][0] == "done"


@pytest.mark.contract
def test_the_last_event_is_the_answer_of_the_route_without_streaming():
    plain = post(ready(FakeLLMProvider([text("Réponse.")])), CHAT, json={"question": QUESTION}).json()
    _status, _headers, body = stream(ready(FakeLLMProvider([text("Réponse.")])).app, {"question": QUESTION})
    name, done = events_of(body)[-1]
    assert name == "done"
    timings = {key: done.pop(key) for key in ("first_text_ms", "total_ms")}
    assert done == plain
    assert 0 <= timings["first_text_ms"] <= timings["total_ms"]


@pytest.mark.contract
@pytest.mark.parametrize("accept", ["*/*", "application/json", "", "text/html"])
def test_without_the_header_the_answer_is_the_one_of_today(accept):
    status, headers, body = stream(ready(FakeLLMProvider([text("Réponse.")])).app, {"question": QUESTION}, accept=accept)
    assert status == 200 and headers["content-type"] == "application/json"
    assert json.loads(body)["answer"]["text"] == "Réponse."


@pytest.mark.contract
@pytest.mark.parametrize(("error", "status", "code"), [
    (ProviderHTTPError(429), 429, "rate_limited"), (ProviderHTTPError(503), 503, "provider_unavailable"),
    (ProviderHTTPError(401), 502, "provider_error"), (RuntimeError("boom"), 500, "internal_error"),
])
def test_a_failure_before_the_first_word_keeps_its_status(error, status, code):
    client = ready(FakeLLMProvider(error=error))
    got, headers, body = stream(client.app, {"question": QUESTION})
    assert (got, json.loads(body)["error"]["code"]) == (status, code)
    assert headers["content-type"] == "application/json" and b"boom" not in body
    assert wait_idle(client)["messages"] == []


@pytest.mark.contract
@pytest.mark.parametrize(("error", "code"), [(ProviderHTTPError(503), "provider_unavailable"),
                                             (RuntimeError("Zorbaliq"), "internal_error"),
                                             (SystemExit("Zorbaliq"), "internal_error")])
def test_a_failure_after_the_first_words_is_an_event_and_nothing_is_kept(error, code):
    llm = SlowLLM(["La marge ", "est"], error=error)
    client = ready(llm)
    status, _headers, body = stream(client.app, {"question": QUESTION}, lambda _part: llm.go_on.set())
    assert status == 200
    name, shown = events_of(body)[-1]
    assert name == "error" and shown["code"] == code and shown["message"]
    assert b"Zorbaliq" not in body   # never the raw text of the exception
    assert wait_idle(client)["messages"] == []


@pytest.mark.contract
def test_a_long_silence_sends_comments_and_the_answer_goes_on(monkeypatch):
    monkeypatch.setattr(chat_events, "KEEP_ALIVE_S", 0.01)
    llm = SlowLLM(["La marge ", "est de 20 %."])

    def on_part(part):
        if part.startswith(b":"):
            llm.go_on.set()   # the model goes on only once a comment has left

    _status, _headers, body = stream(ready(llm).app, {"question": QUESTION}, on_part)
    assert b": keep-alive\n\n" in body
    assert [name for name, _data in events_of(body)] == ["delta", "delta", "done"]


@pytest.mark.contract
@pytest.mark.parametrize("spoken", [True, False])
def test_a_spoken_question_is_known_as_such(spoken):
    _status, _headers, body = stream(ready(FakeLLMProvider([text("Oui.")])).app, {"question": QUESTION, "spoken": spoken})
    assert events_of(body)[-1][1]["spoken"] is spoken


@pytest.mark.contract
def test_a_second_question_gets_409_while_the_first_one_streams():
    llm = SlowLLM(["Un ", "deux."])
    client = ready(llm)
    answers = []

    def on_part(_part):
        if not answers:
            answers.append(post(client, CHAT, json={"question": "Et moi ?"}).json()["error"]["code"])
            llm.go_on.set()

    stream(client.app, {"question": QUESTION}, on_part)
    assert answers == ["chat_busy"]


@pytest.mark.contract
@pytest.mark.parametrize("body", [{"question": " "}, {"question": "x" * 1001}, {"spoken": True}, {"question": "a", "spoken": "oui"}])
def test_an_invalid_question_is_refused_as_before(body):
    status, headers, _body = stream(ready().app, body)
    assert status == 400 and headers["content-type"] == "application/json"


# --- 4. a dropped connection ------------------------------------------------------------------------


@pytest.mark.integration
def test_the_client_leaves_and_the_whole_answer_is_kept():
    llm = SlowLLM(["La marge ", "est de 20 %."])
    client = ready(llm)
    stream(client.app, {"question": QUESTION}, leave_after=1)
    assert state(client)["busy"] is True and state(client)["messages"] == []   # never half an answer
    llm.go_on.set()
    messages = wait_idle(client)["messages"]
    assert [message["text"] for message in messages] == [QUESTION, "La marge est de 20 %."]


@pytest.mark.integration
def test_the_client_leaves_then_the_model_fails_and_nothing_is_kept():
    llm = SlowLLM(["La marge ", "est"], error=ProviderHTTPError(503))
    client = ready(llm)
    stream(client.app, {"question": QUESTION}, leave_after=1)
    llm.go_on.set()
    assert wait_idle(client)["messages"] == []
    assert post(client, CHAT, json={"question": QUESTION}).status_code != 409   # the chat is free again


# --- 5. privacy and contract ---------------------------------------------------------------------------


@pytest.mark.security
def test_the_logs_hold_durations_never_the_words(caplog):
    caplog.set_level("DEBUG")
    stream(ready(FakeLLMProvider([text("Réponse témoin Zorbaliq.")])).app, {"question": "Question témoin Quivarelle ?"})
    assert "chat_stream first_text_ms=" in caplog.text
    assert "Zorbaliq" not in caplog.text and "Quivarelle" not in caplog.text


@pytest.mark.contract
def test_the_contract_describes_the_events():
    from pathlib import Path

    contract = (Path(__file__).resolve().parents[1] / "docs" / "API_CONTRACT.md").read_text(encoding="utf-8")
    section = contract.split("### Streamed answer (UX-08)", 1)[1].split("\n### ", 1)[0]
    for item in ("text/event-stream", "`delta`", "`restart`", "`done`", "`error`", "first_text_ms", "total_ms"):
        assert item in section, item
