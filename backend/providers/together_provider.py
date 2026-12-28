"""Together AI adapter for the LLMProvider contract (JAR-02), standard library only.

Same interface and same ``LLMResponse`` as ``groq_provider``: the agent loop does not change.

- Always streamed (``"stream": true``; Qwen4 Max refuses anything else with HTTP 400
  ``streaming_required``), with ``stream_options.include_usage``. If Together refuses
  ``stream_options``, the call is sent again once without it, and never again with it.
- The SSE fragments (``data: {...}`` until ``data: [DONE]``) are put back together: text,
  tool calls merged by ``index`` (id, name, concatenated arguments), ``finish_reason``, usage.
- Reasoning (``delta.reasoning`` / ``delta.reasoning_content``, or a ``<think>`` block in
  the text) is only counted: it never reaches ``LLMResponse``, the history or the logs.
- Time limits: connection, wait before/between fragments, whole answer (``StreamTimeouts``).
- A cut stream, an ``error`` event, a malformed fragment or a stream without ``[DONE]``
  raises ``ProviderStreamError``; an HTTP error ``ProviderHTTPError`` (numbers and fixed
  labels only, never the text of the provider nor the key).
- Retries: 429, 5xx, 524, 529, time limits, connection errors and cut streams, at most
  ``max_retries`` times with a growing wait. Never 400, 401, 402, 403, 404.
- Fallback: once the retries are spent on an availability error (5xx, time limit, cut
  stream, connection), the call is made once with ``fallback_model`` (logged ``llm_fallback``).
- One log line per model call (``llm_call``), numbers and identifiers only.

``transport`` is injectable: the tests give a fake stream in memory, never the network.
"""

from __future__ import annotations

import http.client
import json
import logging
import re
import time
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol
from urllib.parse import urlsplit

from services.params import DEFAULT_LIMITS, GenerationParams
from services.retry import RetryPolicy

from providers.base import LLMProvider, LLMResponse, ToolCall, Usage
from providers.errors import (
    KIND_CONTEXT_LENGTH,
    KIND_OTHER,
    KIND_STREAM_OPTIONS,
    KIND_STREAMING_REQUIRED,
    ProviderConnectionError,
    ProviderError,
    ProviderHTTPError,
    ProviderStreamError,
    ProviderTimeout,
)
from providers.openai_format import parse_arguments, to_openai_messages, tool_schemas

log = logging.getLogger(__name__)

PROVIDER_NAME = "together"
TOGETHER_CHAT_URL = "https://api.together.ai/v1/chat/completions"
USER_AGENT = "echo-together/1.0"
RETRYABLE_STATUSES = frozenset({429, 500, 502, 503, 504, 524, 529})
# 429 means "too many requests": another model of the same account would not help
FALLBACK_STATUSES = RETRYABLE_STATUSES - {429}
REASONING_FIELDS = ("reasoning", "reasoning_content")
MAX_ERROR_BODY_BYTES = 64 * 1024
MAX_RETRY_AFTER_S = 30.0
RETRY_BASE_DELAY_S = 1.0
RETRY_MAX_DELAY_S = 8.0
_THINK_BLOCK = re.compile(r"<think>.*?(?:</think>|$)", re.DOTALL)

# Labels of the time limits and stream errors (logs and exceptions)
STAGE_CONNECT, STAGE_IDLE, STAGE_TOTAL = "connect", "idle", "total"
REASON_ERROR_EVENT, REASON_BAD_FRAGMENT, REASON_NO_DONE, REASON_CUT = "error_event", "bad_fragment", "no_done", "cut"


@dataclass(frozen=True)
class StreamTimeouts:
    connect_s: float = 10.0
    read_s: float = 60.0     # before the first fragment and between two fragments
    total_s: float = 180.0   # whole answer


class HttpStream(Protocol):
    """What a transport returns: status, lower-case headers, body lines, close."""

    status: int
    headers: Mapping[str, str]

    def __iter__(self) -> Iterator[bytes]: ...

    def read(self, amount: int) -> bytes: ...

    def close(self) -> None: ...


Transport = Callable[[str, bytes, dict[str, str], StreamTimeouts], HttpStream]


class _HttpClientStream:
    def __init__(self, connection: http.client.HTTPSConnection, response: http.client.HTTPResponse) -> None:
        self._connection = connection
        self._response = response
        self.status = response.status
        self.headers = {name.lower(): value for name, value in response.getheaders()}

    def __iter__(self) -> Iterator[bytes]:
        return iter(self._response)

    def read(self, amount: int) -> bytes:
        return self._response.read(amount)

    def close(self) -> None:
        self._response.close()
        self._connection.close()


def http_transport(url: str, body: bytes, headers: dict[str, str], timeouts: StreamTimeouts) -> HttpStream:
    """POST with ``http.client``: connection limit, then a read limit for every fragment."""
    parts = urlsplit(url)
    connection = http.client.HTTPSConnection(parts.hostname or "", parts.port or 443, timeout=timeouts.connect_s)
    try:
        connection.connect()
    except TimeoutError:
        connection.close()
        raise ProviderTimeout(STAGE_CONNECT) from None
    except (OSError, http.client.HTTPException) as exc:
        connection.close()
        raise ProviderConnectionError(type(exc).__name__) from None
    try:
        if connection.sock is not None:
            connection.sock.settimeout(timeouts.read_s)
        connection.request("POST", parts.path or "/", body=body, headers=headers)
        response = connection.getresponse()
    except TimeoutError:
        connection.close()
        raise ProviderTimeout(STAGE_IDLE) from None
    except (OSError, http.client.HTTPException) as exc:
        connection.close()
        raise ProviderConnectionError(type(exc).__name__) from None
    return _HttpClientStream(connection, response)


# --- stream ------------------------------------------------------------------------------------


@dataclass
class StreamedAnswer:
    """A streamed answer put back together (reasoning only counted)."""

    text: str = ""
    reasoning_chars: int = 0
    tool_calls: dict[int, dict] = field(default_factory=dict)
    finish_reason: str = ""
    usage: dict | None = None
    first_fragment_s: float | None = None
    half: str = ""   # first half of a character cut between two fragments: it waits for the second one


def _merge_tool_calls(calls: dict[int, dict], deltas: list) -> None:
    for delta in deltas:
        if not isinstance(delta, dict):
            continue
        entry = calls.setdefault(delta.get("index", 0), {"id": "", "name": "", "arguments": ""})
        if delta.get("id"):
            entry["id"] = delta["id"]
        function = delta.get("function") or {}
        if function.get("name"):
            entry["name"] = function["name"]
        entry["arguments"] += function.get("arguments") or ""


def _apply_chunk(answer: StreamedAnswer, chunk: dict, on_text: Callable[[str], None] | None = None) -> bool:
    """Adds one fragment. True if it carried text, reasoning or a tool call."""
    if chunk.get("error"):
        raise ProviderStreamError(REASON_ERROR_EVENT)
    if isinstance(chunk.get("usage"), dict):
        answer.usage = chunk["usage"]
    carried = False
    for choice in chunk.get("choices") or []:
        delta = choice.get("delta") or {}
        if delta.get("content"):
            # Half a character (an emoji cut between two fragments) cannot be written in UTF-8
            content = answer.half + delta["content"]
            answer.half = content[-1] if "\ud800" <= content[-1] <= "\udbff" else ""
            content = content.removesuffix(answer.half).encode("utf-16", "surrogatepass").decode("utf-16", "replace")
            answer.text += content
            carried = True
            if content and on_text is not None:
                on_text(content)
        for name in REASONING_FIELDS:
            if delta.get(name):
                answer.reasoning_chars += len(str(delta[name]))
                carried = True
        if delta.get("tool_calls"):
            _merge_tool_calls(answer.tool_calls, delta["tool_calls"])
            carried = True
        if choice.get("finish_reason"):
            answer.finish_reason = choice["finish_reason"]
    return carried


def read_stream(lines: Iterable[bytes], start: float, clock: Callable[[], float],
                total_s: float, on_text: Callable[[str], None] | None = None) -> StreamedAnswer:
    """Reads the SSE lines until ``data: [DONE]``. ProviderStreamError / ProviderTimeout otherwise."""
    answer = StreamedAnswer()
    try:
        for raw in lines:
            if clock() - start > total_s:
                raise ProviderTimeout(STAGE_TOTAL)
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue   # blank line, comment (": keep-alive"), event name
            data = line[len("data:"):].strip()
            if data == "[DONE]":
                return answer
            try:
                chunk = json.loads(data)
            except json.JSONDecodeError:
                raise ProviderStreamError(REASON_BAD_FRAGMENT) from None
            if not isinstance(chunk, dict):
                raise ProviderStreamError(REASON_BAD_FRAGMENT)
            if _apply_chunk(answer, chunk, on_text) and answer.first_fragment_s is None:
                answer.first_fragment_s = clock() - start
    except TimeoutError:
        raise ProviderTimeout(STAGE_IDLE) from None
    except (OSError, http.client.HTTPException):
        raise ProviderStreamError(REASON_CUT) from None
    raise ProviderStreamError(REASON_NO_DONE)


def _strip_think(text: str) -> tuple[str, int]:
    """Text without ``<think>`` blocks, and the number of characters removed."""
    if "<think>" not in text:
        return text, 0
    cleaned = _THINK_BLOCK.sub("", text)
    return cleaned.strip(), len(text) - len(cleaned)


class VisibleText:
    """The fragments of a text for ``on_text``, without the ``<think>`` blocks, even when a mark is cut between
    two fragments (UX-08). ``start`` begins a new call: ``on_text(None)`` if the previous one had shown something."""

    def __init__(self, on_text: Callable[[str | None], None]) -> None:
        self._on_text = on_text
        self._held, self._hidden, self._shown = "", False, False

    def start(self) -> None:
        if self._shown:
            self._on_text(None)
        self._held, self._hidden, self._shown = "", False, False

    def _show(self, text: str) -> None:
        if text:
            self._shown = True
            self._on_text(text)

    def feed(self, fragment: str) -> None:
        self._held += fragment
        visible = ""
        while True:
            mark = "</think>" if self._hidden else "<think>"
            before, found, after = self._held.partition(mark)
            if not found:
                break
            visible += "" if self._hidden else before
            self._held, self._hidden = after, not self._hidden
        # The end of the text may be the beginning of a mark: kept for the next fragment
        kept = next((n for n in range(min(len(mark) - 1, len(self._held)), 0, -1) if self._held.endswith(mark[:n])), 0)
        cut = len(self._held) - kept
        visible += "" if self._hidden else self._held[:cut]
        self._held = self._held[cut:]
        self._show(visible)

    def end(self) -> None:
        self._show("" if self._hidden else self._held)
        self._held = ""


# --- errors ------------------------------------------------------------------------------------


def _error_kind(status: int, body: bytes) -> str:
    """A fixed label read from the error body; the text itself is never kept."""
    text = body.decode("utf-8", "replace").lower()
    if "streaming_required" in text or "only supports streaming" in text:
        return KIND_STREAMING_REQUIRED
    if status == 400 and "stream_options" in text:
        return KIND_STREAM_OPTIONS
    if "context length" in text or "context_length" in text or "maximum context" in text:
        return KIND_CONTEXT_LENGTH
    return KIND_OTHER


def _retry_after(headers: Mapping[str, str]) -> float | None:
    raw = headers.get("retry-after")
    try:
        return max(float(raw), 0.0) if raw is not None else None
    except ValueError:
        return None


def _label(exc: ProviderError) -> str:
    if isinstance(exc, ProviderHTTPError):
        return f"http_{exc.status}" + (f"_{exc.kind}" if exc.kind else "")
    if isinstance(exc, ProviderTimeout):
        return f"timeout_{exc.stage}"
    if isinstance(exc, ProviderStreamError):
        return f"stream_{exc.reason}"
    if isinstance(exc, ProviderConnectionError):
        return "connection"
    return "provider_error"


def _retryable(exc: ProviderError) -> bool:
    if isinstance(exc, ProviderHTTPError):
        return exc.status in RETRYABLE_STATUSES
    return isinstance(exc, (ProviderTimeout, ProviderConnectionError, ProviderStreamError))


def _fallback_worthy(exc: ProviderError) -> bool:
    if isinstance(exc, ProviderHTTPError):
        return exc.status in FALLBACK_STATUSES
    return isinstance(exc, (ProviderTimeout, ProviderConnectionError, ProviderStreamError))


# --- provider ----------------------------------------------------------------------------------


class TogetherLLMProvider(LLMProvider):
    provider_name = PROVIDER_NAME
    # The max_tokens of a role (config.max_tokens_for) replace the max_tokens of a SPEC
    overrides_spec_max_tokens = True

    def __init__(
        self,
        api_key: str,
        model: str,
        params: GenerationParams | None = None,
        *,
        role: str = "agents",
        fallback_model: str = "",
        max_retries: int = 3,
        final_max_tokens: int | None = None,
        request_token_limit: int | None = None,
        timeouts: StreamTimeouts | None = None,
        transport: Transport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.perf_counter,
        url: str = TOGETHER_CHAT_URL,
    ) -> None:
        if not api_key:
            raise ValueError("TOGETHER_API_KEY absente : ajoute-la dans le fichier .env")
        self._api_key = api_key
        self.model = model
        self.params = params or GenerationParams.from_request({"max_tokens": DEFAULT_LIMITS.max_max_tokens})
        self.role = role
        self.fallback_model = fallback_model or ""
        self.max_retries = max(max_retries, 0)
        self.final_max_tokens = final_max_tokens
        self.request_token_limit = request_token_limit
        self.timeouts = timeouts or StreamTimeouts()
        self._transport = transport or http_transport
        self._sleep = sleep
        self._clock = clock
        self.url = url
        self._stream_usage = True
        self._delays = RetryPolicy(base_delay=RETRY_BASE_DELAY_S, max_delay=RETRY_MAX_DELAY_S)

    def __repr__(self) -> str:   # never the key
        return f"TogetherLLMProvider(model={self.model!r}, role={self.role!r})"

    # --- contract ------------------------------------------------------------------------------

    def complete(self, messages: list[dict], params=None, tools: list[dict] | None = None) -> LLMResponse:
        return self.complete_live(messages, params, tools)

    def complete_live(self, messages: list[dict], params=None, tools: list[dict] | None = None,
                      on_text: Callable[[str | None], None] | None = None) -> LLMResponse:
        body: dict[str, Any] = {"messages": to_openai_messages(messages), **(params or self.params).as_api_kwargs()}
        if tools:
            body["tools"] = tool_schemas(tools)
        live = VisibleText(on_text) if on_text is not None else None
        try:
            return self._with_retries(self.model, body, live)
        except ProviderError as exc:
            if not self._can_fall_back(exc):
                raise
            log.warning("llm_fallback provider=%s role=%s model=%s fallback_model=%s error=%s",
                        PROVIDER_NAME, self.role, self.model, self.fallback_model, _label(exc))
            return self._attempt(self.fallback_model, body, live)

    def stream(self, messages: list[dict], params=None) -> Iterator[str]:
        """Not used by the agent loop: yields the whole answer once it is complete."""
        response = self.complete(messages, params=params)
        if response.text:
            yield response.text

    # --- calls ---------------------------------------------------------------------------------

    def _can_fall_back(self, exc: ProviderError) -> bool:
        return bool(self.fallback_model) and self.fallback_model != self.model and _fallback_worthy(exc)

    def _with_retries(self, model: str, body: dict, live: VisibleText | None = None) -> LLMResponse:
        attempts = self.max_retries + 1
        for attempt in range(1, attempts + 1):
            try:
                return self._attempt(model, body, live)
            except ProviderError as exc:
                if attempt == attempts or not _retryable(exc):
                    raise
                delay = self._delays.delay_for(attempt)
                if isinstance(exc, ProviderHTTPError) and exc.retry_after is not None:
                    delay = min(max(delay, exc.retry_after), MAX_RETRY_AFTER_S)
                log.warning("llm_retry provider=%s role=%s model=%s attempt=%d error=%s delay_s=%.1f",
                            PROVIDER_NAME, self.role, model, attempt, _label(exc), delay)
                self._sleep(delay)
        raise RuntimeError("inaccessible")

    def _attempt(self, model: str, body: dict, live: VisibleText | None = None) -> LLMResponse:
        """One streamed call (and one more without stream_options if Together refuses it)."""
        if live is not None:
            live.start()
        payload = {"model": model, **body, "stream": True}
        if self._stream_usage:
            payload["stream_options"] = {"include_usage": True}
        start = self._clock()
        try:
            answer = self._send(payload, start, live)
        except ProviderHTTPError as exc:
            if exc.kind == KIND_STREAM_OPTIONS and self._stream_usage:
                log.warning("together_stream_options_refused role=%s model=%s retry=without", self.role, model)
                self._stream_usage = False
                return self._attempt(model, body, live)
            self._log_failure(model, start, exc)
            raise
        except ProviderError as exc:
            self._log_failure(model, start, exc)
            raise
        if live is not None:
            live.end()
        return self._to_response(model, answer, self._clock() - start)

    def _send(self, payload: dict, start: float, live: VisibleText | None = None) -> StreamedAnswer:
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
            "User-Agent": USER_AGENT,
        }
        stream = self._transport(self.url, json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                                 headers, self.timeouts)
        try:
            if stream.status >= 400:
                try:
                    body = stream.read(MAX_ERROR_BODY_BYTES)
                except (OSError, http.client.HTTPException):
                    body = b""
                raise ProviderHTTPError(stream.status, _error_kind(stream.status, body),
                                        _retry_after(stream.headers))
            return read_stream(stream, start, self._clock, self.timeouts.total_s,
                               live.feed if live is not None else None)
        finally:
            stream.close()

    def _to_response(self, model: str, answer: StreamedAnswer, duration_s: float) -> LLMResponse:
        text, think_chars = _strip_think(answer.text)
        reasoning_chars = answer.reasoning_chars + think_chars
        tool_calls = []
        for index in sorted(answer.tool_calls):
            call = answer.tool_calls[index]
            call_id = call["id"]
            if not call_id:
                call_id = f"call_{index}"
                log.warning("together_tool_call_without_id role=%s model=%s index=%d", self.role, model, index)
            arguments, error = parse_arguments(call["arguments"])
            tool_calls.append(ToolCall(call_id, call["name"], arguments, error))
        usage = answer.usage or {}
        if answer.usage is None:
            log.warning("llm_usage_missing provider=%s role=%s model=%s", PROVIDER_NAME, self.role, model)
        response = LLMResponse(
            text=text,
            tool_calls=tool_calls,
            usage=Usage(prompt_tokens=int(usage.get("prompt_tokens") or 0),
                        completion_tokens=int(usage.get("completion_tokens") or 0)),
            finish_reason=answer.finish_reason,
        )
        ttft = "-" if answer.first_fragment_s is None else str(round(answer.first_fragment_s * 1000))
        log.info("llm_call provider=%s role=%s model=%s ttft_ms=%s total_ms=%d prompt_tokens=%d "
                 "completion_tokens=%d finish_reason=%s reasoning_chars=%d",
                 PROVIDER_NAME, self.role, model, ttft, round(duration_s * 1000), response.usage.prompt_tokens,
                 response.usage.completion_tokens, response.finish_reason or "-", reasoning_chars)
        return response

    def _log_failure(self, model: str, start: float, exc: ProviderError) -> None:
        log.warning("llm_call_failed provider=%s role=%s model=%s total_ms=%d error=%s",
                    PROVIDER_NAME, self.role, model, round((self._clock() - start) * 1000), _label(exc))
