"""Agent: a named system prompt + a tool registry, run on a shared RunState."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from providers.base import LLMProvider

from agents.findings import Finding
from agents.loop import PendingAction, TraceStep
from agents.tools import ToolRegistry

FINDINGS_TOOL_NAME = "enregistrer_constats"
INCOMPLETE_MESSAGE = "Analyse incomplète : nombre maximal de tours atteint."


@dataclass
class RunState:
    findings: list[Finding] = field(default_factory=list)
    trace: list[TraceStep] = field(default_factory=list)
    pending: list[PendingAction] = field(default_factory=list)


class Agent:
    def __init__(
        self,
        name: str,
        system_prompt: str,
        registry: ToolRegistry,
        llm: LLMProvider,
        max_turns: int = 6,
    ) -> None:
        raise NotImplementedError

    def run(self, task: str, state: RunState) -> str:
        raise NotImplementedError


def approve(state: RunState, i: int) -> Any:
    raise NotImplementedError


def reject(state: RunState, i: int) -> None:
    raise NotImplementedError
