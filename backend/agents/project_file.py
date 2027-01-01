"""A whole project in one file: the balance sheet, the analysis and the conversation (UX-05, D61).

    data = dumps_project(result, memory.exchanges())   # the bytes the user downloads
    project = loads_project(data)                      # .result and .exchanges, or ProjectRefused

Format CTR-03: docs/schemas/echo_project.md, docs/schemas/echo_project.v1.schema.json.

- **A file is data that anyone can edit.** Everything is checked before anything is used, in the order of the guide;
  one failure refuses the whole file. No approval travels in a file, and the past conversation is only shown
  (``ChatMemory.restore``).
- What Echo gives can be loaded again: ``dumps_project`` reads its own file before giving it, with the same checks.
- In memory only: this module reads and writes no file. ``ProjectRefused.step`` is a closed list, for the log: nothing
  of the content is ever in it.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

from indicators.balance_sheet import LINE_ITEMS, line_value
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

from agents.chat import Exchange, check_question
from agents.loop import STATUS_PENDING
from agents.orchestrator import AnalysisResult
from agents.saved_analysis import dumps_analysis, loads_analysis

SCHEMAS = Path(__file__).resolve().parents[2] / "docs" / "schemas"
SCHEMA_FILE = SCHEMAS / "echo_project.v1.schema.json"
REFERENCED_SCHEMAS = ("balance_sheet.schema.json", "analysis_v2.schema.json")

FORMAT_NAME = "echo-project"
FORMAT_VERSION = 1
MAX_PROJECT_BYTES = 2 * 1024 * 1024
MAX_DEPTH = 50   # objects and lists inside one another: a real project has 8
NOT_EXPORTED = ("original_pdf", "document_text", "human_decisions")
NOT_KEPT = "not_kept"   # the analysis comes from an older file, which never held its balance sheet
KEPT_BY_ECHO = timedelta(hours=24)   # at most (QUA-05)

UNKNOWN_VERSION, INVALID_PROJECT = "unknown_version", "invalid_project"   # codes of the API
OTHER_FILE_MESSAGE = ("Ce fichier n'est pas un projet Echo. Pour une analyse enregistrée, utilisez "
                      "« Charger une analyse ».")
DAMAGED_MESSAGE = "Ce projet Echo est abîmé ou a été modifié : il ne peut pas être chargé."
NOTHING_TO_EXPORT_MESSAGE = "Seule une analyse réussie peut être exportée."
FORGOTTEN_MESSAGE = "Echo n'a plus cette analyse : elle a été effacée, ou Echo a redémarré. Relancez-la avec votre PDF."
CANNOT_BE_KEPT_MESSAGE = ("Cette analyse ne peut pas être exportée : elle vient d'un fichier modifié ou trop ancien. "
                          "Relancez l'analyse avec votre PDF, puis exportez-la.")

__all__ = ["Project", "ProjectRefused", "dumps_project", "loads_any", "loads_project"]


class ProjectRefused(ValueError):
    """A file that is not loaded: ``code`` for the API, ``step`` for the log, the message for the user."""

    def __init__(self, step: str, message: str = DAMAGED_MESSAGE, code: str = INVALID_PROJECT) -> None:
        super().__init__(message)
        self.step, self.code = step, code


@dataclass(frozen=True)
class Project:
    """A project that was read: the analysis, with its balance sheet, and the past conversation."""

    result: AnalysisResult
    exchanges: list[Exchange]


# Makes everything Echo shows about an analysis, for nothing: raises when one part cannot be made
TryOut = Callable[[AnalysisResult], None]


@lru_cache(maxsize=1)
def _validator() -> Draft202012Validator:
    def read(name: str) -> dict[str, Any]:
        return json.loads((SCHEMAS / name).read_text(encoding="utf-8"))

    registry = Registry().with_resources([(name, Resource.from_contents(read(name))) for name in REFERENCED_SCHEMAS])
    return Draft202012Validator(read(SCHEMA_FILE.name), registry=registry)


# --- reading ----------------------------------------------------------------------------------------------------------


def _finite(text: str) -> float:
    number = float(text)
    if not math.isfinite(number):   # 1e999
        raise ValueError("number out of range")
    return number


def _not_a_number(name: str) -> None:
    raise ValueError(f"{name} is not JSON")   # NaN, Infinity: accepted by Python only


def _too_deep(project: Any) -> bool:
    """More levels than any real project: Python would give up in the middle of an answer. A loop, for the same reason."""
    level = [project]
    for _ in range(MAX_DEPTH):
        inside = (child for node in level for child in (node.values() if isinstance(node, dict) else node))
        level = [child for child in inside if isinstance(child, dict | list)]
        if not level:
            return False
    return True


def _parse(data: bytes) -> dict[str, Any]:
    """The file as JSON, when it is an Echo project of a version this code knows."""
    if len(data) > MAX_PROJECT_BYTES:
        raise ProjectRefused("size")
    try:
        # utf-8-sig: some editors add an invisible mark at the beginning of a text file
        project = json.loads(data.decode("utf-8-sig"), parse_float=_finite, parse_constant=_not_a_number)
        json.dumps(project, ensure_ascii=False).encode("utf-8")   # half a character ("\ud800") could never be shown
    except (ValueError, RecursionError):
        raise ProjectRefused("json", OTHER_FILE_MESSAGE) from None
    if not isinstance(project, dict) or project.get("format") != FORMAT_NAME:
        raise ProjectRefused("format", OTHER_FILE_MESSAGE)
    if _too_deep(project):
        raise ProjectRefused("depth")
    version = project.get("version")
    if isinstance(version, bool) or version != FORMAT_VERSION:
        named = f" (version {version})" if type(version) is int and 0 < version < 1000 else ""
        raise ProjectRefused("version", f"Ce fichier vient d'une autre version d'Echo{named} : "
                                        "il ne peut pas être chargé ici.", UNKNOWN_VERSION)
    return project


def _trapped_formula(project: dict[str, Any]) -> bool:
    """No formula holds a « $ » (CTR-02). Read before the schema: its pattern would block Echo for hours on a long text
    with two of them."""
    try:
        return any("$" in finding["formula_latex"] for finding in project["analysis"]["ctr02"]["findings"])
    except (KeyError, TypeError):   # not the form of a project: the schema refuses it
        return False


def _dates_in_order(project: dict[str, Any]) -> bool:
    try:
        created, expires = (datetime.fromisoformat(project[name]) for name in ("created_at", "expires_at"))
        return created < expires <= created + KEPT_BY_ECHO
    except (ValueError, OverflowError):   # 30 February, year 9999
        return False


def _amounts_are_those_of_the_balance_sheet(project: dict[str, Any]) -> bool:
    """Each amount used by a calculation is the one of the same line of the balance sheet, in the same file."""
    sheet = project["balance_sheet"]
    used = [amount for finding in project["analysis"]["ctr02"]["findings"] for amount in finding["inputs"]
            if amount["source"]["type"] == "balance_sheet"]
    if sheet is None:   # without balance sheet, the code calculates nothing: only an older file lost it
        return not used or project["balance_sheet_reason"] == NOT_KEPT
    return all(amount["field"] in LINE_ITEMS
               and line_value(sheet, amount["field"], amount["period"])["value"] == amount["value"] for amount in used)


def loads_project(data: bytes, try_out: TryOut | None = None) -> Project:
    """The project of a file. Raises ``ProjectRefused``; nothing is changed anywhere then. ``try_out``: the last check."""
    project = _parse(data)
    if _trapped_formula(project) or not _validator().is_valid(project):
        raise ProjectRefused("schema")
    if not _dates_in_order(project):
        raise ProjectRefused("dates")
    if not _amounts_are_those_of_the_balance_sheet(project):
        raise ProjectRefused("amounts")
    try:
        exchanges = [(check_question(e["question"]), e["answer"], e["tools"]) for e in project["chat"]]
    except ValueError:
        raise ProjectRefused("chat") from None
    try:
        result = loads_analysis(json.dumps(project["analysis"]))   # every action comes back « en attente »
    except (ValueError, OverflowError, RecursionError):   # OverflowError: an amount no calculation can hold
        raise ProjectRefused("analysis") from None
    result.balance_sheet = project["balance_sheet"]
    result.balance_sheet_reason = project["balance_sheet_reason"] or ""
    if try_out is not None:
        try:
            try_out(result)
        except Exception as exc:   # a number too big to be written, for example
            raise ProjectRefused("display") from exc
    return Project(result, exchanges)


def loads_any(data: bytes) -> AnalysisResult:
    """The analysis of a project, or of the older file that holds nothing else: for the two readers without the API, the
    Streamlit screen and ``try_orchestrator.py --load`` (UX-06). Raises ValueError, with a message for the user."""
    try:
        return loads_project(data).result
    except ProjectRefused as exc:
        if exc.step not in ("size", "json", "format"):   # a damaged project is not read again with fewer checks
            raise
    return loads_analysis(data.decode("utf-8"))


# --- writing ----------------------------------------------------------------------------------------------------------


def _utc(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def dumps_project(result: AnalysisResult, exchanges: Iterable[Exchange], expires_at: str | None = None,
                  try_out: TryOut | None = None) -> bytes:
    """The project file of a complete analysis. ``expires_at`` (ISO 8601): when Echo deletes its own copy; 24 hours from
    now when it is not known. Raises ValueError, with a message for the user, when no file can be given."""
    if result.error_code or result.incomplete:
        raise ValueError(NOTHING_TO_EXPORT_MESSAGE)
    now = datetime.now(UTC).replace(microsecond=0)
    end = datetime.fromisoformat(expires_at) if expires_at else now + KEPT_BY_ECHO
    end = min(max(end, now + timedelta(seconds=1)), now + KEPT_BY_ECHO)
    sheet = result.balance_sheet
    try:
        analysis = json.loads(dumps_analysis(result))
        for action in analysis["pending"]:   # a decision never leaves with the file
            action.update(status=STATUS_PENDING, result=None)
        project = {
            "format": FORMAT_NAME,
            "version": FORMAT_VERSION,
            "created_at": _utc(now),
            "expires_at": _utc(end),
            "not_exported": list(NOT_EXPORTED),
            "balance_sheet": sheet,
            "balance_sheet_reason": (result.balance_sheet_reason or NOT_KEPT) if sheet is None else None,
            "analysis": analysis,
            "chat": [{"question": question, "answer": answer, "tools": list(dict.fromkeys(tools))}
                     for question, answer, tools in exchanges],
        }
        data = json.dumps(project, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8")
        loads_project(data, try_out)   # an older file edited by hand is accepted by « Charger une analyse », not here
    except (ValueError, OverflowError, RecursionError):
        raise ValueError(CANNOT_BE_KEPT_MESSAGE) from None
    return data
