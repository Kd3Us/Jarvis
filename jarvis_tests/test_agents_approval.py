"""Phase 2 : ApprovalGate, ToolRegistry, AgentLoop (UC11, UC10 ; tâches 51-57, 62-65).

Taken from the TDD suite. Changes: imports adapted to this repo
(agents.errors, fakes), RunCodeTool section and FakeSandbox left out (out of scope).
"""

import pytest
from agents.errors import ApprovalNotPendingError, UnknownToolError
from fakes import FakeLLMProvider
from providers.base import LLMResponse, ToolCall

# --- ApprovalGate ---------------------------------------------------------------


@pytest.mark.unit
def test_new_request_is_pending():
    from agents.approval import ApprovalGate

    gate = ApprovalGate()
    request_id = gate.request("Exécuter le code d'analyse")
    assert gate.status(request_id) == "pending"


@pytest.mark.unit
def test_approve_and_reject_change_the_status():
    from agents.approval import ApprovalGate

    gate = ApprovalGate()
    first, second = gate.request("a"), gate.request("b")
    gate.approve(first)
    gate.reject(second)
    assert gate.status(first) == "approved"
    assert gate.status(second) == "rejected"


@pytest.mark.unit
def test_a_decision_cannot_be_changed_once_taken():
    from agents.approval import ApprovalGate

    gate = ApprovalGate()
    request_id = gate.request("a")
    gate.approve(request_id)
    with pytest.raises(ApprovalNotPendingError):
        gate.reject(request_id)


@pytest.mark.unit
def test_deciding_an_unknown_request_is_an_error():
    from agents.approval import ApprovalGate

    with pytest.raises(ApprovalNotPendingError):
        ApprovalGate().approve("n'existe-pas")


# --- ToolRegistry ---------------------------------------------------------------


def echo_tool():
    from agents.tools import Tool

    class EchoTool(Tool):
        name = "echo"

        def schema(self):
            return {
                "name": "echo",
                "description": "Renvoie le texte reçu",
                "parameters": {"type": "object", "properties": {"text": {"type": "string"}}},
            }

        def execute(self, arguments):
            return arguments["text"]

    return EchoTool()


@pytest.mark.unit
def test_registry_runs_a_registered_tool_by_name():
    from agents.tools import ToolRegistry

    registry = ToolRegistry()
    registry.register(echo_tool())
    assert registry.run("echo", {"text": "salut"}) == "salut"


@pytest.mark.unit
def test_registry_exposes_the_schemas_of_its_tools_only():
    from agents.tools import ToolRegistry

    registry = ToolRegistry()
    registry.register(echo_tool())
    assert [schema["name"] for schema in registry.schemas()] == ["echo"]


@pytest.mark.unit
def test_registry_rejects_an_unknown_tool():
    from agents.tools import ToolRegistry

    with pytest.raises(UnknownToolError):
        ToolRegistry().run("inconnu", {})


# --- AgentLoop ------------------------------------------------------------------


def tool_call_response(name="echo", text="hi"):
    return LLMResponse(tool_calls=[ToolCall(id="call-1", name=name, arguments={"text": text})])


def build_loop(llm, max_turns=3):
    from agents.loop import AgentLoop
    from agents.tools import ToolRegistry

    registry = ToolRegistry()
    registry.register(echo_tool())
    return AgentLoop(llm=llm, registry=registry, max_turns=max_turns)


@pytest.mark.integration
def test_loop_returns_directly_when_the_model_answers_without_a_tool():
    llm = FakeLLMProvider(replies=[LLMResponse(text="Réponse directe")])
    result = build_loop(llm).run([{"role": "user", "content": "Salut"}])
    assert result.text == "Réponse directe"
    assert result.stop_reason == "final"
    assert len(llm.calls) == 1


@pytest.mark.integration
def test_loop_executes_the_requested_tool_and_feeds_the_result_back():
    llm = FakeLLMProvider(replies=[tool_call_response(text="hi"), LLMResponse(text="Terminé")])
    result = build_loop(llm).run([{"role": "user", "content": "Fais un écho"}])
    assert result.text == "Terminé"
    assert len(llm.calls) == 2
    assert "hi" in str(llm.calls[1]["messages"])


@pytest.mark.integration
@pytest.mark.security
def test_loop_stops_at_the_maximum_number_of_turns():
    llm = FakeLLMProvider(replies=[tool_call_response()])
    result = build_loop(llm, max_turns=3).run([{"role": "user", "content": "boucle"}])
    assert len(llm.calls) == 3
    assert result.stop_reason == "max_turns"


@pytest.mark.integration
def test_loop_survives_a_request_for_an_unknown_tool():
    llm = FakeLLMProvider(replies=[tool_call_response(name="inexistant"), LLMResponse(text="Je continue sans")])
    result = build_loop(llm).run([{"role": "user", "content": "x"}])
    assert result.text == "Je continue sans"


@pytest.mark.integration
def test_loop_trace_lists_the_tools_called_in_order():
    llm = FakeLLMProvider(replies=[tool_call_response(), LLMResponse(text="ok")])
    result = build_loop(llm).run([{"role": "user", "content": "x"}])
    assert [step.tool for step in result.trace] == ["echo"]
