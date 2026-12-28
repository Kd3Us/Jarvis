"""Token bucket in front of a provider account, shared by all the threads of the process (QUA-03).

The calls of an analysis follow each other and the API refuses a question meanwhile, but two Streamlit sessions can call
the same account at the same moment. Without a bucket each call forgets the 429 that the previous one just got.

- ``acquire()``, before every HTTP request: ``burst`` requests leave at once, then ``per_minute`` on average. A usual
  analysis (18 calls in 42 s, D36) never waits.
- ``refused(retry_after)``, after a 429: everybody waits until the time told by the provider (30 s at most), else for
  1 s, then 2, 4, 8 s at each new refusal. A quota that comes back in more than ``MAX_WAIT_S`` (the one of the day) is
  not waited for. The requests then leave one by one, not in a new burst.
- ``accepted()``, after any other answer: the next refusal starts at 1 s again.

A call that would wait more than ``MAX_WAIT_S`` gets the same 429 error as from the provider: nobody waits for ever.
"""

from __future__ import annotations

import logging
import math
import threading
import time
from collections.abc import Callable, Mapping

import config
from services.retry import RetryPolicy

from providers.errors import ProviderHTTPError

log = logging.getLogger(__name__)

TOO_MANY_REQUESTS = 429
BURST = 10
FIRST_PAUSE_S, MAX_BACKOFF_S, MAX_PAUSE_S = 1.0, 8.0, 30.0      # 8 s: as the retries of both providers
MAX_WAIT_S = 60.0
_ROUNDING = 1e-9


def retry_after(headers: Mapping[str, str]) -> float | None:
    """Seconds of the ``retry-after`` header; None when it is absent or is a date."""
    try:
        seconds = float(headers["retry-after"])
    except (KeyError, ValueError):
        return None
    return max(seconds, 0.0) if math.isfinite(seconds) else None


class RateLimiter:
    def __init__(self, name: str, per_minute: float, burst: int = BURST, *,
                 clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep) -> None:
        self.name = name
        self.per_minute = per_minute
        self.burst = burst
        self._clock = clock
        self._sleep = sleep
        self._pauses = RetryPolicy(base_delay=FIRST_PAUSE_S, max_delay=MAX_BACKOFF_S)
        self._lock = threading.Lock()
        self._tokens = float(burst)
        self._filled_at = clock()
        self._paused_until = -math.inf
        self._refusals = 0

    def acquire(self) -> None:
        """Wait for the turn of one request. ProviderHTTPError(429) if it would take more than ``MAX_WAIT_S``."""
        waited = 0.0
        while True:
            with self._lock:
                delay = self._delay(self._clock())
                if delay <= 0:
                    self._tokens -= 1
                    break
            if waited + delay > MAX_WAIT_S + _ROUNDING:
                raise ProviderHTTPError(TOO_MANY_REQUESTS, retry_after=min(delay, MAX_PAUSE_S))
            self._sleep(delay)      # then look again: another request may have left first, or a 429 may have arrived
            waited += delay
        if waited:
            log.info("rate_limit_wait provider=%s wait_s=%.1f", self.name, waited)

    def refused(self, retry_after_s: float | None = None) -> None:
        if retry_after_s is not None and retry_after_s > MAX_WAIT_S:
            retry_after_s = None
        with self._lock:
            now = self._clock()
            self._delay(now)      # the bucket as it is now
            if now >= self._paused_until:      # else an answer of the same burst: one refusal, not several
                self._refusals += 1
            pause = min(max(self._pauses.delay_for(self._refusals), retry_after_s or 0.0), MAX_PAUSE_S)
            self._paused_until = max(self._paused_until, now + pause)
            # One request at most leaves at the end of the pause, never sooner than without the refusal
            gained = max(self._paused_until - self._filled_at, 0.0) * self.per_minute / 60
            self._tokens, self._filled_at = min(self._tokens + gained, 1.0), max(self._paused_until, self._filled_at)
            refusals = self._refusals
        log.warning("rate_limit_pause provider=%s delay_s=%.1f refusals=%d", self.name, pause, refusals)

    def accepted(self) -> None:
        with self._lock:
            self._refusals = 0

    def _delay(self, now: float) -> float:
        """Seconds before a request may leave (0: now). Called with the lock."""
        per_second = self.per_minute / 60
        if now > self._filled_at:
            self._tokens = min(self._tokens + (now - self._filled_at) * per_second, float(self.burst))
            self._filled_at = now
        missing = 1 - self._tokens
        return max(self._paused_until - now, missing / per_second if missing > _ROUNDING else 0.0)


def limited(transport: Callable, limiter: RateLimiter) -> Callable:
    """The transport of a provider (``together_provider.Transport``) behind ``limiter``."""
    def send(*request):
        limiter.acquire()
        answer = transport(*request)
        if answer.status == TOO_MANY_REQUESTS:
            limiter.refused(retry_after(answer.headers))
        else:
            limiter.accepted()
        return answer
    return send


# --- one bucket per account -------------------------------------------------------------------------------

_LIMITERS: dict[str, RateLimiter] = {}
_LIMITERS_LOCK = threading.Lock()


def limiter_for(provider_name: str) -> RateLimiter:
    """The bucket of a provider, made on first use with ``LLM_REQUESTS_PER_MINUTE``."""
    with _LIMITERS_LOCK:
        if provider_name not in _LIMITERS:
            _LIMITERS[provider_name] = RateLimiter(provider_name, config.requests_per_minute())
        return _LIMITERS[provider_name]


__all__ = ["RateLimiter", "limited", "limiter_for", "retry_after"]
