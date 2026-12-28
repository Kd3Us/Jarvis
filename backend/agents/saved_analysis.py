"""Demo fallback: save a successful analysis as JSON and load it back without any model call.

A loaded result always starts with « Analyse enregistrée » (added at load time,
so it cannot be removed by editing the file): the audience must know it is not
a fresh analysis. Every action comes back pending, even if the file says it was
approved or rejected: a human must decide again. Its tool is found again by name
among the specialists.

DAT-09: the CTR-02 fields of the findings and the structured limits are saved in a ``ctr02``
block next to the v1 ``findings`` (whose entries do not change), aligned by position. ``origin``
is never saved: it is deduced again from the fields when the file is loaded. A file without the
block (saved before DAT-09) loads with every finding ``ai`` and no structured limit; a block
that does not hold together is refused like any invalid file.

QUA-01: the trace steps keep their ``error_code``. At load, every step is summarized again
(``agents.journal.loaded_step``): an old file loses the raw arguments it kept, and a failed step
on a tool absent from the journal table is written « inconnu ». Saved after QUA-01, a file has an
``error_code`` key that an older version of the code refuses (accepted, QUA-01).

DAT-08: each finding of the block also keeps ``sources`` and ``text_numbers`` (the register of
evidence does not exist any more at load time, they are never recomputed). A block saved before
DAT-08 (without these two keys) still loads: ``agents.findings_v2`` derives them.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from providers.base import Usage
from services.output_file import json_file

from agents.agent import RunState
from agents.documents import DocumentInfo
from agents.findings import V1_FIELDS, Finding
from agents.journal import loaded_step
from agents.limits import LIMIT_CODES, NOT_COMPUTABLE_CODE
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
CTR02_KEY = "ctr02"
CTR02_FINDING_FIELDS: tuple[str, ...] = ("indicator_id", "period", "value", "formula_latex", "inputs", "assumptions",
                                         "sources", "text_numbers")
# Block written between DAT-09 and DAT-08: still read, never written
_DAT09_FINDING_FIELDS = frozenset(CTR02_FINDING_FIELDS) - {"sources", "text_numbers"}
_CTR02_BLOCK_KEYS = frozenset({"findings", "limits"})
_LIMIT_KEYS = frozenset({"code", "text", "indicator_id", "fields"})
INVALID_PREFIX = "analyse enregistrée invalide"

__all__ = ["SAVED_NOTICE", "dumps_analysis", "load_analysis", "loads_analysis", "save_analysis"]


def _notice(saved_at: str) -> str:
    return f"> **{SAVED_NOTICE}** le {saved_at} : résultat rechargé, ce n'est pas une nouvelle analyse.\n\n"


def _strip_notice(answer: str) -> str:
    # Saving a loaded analysis again must not stack two notices
    if answer.startswith(f"> **{SAVED_NOTICE}**"):
        return answer.split("\n\n", 1)[1] if "\n\n" in answer else ""
    return answer


def save_analysis(result: AnalysisResult, path: str | Path) -> Path:
    """Write ``result`` as JSON. Only a successful analysis, only in a .json file (ValueError otherwise)."""
    text = dumps_analysis(result)
    path = json_file(path)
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
        # v1 fields only: the CTR-02 fields are in the ``ctr02`` block below (DAT-09)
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
        # DAT-09: CTR-02 fields aligned with ``findings``, structured limits; never ``origin``
        CTR02_KEY: {
            "findings": [{name: getattr(f, name) for name in CTR02_FINDING_FIELDS} for f in result.findings],
            "limits": list(result.limits),
        },
    }
    return json.dumps(data, ensure_ascii=False, indent=2, default=str)


def _invalid(detail: str) -> ValueError:
    return ValueError(f"{INVALID_PREFIX} : {detail}")


def _ctr02_findings(block: dict, count: int) -> list[dict[str, Any]]:
    items = block["findings"]
    if not isinstance(items, list) or len(items) != count:
        raise _invalid(f"le bloc {CTR02_KEY} doit avoir un objet par constat ({count})")
    for item in items:
        if not isinstance(item, dict) or set(item) not in (set(CTR02_FINDING_FIELDS), _DAT09_FINDING_FIELDS):
            raise _invalid(f"chaque constat du bloc {CTR02_KEY} a exactement les champs "
                           f"{', '.join(CTR02_FINDING_FIELDS)}")
    return items


def _is_text(value: object) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _ctr02_limits(block: dict) -> list[dict[str, Any]]:
    limits = block["limits"]
    if not isinstance(limits, list):
        raise _invalid(f"les limites du bloc {CTR02_KEY} doivent être une liste")
    for limit in limits:
        if (not isinstance(limit, dict) or not set(limit) <= _LIMIT_KEYS
                or limit.get("code") not in LIMIT_CODES or not _is_text(limit.get("text"))):
            raise _invalid("limite sans code connu ou sans texte")
        fields = limit.get("fields", ["-"])
        if "indicator_id" in limit and not _is_text(limit["indicator_id"]):
            raise _invalid("indicator_id d'une limite doit être un texte")
        if not isinstance(fields, list) or not fields or not all(_is_text(f) for f in fields):
            raise _invalid("fields d'une limite doit être une liste de textes non vide")
        if limit["code"] == NOT_COMPUTABLE_CODE and not {"indicator_id", "fields"} <= set(limit):
            raise _invalid(f"une limite {NOT_COMPUTABLE_CODE} nomme son indicator_id et ses fields")
    return [dict(limit) for limit in limits]


def _findings_and_limits(data: dict[str, Any]) -> tuple[list[Finding], list[dict[str, Any]]]:
    """v1 findings, completed by the ``ctr02`` block when the file has one (DAT-09)."""
    v1 = data["findings"]
    if CTR02_KEY not in data:
        return [Finding(**item) for item in v1], []
    block = data[CTR02_KEY]
    if not isinstance(block, dict) or set(block) != _CTR02_BLOCK_KEYS:
        raise _invalid(f"le bloc {CTR02_KEY} doit être un objet {{findings, limits}}")
    if not isinstance(v1, list):
        raise _invalid("findings doit être une liste")
    extras = _ctr02_findings(block, len(v1))
    limits = _ctr02_limits(block)
    try:
        findings = [Finding(**item, **extra) for item, extra in zip(v1, extras, strict=True)]
    except ValueError as exc:   # CTR-02 fields that do not hold together (Finding)
        raise _invalid(str(exc)) from exc
    return findings, limits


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
        findings, limits = _findings_and_limits(data)
        state = RunState(
            findings=findings,
            # QUA-01: summarized again (files saved before it kept the raw arguments)
            trace=[loaded_step(TraceStep(**item)) for item in data["trace"]],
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
        raise _invalid(str(exc)) from exc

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
        limits=limits,
    )
