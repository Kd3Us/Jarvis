"""DAT-01 pipeline: ``extract_balance_sheet`` (moved from ``extraction/__init__.py`` in BEN-01).

The package exposes it lazily (``extraction.__getattr__``), so that importing a light module of the
package (``extraction.validation``, ``extraction.document_company``) never loads ``builder`` nor
``llm_mapping`` (DECISIONS.md, D31). Behavior unchanged.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from providers.base import LLMProvider, Usage

from .builder import build_document, problems
from .errors import NoStatementTableError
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
