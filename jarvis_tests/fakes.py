"""Test doubles: no network call, everything is scripted and inspectable.

Taken from the TDD suite (FakeLLMProvider only). Changes for the agent loop:
- ``complete`` accepts ``tools`` and records it.
- each call records a copy of the message list, so later turns do not
  change what an earlier call received.
"""

from providers.base import LLMProvider, LLMResponse, Usage


class FakeLLMProvider(LLMProvider):
    """Replays scripted replies. The last reply repeats forever."""

    def __init__(self, replies=None, error: Exception | None = None):
        self.replies = list(replies or ["Ahoy, matelot !"])
        self.error = error
        self.calls: list[dict] = []

    def _next(self) -> LLMResponse:
        item = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(item, LLMResponse):
            return item
        return LLMResponse(text=item, usage=Usage(prompt_tokens=10, completion_tokens=5))

    def complete(self, messages, params=None, tools=None) -> LLMResponse:
        self.calls.append({"messages": list(messages), "params": params, "tools": tools})
        if self.error:
            raise self.error
        return self._next()

    def stream(self, messages, params=None):
        response = self.complete(messages, params)
        words = response.text.split(" ")
        for index, word in enumerate(words):
            yield word + (" " if index < len(words) - 1 else "")
