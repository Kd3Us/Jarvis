"""QUA-03: the same tool calls are not run again and again (agents/loop_guard.py).

Three rules: the same call twice at most, no cycle (A-B-A-B), and a specialist called twice at most by the orchestrator
whatever the words of its mission. A model that does not listen loses its reading tools: it can only record or answer.
Written before the implementation (D13).
"""

import json
import logging

import pytest
from agents.loop import (
    EVENT_BLOCKED,
    EVENT_OK,
    LOOP_NOTICE,
    STOP_FINAL,
    STOP_MAX_TURNS,
    AgentLoop,
)
from agents.loop_guard import (
    CYCLE_MESSAGE,
    IDENTICAL_MESSAGE,
    MAX_IDENTICAL_CALLS,
    SPECIALIST_MESSAGE,
    LoopGuard,
    fingerprint,
)
from agents.orchestrator import run_analysis
from agents.tools import Tool, ToolRegistry
from fakes import FakeLLMProvider
from providers.base import LLMProvider, LLMResponse, ToolCall
from test_agents_orchestrator import RoutedFakeLLM, record, spec, text, tool_call

USER = [{"role": "user", "content": "Analyse"}]


def refused(calls: str) -> list[bool]:
    """« ABAB » -> for each call, was it refused?"""
    guard = LoopGuard()
    return [guard.refusal("lire", {"page": letter}) is not None for letter in calls]


# --- the rules --------------------------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize(("calls", "expected"), [
    ("AA", [False, False]),
    ("AAA", [False, False, True]),
    ("AAAA", [False, False, True, True]),
    ("ABAB", [False, False, False, True]),                       # the call that closes the second round
    ("ABCABC", [False, False, False, False, False, True]),
    ("ABAC", [False, False, False, False]),                      # a new call: not a cycle
    ("AABB", [False, False, False, False]),
    ("ABCD", [False, False, False, False]),
    ("ABABC", [False, False, False, True, False]),               # another idea is always allowed
])
def test_identical_calls_and_cycles(calls, expected):
    assert refused(calls) == expected


@pytest.mark.unit
def test_the_reason_is_told_to_the_model():
    guard = LoopGuard()
    for page in "ABA":
        assert guard.refusal("lire", {"page": page}) is None
    assert guard.refusal("lire", {"page": "B"}) == CYCLE_MESSAGE
    guard = LoopGuard()
    for _ in range(MAX_IDENTICAL_CALLS):
        guard.refusal("lire", {})
    assert guard.refusal("lire", {}) == IDENTICAL_MESSAGE
    assert [guard.refusal("agent_bilan", None) for _ in range(3)] == [None, None, SPECIALIST_MESSAGE]


@pytest.mark.unit
def test_a_call_is_its_tool_and_its_arguments_whatever_their_order():
    assert fingerprint("lire", {"a": 1, "b": 2}) == fingerprint("lire", {"b": 2, "a": 1})
    assert len({fingerprint("lire", {"a": 1}), fingerprint("lire", {"a": 2}), fingerprint("voir", {"a": 1})}) == 3


@pytest.mark.security
def test_the_fingerprint_does_not_keep_the_arguments():
    key = fingerprint("lire", {"requete": "IBAN du client Quintevel"})
    assert len(key) == 64 and int(key, 16) >= 0 and "Quintevel" not in key
    assert fingerprint("lire", {"requete": "\ud83d"})             # half a character sent by a model: no crash


# --- in the loop ---------------------------------------------------------------------------------------------


def reader(calls):
    return Tool(name="lire", description="Lit une page.", func=lambda page: calls.append(page) or f"page {page}",
                parameters={"type": "object", "properties": {"page": {"type": "string"}}, "required": ["page"]})


def recorder(calls):
    return Tool(name="enregistrer", description="Enregistre.", func=lambda: calls.append("enregistré") or "ok",
                parameters={"type": "object", "properties": {}})


def loop_of(llm, *tools, max_turns=8, **options):
    registry = ToolRegistry()
    for tool in tools:
        registry.register(tool)
    return AgentLoop(llm, registry, max_turns, agent_name="bilan", **options)


def reading(page, number=0):
    return LLMResponse(tool_calls=[ToolCall(f"c{number}{page}", "lire", {"page": page})])


class Stubborn(LLMProvider):
    """Reads the same page as long as it is offered a tool to read; else it does what is left."""

    def __init__(self):
        self.requests = []

    def complete(self, messages, params=None, tools=None):
        names = [tool["name"] for tool in tools or []]
        self.requests.append({"tools": names, "messages": list(messages), "params": params})
        if "lire" in names:
            return reading("1", len(self.requests))
        if "enregistrer" in names:
            return LLMResponse(tool_calls=[ToolCall("r", "enregistrer", {})])
        return LLMResponse(text="Voici ce que j'ai lu.")

    def stream(self, messages, params=None):
        raise NotImplementedError


@pytest.mark.integration
def test_a_cycle_is_stopped_in_the_loop_and_the_model_can_go_on():
    calls = []
    llm = FakeLLMProvider([reading("1"), reading("2"), reading("1"), reading("2"), LLMResponse(text="fin")])
    result = loop_of(llm, reader(calls)).run(USER)
    assert calls == ["1", "2", "1"]
    assert [(step.event, step.error_code) for step in result.trace] == [
        (EVENT_OK, ""), (EVENT_OK, ""), (EVENT_OK, ""), (EVENT_BLOCKED, "REPEATED_CALL")]
    last = [m for m in llm.calls[-1]["messages"] if m["role"] == "tool"][-1]
    assert json.loads(last["content"]) == {"erreur": CYCLE_MESSAGE}
    assert (result.text, result.stop_reason) == ("fin", STOP_FINAL)


@pytest.mark.integration
def test_a_model_that_does_not_listen_can_only_record_what_it_has():
    calls = []
    llm = Stubborn()
    result = loop_of(llm, reader(calls), recorder(calls), finalize_tools=["enregistrer"],
                     stop_after_tools=["enregistrer"], max_turns=20).run(USER)
    assert calls == ["1", "1", "enregistré"]
    # two readings, two refusals, then one call that only offers the recording: not the twenty turns
    assert [request["tools"] for request in llm.requests] == [["lire", "enregistrer"]] * 4 + [["enregistrer"]]
    assert llm.requests[-1]["messages"][-1] == {"role": "user", "content": LOOP_NOTICE}
    assert result.stop_reason == STOP_FINAL


@pytest.mark.integration
def test_without_a_recording_tool_the_agent_keeps_its_other_tools():
    """The orchestrator that insists on one agent must still be able to call the others (next test but one)."""
    calls = []
    llm = Stubborn()
    result = loop_of(llm, reader(calls), max_turns=8).run(USER)
    assert calls == ["1", "1"] and result.stop_reason == STOP_MAX_TURNS
    assert [request["tools"] for request in llm.requests] == [["lire"]] * 8


@pytest.mark.integration
@pytest.mark.parametrize("answers", [1, 2])
def test_a_call_that_failed_is_worth_a_second_try(answers):
    """Three reads in one answer (the Interne prompt) or one by one: the one that failed runs again, once."""
    tries = []

    def fails_once():
        tries.append(1)
        if len(tries) == 1:
            raise OSError("source injoignable")
        return "trouvé"

    names = ["1", "2"]
    search = Tool(name="chercher", description="Cherche.", func=fails_once, parameters={"type": "object", "properties": {}})
    reads = [ToolCall(f"c{page}", "lire", {"page": page}) for page in names]
    group = [*reads, ToolCall("s", "chercher", {})]
    round_of = [LLMResponse(tool_calls=group)] if answers == 1 else [LLMResponse(tool_calls=[call]) for call in group]
    result = loop_of(FakeLLMProvider([*round_of, *round_of, LLMResponse(text="fin")]), reader([]), search).run(USER)
    assert len(tries) == 2 and result.text == "fin"
    assert [step.error_code for step in result.trace if step.tool == "chercher"] == ["TOOL_EXCEPTION", ""]


@pytest.mark.integration
def test_one_useful_call_is_enough_to_go_on():
    calls = []
    llm = FakeLLMProvider([reading("1"), reading("1"), reading("1"), reading("2"), reading("1"), LLMResponse(text="fin")])
    result = loop_of(llm, reader(calls)).run(USER)
    assert calls == ["1", "1", "2"] and result.text == "fin"
    assert all(call["tools"] for call in llm.calls)


@pytest.mark.integration
def test_a_turn_with_a_useful_call_is_not_a_refused_turn():
    calls = []

    def both(turn):      # page 1 again, after a new page in two turns, before it in the two others
        pages = [str(turn), "1"] if turn < 12 else ["1", str(turn)]
        return LLMResponse(tool_calls=[ToolCall(f"c{turn}{page}", "lire", {"page": page}) for page in pages])

    llm = FakeLLMProvider([reading("1"), reading("1"), *[both(turn) for turn in range(10, 14)], LLMResponse(text="fin")])
    result = loop_of(llm, reader(calls)).run(USER)
    assert calls == ["1", "1", "10", "11", "12", "13"] and result.text == "fin"
    assert all(call["tools"] for call in llm.calls)


@pytest.mark.integration
def test_the_loop_still_ends_at_its_last_turn():
    class Mad(Stubborn):
        def complete(self, messages, params=None, tools=None):
            super().complete(messages, params, tools)
            return reading("1", len(self.requests))       # asks for a tool that it no longer has

    llm = Mad()
    result = loop_of(llm, reader([]), recorder([]), finalize_tools=["enregistrer"], max_turns=7).run(USER)
    assert len(llm.requests) == 7 and result.stop_reason == STOP_MAX_TURNS


@pytest.mark.security
def test_the_log_of_a_refused_call_has_no_argument(caplog):
    llm = FakeLLMProvider([reading("IBAN-FR76"), reading("IBAN-FR76"), reading("IBAN-FR76"), LLMResponse(text="fin")])
    with caplog.at_level(logging.INFO):
        loop_of(llm, reader([])).run(USER)
    lines = [record.getMessage() for record in caplog.records if "loop_guard" in record.getMessage()]
    assert len(lines) == 1 and "agent=bilan" in lines[0] and "tool=lire" in lines[0]
    assert "IBAN" not in caplog.text


# --- between the agents ------------------------------------------------------------------------------------------


@pytest.mark.integration
def test_a_specialist_is_called_twice_at_most_whatever_the_words_of_its_mission():
    """The orchestrator writes a new sentence each time: two calls are never identical, and the loop would cost
    several model calls at each round."""
    finding = {"type": "bon", "texte": "Le CA progresse.", "source": "bilan.pdf"}
    specs = [spec("bilan")]
    answer = "## Ce qui va bien\nx\n## Ce qui va mal\nx\n## Quoi faire\nx"
    llm = RoutedFakeLLM(specs, orchestrator=[
        *[LLMResponse(tool_calls=[ToolCall(f"c{i}", "agent_bilan", {"mission": f"Analyse le bilan, version {i}."})])
          for i in range(4)],
        text(answer)], bilan=[record(finding)] * 4)
    result = run_analysis("Analyse", llm, specialists=specs)
    assert result.answer.startswith("## Ce qui va bien")
    assert len(result.findings) == 2
    asked = [step for step in result.trace if step.tool == "agent_bilan"]
    assert [step.event for step in asked] == [EVENT_OK, EVENT_OK, EVENT_BLOCKED, EVENT_BLOCKED]


@pytest.mark.integration
def test_an_orchestrator_that_insists_on_one_agent_still_calls_the_others():
    specs = [spec("bilan"), spec("synthese")]
    finding = {"type": "bon", "texte": "Le CA progresse.", "source": "bilan.pdf"}
    answer = "## Ce qui va bien\nx\n## Ce qui va mal\nx\n## Quoi faire\nx"

    class Orchestrator(RoutedFakeLLM):
        """Calls what is offered, as a real model: without tool, it can only answer."""
        def complete(self, messages, params=None, tools=None):
            reply = super().complete(messages, params, tools)
            offered = {tool["name"] for tool in tools or []}
            return reply if all(call.name in offered for call in reply.tool_calls) else text(answer)

    llm = Orchestrator(specs, orchestrator=[*[tool_call("agent_bilan", mission=f"Mission {i}") for i in range(4)],
                                            tool_call("agent_synthese", mission="Mission"), text(answer)],
                       bilan=[record(finding)] * 2, synthese=[record({**finding, "type": "action"})])
    result = run_analysis("Analyse", llm, specialists=specs)
    assert [f.type for f in result.findings] == ["bon", "bon", "action"]


@pytest.mark.integration
def test_the_usual_order_of_the_agents_is_never_a_loop():
    specs = [spec("bilan"), spec("synthese")]
    finding = {"type": "bon", "texte": "Le CA progresse.", "source": "bilan.pdf"}
    answer = "## Ce qui va bien\nx\n## Ce qui va mal\nx\n## Quoi faire\nx"
    order = ["agent_bilan", "agent_synthese", "agent_bilan", "agent_synthese"]   # a second look, then a new summary
    llm = RoutedFakeLLM(specs, orchestrator=[*[tool_call(name, mission=f"Mission {i}") for i, name in enumerate(order)],
                                             text(answer)],
                        bilan=[record(finding)] * 2, synthese=[record(finding)] * 2)
    result = run_analysis("Analyse", llm, specialists=specs)
    assert [step.event for step in result.trace if step.tool in order] == [EVENT_OK] * 4
