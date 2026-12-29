"""DAT-01: extract a balance sheet PDF to the normalized JSON CTR-01, before any agent reasons.

    result = extract_balance_sheet(Path("data/bilan.pdf"), llm)
    result.balance_sheet   # CTR-01 dict, validated against docs/schemas/balance_sheet.schema.json
    result.problems        # [{field, period, status, reason}] for every missing or ambiguous value
    result.notes           # events not tied to one field (unreadable answer, rejected reference...)
    result.usage           # tokens of the model call(s)

Steps: ``pdf_lines`` (text per page, layout mode) -> ``tables`` (headers, rows, ids; ``columns``
finds which amounts are those of N and of N-1) -> ``metadata`` (unit, currency, dates, SIREN by the code) -> ``llm_mapping`` (one call: line ids
only, never an amount) -> ``builder`` (values read by the code; ``split_amounts``: never one of the lines of
an amount printed on several) -> ``schema`` (validation).

Every refusal is an ``ExtractionError`` with a French message, and no document is produced:
``ScannedPdfError`` (DAT-10), ``NoStatementTableError``, ``ModelUnavailableError`` (provider
failure) and ``UnreadableModelAnswerError`` (answer unreadable after the retry); the last two
carry ``usage`` (tokens already spent) and ``code``. A readable answer whose references are
wrong still gives a document: those fields are ``missing``.

Called by ``services.balance_sheet_reader`` before the agents of a screen analysis (INT-01, D36); no
agent calls it. BEN-01 (D31): the public names are loaded on first use (``__getattr__``), so
importing ``extraction.validation`` or ``extraction.document_company`` never loads ``builder`` nor
``llm_mapping``. The pipeline itself lives in ``pipeline.py``.
"""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .errors import (
        ExtractionError,
        InvalidOutputError,
        ModelUnavailableError,
        NoStatementTableError,
        ScannedPdfError,
        UnreadableModelAnswerError,
    )
    from .pipeline import BalanceSheetExtraction, extract_balance_sheet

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

# Public name -> module of the package that defines it (loaded on first use)
_LAZY: dict[str, str] = {
    "BalanceSheetExtraction": ".pipeline",
    "extract_balance_sheet": ".pipeline",
    "DEFAULT_SOURCE_FILE": ".pipeline",
    "NO_TABLE_MESSAGE": ".pipeline",
    "ExtractionError": ".errors",
    "InvalidOutputError": ".errors",
    "ModelUnavailableError": ".errors",
    "NoStatementTableError": ".errors",
    "ScannedPdfError": ".errors",
    "UnreadableModelAnswerError": ".errors",
}


def __getattr__(name: str) -> Any:
    module = _LAZY.get(name)
    if module is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(importlib.import_module(module, __name__), name)
    globals()[name] = value          # next access without __getattr__
    return value


def __dir__() -> list[str]:
    return sorted({*globals(), *_LAZY})
