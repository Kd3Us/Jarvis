"""QUA-08: the provider is changed in the settings, and nowhere else (docs/PROVIDERS.md).

The same analysis and the same question go through the real API, the real factory and the real adapter of each provider:
Groq with its SDK, Together with ``http.client``. Between the two runs, only ``LLM_PROVIDER`` and the key change. The
network is replaced under both libraries by one scripted model, which answers in the format of the provider that is
asked: a stream of fragments for Together, one JSON document for Groq. Written before the page (D13).
"""

from __future__ import annotations

import ast
import http.client
import json
from pathlib import Path

import config
import groq
import httpx
import pytest
from agents.loop import AgentLoop
from agents.tools import Tool, ToolRegistry
from api import create_app
from extraction_fakes import MappingLLM, demo_fields
from fastapi.testclient import TestClient
from providers.base import LLMResponse
from providers.errors import ProviderConnectionError, ProviderTimeout
from providers.groq_provider import GroqLLMProvider
from providers.together_provider import TogetherLLMProvider
from services.error_translator import translate
from test_api import BASE_URL, ECHO, wait_done
from test_end_to_end_integration import PipelineLLM, agents_llm, upload, v2
from test_together_provider import (
    FakeStream,
    FakeTransport,
    finish,
    reasoning,
    sse,
    tool,
    usage,
)
from test_together_provider import error as http_error
from test_together_provider import text as piece

BACKEND = Path(__file__).resolve().parents[1] / "backend"
PAGE = BACKEND.parent / "docs" / "PROVIDERS.md"
# The only settings that change between the two runs
SETTINGS = {"together": {"LLM_PROVIDER": "together", "TOGETHER_API_KEY": "compte-de-test"},
            "groq": {"LLM_PROVIDER": "groq", "GROQ_KEY": "compte-de-test"}}
QUESTION = "Quel est le montant de mon découvert ?"


# --- one model behind two providers ----------------------------------------------------------------------


def as_stream(answer: LLMResponse) -> list[bytes]:
    """Together: fragments. The arguments of a tool call arrive in pieces, found by their index."""
    chunks = [reasoning("reasoning", "je réfléchis"), *(piece(part) for part in (answer.text[:9], answer.text[9:]) if part)]
    for index, call in enumerate(answer.tool_calls):
        arguments = json.dumps(call.arguments, ensure_ascii=False)
        chunks += [tool(index, call.id, call.name, arguments[:7]), tool(index, arguments=arguments[7:])]
    return sse(*chunks, finish("tool_calls" if answer.tool_calls else "stop"), usage())


def as_document(answer: LLMResponse, model: str) -> dict:
    """Groq: the whole answer at once."""
    calls = [{"id": call.id, "type": "function", "function": {"name": call.name, "arguments": json.dumps(call.arguments)}}
             for call in answer.tool_calls]
    message = {"role": "assistant", "content": answer.text or None, **({"tool_calls": calls} if calls else {})}
    return {"id": "x", "object": "chat.completion", "created": 1, "model": model,
            "choices": [{"index": 0, "message": message, "finish_reason": "tool_calls" if calls else "stop"}],
            "usage": {"prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15}}


class Providers:
    """The two servers. ``requests``: (host, body) of every call received."""

    def __init__(self, monkeypatch):
        self.model = PipelineLLM(MappingLLM(demo_fields()), agents_llm())
        self.requests: list[tuple[str, dict]] = []
        providers = self

        class Connection:
            """In the place of ``http.client.HTTPSConnection``."""
            sock = None

            def __init__(self, host, *_args, **_kwargs):
                self.host = host

            def connect(self):
                if self.host != "api.together.ai":
                    raise OSError("no network in the tests")

            def request(self, _method, _path, body, headers):
                assert headers["Authorization"] == "Bearer compte-de-test"
                self.lines = as_stream(providers.answer(self.host, json.loads(body)))

            def getresponse(self):
                stream = FakeStream(lines=self.lines)
                stream.getheaders = list
                return stream

            def close(self):
                pass

        def handle(_transport, request: httpx.Request) -> httpx.Response:
            assert request.headers["Authorization"] == "Bearer compte-de-test"
            body = json.loads(request.content)
            return httpx.Response(200, json=as_document(providers.answer(request.url.host, body), body["model"]))

        monkeypatch.setattr(http.client, "HTTPSConnection", Connection)
        monkeypatch.setattr(httpx.HTTPTransport, "handle_request", handle)

    def answer(self, host: str, body: dict) -> LLMResponse:
        self.requests.append((host, body))
        if body["messages"][-1]["content"].endswith(QUESTION):
            return LLMResponse(text="Votre découvert est de 635 900 € (bilan.pdf, p. 1).")
        return self.model.complete(body["messages"], tools=body.get("tools"))


def run(provider: str, monkeypatch) -> tuple[dict, str, list[tuple[str, dict]]]:
    """What the user sees, the answer of the chat, and the requests received by the provider."""
    for name in (*config.MODEL_VARIABLES.values(), "LLM_PROVIDER", "TOGETHER_API_KEY", "GROQ_KEY", "GROQ_BASE_URL",
                 "TOGETHER_REQUEST_TOKEN_LIMIT"):      # an earlier test may have loaded the .env of the computer
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(config, "LLM_REASONING_EFFORT", "none")      # read when config is imported
    monkeypatch.setattr("dotenv.load_dotenv", lambda *_args, **_kwargs: False)
    for name, value in SETTINGS[provider].items():
        monkeypatch.setenv(name, value)
    server = Providers(monkeypatch)
    client = TestClient(create_app(), base_url=BASE_URL)
    assert upload(client).status_code == 202
    assert wait_done(client)["status"] == "terminee"
    result = v2(client)
    answer = client.post("/api/analysis/chat", json={"question": QUESTION}, headers=ECHO)
    assert answer.status_code == 200, answer.text
    seen = {name: result[name] for name in ("error", "incomplete", "findings", "answer", "limits", "fictitious_agents")}
    seen["pending"] = [(action["tool"], action["status"]) for action in result["pending_actions"]]
    seen["steps"] = [(step["agent"], step["tool"], step["event"]) for step in result["trace"]]
    return seen, answer.json()["answer"]["text"], server.requests


# --- 1. the swap -------------------------------------------------------------------------------------------


@pytest.mark.integration
def test_the_same_analysis_and_the_same_question_with_the_other_provider(monkeypatch):
    with monkeypatch.context() as patch:
        together, together_answer, together_requests = run("together", patch)
    with monkeypatch.context() as patch:
        on_groq, groq_answer, groq_requests = run("groq", patch)

    assert together["error"] is None and len(together["findings"]) >= 6
    assert on_groq == together
    assert groq_answer == together_answer == "Votre découvert est de 635 900 € (bilan.pdf, p. 1)."
    assert {host for host, _body in together_requests} == {"api.together.ai"}
    assert {host for host, _body in groq_requests} == {"api.groq.com"}
    # The same conversation: messages and tools are identical, only the settings of the request differ
    assert [(body["messages"], body.get("tools")) for _host, body in groq_requests] == [
        (body["messages"], body.get("tools")) for _host, body in together_requests]


@pytest.mark.integration
def test_each_provider_gets_its_own_models_and_its_own_options(monkeypatch):
    with monkeypatch.context() as patch:
        _seen, _answer, together_requests = run("together", patch)
    with monkeypatch.context() as patch:
        _seen, _answer, groq_requests = run("groq", patch)
    bodies = [body for _host, body in together_requests]
    assert {body["model"] for body in bodies} == {config.TOGETHER_AGENTS_MODEL, config.TOGETHER_RESEARCH_MODEL}
    assert all(body["stream"] is True and body["stream_options"] == {"include_usage": True} for body in bodies)
    assert not any("reasoning_effort" in body for body in bodies)
    assert {body["max_tokens"] for body in bodies} == {4096, 2048}
    bodies = [body for _host, body in groq_requests]
    assert {body["model"] for body in bodies} == {config.GROQ_DEFAULT_MODEL}
    assert not any("stream" in body for body in bodies)
    assert {body["reasoning_effort"] for body in bodies} == {"none"}
    assert {body["max_tokens"] for body in bodies} == {4096, 1500, 1000, 1024}


# --- 2. the differences that the adapters hide --------------------------------------------------------------------


def on_together(*outcomes) -> TogetherLLMProvider:
    return TogetherLLMProvider("compte-de-test", "modele", transport=FakeTransport(*outcomes), max_retries=0)


def on_groq(answer) -> GroqLLMProvider:
    client = groq.Groq(api_key="compte-de-test", max_retries=0, http_client=httpx.Client(transport=httpx.MockTransport(answer)))
    return GroqLLMProvider(client, "modele")


def failure(provider) -> str:
    with pytest.raises(Exception) as raised:
        provider.complete([{"role": "user", "content": "x"}])
    return translate(raised.value).code.value


@pytest.mark.integration
@pytest.mark.parametrize(("status", "code"), [(401, "AUTH_INVALID"), (408, "PROVIDER_TIMEOUT"), (413, "REQUEST_TOO_LARGE"),
                                              (429, "RATE_LIMIT"), (500, "PROVIDER_UNAVAILABLE"), (503, "PROVIDER_UNAVAILABLE")])
def test_the_same_failure_gives_the_same_message(status, code):
    assert failure(on_together(http_error(status))) == code
    assert failure(on_groq(lambda _request: httpx.Response(status, json={"error": {"message": "x"}}))) == code


@pytest.mark.integration
def test_no_answer_and_no_network_give_the_same_message():
    def late(request):
        raise httpx.ReadTimeout("x", request=request)

    def cut(request):
        raise httpx.ConnectError("x", request=request)

    assert failure(on_together(ProviderTimeout("idle"))) == failure(on_groq(late)) == "PROVIDER_TIMEOUT"
    assert failure(on_together(ProviderConnectionError("gaierror"))) == failure(on_groq(cut)) == "PROVIDER_UNAVAILABLE"


@pytest.mark.contract
@pytest.mark.parametrize(("status", "together", "on_groq_code"), [
    (402, "CREDIT_EXHAUSTED", "UNKNOWN"), (403, "MODEL_ACCESS_DENIED", "AUTH_INVALID"), (404, "MODEL_NOT_FOUND", "UNKNOWN")])
def test_the_failures_that_only_together_names(status, together, on_groq_code):
    """Written in the page: these three statuses are about the credits and the models of a Together account."""
    assert failure(on_together(http_error(status))) == together
    assert failure(on_groq(lambda _request: httpx.Response(status, json={"error": {"message": "x"}}))) == on_groq_code
    assert f"| {status} |" in PAGE.read_text(encoding="utf-8")


@pytest.mark.integration
@pytest.mark.parametrize("provider", ["together", "groq"])
def test_arguments_that_are_not_json_go_back_to_the_model(provider):
    """The two formats send the arguments of a tool as text, and a model can write it badly."""
    broken = '{"page": '
    calls = [{"id": "c1", "type": "function", "function": {"name": "lire", "arguments": broken}}]
    documents = [{"role": "assistant", "content": None, "tool_calls": calls}, {"role": "assistant", "content": "Fini."}]
    llm = on_together(FakeStream(lines=sse(tool(0, "c1", "lire", broken), finish("tool_calls"), usage())),
                      FakeStream(lines=sse(piece("Fini."), finish(), usage()))) if provider == "together" else on_groq(
        lambda _request: httpx.Response(200, json={"choices": [{"index": 0, "finish_reason": "stop", "message": documents.pop(0)}]}))
    registry = ToolRegistry()
    registry.register(Tool("lire", "Lit.", {"type": "object", "properties": {"page": {"type": "integer"}}}, lambda page: page))
    result = AgentLoop(llm, registry).run([{"role": "user", "content": "x"}])
    assert [(step.event, step.error_code) for step in result.trace] == [("erreur", "ARGUMENTS_UNREADABLE")]
    assert result.text == "Fini."


# --- 3. what makes them replaceable --------------------------------------------------------------------------------


@pytest.mark.contract
def test_only_the_adapter_and_the_translation_of_errors_know_a_provider_library():
    """The agents, the chat and the extraction only know ``LLMProvider``. ``llm_agent.py`` is the chat of part 1."""
    libraries = {"groq", "httpx", "openai", "together"}
    users = set()
    for path in BACKEND.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = ([alias.name for alias in node.names] if isinstance(node, ast.Import)
                     else [node.module or ""] if isinstance(node, ast.ImportFrom) and not node.level else [])
            if libraries & {name.split(".")[0] for name in names}:
                users.add(path.relative_to(BACKEND).as_posix())
    assert users == {"providers/groq_provider.py", "services/error_translator.py", "api.py", "llm_agent.py"}


@pytest.mark.contract
def test_the_agents_and_the_extraction_do_not_import_an_adapter():
    """Only ``chat.build_chat_llm``, which builds the provider of the chat, names one."""
    users = set()
    for path in [*(BACKEND / "agents").rglob("*.py"), *(BACKEND / "extraction").rglob("*.py")]:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = ([alias.name for alias in node.names] if isinstance(node, ast.Import)
                     else [f"{node.module}.{alias.name}" for alias in node.names] if isinstance(node, ast.ImportFrom) else [])
            if any(name.startswith(("providers.groq_provider", "providers.together_provider")) for name in names):
                users.add(path.relative_to(BACKEND).as_posix())
    assert users == {"agents/chat.py"}


@pytest.mark.contract
def test_the_page_names_every_setting_that_changes_the_provider():
    page = PAGE.read_text(encoding="utf-8")
    for name in {name for settings in SETTINGS.values() for name in settings} | {config.GROQ_DEFAULT_MODEL}:
        assert f"`{name}`" in page or name in page
