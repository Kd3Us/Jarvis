"""Progress of a running analysis: the tools the model asked for (``ProgressLLM.on_tools``).

The « analyse en cours » screen tells what Jarvis does from these real events only.
"""

from __future__ import annotations

import pytest
from analysis_view import ProgressLLM
from api_session import AnalysisSession
from providers.base import LLMResponse, ToolCall
from test_analysis_view import BILAN_PROMPT, RecordingLLM, system
from test_api import (
    WAIT_SECONDS,
    BlockingLLM,
    client_for,
    no_real_client,  # noqa: F401 - autouse fixture: no Groq client, no .env
    upload,
    wait_done,
)
from test_app import fake_llm


def offered(*names: str) -> list[dict]:
    """Tool schemas as the loop sends them to the provider."""
    return [{"type": "function", "function": {"name": name, "parameters": {}}} for name in names]


def asking(*names: str) -> LLMResponse:
    return LLMResponse(tool_calls=[ToolCall(id=str(i), name=name) for i, name in enumerate(names)])


def no_progress(agent: str, number: int) -> None:
    return None


@pytest.mark.unit
def test_the_requested_tools_come_with_the_number_of_their_call():
    seen = []
    llm = ProgressLLM(RecordingLLM(asking("lire_document", "calculer")), no_progress,
                      on_tools=lambda number, names: seen.append((number, names)))
    llm.complete(system(BILAN_PROMPT), tools=offered("lire_document", "calculer"))
    llm.complete(system(BILAN_PROMPT), tools=offered("lire_document", "calculer"))
    assert seen == [(1, ["lire_document", "calculer"]), (2, ["lire_document", "calculer"])]


@pytest.mark.unit
def test_a_tool_that_was_not_offered_to_the_call_is_dropped():
    seen = []
    llm = ProgressLLM(RecordingLLM(asking("outil_invente", "calculer")), no_progress,
                      on_tools=lambda number, names: seen.append(names))
    llm.complete(system(BILAN_PROMPT), tools=offered("calculer"))
    llm.complete(system(BILAN_PROMPT), tools=None)
    assert seen == [["calculer"], []]


@pytest.mark.unit
def test_a_failing_tools_display_never_breaks_the_analysis():
    def broken(number, names):
        raise RuntimeError("affichage cassé")

    reply = asking("calculer")
    inner = RecordingLLM(reply)
    assert ProgressLLM(inner, no_progress, on_tools=broken).complete(
        system(BILAN_PROMPT), tools=offered("calculer")) is reply
    assert len(inner.calls) == 1


@pytest.mark.unit
def test_without_on_tools_the_wrapper_behaves_as_before():
    seen = []
    reply = asking("calculer")
    llm = ProgressLLM(RecordingLLM(reply), lambda agent, number: seen.append((agent, number)))
    assert llm.on_tools is None
    assert llm.complete(system(BILAN_PROMPT), tools=offered("calculer")) is reply
    assert seen == [("bilan", 1)]


@pytest.mark.unit
def test_wrap_shares_on_tools_and_the_call_counter():
    seen = []
    first = ProgressLLM(RecordingLLM(asking("calculer")), no_progress, specialists=[],
                        on_tools=lambda number, names: seen.append((number, names)))
    other = first.wrap(RecordingLLM(asking("lire_table")))
    first.complete(system("prompt"), tools=offered("calculer"))
    other.complete(system("prompt"), tools=offered("lire_table"))
    assert other.on_tools is first.on_tools
    assert seen == [(1, ["calculer"]), (2, ["lire_table"])]


@pytest.mark.unit
def test_nothing_is_reported_when_the_model_raises():
    seen = []
    failure = RuntimeError("rate limited")
    llm = ProgressLLM(RecordingLLM(error=failure), no_progress,
                      on_tools=lambda number, names: seen.append(names))
    with pytest.raises(RuntimeError) as raised:
        llm.complete(system(BILAN_PROMPT), tools=offered("calculer"))
    assert raised.value is failure
    assert seen == []


@pytest.mark.unit
def test_the_session_ignores_tools_of_an_unknown_call():
    session = AnalysisSession(llm_factory=lambda: RecordingLLM())
    session._on_progress("bilan", 1)
    session._on_tools(7, ["calculer"])
    assert session.snapshot()["progress"] == [{"agent": "bilan", "call_number": 1}]
    session._on_tools(1, ["calculer"])
    assert session.snapshot()["progress"] == [{"agent": "bilan", "call_number": 1, "tools": ["calculer"]}]


@pytest.mark.contract
def test_progress_gives_the_requested_tools_once_the_model_answered():
    blocking = BlockingLLM(fake_llm())
    client = client_for(blocking)
    try:
        assert upload(client).status_code == 202
        assert blocking.started.wait(WAIT_SECONDS)
        running = client.get("/api/analysis").json()
        assert running["progress"] == [{"agent": "orchestrateur", "call_number": 1}]   # no « tools » yet
    finally:
        blocking.release.set()
    view = wait_done(client)
    steps = view["progress"]
    assert all(isinstance(step["tools"], list) for step in steps)
    assert all(isinstance(name, str) for step in steps for name in step["tools"])
    assert steps[0]["agent"] == "orchestrateur"
    assert "agent_bilan" in steps[0]["tools"]
