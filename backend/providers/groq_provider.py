"""Groq adapter for the LLMProvider contract (tool calling).

- Converts the internal history to Groq's format (assistant message with its
  tool_calls, then one ``tool`` message per tool_call_id).
- Parses tool call arguments; unreadable JSON is flagged in
  ``ToolCall.arguments_error`` instead of raising.
- Retries once on Groq's ``tool_use_failed`` error; every other API error is
  raised unchanged to the caller (the Groq SDK retries 429, 5xx and timeouts
  itself: ``GROQ_MAX_RETRIES`` with a client built by ``build_groq_client``).
- Reads ``finish_reason`` so a cut answer ("length") can be flagged.
- Default ``max_tokens`` is ``AGENT_MAX_TOKENS`` (see below).
- One ``llm_call`` log line per call (numbers and identifiers only; ``ttft_ms=-``: not streamed).
- Sends ``reasoning_effort`` only when it is set (``build_agent_llm`` takes it
  from ``config.LLM_REASONING_EFFORT``).
- On HTTP 413 or 429, logs only the numbers of Groq's answer (``limit_numbers``:
  limit, used, requested, retry-after...) and the ``max_tokens`` sent, never its
  text: they show whether Groq counts prompt + max_tokens (MVP-20).

Build the client and the provider with ``build_groq_client`` and
``build_agent_llm``: scripts and interface share the same settings.
"""

from __future__ import annotations

import logging
import os
import re
import time
from collections.abc import Iterator
from typing import Any

import groq
from services.params import GenerationParams

from providers.base import LLMProvider, LLMResponse, ToolCall, Usage
from providers.errors import ProviderHTTPError
from providers.openai_format import parse_arguments, to_openai_messages, tool_schemas
from providers.rate_limiter import (
    TOO_MANY_REQUESTS,
    RateLimiter,
    limiter_for,
    retry_after,
)

log = logging.getLogger(__name__)

TOOL_USE_FAILED = "tool_use_failed"
# Default max_tokens for agent calls. 1024 can cut an agent: on Groq the
# reasoning tokens of qwen3 models count in the completion budget. 4096 is the
# highest value GenerationParams accepts (ParamLimits.max_max_tokens).
AGENT_MAX_TOKENS = 4096
# Retries of the Groq SDK itself (429, 5xx, timeouts; it waits as told by the
# retry-after header). Echo never retries a provider error on top of it.
GROQ_MAX_RETRIES = 5
LIMIT_STATUSES = frozenset({413, 429})
# Numbers read from the message of a Groq limit error, e.g. « (TPM): Limit 8000, Requested 9120 »
_MESSAGE_NUMBERS = {
    "limit": re.compile(r"\bLimit:?\s*(\d+)"),
    "used": re.compile(r"\bUsed:?\s*(\d+)"),
    "requested": re.compile(r"\bRequested:?\s*(\d+)"),
}
_LIMIT_UNIT = re.compile(r"\((TPM|TPD|RPM|RPD|ITPM|OTPM|ASH|ASD)\)")
_HEADER_NUMBERS = {
    "retry_after": "retry-after",
    "limit_tokens": "x-ratelimit-limit-tokens",
    "remaining_tokens": "x-ratelimit-remaining-tokens",
    "limit_requests": "x-ratelimit-limit-requests",
    "remaining_requests": "x-ratelimit-remaining-requests",
}
_LOG_ORDER = ("unit", "limit", "used", "requested", *_HEADER_NUMBERS)
_DIGITS = re.compile(r"\d+")


def _is_tool_use_failed(exc: groq.BadRequestError) -> bool:
    body = exc.body if isinstance(exc.body, dict) else {}
    error = body.get("error", body)
    return isinstance(error, dict) and error.get("code") == TOOL_USE_FAILED


def limit_numbers(exc: groq.APIStatusError) -> dict[str, int | str]:
    """Numbers of a Groq limit error (and its unit among a fixed list), never its text."""
    body = exc.body if isinstance(exc.body, dict) else {}
    error = body.get("error", body)
    message = error.get("message") if isinstance(error, dict) else None
    numbers: dict[str, int | str] = {}
    if isinstance(message, str):
        unit = _LIMIT_UNIT.search(message)
        if unit:
            numbers["unit"] = unit.group(1)
        for name, pattern in _MESSAGE_NUMBERS.items():
            found = pattern.search(message)
            if found:
                numbers[name] = int(found.group(1))
    headers = getattr(getattr(exc, "response", None), "headers", None) or {}
    for name, header in _HEADER_NUMBERS.items():
        value = headers.get(header)
        if value is not None and _DIGITS.fullmatch(value.strip()):
            numbers[name] = int(value)
    return numbers


def _log_limit_error(exc: groq.APIStatusError, max_tokens: int) -> None:
    numbers = limit_numbers(exc)
    details = " ".join(f"{name}={numbers[name]}" for name in _LOG_ORDER if name in numbers)
    log.warning("groq_limit_error status=%d max_tokens=%d %s",
                exc.status_code, max_tokens, details or "numbers=absent")


class GroqLLMProvider(LLMProvider):
    def __init__(
        self,
        client,
        model: str,
        params: GenerationParams | None = None,
        reasoning_effort: str | None = None,
        role: str = "agents",
    ) -> None:
        self.client = client
        self.model = model
        self.params = params or GenerationParams.from_request({"max_tokens": AGENT_MAX_TOKENS})
        self.reasoning_effort = reasoning_effort or None
        self.role = role   # only for the llm_call log line

    @staticmethod
    def to_groq_messages(messages: list[dict]) -> list[dict]:
        return to_openai_messages(messages)

    def complete(
        self, messages: list[dict], params=None, tools: list[dict] | None = None
    ) -> LLMResponse:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": self.to_groq_messages(messages),
            **(params or self.params).as_api_kwargs(),
        }
        if tools:
            kwargs["tools"] = tool_schemas(tools)
        if self.reasoning_effort:
            kwargs["reasoning_effort"] = self.reasoning_effort

        start = time.perf_counter()
        try:
            try:
                response = self.client.chat.completions.create(**kwargs)
            except groq.BadRequestError as exc:
                if not _is_tool_use_failed(exc):
                    raise
                log.warning("groq_tool_use_failed model=%s retrying once", self.model)
                response = self.client.chat.completions.create(**kwargs)
        except groq.APIConnectionError as exc:
            if isinstance(exc.__cause__, ProviderHTTPError):     # raised by the bucket, wrapped by the SDK
                raise exc.__cause__ from None
            raise
        except groq.APIStatusError as exc:
            if exc.status_code in LIMIT_STATUSES:
                _log_limit_error(exc, kwargs["max_tokens"])
            raise
        result = self._to_llm_response(response)
        log.info("llm_call provider=groq role=%s model=%s ttft_ms=- total_ms=%d prompt_tokens=%d "
                 "completion_tokens=%d finish_reason=%s",
                 self.role, self.model, round((time.perf_counter() - start) * 1000),
                 result.usage.prompt_tokens, result.usage.completion_tokens, result.finish_reason or "-")
        return result

    @staticmethod
    def _to_llm_response(response) -> LLMResponse:
        choice = response.choices[0]
        message = choice.message
        tool_calls = []
        for call in message.tool_calls or []:
            arguments, error = parse_arguments(call.function.arguments)
            tool_calls.append(ToolCall(call.id, call.function.name, arguments, error))
        usage = getattr(response, "usage", None)
        return LLMResponse(
            text=message.content or "",
            tool_calls=tool_calls,
            usage=Usage(
                prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
                completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
            ),
            finish_reason=getattr(choice, "finish_reason", "") or "",
        )

    def stream(self, messages: list[dict], params=None) -> Iterator[str]:
        raise NotImplementedError("Streaming is not used by the agent loop yet")


def limited_http_client(limiter: RateLimiter, **options) -> groq.DefaultHttpxClient:
    """The HTTP client of the SDK behind ``limiter`` (QUA-03): its retries go through the bucket too."""
    def after(response) -> None:
        if response.status_code == TOO_MANY_REQUESTS:
            limiter.refused(retry_after(response.headers))
        else:
            limiter.accepted()

    hooks = {"request": [lambda _request: limiter.acquire()], "response": [after]}
    return groq.DefaultHttpxClient(event_hooks=hooks, **options)


def build_groq_client(api_key: str | None = None) -> groq.Groq:
    """The single way to build the Groq client (scripts and interface).

    The key comes from ``api_key`` or from ``GROQ_KEY`` in the environment
    (load the ``.env`` before calling). The SDK retries 429, 5xx and timeouts
    ``GROQ_MAX_RETRIES`` times, through the token bucket of the account.
    """
    key = api_key or os.getenv("GROQ_KEY")
    if not key:
        raise ValueError("GROQ_KEY absente : ajoute-la dans le fichier .env")
    return groq.Groq(api_key=key, max_retries=GROQ_MAX_RETRIES, http_client=limited_http_client(limiter_for("groq")))


def build_agent_llm(client=None) -> GroqLLMProvider:
    """Provider for the agents: ``config.LLM_MODEL`` and ``config.LLM_REASONING_EFFORT``.

    ``client`` defaults to ``build_groq_client()``.
    """
    import config  # read at call time, after the .env is loaded

    return GroqLLMProvider(
        client if client is not None else build_groq_client(),
        config.LLM_MODEL,
        reasoning_effort=config.LLM_REASONING_EFFORT or None,
    )
