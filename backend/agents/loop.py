"""Agent loop: call the model with tools, run the requested tools, repeat."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from providers.base import LLMProvider

from agents.tools import Tool, ToolRegistry

MAX_TOOL_RESULT_CHARS = 4000
MAX_IDENTICAL_CALLS = 2
PENDING_MESSAGE = "en attente de validation humaine"


@dataclass
class TraceStep:
    agent: str
    event: str
    tool: str
    arguments: dict[str, Any] = field(default_factory=dict)
    duration_ms: int = 0


@dataclass
class PendingAction:
    agent: str
    tool: Tool
    arguments: dict[str, Any]
    tool_call_id: str = ""
    status: str = "en attente"
    result: Any = None


@dataclass
class AgentResult:
    text: str
    stop_reason: str
    trace: list[TraceStep] = field(default_factory=list)
    pending: list[PendingAction] = field(default_factory=list)


class AgentLoop:
    def __init__(
        self,
        llm: LLMProvider,
        registry: ToolRegistry,
        max_turns: int = 6,
        agent_name: str = "agent",
    ) -> None:
        raise NotImplementedError

    def run(self, messages: list[dict]) -> AgentResult:
        raise NotImplementedError
