"""Server-sent events of a streamed chat answer (UX-08): ``delta``, ``restart``, then ``done`` or ``error``.

The question runs in its own thread, which does not depend on the request: when the client leaves, the answer is
still completed and stored, or nothing is. The response only reads the events. A failure before the first event is
raised here, so it keeps its HTTP status.
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
from collections.abc import AsyncIterator, Callable
from typing import Any

from fastapi import Request
from fastapi.responses import StreamingResponse

log = logging.getLogger("echo.api")

EVENT_STREAM = "text/event-stream"
KEEP_ALIVE_S = 15.0   # a comment during a long silence (first internal search): the connection stays open
_FAILED = "failed"


def wants_events(request: Request) -> bool:
    accepted = request.headers.get("accept", "").lower().split(",")
    return any(part.split(";", 1)[0].strip() == EVENT_STREAM for part in accepted)


def encode_event(name: str, data: dict[str, Any]) -> bytes:
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode()


class EventListener:
    """The ``ChatListener`` of one question: turns what it hears into events, and measures the first word."""

    def __init__(self, push: Callable[[str, Any], None]) -> None:
        self._push = push
        self._started = time.perf_counter()
        self._first_text_ms: int | None = None

    def _elapsed_ms(self) -> int:
        return round((time.perf_counter() - self._started) * 1000)

    def text(self, part: str) -> None:
        if self._first_text_ms is None:
            self._first_text_ms = self._elapsed_ms()
        self._push("delta", {"text": part})

    def restart(self, tools: list[str]) -> None:
        self._first_text_ms = None   # what was shown was not the answer
        self._push("restart", {"tools": tools})

    def done(self, reply: dict[str, Any]) -> None:
        total_ms = self._elapsed_ms()
        log.info("chat_stream first_text_ms=%s total_ms=%d", self._first_text_ms, total_ms)
        self._push("done", {**reply, "first_text_ms": self._first_text_ms, "total_ms": total_ms})


async def event_response(answer: Callable[[EventListener], dict[str, Any]],
                         error_data: Callable[[Exception], dict[str, Any]]) -> StreamingResponse:
    """Runs ``answer`` in a thread and streams its events. Raises its error if it fails before the first one."""
    loop = asyncio.get_running_loop()
    events: asyncio.Queue[tuple[str, Any]] = asyncio.Queue()

    def push(name: str, data: Any) -> None:
        try:
            loop.call_soon_threadsafe(events.put_nowait, (name, data))
        except RuntimeError:   # the server is stopping: nobody reads any more
            pass

    listener = EventListener(push)

    def run() -> None:
        try:
            listener.done(answer(listener))
        except Exception as exc:  # noqa: BLE001 - given to the request, which translates it
            push(_FAILED, exc)
        except BaseException as exc:  # noqa: BLE001 - a library that stops the thread: the request must end too
            push(_FAILED, RuntimeError(type(exc).__name__))

    threading.Thread(target=run, name="echo-chat", daemon=True).start()
    first = await events.get()
    if first[0] == _FAILED:
        raise first[1]
    return StreamingResponse(_body(first, events, error_data), media_type=EVENT_STREAM,
                             headers={"X-Accel-Buffering": "no"})


async def _body(first: tuple[str, Any], events: asyncio.Queue[tuple[str, Any]],
                error_data: Callable[[Exception], dict[str, Any]]) -> AsyncIterator[bytes]:
    name, data = first
    while True:
        if name == _FAILED:
            yield encode_event("error", error_data(data))
            return
        yield encode_event(name, data)
        if name == "done":
            return
        while True:
            try:
                name, data = await asyncio.wait_for(events.get(), KEEP_ALIVE_S)
                break
            except TimeoutError:
                yield b": keep-alive\n\n"
