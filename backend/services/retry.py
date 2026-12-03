import time
from collections.abc import Callable
from typing import TypeVar

from services.error_translator import (
    JarvisError,
    ProviderTimeoutError,
    RateLimitError,
    translate,
)

T = TypeVar("T")

# Transient errors: retrying is allowed (ticket criterion: 429 and timeout)
RETRYABLE_ERRORS: tuple[type[JarvisError], ...] = (RateLimitError, ProviderTimeoutError)


class RetryPolicy:
    """Bounded retries with a growing wait (exponential backoff).

    - Retries only the errors of ``retry_on`` (by default: 429 and timeout).
    - Never retries the other errors, for example AuthError.
    - Stops after ``max_attempts`` calls and re-raises the last error.
    - Wait between two calls: base_delay, then x2 each time, capped at max_delay.
    - ``run()`` translates the SDK errors itself with ``translate()``: a raw
      Groq error (429, timeout) is therefore retried as well.
    - With 3 attempts, there are 2 pauses (0.5 s then 1 s).

    >>> from services.error_translator import AuthError
    >>> pauses = []
    >>> policy = RetryPolicy(max_attempts=3, base_delay=0.5, sleep=pauses.append)

    Succeeds on the 3rd attempt after two 429 errors:

    >>> appels = []
    >>> def instable():
    ...     appels.append(1)
    ...     if len(appels) < 3:
    ...         raise RateLimitError()
    ...     return "ok"
    >>> policy.run(instable)
    'ok'
    >>> len(appels)
    3
    >>> pauses
    [0.5, 1.0]

    Never any retry on AuthError:

    >>> pauses.clear()
    >>> appels.clear()
    >>> def mauvaise_cle():
    ...     appels.append(1)
    ...     raise AuthError()
    >>> try:
    ...     policy.run(mauvaise_cle)
    ... except AuthError:
    ...     print("abandon immédiat")
    abandon immédiat
    >>> len(appels), pauses
    (1, [])

    Stops at the maximum number of attempts:

    >>> appels.clear()
    >>> def toujours_timeout():
    ...     appels.append(1)
    ...     raise ProviderTimeoutError()
    >>> try:
    ...     policy.run(toujours_timeout)
    ... except ProviderTimeoutError:
    ...     print("abandon après", len(appels), "essais")
    abandon après 3 essais

    A raw error of the Groq SDK is translated, then retried:

    >>> import groq, httpx
    >>> req = httpx.Request("POST", "https://api.groq.com")
    >>> pauses.clear()
    >>> appels.clear()
    >>> def timeout_groq():
    ...     appels.append(1)
    ...     if len(appels) < 2:
    ...         raise groq.APITimeoutError(request=req)
    ...     return "ok"
    >>> policy.run(timeout_groq), pauses
    ('ok', [0.5])
    """

    def __init__(
        self,
        max_attempts: int = 3,
        base_delay: float = 0.5,
        max_delay: float = 8.0,
        retry_on: tuple[type[BaseException], ...] = RETRYABLE_ERRORS,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts doit être au moins 1")
        self.max_attempts = max_attempts
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.retry_on = retry_on
        self.sleep = sleep  # injected: the tests do not really wait

    def delay_for(self, attempt: int) -> float:
        """Wait after attempt number ``attempt`` (1, 2, 3...).

        >>> policy = RetryPolicy(base_delay=0.5, max_delay=3)
        >>> [policy.delay_for(n) for n in range(1, 6)]
        [0.5, 1.0, 2.0, 3, 3]
        """
        return min(self.base_delay * 2 ** (attempt - 1), self.max_delay)

    def run(self, func: Callable[..., T], *args, **kwargs) -> T:
        """Call ``func`` and retry according to the policy."""
        for attempt in range(1, self.max_attempts + 1):
            try:
                return func(*args, **kwargs)
            except Exception as exc:
                error = translate(exc)
                if not isinstance(error, self.retry_on) or attempt == self.max_attempts:
                    if error is exc:
                        raise
                    raise error from exc
                self.sleep(self.delay_for(attempt))
        raise RuntimeError("inaccessible")
