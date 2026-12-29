"""What the user gives to Echo is deleted after 24 hours at most (QUA-05, docs/PRIVACY.md).

Everything is in memory, so « kept » means « in the memory of this program ». The delay starts when the data arrives
(PDF or saved analysis); asking questions does not extend it. ``RetentionWatch`` checks every minute, so that nobody
needs to come back for the data to be deleted; the session also checks before each answer.
"""

from __future__ import annotations

import logging
import math
import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

import config

log = logging.getLogger("echo.api")

MAX_HOURS = 24.0
CHECK_EVERY_S = 60.0

# What each provider says about the data it receives (docs/PRIVACY.md, read on 2026-12-28)
PROVIDER_POLICIES: dict[str, dict[str, str]] = {
    config.PROVIDER_TOGETHER: {"name": "Together AI",
                               "policy_url": "https://docs.together.ai/docs/administration/privacy"},
    config.PROVIDER_GROQ: {"name": "Groq", "policy_url": "https://console.groq.com/docs/your-data"},
}


def retention_seconds() -> float:
    """``ECHO_RETENTION_HOURS``, read at each call. It can only shorten the promise: anything else is 24 hours."""
    try:
        hours = float(os.getenv("ECHO_RETENTION_HOURS", "").strip() or MAX_HOURS)
    except ValueError:
        hours = MAX_HOURS
    if not math.isfinite(hours) or not 0 < hours <= MAX_HOURS:
        hours = MAX_HOURS
    return hours * 3600


@dataclass(frozen=True)
class Moment:
    """The two clocks of the computer, in seconds."""

    wall: float     # date and hour: goes on while the computer sleeps, but the user can change it
    steady: float   # never goes back, but can stop during a sleep


def now() -> Moment:
    return Moment(time.time(), time.monotonic())


def age_seconds(since: Moment, current: Moment) -> float:
    """The longest of the two: neither a sleep nor a change of the date can keep the data longer."""
    return max(current.wall - since.wall, current.steady - since.steady)


_STARTED = now()


def elapsed_seconds() -> float:
    """Time since the start of the program, by the clock that went the furthest (SIREN lookups)."""
    return age_seconds(_STARTED, now())


class RetentionWatch:
    """Calls ``purge`` now, then every ``every_s`` seconds, in a thread, until ``stop``."""

    def __init__(self, purge: Callable[[], object], every_s: float | None = None) -> None:
        self._purge = purge
        self._every_s = CHECK_EVERY_S if every_s is None else every_s
        self._stopped = threading.Event()
        self._thread = threading.Thread(target=self._run, name="echo-retention", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stopped.set()
        self._thread.join(timeout=5)

    def _run(self) -> None:
        while True:
            try:
                self._purge()
            except Exception as exc:  # noqa: BLE001 - the next check must still happen; no detail in the log
                log.error("retention_check_failed error=%s", type(exc).__name__)
            if self._stopped.wait(self._every_s):
                return


def privacy_notice() -> dict[str, object]:
    """What the screen says to the user: how long, and to whom the text and the voice are sent."""
    try:
        text_provider = PROVIDER_POLICIES[config.provider()]
    except ValueError:   # unknown LLM_PROVIDER: the analysis will say it
        text_provider = None
    return {"retention_hours": retention_seconds() / 3600, "text_provider": text_provider,
            "voice_provider": PROVIDER_POLICIES[config.PROVIDER_TOGETHER]}
