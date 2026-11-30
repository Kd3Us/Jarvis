"""Lot 2, step 1: the teammate's Calculator exposed as the agent tool « calculer ». No network."""

import json

import pytest
from agents.agent import Agent, RunState
from agents.calculator_tool import CALCULATOR_TOOL, MAX_FORMULA_CHARS
from agents.orchestrator import validate_spec
from agents.tools import ToolRegistry
from fakes import FakeLLMProvider
from providers.base import LLMResponse, ToolCall
from test_agents_orchestrator import spec
from tools.calculator import Calculator


def calculate(formule):
    return CALCULATOR_TOOL.execute({"formule": formule})


@pytest.mark.unit
def test_calculer_returns_the_formula_the_result_and_a_source():
    result = calculate("(1850000 - 1620000) / 1620000 * 100")
    assert result["formule"] == "(1850000 - 1620000) / 1620000 * 100"
    assert result["resultat"] == pytest.approx(14.197531, abs=1e-6)
    assert result["source"] == "calcul : (1850000 - 1620000) / 1620000 * 100"


@pytest.mark.unit
def test_results_are_rounded_and_integers_stay_integers():
    assert calculate("192750 / 1850000")["resultat"] == 0.104189
    assert calculate("260000 + 30000")["resultat"] == 290000


@pytest.mark.unit
def test_calculer_uses_the_teammate_calculator(monkeypatch):
    seen = []
    monkeypatch.setattr(Calculator, "calculate", lambda self, formula: seen.append(formula) or 42)
    assert calculate("6 * 7")["resultat"] == 42
    assert seen == ["6 * 7"]


@pytest.mark.unit
def test_a_too_long_formula_is_refused_with_the_limit():
    with pytest.raises(ValueError, match=str(MAX_FORMULA_CHARS)):
        calculate("1+" * MAX_FORMULA_CHARS + "1")


@pytest.mark.unit
def test_the_tool_schema_is_one_required_formula_and_needs_no_confirmation():
    schema = CALCULATOR_TOOL.schema()
    assert schema["name"] == "calculer"
    assert schema["parameters"]["required"] == ["formule"]
    assert CALCULATOR_TOOL.requires_confirmation is False
    validate_spec(spec("bilan", [CALCULATOR_TOOL]))


@pytest.mark.integration
def test_an_invalid_formula_goes_back_to_the_model_with_the_calculator_message():
    registry = ToolRegistry()
    registry.register(CALCULATOR_TOOL)
    llm = FakeLLMProvider(replies=[
        LLMResponse(tool_calls=[ToolCall("c1", "calculer", {"formule": "__import__('os')"})]),
        LLMResponse(text="fin"),
    ])
    state = RunState()
    Agent("bilan", "p", registry, llm).run("x", state)

    content = json.loads(next(m for m in llm.calls[1]["messages"] if m["role"] == "tool")["content"])
    assert "Opération non autorisée" in content["erreur"]
    assert state.trace[0].event == "erreur"
