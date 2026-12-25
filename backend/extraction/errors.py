"""Refusals of the extraction (DAT-01). Every message is readable by the user (French)."""

from __future__ import annotations

from providers.base import Usage


class ExtractionError(ValueError):
    """The document cannot be extracted at all (not a PDF, unreadable, too long...)."""


class ScannedPdfError(ExtractionError):
    """The PDF has no text layer: images only (scanned). Out of scope until DAT-03."""


class NoStatementTableError(ExtractionError):
    """The PDF has text but no table of amounts (label followed by amounts)."""


class ModelError(ExtractionError):
    """The model call failed: no document is produced. ``usage`` = tokens already spent."""

    code = "UNKNOWN"

    def __init__(self, message: str, usage: Usage | None = None, code: str | None = None) -> None:
        super().__init__(message)
        self.usage = usage if usage is not None else Usage()
        if code is not None:
            self.code = code


class ModelUnavailableError(ModelError):
    """The provider failed (HTTP error, timeout, network). ``code``: ErrorCode of error_translator."""


class UnreadableModelAnswerError(ModelError):
    """The answer stayed unreadable or truncated after the retry."""

    code = "MODEL_ANSWER_UNREADABLE"


class InvalidOutputError(ExtractionError):
    """The built document does not follow CTR-01: a programming error, never sent to the agents."""
