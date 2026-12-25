"""DAT-01: extract a balance sheet PDF to the normalized JSON CTR-01, before any agent reasons.

    result = extract_balance_sheet(Path("data/bilan.pdf"), llm)
    result.balance_sheet   # CTR-01 dict, validated against docs/schemas/balance_sheet.schema.json
    result.problems        # [{field, period, status, reason}] for every missing or ambiguous value
    result.notes           # events not tied to one field (unreadable answer, rejected reference...)
    result.usage           # tokens of the model call(s)

Steps: ``pdf_lines`` (text per page, layout mode) -> ``tables`` (headers, rows, ids) ->
``metadata`` (unit, currency, dates, SIREN by the code) -> ``llm_mapping`` (one call: line ids
only, never an amount) -> ``builder`` (values read by the code) -> ``schema`` (validation).

Every refusal is an ``ExtractionError`` with a French message, and no document is produced:
``ScannedPdfError`` (DAT-03), ``NoStatementTableError``, ``ModelUnavailableError`` (provider
failure) and ``UnreadableModelAnswerError`` (answer unreadable after the retry); the last two
carry ``usage`` (tokens already spent) and ``code``. A readable answer whose references are
wrong still gives a document: those fields are ``missing``.

Not wired into the agents nor the API (DAT-07).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from providers.base import LLMProvider, Usage

from .builder import build_document, problems
from .errors import (
    ExtractionError,
    InvalidOutputError,
    ModelUnavailableError,
    NoStatementTableError,
    ScannedPdfError,
    UnreadableModelAnswerError,
)
from .llm_mapping import build_messages, request_mapping
from .metadata import read_metadata
from .pdf_lines import read_lines
from .schema import validate
from .tables import parse_layout

log = logging.getLogger(__name__)

DEFAULT_SOURCE_FILE = "document.pdf"
NO_TABLE_MESSAGE = (
    "Ce PDF contient du texte mais aucun tableau de bilan ou de compte de résultat reconnu "
    "(des libellés suivis de montants)."
)

__all__ = [
    "BalanceSheetExtraction",
    "ExtractionError",
    "InvalidOutputError",
    "ModelUnavailableError",
    "NoStatementTableError",
    "ScannedPdfError",
    "UnreadableModelAnswerError",
    "extract_balance_sheet",
]


@dataclass
class BalanceSheetExtraction:
    balance_sheet: dict[str, Any]
    problems: list[dict[str, Any]]
    notes: list[str] = field(default_factory=list)
    usage: Usage = field(default_factory=Usage)


def extract_balance_sheet(pdf: bytes | Path, llm: LLMProvider, *,
                          source_file: str | None = None) -> BalanceSheetExtraction:
    """Extract ``pdf`` (bytes or path). Raises ExtractionError (readable): no document then."""
    if isinstance(pdf, (str, Path)):
        path = Path(pdf)
        data, default_name = path.read_bytes(), path.name
    else:
        data, default_name = bytes(pdf), DEFAULT_SOURCE_FILE
    name = (source_file or default_name).strip() or DEFAULT_SOURCE_FILE
    layout = parse_layout(read_lines(data))
    if not layout.rows:
        raise NoStatementTableError(NO_TABLE_MESSAGE)
    metadata = read_metadata(layout)
    answer = request_mapping(llm, build_messages(layout))
    sheet, notes = build_document(layout, metadata, answer.mapping, name)
    validate(sheet)
    found = problems(sheet)
    log.info("extraction: %d lignes, %d problèmes, %d tokens", len(layout.rows), len(found),
             answer.usage.total_tokens)
    return BalanceSheetExtraction(sheet, found, answer.notes + notes, answer.usage)
