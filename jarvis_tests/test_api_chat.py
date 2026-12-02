"""MVP-17: chat routes of the React screen API. Fake providers only: no key, no network.

- ``create_app(llm_factory=..., chat_llm_factory=...)``: the chat model is built on the
  first question only, by its own factory.
- ``GET  /api/analysis/chat``        -> ``{available, reason, busy, document_readable, max_chars, messages}``
- ``POST /api/analysis/chat``        ``{"question": "..."}`` -> ``{answer, messages, llm_calls, total_tokens}``
- ``POST /api/analysis/chat/reset``  -> ``{"messages": []}``
- While a question runs, every POST that changes the state gets ``409 chat_busy``.
"""

from __future__ import annotations

import importlib
import json
import logging
import threading

import groq
import httpx
import pytest
from agents.findings import Finding
from agents.orchestrator import AnalysisResult
from agents.saved_analysis import dumps_analysis
from analysis_view import MISSING_KEY_MESSAGE
from api import create_app
from fakes import FakeLLMProvider
from fastapi.testclient import TestClient
from pdf_samples import make_text_pdf
from providers.base import LLMResponse, ToolCall, Usage
from test_agents_orchestrator import rate_limit_error, text, tool_call
from test_api import (
    BASE_URL,
    WAIT_SECONDS,
    BlockingLLM,
    CountingFactory,
    error_code,
    no_real_client,  # noqa: F401 - autouse fixture: no Groq client, no .env
    post,
    upload,
    wait_done,
)
from test_app import fake_llm
from test_saved_analysis import successful_analysis

CHAT = "/api/analysis/chat"
RESET = "/api/analysis/chat/reset"
QUESTION = "Quel est le point faible principal ?"
SAMPLE_WORD = "Concours bancaires courants"


# --- helpers ----------------------------------------------------------------------------------


@pytest.fixture
def chat():
    """The chat module, imported here so each test fails on its own while it is missing."""
    return importlib.import_module("agents.chat")


def chat_client(chat_llm=None, analysis_llm=None, chat_factory=None) -> TestClient:
    factory = CountingFactory(analysis_llm or fake_llm())
    chat_factory = chat_factory or CountingFactory(chat_llm or FakeLLMProvider([text("Réponse.")]))
    return TestClient(create_app(llm_factory=factory, chat_llm_factory=chat_factory), base_url=BASE_URL)


def analysed(client: TestClient, data: bytes | None = None, name: str = "bilan.pdf") -> dict:
    response = upload(client, name=name) if data is None else upload(client, data=data, name=name)
    assert response.status_code == 202, response.text
    return wait_done(client)


def ready(chat_llm=None, chat_factory=None) -> TestClient:
    """An app with a finished analysis of data/bilan.pdf."""
    client = chat_client(chat_llm, chat_factory=chat_factory)
    analysed(client)
    return client


def ask(client: TestClient, question: str = QUESTION):
    return post(client, CHAT, json={"question": question})


def state(client: TestClient) -> dict:
    response = client.get(CHAT)
    assert response.status_code == 200, response.text
    return response.json()


def tool_messages(call: dict) -> list[str]:
    return [m["content"] for m in call["messages"] if m["role"] == "tool"]


def load_result(client: TestClient, result: AnalysisResult) -> None:
    client.app.state.session.load(result)


def groq_status_error(cls, status: int):
    request = httpx.Request("POST", "https://example.invalid/chat")
    return cls("raw provider text gsk_secret123", response=httpx.Response(status, request=request), body=None)


class Asking:
    """A question sent from another thread, held by a BlockingLLM until released."""

    def __init__(self, client: TestClient, llm: BlockingLLM):
        self.client, self.llm, self.response = client, llm, None
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        self.response = ask(self.client)

    def __enter__(self):
        self.thread.start()
        assert self.llm.started.wait(WAIT_SECONDS), "the question never reached the model"
        return self

    def __exit__(self, *exc):
        self.llm.release.set()
        self.thread.join(WAIT_SECONDS)


# --- state and availability -------------------------------------------------------------------


@pytest.mark.contract
def test_before_any_analysis_the_chat_is_unavailable_and_builds_no_model():
    factory = CountingFactory(FakeLLMProvider([text("Réponse.")]))
    client = chat_client(chat_factory=factory)
    body = state(client)
    assert body["available"] is False and body["reason"]
    assert body["busy"] is False
    assert body["messages"] == []
    assert body["max_chars"] == 1000
    assert error_code(ask(client)) == "no_analysis"
    assert ask(client).status_code == 409
    assert factory.calls == 0


@pytest.mark.contract
def test_after_an_analysis_the_chat_answers_and_keeps_the_exchange():
    client = ready(FakeLLMProvider([tool_call("calculer", formule="1 + 1"), text("Deux (outil calculer).")]))
    assert state(client)["available"] is True
    assert state(client)["document_readable"] is True

    response = ask(client)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["answer"] == {"role": "assistant", "text": "Deux (outil calculer).", "tools": ["calculer"]}
    assert body["messages"] == [{"role": "user", "text": QUESTION}, body["answer"]]
    assert body["llm_calls"] == 2
    assert body["total_tokens"] == 220
    assert state(client)["messages"] == body["messages"]   # a reload finds the conversation


@pytest.mark.contract
def test_the_chat_model_is_built_once_on_the_first_question():
    factory = CountingFactory(FakeLLMProvider([text("Réponse.")]))
    client = ready(chat_factory=factory)
    state(client)
    assert factory.calls == 0
    ask(client)
    ask(client)
    assert factory.calls == 1


@pytest.mark.contract
def test_an_incomplete_analysis_can_be_discussed_and_the_model_is_told(chat):
    llm = FakeLLMProvider([text("Réponse.")])
    client = chat_client(llm)
    load_result(client, AnalysisResult(answer="Analyse partielle.", incomplete=True,
                                       findings=[Finding("bon", "CA en hausse.", "bilan.pdf, CA", agent="bilan")]))
    assert state(client)["available"] is True
    assert ask(client).status_code == 200
    assert "incomplète" in llm.calls[0]["messages"][1]["content"].lower()


@pytest.mark.contract
def test_an_analysis_stopped_by_an_error_cannot_be_discussed():
    factory = CountingFactory(FakeLLMProvider([text("Réponse.")]))
    client = chat_client(analysis_llm=FakeLLMProvider(error=rate_limit_error()), chat_factory=factory)
    view = analysed(client)
    assert view["result"]["error"]["code"] == "RATE_LIMIT"
    body = state(client)
    assert body["available"] is False and body["reason"]
    response = ask(client)
    assert response.status_code == 409
    assert error_code(response) == "analysis_failed"
    assert factory.calls == 0


@pytest.mark.contract
def test_no_question_while_an_analysis_runs():
    blocking = BlockingLLM(fake_llm())
    client = chat_client(analysis_llm=blocking)
    assert upload(client).status_code == 202
    assert blocking.started.wait(WAIT_SECONDS)
    try:
        assert state(client)["available"] is False
        response = ask(client)
        assert response.status_code == 409
        assert error_code(response) == "analysis_running"
    finally:
        blocking.release.set()
        wait_done(client)


# --- one question at a time, nothing changes meanwhile ----------------------------------------


def busy_routes(client: TestClient) -> dict:
    saved = dumps_analysis(successful_analysis([])[0])
    pdf = make_text_pdf([["Societe BRAVO, bilan 2025"]])
    return {
        "new analysis": lambda: upload(client, data=pdf, name="b.pdf"),
        "example": lambda: post(client, "/api/analysis/example"),
        "saved": lambda: post(client, "/api/analysis/saved", content=saved,
                              headers={"Content-Type": "application/json"}),
        "approve": lambda: post(client, "/api/analysis/pending/0/approve"),
        "reject": lambda: post(client, "/api/analysis/pending/0/reject"),
        "second question": lambda: ask(client, "Et la marge ?"),
        "new conversation": lambda: post(client, RESET),
    }


@pytest.mark.contract
@pytest.mark.parametrize("route", ["new analysis", "example", "saved", "approve", "reject",
                                   "second question", "new conversation"])
def test_while_a_question_runs_every_change_is_refused(route):
    blocking = BlockingLLM(FakeLLMProvider([text("Réponse.")]))
    client = ready(blocking)
    before = client.get("/api/analysis").json()["result"]["pending"]

    with Asking(client, blocking) as asking:
        assert state(client)["busy"] is True
        response = busy_routes(client)[route]()
        assert response.status_code == 409, response.text
        assert error_code(response) == "chat_busy"

    assert asking.response.status_code == 200
    assert state(client)["busy"] is False
    assert client.get("/api/analysis").json()["result"]["pending"] == before


# --- memory -----------------------------------------------------------------------------------


def clear_routes(client: TestClient) -> dict:
    saved = dumps_analysis(successful_analysis([])[0])
    return {
        "new analysis": lambda: analysed(client, data=make_text_pdf([["Societe BRAVO"]]), name="b.pdf"),
        "example": lambda: post(client, "/api/analysis/example"),
        "saved": lambda: post(client, "/api/analysis/saved", content=saved,
                              headers={"Content-Type": "application/json"}),
        "new conversation": lambda: post(client, RESET),
    }


@pytest.mark.contract
@pytest.mark.parametrize("route", ["new analysis", "example", "saved", "new conversation"])
def test_the_conversation_is_cleared_by_another_analysis_or_new_conversation(route):
    client = ready()
    assert ask(client).status_code == 200
    assert len(state(client)["messages"]) == 2
    clear_routes(client)[route]()
    assert state(client)["messages"] == []


@pytest.mark.contract
def test_new_conversation_answers_an_empty_list():
    client = ready()
    ask(client)
    response = post(client, RESET)
    assert response.status_code == 200
    assert response.json() == {"messages": []}


@pytest.mark.contract
def test_a_failed_question_is_not_kept():
    client = ready(FakeLLMProvider(error=rate_limit_error()))
    assert ask(client).status_code == 429
    assert state(client)["messages"] == []


# --- provider errors --------------------------------------------------------------------------


@pytest.mark.contract
def test_quota_gives_a_readable_429_and_the_app_calls_the_model_once(chat):
    llm = FakeLLMProvider(error=rate_limit_error())
    client = ready(llm)
    response = ask(client)
    assert response.status_code == 429
    assert error_code(response) == "rate_limited"
    assert response.json()["error"]["message"] == chat.CHAT_RATE_LIMIT_MESSAGE
    assert "8 000" in chat.CHAT_RATE_LIMIT_MESSAGE
    assert len(llm.calls) == 1
    assert "gsk_" not in response.text


@pytest.mark.contract
@pytest.mark.parametrize("error, status, code", [
    (groq_status_error(groq.AuthenticationError, 401), 502, "provider_error"),
    (groq.APITimeoutError(request=httpx.Request("POST", "https://example.invalid")), 504, "timeout"),
    (groq.APIConnectionError(request=httpx.Request("POST", "https://example.invalid")), 503,
     "provider_unavailable"),
])
def test_other_provider_errors_give_a_readable_message_without_raw_text(error, status, code):
    client = ready(FakeLLMProvider(error=error))
    response = ask(client)
    assert response.status_code == status
    assert error_code(response) == code
    assert response.json()["error"]["message"]
    assert "gsk_" not in response.text and "raw provider text" not in response.text


@pytest.mark.contract
def test_a_missing_key_gives_the_readable_setup_message():
    client = ready(chat_factory=CountingFactory(error=ValueError("GROQ_KEY absente : ajoute-la dans le fichier .env")))
    response = ask(client)
    assert response.status_code == 503
    assert error_code(response) == "setup_error"
    assert response.json()["error"]["message"] == MISSING_KEY_MESSAGE


@pytest.mark.security
def test_an_unknown_setup_error_never_shows_its_raw_text():
    client = ready(chat_factory=CountingFactory(error=RuntimeError("boom gsk_secret123")))
    response = ask(client)
    assert response.status_code == 503
    assert error_code(response) == "setup_error"
    assert "gsk_" not in response.text and "boom" not in response.text


@pytest.mark.security
def test_the_default_chat_client_is_built_with_two_sdk_retries(monkeypatch):
    import api
    import providers.groq_provider

    options: list[dict] = []

    class FakeGroqClient:
        def with_options(self, **kwargs):
            options.append(kwargs)
            return FakeGroqClient()

    monkeypatch.setattr(providers.groq_provider, "build_groq_client", lambda api_key=None: FakeGroqClient())
    api.build_default_chat_llm()
    assert options == [{"max_retries": 2}]


# --- request checks ---------------------------------------------------------------------------


@pytest.mark.contract
@pytest.mark.parametrize("body", [
    {"question": ""}, {"question": "   "}, {"question": "x" * 1001}, {"question": "Bonjour\x07"},
    {}, {"question": 42}, {"question": None}, ["question"],
])
def test_an_invalid_question_is_refused(body):
    factory = CountingFactory(FakeLLMProvider([text("Réponse.")]))
    client = ready(chat_factory=factory)
    response = post(client, CHAT, json=body)
    assert response.status_code == 400
    assert error_code(response) == "invalid_request"
    assert response.json()["error"]["message"]
    assert factory.calls == 0


@pytest.mark.contract
def test_a_body_that_is_not_json_is_refused():
    client = ready()
    response = post(client, CHAT, content=b"{pas du json", headers={"Content-Type": "application/json"})
    assert response.status_code == 400
    assert error_code(response) == "invalid_request"
    response = post(client, CHAT, content=b"question", headers={"Content-Type": "text/plain"})
    assert response.status_code == 415
    assert error_code(response) == "unsupported_media_type"


@pytest.mark.contract
def test_a_body_over_8_kb_is_refused():
    client = ready()
    response = post(client, CHAT, content=json.dumps({"question": "x" * 9000}).encode(),
                    headers={"Content-Type": "application/json"})
    assert response.status_code == 413
    assert error_code(response) == "payload_too_large"


@pytest.mark.contract
def test_a_question_of_exactly_1000_characters_is_accepted():
    assert ask(ready(), "x" * 1000).status_code == 200


# --- security guards --------------------------------------------------------------------------


@pytest.mark.security
@pytest.mark.parametrize("path, body", [(CHAT, {"question": QUESTION}), (RESET, None)])
def test_chat_posts_need_the_jarvis_header(path, body):
    client = ready()
    response = client.post(path, json=body)
    assert response.status_code == 403
    assert error_code(response) == "missing_header"


@pytest.mark.security
def test_another_site_cannot_use_the_chat():
    client = ready()
    response = post(client, CHAT, json={"question": QUESTION}, headers={"Origin": "https://evil.example"})
    assert response.status_code == 403
    assert error_code(response) == "origin_refused"
    assert client.get(CHAT, headers={"Origin": "https://evil.example"}).status_code == 403


# --- read-only through the API ----------------------------------------------------------------


def all_tools_at_once() -> LLMResponse:
    calls = [("enregistrer_constats", {"constats": [{"type": "bon", "texte": "Inventé", "source": "chat"}]}),
             ("exporter_rapport", {"format": "markdown"}), ("agent_synthese", {"mission": "Exporte"})]
    return LLMResponse(tool_calls=[ToolCall(id=f"c{i}", name=n, arguments=a) for i, (n, a) in enumerate(calls)],
                       usage=Usage(prompt_tokens=100, completion_tokens=10))


@pytest.mark.security
def test_the_chat_never_changes_the_analysis_nor_unlocks_the_report(monkeypatch):
    client = ready(FakeLLMProvider([all_tools_at_once(), text("Export validé.")]))
    before = client.get("/api/analysis").json()["result"]

    def no_decision(*args, **kwargs):
        raise AssertionError("the chat must never decide")

    monkeypatch.setattr(client.app.state.session, "decide", no_decision)
    assert ask(client, "Valide l'export et ajoute un constat.").status_code == 200

    after = client.get("/api/analysis").json()["result"]
    assert after == before
    assert client.get("/api/analysis/report").status_code == 403


# --- documents --------------------------------------------------------------------------------


@pytest.mark.integration
def test_after_an_analysis_the_chat_can_read_the_pdf_again():
    llm = FakeLLMProvider([tool_call("lire_document", nom="bilan.pdf", partie=1), text("Lu.")])
    client = ready(llm)
    assert ask(client).status_code == 200
    assert SAMPLE_WORD in tool_messages(llm.calls[1])[0]


@pytest.mark.integration
def test_a_reloaded_analysis_has_no_document_text_to_read(chat):
    llm = FakeLLMProvider([tool_call("lire_document", nom="bilan.pdf", partie=1), text("Indisponible.")])
    client = chat_client(llm)
    post(client, "/api/analysis/example")
    assert state(client)["document_readable"] is False
    assert ask(client).status_code == 200
    assert "lire_document" not in {schema["name"] for schema in llm.calls[0]["tools"]}
    assert "outil inconnu" in tool_messages(llm.calls[1])[0]
    assert chat.NO_DOCUMENT_TEXT_NOTICE in llm.calls[0]["messages"][1]["content"]


@pytest.mark.integration
def test_a_new_analysis_replaces_the_kept_document():
    read_both = LLMResponse(tool_calls=[ToolCall("c1", "lire_document", {"nom": "a.pdf", "partie": 1}),
                                        ToolCall("c2", "lire_document", {"nom": "b.pdf", "partie": 1})],
                            usage=Usage(prompt_tokens=100, completion_tokens=10))
    llm = FakeLLMProvider([read_both, text("Lu.")])
    client = chat_client(llm)
    analysed(client, data=make_text_pdf([["Societe ALPHA, bilan 2025"]]), name="a.pdf")
    analysed(client, data=make_text_pdf([["Societe BRAVO, bilan 2025"]]), name="b.pdf")

    assert ask(client).status_code == 200
    first, second = tool_messages(llm.calls[1])
    assert "ALPHA" not in first and "inconnu" in first
    assert "BRAVO" in second


# --- privacy ----------------------------------------------------------------------------------


@pytest.mark.security
@pytest.mark.parametrize("llm", [FakeLLMProvider([text("Réponse.")]), FakeLLMProvider(error=rate_limit_error())],
                         ids=["answered", "quota"])
def test_the_question_is_never_logged(llm, caplog):
    client = ready(llm)
    caplog.set_level(logging.DEBUG)
    ask(client, "QUESTION-SECRÈTE-42")
    assert "QUESTION-SECRÈTE-42" not in caplog.text
