"""MVP-03: synthesis without any usable finding. Fake LLM, no network.

When every specialist runs on fictitious data, an agent flagged
``necessite_constats`` (synthese) has nothing to read: the code must stop it
from recording findings, keep the export request possible, and add one
Limites line to the answer. With at least one non-fictitious finding,
nothing changes.
"""

import importlib

import pytest
from agents.agent import FINDINGS_TOOL_NAME, RunState, approve
from agents.findings import FICTITIOUS_SOURCE_PREFIX, Finding
from agents.orchestrator import (
    AgentTool,
    load_orchestrator_prompt,
    run_analysis,
    validate_spec,
)
from test_agents_orchestrator import (
    BAD_MARGIN,
    GOOD_REVENUE,
    RoutedFakeLLM,
    export_tool,
    rate_limit_error,
    record,
    spec,
    text,
    tool_call,
    tool_names,
    tool_results,
)

REQUIRES_FINDINGS_KEY = "necessite_constats"
NO_SYNTHESIS_LINE = "Synthèse non réalisée"

EMPTY_ACTION = {"type": "action", "texte": "Aucun constat n'a été fourni.", "source": "constats_existants (aucun)"}
REAL_ACTION = {"type": "action", "texte": "Garder la marge.", "source": "bilan, CA"}


def synthese_spec(exports):
    return {**spec("synthese", [export_tool(exports)]), "continuer_apres_constats": True,
            REQUIRES_FINDINGS_KEY: True}


def fictive_spec():
    return {**spec("interne"), "donnees_fictives": True}


def fictitious_finding():
    return Finding("mauvais", "Client Alpha à 45 % du CA.", FICTITIOUS_SOURCE_PREFIX + "annexe FICTIVE",
                   agent="interne")


def run_synthese(state, script, exports=None):
    synthese = synthese_spec(exports if exports is not None else [])
    llm = RoutedFakeLLM([synthese], orchestrator=[text("x")], synthese=script)
    result = AgentTool(synthese, llm, state).execute({"mission": "Synthèse"})
    return llm, result


# --- 1. optional SPEC key ------------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize("value", [True, False])
def test_necessite_constats_is_optional_and_boolean(value):
    validate_spec(spec("synthese"))
    validate_spec({**spec("synthese"), REQUIRES_FINDINGS_KEY: value})


@pytest.mark.unit
@pytest.mark.parametrize("value", ["oui", 1, None])
def test_a_non_boolean_necessite_constats_is_refused(value):
    with pytest.raises(ValueError, match=REQUIRES_FINDINGS_KEY):
        validate_spec({**spec("synthese"), REQUIRES_FINDINGS_KEY: value})


@pytest.mark.unit
def test_the_real_synthese_needs_existing_findings():
    synthese = importlib.import_module("agents.specialists.synthese").SPEC
    validate_spec(synthese)
    assert synthese[REQUIRES_FINDINGS_KEY] is True


# --- 2. no usable finding: synthese cannot record anything ---------------------------------------------


@pytest.mark.integration
@pytest.mark.parametrize("existing", [[], [fictitious_finding()]], ids=["no_finding", "only_fictitious"])
def test_the_findings_tool_is_not_offered_without_a_non_fictitious_finding(existing):
    llm, _ = run_synthese(RunState(findings=list(existing)),
                          [tool_call("exporter_rapport", call_id="e1", format="markdown"), text("s")])
    for call in llm.calls_of("synthese"):
        assert FINDINGS_TOOL_NAME not in tool_names(call)
        assert "exporter_rapport" in tool_names(call)


@pytest.mark.integration
def test_a_forced_findings_call_records_nothing():
    state = RunState(findings=[fictitious_finding()])
    llm, result = run_synthese(state, [record(EMPTY_ACTION),
                                       tool_call("exporter_rapport", call_id="e1", format="markdown"),
                                       text("s")])

    assert [f.agent for f in state.findings] == ["interne"]           # nothing from synthese
    assert result["nombre_nouveaux_constats"] == 0
    error = tool_results(llm.calls_of("synthese")[1])[0]["erreur"]
    assert "outil inconnu" in error


@pytest.mark.integration
def test_the_task_tells_synthese_to_only_ask_for_the_export():
    llm, _ = run_synthese(RunState(), [text("s")])
    task = llm.calls_of("synthese")[0]["messages"][1]["content"]
    assert "n'enregistre aucun constat" in task
    assert "export" in task


@pytest.mark.integration
def test_the_export_stays_possible_and_waits_for_human_approval():
    exports: list[str] = []
    state = RunState(findings=[fictitious_finding()])
    _, result = run_synthese(state, [tool_call("exporter_rapport", call_id="e1", format="markdown"), text("s")],
                             exports)

    assert [(p.agent, p.tool.name, p.status) for p in state.pending] == [("synthese", "exporter_rapport",
                                                                           "en attente")]
    assert result["actions_en_attente"][0]["outil"] == "exporter_rapport"
    assert exports == []
    approve(state, 0)
    assert exports == ["markdown"]


# --- 3. with a non-fictitious finding: unchanged -------------------------------------------------------


@pytest.mark.integration
def test_with_a_real_finding_synthese_still_records_its_actions():
    state = RunState(findings=[Finding(**GOOD_REVENUE, agent="bilan"), fictitious_finding()])
    llm, _ = run_synthese(state, [record(REAL_ACTION), text("s")])

    assert FINDINGS_TOOL_NAME in tool_names(llm.calls_of("synthese")[0])
    assert [(f.agent, f.texte) for f in state.findings if f.agent == "synthese"] == [("synthese",
                                                                                      "Garder la marge.")]
    assert "n'enregistre aucun constat" not in llm.calls_of("synthese")[0]["messages"][1]["content"]


@pytest.mark.integration
def test_an_agent_without_the_key_keeps_the_findings_tool_even_with_nothing_to_read():
    plain = {**spec("synthese"), "continuer_apres_constats": True}
    llm = RoutedFakeLLM([plain], orchestrator=[text("x")], synthese=[text("s")])
    AgentTool(plain, llm, RunState()).execute({"mission": "Synthèse"})
    assert FINDINGS_TOOL_NAME in tool_names(llm.calls_of("synthese")[0])


# --- 4. run_analysis: Limites line added by the code ---------------------------------------------------


def all_fictitious_run(exports=None):
    specs = [fictive_spec(), synthese_spec(exports if exports is not None else [])]
    llm = RoutedFakeLLM(specs, orchestrator=[
        tool_call("agent_interne", call_id="o1", mission="Analyse interne"),
        tool_call("agent_synthese", call_id="o2", mission="Synthèse"),
        text("## Ce qui va bien\nAucun constat sourcé."),
    ], interne=[record(BAD_MARGIN)],
        synthese=[record(EMPTY_ACTION), tool_call("exporter_rapport", call_id="e1", format="markdown"), text("s")])
    return llm, run_analysis("Analyse", llm, specialists=specs)


@pytest.mark.integration
def test_all_fictitious_no_action_finding_and_a_limites_line():
    _, result = all_fictitious_run()

    assert [f.agent for f in result.findings] == ["interne"]
    assert not [f for f in result.findings if f.type == "action"]
    assert NO_SYNTHESIS_LINE in result.answer
    assert "aucune donnée sur l'entreprise analysée" in result.answer
    assert [p.tool.name for p in result.pending] == ["exporter_rapport"]


@pytest.mark.integration
def test_all_fictitious_costs_no_extra_model_call():
    llm, result = all_fictitious_run()
    # orchestrator 3 + interne 1 + synthese 3 (refused findings call, export, summary): no call added by the fix
    assert result.llm_calls == len(llm.calls) == 7
    assert len(llm.calls_of("synthese")) == 3


@pytest.mark.integration
def test_no_limites_line_when_a_real_finding_exists():
    specs = [spec("bilan"), synthese_spec([])]
    llm = RoutedFakeLLM(specs, orchestrator=[
        tool_call("agent_bilan", call_id="o1", mission="Bilan"),
        tool_call("agent_synthese", call_id="o2", mission="Synthèse"),
        text("## Ce qui va bien"),
    ], bilan=[record(GOOD_REVENUE)], synthese=[record(REAL_ACTION), text("s")])
    result = run_analysis("Analyse", llm, specialists=specs)

    assert NO_SYNTHESIS_LINE not in result.answer
    assert [f.agent for f in result.findings] == ["bilan", "synthese"]


@pytest.mark.integration
def test_no_limites_line_when_a_real_finding_arrives_after_an_early_synthese():
    specs = [spec("bilan"), synthese_spec([])]
    llm = RoutedFakeLLM(specs, orchestrator=[
        tool_call("agent_synthese", call_id="o1", mission="Synthèse trop tôt"),
        tool_call("agent_bilan", call_id="o2", mission="Bilan"),
        text("## Ce qui va bien"),
    ], bilan=[record(GOOD_REVENUE)],
        synthese=[tool_call("exporter_rapport", call_id="e1", format="markdown"), text("s")])
    result = run_analysis("Analyse", llm, specialists=specs)

    assert FINDINGS_TOOL_NAME not in tool_names(llm.calls_of("synthese")[0])    # it had nothing to read
    assert [f.agent for f in result.findings] == ["bilan"]
    assert NO_SYNTHESIS_LINE not in result.answer


@pytest.mark.integration
def test_no_limites_line_when_synthese_was_not_called():
    specs = [fictive_spec(), synthese_spec([])]
    llm = RoutedFakeLLM(specs, orchestrator=[tool_call("agent_interne", mission="m"), text("## Ce qui va bien")],
                        interne=[record(BAD_MARGIN)])
    result = run_analysis("Analyse", llm, specialists=specs)
    assert NO_SYNTHESIS_LINE not in result.answer


@pytest.mark.integration
def test_no_limites_line_is_added_to_an_error_message():
    specs = [fictive_spec(), synthese_spec([])]
    llm = RoutedFakeLLM(specs, orchestrator=[tool_call("agent_synthese", mission="m"), rate_limit_error()],
                        synthese=[text("s")])
    result = run_analysis("Analyse", llm, specialists=specs)
    assert result.error_code == "RATE_LIMIT"
    assert NO_SYNTHESIS_LINE not in result.answer


# --- 5. orchestrator prompt: no question, no bold, no backtick -----------------------------------------


@pytest.mark.unit
def test_orchestrator_prompt_forbids_questions_bold_and_backticks():
    prompt = load_orchestrator_prompt().lower()
    assert "aucune question" in prompt
    assert "gras" in prompt
    assert "backtick" in prompt


@pytest.mark.unit
def test_orchestrator_prompt_contains_no_backtick_and_stays_short():
    prompt = load_orchestrator_prompt()
    assert "`" not in prompt
    assert len(prompt) <= 1300
