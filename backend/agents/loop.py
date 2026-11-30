"""Agent loop: call the model with tools, run the requested tools, repeat.

Every problem with a tool call (unknown tool, bad arguments, exception,
repeated call) is sent back to the model as the tool result: the loop
never crashes because of the model. Only provider errors reach the caller.

Token usage and the number of model calls are added to the result. A final
answer cut by ``max_tokens`` (``finish_reason == "length"``) ends with
``stop_reason == "length"`` and a notice, never as a complete answer.

``stop_after_tools``: once every tool call of a model answer has run, the loop
ends (``stop_reason == "final"``, text of that answer) if one of these tools
succeeded. It saves the extra model call that only writes a summary.
"""

from __future__ import annotations

import json
import logging
import time
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from providers.base import LLMProvider, ToolCall, Usage

from agents.tools import Tool, ToolRegistry, validate_arguments

log = logging.getLogger(__name__)

MAX_TOOL_RESULT_CHARS = 4000
MAX_IDENTICAL_CALLS = 2
PENDING_MESSAGE = "en attente de validation humaine"
INCOMPLETE_MESSAGE = (
    "Analyse incomplète : nombre maximal de tours atteint avant une réponse finale."
)
CUT_NOTICE = "\n\n[Réponse coupée : limite de tokens atteinte, la réponse est incomplète.]"
FINISH_LENGTH = "length"

# Stop reasons
STOP_FINAL, STOP_MAX_TURNS, STOP_LENGTH = "final", "max_turns", "length"

# Trace events and pending statuses (read by the interface)
EVENT_OK, EVENT_ERROR, EVENT_BLOCKED = "ok", "erreur", "bloqué"
STATUS_PENDING, STATUS_APPROVED, STATUS_REJECTED = "en attente", "approuvée", "rejetée"


@dataclass
class TraceStep:
    agent: str
    event: str
    tool: str
    arguments: dict[str, Any] = field(default_factory=dict)
    duration_ms: int = 0


@dataclass
class PendingAction:
    agent: str
    tool: Tool
    arguments: dict[str, Any]
    tool_call_id: str = ""
    status: str = STATUS_PENDING
    result: Any = None


@dataclass
class AgentResult:
    text: str
    stop_reason: str
    trace: list[TraceStep] = field(default_factory=list)
    pending: list[PendingAction] = field(default_factory=list)
    usage: Usage = field(default_factory=Usage)
    llm_calls: int = 0
    truncated: bool = False  # at least one model answer was cut by max_tokens

    @property
    def complete(self) -> bool:
        return self.stop_reason == STOP_FINAL and not self.truncated


def serialize_result(result: Any) -> str:
    """JSON text of a tool result, cut to MAX_TOOL_RESULT_CHARS with a notice."""
    text = json.dumps(result, ensure_ascii=False, default=str)
    if len(text) <= MAX_TOOL_RESULT_CHARS:
        return text
    return (
        text[:MAX_TOOL_RESULT_CHARS]
        + f" … [résultat tronqué : {len(text)} caractères, "
        f"seuls les {MAX_TOOL_RESULT_CHARS} premiers sont affichés]"
    )


def _error(message: str) -> str:
    return json.dumps({"erreur": message}, ensure_ascii=False)


def _call_key(call: ToolCall) -> tuple[str, str]:
    return call.name, json.dumps(call.arguments, sort_keys=True, ensure_ascii=False, default=str)


class AgentLoop:
    def __init__(
        self,
        llm: LLMProvider,
        registry: ToolRegistry,
        max_turns: int = 6,
        agent_name: str = "agent",
        stop_after_tools: Iterable[str] = (),
    ) -> None:
        self.llm = llm
        self.registry = registry
        self.max_turns = max_turns
        self.agent_name = agent_name
        self.stop_after_tools = frozenset(stop_after_tools)

    def run(self, messages: list[dict], result: AgentResult | None = None) -> AgentResult:
        """Run the loop. Pass ``result`` to have trace, pending and usage written
        into it as they happen (the Agent passes lists shared with its RunState)."""
        history = list(messages)
        result = result if result is not None else AgentResult(text="", stop_reason="")
        seen: Counter[tuple[str, str]] = Counter()
        tools = self.registry.schemas() or None

        for turn in range(1, self.max_turns + 1):
            response = self.llm.complete(history, tools=tools)
            result.llm_calls += 1
            result.usage.prompt_tokens += response.usage.prompt_tokens
            result.usage.completion_tokens += response.usage.completion_tokens
            log.info("agent_turn agent=%s turn=%d tool_calls=%d tokens=%d finish=%s",
                     self.agent_name, turn, len(response.tool_calls),
                     response.usage.total_tokens, response.finish_reason)
            cut = response.finish_reason == FINISH_LENGTH
            if cut:
                result.truncated = True
                log.warning("agent_answer_cut agent=%s turn=%d", self.agent_name, turn)
            if not response.tool_calls:
                if cut:
                    result.text, result.stop_reason = response.text + CUT_NOTICE, STOP_LENGTH
                else:
                    result.text, result.stop_reason = response.text, STOP_FINAL
                return result

            history.append({"role": "assistant", "content": response.text,
                            "tool_calls": list(response.tool_calls)})
            stop = False
            for call in response.tool_calls:
                event, content = self._handle(call, seen, result)
                history.append({"role": "tool", "tool_call_id": call.id,
                                "name": call.name, "content": content})
                stop = stop or (event == EVENT_OK and call.name in self.stop_after_tools)
            if stop:
                log.info("agent_stop_after_tool agent=%s turn=%d", self.agent_name, turn)
                result.text, result.stop_reason = response.text, STOP_FINAL
                return result

        log.warning("agent_max_turns agent=%s max_turns=%d", self.agent_name, self.max_turns)
        result.text, result.stop_reason = INCOMPLETE_MESSAGE, STOP_MAX_TURNS
        return result

    def _handle(self, call: ToolCall, seen: Counter, result: AgentResult) -> tuple[str, str]:
        """Run one tool call; return its trace event and the content sent back to the model."""
        start = time.perf_counter()
        event, content = self._outcome(call, seen, result)
        duration_ms = round((time.perf_counter() - start) * 1000)
        result.trace.append(TraceStep(self.agent_name, event, call.name, dict(call.arguments), duration_ms))
        log.info("agent_tool agent=%s tool=%s event=%s duration_ms=%d",
                 self.agent_name, call.name, event, duration_ms)
        return event, content

    def _outcome(self, call: ToolCall, seen: Counter, result: AgentResult) -> tuple[str, str]:
        if call.name not in self.registry.names():
            available = ", ".join(self.registry.names()) or "aucun"
            return EVENT_ERROR, _error(f"outil inconnu « {call.name} ». Outils disponibles : {available}")
        if call.arguments_error:
            return EVENT_ERROR, _error(f"arguments illisibles : {call.arguments_error}")

        tool = self.registry.get(call.name)
        problems = validate_arguments(tool.schema()["parameters"], call.arguments)
        if problems:
            return EVENT_ERROR, _error("arguments invalides : " + " ; ".join(problems))

        key = _call_key(call)
        seen[key] += 1
        if seen[key] > MAX_IDENTICAL_CALLS:
            return EVENT_BLOCKED, _error(
                f"appel identique déjà fait {MAX_IDENTICAL_CALLS} fois, non exécuté. "
                "Utilise les résultats précédents ou change d'approche."
            )

        if tool.requires_confirmation:
            result.pending.append(PendingAction(self.agent_name, tool, dict(call.arguments), call.id))
            return STATUS_PENDING, json.dumps(
                {"statut": f"Action non exécutée, {PENDING_MESSAGE}."}, ensure_ascii=False
            )

        try:
            output = tool.execute(call.arguments)
        except Exception as exc:  # noqa: BLE001 - any tool failure goes back to the model
            log.warning("agent_tool_exception agent=%s tool=%s error=%s",
                        self.agent_name, call.name, type(exc).__name__)
            return EVENT_ERROR, _error(f"l'outil a échoué ({type(exc).__name__}) : {exc}")
        return EVENT_OK, serialize_result(output)
