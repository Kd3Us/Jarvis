"""Task 4, P4: optional SPEC key donnees_fictives, so the screen can mark fictitious data. No network."""

import importlib

import pytest
from agents.orchestrator import run_analysis, validate_spec
from agents.saved_analysis import load_analysis, save_analysis
from test_agents_orchestrator import (
    BAD_MARGIN,
    FINAL_ANSWER,
    RoutedFakeLLM,
    record,
    spec,
    text,
    tool_call,
)


@pytest.mark.unit
@pytest.mark.parametrize("value", [True, False])
def test_donnees_fictives_is_optional_and_boolean(value):
    validate_spec(spec("bilan"))
    validate_spec({**spec("bilan"), "donnees_fictives": value})


@pytest.mark.unit
@pytest.mark.parametrize("value", ["oui", 1, None])
def test_a_non_boolean_donnees_fictives_is_refused(value):
    with pytest.raises(ValueError, match="donnees_fictives"):
        validate_spec({**spec("bilan"), "donnees_fictives": value})


@pytest.mark.unit
@pytest.mark.parametrize("name", ["interne"])  # benchmark: real data, see test_agent_benchmark.py
def test_provisional_specialists_with_fake_data_say_so(name):
    assert importlib.import_module(f"agents.specialists.{name}").SPEC["donnees_fictives"] is True


def three_specs():
    return [{**spec("bilan"), "donnees_fictives": True},
            {**spec("interne"), "constats_minimum": 0},   # QUA-02: its silence is complete here
            {**spec("benchmark"), "donnees_fictives": True}]


def run_calling_bilan_and_interne(specs):
    llm = RoutedFakeLLM(specs, orchestrator=[
        tool_call("agent_bilan", call_id="o1", mission="m"),
        tool_call("agent_interne", call_id="o2", mission="m"),
        text(FINAL_ANSWER),
    ], bilan=[record(BAD_MARGIN)], interne=[text("i")], benchmark=[text("jamais appelé")])
    return run_analysis("Analyse", llm, specialists=specs)


@pytest.mark.integration
def test_result_lists_the_called_agents_that_use_fictitious_data():
    result = run_calling_bilan_and_interne(three_specs())
    assert result.fictitious_agents == ["bilan"]     # interne: real data; benchmark: not called


@pytest.mark.integration
def test_no_fictitious_agent_when_none_is_flagged():
    specs = [spec("bilan"), spec("interne"), spec("benchmark")]
    assert run_calling_bilan_and_interne(specs).fictitious_agents == []


@pytest.mark.integration
def test_fictitious_agents_survive_a_saved_analysis(tmp_path):
    specs = three_specs()
    result = run_calling_bilan_and_interne(specs)
    loaded = load_analysis(save_analysis(result, tmp_path / "a.json"), specialists=specs)
    assert loaded.fictitious_agents == ["bilan"]
