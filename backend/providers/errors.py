"""Errors raised by the HTTP providers written without an SDK (Together, JAR-02).

They carry numbers and fixed labels only, never the text sent by the provider (it may
echo the prompt) nor the key. ``services.error_translator.translate`` turns them into
readable Jarvis errors.
"""

from __future__ import annotations

# Fixed labels of ProviderHTTPError.kind, read from the error body by the provider
KIND_STREAMING_REQUIRED = "streaming_required"
KIND_CONTEXT_LENGTH = "context_length_exceeded"
KIND_STREAM_OPTIONS = "stream_options_refused"
KIND_OTHER = ""


class ProviderError(Exception):
    """Base of the provider errors (numbers and labels only)."""


class ProviderHTTPError(ProviderError):
    """HTTP status >= 400 answered by the provider."""

    def __init__(self, status: int, kind: str = KIND_OTHER, retry_after: float | None = None) -> None:
        super().__init__(f"HTTP {status}" + (f" ({kind})" if kind else ""))
        self.status = status
        self.kind = kind
        self.retry_after = retry_after


class ProviderTimeout(ProviderError):
    """Connection, wait between two fragments or whole answer too long."""

    def __init__(self, stage: str) -> None:
        super().__init__(f"délai dépassé ({stage})")
        self.stage = stage


class ProviderConnectionError(ProviderError):
    """The provider could not be reached (DNS, refused connection, TLS...)."""

    def __init__(self, error_type: str) -> None:
        super().__init__(f"connexion impossible ({error_type})")
        self.error_type = error_type


class ProviderStreamError(ProviderError):
    """Streamed answer interrupted, malformed, or carrying an ``error`` event."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"flux en échec ({reason})")
        self.reason = reason
