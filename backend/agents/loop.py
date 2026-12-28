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

``call_limits``: at most that many calls of a tool are run per model answer;
the next ones get a readable error (the Interne: 6 ``calculer``).

Loop guard (QUA-03, ``agents/loop_guard.py``): a call already run twice, or that closes a
cycle (A-B-A-B), is refused. After two turns in a row whose calls were all refused, an agent
with ``finalize_tools`` enters the final mode with ``LOOP_NOTICE``: it records instead of
spending its last turns. The orchestrator keeps its tools: its other agents can still be called.

``max_tokens``: sent instead of the provider's value on the normal calls.

Request size (MVP-20, Groq 413, see ``agents/request_budget.py``): every call is
forecast (prompt + ``max_tokens``) and logged (``agent_request``). With a
``token_budget``, a forecast over it is reduced before sending:
1. old tool results (all but the last turn's) cut to 200 characters;
2. final mode: ``BUDGET_NOTICE`` once, only the ``finalize_tools``
   (``enregistrer_constats``), ``max_tokens`` = the provider's ``final_max_tokens``
   (JAR-02, Together 2048), else ``FINAL_MAX_TOKENS``; any other
   tool call is refused from then on;
3. in final mode, the last turn's results are cut too;
4. still over: the request is not sent (``stop_reason == "budget"``).
The last allowed turn (``max_turns``, from turn 2) also switches to the final mode, with
``LAST_TURN_NOTICE``: an agent with ``finalize_tools`` always gets a call that can only
record what it found (D19). Logged ``agent_last_turn``.
A Groq 413 with ``finalize_tools`` is retried once after steps 1-2 (and 3-4 with a
budget); a second 413 reaches the caller.
"""

from __future__ import annotations

import dataclasses
import json
import logging
import time
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from providers.base import LLMProvider, ToolCall, Usage
from services.error_translator import RequestTooLargeError, translate
from services.params import GenerationParams

from agents.journal import (
    ARGUMENTS_INVALID,
    ARGUMENTS_UNREADABLE,
    CALL_LIMIT,
    FINAL_MODE_BLOCKED,
    REPEATED_CALL,
    TOOL_UNKNOWN,
    UNKNOWN_TOOL,
    exception_code,
    summarize_arguments,
)
from agents.loop_guard import MAX_REFUSED_TURNS, LoopGuard

# The size names are also imported from here by the agents and the tests (re-exports)
from agents.request_budget import (  # noqa: F401
    CHARS_PER_TOKEN,
    FALLBACK_MAX_TOKENS,
    FINAL_MAX_TOKENS,
    PROVIDER_BUDGET,
    REQUEST_TOKEN_LIMIT,
    TRUNCATED_RESULT_CHARS,
    TRUNCATION_MARKER,
    RequestForecast,
    estimate_tokens,
    truncate_tool_results,
)
from agents.tools import Tool, ToolRegistry, validate_arguments

log = logging.getLogger(__name__)

MAX_TOOL_RESULT_CHARS = 4000
PENDING_MESSAGE = "en attente de validation humaine"
ALREADY_REQUESTED = "action déjà demandée, en attente de validation humaine : ne la redemande pas."
INCOMPLETE_MESSAGE = (
    "Analyse incomplète : nombre maximal de tours atteint avant une réponse finale."
)
BUDGET_STOP_MESSAGE = (
    "Analyse incomplète : la requête suivante dépasserait la limite de tokens du modèle."
)
CUT_NOTICE = "\n\n[Réponse coupée : limite de tokens atteinte, la réponse est incomplète.]"
FINISH_LENGTH = "length"
BUDGET_NOTICE = (
    "Budget de tokens atteint : n'appelle plus d'outil de lecture. "
    "Enregistre maintenant tes constats avec les résultats déjà obtenus."
)
LAST_TURN_NOTICE = (
    "Dernier tour : n'appelle plus d'outil de lecture. "
    "Enregistre maintenant tes constats avec les résultats déjà obtenus."
)
LOOP_NOTICE = (
    "Tu refais les mêmes appels : n'appelle plus d'outil de lecture. "
    "Enregistre maintenant tes constats avec les résultats déjà obtenus."
)
BUDGET_BLOCKED = "budget de tokens atteint, outil non exécuté : enregistre maintenant tes constats."
CALL_LIMIT_MESSAGE = (
    "plus de {limit} appels {tool} dans une même réponse : non exécuté. "
    "Regroupe tes calculs en une seule formule ou utilise les totaux."
)

# Stop reasons
STOP_FINAL, STOP_MAX_TURNS, STOP_LENGTH, STOP_BUDGET = "final", "max_turns", "length", "budget"

# Trace events and pending statuses (read by the interface)
EVENT_OK, EVENT_ERROR, EVENT_BLOCKED = "ok", "erreur", "bloqué"
STATUS_PENDING, STATUS_APPROVED, STATUS_REJECTED = "en attente", "approuvée", "rejetée"


@dataclass
class TraceStep:
    """One step. ``arguments`` is the journal summary, never the raw arguments (QUA-01,
    ``agents/journal.py``); ``error_code`` is empty for a step without error."""

    agent: str
    event: str
    tool: str
    arguments: dict[str, Any] = field(default_factory=dict)
    duration_ms: int = 0
    error_code: str = ""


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


@dataclass
class _Request:
    """What the next call sends, and its forecast (prompt + max_tokens)."""

    final: bool
    tools: list[dict] | None
    params: GenerationParams | None  # None = the provider's own settings
    forecast: int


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


def _is_too_large(exc: Exception) -> bool:
    return isinstance(translate(exc), RequestTooLargeError)


class AgentLoop:
    def __init__(
        self,
        llm: LLMProvider,
        registry: ToolRegistry,
        max_turns: int = 6,
        agent_name: str = "agent",
        stop_after_tools: Iterable[str] = (),
        token_budget: int | None = None,
        finalize_tools: Iterable[str] = (),
        max_tokens: int | None = None,
        call_limits: Mapping[str, int] | None = None,
    ) -> None:
        self.llm = llm
        self.registry = registry
        self.max_turns = max_turns
        self.agent_name = agent_name
        self.stop_after_tools = frozenset(stop_after_tools)
        self.token_budget = token_budget
        self.finalize_tools = frozenset(finalize_tools) & frozenset(registry.names())
        self.max_tokens = max_tokens
        self.call_limits = dict(call_limits or {})

    def run(self, messages: list[dict], result: AgentResult | None = None) -> AgentResult:
        """Run the loop. Pass ``result`` to have trace, pending and usage written
        into it as they happen (the Agent passes lists shared with its RunState)."""
        history = list(messages)
        result = result if result is not None else AgentResult(text="", stop_reason="")
        guard, refused_turns = LoopGuard(), 0
        all_tools = self.registry.schemas() or None
        forecast = RequestForecast()
        final, retried = False, False

        for turn in range(1, self.max_turns + 1):
            if self._is_last_turn(turn, final):
                final = self._enter_final(history, final, turn, LAST_TURN_NOTICE)
                log.info("agent_last_turn agent=%s turn=%d", self.agent_name, turn)
            elif refused_turns >= MAX_REFUSED_TURNS and self.finalize_tools:
                final = self._enter_final(history, final, turn, LOOP_NOTICE)
            request = self._prepare(history, all_tools, forecast, final, turn)
            while True:  # at most two passes: the call, and one retry after a 413
                if request is None:
                    result.text, result.stop_reason = BUDGET_STOP_MESSAGE, STOP_BUDGET
                    return result
                final = request.final
                sent = list(history)
                log.info("agent_request agent=%s turn=%d forecast=%d max_tokens=%d final=%s",
                         self.agent_name, turn, request.forecast, self._max_tokens(request.params), final)
                try:
                    response = self.llm.complete(sent, params=request.params, tools=request.tools)
                    break
                except Exception as exc:
                    if retried or not self.finalize_tools or not _is_too_large(exc):
                        raise
                    retried = True
                    log.warning("agent_request_too_large agent=%s turn=%d retry=once", self.agent_name, turn)
                    request = self._prepare(history, all_tools, forecast, final, turn, force=True)
                    if request is None:
                        raise

            forecast.after_call(sent, request.tools, response.usage)
            result.llm_calls += 1
            result.usage.prompt_tokens += response.usage.prompt_tokens
            result.usage.completion_tokens += response.usage.completion_tokens
            log.info("agent_turn agent=%s turn=%d tool_calls=%d tokens=%d prompt_tokens=%d "
                     "estimate=%d finish=%s",
                     self.agent_name, turn, len(response.tool_calls), response.usage.total_tokens,
                     response.usage.prompt_tokens, estimate_tokens(sent, request.tools), response.finish_reason)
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
            stop, all_refused = False, True
            per_answer: Counter[str] = Counter()
            for call in response.tool_calls:
                event, content = self._handle(call, guard, result, final, per_answer)
                all_refused = all_refused and result.trace[-1].error_code == REPEATED_CALL
                history.append({"role": "tool", "tool_call_id": call.id,
                                "name": call.name, "content": content})
                stop = stop or (event == EVENT_OK and call.name in self.stop_after_tools)
            refused_turns = refused_turns + 1 if all_refused else 0
            if stop:
                log.info("agent_stop_after_tool agent=%s turn=%d", self.agent_name, turn)
                result.text, result.stop_reason = response.text, STOP_FINAL
                return result

        log.warning("agent_max_turns agent=%s max_turns=%d", self.agent_name, self.max_turns)
        result.text, result.stop_reason = INCOMPLETE_MESSAGE, STOP_MAX_TURNS
        return result

    # --- request size ------------------------------------------------------------------

    def _base_params(self) -> GenerationParams:
        params = getattr(self.llm, "params", None)
        if isinstance(params, GenerationParams):
            return params
        return GenerationParams.from_request({"max_tokens": FALLBACK_MAX_TOKENS})

    def _params(self, final: bool) -> GenerationParams | None:
        """Settings of the next call: only max_tokens may change, never the temperature."""
        if final:
            return dataclasses.replace(self._base_params(), max_tokens=self._final_max_tokens())
        if self.max_tokens is not None:
            return dataclasses.replace(self._base_params(), max_tokens=self.max_tokens)
        return None

    def _final_max_tokens(self) -> int:
        """max_tokens of the final call: the provider's own value if it has one (JAR-02)."""
        value = getattr(self.llm, "final_max_tokens", None)
        return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else FINAL_MAX_TOKENS

    def _max_tokens(self, params: GenerationParams | None) -> int:
        return (params or self._base_params()).max_tokens

    def _request(self, history: list[dict], all_tools: list[dict] | None,
                 forecast: RequestForecast, final: bool) -> _Request:
        tools = [s for s in self.registry.schemas() if s["name"] in self.finalize_tools] if final else all_tools
        params = self._params(final)
        return _Request(final, tools, params, forecast.forecast(history, tools, self._max_tokens(params)))

    def _fits(self, request: _Request) -> bool:
        return self.token_budget is None or request.forecast <= self.token_budget

    def _truncate(self, history: list[dict], forecast: RequestForecast, turn: int,
                  keep_last_turn: bool) -> None:
        changed = truncate_tool_results(history, keep_last_turn=keep_last_turn)
        forecast.record_truncation(changed)
        if changed:
            log.info("agent_context_truncated agent=%s turn=%d results=%d keep_last_turn=%s",
                     self.agent_name, turn, len(changed), keep_last_turn)

    def _is_last_turn(self, turn: int, final: bool) -> bool:
        """Last allowed turn of an agent that can still record (never on a one-turn loop)."""
        return turn == self.max_turns and turn > 1 and bool(self.finalize_tools) and not final

    def _enter_final(self, history: list[dict], final: bool, turn: int, notice: str = BUDGET_NOTICE) -> bool:
        if not final:
            history.append({"role": "user", "content": notice})
            log.warning("agent_final_mode agent=%s turn=%d", self.agent_name, turn)
        return True

    def _prepare(self, history: list[dict], all_tools: list[dict] | None, forecast: RequestForecast,
                 final: bool, turn: int, force: bool = False) -> _Request | None:
        """The next request, reduced until its forecast fits the budget; None if it never fits.

        ``force`` (retry after a 413): old results are cut and the final mode is
        entered whatever the forecast says.
        """
        if force:
            self._truncate(history, forecast, turn, keep_last_turn=True)
            final = self._enter_final(history, final, turn)
        request = self._request(history, all_tools, forecast, final)
        if self._fits(request):
            return request
        log.warning("agent_token_budget agent=%s turn=%d forecast=%d budget=%d",
                    self.agent_name, turn, request.forecast, self.token_budget)
        self._truncate(history, forecast, turn, keep_last_turn=True)
        request = self._request(history, all_tools, forecast, final)
        if self._fits(request):
            return request
        if self.finalize_tools:
            final = self._enter_final(history, final, turn)
            request = self._request(history, all_tools, forecast, final)
            if self._fits(request):
                return request
            self._truncate(history, forecast, turn, keep_last_turn=False)
            request = self._request(history, all_tools, forecast, final)
            if self._fits(request):
                return request
        log.warning("agent_request_refused agent=%s turn=%d forecast=%d budget=%d",
                    self.agent_name, turn, request.forecast, self.token_budget)
        return None

    # --- tool calls --------------------------------------------------------------------

    def _handle(self, call: ToolCall, guard: LoopGuard, result: AgentResult, final: bool,
                per_answer: Counter) -> tuple[str, str]:
        """Run one tool call; return its trace event and the content sent back to the model.

        The trace and the log get the journal summary of the arguments and, for a tool unknown to
        the registry, ``inconnu`` instead of the name the model wrote (QUA-01)."""
        start = time.perf_counter()
        event, content, error_code = self._outcome(call, guard, result, final, per_answer)
        duration_ms = round((time.perf_counter() - start) * 1000)
        tool_name = call.name if call.name in self.registry.names() else UNKNOWN_TOOL
        result.trace.append(TraceStep(self.agent_name, event, tool_name,
                                      summarize_arguments(tool_name, call.arguments), duration_ms, error_code))
        log.info("tool_call tool=%s agent=%s duration_ms=%d ok=%s",
                 tool_name, self.agent_name, duration_ms, "true" if event == EVENT_OK else "false")
        return event, content

    def _outcome(self, call: ToolCall, guard: LoopGuard, result: AgentResult, final: bool,
                 per_answer: Counter) -> tuple[str, str, str]:
        """Event, content sent back to the model, error code (empty without error)."""
        if call.name not in self.registry.names():
            available = ", ".join(self.registry.names()) or "aucun"
            return (EVENT_ERROR, _error(f"outil inconnu « {call.name} ». Outils disponibles : {available}"),
                    TOOL_UNKNOWN)
        if final and call.name not in self.finalize_tools:
            return EVENT_BLOCKED, _error(BUDGET_BLOCKED), FINAL_MODE_BLOCKED
        if call.arguments_error:
            return EVENT_ERROR, _error(f"arguments illisibles : {call.arguments_error}"), ARGUMENTS_UNREADABLE

        tool = self.registry.get(call.name)
        problems = validate_arguments(tool.schema()["parameters"], call.arguments)
        if problems:
            return EVENT_ERROR, _error("arguments invalides : " + " ; ".join(problems)), ARGUMENTS_INVALID

        limit = self.call_limits.get(call.name)
        if limit is not None:
            if per_answer[call.name] >= limit:
                return EVENT_BLOCKED, _error(CALL_LIMIT_MESSAGE.format(limit=limit, tool=call.name)), CALL_LIMIT
            per_answer[call.name] += 1

        refusal = guard.refusal(call.name, call.arguments if tool.comparable_arguments else None)
        if refusal is not None:
            log.warning("loop_guard_refused agent=%s tool=%s", self.agent_name, call.name)
            return EVENT_BLOCKED, _error(refusal), REPEATED_CALL

        if tool.requires_confirmation:
            # QUA-04: one request per tool for the whole analysis. A text read by the model (e-mail, PDF,
            # finding) must not make it add others, with arguments of its own.
            if any(action.tool.name == tool.name for action in result.pending):
                return EVENT_BLOCKED, _error(ALREADY_REQUESTED), REPEATED_CALL
            # Raw arguments: they are executed if a human approves the action
            result.pending.append(PendingAction(self.agent_name, tool, dict(call.arguments), call.id))
            return STATUS_PENDING, json.dumps(
                {"statut": f"Action non exécutée, {PENDING_MESSAGE}."}, ensure_ascii=False
            ), ""

        try:
            output = tool.execute(call.arguments)
        except Exception as exc:  # noqa: BLE001 - any tool failure goes back to the model
            guard.failed()
            log.warning("agent_tool_exception agent=%s tool=%s error=%s",
                        self.agent_name, call.name, type(exc).__name__)
            return EVENT_ERROR, _error(f"l'outil a échoué ({type(exc).__name__}) : {exc}"), exception_code(exc)
        return EVENT_OK, serialize_result(output), ""
