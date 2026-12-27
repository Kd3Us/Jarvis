"""QUA-01 Execution journal: every step of the trace is explainable, without raw content.

Written before the implementation (D13). Choices validated for the ticket:
- the arguments are summarized when the step is written (``agents/loop.py``, ``agents/agent.py``):
  ``TraceStep.arguments`` holds the summary, so no raw value reaches the API, the saved file nor
  Streamlit; the arguments of the pending actions stay raw (they are executed);
- the summary works by allowlist (``agents/journal.py``): a tool or an argument absent from the
  table is masked; an unknown argument shows only the count of unexpected arguments;
- a tool unknown to the registry is written ``inconnu`` in the trace and in the logs (the message
  sent back to the model keeps the name it wrote);
- the summary is idempotent and is applied again when a saved analysis is loaded (old files);
- ``error_code`` is written with the step (closed list), never the exception message;
- ``attempt`` is the rank of the call of one tool by one agent since its last success; a human
  decision belongs to the attempt of its « en attente » step, and after « approuvée » or
  « rejetée » the next call starts again at 1.
"""

from __future__ import annotations

import importlib
import json
import logging
from pathlib import Path

import pytest
from agents.agent import FINDINGS_TOOL_NAME, Agent, RunState, approve, reject
from agents.calculator_tool import FREE_PARAMETERS, INDICATOR_PARAMETERS
from agents.documents import DOCUMENT_TOOLS
from agents.findings import FINDINGS_SCHEMA
from agents.indicator_findings import INDICATOR_FINDINGS_SCHEMA
from agents.loop import AgentLoop, TraceStep
from agents.orchestrator import AGENT_TOOL_PREFIX, MISSION_PARAMETERS, AnalysisResult
from agents.saved_analysis import dumps_analysis, loads_analysis
from agents.specialists import ACTIVE_SPECIALISTS
from agents.tools import Tool, ToolRegistry
from analysis_view import trace_rows
from api import result_json
from fakes import FakeLLMProvider
from providers.base import LLMResponse, ToolCall
from services.error_translator import ProviderTimeoutError, RateLimitError

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "data" / "analyse_exemple_fictive.json"
USER = [{"role": "user", "content": "Analyse"}]

# Witness values: none of them may ever appear in the trace, the API, the saved file or the logs
WITNESS = "Phrase temoin Restauval paie a 105 jours"
WITNESS_TOOL = "outil_temoin_invente"
WITNESS_ARGUMENT = "argument_temoin_invente"
WITNESS_AMOUNT = 98765432.5
WITNESS_MARKERS = (WITNESS, WITNESS_TOOL, WITNESS_ARGUMENT, "98765432")

UNKNOWN = "inconnu"
UNEXPECTED = "arguments_non_prevus"
INDICATOR = "growth.revenue_yoy_pct"


def journal():
    """``agents/journal.py``, imported at use: each test fails on its own until it exists."""
    return importlib.import_module("agents.journal")


def masked(length: int) -> str:
    return f"masqué ({length} caractère{'s' if length > 1 else ''})"


def step(agent="bilan", event="ok", tool="lire", error_code="", arguments=None) -> TraceStep:
    return TraceStep(agent, event, tool, dict(arguments or {}), 0, error_code)


def analysis(state: RunState, **kwargs) -> AnalysisResult:
    return AnalysisResult(answer="## Ce qui va bien", findings=state.findings, trace=state.trace,
                          pending=state.pending, state=state, **kwargs)


def loop_with(llm, *tools, **kwargs) -> AgentLoop:
    registry = ToolRegistry()
    for tool in tools:
        registry.register(tool)
    return AgentLoop(llm=llm, registry=registry, agent_name=kwargs.pop("agent_name", "bilan"), **kwargs)


def lire_tool(func=lambda **kw: "ok", name="lire") -> Tool:
    return Tool(name, f"Outil {name}", {"type": "object", "properties": {"x": {"type": "integer"}}}, func)


def failing(error: Exception):
    def run(**_):
        raise error
    return run


def calls(*items: tuple) -> LLMResponse:
    return LLMResponse(tool_calls=[ToolCall(f"c{i}", name, args) for i, (name, args) in enumerate(items)])


# --- the real tools: name -> JSON Schema of the arguments ------------------------------------


def real_tool_schemas() -> dict[str, dict]:
    schemas: dict[str, dict] = {}
    for spec in ACTIVE_SPECIALISTS:
        for tool in spec["tools"]:
            schemas[tool.name] = tool.schema()["parameters"]
        schemas[AGENT_TOOL_PREFIX + spec["name"]] = MISSION_PARAMETERS
    for tool in DOCUMENT_TOOLS:
        schemas[tool.name] = tool.schema()["parameters"]
    schemas[FINDINGS_TOOL_NAME] = FINDINGS_SCHEMA
    return schemas


# --- 1. Summary rules: exact result, one case per rule ---------------------------------------

CASES = [
    # value kept only if it is in the list of the code
    ("lire_table", {"table": "crm_clients", "cle": "CL-001", "colonnes": ["nom", "ca_n_eur"]},
     {"table": "crm_clients", "cle": masked(6), "colonnes": "2 éléments"}),
    ("lire_table", {"table": "table_inexistante"}, {"table": masked(17)}),
    ("lire_table", {"table": masked(17)}, {"table": masked(17)}),
    ("calculer", {"indicator_id": INDICATOR, "period": "n_minus_1"},
     {"indicator_id": INDICATOR, "period": "n_minus_1"}),
    ("calculer", {"indicator_id": "pas_un_indicateur", "period": "n-1"},
     {"indicator_id": masked(17), "period": masked(3)}),
    ("exporter_rapport", {"format": "markdown", "titre": "Analyse Echo"},
     {"format": "markdown", "titre": masked(12)}),
    # integer within bounds
    ("lire_document", {"nom": "bilan.pdf", "partie": 2}, {"nom": masked(9), "partie": 2}),
    ("lire_document", {"nom": "bilan.pdf", "partie": 0}, {"nom": masked(9), "partie": "masqué"}),
    ("lire_document", {"nom": "bilan.pdf", "partie": True}, {"nom": masked(9), "partie": "masqué"}),
    ("lire_document", {"nom": "bilan.pdf", "partie": "2"}, {"nom": masked(9), "partie": masked(1)}),
    ("rechercher_rag", {"requete": "retards Restauval", "nombre": 3, "client": "CL-001"},
     {"requete": masked(17), "nombre": 3, "client": masked(6)}),
    ("rechercher_rag", {"requete": "x", "nombre": 4}, {"requete": masked(1), "nombre": "masqué"}),
    # pattern (NAF code)
    ("lire_reference_secteur", {"code_naf": "56.10A", "chiffre_affaires_euros": 5000000},
     {"code_naf": "56.10A", "chiffre_affaires_euros": "masqué"}),
    ("lire_reference_secteur", {"code_naf": "Restauval", "chiffre_affaires_euros": 1},
     {"code_naf": masked(9), "chiffre_affaires_euros": "masqué"}),
    # length only (free text), the document name included
    ("calculer", {"formule": "1900000/5000000*100"}, {"formule": masked(19)}),
    (AGENT_TOOL_PREFIX + "bilan", {"mission": "Analyse le bilan."}, {"mission": masked(17)}),
    ("exporter_rapport", {"format": "markdown", "titre": ""}, {"format": "markdown", "titre": masked(0)}),
    ("exporter_rapport", {"format": "markdown", "titre": 42}, {"format": "markdown", "titre": "masqué"}),
    ("exporter_rapport", {"format": "markdown", "titre": masked(12)}, {"format": "markdown", "titre": masked(12)}),
    # count of elements
    ("lire_table", {"table": "crm_clients", "colonnes": []}, {"table": "crm_clients", "colonnes": "0 élément"}),
    ("lire_table", {"table": "crm_clients", "colonnes": ["nom"]}, {"table": "crm_clients", "colonnes": "1 élément"}),
    ("lire_table", {"table": "crm_clients", "colonnes": "nom"}, {"table": "crm_clients", "colonnes": masked(3)}),
    # findings: count by type and indicator ids of the list, never texte, source, chiffre, formule
    (FINDINGS_TOOL_NAME,
     {"constats": [
         {"type": "mauvais", "texte": "Restauval pèse 38 %.", "source": "crm_clients.csv", "chiffre": "38 %"},
         {"type": "bon", "texte": "CA en hausse.", "source": "bilan.pdf", "formule": "(N - N-1) / N-1"},
         {"type": "action", "texte": "Relancer Restauval.", "source": "constat interne"},
     ]},
     {"constats": {"nombre": 3, "types": {"action": 1, "bon": 1, "mauvais": 1}, "indicateurs": []}}),
    (FINDINGS_TOOL_NAME,
     {"constats": [{"type": "bon", "texte": "t", "indicator_id": INDICATOR, "period": "n"},
                   {"type": "mauvais", "texte": "u", "indicator_id": INDICATOR, "period": "n_minus_1"}]},
     {"constats": {"nombre": 2, "types": {"bon": 1, "mauvais": 1}, "indicateurs": [INDICATOR]}}),
    (FINDINGS_TOOL_NAME,
     {"constats": ["texte libre", {"type": "inconnu", "texte": "x"},
                   {"type": "bon", "texte": "y", "indicator_id": "pas_un_indicateur"}]},
     {"constats": {"nombre": 3, "types": {"bon": 1}, "indicateurs": []}}),
    (FINDINGS_TOOL_NAME, {"constats": "(2 constats, exemple fictif)"}, {"constats": masked(28)}),
    (FINDINGS_TOOL_NAME, {"constats": {"nombre": "3"}}, {"constats": "masqué"}),
    (FINDINGS_TOOL_NAME, {"constats": {"nombre": 1, "types": {"bon": 1}, "indicateurs": [], "texte": "x"}},
     {"constats": "masqué"}),
    # no argument
    ("lister_documents", {}, {}),
    # unknown argument of a known tool: only the count, never its name
    ("lire_activite", {"x": 1}, {UNEXPECTED: 1}),
    ("lire_table", {"table": "crm_clients", WITNESS_ARGUMENT: WITNESS, "autre": 1},
     {"table": "crm_clients", UNEXPECTED: 2}),
    ("lire_table", {"table": "crm_clients", UNEXPECTED: 2, "zz": 1}, {"table": "crm_clients", UNEXPECTED: 3}),
    ("lire_table", {UNEXPECTED: "deux"}, {UNEXPECTED: 1}),
    ("lire_table", {UNEXPECTED: -2}, {UNEXPECTED: 1}),
    ("lire_table", {UNEXPECTED: True}, {UNEXPECTED: 1}),
    # unknown tool (written « inconnu » by the loop), or a tool without rule: everything masked
    (UNKNOWN, {"q": WITNESS, "n": 2}, {UNEXPECTED: 2}),
    (UNKNOWN, {}, {}),
    ("lire", {"x": 1}, {UNEXPECTED: 1}),
    ("lire_poste_bilan", {"poste": "tresorerie"}, {UNEXPECTED: 1}),
    # arguments that are not an object
    ("lire_table", "texte brut", {UNEXPECTED: 1}),
    ("lire_table", ["a", "b"], {UNEXPECTED: 1}),
    ("lire_table", None, {}),
]


@pytest.mark.unit
@pytest.mark.parametrize(("tool", "raw", "expected"), CASES)
def test_summary_of_each_rule_is_exact(tool, raw, expected):
    assert journal().summarize_arguments(tool, raw) == expected


@pytest.mark.unit
@pytest.mark.parametrize(("tool", "raw", "expected"), CASES)
def test_summarizing_a_summary_changes_nothing(tool, raw, expected):
    once = journal().summarize_arguments(tool, raw)
    assert journal().summarize_arguments(tool, once) == once


@pytest.mark.unit
def test_summary_does_not_change_the_arguments_it_receives():
    raw = {"table": "crm_clients", "cle": "CL-001", "colonnes": ["nom"]}
    journal().summarize_arguments("lire_table", raw)
    assert raw == {"table": "crm_clients", "cle": "CL-001", "colonnes": ["nom"]}


@pytest.mark.unit
def test_indicator_findings_schema_is_summarized_like_the_default_one():
    # The Bilan with a normalized balance sheet records with INDICATOR_FINDINGS_SCHEMA
    assert set(INDICATOR_FINDINGS_SCHEMA["properties"]) == set(FINDINGS_SCHEMA["properties"]) == {"constats"}


@pytest.mark.unit
def test_every_real_tool_has_rules_and_they_name_only_declared_arguments():
    # calculer has two schemas (free formula, indicator mode with a normalized balance sheet)
    declared = {"calculer": set(FREE_PARAMETERS["properties"]) | set(INDICATOR_PARAMETERS["properties"])}
    for name, parameters in real_tool_schemas().items():
        rules = journal().known_arguments(name)
        assert rules is not None, f"{name} : aucune règle de résumé (QUA-01)"
        assert rules <= declared.get(name, set(parameters.get("properties", {}))), name
    assert journal().known_arguments(FINDINGS_TOOL_NAME) == set(INDICATOR_FINDINGS_SCHEMA["properties"])


@pytest.mark.unit
def test_a_tool_without_rule_or_unknown_has_no_rules():
    assert journal().known_arguments("lire") is None
    assert journal().known_arguments(UNKNOWN) is None
    assert journal().known_arguments(WITNESS_TOOL) is None


# --- 2. The loop writes the summary, « inconnu », and the error code ---------------------------


@pytest.mark.integration
def test_loop_writes_the_summary_in_the_trace():
    tool = Tool("lire_table", "lit", {"type": "object", "properties": {
        "table": {"type": "string"}, "cle": {"type": "string"}, "colonnes": {"type": "array"}}},
        lambda **kw: {"lignes": []})
    llm = FakeLLMProvider(replies=[calls(("lire_table", {"table": "crm_clients", "cle": "CL-001",
                                                         "colonnes": ["nom", "ca_n_eur"]})),
                                   LLMResponse(text="fin")])
    result = loop_with(llm, tool).run(USER)
    assert result.trace[0].arguments == {"table": "crm_clients", "cle": masked(6), "colonnes": "2 éléments"}
    assert result.trace[0].error_code == ""


@pytest.mark.integration
def test_tool_still_receives_its_raw_arguments():
    received = []
    tool = Tool("calculer", "calcule", FREE_PARAMETERS, lambda formule: received.append(formule) or 1)
    llm = FakeLLMProvider(replies=[calls(("calculer", {"formule": "1+1"})), LLMResponse(text="fin")])
    loop_with(llm, tool).run(USER)
    assert received == ["1+1"]


@pytest.mark.integration
def test_unknown_tool_is_written_inconnu_in_the_trace_and_the_logs(caplog):
    llm = FakeLLMProvider(replies=[calls((WITNESS_TOOL, {"q": WITNESS})), LLMResponse(text="fin")])
    with caplog.at_level(logging.INFO):
        result = loop_with(llm, lire_tool()).run(USER)
    assert (result.trace[0].tool, result.trace[0].arguments) == (UNKNOWN, {UNEXPECTED: 1})
    assert result.trace[0].error_code == "TOOL_UNKNOWN"
    logs = "\n".join(r.getMessage() for r in caplog.records)
    assert "tool_call tool=inconnu agent=bilan" in logs
    assert WITNESS_TOOL not in logs and WITNESS not in logs
    # The model is still told which name it wrote (test_agents_loop.py, line 103)
    content = next(m["content"] for m in llm.calls[1]["messages"] if m["role"] == "tool")
    assert WITNESS_TOOL in content


ERROR_CASES = [
    ("unreadable", "ARGUMENTS_UNREADABLE"),
    ("invalid", "ARGUMENTS_INVALID"),
    ("exception", "TOOL_EXCEPTION"),
    ("rate_limit", "RATE_LIMIT"),
    ("timeout", "PROVIDER_TIMEOUT"),
]


@pytest.mark.integration
@pytest.mark.parametrize(("case", "code"), ERROR_CASES)
def test_each_tool_failure_has_its_error_code(case, code):
    func = {"exception": failing(RuntimeError(WITNESS)), "rate_limit": failing(RateLimitError()),
            "timeout": failing(ProviderTimeoutError())}.get(case, lambda **kw: "ok")
    if case == "unreadable":
        reply = LLMResponse(tool_calls=[ToolCall("c1", "lire", {}, arguments_error="JSON cassé")])
    elif case == "invalid":
        reply = calls(("lire", {"x": "pas un entier"}))
    else:
        reply = calls(("lire", {"x": 1}))
    result = loop_with(FakeLLMProvider(replies=[reply, LLMResponse(text="fin")]), lire_tool(func)).run(USER)
    assert (result.trace[0].event, result.trace[0].error_code) == ("erreur", code)
    assert WITNESS not in json.dumps(vars(result.trace[0]), ensure_ascii=False)   # never the message


@pytest.mark.integration
def test_repeated_identical_call_is_blocked_with_its_code():
    reply = calls(("lire", {"x": 1}), ("lire", {"x": 1}), ("lire", {"x": 1}))
    result = loop_with(FakeLLMProvider(replies=[reply, LLMResponse(text="fin")]), lire_tool()).run(USER)
    assert [(s.event, s.error_code) for s in result.trace] == [("ok", ""), ("ok", ""), ("bloqué", "REPEATED_CALL")]


@pytest.mark.integration
def test_call_limit_is_blocked_with_its_code():
    reply = calls(("lire", {"x": 1}), ("lire", {"x": 2}))
    result = loop_with(FakeLLMProvider(replies=[reply, LLMResponse(text="fin")]), lire_tool(),
                       call_limits={"lire": 1}).run(USER)
    assert [(s.event, s.error_code) for s in result.trace] == [("ok", ""), ("bloqué", "CALL_LIMIT")]


@pytest.mark.integration
def test_final_mode_refusal_is_blocked_with_its_code():
    record = Tool("enregistrer", "enregistre", {"type": "object", "properties": {}}, lambda: "ok")
    llm = FakeLLMProvider(replies=[calls(("lire", {"x": 1})), calls(("lire", {"x": 2}))])
    result = loop_with(llm, lire_tool(), record, max_turns=2, finalize_tools=["enregistrer"]).run(USER)
    assert [(s.event, s.error_code) for s in result.trace] == [("ok", ""), ("bloqué", "FINAL_MODE_BLOCKED")]


# --- 3. Human decisions: raw pending arguments, summarized trace -------------------------------

EXPORT_PARAMETERS = {
    "type": "object",
    "properties": {"format": {"type": "string", "enum": ["markdown"]}, "titre": {"type": "string"}},
    "required": ["format"],
    "additionalProperties": False,
}


def pending_state(func=lambda **kw: {"statut": "prêt"}) -> RunState:
    registry = ToolRegistry()
    registry.register(Tool("exporter_rapport", "exporte", EXPORT_PARAMETERS, func, requires_confirmation=True))
    llm = FakeLLMProvider(replies=[calls(("exporter_rapport", {"format": "markdown", "titre": WITNESS})),
                                   LLMResponse(text="fin")])
    state = RunState()
    Agent("synthese", "sys", registry, llm, record_findings=False).run("Exporte.", state)
    return state


SUMMARY_EXPORT = {"format": "markdown", "titre": masked(len(WITNESS))}


@pytest.mark.integration
def test_pending_action_keeps_raw_arguments_and_its_trace_step_the_summary():
    state = pending_state()
    assert state.pending[0].arguments == {"format": "markdown", "titre": WITNESS}
    assert (state.trace[0].event, state.trace[0].arguments, state.trace[0].error_code) == (
        "en attente", SUMMARY_EXPORT, "")


@pytest.mark.integration
def test_approval_is_traced_with_the_summary():
    received = []
    state = pending_state(lambda **kw: received.append(kw) or {"statut": "prêt"})
    approve(state, 0)
    assert received == [{"format": "markdown", "titre": WITNESS}]   # executed with the raw arguments
    assert (state.trace[-1].event, state.trace[-1].arguments, state.trace[-1].error_code) == (
        "approuvée", SUMMARY_EXPORT, "")


@pytest.mark.integration
def test_rejection_is_traced_with_the_summary():
    state = pending_state()
    reject(state, 0)
    assert (state.trace[-1].event, state.trace[-1].arguments, state.trace[-1].error_code) == (
        "rejetée", SUMMARY_EXPORT, "")


@pytest.mark.integration
def test_failure_after_approval_is_traced_with_its_code():
    state = pending_state(failing(RuntimeError(WITNESS)))
    with pytest.raises(RuntimeError):
        approve(state, 0)
    assert (state.trace[-1].event, state.trace[-1].arguments, state.trace[-1].error_code) == (
        "erreur", SUMMARY_EXPORT, "TOOL_EXCEPTION")


# --- 4. attempt ------------------------------------------------------------------------------


def spec(agent="bilan", event="ok", tool="lire", error_code="") -> tuple:
    """A step to build in the test (a TraceStep without ``error_code`` fails at build time)."""
    return agent, event, tool, error_code


ATTEMPT_CASES = [
    ("two successes", [spec(), spec()], [1, 1]),
    ("error then success", [spec(event="erreur", error_code="TOOL_EXCEPTION"), spec()], [1, 2]),
    ("count restarts after a success",
     [spec(event="erreur", error_code="ARGUMENTS_INVALID"), spec(event="bloqué", error_code="REPEATED_CALL"),
      spec(), spec()], [1, 2, 3, 1]),
    ("one counter per agent and per tool",
     [spec(event="erreur", error_code="TOOL_EXCEPTION"), spec(agent="interne"),
      spec(tool="calculer"), spec()], [1, 1, 1, 2]),
    ("specialist relaunched by the orchestrator",
     [spec("orchestrateur", "erreur", "agent_bilan", "RATE_LIMIT"), spec("orchestrateur", "ok", "agent_bilan")],
     [1, 2]),
    ("approval belongs to the attempt of its pending step, next call at 1",
     [spec("synthese", "en attente", "exporter_rapport"), spec("synthese", "approuvée", "exporter_rapport"),
      spec("synthese", "en attente", "exporter_rapport")], [1, 1, 1]),
    ("rejection belongs to the attempt of its pending step, next call at 1",
     [spec("synthese", "en attente", "exporter_rapport"), spec("synthese", "rejetée", "exporter_rapport"),
      spec("synthese", "en attente", "exporter_rapport")], [1, 1, 1]),
    ("failure after approval does not count, it is no success",
     [spec("synthese", "en attente", "exporter_rapport"),
      spec("synthese", "erreur", "exporter_rapport", "TOOL_EXCEPTION"),
      spec("synthese", "en attente", "exporter_rapport")], [1, 1, 2]),
    ("a second pending call without decision is a new attempt",
     [spec("synthese", "en attente", "exporter_rapport"), spec("synthese", "en attente", "exporter_rapport")],
     [1, 2]),
    ("decision after an earlier failure keeps the attempt of its pending step",
     [spec("synthese", "erreur", "exporter_rapport", "ARGUMENTS_INVALID"),
      spec("synthese", "en attente", "exporter_rapport"), spec("synthese", "approuvée", "exporter_rapport"),
      spec("synthese", "en attente", "exporter_rapport")], [1, 2, 2, 1]),
    ("empty trace", [], []),
]


@pytest.mark.unit
@pytest.mark.parametrize(("label", "trace", "expected"), ATTEMPT_CASES, ids=[c[0] for c in ATTEMPT_CASES])
def test_attempt_is_the_rank_since_the_last_success(label, trace, expected):
    assert journal().attempts([step(a, e, t, c) for a, e, t, c in trace]) == expected


# --- 5. API: the journal in the existing trace -----------------------------------------------


def api_trace(trace: list[TraceStep]) -> list[dict]:
    return result_json(analysis(RunState(trace=trace)))["trace"]


@pytest.mark.contract
def test_api_trace_steps_carry_attempt_and_error_code_and_keep_their_fields():
    trace = api_trace([step(arguments={"formule": masked(3)}, tool="calculer")])
    assert set(trace[0]) == {"number", "agent", "event", "tool", "arguments", "duration_ms",
                             "attempt", "error_code"}
    assert trace[0]["arguments"] == json.dumps({"formule": masked(3)}, ensure_ascii=False)


@pytest.mark.contract
def test_api_trace_attempt_and_error_code_values():
    trace = api_trace([step(event="erreur", error_code="TOOL_EXCEPTION"), step(),
                       step("synthese", "en attente", "exporter_rapport"),
                       step("synthese", "approuvée", "exporter_rapport")])
    assert [(s["attempt"], s["error_code"]) for s in trace] == [
        (1, "TOOL_EXCEPTION"), (2, None), (1, None), (1, None)]


@pytest.mark.contract
def test_api_marks_errors_of_old_analyses_not_recorded():
    trace = api_trace([step(event="erreur"), step(event="bloqué"), step(event="ok"),
                       step(event="en attente"), step(event="rejetée")])
    assert [s["error_code"] for s in trace] == ["NOT_RECORDED", "NOT_RECORDED", None, None, None]


@pytest.mark.contract
def test_trace_problems_are_unchanged():
    result = analysis(RunState(trace=[step(event="erreur", error_code="TOOL_EXCEPTION")]))
    assert result_json(result)["trace_problems"] == ["Étape 1 : agent bilan, outil lire : erreur"]


# --- 6. Witness phrase: nothing raw anywhere ------------------------------------------------


def witness_value(schema: dict):
    kind = schema.get("type")
    if kind == "integer":
        return 1
    if kind == "number":
        return WITNESS_AMOUNT
    if kind == "array":
        return [witness_value(schema.get("items", {"type": "string"}))]
    if kind == "object":
        return {name: witness_value(sub) for name, sub in schema.get("properties", {}).items()}
    return WITNESS


def witness_findings() -> list[dict]:
    valid = {"type": "mauvais", "texte": WITNESS, "source": WITNESS, "chiffre": WITNESS, "formule": WITNESS}
    return [valid, {**valid, "type": WITNESS}]


def witness_calls() -> list[ToolCall]:
    """Every argument of every real tool filled with the witness, once alone and once with an unknown
    argument; and an unknown tool. Enum values filled with the witness are refused: still traced."""
    found = []
    for name, parameters in real_tool_schemas().items():
        if name == FINDINGS_TOOL_NAME:
            continue   # last, it ends the run
        arguments = witness_value(parameters)
        found.append(ToolCall(f"{name}-1", name, arguments))
        found.append(ToolCall(f"{name}-2", name, {**arguments, WITNESS_ARGUMENT: WITNESS}))
    found.append(ToolCall("unknown", WITNESS_TOOL, {WITNESS_ARGUMENT: WITNESS}))
    found.append(ToolCall("findings-bad", FINDINGS_TOOL_NAME, {"constats": witness_findings()[1:]}))
    found.append(ToolCall("findings", FINDINGS_TOOL_NAME, {"constats": witness_findings()[:1]}))
    return found


def witness_run(caplog) -> tuple[AnalysisResult, str]:
    registry = ToolRegistry()
    for name, parameters in real_tool_schemas().items():
        if name != FINDINGS_TOOL_NAME:
            registry.register(Tool(name, "outil réel simulé", parameters, lambda **kw: {"ok": True}))
    llm = FakeLLMProvider(replies=[LLMResponse(tool_calls=witness_calls()), LLMResponse(text="fin")])
    state = RunState()
    with caplog.at_level(logging.DEBUG):
        Agent("interne", "sys", registry, llm).run("Analyse.", state)
    logs = "\n".join(r.getMessage() for r in caplog.records)
    return analysis(state), logs


def assert_no_witness(text: str, where: str) -> None:
    for marker in WITNESS_MARKERS:
        assert marker not in text, f"{marker!r} présent dans {where}"


@pytest.mark.security
def test_witness_never_reaches_the_trace_the_api_the_saved_file_streamlit_or_the_logs(caplog):
    result, logs = witness_run(caplog)
    assert len(result.trace) == len(witness_calls())   # every call is traced
    assert_no_witness(json.dumps([vars(s) for s in result.trace], ensure_ascii=False), "la trace")
    assert_no_witness(json.dumps(result_json(result)["trace"], ensure_ascii=False), "l'API")
    assert_no_witness(json.dumps(json.loads(dumps_analysis(result))["trace"], ensure_ascii=False),
                      "le fichier enregistré")
    assert_no_witness(json.dumps(trace_rows(result), ensure_ascii=False), "Streamlit")
    assert_no_witness(logs, "les logs")


@pytest.mark.security
def test_witness_run_shows_unknown_tool_and_unexpected_arguments_as_counts(caplog):
    result, _ = witness_run(caplog)
    unknown = [s for s in result.trace if s.tool == UNKNOWN]
    assert [(s.arguments, s.error_code) for s in unknown] == [({UNEXPECTED: 1}, "TOOL_UNKNOWN")]
    with_unexpected = [s for s in result.trace if UNEXPECTED in s.arguments and s.tool != UNKNOWN]
    assert {s.tool for s in with_unexpected} == set(real_tool_schemas()) - {FINDINGS_TOOL_NAME}
    assert all(s.arguments[UNEXPECTED] == 1 for s in with_unexpected)


# --- 7. Saved analyses: summary at load, error code kept ---------------------------------------


@pytest.mark.integration
def test_saved_file_keeps_the_error_code_and_loads_it_back():
    state = RunState(trace=[step(event="erreur", error_code="TOOL_EXCEPTION", arguments={"x": 1}), step()])
    data = json.loads(dumps_analysis(analysis(state)))
    assert [s["error_code"] for s in data["trace"]] == ["TOOL_EXCEPTION", ""]
    loaded = loads_analysis(json.dumps(data, ensure_ascii=False))
    assert [s.error_code for s in loaded.trace] == ["TOOL_EXCEPTION", ""]


def example_data() -> dict:
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


@pytest.mark.integration
def test_old_example_file_is_summarized_at_load():
    loaded = loads_analysis(EXAMPLE.read_text(encoding="utf-8"))
    arguments = {(s.agent, s.tool): s.arguments for s in loaded.trace}
    assert arguments[("bilan", "lire_poste_bilan")] == {UNEXPECTED: 1}
    assert arguments[("bilan", FINDINGS_TOOL_NAME)] == {"constats": masked(len("(2 constats, exemple fictif)"))}
    assert arguments[("orchestrateur", "agent_bilan")] == {"mission": masked(len("Analyse le bilan (exemple fictif)."))}
    assert arguments[("synthese", "exporter_rapport")] == {
        "format": "markdown", "titre": masked(len("Analyse Echo (exemple fictif)"))}
    assert all(s.error_code == "" for s in loaded.trace)
    # The pending action keeps its raw arguments: it is executed if approved
    assert loaded.pending[0].arguments == {"format": "markdown", "titre": "Analyse Echo (exemple fictif)"}


@pytest.mark.contract
def test_old_example_file_gets_attempt_and_not_recorded_in_the_api():
    trace = result_json(loads_analysis(EXAMPLE.read_text(encoding="utf-8")))["trace"]
    benchmark = [(s["event"], s["attempt"], s["error_code"]) for s in trace
                 if (s["agent"], s["tool"]) == ("benchmark", "lire_reference_secteur")]
    assert benchmark == [("erreur", 1, "NOT_RECORDED"), ("ok", 2, None)]
    assert trace[9]["arguments"] == json.dumps({UNEXPECTED: 1}, ensure_ascii=False)


@pytest.mark.security
def test_old_file_with_raw_document_text_in_its_trace_loses_it_at_load():
    data = example_data()
    data["trace"][0]["arguments"] = {"poste": WITNESS}
    data["trace"][7]["arguments"] = {"mission": WITNESS}
    data["trace"][2]["arguments"] = {"constats": [{"type": "bon", "texte": WITNESS, "source": WITNESS}]}
    loaded = loads_analysis(json.dumps(data, ensure_ascii=False))
    assert_no_witness(json.dumps([vars(s) for s in loaded.trace], ensure_ascii=False), "la trace chargée")
    assert_no_witness(json.dumps(result_json(loaded)["trace"], ensure_ascii=False), "l'API")
    assert_no_witness(json.dumps(json.loads(dumps_analysis(loaded))["trace"], ensure_ascii=False),
                      "le fichier réenregistré")


@pytest.mark.security
def test_old_file_failed_step_on_a_tool_absent_from_the_journal_table_is_loaded_inconnu():
    data = example_data()
    data["trace"].insert(0, {"agent": "bilan", "event": "erreur", "tool": WITNESS_TOOL,
                             "arguments": {"q": WITNESS}, "duration_ms": 0})
    data["trace"].insert(1, {"agent": "bilan", "event": "bloqué", "tool": "lire_poste_bilan",
                             "arguments": {"poste": "tresorerie"}, "duration_ms": 0})
    loaded = loads_analysis(json.dumps(data, ensure_ascii=False))
    assert [(s.event, s.tool, s.arguments) for s in loaded.trace[:3]] == [
        ("erreur", UNKNOWN, {UNEXPECTED: 1}),
        ("bloqué", UNKNOWN, {UNEXPECTED: 1}),
        ("ok", "lire_poste_bilan", {UNEXPECTED: 1}),   # a success keeps its name, even of a removed tool
    ]
    assert_no_witness(json.dumps(result_json(loaded)["trace"], ensure_ascii=False), "l'API")
    # A failed step on a tool of the table keeps its name, and its attempt count
    trace = result_json(loaded)["trace"]
    benchmark = [(s["event"], s["attempt"]) for s in trace
                 if (s["agent"], s["tool"]) == ("benchmark", "lire_reference_secteur")]
    assert benchmark == [("erreur", 1), ("ok", 2)]


@pytest.mark.integration
def test_saving_and_loading_again_changes_no_trace_step():
    loaded = loads_analysis(EXAMPLE.read_text(encoding="utf-8"))
    again = loads_analysis(dumps_analysis(loaded))
    assert again.trace == loaded.trace
