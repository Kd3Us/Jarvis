"""Tools exposed to the model and the registry that holds them."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any


class Tool:
    name: str = ""
    description: str = ""
    parameters: dict | None = None
    requires_confirmation: bool = False

    def __init__(
        self,
        name: str | None = None,
        description: str | None = None,
        parameters: dict | None = None,
        func: Callable[..., Any] | None = None,
        requires_confirmation: bool | None = None,
    ) -> None:
        raise NotImplementedError

    def schema(self) -> dict:
        raise NotImplementedError

    def execute(self, arguments: dict) -> Any:
        raise NotImplementedError


class ToolRegistry:
    def __init__(self) -> None:
        raise NotImplementedError

    def register(self, tool: Tool) -> None:
        raise NotImplementedError

    def get(self, name: str) -> Tool:
        raise NotImplementedError

    def names(self) -> list[str]:
        raise NotImplementedError

    def run(self, name: str, arguments: dict) -> Any:
        raise NotImplementedError

    def schemas(self) -> list[dict]:
        raise NotImplementedError

    def groq_tools(self) -> list[dict]:
        raise NotImplementedError
