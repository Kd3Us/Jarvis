"""Orchestrator: an Agent whose only tools are the specialist agents.

Each specialist is wrapped in an ``AgentTool`` (``agent_<name>``, one ``mission``
argument) and runs on the same ``RunState`` as the orchestrator, so findings,
trace and pending actions are shared. ``run_analysis`` is the single entry
point for the interface.

Step 2 (TDD): signatures only, the implementation comes next.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from providers.base import LLMProvider, Usage

from agents.agent import Agent, RunState
from agents.findings import Finding
from agents.loop import PendingAction, TraceStep
from agents.specialists import ACTIVE_SPECIALISTS  # noqa: F401 - used by run_analysis (step 3)
from agents.tools import Tool

AGENT_TOOL_PREFIX = "agent_"
ORCHESTRATOR_NAME = "orchestrateur"
SPEC_KEYS: tuple[str, ...] = ("name", "description", "system_prompt", "tools")
DEFAULT_ORCHESTRATOR_MAX_TURNS = 8
DEFAULT_SPECIALIST_MAX_TURNS = 6
ORCHESTRATOR_PROMPT_PATH = Path(__file__).resolve().parents[1] / "prompts" / "orchestrator.md"

# Status sent back to the orchestrator by an AgentTool
STATUS_DONE, STATUS_INCOMPLETE = "terminé", "incomplet"


def validate_spec(spec: dict) -> None:
    """Raise ValueError if ``spec`` is not a valid specialist declaration."""
    raise NotImplementedError


class AgentTool(Tool):
    """A specialist seen as a tool by the orchestrator."""

    def __init__(
        self,
        spec: dict,
        llm: LLMProvider,
        state: RunState,
        max_turns: int = DEFAULT_SPECIALIST_MAX_TURNS,
    ) -> None:
        raise NotImplementedError

    def execute(self, arguments: dict) -> dict:
        raise NotImplementedError


def load_orchestrator_prompt() -> str:
    raise NotImplementedError


def build_orchestrator(
    llm: LLMProvider,
    state: RunState,
    specialists: list[dict],
    max_turns: int = DEFAULT_ORCHESTRATOR_MAX_TURNS,
    specialist_max_turns: int = DEFAULT_SPECIALIST_MAX_TURNS,
) -> Agent:
    raise NotImplementedError


@dataclass
class AnalysisResult:
    answer: str
    findings: list[Finding] = field(default_factory=list)
    trace: list[TraceStep] = field(default_factory=list)
    pending: list[PendingAction] = field(default_factory=list)
    incomplete: bool = False
    usage: Usage = field(default_factory=Usage)
    llm_calls: int = 0
    error_code: str = ""


def run_analysis(
    request: str,
    llm: LLMProvider,
    specialists: list[dict] | None = None,
    max_turns: int = DEFAULT_ORCHESTRATOR_MAX_TURNS,
    specialist_max_turns: int = DEFAULT_SPECIALIST_MAX_TURNS,
) -> AnalysisResult:
    """Single entry point for the interface. Never raises on a provider error."""
    raise NotImplementedError


__all__: list[str] = [
    "AGENT_TOOL_PREFIX",
    "ORCHESTRATOR_NAME",
    "AgentTool",
    "AnalysisResult",
    "build_orchestrator",
    "load_orchestrator_prompt",
    "run_analysis",
    "validate_spec",
]
