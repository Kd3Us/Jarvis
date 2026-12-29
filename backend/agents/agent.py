"""Agent: a named system prompt + a tool registry, run on a shared RunState."""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from providers.base import LLMProvider, Usage

from agents.calculator_tool import current_balance_sheet, current_blocked
from agents.completion import AgentRun
from agents.errors import ApprovalNotPendingError
from agents.evidence import EVIDENCE_TOOLS, Evidence, record_tool_evidence
from agents.finding_sources import attach_sources
from agents.findings import (
    ACTION_TYPE,
    FICTITIOUS_MARKER,
    FICTITIOUS_SOURCE_PREFIX,
    FINDINGS_SCHEMA,
    Finding,
)
from agents.journal import TOOL_EXCEPTION, summarize_arguments
from agents.language import replace_english_words
from agents.loop import (
    INCOMPLETE_MESSAGE,
    STATUS_APPROVED,
    STATUS_PENDING,
    STATUS_REJECTED,
    AgentLoop,
    AgentResult,
    PendingAction,
    TraceStep,
)
from agents.readable_text import readable_text
from agents.sector_comparison import comparison_evidence
from agents.sector_date import (
    SECTOR_TOOL_NAME,
    SectorReading,
    reading_from_result,
    with_sector_date,
)
from agents.tools import Tool, ToolRegistry

log = logging.getLogger(__name__)

FINDINGS_TOOL_NAME = "enregistrer_constats"
FINDINGS_TOOL_DESCRIPTION = (
    "Enregistre tous tes constats en un seul appel, chacun avec sa source "
    "(action = chose à faire)."
)
# INT-01: for an agent whose schema has no « action » (agents.finding_rules)
FINDINGS_ONLY_DESCRIPTION = "Enregistre tous tes constats en un seul appel, chacun avec sa source."

__all__ = [
    "FINDINGS_TOOL_NAME",
    "INCOMPLETE_MESSAGE",
    "Agent",
    "RunState",
    "approve",
    "evidence_tool",
    "record_findings",
    "reject",
    "set_outcome",
]


@dataclass
class RunState:
    """Shared by all agents of one analysis. ``pending`` is never emptied.

    ``usage`` and ``llm_calls`` add up every model call of every agent;
    ``usage_by_agent`` and ``calls_by_agent`` split them by agent name.
    ``incomplete`` reflects the final state: True while at least one agent that
    ran never ended with a complete answer (max turns, cut answer, failure). An
    agent that failed and then succeeded when called again counts as done; its
    failure stays in the trace. ``agent_outcomes``: agent name -> succeeded once.
    ``evidence`` (DAT-08): agent name -> register of the values the code produced or read
    during its runs (``agents.evidence``), the only origin of the typed sources of its findings.
    ``retries`` (QUA-02): agent name -> retries used in this analysis; ``agent_runs``: the end of
    every run of every agent (codes and numbers only, ``agents.completion.AgentRun``).
    ``sector_readings`` (BEN-03): agent name -> its last successful ``lire_reference_secteur``
    reading (``agents.sector_date``): the end of source of its findings and the « Limites ».
    ``sector_outputs`` (BEN-04): agent name -> that successful result as returned (the comparison lines of
    the code are computed from it); ``sector_missing``: agent name -> NAF class absent from the ratios,
    when its last reading said so (cleared by a later successful reading).
    ``told_365_days`` (UX-13): an action on 360 days was refused in this analysis, the next ones are recorded.
    ``sent_back``: the findings of that call, recorded at the end of the run when the agent sends nothing else.
    """

    findings: list[Finding] = field(default_factory=list)
    trace: list[TraceStep] = field(default_factory=list)
    pending: list[PendingAction] = field(default_factory=list)
    usage: Usage = field(default_factory=Usage)
    llm_calls: int = 0
    incomplete: bool = False
    usage_by_agent: dict[str, Usage] = field(default_factory=dict)
    calls_by_agent: dict[str, int] = field(default_factory=dict)
    agent_outcomes: dict[str, bool] = field(default_factory=dict)
    evidence: dict[str, list[Evidence]] = field(default_factory=dict)
    retries: dict[str, int] = field(default_factory=dict)
    agent_runs: list[AgentRun] = field(default_factory=list)
    sector_readings: dict[str, SectorReading] = field(default_factory=dict)
    sector_outputs: dict[str, dict] = field(default_factory=dict)
    sector_missing: dict[str, str] = field(default_factory=dict)
    told_365_days: bool = False
    sent_back: list[Finding] = field(default_factory=list)


FICTITIOUS_REFUSAL = (
    f"constat refusé : il s'appuie sur des {FICTITIOUS_MARKER} (démo), qui ne décrivent pas "
    "l'entreprise analysée. N'en tire aucune action ni conclusion ; renvoie seulement les "
    "constats fondés sur les données déposées."
)


# UX-13 (D69). 360 beside an operation is a number of days, unless something else is counted (« 12 × 360 € »). A mistake here costs
# one call to the model, never an action
_ON_360_DAYS = re.compile(
    r"(?:[×÷/]|(?<!\*)\*|\bx|\btimes|\b(?:multipli|divis)\w*\s+par|\bbase(?: de)?)\s*360(?!\s*[\d€%]|[.,]\d)"
    r"|(?<![\d.,])(?<!\d\s)360\s*(?:jours?\s*)?(?:×|\*(?!\*)|x\b)", re.IGNORECASE)
YEAR_REFUSAL = ("action refusée : son calcul compte 360 jours par an, alors qu'Echo en compte 365. Renvoie les constats de cet appel, "
                "sans cette formule ni les chiffres qu'elle donne : le calcul est dans le constat du Bilan.")


def action_on_360_days(constats: list) -> bool:
    return any(_ON_360_DAYS.search(f"{item.get('texte')} ; {item.get('formule')}") for item in constats
               if isinstance(item, dict) and item.get("type") == ACTION_TYPE)


def _french_texts(constats: list, agent_name: str) -> list:
    """The findings with the listed English words of their ``texte`` in French (D19) and its numbers
    readable, without technical file name (INT-01, ``agents.readable_text``).

    Only ``texte``: ``source``, ``chiffre`` and ``formule`` are never changed.
    """
    cleaned, replaced = [], 0
    for item in constats:
        if isinstance(item, dict) and isinstance(item.get("texte"), str):
            texte, count = replace_english_words(item["texte"])
            item, replaced = {**item, "texte": readable_text(texte)}, replaced + count
        cleaned.append(item)
    if replaced:
        log.info("english_words_replaced agent=%s count=%d", agent_name, replaced)
    return cleaned


# (findings sent by the model, agent name) -> findings; raises ValueError to refuse them all
FindingsBuilder = Callable[[list, str], list[Finding]]


def _default_builder(constats: list, agent_name: str) -> list[Finding]:
    return [Finding(**item, agent=agent_name) for item in constats]


def _finding_key(finding: Finding) -> tuple[str, str, str, str]:
    return finding.agent, finding.type, finding.texte, finding.source


def _tool_description(schema: dict) -> str:
    offered = schema["properties"]["constats"]["items"]["properties"]["type"]["enum"]
    return FINDINGS_TOOL_DESCRIPTION if ACTION_TYPE in offered else FINDINGS_ONLY_DESCRIPTION


def _findings_tool(state: RunState, agent_name: str, fictitious_data: bool | None,
                   schema: dict | None = None, builder: FindingsBuilder | None = None,
                   skip_known: bool = False) -> Tool:
    build = builder or _default_builder

    def record(constats: list[dict]) -> dict:
        # Build every finding first: one invalid finding records none (all or nothing)
        new = build(_french_texts(constats, agent_name), agent_name)
        if fictitious_data is False and any(
            FICTITIOUS_MARKER in f.source or FICTITIOUS_MARKER in f.texte for f in new
        ):
            raise ValueError(FICTITIOUS_REFUSAL)
        # DAT-08: typed sources from the register only, before the v1 « DONNÉES FICTIVES » prefix
        attach_sources(new, state.evidence.setdefault(agent_name, []),
                       balance_sheet=current_balance_sheet(), code_action_source=builder is not None)
        if fictitious_data:
            for finding in new:
                if not finding.source.startswith(FICTITIOUS_SOURCE_PREFIX):
                    finding.source = FICTITIOUS_SOURCE_PREFIX + finding.source
        # BEN-03: year, place and day of the sector data, added by the code (never doubled)
        reading = state.sector_readings.get(agent_name)
        if reading is not None:
            for finding in new:
                finding.source = with_sector_date(finding.source, reading)
        if skip_known:
            # QUA-02 retry: a finding already recorded (same agent, type, text, source) is not added twice
            seen = {_finding_key(f) for f in state.findings}
            kept = []
            for finding in new:
                if _finding_key(finding) not in seen:
                    seen.add(_finding_key(finding))
                    kept.append(finding)
            new = kept
        # UX-13: said once. An agent that insists still gives its actions, and without a balance sheet the calculations are its own
        if not state.told_365_days and current_balance_sheet() is not None and action_on_360_days(constats):
            state.told_365_days, state.sent_back = True, new
            raise ValueError(YEAR_REFUSAL)
        state.sent_back = []
        state.findings.extend(new)
        return {"enregistres": len(new)}

    return Tool(
        name=FINDINGS_TOOL_NAME,
        description=_tool_description(schema or FINDINGS_SCHEMA),
        parameters=schema or FINDINGS_SCHEMA,
        func=record,
    )


def record_findings(state: RunState, agent_name: str, constats: list[dict], fictitious_data: bool | None = None,
                    schema: dict | None = None, builder: FindingsBuilder | None = None) -> int:
    """Findings written by the code (INT-01), recorded like those of the model: same tool, same checks,
    same typed sources. Returns how many were recorded; raises ValueError like the tool."""
    tool = _findings_tool(state, agent_name, fictitious_data, schema, builder, skip_known=True)
    return tool.execute({"constats": constats})["enregistres"]


class _EvidenceTool(Tool):
    """A tool whose successful results feed the register of evidence of the agent (DAT-08).

    Same name, schema and behaviour as ``inner``: the model sees no difference.
    """

    def __init__(self, inner: Tool, register: list[Evidence],
                 readings: dict[str, SectorReading] | None = None, agent: str = "",
                 outputs: dict[str, dict] | None = None, missing: dict[str, str] | None = None) -> None:
        super().__init__(name=inner.name, description=inner.description, parameters=inner.parameters,
                         requires_confirmation=inner.requires_confirmation)
        self.inner = inner
        self.register = register
        self.readings = readings
        self.agent = agent
        self.outputs = outputs
        self.missing = missing

    def schema(self) -> dict:
        return self.inner.schema()

    def execute(self, arguments: dict) -> Any:
        output = self.inner.execute(arguments)
        record_tool_evidence(self.register, self.name, arguments, output)
        if self.readings is not None and self.name == SECTOR_TOOL_NAME:
            reading = reading_from_result(output)        # BEN-03: a failure keeps the previous reading
            if reading is not None:
                self.readings[self.agent] = reading
            self._remember_sector(output, reading is not None)
        return output

    def _remember_sector(self, output: Any, succeeded: bool) -> None:
        """BEN-04: the successful result itself, or the NAF class absent from the ratios. INT-01: the
        company value and the gap of each comparison line are evidence, like the median."""
        if succeeded:
            balance_sheet = current_balance_sheet()
            if balance_sheet is not None:
                self.register.extend(comparison_evidence(output, balance_sheet, current_blocked()))
            if self.outputs is not None:
                self.outputs[self.agent] = output
            if self.missing is not None:
                self.missing.pop(self.agent, None)
            return
        absent = output.get("classe_naf_absente") if isinstance(output, dict) else None
        if self.missing is not None and isinstance(absent, str):
            self.missing[self.agent] = absent


def evidence_tool(tool: Tool, state: RunState, agent: str) -> Tool:
    """``tool`` feeding the evidence register and the sector state of ``agent``, as in a run (BEN-04:
    the sector reading done by the code before the model)."""
    return _EvidenceTool(tool, state.evidence.setdefault(agent, []), state.sector_readings, agent,
                         state.sector_outputs, state.sector_missing)


class Agent:
    def __init__(
        self,
        name: str,
        system_prompt: str,
        registry: ToolRegistry,
        llm: LLMProvider,
        max_turns: int = 6,
        record_findings: bool = True,
        stop_after_findings: bool = True,
        fictitious_data: bool | None = None,
        token_budget: int | None = None,
        max_tokens: int | None = None,
        call_limits: dict[str, int] | None = None,
        findings_schema: dict | None = None,
        findings_builder: FindingsBuilder | None = None,
        skip_known_findings: bool = False,
    ) -> None:
        """``fictitious_data``: True prefixes the source of every finding with
        « DONNÉES FICTIVES … »; False refuses findings carrying that mark; None
        (default, agent used alone) does neither.

        ``token_budget``: limit of the forecast (prompt + max_tokens) of every
        request; over it the context is reduced, then only ``enregistrer_constats``
        is offered (agents/loop.py). ``max_tokens``: sent instead of the provider's
        value. ``call_limits``: tool name -> calls run per model answer.

        ``findings_schema`` / ``findings_builder`` (DAT-07): schema of ``enregistrer_constats``
        and the function that turns its items into findings (the Bilan with a normalized
        balance sheet: the code fills the figures). None: ``FINDINGS_SCHEMA``, ``Finding(**item)``.

        ``skip_known_findings`` (QUA-02, retry of a specialist): a finding identical to one already
        in the state is not recorded again."""
        if FINDINGS_TOOL_NAME in registry.names():
            raise ValueError(f"{FINDINGS_TOOL_NAME!r} is a reserved tool name")
        self.name = name
        self.system_prompt = system_prompt
        self.registry = registry
        self.llm = llm
        self.max_turns = max_turns
        self.record_findings = record_findings
        self.stop_after_findings = stop_after_findings
        self.fictitious_data = fictitious_data
        self.token_budget = token_budget
        self.max_tokens = max_tokens
        self.call_limits = dict(call_limits or {})
        self.findings_schema = findings_schema
        self.findings_builder = findings_builder
        self.skip_known_findings = skip_known_findings

    def run(self, task: str, state: RunState) -> str:
        """Run the agent on ``task``; findings, trace and pending go into ``state``."""
        return self.run_result(task, state).text

    def run_result(self, task: str, state: RunState) -> AgentResult:
        """Like ``run`` but returns the full ``AgentResult`` (stop reason, cut flag).

        Trace and pending actions are written into ``state`` as they happen, so
        nested agents keep a chronological trace and nothing is lost if the
        provider fails mid-run. Tokens and calls are added even on failure.

        With ``stop_after_findings`` (default), the run ends as soon as the
        findings are recorded successfully (other tools of the same answer
        still run); the answer is the text sent with them, or a count.
        """
        registry = ToolRegistry()
        register = state.evidence.setdefault(self.name, [])
        for tool_name in self.registry.names():
            tool = self.registry.get(tool_name)
            # only tools that read numbers, never one awaiting a human decision
            if tool_name in EVIDENCE_TOOLS and not tool.requires_confirmation:
                tool = _EvidenceTool(tool, register, state.sector_readings, self.name,
                                     state.sector_outputs, state.sector_missing)
            registry.register(tool)
        if self.record_findings:
            registry.register(_findings_tool(state, self.name, self.fictitious_data,
                                             self.findings_schema, self.findings_builder,
                                             skip_known=self.skip_known_findings))

        messages = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": task},
        ]
        stop_after = (FINDINGS_TOOL_NAME,) if self.record_findings and self.stop_after_findings else ()
        finalize = (FINDINGS_TOOL_NAME,) if self.record_findings else ()
        result = AgentResult(text="", stop_reason="", trace=state.trace, pending=state.pending)
        before = len(state.findings)
        start = time.perf_counter()
        try:
            AgentLoop(self.llm, registry, self.max_turns, agent_name=self.name,
                      stop_after_tools=stop_after, token_budget=self.token_budget,
                      finalize_tools=finalize, max_tokens=self.max_tokens,
                      call_limits=self.call_limits).run(messages, result)
        except Exception:
            _record_outcome(state, self.name, succeeded=False)
            raise
        finally:
            state.findings.extend(state.sent_back)
            state.sent_back = []
            _add_usage(state, self.name, result)
            # Identifiers and numbers only; the orchestrator's duration includes its specialists
            log.info("agent_done agent=%s duration_ms=%d llm_calls=%d",
                     self.name, round((time.perf_counter() - start) * 1000), result.llm_calls)
        if result.complete and not result.text.strip():
            count = len(state.findings) - before
            result.text = f"{count} constat{'s' if count > 1 else ''} enregistré{'s' if count > 1 else ''}."
        _record_outcome(state, self.name, succeeded=result.complete)
        return result


def _record_outcome(state: RunState, agent_name: str, succeeded: bool) -> None:
    """``incomplete`` = at least one agent never succeeded (a later success clears a failure)."""
    state.agent_outcomes[agent_name] = state.agent_outcomes.get(agent_name, False) or succeeded
    state.incomplete = not all(state.agent_outcomes.values())


def set_outcome(state: RunState, agent_name: str, succeeded: bool) -> None:
    """Outcome of an agent decided by the code (QUA-02 criterion), replacing the one its loop
    reported; ``incomplete`` is computed again."""
    state.agent_outcomes[agent_name] = succeeded
    state.incomplete = not all(state.agent_outcomes.values())


def _add_usage(state: RunState, agent_name: str, result: AgentResult) -> None:
    state.usage.prompt_tokens += result.usage.prompt_tokens
    state.usage.completion_tokens += result.usage.completion_tokens
    state.llm_calls += result.llm_calls
    agent_usage = state.usage_by_agent.setdefault(agent_name, Usage())
    agent_usage.prompt_tokens += result.usage.prompt_tokens
    agent_usage.completion_tokens += result.usage.completion_tokens
    state.calls_by_agent[agent_name] = state.calls_by_agent.get(agent_name, 0) + result.llm_calls


def _pending_action(state: RunState, i: int) -> PendingAction:
    if not 0 <= i < len(state.pending) or state.pending[i].status != STATUS_PENDING:
        raise ApprovalNotPendingError()
    return state.pending[i]


def approve(state: RunState, i: int) -> Any:
    """Run pending action ``i`` and return its result. Does not restart the agent.

    The action is marked approved before running, so it can never run twice,
    even if it raises (the exception then reaches the caller).
    """
    action = _pending_action(state, i)
    action.status = STATUS_APPROVED
    start = time.perf_counter()
    try:
        action.result = action.tool.execute(action.arguments)
    except Exception:
        _trace_decision(state, action, "erreur", start, TOOL_EXCEPTION)
        raise
    _trace_decision(state, action, STATUS_APPROVED, start)
    return action.result


def reject(state: RunState, i: int) -> None:
    """Drop pending action ``i`` without running it."""
    action = _pending_action(state, i)
    action.status = STATUS_REJECTED
    _trace_decision(state, action, STATUS_REJECTED, time.perf_counter())


def _trace_decision(state: RunState, action: PendingAction, event: str, start: float,
                    error_code: str = "") -> None:
    """The trace gets the journal summary; the action keeps its raw arguments (QUA-01)."""
    duration_ms = round((time.perf_counter() - start) * 1000)
    state.trace.append(TraceStep(action.agent, event, action.tool.name,
                                 summarize_arguments(action.tool.name, action.arguments), duration_ms, error_code))
    log.info("agent_decision agent=%s tool=%s event=%s", action.agent, action.tool.name, event)
