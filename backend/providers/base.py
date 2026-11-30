"""Contract: LLM provider interface and the objects it exchanges.

Taken from the TDD test suite (LLM part only), with two additions agreed
for the agent loop:
- ``LLMProvider.complete`` accepts ``tools`` (flat schemas from ToolRegistry.schemas()).
- ``ToolCall.arguments_error`` is filled by the adapter when the model sent
  arguments that are not valid JSON; ``arguments`` is then ``{}``.

Internal message format (provider-neutral, converted by each adapter):
- ``{"role": "system" | "user", "content": str}``
- ``{"role": "assistant", "content": str, "tool_calls": list[ToolCall]}``
- ``{"role": "tool", "tool_call_id": str, "name": str, "content": str}``
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Usage:
    prompt_tokens: int = 0
    completion_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    arguments_error: str = ""


@dataclass
class LLMResponse:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    usage: Usage = field(default_factory=Usage)
    finish_reason: str = ""  # "length" = cut by max_tokens


class LLMProvider(ABC):
    @abstractmethod
    def complete(
        self, messages: list[dict], params=None, tools: list[dict] | None = None
    ) -> LLMResponse: ...

    @abstractmethod
    def stream(self, messages: list[dict], params=None) -> Iterator[str]: ...
