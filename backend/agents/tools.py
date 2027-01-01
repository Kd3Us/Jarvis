"""Tools exposed to the model and the registry that holds them."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from agents.errors import UnknownToolError

EMPTY_PARAMETERS: dict = {"type": "object", "properties": {}}


class Tool:
    """A function the model may call.

    Build it from fields (``Tool(name=..., func=...)``) or subclass it and
    override ``schema()`` / ``execute()``. ``func`` receives the arguments as
    keyword arguments.
    """

    name: str = ""
    description: str = ""
    parameters: dict | None = None
    requires_confirmation: bool = False
    # QUA-03 (agents/loop_guard.py): False when the arguments are a sentence, never written twice in the same words;
    # the calls of the tool are then only counted
    comparable_arguments: bool = True

    def __init__(
        self,
        name: str | None = None,
        description: str | None = None,
        parameters: dict | None = None,
        func: Callable[..., Any] | None = None,
        requires_confirmation: bool | None = None,
    ) -> None:
        if name is not None:
            self.name = name
        if description is not None:
            self.description = description
        if parameters is not None:
            self.parameters = parameters
        if requires_confirmation is not None:
            self.requires_confirmation = requires_confirmation
        self.func = func

    def schema(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.parameters if self.parameters is not None else dict(EMPTY_PARAMETERS),
        }

    def execute(self, arguments: dict) -> Any:
        if self.func is None:
            raise NotImplementedError(f"Tool {self.name!r} has no func and does not override execute()")
        return self.func(**arguments)


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        name = tool.schema()["name"]
        if name in self._tools:
            raise ValueError(f"Tool {name!r} is already registered")
        self._tools[name] = tool

    def get(self, name: str) -> Tool:
        if name not in self._tools:
            raise UnknownToolError()
        return self._tools[name]

    def names(self) -> list[str]:
        return list(self._tools)

    def run(self, name: str, arguments: dict) -> Any:
        return self.get(name).execute(arguments)

    def schemas(self) -> list[dict]:
        return [tool.schema() for tool in self._tools.values()]

    def groq_tools(self) -> list[dict]:
        return [{"type": "function", "function": schema} for schema in self.schemas()]


# --- Minimal JSON Schema validation (no extra dependency) ------------------------------

_TYPE_CHECKS: dict[str, Callable[[Any], bool]] = {
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "array": lambda v: isinstance(v, list),
    "object": lambda v: isinstance(v, dict),
    "null": lambda v: v is None,
}


def validate_arguments(schema: dict, value: Any, path: str = "arguments") -> list[str]:
    """Return the list of problems (in French, for the model). Empty list = valid.

    Supported keywords: type, enum, properties, required, additionalProperties
    (False only), items. Other keywords are ignored.
    """
    expected = schema.get("type")
    if expected is not None:
        types = expected if isinstance(expected, list) else [expected]
        if not any(_TYPE_CHECKS.get(t, lambda v: True)(value) for t in types):
            return [f"{path} : type attendu {'/'.join(types)}, reçu {type(value).__name__}"]

    if "enum" in schema and value not in schema["enum"]:
        return [f"{path} : valeur {value!r} non autorisée (choix : {schema['enum']})"]

    problems: list[str] = []
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                problems.append(f"{path}.{key} : champ obligatoire manquant")
        for key, item in value.items():
            if key in properties:
                problems += validate_arguments(properties[key], item, f"{path}.{key}")
            elif schema.get("additionalProperties") is False:
                problems.append(f"{path}.{key} : champ non prévu")
    if isinstance(value, list) and isinstance(schema.get("items"), dict):
        for index, item in enumerate(value):
            problems += validate_arguments(schema["items"], item, f"{path}[{index}]")
    return problems
