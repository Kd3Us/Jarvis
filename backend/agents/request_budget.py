"""Size of the next request of an agent (MVP-20, Groq 413 « Request too large »).

Groq's free tier allows 8000 tokens per minute, and one request whose prompt plus
``max_tokens`` goes over it is refused with HTTP 413. The loop therefore checks
every request before sending it:

1. ``RequestForecast``: the first request is estimated from its characters
   (``estimate_tokens``). From the second one, the forecast starts from the real
   tokens Groq returned for the previous call (``prompt_tokens`` +
   ``completion_tokens``) and only estimates the messages added since (tool
   results). ``max_tokens`` of the next call is added.
2. ``truncate_tool_results``: over the limit, old tool results are cut to
   ``TRUNCATED_RESULT_CHARS`` with ``TRUNCATION_MARKER`` (the loop then switches to
   the final mode, see ``agents/loop.py``).

Measured live on 2026-12-01: the Interne tool results weigh about 30 % more real
tokens than the character estimate; the Bilan prompts 4-7 %.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass

from providers.base import Usage

# Estimate without a tokenizer: JSON characters / 3, rounded up.
CHARS_PER_TOKEN = 3
# Groq free tier: tokens per minute of the model (prompt + max_tokens of one request).
GROQ_TPM_LIMIT = 8000
# Kept free under the limit: the estimate of the new messages can be ~30 % short.
REQUEST_TOKEN_MARGIN = 1000
# Forecast (prompt + max_tokens) that a request of a budgeted agent never exceeds (Groq).
REQUEST_TOKEN_LIMIT = GROQ_TPM_LIMIT - REQUEST_TOKEN_MARGIN
# SPEC value of "budget_tokens" (JAR-02): the limit of the provider, read at run time
# (``request_token_limit`` of the provider: 32 000 on Together; REQUEST_TOKEN_LIMIT otherwise).
PROVIDER_BUDGET = "fournisseur"
# max_tokens of the final call (only enregistrer_constats): the live call used 616 (Groq).
# A provider may set its own (``final_max_tokens``: 2048 on Together, config.max_tokens_for("final")).
FINAL_MAX_TOKENS = 900
# max_tokens assumed for a provider that does not expose its settings
# (same value as providers.groq_provider.AGENT_MAX_TOKENS, tested).
FALLBACK_MAX_TOKENS = 4096
TRUNCATED_RESULT_CHARS = 200
TRUNCATION_MARKER = "[résultat tronqué]"


def _for_estimate(message: dict) -> dict:
    out = {key: value for key, value in message.items() if key != "tool_calls"}
    if message.get("tool_calls"):
        out["tool_calls"] = [{"id": call.id, "name": call.name, "arguments": call.arguments}
                             for call in message["tool_calls"]]
    return out


def _tools_chars(tools: list[dict] | None) -> int:
    if not tools:
        return 0
    return len(json.dumps([{"type": "function", "function": schema} for schema in tools], ensure_ascii=False))


def estimate_tokens(messages: list[dict], tools: list[dict] | None = None) -> int:
    """Estimated tokens of a request: messages and tool schemas as JSON, / CHARS_PER_TOKEN."""
    chars = len(json.dumps([_for_estimate(m) for m in messages], ensure_ascii=False, default=str))
    return -(-(chars + _tools_chars(tools)) // CHARS_PER_TOKEN)


# --- truncation ------------------------------------------------------------------------


def last_turn_start(history: list[dict]) -> int:
    """Index of the first message after the last assistant answer (its tool results)."""
    for index in range(len(history) - 1, -1, -1):
        if history[index]["role"] == "assistant":
            return index + 1
    return len(history)


def _truncated(content: str) -> str:
    return f"{content[:TRUNCATED_RESULT_CHARS]} … {TRUNCATION_MARKER}"


def truncate_tool_results(history: list[dict], keep_last_turn: bool = True) -> list[tuple[int, int]]:
    """Cut the tool results of ``history`` in place (all but the last turn's by default).

    Returns ``(index, characters saved)`` for every message changed. A result
    already short or already cut is left as it is.
    """
    end = last_turn_start(history) if keep_last_turn else len(history)
    changed = []
    for index in range(end):
        message = history[index]
        content = message.get("content") or ""
        if message["role"] != "tool" or content.endswith(TRUNCATION_MARKER):
            continue
        shorter = _truncated(content)
        if len(shorter) >= len(content):
            continue
        history[index] = {**message, "content": shorter}
        changed.append((index, len(json.dumps(content, ensure_ascii=False))
                        - len(json.dumps(shorter, ensure_ascii=False))))
    return changed


# --- forecast --------------------------------------------------------------------------


@dataclass
class RequestForecast:
    """Forecast of the next request of one run, from the real tokens of the last call."""

    prompt_tokens: int = 0       # real, last call (0 = no call yet, or provider gave none)
    completion_tokens: int = 0   # real, last call: its answer is resent in the next prompt
    counted: int = 0             # history[:counted] is covered by the two numbers above
    ratio: float = 1.0           # real prompt tokens / estimate, last call
    sent_tools_chars: int = 0    # tool schemas of the last call
    saved_tokens: int = 0        # removed since the last call (truncation), in real tokens

    def after_call(self, sent: list[dict], tools: list[dict] | None, usage: Usage) -> None:
        """Record a successful call; its answer is appended to the history right after."""
        estimate = estimate_tokens(sent, tools)
        self.prompt_tokens = usage.prompt_tokens
        self.completion_tokens = usage.completion_tokens
        self.counted = len(sent) + 1
        self.ratio = usage.prompt_tokens / estimate if usage.prompt_tokens > 0 and estimate > 0 else 1.0
        self.sent_tools_chars = _tools_chars(tools)
        self.saved_tokens = 0

    def _real(self, chars: int) -> int:
        """Characters removed from what Groq counted, as real tokens, never overestimated."""
        return math.floor(chars / CHARS_PER_TOKEN * min(1.0, self.ratio))

    def record_truncation(self, changed: list[tuple[int, int]]) -> None:
        """Truncated messages already counted by Groq lower the next forecast."""
        self.saved_tokens += self._real(sum(saved for index, saved in changed if index < self.counted))

    def forecast(self, history: list[dict], tools: list[dict] | None, max_tokens: int) -> int:
        """Prompt tokens of the next request + ``max_tokens``."""
        if self.prompt_tokens <= 0:
            return estimate_tokens(history, tools) + max_tokens
        added = history[self.counted:]
        added_tokens = estimate_tokens(added, None) if added else 0
        fewer_tools = self._real(max(self.sent_tools_chars - _tools_chars(tools), 0))
        prompt = self.prompt_tokens + self.completion_tokens + added_tokens - self.saved_tokens - fewer_tools
        return prompt + max_tokens
