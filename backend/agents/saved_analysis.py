"""Demo fallback: save a successful analysis as JSON and load it back without any model call.

A loaded result always starts with « Analyse enregistrée » (added at load time,
so it cannot be removed by editing the file): the audience must know it is not
a fresh analysis. Every action comes back pending, even if the file says it was
approved or rejected: a human must decide again. Its tool is found again by name
among the specialists.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from providers.base import Usage

from agents.agent import RunState
from agents.documents import DocumentInfo
from agents.findings import V1_FIELDS, Finding
from agents.loop import STATUS_PENDING, PendingAction, TraceStep
from agents.orchestrator import AnalysisResult
from agents.specialists import ACTIVE_SPECIALISTS
from agents.tools import Tool

SAVED_NOTICE = "Analyse enregistrée"
FORMAT_NAME = "echo-analyse-enregistree"
# Files saved before the Jarvis -> Echo rename (CTR-06): still read, never written
LEGACY_FORMAT_NAME = "jarvis-analyse-enregistree"
# A tuple, not a set: ``in`` compares by equality, so an unhashable value (a list in a forged
# file) is refused with the usual ValueError instead of a TypeError
READABLE_FORMAT_NAMES = (FORMAT_NAME, LEGACY_FORMAT_NAME)
FORMAT_VERSION = 1
_REQUIRED_KEYS = ("format", "version", "saved_at", "answer", "findings", "trace", "pending", "usage", "llm_calls")

__all__ = ["SAVED_NOTICE", "dumps_analysis", "load_analysis", "loads_analysis", "save_analysis"]


def _notice(saved_at: str) -> str:
    return f"> **{SAVED_NOTICE}** le {saved_at} : résultat rechargé, ce n'est pas une nouvelle analyse.\n\n"


def _strip_notice(answer: str) -> str:
    # Saving a loaded analysis again must not stack two notices
    if answer.startswith(f"> **{SAVED_NOTICE}**"):
        return answer.split("\n\n", 1)[1] if "\n\n" in answer else ""
    return answer


def save_analysis(result: AnalysisResult, path: str | Path) -> Path:
    """Write ``result`` as JSON. Only a successful analysis can be saved (ValueError otherwise)."""
    text = dumps_analysis(result)
    path = Path(path)
    path.write_text(text, encoding="utf-8")
    return path


def dumps_analysis(result: AnalysisResult) -> str:
    """``result`` as JSON text (screen download). Only a successful analysis (ValueError otherwise)."""
    if result.error_code or result.incomplete:
        raise ValueError("seule une analyse réussie (complète, sans erreur) peut être enregistrée")
    state = result.state
    data = {
        "format": FORMAT_NAME,
        "version": FORMAT_VERSION,
        "saved_at": datetime.now().strftime("%d/%m/%Y %H:%M"),
        "answer": _strip_notice(result.answer),
        # v1 fields only: the CTR-02 fields (DAT-07) are not saved until DAT-09
        "findings": [{name: getattr(f, name) for name in V1_FIELDS} for f in result.findings],
        "trace": [vars(s) for s in result.trace],
        "pending": [
            {"agent": p.agent, "tool": p.tool.name, "arguments": p.arguments,
             "tool_call_id": p.tool_call_id, "status": p.status, "result": p.result}
            for p in result.pending
        ],
        "usage": {"prompt_tokens": result.usage.prompt_tokens, "completion_tokens": result.usage.completion_tokens},
        "llm_calls": result.llm_calls,
        "usage_by_agent": {name: vars(u) for name, u in state.usage_by_agent.items()},
        "calls_by_agent": dict(state.calls_by_agent),
        # Metadata of the uploaded documents only: their text is never saved
        "documents": [vars(info) for info in result.documents],
        "fictitious_agents": list(result.fictitious_agents),
    }
    return json.dumps(data, ensure_ascii=False, indent=2, default=str)


def _find_tool(name: str, specialists: list[dict]) -> Tool:
    for spec in specialists:
        for tool in spec["tools"]:
            if tool.name == name:
                return tool
    # Unknown today: shown as pending, approving it raises NotImplementedError
    return Tool(name=name, description="outil indisponible dans cette version", requires_confirmation=True)


def _parse(text: str) -> dict[str, Any]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"analyse enregistrée illisible : {exc}") from exc
    if not isinstance(data, dict) or any(key not in data for key in _REQUIRED_KEYS):
        raise ValueError("fichier qui n'est pas une analyse enregistrée Echo")
    if data["format"] not in READABLE_FORMAT_NAMES or data["version"] != FORMAT_VERSION:
        raise ValueError("format d'analyse enregistrée non pris en charge")
    return data


def load_analysis(path: str | Path, specialists: list[dict] | None = None) -> AnalysisResult:
    """Load a saved analysis. The answer always starts with the « Analyse enregistrée » notice.

    Raises ValueError for a file that is not a valid saved analysis.
    """
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise ValueError(f"analyse enregistrée illisible : {exc}") from exc
    return loads_analysis(text, specialists)


def loads_analysis(text: str, specialists: list[dict] | None = None) -> AnalysisResult:
    """Like ``load_analysis`` from JSON text (screen upload, no temporary file)."""
    data = _parse(text)
    specialists = ACTIVE_SPECIALISTS if specialists is None else specialists
    try:
        state = RunState(
            findings=[Finding(**item) for item in data["findings"]],
            trace=[TraceStep(**item) for item in data["trace"]],
            # A human decision is never loaded: approved or rejected, the action is pending again
            # (the file is plain JSON, anyone can write « approuvée » in it)
            pending=[
                PendingAction(item["agent"], _find_tool(item["tool"], specialists), dict(item["arguments"]),
                              item.get("tool_call_id", ""), STATUS_PENDING, None)
                for item in data["pending"]
            ],
            usage=Usage(**data["usage"]),
            llm_calls=int(data["llm_calls"]),
            usage_by_agent={name: Usage(**u) for name, u in data.get("usage_by_agent", {}).items()},
            calls_by_agent={name: int(n) for name, n in data.get("calls_by_agent", {}).items()},
        )
        documents = [DocumentInfo(**item) for item in data.get("documents", [])]
        fictitious_agents = [str(name) for name in data.get("fictitious_agents", [])]
    except (TypeError, KeyError) as exc:
        raise ValueError(f"analyse enregistrée invalide : {exc}") from exc

    return AnalysisResult(
        answer=_notice(str(data["saved_at"])) + str(data["answer"]),
        findings=state.findings,
        trace=state.trace,
        pending=state.pending,
        incomplete=False,
        usage=state.usage,
        llm_calls=state.llm_calls,
        error_code="",
        state=state,
        documents=documents,
        fictitious_agents=fictitious_agents,
    )
