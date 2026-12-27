"""Duration log lines: tool_call, agent_done, duration_ms in analysis_done (identifiers and numbers only)."""

import logging
import re
import time

import api_session
import pytest
from agents.agent import Agent, RunState
from agents.loop import AgentLoop
from agents.orchestrator import run_analysis
from agents.tools import Tool, ToolRegistry
from fakes import FakeLLMProvider
from providers.base import LLMResponse, ToolCall, Usage
from test_agents_orchestrator import FINAL_ANSWER

PRIVATE_TEXT = "contenu prive du test"
USER = [{"role": "user", "content": PRIVATE_TEXT}]


def tool_call(name, call_id="c1", **arguments):
    return LLMResponse(tool_calls=[ToolCall(call_id, name, arguments)], usage=Usage(10, 5), finish_reason="tool_calls")


def text(answer):
    return LLMResponse(text=answer, usage=Usage(10, 5), finish_reason="stop")


def registry():
    tools = ToolRegistry()
    tools.register(Tool("echo", "renvoie", {"type": "object", "properties": {"x": {"type": "string"}}},
                        lambda x="": x))
    tools.register(Tool("panne", "échoue", {"type": "object", "properties": {}},
                        lambda: (_ for _ in ()).throw(RuntimeError(PRIVATE_TEXT))))
    return tools


def lines(caplog, prefix):
    return [r.getMessage() for r in caplog.records if r.getMessage().startswith(prefix + " ")]


@pytest.mark.unit
def test_one_tool_call_line_per_tool_with_ok_true_or_false(caplog):
    llm = FakeLLMProvider([tool_call("echo", x=PRIVATE_TEXT), tool_call("panne", call_id="c2"),
                           tool_call("inconnu", call_id="c3"), text("Fin.")])
    with caplog.at_level(logging.INFO, logger="agents.loop"):
        AgentLoop(llm, registry(), agent_name="bilan").run(USER)
    found = lines(caplog, "tool_call")
    assert len(found) == 3
    assert re.fullmatch(r"tool_call tool=echo agent=bilan duration_ms=\d+ ok=true", found[0])
    assert re.fullmatch(r"tool_call tool=panne agent=bilan duration_ms=\d+ ok=false", found[1])
    assert re.fullmatch(r"tool_call tool=inconnu agent=bilan duration_ms=\d+ ok=false", found[2])
    assert PRIVATE_TEXT not in "\n".join(found)
    assert lines(caplog, "agent_tool") == []   # replaced by tool_call


@pytest.mark.unit
def test_agent_done_gives_duration_and_model_calls(caplog):
    llm = FakeLLMProvider([tool_call("echo", x="a"), text("Fin.")])
    with caplog.at_level(logging.INFO, logger="agents.agent"):
        Agent("bilan", "prompt", registry(), llm, record_findings=False).run(PRIVATE_TEXT, RunState())
    found = lines(caplog, "agent_done")
    assert len(found) == 1
    assert re.fullmatch(r"agent_done agent=bilan duration_ms=\d+ llm_calls=2", found[0])


@pytest.mark.unit
def test_agent_done_is_logged_even_when_the_agent_fails(caplog):
    llm = FakeLLMProvider(error=RuntimeError(PRIVATE_TEXT))
    with caplog.at_level(logging.INFO, logger="agents.agent"), pytest.raises(RuntimeError):
        Agent("interne", "prompt", registry(), llm).run("tâche", RunState())
    found = lines(caplog, "agent_done")
    assert found and re.fullmatch(r"agent_done agent=interne duration_ms=\d+ llm_calls=0", found[0])
    assert PRIVATE_TEXT not in found[0]


@pytest.mark.integration
def test_every_agent_of_an_analysis_logs_agent_done_and_the_analysis_its_duration(caplog):
    # QUA-02: a silent specialist (constats_minimum 0) and three sections: no retry nor rewrite
    spec = {"name": "bilan", "description": "agent bilan", "system_prompt": "prompt bilan", "tools": [],
            "constats_minimum": 0}
    llm = FakeLLMProvider([tool_call("agent_bilan", mission="m"), text("Rien."), text(FINAL_ANSWER)])
    with caplog.at_level(logging.INFO):
        run_analysis("Analyse", llm, specialists=[spec])
    agents = [re.search(r"agent=(\w+)", line).group(1) for line in lines(caplog, "agent_done")]
    assert agents == ["bilan", "orchestrateur"]   # the specialist ends inside the orchestrator run
    done = [line for line in lines(caplog, "analysis_done") if "llm_calls=" in line]
    assert len(done) == 1 and re.search(r" duration_ms=\d+$", done[0])


@pytest.mark.integration
def test_the_api_session_logs_the_duration_seen_by_the_screen(monkeypatch, caplog):
    monkeypatch.setattr(api_session, "run_analysis",
                        lambda request, llm, documents=None, llm_for_role=None: api_session.AnalysisResult(answer="ok"))
    session = api_session.AnalysisSession(lambda: FakeLLMProvider())
    session._started = time.monotonic()   # set by start() before the worker runs
    with caplog.at_level(logging.INFO, logger="echo.api"):
        session._run("bilan.pdf", b"", session.get_llm())
    found = lines(caplog, "analysis_done")
    assert len(found) == 1
    assert re.fullmatch(r"analysis_done error_code=- calls=0 duration_ms=\d+", found[0])
    assert int(found[0].rsplit("=", 1)[1]) < 60_000
