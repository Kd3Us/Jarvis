"""QUA-02: success criteria of each agent and a single retry. Fake LLM, no network.

Written before the implementation (D13). The criterion of « complet » is checked by the
code, never by the model:
- a specialist is complete when its run ended normally AND it recorded its minimum of
  findings (``constats_minimum``, 1 by default, 0 when silence is expected) AND it asked
  for its required actions (``actions_requises``, synthese: ``exporter_rapport``);
- the orchestrator is complete when its answer ended normally and has the three sections.

One retry per agent and per analysis, at most ``MAX_SPECIALIST_RETRIES`` specialist retries
and one rewrite of the orchestrator. Never on a provider error (the provider already
retried), nor on a token budget overflow. A failed retry never degrades the result. The
retry notice, the « Limites » and the logs are built from closed codes only.
"""

from __future__ import annotations

import json
import logging
import re

import pytest
from agents import limits as L
from agents.agent import FINDINGS_TOOL_NAME, RunState
from agents.findings import FICTITIOUS_MARKER, Finding
from agents.loop import INCOMPLETE_MESSAGE, STATUS_APPROVED, PendingAction
from agents.orchestrator import (
    ORCHESTRATOR_NAME,
    STATUS_DONE,
    STATUS_INCOMPLETE,
    AgentTool,
    load_orchestrator_prompt,
    run_analysis,
    validate_spec,
)
from agents.specialists import benchmark, bilan, interne, synthese
from agents.tools import Tool
from providers.base import LLMResponse, ToolCall, Usage
from services.error_translator import (
    AuthError,
    CreditExhaustedError,
    EchoError,
    ProviderTimeoutError,
    RateLimitError,
    RequestTooLargeError,
)
from test_agents_orchestrator import (
    BAD_MARGIN,
    GOOD_REVENUE,
    RoutedFakeLLM,
    export_tool,
    margin_tool,
    record,
    spec,
    text,
    tool_call,
    tool_names,
)

try:
    from agents import completion as C
except ImportError:  # QUA-02 not implemented yet: every test fails on its own, none is skipped
    C = None

MIN_FINDINGS_KEY = "constats_minimum"
REQUIRED_ACTIONS_KEY = "actions_requises"

# Closed codes (contract of agents/completion.py)
FINDINGS_MISSING, ACTION_MISSING, SECTIONS_MISSING = "FINDINGS_MISSING", "ACTION_MISSING", "SECTIONS_MISSING"
MAX_TURNS, LENGTH, NO_RECORD, BUDGET = "MAX_TURNS", "LENGTH", "NO_RECORD", "BUDGET"
RETRY_DONE, RETRY_CAP_REACHED, RETRY_ALREADY_USED, NOT_RETRYABLE = (
    "RELANCE", "RETRY_CAP_REACHED", "RETRY_ALREADY_USED", "NOT_RETRYABLE")

WITNESS = "Phrase temoin QUA02 Brovelac doit 73 412 euros"

THREE_SECTIONS = ("## Ce qui va bien\nCA en hausse (bilan).\n\n"
                  "## Ce qui va mal\nAucun constat sourcé.\n\n"
                  "## Quoi faire\nAucun constat sourcé.")
ACTION = {"type": "action", "texte": "Garder la marge.", "source": "bilan, CA"}
GROWTH_FORMULA = "(5000000-4200000)/4200000*100"

_RELANCE = re.compile(r"<relance>.*?</relance>", re.DOTALL)


# --- helpers ------------------------------------------------------------------------------------------


def several(*calls: tuple[str, dict]) -> LLMResponse:
    """One model answer with several tool calls: (name, arguments)."""
    return LLMResponse(tool_calls=[ToolCall(id=f"m{i}", name=name, arguments=args)
                                   for i, (name, args) in enumerate(calls)],
                       usage=Usage(prompt_tokens=100, completion_tokens=10))


def bilan_finding() -> Finding:
    return Finding("bon", "Croissance du CA, hausse.", "bilan.pdf, compte de résultat N : chiffre d'affaires",
                   chiffre="19.05 %", formule=GROWTH_FORMULA, agent="bilan")


def user_message(call: dict) -> str:
    return call["messages"][1]["content"]


def relance_blocks(llm: RoutedFakeLLM, agent: str | None = None) -> list[str]:
    """Blocks of the first call of each run (system + user only): a retry of several turns sends
    the same user message at each of its calls and must count once."""
    calls = llm.calls if agent is None else llm.calls_of(agent)
    return [block for call in calls if len(call["messages"]) == 2
            for block in _RELANCE.findall(user_message(call))]


def rewrite_calls(llm: RoutedFakeLLM) -> list[dict]:
    """Orchestrator calls without any tool: the rewrite."""
    return [c for c in llm.calls_of(ORCHESTRATOR_NAME) if not c["tools"]]


def limits_part(answer: str) -> str:
    return answer.split(L.LIMITS_TITLE, 1)[1] if L.LIMITS_TITLE in answer else ""


def action_spec(exports: list, **extra) -> dict:
    """A synthese-like test specialist: keeps running after its findings, must ask for the export."""
    return {**spec("synthese", [export_tool(exports)]), "continuer_apres_constats": True,
            REQUIRED_ACTIONS_KEY: ["exporter_rapport"], **extra}


def run_tool(agent_spec: dict, script: list, state: RunState | None = None, **kwargs):
    state = state if state is not None else RunState()
    llm = RoutedFakeLLM([agent_spec], orchestrator=[text("x")], **{agent_spec["name"]: script})
    result = AgentTool(agent_spec, llm, state, **kwargs).execute({"mission": "Analyse"})
    return llm, state, result


def runs_of(state: RunState, agent: str) -> list:
    return [run for run in state.agent_runs if run.agent == agent]


# --- 1. contract: constants, SPEC keys, helpers --------------------------------------------------------


@pytest.mark.unit
def test_the_retry_ceilings_are_the_validated_values():
    assert (C.RETRY_MAX_TURNS, C.MAX_SPECIALIST_RETRIES, C.MAX_ANALYSIS_CALLS) == (4, 2, 48)


@pytest.mark.unit
@pytest.mark.parametrize("value", [0, 1, 3])
def test_constats_minimum_is_an_optional_non_negative_integer(value):
    validate_spec({**spec("bilan"), MIN_FINDINGS_KEY: value})


@pytest.mark.unit
@pytest.mark.parametrize("value", [-1, "1", True, 1.5, None])
def test_an_invalid_constats_minimum_is_refused(value):
    with pytest.raises(ValueError, match=MIN_FINDINGS_KEY):
        validate_spec({**spec("bilan"), MIN_FINDINGS_KEY: value})


@pytest.mark.unit
def test_actions_requises_names_tools_of_the_spec_waiting_for_approval():
    validate_spec(action_spec([]))


@pytest.mark.unit
@pytest.mark.parametrize("value", ["exporter_rapport", ["outil_absent"], ["lire_marge"], []])
def test_an_invalid_actions_requises_is_refused(value):
    # not a list, a tool absent from the spec, a tool that needs no approval, an empty list
    bad = {**spec("synthese", [export_tool([]), margin_tool()]), REQUIRED_ACTIONS_KEY: value}
    with pytest.raises(ValueError, match=REQUIRED_ACTIONS_KEY):
        validate_spec(bad)


@pytest.mark.unit
def test_each_real_specialist_declares_its_criterion():
    assert synthese.SPEC[REQUIRED_ACTIONS_KEY] == ["exporter_rapport"]
    for agent_spec in (bilan.SPEC, interne.SPEC, benchmark.SPEC):
        assert agent_spec.get(MIN_FINDINGS_KEY, 1) == 1
        validate_spec(agent_spec)


@pytest.mark.unit
@pytest.mark.parametrize("answer, expected", [
    (THREE_SECTIONS, True),
    (THREE_SECTIONS.replace("## Quoi faire", "Quoi faire"), False),
    ("## Ce qui va bien\nx\n## Ce qui va mal\ny", False),
    ("fin", False),
    ("", False),
])
def test_the_three_sections_are_checked_by_the_code(answer, expected):
    assert C.has_required_sections(answer) is expected


@pytest.mark.unit
def test_the_retry_notice_is_a_fixed_block_built_from_codes():
    notice = C.retry_notice(NO_RECORD, (FINDINGS_MISSING,), ("ARGUMENTS_INVALID",))
    assert notice.startswith("<relance>") and notice.endswith("</relance>")
    assert notice == C.retry_notice(NO_RECORD, (FINDINGS_MISSING,), ("ARGUMENTS_INVALID",))
    assert notice != C.retry_notice(MAX_TURNS, (FINDINGS_MISSING,), ())


@pytest.mark.unit
def test_the_retry_notice_never_echoes_an_unknown_code():
    notice = C.retry_notice(WITNESS, (WITNESS,), (WITNESS,))
    assert WITNESS not in notice


# --- 2. each real specialist: one retry with what is missing ------------------------------------------


REAL_SPECS = {"bilan": bilan.SPEC, "interne": interne.SPEC, "benchmark": benchmark.SPEC, "synthese": synthese.SPEC}
RETRY_SCRIPTS = {
    "bilan": [text("rien"), record(BAD_MARGIN), text("b")],
    "interne": [text("rien"), record(GOOD_REVENUE), text("i")],
    "benchmark": [text("rien"), record({"type": "mauvais", "texte": "Marge sous le secteur.",
                                        "source": "INPI-BCE, ratios du secteur",
                                        "indicateur_secteur": "marge_brute_pct"}), text("c")],
    "synthese": [text("rien"), record(ACTION), tool_call("exporter_rapport", call_id="e1", format="markdown"),
                 text("ok")],
}
FIRST_CALLS = {"bilan": 1, "interne": 1, "benchmark": 1, "synthese": 1}
RETRY_CALLS = {"bilan": 1, "interne": 1, "benchmark": 1, "synthese": 3}
MISSING = {"bilan": (FINDINGS_MISSING,), "interne": (FINDINGS_MISSING,), "benchmark": (FINDINGS_MISSING,),
           "synthese": (FINDINGS_MISSING, ACTION_MISSING)}


def real_state() -> RunState:
    """A real Bilan finding: Benchmark gets its CA N, Synthese has something to read."""
    state = RunState()
    state.findings.append(bilan_finding())
    return state


@pytest.mark.integration
@pytest.mark.parametrize("name", list(REAL_SPECS))
def test_a_real_specialist_answering_without_recording_is_retried_once_and_completes(name):
    llm, state, result = run_tool(REAL_SPECS[name], RETRY_SCRIPTS[name], real_state())

    assert len(llm.calls_of(name)) == FIRST_CALLS[name] + RETRY_CALLS[name]
    assert relance_blocks(llm, name) == [C.retry_notice(NO_RECORD, MISSING[name], ())]
    assert result["statut"] == STATUS_DONE
    assert result["relance"] is True
    assert state.retries[name] == 1
    runs = runs_of(state, name)
    assert [(r.attempt, r.complete) for r in runs] == [(1, False), (2, True)]
    assert runs[0].reason == NO_RECORD and runs[0].missing == MISSING[name] and runs[0].retry == RETRY_DONE
    assert runs[1].missing == ()


@pytest.mark.integration
@pytest.mark.parametrize("name", list(REAL_SPECS))
def test_a_real_specialist_failing_its_retry_too_is_reported_incomplete_after_one_retry(name):
    llm, state, result = run_tool(REAL_SPECS[name], [text("rien")], real_state())

    assert len(llm.calls_of(name)) == 2
    assert len(relance_blocks(llm, name)) == 1
    assert result["statut"] == STATUS_INCOMPLETE
    assert state.incomplete is True
    assert [r.attempt for r in runs_of(state, name)] == [1, 2]


@pytest.mark.integration
@pytest.mark.parametrize("name", list(REAL_SPECS))
def test_a_real_specialist_provider_error_is_never_retried_by_the_agent(name):
    with pytest.raises(RateLimitError):
        run_tool(REAL_SPECS[name], [RateLimitError()], real_state())


@pytest.mark.integration
def test_benchmark_without_ca_n_is_complete_without_finding_and_not_retried():
    llm, state, result = run_tool(benchmark.SPEC, [text("Pas de CA N, aucune comparaison.")])
    assert len(llm.calls_of("benchmark")) == 1
    assert result["statut"] == STATUS_DONE
    assert "relance" not in result
    assert runs_of(state, "benchmark")[0].complete is True


@pytest.mark.integration
def test_benchmark_with_an_unavailable_sector_source_is_complete_without_finding():
    unavailable = Tool(name="lire_reference_secteur", description="Ratios du secteur (test)",
                       parameters={"type": "object", "properties": {"code_naf": {"type": "string"}}},
                       func=lambda code_naf="": {"disponible": False, "motif": "source indisponible"})
    agent_spec = {**spec("benchmark", [unavailable]), "ca_n_requis": True}
    llm, _state, result = run_tool(agent_spec, [tool_call("lire_reference_secteur", code_naf="28.22Z"),
                                               text("Source indisponible.")], real_state())
    assert len(llm.calls_of("benchmark")) == 2
    assert relance_blocks(llm) == []
    assert result["statut"] == STATUS_DONE


@pytest.mark.integration
def test_synthese_without_real_finding_only_needs_the_export():
    llm, _state, result = run_tool(synthese.SPEC, [tool_call("exporter_rapport", format="markdown"), text("ok")])
    assert relance_blocks(llm) == []
    assert result["statut"] == STATUS_DONE


@pytest.mark.integration
def test_synthese_without_real_finding_is_retried_for_the_export_only():
    llm, state, result = run_tool(synthese.SPEC, [text("rien"),
                                                  tool_call("exporter_rapport", format="markdown"), text("ok")])
    assert relance_blocks(llm) == [C.retry_notice(NO_RECORD, (ACTION_MISSING,), ())]
    assert tool_names(llm.calls_of("synthese")[1]) == ["exporter_rapport"]
    assert len(state.pending) == 1
    assert result["statut"] == STATUS_DONE


@pytest.mark.integration
def test_constats_minimum_zero_means_silence_is_complete():
    llm, _state, result = run_tool({**spec("bilan"), MIN_FINDINGS_KEY: 0}, [text("rien")])
    assert len(llm.calls_of("bilan")) == 1
    assert result["statut"] == STATUS_DONE


# --- 3. which causes are retried -----------------------------------------------------------------------


@pytest.mark.integration
def test_max_turns_without_finding_gets_one_retry_of_retry_max_turns():
    llm, _state, result = run_tool(spec("bilan", [margin_tool()]), [tool_call("lire_marge", exercice="N")])
    assert len(llm.calls_of("bilan")) == 8 + C.RETRY_MAX_TURNS
    assert relance_blocks(llm) == [C.retry_notice(MAX_TURNS, (FINDINGS_MISSING,), ())]
    assert result["statut"] == STATUS_INCOMPLETE


@pytest.mark.integration
def test_a_cut_answer_without_finding_is_retried():
    llm, state, result = run_tool(spec("bilan"), [text("Le bilan montre", finish_reason="length"),
                                                  record(BAD_MARGIN), text("b")])
    assert relance_blocks(llm) == [C.retry_notice(LENGTH, (FINDINGS_MISSING,), ())]
    assert result["statut"] == STATUS_DONE
    assert [f.texte for f in state.findings] == [BAD_MARGIN["texte"]]


@pytest.mark.integration
def test_refused_findings_are_named_by_their_code_in_the_retry_notice():
    invalid = {"type": "mauvais", "texte": WITNESS}   # no source: ARGUMENTS_INVALID
    llm, _state, result = run_tool(spec("bilan"), [record(invalid), text("rien"), record(BAD_MARGIN), text("b")])
    assert relance_blocks(llm) == [C.retry_notice(NO_RECORD, (FINDINGS_MISSING,), ("ARGUMENTS_INVALID",))]
    assert result["statut"] == STATUS_DONE


@pytest.mark.integration
def test_a_token_budget_overflow_is_never_retried():
    llm, state, result = run_tool({**spec("bilan"), "budget_tokens": 1}, [text("rien")])
    assert llm.calls_of("bilan") == []
    assert result["statut"] == STATUS_INCOMPLETE
    run = runs_of(state, "bilan")[0]
    assert (run.reason, run.retry) == (BUDGET, NOT_RETRYABLE)


@pytest.mark.integration
@pytest.mark.parametrize("error, calls", [
    (RateLimitError(), 1),
    (ProviderTimeoutError(), 1),
    (AuthError(), 1),
    (CreditExhaustedError(), 1),
    (EchoError(), 1),
    (RuntimeError("panne"), 1),
    (RequestTooLargeError(), 2),   # the loop's own single retry (MVP-20), no agent retry on top
])
def test_a_provider_error_is_never_retried_by_the_agent(error, calls):
    agent_spec = spec("bilan")
    llm = RoutedFakeLLM([agent_spec], orchestrator=[text("x")], bilan=[error])
    state = RunState()
    with pytest.raises(EchoError):
        AgentTool(agent_spec, llm, state).execute({"mission": "m"})
    assert len(llm.calls_of("bilan")) == calls
    assert relance_blocks(llm) == []
    assert state.retries.get("bilan", 0) == 0


@pytest.mark.integration
def test_a_complete_first_run_is_not_retried():
    llm, state, result = run_tool(spec("bilan"), [record(BAD_MARGIN), text("b")])
    assert len(llm.calls_of("bilan")) == 1
    assert "relance" not in result
    assert runs_of(state, "bilan")[0].retry == ""


# --- 4. no loop: one retry per agent, global ceilings ------------------------------------------------


@pytest.mark.integration
def test_an_agent_called_again_by_the_orchestrator_gets_no_second_retry():
    specs = [spec("bilan")]
    llm = RoutedFakeLLM(specs, orchestrator=[tool_call("agent_bilan", call_id="o1", mission="m1"),
                                             tool_call("agent_bilan", call_id="o2", mission="m2"),
                                             text(THREE_SECTIONS)],
                        bilan=[text("rien")])
    result = run_analysis("Analyse", llm, specialists=specs)
    assert len(llm.calls_of("bilan")) == 3   # first call + its retry, second call alone
    assert len(relance_blocks(llm, "bilan")) == 1
    assert runs_of(result.state, "bilan")[-1].retry == RETRY_ALREADY_USED


@pytest.mark.integration
def test_at_most_max_specialist_retries_per_analysis():
    specs = [spec("bilan"), spec("interne"), spec("benchmark")]
    llm = RoutedFakeLLM(specs, orchestrator=[
        several(("agent_bilan", {"mission": "m"}), ("agent_interne", {"mission": "m"}),
                ("agent_benchmark", {"mission": "m"})),
        text(THREE_SECTIONS),
    ], bilan=[text("rien")], interne=[text("rien")], benchmark=[text("rien")])
    result = run_analysis("Analyse", llm, specialists=specs)
    assert len(relance_blocks(llm)) == C.MAX_SPECIALIST_RETRIES
    assert runs_of(result.state, "benchmark")[-1].retry == RETRY_CAP_REACHED


@pytest.mark.integration
@pytest.mark.parametrize("calls_before, retried", [(43, True), (45, False)])
def test_no_retry_when_it_could_pass_max_analysis_calls(calls_before, retried):
    state = RunState()
    state.llm_calls = calls_before   # first run adds 1: 44 + 4 <= 48, 46 + 4 > 48
    llm, state, _result = run_tool(spec("bilan"), [text("rien")], state)
    assert (len(relance_blocks(llm)) == 1) is retried
    if not retried:
        assert runs_of(state, "bilan")[0].retry == RETRY_CAP_REACHED


@pytest.mark.integration
def test_a_retry_is_never_retried():
    llm, state, _result = run_tool(spec("bilan", [margin_tool()]), [tool_call("lire_marge", exercice="N")])
    assert len(relance_blocks(llm)) == 1
    assert state.retries["bilan"] == 1


# --- 5. findings of the first run: never lost, never duplicated ------------------------------------------


@pytest.mark.integration
def test_findings_of_the_first_run_are_kept_and_the_retry_cannot_record_again():
    exports: list = []
    llm, state, result = run_tool(action_spec(exports), [
        record(ACTION), text("fini sans export"),                       # first run: findings, no export
        tool_call("exporter_rapport", call_id="e1", format="markdown"), text("ok"),   # retry
    ])
    retry_call = llm.calls_of("synthese")[2]
    assert FINDINGS_TOOL_NAME not in tool_names(retry_call)
    assert "exporter_rapport" in tool_names(retry_call)
    assert [f.texte for f in state.findings] == [ACTION["texte"]]
    assert len(state.pending) == 1
    assert result["statut"] == STATUS_DONE
    assert result["nombre_nouveaux_constats"] == 1


@pytest.mark.integration
def test_the_retry_sees_the_findings_of_the_first_run_as_data():
    llm, _state, _result = run_tool(action_spec([]), [record(ACTION), text("fini sans export"), text("toujours")])
    retry_message = user_message(llm.calls_of("synthese")[2])
    assert ACTION["texte"] in retry_message.split("<constats_existants>", 1)[1]


@pytest.mark.integration
def test_an_identical_finding_recorded_again_by_the_retry_is_not_duplicated():
    other = {"type": "bon", "texte": "Trésorerie stable.", "source": "bilan, trésorerie"}
    _llm, state, result = run_tool({**spec("bilan"), MIN_FINDINGS_KEY: 2},
                                  [record(BAD_MARGIN), record(BAD_MARGIN, other, call_id="f2"), text("b")])
    assert [f.texte for f in state.findings] == [BAD_MARGIN["texte"], other["texte"]]
    assert result["nombre_nouveaux_constats"] == 2


# --- 6. pending actions: a retry never creates a second one ---------------------------------------------


@pytest.mark.integration
def test_a_retry_never_offers_an_action_already_pending():
    exports: list = []
    llm, state, result = run_tool(action_spec(exports), [
        tool_call("exporter_rapport", call_id="e1", format="markdown"), text("rien"),   # export, no finding
        tool_call("exporter_rapport", call_id="e2", format="markdown"),                 # retry insists
        record(ACTION), text("ok"),
    ])
    retry_call = llm.calls_of("synthese")[2]
    assert "exporter_rapport" not in tool_names(retry_call)
    assert FINDINGS_TOOL_NAME in tool_names(retry_call)
    assert len(state.pending) == 1
    assert exports == []
    assert result["statut"] == STATUS_DONE


@pytest.mark.integration
def test_an_approved_action_still_counts_and_is_not_offered_again():
    exports: list = []
    agent_spec = action_spec(exports)
    state = RunState()
    state.pending.append(PendingAction("synthese", agent_spec["tools"][0], {"format": "markdown"},
                                       status=STATUS_APPROVED))
    llm, state, result = run_tool(agent_spec, [text("rien"), record(ACTION), text("ok")], state)
    assert relance_blocks(llm) == [C.retry_notice(NO_RECORD, (FINDINGS_MISSING,), ())]
    assert "exporter_rapport" not in tool_names(llm.calls_of("synthese")[1])
    assert len(state.pending) == 1
    assert result["statut"] == STATUS_DONE


# --- 7. a failed retry never degrades the result ---------------------------------------------------------


FAILURES = [RateLimitError(), ProviderTimeoutError(), RuntimeError(WITNESS), text("")]


@pytest.mark.integration
@pytest.mark.parametrize("failure", FAILURES, ids=["quota", "delai", "exception", "vide"])
def test_a_failed_specialist_retry_keeps_the_first_run(failure):
    _llm, state, result = run_tool(action_spec([]), [record(ACTION), text("fini sans export"), failure])
    assert result["statut"] == STATUS_INCOMPLETE
    assert result["relance"] is True
    assert [f.texte for f in state.findings] == [ACTION["texte"]]
    assert result["nombre_nouveaux_constats"] == 1
    assert state.pending == []
    assert WITNESS not in json.dumps(result, ensure_ascii=False)


@pytest.mark.integration
@pytest.mark.parametrize("failure", FAILURES, ids=["quota", "delai", "exception", "vide"])
def test_a_failed_specialist_retry_never_puts_the_analysis_in_error(failure):
    specs = [action_spec([])]
    llm = RoutedFakeLLM(specs, orchestrator=[tool_call("agent_synthese", mission="m"), text(THREE_SECTIONS)],
                        synthese=[record(ACTION), text("fini sans export"), failure])
    result = run_analysis("Analyse", llm, specialists=specs)

    assert result.error_code == ""
    assert result.answer.startswith(THREE_SECTIONS)
    assert [f.texte for f in result.findings] == [ACTION["texte"]]
    assert result.incomplete is True
    reason = runs_of(result.state, "synthese")[-1].reason
    assert L.partial_agent_line("synthese", (ACTION_MISSING,), reason, retried=True) in limits_part(result.answer)
    events = {(s.agent, s.tool): s.event for s in result.trace}
    assert events[(ORCHESTRATOR_NAME, "agent_synthese")] == "ok"


# --- 8. orchestrator: one rewrite without tools ---------------------------------------------------------


@pytest.mark.integration
def test_a_complete_orchestrator_answer_is_not_rewritten():
    specs = [spec("bilan")]
    llm = RoutedFakeLLM(specs, orchestrator=[tool_call("agent_bilan", mission="m"), text(THREE_SECTIONS)],
                        bilan=[record(BAD_MARGIN), text("b")])
    result = run_analysis("Analyse", llm, specialists=specs)
    assert rewrite_calls(llm) == []
    assert result.answer.startswith(THREE_SECTIONS)
    assert result.incomplete is False


@pytest.mark.integration
@pytest.mark.parametrize("first", [
    text("fin"),
    text("## Ce qui va bien\nLe CA", finish_reason="length"),
], ids=["sections_manquantes", "coupee"])
def test_an_incomplete_orchestrator_answer_is_rewritten_once(first):
    specs = [spec("bilan")]
    llm = RoutedFakeLLM(specs, orchestrator=[tool_call("agent_bilan", mission="m"), first, text(THREE_SECTIONS)],
                        bilan=[record(BAD_MARGIN), text("b")])
    result = run_analysis("Analyse", llm, specialists=specs)
    assert len(rewrite_calls(llm)) == 1
    assert result.answer.startswith(THREE_SECTIONS)
    assert result.incomplete is False
    assert L.MISSING_SECTIONS_LINE not in result.answer


@pytest.mark.integration
def test_an_orchestrator_reaching_max_turns_is_rewritten():
    specs = [spec("bilan")]
    llm = RoutedFakeLLM(specs, orchestrator=[tool_call("agent_bilan", call_id="o1", mission="m1"),
                                             tool_call("agent_bilan", call_id="o2", mission="m2"),
                                             text(THREE_SECTIONS)],
                        bilan=[record(BAD_MARGIN), text("b")])
    result = run_analysis("Analyse", llm, specialists=specs, max_turns=2)
    assert len(rewrite_calls(llm)) == 1
    assert result.answer.startswith(THREE_SECTIONS)


@pytest.mark.integration
def test_the_rewrite_has_no_tool_and_the_rules_of_the_orchestrator_prompt():
    specs = [spec("bilan")]
    llm = RoutedFakeLLM(specs, orchestrator=[text("fin"), text(THREE_SECTIONS)])
    run_analysis("Analyse", llm, specialists=specs)
    call = rewrite_calls(llm)[0]
    assert not call["tools"]
    assert load_orchestrator_prompt() in call["messages"][0]["content"]


@pytest.mark.integration
def test_the_rewrite_only_receives_non_fictitious_findings():
    specs = [spec("bilan"), {**spec("interne"), "donnees_fictives": True}]
    llm = RoutedFakeLLM(specs, orchestrator=[
        several(("agent_bilan", {"mission": "m"}), ("agent_interne", {"mission": "m"})),
        text("fin"), text(THREE_SECTIONS),
    ], bilan=[record(BAD_MARGIN), text("b")], interne=[record(GOOD_REVENUE), text("i")])
    run_analysis("Analyse", llm, specialists=specs)
    sent = json.dumps(rewrite_calls(llm)[0]["messages"][1:], ensure_ascii=False)
    assert BAD_MARGIN["texte"] in sent
    assert GOOD_REVENUE["texte"] not in sent
    assert FICTITIOUS_MARKER not in sent


@pytest.mark.integration
def test_the_rewrite_cannot_call_an_agent():
    specs = [spec("bilan")]
    llm = RoutedFakeLLM(specs, orchestrator=[text("fin sans sections"), tool_call("agent_bilan", mission="m")],
                        bilan=[record(BAD_MARGIN), text("b")])
    result = run_analysis("Analyse", llm, specialists=specs)
    assert llm.calls_of("bilan") == []
    assert len(rewrite_calls(llm)) == 1
    assert result.answer.startswith("fin sans sections")


@pytest.mark.integration
def test_a_model_limits_block_in_the_rewrite_is_removed():
    specs = [spec("bilan")]
    llm = RoutedFakeLLM(specs, orchestrator=[text("fin"), text(THREE_SECTIONS + "\n\n## Limites\nTout est parfait.")])
    result = run_analysis("Analyse", llm, specialists=specs)
    assert result.answer.startswith(THREE_SECTIONS)
    assert "Tout est parfait" not in result.answer


@pytest.mark.integration
def test_an_orchestrator_provider_error_is_not_rewritten():
    specs = [spec("bilan")]
    llm = RoutedFakeLLM(specs, orchestrator=[RateLimitError()])
    result = run_analysis("Analyse", llm, specialists=specs)
    assert len(llm.calls) == 1
    assert result.error_code == "RATE_LIMIT"


REWRITE_FAILURES = [RateLimitError(), RuntimeError(WITNESS), text(""), text("Toujours sans les sections.")]


@pytest.mark.integration
@pytest.mark.parametrize("failure", REWRITE_FAILURES, ids=["quota", "exception", "vide", "sans_sections"])
def test_a_failed_rewrite_keeps_the_first_answer_findings_and_status(failure):
    specs = [spec("bilan")]
    llm = RoutedFakeLLM(specs, orchestrator=[tool_call("agent_bilan", mission="m"), text("fin"), failure],
                        bilan=[record(BAD_MARGIN), text("b")])
    result = run_analysis("Analyse", llm, specialists=specs)

    assert len(rewrite_calls(llm)) == 1
    assert result.answer.startswith("fin")
    assert result.error_code == ""
    assert [f.texte for f in result.findings] == [BAD_MARGIN["texte"]]
    assert result.incomplete is True
    assert L.MISSING_SECTIONS_LINE in limits_part(result.answer)
    assert WITNESS not in result.answer


@pytest.mark.integration
def test_a_failed_rewrite_after_max_turns_keeps_the_incomplete_message():
    specs = [spec("bilan")]
    llm = RoutedFakeLLM(specs, orchestrator=[tool_call("agent_bilan", mission="m")], bilan=[text("b")])
    result = run_analysis("Analyse", llm, specialists=specs, max_turns=2)
    assert len(rewrite_calls(llm)) == 1
    assert result.answer.startswith(INCOMPLETE_MESSAGE)
    assert result.error_code == ""


# --- 9. « Limites » always say what was not done ---------------------------------------------------------


@pytest.mark.unit
def test_the_new_limits_sentences_come_in_a_fixed_order():
    limits = L.AnalysisLimits(
        incomplete=True,
        missing_sections=True,
        partial_agents=[("interne", (FINDINGS_MISSING,), MAX_TURNS)],
        silent_agents=["bilan"],
        not_called=["benchmark"],
        fictitious_agents=["interne"],
    )
    assert L.limits_sentences(limits) == [
        L.INCOMPLETE_LINE,
        L.MISSING_SECTIONS_LINE,
        L.partial_agent_line("interne", (FINDINGS_MISSING,), MAX_TURNS),
        L.SILENT_AGENTS_LINE.format(agents="bilan"),
        L.NOT_CALLED_LINE.format(agents="benchmark"),
        L.fictitious_line(["interne"]),
    ]


@pytest.mark.unit
def test_the_partial_agent_line_names_the_agent_and_never_an_unknown_code():
    line = L.partial_agent_line("interne", (FINDINGS_MISSING, WITNESS), WITNESS)
    assert "interne" in line
    assert WITNESS not in line
    assert line != L.partial_agent_line("interne", (ACTION_MISSING,), MAX_TURNS)


@pytest.mark.integration
def test_an_agent_left_partial_is_named_once_not_among_the_silent_agents():
    specs = [spec("bilan")]
    llm = RoutedFakeLLM(specs, orchestrator=[tool_call("agent_bilan", mission="m"), text(THREE_SECTIONS)],
                        bilan=[text("rien")])
    result = run_analysis("Analyse", llm, specialists=specs)
    part = limits_part(result.answer)
    assert L.partial_agent_line("bilan", (FINDINGS_MISSING,), NO_RECORD, retried=True) in part
    assert L.SILENT_AGENTS_LINE.format(agents="bilan") not in part
    assert result.error_code == ""


@pytest.mark.integration
def test_agents_never_called_are_listed():
    specs = [spec("bilan"), spec("interne"), spec("benchmark")]
    llm = RoutedFakeLLM(specs, orchestrator=[tool_call("agent_bilan", mission="m"), text(THREE_SECTIONS)],
                        bilan=[record(BAD_MARGIN), text("b")])
    result = run_analysis("Analyse", llm, specialists=specs)
    assert L.NOT_CALLED_LINE.format(agents="interne, benchmark") in limits_part(result.answer)


@pytest.mark.integration
def test_no_not_called_line_when_every_agent_was_called():
    specs = [spec("bilan")]
    llm = RoutedFakeLLM(specs, orchestrator=[tool_call("agent_bilan", mission="m"), text(THREE_SECTIONS)],
                        bilan=[record(BAD_MARGIN), text("b")])
    result = run_analysis("Analyse", llm, specialists=specs)
    assert "Agents non appelés" not in result.answer


@pytest.mark.integration
def test_a_budget_stop_is_reported_in_the_limits():
    specs = [{**spec("bilan"), "budget_tokens": 1}]
    llm = RoutedFakeLLM(specs, orchestrator=[tool_call("agent_bilan", mission="m"), text(THREE_SECTIONS)],
                        bilan=[text("rien")])
    result = run_analysis("Analyse", llm, specialists=specs)
    assert L.partial_agent_line("bilan", (FINDINGS_MISSING,), BUDGET) in limits_part(result.answer)


# --- 10. journal: runs, logs, no document text nor exception message ---------------------------------------


@pytest.mark.integration
def test_each_run_is_logged_with_codes_only(caplog):
    caplog.set_level(logging.INFO)
    run_tool(spec("bilan"), [text("rien"), record(BAD_MARGIN), text("b")])
    assert re.search(r"agent_run_end agent=bilan attempt=1 .*complete=False", caplog.text)
    assert re.search(r"agent_retry agent=bilan reason=NO_RECORD missing=FINDINGS_MISSING", caplog.text)
    assert re.search(r"agent_run_end agent=bilan attempt=2 .*complete=True", caplog.text)


@pytest.mark.integration
def test_a_refused_retry_is_logged(caplog):
    caplog.set_level(logging.INFO)
    run_tool({**spec("bilan"), "budget_tokens": 1}, [text("rien")])
    assert re.search(r"agent_retry_refused agent=bilan reason=BUDGET", caplog.text)


@pytest.mark.security
def test_no_witness_text_reaches_the_retry_notice_the_limits_the_runs_or_the_logs(caplog):
    caplog.set_level(logging.DEBUG)

    def broken(**_):
        raise RuntimeError(WITNESS)

    broken_tool = Tool(name="lire_marge", description="Marge (test)",
                       parameters={"type": "object", "properties": {"exercice": {"type": "string"}}}, func=broken)
    specs = [spec("bilan", [broken_tool])]
    invalid = {"type": "mauvais", "texte": WITNESS}   # refused: no source
    llm = RoutedFakeLLM(specs, orchestrator=[tool_call("agent_bilan", mission=WITNESS), text(WITNESS), text(WITNESS)],
                        bilan=[tool_call("lire_marge", exercice=WITNESS), record(invalid), text(WITNESS)])
    result = run_analysis("Analyse", llm, specialists=specs)

    assert relance_blocks(llm)
    assert all(WITNESS not in block for block in relance_blocks(llm))
    assert limits_part(result.answer)
    assert WITNESS not in limits_part(result.answer)
    assert WITNESS not in repr(result.state.agent_runs)
    assert WITNESS not in caplog.text
