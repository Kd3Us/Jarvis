"""CA N given to the Benchmark by the code, read from the Bilan growth finding. Fake LLM, no network.

1. find_revenue_n: only the growth formula (A-B)/B*100 of a real Bilan finding gives the CA N.
2. revenue_notice: the block added to the task, with the CA N or « introuvable ».
3. AgentTool: only a ca_n_requis specialist gets the block; revenue_missing follows the last run.
"""

import pytest
from agents.agent import RunState
from agents.findings import FICTITIOUS_SOURCE_PREFIX, Finding
from agents.orchestrator import REVENUE_N_KEY, AgentTool, validate_spec
from agents.revenue import (
    REVENUE_FOUND_INSTRUCTION,
    REVENUE_MISSING_INSTRUCTION,
    find_revenue_n,
    revenue_notice,
)
from agents.specialists import benchmark
from test_agents_orchestrator import RoutedFakeLLM, spec, text

GROWTH_FORMULA = "(5000000-4200000)/4200000*100"


def bilan_finding(formule, agent="bilan", source="bilan.pdf, compte de résultat N : chiffre d'affaires"):
    return Finding("bon", "Croissance du CA de 19,05 %, hausse.", source,
                   chiffre="19.05 %", formule=formule, agent=agent)


def user_message(llm, agent):
    return llm.calls_of(agent)[0]["messages"][1]["content"]


# --- 1. find_revenue_n --------------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize("formule", [
    GROWTH_FORMULA,
    "(5000000 - 4200000) / 4200000 * 100",
    "((5000000-4200000)/4200000)*100",
    "(5000000.0-4200000)/4200000*100",
])
def test_the_ca_n_comes_from_the_growth_formula_of_the_bilan(formule):
    assert find_revenue_n([bilan_finding(formule)]) == "5000000"


@pytest.mark.unit
def test_a_decimal_ca_n_is_kept_as_written():
    assert find_revenue_n([bilan_finding("(5000000.5-4200000)/4200000*100")]) == "5000000.5"


@pytest.mark.unit
@pytest.mark.parametrize("formule", [
    "67200/5000000*100",                      # net margin: CA N as denominator, not a growth
    "(5000000-4200000)/4000000*100",          # not divided by the N-1 value
    "(5000000-4200000)/4200000",              # no * 100
    "(CA N - CA N-1) / CA N-1 * 100",         # no number
    "",
])
def test_no_ca_n_from_another_formula(formule):
    assert find_revenue_n([bilan_finding(formule)]) is None


@pytest.mark.unit
def test_only_real_bilan_findings_count():
    other_agent = bilan_finding(GROWTH_FORMULA, agent="interne")
    fictitious = bilan_finding(GROWTH_FORMULA, source=FICTITIOUS_SOURCE_PREFIX + "bilan fictif")
    assert find_revenue_n([other_agent, fictitious]) is None
    assert find_revenue_n([other_agent, fictitious, bilan_finding(GROWTH_FORMULA)]) == "5000000"


@pytest.mark.unit
def test_no_finding_no_ca_n():
    assert find_revenue_n([]) is None


# --- 2. revenue_notice ---------------------------------------------------------------------------------


@pytest.mark.unit
def test_the_notice_gives_the_ca_n_and_says_to_pass_it_as_is():
    notice = revenue_notice("5000000")
    assert "<ca_n_bilan>\n5000000\n</ca_n_bilan>" in notice
    assert REVENUE_FOUND_INSTRUCTION in notice
    assert "chiffre_affaires_euros" in notice


@pytest.mark.unit
def test_the_notice_says_clearly_when_there_is_no_ca_n():
    notice = revenue_notice(None)
    assert "<ca_n_bilan>\nintrouvable\n</ca_n_bilan>" in notice
    assert REVENUE_MISSING_INSTRUCTION in notice
    assert "n'enregistre aucune comparaison" in notice


# --- 3. AgentTool -------------------------------------------------------------------------------------


def revenue_spec():
    return {**spec("benchmark"), REVENUE_N_KEY: True}


def run_benchmark(findings, agent_spec=None):
    agent_spec = agent_spec or revenue_spec()
    llm = RoutedFakeLLM([agent_spec], orchestrator=[text("x")], benchmark=[text("Résumé.")])
    tool = AgentTool(agent_spec, llm, RunState(findings=list(findings)))
    tool.execute({"mission": "Compare au secteur"})
    return tool, user_message(llm, "benchmark")


@pytest.mark.unit
def test_the_real_benchmark_asks_for_the_ca_n():
    assert benchmark.SPEC[REVENUE_N_KEY] is True
    validate_spec(benchmark.SPEC)


@pytest.mark.unit
def test_the_key_must_be_a_boolean():
    with pytest.raises(ValueError, match=REVENUE_N_KEY):
        validate_spec({**spec("benchmark"), REVENUE_N_KEY: "oui"})


@pytest.mark.integration
def test_the_benchmark_task_carries_the_ca_n_found_by_the_code():
    tool, task = run_benchmark([bilan_finding(GROWTH_FORMULA)])
    assert "<ca_n_bilan>\n5000000\n</ca_n_bilan>" in task
    assert task.index("</constats_existants>") < task.index("<ca_n_bilan>")
    assert tool.revenue_missing is False


@pytest.mark.integration
def test_the_benchmark_task_says_when_no_ca_n_was_found():
    tool, task = run_benchmark([bilan_finding("67200/5000000*100")])
    assert "<ca_n_bilan>\nintrouvable\n</ca_n_bilan>" in task
    assert REVENUE_MISSING_INSTRUCTION in task
    assert tool.revenue_missing is True


@pytest.mark.integration
def test_a_specialist_without_the_key_gets_no_ca_n_block():
    tool, task = run_benchmark([bilan_finding(GROWTH_FORMULA)], agent_spec=spec("benchmark"))
    assert "ca_n_bilan" not in task
    assert tool.revenue_missing is False


@pytest.mark.integration
def test_revenue_missing_follows_the_last_run():
    agent_spec = revenue_spec()
    llm = RoutedFakeLLM([agent_spec], orchestrator=[text("x")], benchmark=[text("Résumé.")])
    state = RunState()
    tool = AgentTool(agent_spec, llm, state)
    tool.execute({"mission": "Trop tôt"})
    assert tool.revenue_missing is True
    state.findings.append(bilan_finding(GROWTH_FORMULA))
    tool.execute({"mission": "Après le bilan"})
    assert tool.revenue_missing is False
