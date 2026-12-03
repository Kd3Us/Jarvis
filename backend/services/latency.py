import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager

# Steps measured for each exchange (tasks 31 and 32)
STEPS: tuple[str, ...] = ("stt", "llm", "tts")


class LatencyTracker:
    """Measure the duration of each step of an exchange, in milliseconds.

    The clock is injected (time.perf_counter by default) so that it can be
    replaced by a fake clock in the tests.

    Usage rules:
    - Create a new tracker for each exchange, otherwise the durations of the
      previous exchange stay in it.
    - Each step is measured only once per exchange: for the LLM, the whole
      call with its retries (RetryPolicy) is wrapped in a single
      ``measure("llm")``. This gives the time the user really waited,
      pauses included. A second measure of the same step would replace
      the first one.

    >>> temps = iter([10.0, 10.25, 20.0, 21.5])   # fausse horloge, en secondes
    >>> tracker = LatencyTracker(clock=lambda: next(temps))
    >>> with tracker.measure("stt"):
    ...     pass
    >>> with tracker.measure("llm"):
    ...     pass
    >>> tracker.as_dict()
    {'stt_ms': 250, 'llm_ms': 1500, 'tts_ms': None}

    The duration is recorded even if the step fails:

    >>> temps = iter([0.0, 0.1])
    >>> tracker = LatencyTracker(clock=lambda: next(temps))
    >>> try:
    ...     with tracker.measure("tts"):
    ...         raise TimeoutError()
    ... except TimeoutError:
    ...     pass
    >>> tracker.as_dict()["tts_ms"]
    100

    An unknown step is refused:

    >>> LatencyTracker().measure("vision").__enter__()
    Traceback (most recent call last):
    ...
    ValueError: Étape inconnue : vision
    """

    def __init__(self, clock: Callable[[], float] = time.perf_counter) -> None:
        self.clock = clock
        self.durations_ms: dict[str, int] = {}

    @contextmanager
    def measure(self, step: str) -> Iterator[None]:
        """Time the ``with`` block and store the duration under ``step``."""
        if step not in STEPS:
            raise ValueError(f"Étape inconnue : {step}")
        start = self.clock()
        try:
            yield
        finally:
            self.durations_ms[step] = round((self.clock() - start) * 1000)

    def as_dict(self) -> dict[str, int | None]:
        """The three latencies, ready to be sent back with the answer.

        A step that did not happen (e.g. no voice) is None.
        """
        return {f"{step}_ms": self.durations_ms.get(step) for step in STEPS}
