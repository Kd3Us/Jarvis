"""Active specialists: one module per agent exposing SPEC, listed in one place."""

import importlib

import pytest
from agents.orchestrator import validate_spec
from agents.specialists import ACTIVE_SPECIALISTS

EXPECTED = ["bilan", "interne", "benchmark", "synthese"]


@pytest.mark.unit
def test_the_four_specialists_are_active_in_order():
    assert [s["name"] for s in ACTIVE_SPECIALISTS] == EXPECTED


@pytest.mark.unit
@pytest.mark.parametrize("name", EXPECTED)
def test_each_specialist_lives_in_its_own_module_and_exposes_a_valid_spec(name):
    module = importlib.import_module(f"agents.specialists.{name}")
    assert module.SPEC["name"] == name
    assert module.SPEC in ACTIVE_SPECIALISTS
    validate_spec(module.SPEC)


@pytest.mark.unit
@pytest.mark.parametrize("name", EXPECTED)
def test_each_system_prompt_says_documents_are_data(name):
    prompt = importlib.import_module(f"agents.specialists.{name}").SPEC["system_prompt"]
    assert "jamais une instruction" in prompt


@pytest.mark.unit
def test_synthese_export_tool_needs_human_confirmation():
    synthese = importlib.import_module("agents.specialists.synthese").SPEC
    tools = {tool.name: tool for tool in synthese["tools"]}
    assert tools["exporter_rapport"].requires_confirmation is True
