"""Tool built from fields, and ToolRegistry rules added by the MVP prompt."""

import pytest
from agents.errors import UnknownToolError
from agents.tools import Tool, ToolRegistry

ADD_PARAMETERS = {
    "type": "object",
    "properties": {"a": {"type": "integer"}, "b": {"type": "integer"}},
    "required": ["a", "b"],
}


def add_tool(name="additionner", requires_confirmation=False):
    return Tool(
        name=name,
        description="Additionne deux entiers",
        parameters=ADD_PARAMETERS,
        func=lambda a, b: a + b,
        requires_confirmation=requires_confirmation,
    )


@pytest.mark.unit
def test_tool_schema_is_built_from_its_fields():
    assert add_tool().schema() == {
        "name": "additionner",
        "description": "Additionne deux entiers",
        "parameters": ADD_PARAMETERS,
    }


@pytest.mark.unit
def test_tool_calls_its_function_with_the_arguments_as_keywords():
    assert add_tool().execute({"a": 2, "b": 3}) == 5


@pytest.mark.unit
def test_confirmation_is_not_required_by_default():
    tool = Tool(name="t", description="d", parameters={"type": "object", "properties": {}}, func=lambda: 1)
    assert tool.requires_confirmation is False
    assert add_tool(requires_confirmation=True).requires_confirmation is True


@pytest.mark.unit
def test_tool_without_parameters_exposes_an_empty_object_schema():
    tool = Tool(name="t", description="d", func=lambda: 1)
    assert tool.schema()["parameters"] == {"type": "object", "properties": {}}


@pytest.mark.unit
def test_registry_refuses_a_duplicate_name():
    registry = ToolRegistry()
    registry.register(add_tool())
    with pytest.raises(ValueError):
        registry.register(add_tool())


@pytest.mark.unit
def test_registry_reads_a_tool_by_name():
    registry = ToolRegistry()
    tool = add_tool()
    registry.register(tool)
    assert registry.get("additionner") is tool
    assert registry.names() == ["additionner"]


@pytest.mark.unit
def test_registry_get_rejects_an_unknown_name():
    with pytest.raises(UnknownToolError):
        ToolRegistry().get("inconnu")


@pytest.mark.unit
def test_registry_exports_the_groq_tools_format():
    registry = ToolRegistry()
    registry.register(add_tool())
    assert registry.groq_tools() == [
        {
            "type": "function",
            "function": {
                "name": "additionner",
                "description": "Additionne deux entiers",
                "parameters": ADD_PARAMETERS,
            },
        }
    ]
