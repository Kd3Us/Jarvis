"""AgentLoop rules from the MVP prompt (step 3, "Boucle")."""

import json

import pytest
from agents.loop import MAX_TOOL_RESULT_CHARS, AgentLoop
from agents.tools import Tool, ToolRegistry
from fakes import FakeLLMProvider
from providers.base import LLMResponse, ToolCall

USER = [{"role": "user", "content": "Analyse"}]


class Recorder:
    """Tool function that remembers each call."""

    def __init__(self, result="ok", error: Exception | None = None):
        self.result = result
        self.error = error
        self.calls: list[dict] = []

    def __call__(self, **arguments):
        self.calls.append(arguments)
        if self.error:
            raise self.error
        return self.result


def make_tool(func, name="lire", parameters=None, requires_confirmation=False):
    return Tool(
        name=name,
        description=f"Outil {name}",
        parameters=parameters or {"type": "object", "properties": {"x": {"type": "integer"}}},
        func=func,
        requires_confirmation=requires_confirmation,
    )


def make_loop(llm, *tools, max_turns=6, agent_name="bilan"):
    registry = ToolRegistry()
    for tool in tools:
        registry.register(tool)
    return AgentLoop(llm=llm, registry=registry, max_turns=max_turns, agent_name=agent_name)


def call(name="lire", call_id="c1", **arguments):
    return ToolCall(id=call_id, name=name, arguments=arguments)


def tool_messages(messages):
    return [m for m in messages if m["role"] == "tool"]


# --- Normal flow ------------------------------------------------------------------


@pytest.mark.integration
def test_the_tools_schemas_are_sent_to_the_model():
    llm = FakeLLMProvider(replies=[LLMResponse(text="fin")])
    loop = make_loop(llm, make_tool(Recorder()))
    loop.run(USER)
    assert [schema["name"] for schema in llm.calls[0]["tools"]] == ["lire"]


@pytest.mark.integration
def test_several_calls_in_one_response_are_all_run_and_answered_by_id():
    recorder = Recorder()
    llm = FakeLLMProvider(replies=[
        LLMResponse(tool_calls=[call(call_id="a", x=1), call(call_id="b", x=2)]),
        LLMResponse(text="fin"),
    ])
    make_loop(llm, make_tool(recorder)).run(USER)

    assert recorder.calls == [{"x": 1}, {"x": 2}]
    second_turn = llm.calls[1]["messages"]
    assert [m["role"] for m in second_turn] == ["user", "assistant", "tool", "tool"]
    assert [c.id for c in second_turn[1]["tool_calls"]] == ["a", "b"]
    assert [m["tool_call_id"] for m in tool_messages(second_turn)] == ["a", "b"]


@pytest.mark.integration
def test_the_caller_message_list_is_not_modified():
    messages = list(USER)
    llm = FakeLLMProvider(replies=[LLMResponse(tool_calls=[call(x=1)]), LLMResponse(text="fin")])
    make_loop(llm, make_tool(Recorder())).run(messages)
    assert messages == USER


# --- Errors go back to the model, nothing crashes ------------------------------------


def run_and_get_tool_content(llm, *tools):
    result = make_loop(llm, *tools).run(USER)
    return result, tool_messages(llm.calls[1]["messages"])[0]["content"]


@pytest.mark.integration
def test_unknown_tool_error_is_sent_back_to_the_model():
    llm = FakeLLMProvider(replies=[LLMResponse(tool_calls=[call(name="inexistant")]), LLMResponse(text="fin")])
    result, content = run_and_get_tool_content(llm, make_tool(Recorder()))
    assert result.text == "fin"
    assert "erreur" in content.lower()
    assert "inexistant" in content


@pytest.mark.integration
def test_arguments_that_were_not_json_are_not_executed():
    recorder = Recorder()
    bad = ToolCall(id="c1", name="lire", arguments={}, arguments_error="JSON invalide")
    llm = FakeLLMProvider(replies=[LLMResponse(tool_calls=[bad]), LLMResponse(text="fin")])
    result, content = run_and_get_tool_content(llm, make_tool(recorder))
    assert recorder.calls == []
    assert "erreur" in content.lower()
    assert result.text == "fin"


@pytest.mark.integration
@pytest.mark.parametrize(
    "arguments",
    [{}, {"x": "deux"}, {"x": 1, "y": 2}, {"x": True}],
    ids=["missing-required", "wrong-type", "unexpected-key", "bool-is-not-integer"],
)
def test_invalid_arguments_are_not_executed(arguments):
    recorder = Recorder()
    parameters = {
        "type": "object",
        "properties": {"x": {"type": "integer"}},
        "required": ["x"],
        "additionalProperties": False,
    }
    llm = FakeLLMProvider(replies=[LLMResponse(tool_calls=[call(**arguments)]), LLMResponse(text="fin")])
    _, content = run_and_get_tool_content(llm, make_tool(recorder, parameters=parameters))
    assert recorder.calls == []
    assert "erreur" in content.lower()


@pytest.mark.integration
def test_enum_values_are_checked():
    recorder = Recorder()
    parameters = {"type": "object", "properties": {"x": {"type": "string", "enum": ["N", "N-1"]}}}
    llm = FakeLLMProvider(replies=[LLMResponse(tool_calls=[call(x="N-2")]), LLMResponse(text="fin")])
    _, content = run_and_get_tool_content(llm, make_tool(recorder, parameters=parameters))
    assert recorder.calls == []
    assert "erreur" in content.lower()


@pytest.mark.integration
def test_an_exception_in_a_tool_is_sent_back_to_the_model():
    llm = FakeLLMProvider(replies=[LLMResponse(tool_calls=[call(x=1)]), LLMResponse(text="fin")])
    result, content = run_and_get_tool_content(llm, make_tool(Recorder(error=RuntimeError("fichier illisible"))))
    assert result.text == "fin"
    assert "erreur" in content.lower()
    assert "fichier illisible" in content


# --- Repeated identical calls -----------------------------------------------------------


@pytest.mark.integration
@pytest.mark.security
def test_the_same_call_is_not_run_more_than_twice():
    recorder = Recorder()
    llm = FakeLLMProvider(replies=[
        LLMResponse(tool_calls=[call(call_id="1", x=1)]),
        LLMResponse(tool_calls=[call(call_id="2", x=1)]),
        LLMResponse(tool_calls=[call(call_id="3", x=1)]),
        LLMResponse(text="fin"),
    ])
    result = make_loop(llm, make_tool(recorder)).run(USER)

    assert len(recorder.calls) == 2
    third_answer = tool_messages(llm.calls[3]["messages"])[-1]
    assert third_answer["tool_call_id"] == "3"
    assert "erreur" in third_answer["content"].lower()
    assert result.text == "fin"


@pytest.mark.integration
def test_argument_order_does_not_make_a_call_different():
    recorder = Recorder()
    parameters = {"type": "object", "properties": {"x": {"type": "integer"}, "y": {"type": "integer"}}}
    llm = FakeLLMProvider(replies=[
        LLMResponse(tool_calls=[ToolCall(id="1", name="lire", arguments={"x": 1, "y": 2})]),
        LLMResponse(tool_calls=[ToolCall(id="2", name="lire", arguments={"y": 2, "x": 1})]),
        LLMResponse(tool_calls=[ToolCall(id="3", name="lire", arguments={"x": 1, "y": 2})]),
        LLMResponse(text="fin"),
    ])
    make_loop(llm, make_tool(recorder, parameters=parameters)).run(USER)
    assert len(recorder.calls) == 2


@pytest.mark.integration
def test_the_same_tool_with_other_arguments_is_still_run():
    recorder = Recorder()
    llm = FakeLLMProvider(replies=[
        LLMResponse(tool_calls=[call(call_id="1", x=1), call(call_id="2", x=2), call(call_id="3", x=3)]),
        LLMResponse(text="fin"),
    ])
    make_loop(llm, make_tool(recorder)).run(USER)
    assert len(recorder.calls) == 3


# --- Max turns ------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.security
def test_max_turns_stops_with_an_incomplete_analysis_message():
    llm = FakeLLMProvider(replies=[LLMResponse(tool_calls=[call(x=1)])])
    result = make_loop(llm, make_tool(Recorder()), max_turns=4).run(USER)
    assert len(llm.calls) == 4
    assert result.stop_reason == "max_turns"
    assert "incomplète" in result.text


@pytest.mark.integration
def test_default_max_turns_is_six():
    llm = FakeLLMProvider(replies=[LLMResponse(tool_calls=[call(x=1)])])
    registry = ToolRegistry()
    registry.register(make_tool(Recorder()))
    AgentLoop(llm=llm, registry=registry).run(USER)
    assert len(llm.calls) == 6


# --- Result serialization ----------------------------------------------------------------


@pytest.mark.integration
def test_tool_result_is_serialized_as_json():
    result = {"chiffre_affaires": 1200000, "libellé": "exercice clos"}
    llm = FakeLLMProvider(replies=[LLMResponse(tool_calls=[call(x=1)]), LLMResponse(text="fin")])
    _, content = run_and_get_tool_content(llm, make_tool(Recorder(result=result)))
    assert json.loads(content) == result
    assert "libellé" in content


@pytest.mark.integration
def test_long_tool_result_is_truncated_with_a_notice():
    long_text = "x" * 10_000
    serialized = json.dumps(long_text)
    llm = FakeLLMProvider(replies=[LLMResponse(tool_calls=[call(x=1)]), LLMResponse(text="fin")])
    _, content = run_and_get_tool_content(llm, make_tool(Recorder(result=long_text)))
    assert MAX_TOOL_RESULT_CHARS == 4000
    assert content.startswith(serialized[:MAX_TOOL_RESULT_CHARS])
    assert "tronqué" in content
    assert len(content) < len(serialized)


@pytest.mark.integration
def test_short_tool_result_is_not_truncated():
    llm = FakeLLMProvider(replies=[LLMResponse(tool_calls=[call(x=1)]), LLMResponse(text="fin")])
    _, content = run_and_get_tool_content(llm, make_tool(Recorder(result="court")))
    assert content == json.dumps("court")


# --- Human confirmation -------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.security
def test_a_tool_needing_confirmation_is_never_run_in_the_loop():
    recorder = Recorder()
    llm = FakeLLMProvider(replies=[LLMResponse(tool_calls=[call(name="envoyer", x=1)]), LLMResponse(text="fin")])
    tool = make_tool(recorder, name="envoyer", requires_confirmation=True)
    result, content = run_and_get_tool_content(llm, tool)

    assert recorder.calls == []
    assert "en attente de validation humaine" in content
    assert len(result.pending) == 1
    pending = result.pending[0]
    assert (pending.tool is tool, pending.arguments, pending.status) == (True, {"x": 1}, "en attente")
    assert pending.agent == "bilan"
    assert pending.tool_call_id == "c1"


# --- Trace -----------------------------------------------------------------------------------


@pytest.mark.integration
def test_trace_records_agent_event_tool_arguments_and_duration():
    llm = FakeLLMProvider(replies=[
        LLMResponse(tool_calls=[call(call_id="a", x=1), call(name="inexistant", call_id="b")]),
        LLMResponse(text="fin"),
    ])
    result = make_loop(llm, make_tool(Recorder())).run(USER)

    ok, error = result.trace
    assert (ok.agent, ok.event, ok.tool, ok.arguments) == ("bilan", "ok", "lire", {"arguments_non_prevus": 1})
    assert isinstance(ok.duration_ms, int) and ok.duration_ms >= 0
    assert (error.event, error.tool) == ("erreur", "inconnu")


@pytest.mark.integration
def test_trace_marks_blocked_repetitions_and_pending_actions():
    llm = FakeLLMProvider(replies=[
        LLMResponse(tool_calls=[call(call_id="1", x=1), call(call_id="2", x=1), call(call_id="3", x=1)]),
        LLMResponse(tool_calls=[call(name="envoyer", call_id="4", x=1)]),
        LLMResponse(text="fin"),
    ])
    tools = (make_tool(Recorder()), make_tool(Recorder(), name="envoyer", requires_confirmation=True))
    result = make_loop(llm, *tools).run(USER)
    assert [step.event for step in result.trace] == ["ok", "ok", "bloqué", "en attente"]
