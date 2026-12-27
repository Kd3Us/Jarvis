"""DAT-05 : la calculatrice du Bilan s'appuie sur la bibliothèque d'indicateurs (DAT-04).

Avec un bilan normalisé CTR-01 fourni à l'analyse (``balance_sheet_available``, sur le modèle
de ``documents_available``), ``calculer(indicator_id, period)`` renvoie la valeur calculée par
le code, la formule chiffrée, la formule LaTeX et les entrées avec leurs sources ; en période n,
aussi la valeur N-1 et l'écart. Les hypothèses ne sont pas envoyées au modèle (le code les
retrouve par indicator_id). Une formule libre reste possible, marquée « adhoc ».

Sans bilan, rien ne change : même schéma, même résultat qu'avant DAT-05.
"""

from __future__ import annotations

import copy
import json
from decimal import Decimal
from pathlib import Path

import pytest
from agents.agent import Agent, RunState
from agents.calculator_tool import (
    BILAN_CALCULATOR_TOOL,
    CALCULATOR_TOOL,
    balance_sheet_available,
    indicator_limit,
)
from agents.chat import CHAT_TOOL_RESULT_CHARS
from agents.findings import Finding
from agents.loop import EVENT_ERROR, MAX_TOOL_RESULT_CHARS
from agents.orchestrator import run_analysis
from agents.revenue import find_revenue_n
from agents.specialists.bilan import SPEC as BILAN_SPEC
from agents.tools import ToolRegistry, validate_arguments
from fakes import FakeLLMProvider
from indicators import REGISTRY, compute
from jsonschema import Draft202012Validator
from providers.base import LLMResponse, ToolCall, Usage
from test_agents_orchestrator import RoutedFakeLLM, spec, text, tool_call, tool_results
from tools.calculator import Calculator

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
ANALYSIS_SCHEMA = ROOT / "docs" / "schemas" / "analysis_v2.schema.json"
CONTRACT_FILE = ROOT / "docs" / "API_CONTRACT.md"

REVENUE = "income_statement.revenue"
NET_INCOME = "income_statement.net_income"
RECEIVABLES_DAYS = "efficiency.receivables_days"
NET_MARGIN = "profitability.net_margin_pct"
GROWTH = "growth.revenue_yoy_pct"
WORKING_CAPITAL = "liquidity.working_capital"

# Plafonds mesurés et fixés par le plan DAT-05
MAX_INDICATOR_RESULT_CHARS = 2000      # plus gros résultat sur la fixture complète (≈ 1 760 mesurés)
MAX_SCHEMA_EXTRA_CHARS = 700           # schéma avec bilan − schéma d'aujourd'hui (≈ 233 tokens)
MAX_LABEL_CHARS = 60


# --- aides ------------------------------------------------------------------------------------


def load(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


@pytest.fixture
def complete() -> dict:
    return load("balance_sheet_complete")


@pytest.fixture
def partial() -> dict:
    return load("balance_sheet_partial")


def set_line(sheet: dict, path: str, period: str, entry: dict) -> dict:
    sheet = copy.deepcopy(sheet)
    node = sheet
    for key in path.split("."):
        node = node[key]
    node[period] = entry
    return sheet


def missing(sheet: dict, path: str, period: str) -> dict:
    return set_line(sheet, path, period, {"status": "missing", "value": None, "source": None,
                                          "reason": "absent du document (test)"})


def zero(sheet: dict, path: str, period: str) -> dict:
    sheet = copy.deepcopy(sheet)
    node = sheet
    for key in path.split("."):
        node = node[key]
    node[period] = {**node[period], "value": 0}
    return sheet


def run(sheet: dict | None, **arguments) -> dict:
    with balance_sheet_available(sheet):
        return BILAN_CALCULATOR_TOOL.execute(arguments)


def size(data) -> int:
    # Même sérialisation que agents.loop.serialize_result
    return len(json.dumps(data, ensure_ascii=False, default=str))


def rounded_difference(a: float, b: float) -> float:
    return float((Decimal(str(a)) - Decimal(str(b))).quantize(Decimal("0.01")))


def expected_entries(indicator_id: str, sheet: dict, period: str) -> list[list]:
    return [[i["field"], i["period"], i["value"], i["source"]["page"], i["source"]["label"]]
            for i in compute(indicator_id, sheet, period).inputs]


def all_keys(data) -> set[str]:
    if isinstance(data, dict):
        return set(data) | {k for v in data.values() for k in all_keys(v)}
    if isinstance(data, list):
        return {k for v in data for k in all_keys(v)}
    return set()


TODAY_SCHEMA = {
    "name": "calculer",
    "description": "Calcule une formule (+ - * / et parenthèses). Utilise-le pour tout calcul, "
                   "jamais de tête. Nombres sans espace ni virgule : 1850000, 58.92.",
    "parameters": {"type": "object", "properties": {"formule": {"type": "string"}},
                   "required": ["formule"], "additionalProperties": False},
}


# --- 1. Sans bilan : comportement et schéma d'aujourd'hui ---------------------------------------


@pytest.mark.unit
def test_without_balance_sheet_the_bilan_tool_sends_todays_schema():
    assert CALCULATOR_TOOL.schema() == TODAY_SCHEMA
    assert BILAN_CALCULATOR_TOOL.schema() == TODAY_SCHEMA
    with balance_sheet_available(None):
        assert BILAN_CALCULATOR_TOOL.schema() == TODAY_SCHEMA


@pytest.mark.unit
def test_without_balance_sheet_a_free_formula_gives_todays_result():
    assert run(None, formule="1 / 3") == {"formule": "1 / 3", "resultat": 0.33, "source": "outil calculer"}


@pytest.mark.unit
def test_without_balance_sheet_indicator_id_is_refused():
    problems = validate_arguments(BILAN_CALCULATOR_TOOL.schema()["parameters"], {"indicator_id": NET_MARGIN})
    assert any("champ non prévu" in p for p in problems)
    with pytest.raises(ValueError, match="bilan normalisé"):
        run(None, indicator_id=NET_MARGIN)


@pytest.mark.unit
def test_the_shared_calculator_of_the_other_agents_never_changes(complete):
    with balance_sheet_available(complete):
        assert CALCULATOR_TOOL.schema() == TODAY_SCHEMA
        assert CALCULATOR_TOOL.execute({"formule": "1 / 3"}) == {
            "formule": "1 / 3", "resultat": 0.33, "source": "outil calculer"}


@pytest.mark.unit
def test_only_the_bilan_agent_gets_the_indicator_calculator():
    names = [tool.name for tool in BILAN_SPEC["tools"]]
    assert names == ["lister_documents", "lire_document", "calculer"]
    assert BILAN_SPEC["tools"][-1] is BILAN_CALCULATOR_TOOL


# --- 2. Fourniture du bilan à l'analyse --------------------------------------------------------


@pytest.mark.unit
def test_balance_sheet_is_available_inside_the_block_only(complete):
    with balance_sheet_available(complete):
        assert "indicator_id" in BILAN_CALCULATOR_TOOL.schema()["parameters"]["properties"]
    assert BILAN_CALCULATOR_TOOL.schema() == TODAY_SCHEMA


@pytest.mark.unit
def test_balance_sheet_is_removed_even_when_the_block_fails(complete):
    with pytest.raises(RuntimeError), balance_sheet_available(complete):
        raise RuntimeError("échec pendant l'analyse")
    assert BILAN_CALCULATOR_TOOL.schema() == TODAY_SCHEMA


# --- 3. Schéma avec bilan ----------------------------------------------------------------------


@pytest.mark.unit
def test_with_balance_sheet_the_schema_offers_the_registry_ids_and_the_free_formula(complete):
    with balance_sheet_available(complete):
        schema = BILAN_CALCULATOR_TOOL.schema()
    assert schema["name"] == "calculer"
    parameters = schema["parameters"]
    assert parameters["properties"]["indicator_id"] == {"type": "string", "enum": list(REGISTRY)}
    assert parameters["properties"]["period"] == {"type": "string", "enum": ["n", "n_minus_1"]}
    assert parameters["properties"]["formule"] == {"type": "string"}
    assert "required" not in parameters       # exactement un des deux : vérifié par execute
    assert parameters["additionalProperties"] is False


@pytest.mark.unit
def test_the_description_says_not_to_recompute_n_minus_1_and_the_gap(complete):
    with balance_sheet_available(complete):
        description = BILAN_CALCULATOR_TOOL.schema()["description"]
    assert "N-1" in description and "écart" in description
    assert "ne les recalcule pas" in description
    assert "adhoc" in description


@pytest.mark.unit
def test_the_schema_adds_a_bounded_number_of_characters(complete):
    with balance_sheet_available(complete):
        with_sheet = size({"type": "function", "function": BILAN_CALCULATOR_TOOL.schema()})
    today = size({"type": "function", "function": TODAY_SCHEMA})
    assert with_sheet - today <= MAX_SCHEMA_EXTRA_CHARS


# --- 4. Succès ---------------------------------------------------------------------------------


@pytest.mark.unit
def test_success_gives_value_formulas_inputs_n_minus_1_and_gap(complete):
    result = run(complete, indicator_id=RECEIVABLES_DAYS, period="n")
    reference = compute(RECEIVABLES_DAYS, complete, "n")
    assert result["origine"] == "indicateur"
    assert (result["indicator_id"], result["period"]) == (RECEIVABLES_DAYS, "n")
    assert (result["resultat"], result["unite"]) == (79.06, "days")
    assert result["formule"] == "1083000/5000000*365"
    assert result["formule_latex"] == reference.formula_latex
    assert result["document"] == "bilan.pdf"
    assert result["entrees"] == expected_entries(RECEIVABLES_DAYS, complete, "n")
    assert result["n_moins_1"] == {
        "resultat": 45.87,
        "formule": "527800/4200000*365",
        "entrees": expected_entries(RECEIVABLES_DAYS, complete, "n_minus_1"),
    }
    assert (result["ecart"], result["unite_ecart"]) == (33.19, "days")
    assert "outil calculer" in result["source"]


@pytest.mark.unit
def test_the_assumptions_are_not_sent_to_the_model(complete):
    for indicator_id in REGISTRY:
        assert "hypotheses" not in all_keys(run(complete, indicator_id=indicator_id))


@pytest.mark.unit
def test_period_defaults_to_n(complete):
    assert run(complete, indicator_id=NET_MARGIN) == run(complete, indicator_id=NET_MARGIN, period="n")


@pytest.mark.unit
def test_a_percentage_gap_is_in_points_from_the_rounded_values(complete):
    result = run(complete, indicator_id=NET_MARGIN)
    assert (result["resultat"], result["n_moins_1"]["resultat"]) == (1.34, 5.57)
    assert (result["ecart"], result["unite_ecart"]) == (-4.23, "points")


@pytest.mark.unit
def test_every_gap_is_the_difference_of_the_rounded_values(complete):
    for indicator_id, indicator in REGISTRY.items():
        result = run(complete, indicator_id=indicator_id)
        if "ecart" not in result:
            continue
        assert result["ecart"] == rounded_difference(result["resultat"], result["n_moins_1"]["resultat"])
        expected_unit = {"percent": "points", "currency": "EUR"}.get(indicator.unit, indicator.unit)
        assert result["unite_ecart"] == expected_unit, indicator_id


@pytest.mark.unit
def test_n_minus_1_call_gives_that_period_only(complete):
    result = run(complete, indicator_id=RECEIVABLES_DAYS, period="n_minus_1")
    assert (result["period"], result["resultat"]) == ("n_minus_1", 45.87)
    assert result["entrees"] == expected_entries(RECEIVABLES_DAYS, complete, "n_minus_1")
    assert "n_moins_1" not in result and "ecart" not in result


@pytest.mark.unit
def test_growth_says_n_minus_1_is_not_computable_with_its_reason_and_no_gap(complete):
    result = run(complete, indicator_id=GROWTH)
    assert result["resultat"] == 19.05
    assert result["n_moins_1"]["statut"] == "non calculable"
    assert "no previous year" in result["n_moins_1"]["motif"]
    assert "resultat" not in result["n_moins_1"]
    assert "ecart" not in result and "unite_ecart" not in result


@pytest.mark.unit
def test_a_missing_n_minus_1_input_gives_n_with_the_reason_and_no_gap(complete):
    sheet = missing(complete, NET_INCOME, "n_minus_1")
    result = run(sheet, indicator_id=NET_MARGIN)
    assert result["resultat"] == 1.34
    assert result["n_moins_1"] == {
        "statut": "non calculable",
        "motif": f"not computable: missing {NET_INCOME} (n_minus_1)",
    }
    assert "ecart" not in result


@pytest.mark.unit
def test_every_numeric_formula_gives_the_value_computed_by_the_code(complete):
    calculator = Calculator()
    for indicator_id in REGISTRY:
        for period in ("n", "n_minus_1"):
            result = run(complete, indicator_id=indicator_id, period=period)
            if "resultat" not in result:
                continue
            assert round(calculator.calculate(result["formule"]), 2) == result["resultat"], (indicator_id, period)
            before = result.get("n_moins_1", {})
            if "resultat" in before:
                assert round(calculator.calculate(before["formule"]), 2) == before["resultat"], indicator_id


@pytest.mark.unit
def test_numeric_formulas_use_amounts_in_currency_units(complete):
    sheet = copy.deepcopy(complete)
    sheet["document"]["unit_multiplier"]["value"] = 1000
    result = run(sheet, indicator_id=WORKING_CAPITAL)
    assert result["resultat"] == 521200000.0
    assert round(Calculator().calculate(result["formule"]), 2) == result["resultat"]
    assert result["entrees"] == expected_entries(WORKING_CAPITAL, sheet, "n")   # valeurs telles qu'imprimées


# --- 5. revenue.py lit toujours le CA N, avec ou sans bilan -------------------------------------


def bilan_finding(formule: str) -> Finding:
    return Finding(type="bon", texte="constat", source="bilan.pdf", chiffre="1", formule=formule, agent="bilan")


@pytest.mark.unit
def test_revenue_reads_the_ca_n_from_the_growth_formula_of_the_indicator(complete):
    formule = run(complete, indicator_id=GROWTH)["formule"]
    assert formule == "(5000000-4200000)/4200000*100"
    assert find_revenue_n([bilan_finding(formule)]) == "5000000"


@pytest.mark.unit
def test_revenue_reads_a_ca_n_in_euros_when_the_sheet_is_in_thousands(complete):
    sheet = copy.deepcopy(complete)
    sheet["document"]["unit_multiplier"]["value"] = 1000
    assert find_revenue_n([bilan_finding(run(sheet, indicator_id=GROWTH)["formule"])]) == "5000000000"


@pytest.mark.unit
def test_revenue_fallback_still_reads_the_ratio_formulas_of_the_indicators(complete):
    findings = [bilan_finding(run(complete, indicator_id=i)["formule"]) for i in (NET_MARGIN, RECEIVABLES_DAYS)]
    assert find_revenue_n(findings) == "5000000"


# --- 6. Non calculable : entrée manquante et cas sans champ CTR-01 en cause ---------------------


@pytest.mark.unit
def test_a_missing_input_gives_not_computable_with_its_fields_and_no_value(complete):
    result = run(missing(complete, REVENUE, "n"), indicator_id=RECEIVABLES_DAYS)
    assert result["origine"] == "indicateur"
    assert result["statut"] == "non calculable"
    assert result["motif"] == f"not computable: missing {REVENUE} (n)"
    assert result["champs"] == [REVENUE]
    assert result["formule_latex"] == REGISTRY[RECEIVABLES_DAYS].formula_latex
    assert result["consigne"]
    assert not {"resultat", "formule", "entrees", "n_moins_1", "ecart"} & set(result)


@pytest.mark.unit
def test_an_unreported_unit_multiplier_names_the_required_fields(partial):
    result = run(partial, indicator_id=NET_MARGIN)
    assert result["statut"] == "non calculable"
    assert "unit_multiplier" in result["motif"]
    assert result["champs"] == list(REGISTRY[NET_MARGIN].required_fields)


@pytest.mark.unit
def test_a_division_by_zero_names_the_required_fields(complete):
    result = run(zero(complete, REVENUE, "n"), indicator_id=NET_MARGIN)
    assert "division by zero" in result["motif"]
    assert result["champs"] == list(REGISTRY[NET_MARGIN].required_fields)


# --- 7. Limite indicator_not_computable (fonction pure, rendue par DAT-09) -----------------------


@pytest.fixture(scope="module")
def limit_validator() -> Draft202012Validator:
    schema = json.loads(ANALYSIS_SCHEMA.read_text(encoding="utf-8"))
    return Draft202012Validator({"$defs": schema["$defs"], "$ref": "#/$defs/limit"})


def assert_valid_limit(validator: Draft202012Validator, limit: dict) -> None:
    errors = [f"{list(e.absolute_path)}: {e.message}" for e in validator.iter_errors(limit)]
    assert not errors, errors


@pytest.mark.unit
def test_limit_for_a_missing_field_names_that_field(complete, limit_validator):
    limit = indicator_limit(compute(RECEIVABLES_DAYS, missing(complete, REVENUE, "n"), "n"))
    assert_valid_limit(limit_validator, limit)
    assert (limit["code"], limit["indicator_id"], limit["fields"]) == (
        "indicator_not_computable", RECEIVABLES_DAYS, [REVENUE])
    assert REGISTRY[RECEIVABLES_DAYS].name_fr in limit["text"]


@pytest.mark.unit
def test_limit_for_a_division_by_zero_names_the_required_fields(complete, limit_validator):
    limit = indicator_limit(compute(NET_MARGIN, zero(complete, REVENUE, "n"), "n"))
    assert_valid_limit(limit_validator, limit)
    assert limit["fields"] == list(REGISTRY[NET_MARGIN].required_fields)
    assert "division par zéro" in limit["text"]
    assert REGISTRY[NET_MARGIN].name_fr in limit["text"]


@pytest.mark.unit
def test_limit_for_an_unreported_unit_multiplier_says_so(partial, limit_validator):
    limit = indicator_limit(compute(WORKING_CAPITAL, partial, "n"))
    assert_valid_limit(limit_validator, limit)
    assert limit["fields"] == list(REGISTRY[WORKING_CAPITAL].required_fields)
    assert "unité des montants" in limit["text"]


@pytest.mark.unit
def test_the_tool_and_the_limit_name_the_same_fields(complete, partial):
    cases = [(missing(complete, REVENUE, "n"), RECEIVABLES_DAYS), (partial, NET_MARGIN),
             (zero(complete, REVENUE, "n"), NET_MARGIN)]
    for sheet, indicator_id in cases:
        tool_fields = run(sheet, indicator_id=indicator_id)["champs"]
        assert tool_fields == indicator_limit(compute(indicator_id, sheet, "n"))["fields"]


@pytest.mark.unit
def test_a_computed_indicator_has_no_limit(complete):
    with pytest.raises(ValueError):
        indicator_limit(compute(NET_MARGIN, complete, "n"))


@pytest.mark.contract
def test_the_contract_explains_fields_when_no_ctr01_field_is_at_fault():
    v2 = CONTRACT_FILE.read_text(encoding="utf-8").split("# Analysis contract v2 (CTR-02)", 1)[1]
    assert "required fields" in v2 and "division by zero" in v2 and "unit_multiplier" in v2


# --- 8. Identifiant inconnu et arguments invalides -----------------------------------------------


@pytest.mark.unit
def test_unknown_indicator_id_is_refused_by_the_schema(complete):
    with balance_sheet_available(complete):
        parameters = BILAN_CALCULATOR_TOOL.schema()["parameters"]
    problems = validate_arguments(parameters, {"indicator_id": "profitability.ebitda_pct"})
    assert any("non autorisée" in p for p in problems)


@pytest.mark.unit
def test_unknown_indicator_id_raises_a_readable_error_when_called_directly(complete):
    with pytest.raises(ValueError, match="profitability.ebitda_pct"):
        run(complete, indicator_id="profitability.ebitda_pct")


@pytest.mark.integration
def test_unknown_indicator_id_goes_back_to_the_model_without_crashing(complete):
    registry = ToolRegistry()
    registry.register(BILAN_CALCULATOR_TOOL)
    llm = FakeLLMProvider(replies=[
        LLMResponse(tool_calls=[ToolCall(id="1", name="calculer", arguments={"indicator_id": "x.inconnu"})],
                    usage=Usage(prompt_tokens=10, completion_tokens=5)),
        "Indicateur inconnu.",
    ])
    agent = Agent("bilan", "Tu es l'agent bilan.", registry, llm, record_findings=False)
    state = RunState()
    with balance_sheet_available(complete):
        agent.run("Calcule.", state)
    assert [step.event for step in state.trace if step.tool == "calculer"] == [EVENT_ERROR]
    tool_messages = [m["content"] for m in llm.calls[1]["messages"] if m["role"] == "tool"]
    assert "non autorisée" in tool_messages[0]


@pytest.mark.unit
def test_an_unknown_period_is_refused(complete):
    with pytest.raises(ValueError):
        run(complete, indicator_id=NET_MARGIN, period="n_minus_2")


@pytest.mark.unit
@pytest.mark.parametrize("arguments", [{}, {"indicator_id": NET_MARGIN, "formule": "1 + 1"}, {"period": "n"}])
def test_exactly_one_of_indicator_id_and_formule_is_required(complete, arguments):
    with pytest.raises(ValueError):
        run(complete, **arguments)


# --- 9. Formule libre avec bilan : origine adhoc -------------------------------------------------


@pytest.mark.unit
def test_a_free_formula_with_a_balance_sheet_is_marked_adhoc(complete):
    result = run(complete, formule="79.06 - 45.87")
    assert result["origine"] == "adhoc"
    assert (result["formule"], result["resultat"]) == ("79.06 - 45.87", 33.19)
    assert "formule libre" in result["source"]


@pytest.mark.unit
def test_the_free_formula_keeps_its_length_limit_with_a_balance_sheet(complete):
    with pytest.raises(ValueError):
        run(complete, formule="1+" * 150 + "1")


# --- 10. Tailles des résultats -------------------------------------------------------------------


@pytest.mark.unit
def test_the_largest_indicator_result_stays_under_the_measured_cap(complete):
    sizes = [size(run(complete, indicator_id=i, period=p)) for i in REGISTRY for p in ("n", "n_minus_1")]
    assert max(sizes) <= MAX_INDICATOR_RESULT_CHARS
    assert MAX_INDICATOR_RESULT_CHARS < CHAT_TOOL_RESULT_CHARS < MAX_TOOL_RESULT_CHARS


@pytest.mark.unit
def test_long_labels_and_document_names_are_cut_and_every_result_fits_a_chat_result(complete):
    sheet = copy.deepcopy(complete)
    sheet["document"]["source_file"] = "b" * 200 + ".pdf"

    def lengthen(node):
        if isinstance(node, dict):
            if isinstance(node.get("source"), dict) and "label" in node["source"]:
                node["source"]["label"] = "Libellé très long " * 12
            for value in node.values():
                lengthen(value)

    lengthen(sheet)
    for indicator_id in REGISTRY:
        for period in ("n", "n_minus_1"):
            result = run(sheet, indicator_id=indicator_id, period=period)
            assert size(result) <= CHAT_TOOL_RESULT_CHARS, (indicator_id, period)
            entries = result.get("entrees", []) + result.get("n_moins_1", {}).get("entrees", [])
            assert all(len(entry[4]) <= MAX_LABEL_CHARS for entry in entries)
            assert len(result.get("document", "")) <= 80


@pytest.mark.unit
def test_not_computable_and_adhoc_results_fit_a_chat_result(complete, partial):
    assert size(run(partial, indicator_id="efficiency.payables_days")) <= CHAT_TOOL_RESULT_CHARS
    assert size(run(complete, formule="1+" * 99 + "1")) <= CHAT_TOOL_RESULT_CHARS


# --- 11. run_analysis(balance_sheet=...) ----------------------------------------------------------


@pytest.mark.integration
def test_run_analysis_gives_the_balance_sheet_to_the_bilan_calculator_during_the_analysis(complete):
    specs = [spec("bilan", tools=[BILAN_CALCULATOR_TOOL])]
    llm = RoutedFakeLLM(specs, orchestrator=[
        tool_call("agent_bilan", call_id="o1", mission="Analyse le bilan"),
        text("fin"),
    ], bilan=[
        tool_call("calculer", call_id="b1", indicator_id=NET_MARGIN),
        text("b"),
    ])
    run_analysis("Analyse", llm, specialists=specs, balance_sheet=complete)
    first, second = llm.calls_of("bilan")[:2]
    calculer = next(s for s in first["tools"] if s["name"] == "calculer")
    assert "indicator_id" in calculer["parameters"]["properties"]
    result = tool_results(second)[0]
    assert (result["origine"], result["resultat"]) == ("indicateur", 1.34)
    assert BILAN_CALCULATOR_TOOL.schema() == TODAY_SCHEMA      # plus de bilan après l'analyse


@pytest.mark.integration
def test_run_analysis_without_balance_sheet_sends_todays_calculer_schema():
    specs = [spec("bilan", tools=[BILAN_CALCULATOR_TOOL])]
    llm = RoutedFakeLLM(specs, orchestrator=[
        tool_call("agent_bilan", call_id="o1", mission="Analyse le bilan"),
        text("fin"),
    ], bilan=[text("b")])
    run_analysis("Analyse", llm, specialists=specs)
    calculer = next(s for s in llm.calls_of("bilan")[0]["tools"] if s["name"] == "calculer")
    assert calculer == TODAY_SCHEMA
