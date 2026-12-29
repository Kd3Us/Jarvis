"""Fake Together audio answers, in memory (VOI-01, VOI-03): no key, no network, no cost."""

from __future__ import annotations

import threading

from providers.together_provider import StreamTimeouts

ACCOUNT = "compte-de-test"   # not a key: only checks that it is sent, and never logged


class FakeAnswer:
    """What a transport returns. ``fail_after``: raises ``error`` once this many bytes are read."""

    def __init__(self, body: bytes = b"", status: int = 200, headers: dict | None = None,
                 error: Exception | None = None, fail_after: int = 0):
        self.status = status
        self.headers = headers or {}
        self._body = body
        self._position = 0
        self._error = error
        self._fail_after = fail_after
        self.closed = False

    def again(self) -> FakeAnswer:
        """The same answer, not read yet."""
        return FakeAnswer(self._body, self.status, self.headers, self._error, self._fail_after)

    def read(self, amount: int) -> bytes:
        if self._error is not None and self._position >= self._fail_after:
            raise self._error
        end = min(self._position + amount, len(self._body))
        if self._error is not None:
            end = min(end, self._fail_after)
        part = self._body[self._position:end]
        self._position = end
        return part

    def close(self) -> None:
        self.closed = True


class FakeTransport:
    """Gives the outcomes in order (an answer, or an exception to raise); the last one is repeated."""

    def __init__(self, *outcomes):
        self._outcomes = list(outcomes)
        self._lock = threading.Lock()   # the speech sends several calls at the same time
        self._given: list[FakeAnswer] = []
        self.calls: list[dict] = []

    def __call__(self, url: str, body: bytes, headers: dict[str, str], timeouts: StreamTimeouts):
        with self._lock:
            self.calls.append({"url": url, "body": body, "headers": headers, "timeouts": timeouts})
            outcome = self._outcomes.pop(0) if len(self._outcomes) > 1 else self._outcomes[0]
            if isinstance(outcome, FakeAnswer):
                if any(outcome is answer for answer in self._given):
                    outcome = outcome.again()
                self._given.append(outcome)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome
