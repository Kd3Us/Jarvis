"""Groq adapter for the LLMProvider contract (tool calling)."""

from __future__ import annotations

from collections.abc import Iterator

from providers.base import LLMProvider, LLMResponse


class GroqLLMProvider(LLMProvider):
    def __init__(self, client, model: str) -> None:
        raise NotImplementedError

    def to_groq_messages(self, messages: list[dict]) -> list[dict]:
        raise NotImplementedError

    def complete(
        self, messages: list[dict], params=None, tools: list[dict] | None = None
    ) -> LLMResponse:
        raise NotImplementedError

    def stream(self, messages: list[dict], params=None) -> Iterator[str]:
        raise NotImplementedError
