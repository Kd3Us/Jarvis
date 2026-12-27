"""Execution journal (QUA-01): what a trace step may show, its error code and its attempt.

Summary of the arguments, by allowlist. ``ARGUMENT_RULES`` names, for each real tool, the
arguments that may be shown and how. Anything else is masked:
- a tool absent from the table (unknown, or a test tool): no argument is shown;
- an argument absent from the table: not even its name, only the count ``arguments_non_prevus``;
- a value outside its rule: ``masqué (N caractères)`` for a text, ``masqué`` otherwise.
The summary is idempotent (summarizing a summary changes nothing): it is applied when a step is
written (``agents/loop.py``, ``agents/agent.py``) and again when a saved analysis is loaded.

A tool unknown to the registry is written ``inconnu`` (``UNKNOWN_TOOL``) in the trace and the logs:
the name the model wrote is model text. The message sent back to the model keeps it.

``error_code``: a closed list, written with the step (the cause is lost afterwards), never the
exception message. ``attempt``: rank of the call of one tool by one agent since its last success,
computed from the ordered trace (old saved analyses included).
"""

from __future__ import annotations

import dataclasses
import re
from collections.abc import Callable, Iterable, Mapping
from typing import TYPE_CHECKING, Any

from indicators.balance_sheet import PERIODS
from indicators.registry import REGISTRY
from services.error_translator import EchoError
from tools.rag import MAX_RESULTS
from tools.tables import TABLES

from agents.findings import FINDING_TYPES

if TYPE_CHECKING:
    from agents.loop import TraceStep

UNKNOWN_TOOL = "inconnu"
UNEXPECTED_ARGUMENTS = "arguments_non_prevus"
MASKED = "masqué"

# Error codes (closed list). The provider errors of a specialist keep their ErrorCode value.
TOOL_UNKNOWN = "TOOL_UNKNOWN"
ARGUMENTS_UNREADABLE = "ARGUMENTS_UNREADABLE"
ARGUMENTS_INVALID = "ARGUMENTS_INVALID"
FINAL_MODE_BLOCKED = "FINAL_MODE_BLOCKED"
CALL_LIMIT = "CALL_LIMIT"
REPEATED_CALL = "REPEATED_CALL"
TOOL_EXCEPTION = "TOOL_EXCEPTION"
NOT_RECORDED = "NOT_RECORDED"   # API only: failed step of an analysis saved before QUA-01

# Same values as agents/loop.py (not imported: the loop imports this module)
_EVENT_OK, _EVENT_ERROR, _EVENT_BLOCKED = "ok", "erreur", "bloqué"
_STATUS_PENDING, _STATUS_APPROVED, _STATUS_REJECTED = "en attente", "approuvée", "rejetée"

# Tool names: the same as the real tools (checked by jarvis_tests/test_execution_journal.py)
AGENT_TOOL_PREFIX = "agent_"
FINDINGS_TOOL = "enregistrer_constats"

_MASK = re.compile(r"masqué(?: \(\d+ caractères?\))?")
_COUNT = re.compile(r"\d+ éléments?")
_NAF_CODE = re.compile(r"\d{2}\.\d{2}[A-Z]")
_SUMMARY_KEYS = frozenset({"nombre", "types", "indicateurs"})

Rule = Callable[[Any], Any]


# --- rules ----------------------------------------------------------------------------------


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'s' if count > 1 else ''}"


def _mask(value: Any) -> str:
    if isinstance(value, str):
        return f"{MASKED} ({_plural(len(value), 'caractère')})"
    return MASKED


def _is_masked(value: Any) -> bool:
    return isinstance(value, str) and _MASK.fullmatch(value) is not None


def _is_count(value: Any, minimum: int = 0) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= minimum


def _text(value: Any) -> str:
    return _mask(value)


def _one_of(allowed: Iterable[str]) -> Rule:
    values = frozenset(allowed)

    def rule(value: Any) -> Any:
        return value if isinstance(value, str) and value in values else _mask(value)
    return rule


def _integer(minimum: int, maximum: int | None = None) -> Rule:
    def rule(value: Any) -> Any:
        if _is_count(value, minimum) and (maximum is None or value <= maximum):
            return value
        return _mask(value)
    return rule


def _pattern(pattern: re.Pattern[str]) -> Rule:
    def rule(value: Any) -> Any:
        return value if isinstance(value, str) and pattern.fullmatch(value) else _mask(value)
    return rule


def _count(value: Any) -> str:
    if isinstance(value, list):
        return _plural(len(value), "élément")
    if isinstance(value, str) and _COUNT.fullmatch(value):
        return value
    return _mask(value)


def _findings_summary(items: list) -> dict[str, Any]:
    types: dict[str, int] = {}
    indicators: set[str] = set()
    for item in items:
        if not isinstance(item, Mapping):
            continue
        if item.get("type") in FINDING_TYPES:
            types[item["type"]] = types.get(item["type"], 0) + 1
        if item.get("indicator_id") in REGISTRY:
            indicators.add(item["indicator_id"])
    ordered = {name: types[name] for name in FINDING_TYPES if name in types}
    return {"nombre": len(items), "types": ordered, "indicateurs": sorted(indicators)}


def _valid_summary(value: Mapping) -> bool:
    types, indicators = value.get("types"), value.get("indicateurs")
    return (set(value) == _SUMMARY_KEYS and _is_count(value["nombre"])
            and isinstance(types, Mapping)
            and all(name in FINDING_TYPES and _is_count(n) for name, n in types.items())
            and isinstance(indicators, list) and all(i in REGISTRY for i in indicators))


def _findings(value: Any) -> Any:
    """Count by type and indicator ids of the list: never texte, source, chiffre, formule."""
    if isinstance(value, list):
        return _findings_summary(value)
    if isinstance(value, Mapping):
        if not _valid_summary(value):
            return MASKED
        types = {name: value["types"][name] for name in FINDING_TYPES if name in value["types"]}
        return {"nombre": value["nombre"], "types": types, "indicateurs": sorted(set(value["indicateurs"]))}
    return _mask(value)


ARGUMENT_RULES: dict[str, dict[str, Rule]] = {
    "lister_documents": {},
    "lire_document": {"nom": _text, "partie": _integer(1)},
    "lire_activite": {},
    "calculer": {"formule": _text, "indicator_id": _one_of(REGISTRY), "period": _one_of(PERIODS)},
    "lire_table": {"table": _one_of(TABLES), "colonnes": _count, "cle": _text},
    "rechercher_rag": {"requete": _text, "nombre": _integer(1, MAX_RESULTS), "client": _text},
    "lire_reference_secteur": {"code_naf": _pattern(_NAF_CODE), "chiffre_affaires_euros": _text},
    "exporter_rapport": {"format": _one_of({"markdown"}), "titre": _text},
    FINDINGS_TOOL: {"constats": _findings},
}
_AGENT_TOOL_RULES: dict[str, Rule] = {"mission": _text}


def _rules(tool: str) -> dict[str, Rule] | None:
    if tool in ARGUMENT_RULES:
        return ARGUMENT_RULES[tool]
    if tool.startswith(AGENT_TOOL_PREFIX) and len(tool) > len(AGENT_TOOL_PREFIX):
        return _AGENT_TOOL_RULES
    return None


def known_arguments(tool: str) -> frozenset[str] | None:
    """Arguments the journal may show for ``tool``; None for a tool absent from the table."""
    rules = _rules(tool)
    return None if rules is None else frozenset(rules)


def summarize_arguments(tool: str, arguments: Any) -> dict[str, Any]:
    """The arguments as the trace may keep them. Idempotent; ``arguments`` is not changed."""
    if arguments is None:
        return {}
    if not isinstance(arguments, Mapping):
        return {UNEXPECTED_ARGUMENTS: 1}
    rules = _rules(tool) or {}
    summary: dict[str, Any] = {}
    unexpected = 0
    for name, value in arguments.items():
        if name == UNEXPECTED_ARGUMENTS:   # a count written by an earlier summary
            unexpected += value if _is_count(value, 1) else 1
        elif name in rules:
            summary[name] = value if _is_masked(value) else rules[name](value)
        else:
            unexpected += 1
    if unexpected:
        summary[UNEXPECTED_ARGUMENTS] = unexpected
    return summary


# --- error code -----------------------------------------------------------------------------


def exception_code(exc: BaseException) -> str:
    """Code of a tool that raised: the ErrorCode of an Echo error (a specialist's provider), else
    TOOL_EXCEPTION. Never the message, which can quote a document name or a formula."""
    return exc.code.value if isinstance(exc, EchoError) else TOOL_EXCEPTION


def api_error_code(step: TraceStep) -> str | None:
    """None for a step without error; NOT_RECORDED for a failed step saved before QUA-01."""
    if step.error_code:
        return step.error_code
    return NOT_RECORDED if step.event in (_EVENT_ERROR, _EVENT_BLOCKED) else None


# --- saved analyses -------------------------------------------------------------------------


def loaded_step(step: TraceStep) -> TraceStep:
    """A step read from a saved file: summarized again (old files), and a failed step on a tool
    absent from the table written ``inconnu`` (its name may be model text). A success keeps its
    name, even of a tool removed since."""
    tool = step.tool
    if step.event in (_EVENT_ERROR, _EVENT_BLOCKED) and known_arguments(tool) is None:
        tool = UNKNOWN_TOOL
    return dataclasses.replace(step, tool=tool, arguments=summarize_arguments(tool, step.arguments))


# --- attempt --------------------------------------------------------------------------------


def _is_decision(step: TraceStep, open_pending: list[int]) -> bool:
    """« approuvée », « rejetée », or a failure after approval: the tool waits for a human
    decision, so the loop never runs it; only ``approve`` can raise TOOL_EXCEPTION on it."""
    if step.event in (_STATUS_APPROVED, _STATUS_REJECTED):
        return True
    return step.event == _EVENT_ERROR and bool(open_pending) and step.error_code in ("", TOOL_EXCEPTION)


def attempts(trace: Iterable[TraceStep]) -> list[int]:
    """Rank of each step among the calls of its tool by its agent since their last success.

    A human decision belongs to the attempt of its « en attente » step (oldest one still open);
    after « approuvée » or « rejetée » the next call starts again at 1. A failure after approval
    is no success: the next call goes on counting.
    """
    counters: dict[tuple[str, str], int] = {}
    pending: dict[tuple[str, str], list[int]] = {}
    ranks: list[int] = []
    for step in trace:
        key = (step.agent, step.tool)
        open_pending = pending.setdefault(key, [])
        if _is_decision(step, open_pending):
            ranks.append(open_pending.pop(0) if open_pending else max(counters.get(key, 0), 1))
            if step.event != _EVENT_ERROR:
                counters[key] = 0
            continue
        counters[key] = counters.get(key, 0) + 1
        ranks.append(counters[key])
        if step.event == _EVENT_OK:
            counters[key] = 0
        elif step.event == _STATUS_PENDING:
            open_pending.append(counters[key])
    return ranks


__all__ = [
    "ARGUMENT_RULES",
    "MASKED",
    "NOT_RECORDED",
    "UNEXPECTED_ARGUMENTS",
    "UNKNOWN_TOOL",
    "api_error_code",
    "attempts",
    "exception_code",
    "known_arguments",
    "loaded_step",
    "summarize_arguments",
]
