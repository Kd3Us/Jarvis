"""MVP-20: Groq HTTP 413 « Request too large » gets its own error code, and the API
preloads the embedder in the background. Fake providers, no network."""

import groq
import httpx
import pytest
from agents.agent import RunState
from agents.orchestrator import AgentTool, run_analysis
from analysis_view import error_message
from api import create_app
from fastapi.testclient import TestClient
from services.error_translator import (
    ErrorCode,
    RequestTooLargeError,
    from_status,
    translate,
)
from services.retry import RetryPolicy
from test_agents_orchestrator import RoutedFakeLLM, spec, text, tool_call, tool_results

SECRET = "gsk_secret413"
BASE_URL = "http://127.0.0.1:8000"


def too_large_error() -> groq.APIStatusError:
    request = httpx.Request("POST", "https://example.invalid/chat")
    response = httpx.Response(413, request=request)
    body = {"error": {"message": f"Request too large on tokens per minute (TPM) {SECRET}",
                      "type": "tokens", "code": "rate_limit_exceeded"}}
    return groq.APIStatusError(f"Error code: 413 {SECRET}", response=response, body=body)


# --- translation ------------------------------------------------------------------------------


@pytest.mark.unit
def test_413_has_its_own_code():
    assert ErrorCode.REQUEST_TOO_LARGE.value == "REQUEST_TOO_LARGE"
    assert isinstance(from_status(413), RequestTooLargeError)


@pytest.mark.unit
def test_groq_413_is_translated_without_the_raw_text():
    error = translate(too_large_error())
    assert isinstance(error, RequestTooLargeError)
    assert error.code == ErrorCode.REQUEST_TOO_LARGE
    assert SECRET not in error.user_message
    assert "trop volumineuse" in error.user_message


@pytest.mark.unit
def test_other_4xx_statuses_stay_unknown():
    assert from_status(400).code == ErrorCode.UNKNOWN
    assert from_status(422).code == ErrorCode.UNKNOWN


@pytest.mark.unit
def test_413_is_never_retried():
    attempts = []

    def call():
        attempts.append(1)
        raise too_large_error()

    with pytest.raises(RequestTooLargeError):
        RetryPolicy(max_attempts=3, sleep=lambda _: None).run(call)
    assert attempts == [1]


# --- specialist and analysis --------------------------------------------------------------------


@pytest.mark.integration
def test_specialist_413_marks_the_analysis_incomplete_and_tells_the_orchestrator():
    specs = [spec("interne")]
    llm = RoutedFakeLLM(specs, orchestrator=[tool_call("agent_interne", mission="m"), text("fin")],
                        interne=[too_large_error()])
    result = run_analysis("Analyse", llm, specialists=specs)

    sent_back = tool_results(llm.calls_of("orchestrateur")[1])[0]
    assert RequestTooLargeError.user_message in sent_back["erreur"]
    assert SECRET not in str(llm.calls)
    assert result.incomplete is True
    assert result.error_code == ""  # the analysis itself went on


@pytest.mark.integration
def test_agent_tool_raises_the_translated_413():
    state = RunState()
    llm = RoutedFakeLLM([s := spec("interne")], orchestrator=[text("o")], interne=[too_large_error()])
    with pytest.raises(RequestTooLargeError):
        AgentTool(s, llm, state).execute({"mission": "m"})
    assert state.incomplete is True


@pytest.mark.integration
def test_orchestrator_413_gives_the_dedicated_code_and_a_readable_message():
    llm = RoutedFakeLLM([], orchestrator=[too_large_error()])
    result = run_analysis("Analyse", llm, specialists=[])

    assert result.error_code == "REQUEST_TOO_LARGE"
    assert result.answer == RequestTooLargeError.user_message
    assert error_message(result) == RequestTooLargeError.user_message
    assert result.incomplete is True


# --- API: preload of the embedder ---------------------------------------------------------------


@pytest.fixture
def preloads(monkeypatch):
    import api

    started = []
    monkeypatch.setattr(api, "preload_rag_in_background", lambda: started.append(1))
    return started


@pytest.mark.contract
def test_create_app_does_not_preload_by_default(preloads):
    with TestClient(create_app(llm_factory=lambda: None), base_url=BASE_URL):
        pass
    assert preloads == []


@pytest.mark.contract
def test_create_app_can_preload_at_start(preloads):
    app = create_app(llm_factory=lambda: None, preload_rag=True)
    assert preloads == []  # nothing before the server starts
    with TestClient(app, base_url=BASE_URL):
        assert preloads == [1]


@pytest.mark.contract
def test_the_served_app_preloads():
    import api

    assert api.app.state.preload_rag is True
