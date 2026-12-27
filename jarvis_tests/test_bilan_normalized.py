"""DAT-07 : l'agent Bilan travaille sur le bilan normalisé (CTR-01) et l'outil indicateurs.

Avec un bilan normalisé fourni à ``run_analysis`` :
- le Bilan reçoit son prompt « avec bilan » (clé de SPEC ``prompt_avec_bilan``) et un outil
  ``enregistrer_constats`` dont chaque constat ne porte que ``type``, ``texte``,
  ``indicator_id`` et ``period`` : valeur, formule, entrées, hypothèses, ``chiffre``,
  ``formule`` et ``source`` (affichage v1) sont remplis par le code ;
- un constat bon ou mauvais porte un indicateur calculé ; un indicateur non calculable ou
  incohérent est refusé (le code écrit la limite) ;
- ``validate()`` (DAT-02) est exécuté : schéma invalide = bilan non utilisé ; anomalie
  « error » = phrase dans les Limites et indicateurs qui lisent un champ de l'identité fausse
  bloqués ; écart « warning » du résultat net = phrase sans blocage ;
- une donnée missing ou ambiguous donne une limite ``indicator_not_computable`` (phrase v1 dans
  « Limites », dict CTR-02 dans ``AnalysisResult.limits``), jamais un chiffre ;
- aucun indicateur calculable : pas d'outil de constats, l'analyse se termine normalement ;
- le CA N du Benchmark est lu dans le bilan (revenue N reported × unit_multiplier reported).

Sans bilan normalisé, rien ne change. Le format v1 (écran, rapport, fichier enregistré) ne
change pas. Faux modèle, aucun réseau. Écrit avant l'implémentation (D13).
"""

import copy
import json
import math
import re
from pathlib import Path

import pytest
from agents.agent import FINDINGS_TOOL_NAME
from agents.completion import FINDINGS_MISSING, REASON_NO_RECORD
from agents.findings import FINDINGS_SCHEMA
from agents.limits import (
    INCOMPLETE_LINE,
    LIMITS_TITLE,
    REVENUE_MISSING_LINE,
    partial_agent_line,
)
from agents.orchestrator import run_analysis
from agents.revenue import revenue_notice
from agents.saved_analysis import dumps_analysis, loads_analysis
from agents.specialists.bilan import SPEC as BILAN_SPEC
from extraction.validation import validate
from indicators import REGISTRY
from test_agents_orchestrator import (
    FINAL_ANSWER,
    RoutedFakeLLM,
    spec,
    text,
    tool_call,
    tool_results,
)

pytestmark = pytest.mark.integration

FIXTURES = Path(__file__).resolve().parent / "fixtures"
INDICATOR_PROMPT_KEY = "prompt_avec_bilan"

GROWTH = "growth.revenue_yoy_pct"
NET_MARGIN = "profitability.net_margin_pct"
RECEIVABLES_DAYS = "efficiency.receivables_days"
CURRENT_RATIO = "liquidity.current_ratio"
EQUITY_RATIO = "solvency.equity_ratio_pct"
DEBT_TO_EQUITY = "solvency.financial_debt_to_equity"
WORKING_CAPITAL = "liquidity.working_capital"

V1_FINDING_KEYS = {"type", "texte", "source", "chiffre", "formule", "agent"}
V1_JSON_KEYS = {"texte", "source", "source_affichee", "chiffre", "formule", "agent", "fictive", "indicator_id"}


# --- outils -----------------------------------------------------------------------------------


def load(name):
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


@pytest.fixture
def complete():
    return load("balance_sheet_complete")


@pytest.fixture
def partial():
    return load("balance_sheet_partial")


def node(sheet, path):
    for key in path.split("."):
        sheet = sheet[key]
    return sheet


def changed(sheet, path, period, value):
    sheet = copy.deepcopy(sheet)
    node(sheet, path)[period]["value"] = value
    return sheet


def missing(sheet, path, period):
    sheet = copy.deepcopy(sheet)
    node(sheet, path)[period] = {"status": "missing", "value": None, "source": None,
                                 "reason": "Ligne illisible (test)."}
    return sheet


def ambiguous(sheet, path, period, values):
    sheet = copy.deepcopy(sheet)
    node(sheet, path)[period] = {
        "status": "ambiguous", "value": None, "source": None, "reason": "Deux lignes (test).",
        "candidates": [{"value": v, "source": {"page": 1, "label": f"Ligne {i}"}} for i, v in enumerate(values)]}
    return sheet


def in_thousands(sheet):
    sheet = copy.deepcopy(sheet)
    sheet["document"]["unit_multiplier"]["value"] = 1000
    return sheet


def record(*constats, call_id="b9"):
    return tool_call(FINDINGS_TOOL_NAME, call_id=call_id, constats=list(constats))


def finding(kind, indicator_id=None, period=None, texte="Constat de test."):
    item = {"type": kind, "texte": texte}
    if indicator_id is not None:
        item["indicator_id"] = indicator_id
    if period is not None:
        item["period"] = period
    return item


def routed(orchestrator, specialists, **scripts):
    """Faux modèle : le prompt « avec bilan » du Bilan est aussi reconnu comme le Bilan."""
    routes = list(specialists) + [{"name": "bilan", "system_prompt": BILAN_SPEC[INDICATOR_PROMPT_KEY]}]
    return RoutedFakeLLM(routes, orchestrator, **scripts)


def analyse(sheet, bilan, *, orchestrator=None, specialists=None, **scripts):
    """Analyse complète : l'orchestrateur appelle le Bilan puis conclut (par défaut)."""
    specialists = [BILAN_SPEC] if specialists is None else specialists
    orchestrator = orchestrator or [tool_call("agent_bilan", call_id="o1", mission="Analyse le bilan"),
                                    text(FINAL_ANSWER)]
    llm = routed(orchestrator, specialists, bilan=bilan, **scripts)
    result = run_analysis("Analyse ce bilan", llm, specialists=specialists, balance_sheet=sheet)
    return result, llm


def bilan_tools(llm, index=0):
    return {schema["name"]: schema for schema in llm.calls_of("bilan")[index]["tools"] or []}


def last_bilan_results(llm):
    """Tool results of the last call of the first run (QUA-02: a retry starts without them)."""
    first_run = [c for c in llm.calls_of("bilan") if "<relance>" not in c["messages"][1]["content"]]
    return tool_results(first_run[-1])


def limit_text(indicator_id, sheet, period="n"):
    from agents.calculator_tool import indicator_limit

    return indicator_limit(REGISTRY[indicator_id].compute(sheet, period))["text"]


def limits_part(answer):
    assert LIMITS_TITLE in answer
    return answer.split(LIMITS_TITLE, 1)[1]


def anomalies(sheet, code=None, severity=None):
    return [a for a in validate(sheet)
            if (code is None or a["code"] == code) and (severity is None or a["severity"] == severity)]


# --- 1. Sans bilan normalisé : comportement actuel --------------------------------------------


def test_without_balance_sheet_the_bilan_keeps_its_prompt_and_findings_schema():
    result, llm = analyse(None, [text("b")])
    first = llm.calls_of("bilan")[0]
    assert first["messages"][0]["content"] == BILAN_SPEC["system_prompt"]
    assert bilan_tools(llm)[FINDINGS_TOOL_NAME]["parameters"] == FINDINGS_SCHEMA
    assert result.limits == []
    assert "non calculable" not in result.answer


def test_without_balance_sheet_a_finding_is_recorded_as_today():
    item = {"type": "bon", "texte": "Marge nette 1,34 %.", "source": "bilan.pdf, compte de résultat",
            "chiffre": "1,34 %", "formule": "67200/5000000*100"}
    result, _llm = analyse(None, [record(item), text("b")])
    [found] = result.findings
    assert (found.type, found.texte, found.source, found.chiffre, found.formule) == (
        "bon", item["texte"], item["source"], "1,34 %", "67200/5000000*100")
    assert (found.indicator_id, found.period, found.value, found.formula_latex) == ("", "", None, "")
    assert (list(found.inputs), list(found.assumptions)) == ([], [])


# --- 2. Avec bilan normalisé : prompt et schéma des constats ----------------------------------


def test_with_balance_sheet_the_bilan_gets_the_indicator_prompt(complete):
    _result, llm = analyse(complete, [text("b")])
    assert llm.calls_of("bilan")[0]["messages"][0]["content"] == BILAN_SPEC[INDICATOR_PROMPT_KEY]


def test_with_balance_sheet_findings_carry_only_type_text_indicator_and_period(complete):
    from agents.indicator_findings import INDICATOR_FINDINGS_SCHEMA

    _result, llm = analyse(complete, [text("b")])
    parameters = bilan_tools(llm)[FINDINGS_TOOL_NAME]["parameters"]
    assert parameters == INDICATOR_FINDINGS_SCHEMA
    item = parameters["properties"]["constats"]["items"]
    assert set(item["properties"]) == {"type", "texte", "indicator_id", "period"}
    assert item["properties"]["indicator_id"]["enum"] == list(REGISTRY)
    assert item["properties"]["period"]["enum"] == ["n", "n_minus_1"]
    assert item["additionalProperties"] is False


# --- 3. Constats remplis par le code ----------------------------------------------------------


def test_an_indicator_finding_is_filled_by_the_code(complete):
    result, _llm = analyse(complete, [record(finding("mauvais", RECEIVABLES_DAYS)), text("b")])
    [found] = result.findings
    computed = REGISTRY[RECEIVABLES_DAYS].compute(complete, "n")
    assert (found.type, found.agent, found.indicator_id, found.period) == ("mauvais", "bilan", RECEIVABLES_DAYS, "n")
    assert found.value == {"number": 79.06, "unit": "days"}
    assert found.formula_latex == computed.formula_latex
    assert list(found.inputs) == list(computed.inputs)
    assert list(found.assumptions) == list(REGISTRY[RECEIVABLES_DAYS].assumptions)
    assert found.chiffre == "79,06 jours"
    assert found.formule == "1083000/5000000*365"
    assert "bilan.pdf" in found.source
    assert "Créances clients" in found.source and "Chiffre d'affaires net" in found.source


def test_growth_finding_keeps_the_formula_read_by_the_revenue_lookup(complete):
    result, _llm = analyse(complete, [record(finding("bon", GROWTH, "n")), text("b")])
    [found] = result.findings
    assert found.chiffre == "19,05 %"
    assert found.formule == "(5000000-4200000)/4200000*100"


def test_a_previous_year_finding_uses_the_previous_year_values(complete):
    result, _llm = analyse(complete, [record(finding("bon", RECEIVABLES_DAYS, "n_minus_1")), text("b")])
    [found] = result.findings
    assert found.period == "n_minus_1"
    assert found.value == {"number": 45.87, "unit": "days"}
    assert found.formule == "527800/4200000*365"
    assert {i["period"] for i in found.inputs} == {"n_minus_1"}


def test_in_thousands_the_formula_uses_currency_units_and_inputs_stay_as_printed(complete):
    sheet = in_thousands(complete)
    result, _llm = analyse(sheet, [record(finding("mauvais", RECEIVABLES_DAYS)), text("b")])
    [found] = result.findings
    assert found.chiffre == "79,06 jours"
    assert found.formule == "1083000000/5000000000*365"
    assert [i["value"] for i in found.inputs] == [1083000, 5000000]


def test_an_action_targets_an_indicator_without_a_structured_value(complete):
    result, _llm = analyse(complete, [record(finding("mauvais", RECEIVABLES_DAYS),
                                             finding("action", RECEIVABLES_DAYS, texte="Relancer les clients.")),
                                      text("b")])
    bad, action = result.findings
    assert action.type == "action"
    assert action.indicator_id == RECEIVABLES_DAYS
    assert (action.value, action.formula_latex, list(action.inputs), list(action.assumptions)) == (None, "", [], [])
    assert (action.chiffre, action.formule, action.source) == (bad.chiffre, bad.formule, bad.source)


def test_an_action_without_indicator_gets_a_source_from_the_code(complete):
    result, _llm = analyse(complete, [record(finding("action", texte="Revoir la politique de crédit.")), text("b")])
    [action] = result.findings
    assert (action.indicator_id, action.chiffre, action.formule, action.value) == ("", "", "", None)
    assert "bilan.pdf" in action.source


@pytest.mark.parametrize(("value", "expected"), [
    ({"number": 19.05, "unit": "percent"}, "19,05 %"),
    ({"number": 1234.5, "unit": "percent"}, "1 234,50 %"),
    ({"number": 79.06, "unit": "days"}, "79,06 jours"),
    ({"number": 1.5, "unit": "ratio"}, "1,50"),
    ({"number": 0.22, "unit": "ratio"}, "0,22"),
    ({"number": 521200.0, "unit": "EUR"}, "521 200 EUR"),
    ({"number": -27000.5, "unit": "EUR"}, "-27 000,50 EUR"),
])
def test_the_figure_is_formatted_in_french_by_the_code(value, expected):
    from agents.indicator_findings import format_chiffre

    assert format_chiffre(value) == expected


def test_the_model_cannot_send_its_own_figure_formula_or_source(complete):
    item = {**finding("bon", NET_MARGIN), "chiffre": "99 %", "formule": "1/1*100", "source": "inventée"}
    result, llm = analyse(complete, [record(item), text("b")])
    assert result.findings == []
    error = last_bilan_results(llm)[0]["erreur"]
    assert "champ non prévu" in error


def test_a_good_or_bad_finding_needs_an_indicator(complete):
    result, llm = analyse(complete, [record(finding("bon")), text("b")])
    assert result.findings == []
    assert "indicator_id" in last_bilan_results(llm)[0]["erreur"]


def test_an_unknown_indicator_is_refused_by_the_schema(complete):
    result, llm = analyse(complete, [record(finding("bon", "profitability.return_on_equity_pct")), text("b")])
    assert result.findings == []
    assert "non autorisée" in last_bilan_results(llm)[0]["erreur"]


def test_a_not_computable_indicator_is_refused_and_nothing_of_the_call_is_recorded(complete):
    sheet = missing(complete, "income_statement.net_income", "n")
    result, llm = analyse(sheet, [
        record(finding("bon", GROWTH), finding("mauvais", NET_MARGIN), call_id="b1"),
        record(finding("bon", GROWTH), call_id="b2"),
        text("b"),
    ])
    refusal = tool_results(llm.calls_of("bilan")[1])[0]["erreur"]
    assert "non calculable" in refusal and NET_MARGIN in refusal
    assert [f.indicator_id for f in result.findings] == [GROWTH]


# --- 4. Données manquantes ou ambiguës : limite, jamais un chiffre ----------------------------


def test_a_missing_value_gives_an_indicator_not_computable_limit(complete):
    sheet = missing(complete, "income_statement.net_income", "n")
    result, _llm = analyse(sheet, [record(finding("bon", GROWTH)), text("b")])
    expected = limit_text(NET_MARGIN, sheet)
    assert expected in limits_part(result.answer)
    structured = [limit for limit in result.limits if limit["indicator_id"] == NET_MARGIN]
    assert structured and all(limit["code"] == "indicator_not_computable" for limit in structured)
    assert "income_statement.net_income" in structured[0]["fields"]
    assert all(f.indicator_id != NET_MARGIN for f in result.findings)


def test_an_ambiguous_value_gives_limits_for_every_indicator_reading_it(complete):
    sheet = ambiguous(complete, "balance_sheet.liabilities.bank_loans", "n", [150000, 394500])
    result, _llm = analyse(sheet, [text("b")])
    section = limits_part(result.answer)
    assert limit_text(DEBT_TO_EQUITY, sheet) in section
    assert limit_text(WORKING_CAPITAL, sheet) in section
    assert {DEBT_TO_EQUITY, WORKING_CAPITAL} <= {limit["indicator_id"] for limit in result.limits}


def test_a_missing_previous_year_value_gives_a_previous_year_limit(complete):
    sheet = missing(complete, "income_statement.revenue", "n_minus_1")
    result, _llm = analyse(sheet, [text("b")])
    section = limits_part(result.answer)
    assert limit_text(NET_MARGIN, sheet, "n_minus_1") in section
    assert limit_text(GROWTH, sheet, "n") in section


def test_a_complete_balance_sheet_gives_no_indicator_limit(complete):
    result, _llm = analyse(complete, [record(finding("bon", GROWTH)), text("b")])
    assert result.limits == []
    assert "non calculable" not in result.answer
    assert "Croissance du chiffre d'affaires (N-1)" not in result.answer   # pas de N-2 : jamais une limite


def test_no_indicator_limit_when_the_bilan_is_not_called(complete):
    sheet = missing(complete, "income_statement.net_income", "n")
    result, _llm = analyse(sheet, [text("b")], orchestrator=[text("Réponse directe.")])
    assert result.limits == []
    assert "non calculable" not in result.answer


def test_the_analysis_never_modifies_the_balance_sheet(complete):
    sheet = changed(missing(complete, "income_statement.net_income", "n"), "balance_sheet.assets.cash", "n", 12100)
    before = copy.deepcopy(sheet)
    analyse(sheet, [record(finding("bon", GROWTH)), text("b")])
    assert sheet == before


# --- 5. Aucun indicateur calculable : fin normale ---------------------------------------------


def test_unit_not_reported_gives_one_sentence_instead_of_one_per_indicator(partial):
    from agents.limits import INDICATORS_UNIT_LINE

    result, _llm = analyse(partial, [text("Aucun indicateur calculable.")])
    section = limits_part(result.answer)
    assert section.count(INDICATORS_UNIT_LINE) == 1
    assert limit_text(NET_MARGIN, partial) not in section
    assert set(REGISTRY) <= {limit["indicator_id"] for limit in result.limits}


def test_without_any_computable_indicator_the_bilan_has_no_findings_tool_and_is_told_why(partial):
    from agents.orchestrator import NO_INDICATOR_NOTICE

    result, llm = analyse(partial, [text("Aucun indicateur calculable.")])
    assert FINDINGS_TOOL_NAME not in bilan_tools(llm)
    assert NO_INDICATOR_NOTICE in llm.calls_of("bilan")[0]["messages"][1]["content"]
    assert result.incomplete is False
    assert INCOMPLETE_LINE not in result.answer
    assert "Agents appelés sans constat enregistré : bilan" not in result.answer


def test_without_any_computable_indicator_the_analysis_ends_without_a_refusal_loop(partial):
    result, llm = analyse(partial, [
        tool_call("calculer", call_id="b1", indicator_id=NET_MARGIN),
        record(finding("bon", NET_MARGIN), call_id="b2"),
        text("Aucun indicateur calculable."),
    ])
    assert tool_results(llm.calls_of("bilan")[1])[0]["statut"] == "non calculable"
    assert len(llm.calls_of("bilan")) == 3
    assert result.incomplete is False
    assert result.findings == []
    assert result.error_code == ""


def test_a_refused_finding_does_not_loop_until_the_maximum_of_turns(complete):
    sheet = missing(complete, "income_statement.net_income", "n")
    result, llm = analyse(sheet, [
        record(finding("bon", NET_MARGIN), call_id="b1"),
        text("Marge nette non calculable."),
    ])
    assert len(llm.calls_of("bilan")) == 3   # QUA-02: one retry, still no loop
    assert result.incomplete is True
    assert partial_agent_line("bilan", (FINDINGS_MISSING,), REASON_NO_RECORD, retried=True) in result.answer


# --- 6. Validation du bilan (DAT-02) ----------------------------------------------------------


def test_an_error_inconsistency_is_written_in_the_limits(complete):
    from agents.limits import INCONSISTENCY_PREFIX

    sheet = changed(complete, "balance_sheet.assets.cash", "n", 12100)
    [error] = anomalies(sheet, severity="error")
    result, _llm = analyse(sheet, [text("b")])
    assert f"{INCONSISTENCY_PREFIX}{error['message']}" in limits_part(result.answer)


def test_indicators_reading_a_field_of_a_wrong_identity_are_blocked(complete):
    sheet = changed(complete, "balance_sheet.assets.cash", "n", 12100)
    result, llm = analyse(sheet, [
        tool_call("calculer", call_id="b1", indicator_id=CURRENT_RATIO),
        record(finding("bon", NET_MARGIN), finding("bon", EQUITY_RATIO), call_id="b2"),
        text("b"),
    ])
    calculer = tool_results(llm.calls_of("bilan")[1])[0]
    assert calculer["statut"] == "non calculable"
    blocked = {limit["indicator_id"]: limit["text"] for limit in result.limits
               if limit["code"] == "indicator_not_computable"}
    for indicator_id in (CURRENT_RATIO, RECEIVABLES_DAYS):     # lisent l'actif circulant ou ses termes
        assert "incohérence" in blocked[indicator_id]
        assert blocked[indicator_id] in limits_part(result.answer)
    assert EQUITY_RATIO not in blocked
    assert [f.indicator_id for f in result.findings] == [NET_MARGIN, EQUITY_RATIO]


def test_a_blocked_indicator_cannot_be_recorded(complete):
    sheet = changed(complete, "balance_sheet.assets.cash", "n", 12100)
    result, llm = analyse(sheet, [record(finding("bon", CURRENT_RATIO)), text("b")])
    assert result.findings == []
    assert CURRENT_RATIO in last_bilan_results(llm)[0]["erreur"]


def test_a_non_finite_amount_blocks_the_indicators_reading_it(complete):
    from agents.limits import INCONSISTENCY_PREFIX

    sheet = changed(complete, "balance_sheet.assets.cash", "n", math.nan)
    result, _llm = analyse(sheet, [text("b")])
    [non_finite] = anomalies(sheet, code="NON_FINITE_AMOUNT")
    section = limits_part(result.answer)
    assert f"{INCONSISTENCY_PREFIX}{non_finite['message']}" in section
    blocked = {limit["indicator_id"]: limit["text"] for limit in result.limits
               if limit["code"] == "indicator_not_computable"}
    assert "incohérence" in blocked[CURRENT_RATIO]


def test_a_net_income_warning_is_written_without_blocking(complete):
    from agents.limits import CHECK_WARNING_PREFIX

    sheet = changed(complete, "income_statement.income_tax", "n", 22000)
    [warning] = anomalies(sheet, severity="warning")
    result, _llm = analyse(sheet, [record(finding("bon", NET_MARGIN)), text("b")])
    assert f"{CHECK_WARNING_PREFIX}{warning['message']}" in limits_part(result.answer)
    assert [f.indicator_id for f in result.findings] == [NET_MARGIN]
    assert result.limits == []


def test_inconsistency_sentences_are_capped(complete):
    from agents.limits import (
        INCONSISTENCY_PREFIX,
        MAX_INCONSISTENCY_LINES,
        more_inconsistencies_line,
    )

    sheet = complete
    for path in ("balance_sheet.assets.intangible_assets", "balance_sheet.assets.inventories",
                 "balance_sheet.assets.cash", "balance_sheet.equity.share_capital",
                 "balance_sheet.liabilities.trade_payables", "income_statement.revenue",
                 "income_statement.personnel_costs"):
        sheet = changed(sheet, path, "n", -1)
    errors = anomalies(sheet, severity="error")
    assert len(errors) > MAX_INCONSISTENCY_LINES
    result, _llm = analyse(sheet, [text("b")])
    section = limits_part(result.answer)
    assert section.count(INCONSISTENCY_PREFIX) == MAX_INCONSISTENCY_LINES
    assert more_inconsistencies_line(len(errors) - MAX_INCONSISTENCY_LINES) in section


def test_inconsistencies_are_written_even_when_the_bilan_is_not_called(complete):
    from agents.limits import INCONSISTENCY_PREFIX

    sheet = changed(complete, "balance_sheet.assets.cash", "n", 12100)
    result, _llm = analyse(sheet, [text("b")], orchestrator=[text("Réponse directe.")])
    assert INCONSISTENCY_PREFIX in limits_part(result.answer)


def test_a_balance_sheet_with_an_invalid_schema_is_not_used(complete):
    from agents.limits import BALANCE_SHEET_INVALID_LINE

    sheet = copy.deepcopy(complete)
    sheet["balance_sheet"]["assets"]["cash_and_equivalents"] = sheet["balance_sheet"]["assets"].pop("cash")
    result, llm = analyse(sheet, [text("b")])
    first = llm.calls_of("bilan")[0]
    assert first["messages"][0]["content"] == BILAN_SPEC["system_prompt"]
    assert "indicator_id" not in bilan_tools(llm)["calculer"]["parameters"]["properties"]
    assert bilan_tools(llm)[FINDINGS_TOOL_NAME]["parameters"] == FINDINGS_SCHEMA
    assert BALANCE_SHEET_INVALID_LINE in limits_part(result.answer)
    assert result.limits == []


# --- 7. Format v1 inchangé : écran, rapport, fichier enregistré -------------------------------


def test_the_screen_json_keeps_the_v1_finding_keys(complete):
    from api import result_json

    result, _llm = analyse(complete, [record(finding("mauvais", RECEIVABLES_DAYS)), text("b")])
    groups = result_json(result)["groups"]
    [row] = [row for group in groups for row in group["findings"]]
    assert set(row) == V1_JSON_KEYS
    assert (row["chiffre"], row["formule"]) == ("79,06 jours", "1083000/5000000*365")


def test_the_report_shows_the_figure_and_formula_of_the_code(complete):
    from agents.report import build_report_markdown

    result, _llm = analyse(complete, [record(finding("mauvais", RECEIVABLES_DAYS)), text("b")])
    report = build_report_markdown(result)
    assert "Chiffre : 79,06 jours." in report
    assert "Formule : 1083000/5000000*365." in report


def test_the_saved_file_keeps_only_the_v1_finding_fields(complete):
    result, _llm = analyse(complete, [record(finding("mauvais", RECEIVABLES_DAYS)), text("b")])
    data = json.loads(dumps_analysis(result))
    assert [set(item) for item in data["findings"]] == [V1_FINDING_KEYS]
    [loaded] = loads_analysis(json.dumps(data)).findings
    [found] = result.findings
    assert (loaded.type, loaded.texte, loaded.source, loaded.chiffre, loaded.formule) == (
        found.type, found.texte, found.source, found.chiffre, found.formule)


# --- 8. CA N du Benchmark lu dans le bilan normalisé ------------------------------------------


@pytest.mark.parametrize(("prepare", "expected"), [
    (lambda s: s, "5000000"),
    (in_thousands, "5000000000"),
    (lambda s: changed(s, "income_statement.revenue", "n", 5000000.5), "5000000.5"),
    (lambda s: missing(s, "income_statement.revenue", "n"), None),
    (lambda s: ambiguous(s, "income_statement.revenue", "n", [5000000, 5100000]), None),
])
def test_revenue_n_is_read_from_the_balance_sheet(complete, prepare, expected):
    from agents.revenue import revenue_from_balance_sheet

    assert revenue_from_balance_sheet(prepare(complete)) == expected


def test_revenue_n_needs_a_reported_unit_multiplier(partial):
    from agents.revenue import revenue_from_balance_sheet

    assert revenue_from_balance_sheet(partial) is None


def benchmark_spec():
    return {**spec("benchmark"), "ca_n_requis": True}


def run_with_benchmark(sheet, bilan):
    specialists = [BILAN_SPEC, benchmark_spec()]
    orchestrator = [tool_call("agent_bilan", call_id="o1", mission="Analyse le bilan"),
                    tool_call("agent_benchmark", call_id="o2", mission="Compare au secteur"),
                    text("Synthèse.")]
    return analyse(sheet, bilan, orchestrator=orchestrator, specialists=specialists,
                   benchmark=[text("Comparaison faite.")])


def benchmark_task(llm):
    return llm.calls_of("benchmark")[0]["messages"][1]["content"]


def test_benchmark_gets_the_revenue_of_the_balance_sheet_without_any_revenue_finding(complete):
    _result, llm = run_with_benchmark(complete, [record(finding("bon", NET_MARGIN)), text("b")])
    assert revenue_notice("5000000") in benchmark_task(llm)


def test_benchmark_gets_the_revenue_when_the_bilan_records_nothing(complete):
    _result, llm = run_with_benchmark(complete, [text("b")])
    assert revenue_notice("5000000") in benchmark_task(llm)


def test_benchmark_gets_the_revenue_in_currency_units_when_the_sheet_is_in_thousands(complete):
    _result, llm = run_with_benchmark(in_thousands(complete), [record(finding("bon", NET_MARGIN)), text("b")])
    assert revenue_notice("5000000000") in benchmark_task(llm)


def test_benchmark_gets_no_revenue_when_the_balance_sheet_has_none(complete):
    sheet = missing(complete, "income_statement.revenue", "n")
    result, llm = run_with_benchmark(sheet, [text("b")])
    assert revenue_notice(None) in benchmark_task(llm)
    assert REVENUE_MISSING_LINE in limits_part(result.answer)


def test_benchmark_never_reads_the_revenue_from_a_formula_when_a_sheet_is_given(complete):
    """Avec bilan, seul le bilan fait foi : un constat d'action sans valeur n'y change rien."""
    sheet = missing(complete, "income_statement.revenue", "n")
    _result, llm = run_with_benchmark(sheet, [record(finding("action", texte="Vérifier le CA.")), text("b")])
    task = benchmark_task(llm)
    assert revenue_notice(None) in task
    assert not re.search(r"<ca_n_bilan>\n[0-9]", task)
