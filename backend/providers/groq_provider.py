"""Groq adapter for the LLMProvider contract (tool calling).

- Converts the internal history to Groq's format (assistant message with its
  tool_calls, then one ``tool`` message per tool_call_id).
- Parses tool call arguments; unreadable JSON is flagged in
  ``ToolCall.arguments_error`` instead of raising.
- Retries once on Groq's ``tool_use_failed`` error; every other API error is
  raised unchanged to the caller (the Groq SDK already retries 429, 5xx and
  timeouts itself, ``max_retries=2`` by default).
- Reads ``finish_reason`` so a cut answer ("length") can be flagged.
- Default ``max_tokens`` is ``AGENT_MAX_TOKENS`` (see below).
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from typing import Any

import groq
from services.params import GenerationParams

from providers.base import LLMProvider, LLMResponse, ToolCall, Usage

log = logging.getLogger(__name__)

TOOL_USE_FAILED = "tool_use_failed"
# Default max_tokens for agent calls. 1024 can cut an agent: on Groq the
# reasoning tokens of qwen3 models count in the completion budget. 4096 is the
# highest value GenerationParams accepts (ParamLimits.max_max_tokens).
AGENT_MAX_TOKENS = 4096


def _is_tool_use_failed(exc: groq.BadRequestError) -> bool:
    body = exc.body if isinstance(exc.body, dict) else {}
    error = body.get("error", body)
    return isinstance(error, dict) and error.get("code") == TOOL_USE_FAILED


def _parse_arguments(raw: str | None) -> tuple[dict[str, Any], str]:
    if raw is None or raw.strip() == "":
        return {}, ""
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        return {}, f"JSON invalide ({exc.msg})"
    if not isinstance(parsed, dict):
        return {}, "les arguments doivent être un objet JSON"
    return parsed, ""


class GroqLLMProvider(LLMProvider):
    def __init__(self, client, model: str, params: GenerationParams | None = None) -> None:
        self.client = client
        self.model = model
        self.params = params or GenerationParams.from_request({"max_tokens": AGENT_MAX_TOKENS})

    @staticmethod
    def to_groq_messages(messages: list[dict]) -> list[dict]:
        converted = []
        for message in messages:
            role = message["role"]
            if role == "assistant":
                out = {"role": "assistant", "content": message.get("content") or ""}
                if message.get("tool_calls"):
                    out["tool_calls"] = [
                        {
                            "id": call.id,
                            "type": "function",
                            "function": {
                                "name": call.name,
                                "arguments": json.dumps(call.arguments, ensure_ascii=False),
                            },
                        }
                        for call in message["tool_calls"]
                    ]
                converted.append(out)
            elif role == "tool":
                converted.append(
                    {"role": "tool", "tool_call_id": message["tool_call_id"], "content": message["content"]}
                )
            else:
                converted.append(dict(message))
        return converted

    def complete(
        self, messages: list[dict], params=None, tools: list[dict] | None = None
    ) -> LLMResponse:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": self.to_groq_messages(messages),
            **(params or self.params).as_api_kwargs(),
        }
        if tools:
            kwargs["tools"] = [{"type": "function", "function": schema} for schema in tools]

        try:
            response = self.client.chat.completions.create(**kwargs)
        except groq.BadRequestError as exc:
            if not _is_tool_use_failed(exc):
                raise
            log.warning("groq_tool_use_failed model=%s retrying once", self.model)
            response = self.client.chat.completions.create(**kwargs)
        return self._to_llm_response(response)

    @staticmethod
    def _to_llm_response(response) -> LLMResponse:
        choice = response.choices[0]
        message = choice.message
        tool_calls = []
        for call in message.tool_calls or []:
            arguments, error = _parse_arguments(call.function.arguments)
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
