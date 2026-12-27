"""The balance sheet of the uploaded PDF, read before the agents work (INT-01, D36).

    reading = read_balance_sheet("bilan.pdf", data, llm)
    reading.balance_sheet   # normalized balance sheet (CTR-01), or None
    reading.reason          # "" or a closed code of REASONS: why there is none
    reading.usage, reading.calls   # cost of the model calls that were answered, failure or not

The only caller of the extraction (DAT-01) in the application. ``read_balance_sheet`` never raises: an
extraction that fails costs the calculated indicators, never the analysis. ``run_analysis`` then works from
the document as before, and « Limites » say why (``agents.limits``).

A balance sheet on which the code can compute no indicator is not given either: the Bilan would have
nothing to record, although it can still read the document itself.

The extraction pipeline is imported on the first reading only (D31). The log line holds codes and numbers,
never the name of the file nor its content.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any

from extraction.errors import (
    InvalidOutputError,
    ModelUnavailableError,
    NoStatementTableError,
    ScannedPdfError,
    UnreadableModelAnswerError,
)
from extraction.validation import faulty_inputs, validate
from indicators import REGISTRY
from indicators.base import COMPUTED
from providers.base import LLMProvider, Usage

log = logging.getLogger(__name__)

STEP_NAME = "extraction"   # name of this step in the progress and in the counters of the analysis

SCANNED_PDF = "scanned_pdf"
NO_STATEMENT_TABLE = "no_statement_table"
MODEL_UNAVAILABLE = "model_unavailable"
MODEL_ANSWER_UNREADABLE = "model_answer_unreadable"
INVALID_OUTPUT = "invalid_output"
NO_COMPUTABLE_INDICATOR = "no_computable_indicator"
READ_FAILED = "read_failed"
REASONS: tuple[str, ...] = (SCANNED_PDF, NO_STATEMENT_TABLE, MODEL_UNAVAILABLE, MODEL_ANSWER_UNREADABLE,
                            INVALID_OUTPUT, NO_COMPUTABLE_INDICATOR, READ_FAILED)
_REASON_OF_ERROR: tuple[tuple[type[Exception], str], ...] = (
    (ScannedPdfError, SCANNED_PDF),
    (NoStatementTableError, NO_STATEMENT_TABLE),
    (ModelUnavailableError, MODEL_UNAVAILABLE),
    (UnreadableModelAnswerError, MODEL_ANSWER_UNREADABLE),
    (InvalidOutputError, INVALID_OUTPUT),
)


@dataclass(frozen=True)
class SheetReading:
    """A balance sheet or the reason why there is none, and what the reading cost."""

    balance_sheet: dict[str, Any] | None = None
    reason: str = ""
    usage: Usage = field(default_factory=Usage)
    calls: int = 0


class _CountingLLM(LLMProvider):
    """``llm`` with the calls it answered and their tokens: known even when the extraction then fails."""

    def __init__(self, llm: LLMProvider) -> None:
        self.llm = llm
        self.answered = 0
        self.usage = Usage()

    def __getattr__(self, name: str) -> Any:
        # Only called for what this wrapper does not have: the settings of the provider
        if name == "llm" or name.startswith("_"):
            raise AttributeError(name)
        return getattr(self.llm, name)

    def complete(self, messages, params=None, tools=None):
        response = self.llm.complete(messages, params=params, tools=tools)
        self.answered += 1
        self.usage.prompt_tokens += response.usage.prompt_tokens
        self.usage.completion_tokens += response.usage.completion_tokens
        return response

    def stream(self, messages, params=None):
        return self.llm.stream(messages, params=params)


def _reason_of(error: Exception) -> str:
    return next((reason for kind, reason in _REASON_OF_ERROR if isinstance(error, kind)), READ_FAILED)


def _any_indicator_computable(balance_sheet: dict[str, Any]) -> bool:
    """At least one indicator of year N, without the lines ``extraction.validation`` finds at fault."""
    blocked = faulty_inputs(validate(balance_sheet))
    return any(blocked.isdisjoint(indicator.required_inputs("n"))
               and indicator.compute(balance_sheet, "n").status == COMPUTED for indicator in REGISTRY.values())


def read_balance_sheet(name: str, data: bytes, llm: LLMProvider) -> SheetReading:
    """The normalized balance sheet of the PDF ``data``, or a reason. Never raises (one model call, two at most)."""
    start = time.perf_counter()
    counting = _CountingLLM(llm)
    balance_sheet, reason, error = None, "", "-"
    try:
        # Loads the whole pipeline: on the first reading only (D31)
        from extraction.pipeline import extract_balance_sheet

        extracted = extract_balance_sheet(data, counting, source_file=name).balance_sheet
        if _any_indicator_computable(extracted):
            balance_sheet = extracted
        else:
            reason = NO_COMPUTABLE_INDICATOR
    except Exception as exc:  # noqa: BLE001 - the analysis goes on without the balance sheet
        reason, error = _reason_of(exc), type(exc).__name__
    log.info("balance_sheet_read reason=%s error=%s calls=%d tokens=%d duration_ms=%d", reason or "-", error,
             counting.answered, counting.usage.total_tokens, round((time.perf_counter() - start) * 1000))
    return SheetReading(balance_sheet, reason, counting.usage, counting.answered)


__all__ = ["READ_FAILED", "REASONS", "STEP_NAME", "SheetReading", "read_balance_sheet"]
