"""The words of a chat answer as the model writes them (UX-08).

``LiveLLM`` goes between the chat and its model for one question: the agent loop, the memory and the final
answer do not change. The listener only shows: what counts is the answer stored at the end.
"""

from __future__ import annotations

from typing import Any, Protocol

from providers.base import LLMProvider, LLMResponse

from agents.chat import CHAT_TOOL_NAMES


class ChatListener(Protocol):
    def text(self, part: str) -> None:
        """A piece of the answer being written."""

    def restart(self, tools: list[str]) -> None:
        """Forget the pieces: they were not the answer. ``tools``: what the model is using, if anything."""


class LiveLLM(LLMProvider):
    def __init__(self, llm: LLMProvider, listener: ChatListener) -> None:
        self._llm = llm
        self._listener = listener

    def __getattr__(self, name: str) -> Any:   # settings of the model (params, overrides_spec_max_tokens…)
        return getattr(self._llm, name)

    def _on_text(self, part: str | None) -> None:
        if part is None:
            self._listener.restart([])
        else:
            self._listener.text(part)

    def complete(self, messages: list[dict], params=None, tools: list[dict] | None = None) -> LLMResponse:
        response = self._llm.complete_live(messages, params=params, tools=tools, on_text=self._on_text)
        if response.tool_calls:   # the text of this turn, if any, announced the tool: the answer comes later
            asked = {call.name for call in response.tool_calls} & {tool["name"] for tool in tools or []}   # a tool it has
            self._listener.restart([name for name in CHAT_TOOL_NAMES if name in asked])
        return response

    def stream(self, messages: list[dict], params=None):
        return self._llm.stream(messages, params=params)


__all__ = ["ChatListener", "LiveLLM"]
