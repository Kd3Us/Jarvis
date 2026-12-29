"""One call to a Together audio route, in memory (VOI-01, VOI-03). Standard library only.

Same transport and same errors as the chat provider (``providers.together_provider``,
``providers.errors``): numbers and fixed labels only, never the text of the provider, the key or
what was sent. The user is waiting for the answer: short time limits, and one new attempt only, when
the service is unavailable (``UNAVAILABLE_STATUSES``, no connection, answer cut) and said so quickly.
Never after a quota (429), a refused request or a time limit. The new attempt sends the whole body
again: it may be paid twice. Nothing is written to disk.

``transport`` is injectable: the tests give an answer in memory, never the network.
"""

from __future__ import annotations

import http.client
import logging
import time
from collections.abc import Callable

from providers.errors import (
    ProviderConnectionError,
    ProviderError,
    ProviderHTTPError,
    ProviderStreamError,
    ProviderTimeout,
)
from providers.together_provider import (
    REASON_CUT,
    STAGE_IDLE,
    STAGE_TOTAL,
    USER_AGENT,
    HttpStream,
    StreamTimeouts,
    Transport,
    http_transport,
)

log = logging.getLogger(__name__)

VOICE_TIMEOUTS = StreamTimeouts(connect_s=5.0, read_s=30.0, total_s=45.0)
UNAVAILABLE_STATUSES = frozenset({500, 502, 503, 529})
ATTEMPTS = 2
RETRY_DELAY_S = 0.5
RETRY_WITHIN_S = 10.0   # after a slow failure, the user has waited enough
READ_BYTES = 64 * 1024


def _is_unavailable(exc: ProviderError) -> bool:
    if isinstance(exc, ProviderHTTPError):
        return exc.status in UNAVAILABLE_STATUSES
    return isinstance(exc, (ProviderConnectionError, ProviderStreamError))


def _announced_bytes(answer: HttpStream) -> int:
    raw = answer.headers.get("content-length", "")
    return int(raw) if raw.isdigit() else 0


class TogetherAudio:
    """``post`` one body to a Together audio route and give back the whole answer."""

    def __init__(self, api_key: str | None, *, transport: Transport | None = None,
                 timeouts: StreamTimeouts = VOICE_TIMEOUTS,
                 sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.perf_counter) -> None:
        account = (api_key or "").strip()
        if not account:
            raise ValueError("TOGETHER_API_KEY absente : ajoute-la dans le fichier .env")
        if not account.isascii() or not account.isprintable() or " " in account:   # quotes « », line break…
            raise ValueError("TOGETHER_API_KEY illisible : recopie-la dans le fichier .env")
        self._api_key = account
        self._transport = transport or http_transport
        self._timeouts = timeouts
        self._sleep = sleep
        self._clock = clock

    def __repr__(self) -> str:   # never the key
        return "TogetherAudio()"

    def post(self, url: str, body: bytes, content_type: str, accept: str, max_bytes: int) -> bytes:
        """The body of the answer. ``ProviderError`` (or a subclass) for any failure."""
        for attempt in range(1, ATTEMPTS + 1):
            start = self._clock()
            try:
                return self._send(url, body, content_type, accept, max_bytes)
            except ProviderError as exc:
                slow = self._clock() - start > RETRY_WITHIN_S
                if attempt == ATTEMPTS or slow or not _is_unavailable(exc):
                    raise
                log.warning("voice_retry attempt=%d error=%s", attempt, type(exc).__name__)
                self._sleep(RETRY_DELAY_S)
        raise RuntimeError("inaccessible")

    def _send(self, url: str, body: bytes, content_type: str, accept: str, max_bytes: int) -> bytes:
        headers = {"Authorization": f"Bearer {self._api_key}", "Content-Type": content_type,
                   "Accept": accept, "User-Agent": USER_AGENT}
        start = self._clock()
        answer = self._transport(url, body, headers, self._timeouts)
        try:
            if answer.status >= 400:
                raise ProviderHTTPError(answer.status)
            return self._read(answer, start, max_bytes)
        finally:
            answer.close()

    def _read(self, answer: HttpStream, start: float, max_bytes: int) -> bytes:
        received = bytearray()
        try:
            while chunk := answer.read(READ_BYTES):
                received += chunk
                if len(received) > max_bytes:
                    raise ProviderError("réponse trop lourde")
                # A chunk that is not full is the last one: a complete answer is never thrown away
                if len(chunk) == READ_BYTES and self._clock() - start > self._timeouts.total_s:
                    raise ProviderTimeout(STAGE_TOTAL)
        except TimeoutError:
            raise ProviderTimeout(STAGE_IDLE) from None
        except (OSError, http.client.HTTPException):
            raise ProviderStreamError(REASON_CUT) from None
        if len(received) < _announced_bytes(answer):   # http.client does not raise on a short body
            raise ProviderStreamError(REASON_CUT)
        return bytes(received)
