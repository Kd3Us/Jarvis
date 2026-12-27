"""DAT-09 : la provenance des constats (CTR-02 ``origin``) est posée par le code.

``origin`` vaut ``extracted``, ``computed`` ou ``ai``. Ce n'est pas un champ : c'est une propriété
de ``Finding`` déduite de ce que le code a rempli (``value``, ``formula_latex``, ``inputs``). Le
modèle, le constructeur et le fichier enregistré ne peuvent donc jamais la fournir.

- ``computed`` : ``value`` + ``formula_latex`` + au moins une entrée (bibliothèque d'indicateurs) ;
- ``extracted`` : ``value`` + exactement une entrée, sans formule (aucun producteur avant DAT-08 / INT-01) ;
- ``ai`` : pas de valeur structurée. Le texte, ses nombres, le ``chiffre`` et la ``formule`` v1
  écrits par le modèle, une action et un calcul libre (« adhoc ») sont toujours ``ai``.

``origin`` qualifie ``value``, jamais la rédaction de ``text`` : un nombre écrit par le modèle reste
dans le texte et ne devient jamais une valeur marquée ``computed``.

Également couverts : la sérialisation partielle CTR-02 (``agents.findings_v2.findings_v2`` : id,
kind, origin et les champs déjà disponibles ; ``sources`` et ``inputs`` typés relèvent de DAT-08),
la limite ``balance_sheet_inconsistent`` rangée dans ``AnalysisResult.limits`` et la clé ``ctr02``
du fichier enregistré (les entrées v1 de ``findings`` ne changent pas). Faux modèle, aucun
réseau. Écrit avant l'implémentation (D13).
"""

import copy
import json
from pathlib import Path

import pytest
from agents.calculator_tool import checked_compute, indicator_result
from agents.findings import Finding
from agents.indicator_findings import indicator_findings_builder
from agents.limits import INCONSISTENCY_PREFIX
from agents.saved_analysis import dumps_analysis, loads_analysis
from extraction.validation import validate
from indicators import REGISTRY
from indicators.balance_sheet import PERIODS
from indicators.base import COMPUTED
from jsonschema import Draft202012Validator
from test_agents_orchestrator import text, tool_call
from test_api import client_for, no_real_client, post  # noqa: F401 - autouse fixture: no Groq client, no .env
from test_bilan_normalized import analyse, changed, finding, last_bilan_results, record
from test_saved_analysis import successful_analysis

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
SCHEMA = json.loads((ROOT / "docs" / "schemas" / "analysis_v2.schema.json").read_text(encoding="utf-8"))

COMPUTED_ORIGIN, EXTRACTED_ORIGIN, AI_ORIGIN = "computed", "extracted", "ai"
INCONSISTENT_CODE = "balance_sheet_inconsistent"
NOT_COMPUTABLE_CODE = "indicator_not_computable"
INVALID_SAVED_PREFIX = "analyse enregistrée invalide"

NET_MARGIN = "profitability.net_margin_pct"
RECEIVABLES_DAYS = "efficiency.receivables_days"
GROWTH = "growth.revenue_yoy_pct"

# Champs de la sérialisation CTR-02 : ceux de DAT-09, plus inputs, sources et text_numbers (DAT-08)
V2_FINDING_KEYS = {"id", "agent", "kind", "origin", "text", "indicator_id", "value", "formula_latex",
                   "inputs", "assumptions", "sources", "fictitious", "text_numbers"}
# DAT-08 : sources et text_numbers sont enregistrés (le registre des preuves n'existe plus au rechargement)
CTR02_FINDING_KEYS = {"indicator_id", "period", "value", "formula_latex", "inputs", "assumptions",
                      "sources", "text_numbers"}
V1_FINDING_KEYS = {"type", "texte", "source", "chiffre", "formule", "agent"}


def _partial_finding_schema() -> dict:
    """``$defs/finding`` sans l'obligation de ``inputs`` et ``sources`` (DAT-08)."""
    finding_schema = copy.deepcopy(SCHEMA["$defs"]["finding"])
    finding_schema["required"] = [k for k in finding_schema["required"] if k not in ("inputs", "sources")]
    return {"$defs": SCHEMA["$defs"], **finding_schema}


PARTIAL_FINDING = Draft202012Validator(_partial_finding_schema())
FINDING = Draft202012Validator({"$defs": SCHEMA["$defs"], "$ref": "#/$defs/finding"})
LIMIT = Draft202012Validator({"$defs": SCHEMA["$defs"], "$ref": "#/$defs/limit"})


def load(name):
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


@pytest.fixture
def sheet():
    return load("balance_sheet_complete")


def errors_of(validator, instance) -> list[str]:
    return [e.message for e in validator.iter_errors(instance)]


def built(sheet, kind, indicator_id=None, period=None, texte="Constat de test."):
    """Un constat construit par le builder du Bilan, comme après ``enregistrer_constats``."""
    [found] = indicator_findings_builder(sheet, frozenset())([finding(kind, indicator_id, period, texte)], "bilan")
    return found


def computable(sheet):
    return [(indicator_id, period) for indicator_id in REGISTRY for period in PERIODS
            if checked_compute(indicator_id, sheet, period, frozenset()).status == COMPUTED]


def v2(findings):
    from agents.findings_v2 import findings_v2

    return findings_v2(findings)


def inconsistent(sheet):
    """Trésorerie N faussée : une identité de l'actif ne tombe plus juste (anomalie « error »)."""
    return changed(sheet, "balance_sheet.assets.cash", "n", 12100)


# --- 1. Le texte et les chiffres écrits par le modèle sont toujours « ai » --------------------


@pytest.mark.integration
def test_a_figure_and_formula_written_by_the_model_are_ai():
    result, _specs = successful_analysis([])   # le Bilan, sans bilan normalisé, écrit chiffre « 4 % »
    [found] = result.findings
    assert (found.chiffre, found.formule) == ("4 %", "RN / CA")
    assert found.origin == AI_ORIGIN
    assert (found.value, found.formula_latex, list(found.inputs)) == (None, "", [])


@pytest.mark.unit
@pytest.mark.parametrize("agent", ["bilan", "interne", "benchmark", "synthese"])
def test_a_finding_full_of_numbers_from_any_agent_is_ai(agent):
    found = Finding("mauvais", "Le CA baisse de 12,4 % à 4 200 000 EUR, soit 79 jours.", "bilan.pdf",
                    chiffre="12,4 %", formule="(4200000-4795000)/4795000*100", agent=agent)
    assert found.origin == AI_ORIGIN


@pytest.mark.integration
def test_without_balance_sheet_a_finding_after_a_free_calculation_is_ai():
    result, _llm = analyse(None, [tool_call("calculer", call_id="b1", formule="800000/5000000*100"),
                                  record({"type": "bon", "texte": "Marge de 16 %.", "source": "bilan.pdf",
                                          "chiffre": "16 %", "formule": "800000/5000000*100"}),
                                  text("b")])
    [found] = result.findings
    assert found.origin == AI_ORIGIN
    assert found.value is None


@pytest.mark.integration
def test_an_adhoc_result_quoted_in_a_finding_stays_ai(sheet):
    result, llm = analyse(sheet, [
        tool_call("calculer", call_id="b1", formule="1083000/12"),
        record(finding("action", texte="Ramener les créances sous 90250 EUR par mois."), call_id="b2"),
        text("b"),
    ])
    adhoc = [r for r in last_bilan_results(llm) if isinstance(r, dict) and r.get("origine") == "adhoc"]
    assert adhoc, "le calcul libre doit être marqué adhoc"
    [found] = result.findings
    assert found.origin == AI_ORIGIN
    assert (found.value, found.formula_latex, list(found.inputs)) == (None, "", [])


@pytest.mark.integration
def test_an_adhoc_number_in_the_text_never_replaces_the_value_of_the_code(sheet):
    result, _llm = analyse(sheet, [
        tool_call("calculer", call_id="b1", formule="1/3*100"),
        record(finding("bon", NET_MARGIN, texte="La marge nette atteint 33,33 %."), call_id="b2"),
        text("b"),
    ])
    [found] = result.findings
    expected = REGISTRY[NET_MARGIN].compute(sheet, "n").value
    assert found.origin == COMPUTED_ORIGIN
    assert found.value == dict(expected)
    assert found.value["number"] != 33.33


@pytest.mark.unit
def test_an_action_targeting_an_indicator_is_ai(sheet):
    action = built(sheet, "action", RECEIVABLES_DAYS, texte="Relancer les clients.")
    assert action.indicator_id == RECEIVABLES_DAYS
    assert action.chiffre == "79,06 jours"      # affichage v1 de l'indicateur visé
    assert action.origin == AI_ORIGIN


@pytest.mark.unit
def test_an_action_without_indicator_is_ai(sheet):
    assert built(sheet, "action", texte="Revoir la politique de crédit.").origin == AI_ORIGIN


@pytest.mark.integration
@pytest.mark.parametrize("extra", [
    {"origin": "computed"},
    {"value": {"number": 99, "unit": "percent"}},
    {"inputs": []},
    {"formula_latex": "1"},
])
def test_the_model_cannot_send_origin_or_a_structured_value(sheet, extra):
    result, llm = analyse(sheet, [record({**finding("bon", NET_MARGIN), **extra}), text("b")])
    assert result.findings == []
    assert "champ non prévu" in last_bilan_results(llm)[0]["erreur"]


@pytest.mark.integration
def test_without_balance_sheet_the_model_cannot_send_origin_either():
    item = {"type": "bon", "texte": "Marge.", "source": "bilan.pdf", "origin": "computed"}
    result, llm = analyse(None, [record(item), text("b")])
    assert result.findings == []
    assert "champ non prévu" in last_bilan_results(llm)[0]["erreur"]


# --- 2. Les valeurs de la calculatrice sont toujours « computed » -----------------------------


@pytest.mark.unit
def test_every_indicator_value_of_the_calculator_is_computed(sheet):
    pairs = computable(sheet)
    assert len(pairs) >= len(REGISTRY)   # le bilan complet calcule au moins chaque indicateur en N
    for indicator_id, period in pairs:
        tool = indicator_result(indicator_id, sheet, period)
        for kind in ("bon", "mauvais"):
            found = built(sheet, kind, indicator_id, period)
            assert found.origin == COMPUTED_ORIGIN, (indicator_id, period)
            assert found.value == {"number": tool["resultat"], "unit": tool["unite"]}, (indicator_id, period)
            assert found.formula_latex == tool["formule_latex"]


@pytest.mark.unit
def test_a_number_in_the_text_never_changes_the_computed_value(sheet):
    found = built(sheet, "mauvais", RECEIVABLES_DAYS, texte="Les créances représentent 99 jours de CA.")
    assert found.origin == COMPUTED_ORIGIN
    assert found.value == {"number": 79.06, "unit": "days"}
    assert found.texte == "Les créances représentent 99 jours de CA."   # le texte n'est ni corrigé ni vérifié


@pytest.mark.integration
def test_a_recorded_indicator_finding_is_computed_end_to_end(sheet):
    result, _llm = analyse(sheet, [record(finding("mauvais", RECEIVABLES_DAYS), finding("bon", GROWTH)), text("b")])
    assert [f.origin for f in result.findings] == [COMPUTED_ORIGIN, COMPUTED_ORIGIN]


# --- 3. origin n'est jamais un champ ; combinaisons incohérentes refusées ---------------------


@pytest.mark.unit
def test_origin_cannot_be_given_to_the_constructor():
    with pytest.raises(TypeError):
        Finding("bon", "t", "s", origin="computed")


@pytest.mark.unit
def test_origin_cannot_be_assigned(sheet):
    found = built(sheet, "bon", NET_MARGIN)
    with pytest.raises(AttributeError):
        found.origin = AI_ORIGIN


@pytest.mark.unit
def test_origin_follows_the_fields_filled_by_the_code(sheet):
    computed = built(sheet, "bon", NET_MARGIN)
    [one_input] = [i for i in computed.inputs if i["field"] == "income_statement.net_income"]
    extracted = Finding("bon", "Résultat net.", "bilan.pdf", indicator_id="income_statement.net_income",
                        period="n", value={"number": one_input["value"], "unit": "EUR"}, inputs=[one_input])
    assert (computed.origin, extracted.origin) == (COMPUTED_ORIGIN, EXTRACTED_ORIGIN)


def _computed_fields(sheet) -> dict:
    found = built(sheet, "bon", NET_MARGIN)
    return {"indicator_id": found.indicator_id, "period": found.period, "value": found.value,
            "formula_latex": found.formula_latex, "inputs": found.inputs, "assumptions": found.assumptions}


@pytest.mark.unit
@pytest.mark.parametrize(("kind", "change"), [
    ("action", {}),                                                    # une action n'a pas de valeur
    ("bon", {"inputs": []}),                                           # valeur sans entrée
    ("bon", {"indicator_id": ""}),                                     # valeur sans indicateur
    ("bon", {"value": {"number": "6.5", "unit": "percent"}}),          # nombre en texte
    ("bon", {"value": {"number": 6.5}}),                               # unité absente
    ("bon", {"value": {"number": float("nan"), "unit": "percent"}}),   # nombre non fini
    ("bon", {"value": None}),                                          # formule et entrées sans valeur
    ("bon", {"value": None, "formula_latex": ""}),                     # entrées sans valeur
    ("bon", {"value": None, "inputs": []}),                            # formule sans valeur
])
def test_an_inconsistent_combination_of_ctr02_fields_is_refused(sheet, kind, change):
    with pytest.raises(ValueError):
        Finding(kind, "t", "s", **{**_computed_fields(sheet), **change})


# --- 4. Sérialisation CTR-02 partielle ---------------------------------------------------------


@pytest.mark.integration
def test_findings_are_serialized_with_id_kind_and_origin(sheet):
    result, _llm = analyse(sheet, [record(finding("mauvais", RECEIVABLES_DAYS),
                                          finding("bon", GROWTH, texte="Le CA progresse de 19 %."),
                                          finding("action", RECEIVABLES_DAYS, texte="Relancer les clients."),
                                          finding("action", texte="Revoir les conditions.")),
                                   text("b")])
    items = v2(result.findings)
    assert [i["id"] for i in items] == ["F1", "F2", "F3", "F4"]
    assert [i["kind"] for i in items] == ["bad", "good", "action", "action"]
    assert [i["origin"] for i in items] == [COMPUTED_ORIGIN, COMPUTED_ORIGIN, AI_ORIGIN, AI_ORIGIN]
    assert [i["indicator_id"] for i in items] == [RECEIVABLES_DAYS, GROWTH, RECEIVABLES_DAYS, None]
    for item, found in zip(items, result.findings, strict=True):
        assert set(item) == V2_FINDING_KEYS
        assert errors_of(FINDING, item) == [], item
        assert (item["agent"], item["text"], item["fictitious"]) == (found.agent, found.texte, False)
    bad, growth, action, free = items
    assert bad["value"] == {"number": 79.06, "unit": "days"}
    assert bad["formula_latex"] == result.findings[0].formula_latex
    assert bad["assumptions"] == list(REGISTRY[RECEIVABLES_DAYS].assumptions)
    assert growth["text"] == "Le CA progresse de 19 %."          # le texte du modèle, tel quel
    assert growth["value"] == {"number": 19.05, "unit": "percent"}
    for item in (action, free):
        assert (item["value"], item["formula_latex"], item["assumptions"]) == (None, None, [])


@pytest.mark.unit
def test_findings_without_balance_sheet_serialize_as_ai():
    findings = [Finding("bon", "CA en hausse de 19 %.", "bilan.pdf", chiffre="19 %", agent="bilan"),
                Finding("mauvais", "Client concentré.", "DONNÉES FICTIVES (démo, pas l'entreprise analysée) — crm.csv",
                        agent="interne")]
    items = v2(findings)
    assert [(i["id"], i["kind"], i["origin"]) for i in items] == [("F1", "good", AI_ORIGIN), ("F2", "bad", AI_ORIGIN)]
    assert [(i["value"], i["indicator_id"], i["formula_latex"]) for i in items] == [(None, None, None)] * 2
    assert [i["fictitious"] for i in items] == [False, True]
    for item in items:
        assert errors_of(PARTIAL_FINDING, item) == [], item


@pytest.mark.unit
def test_no_findings_serialize_as_an_empty_list():
    assert v2([]) == []


@pytest.mark.integration
def test_the_screen_and_the_report_keep_the_v1_format(sheet):
    from agents.report import build_report_markdown
    from api import result_json

    result, _llm = analyse(sheet, [record(finding("mauvais", RECEIVABLES_DAYS)), text("b")])
    view = result_json(result)
    assert "findings" not in view and "contract_version" not in view
    [row] = [row for group in view["groups"] for row in group["findings"]]
    assert set(row) == {"texte", "source", "source_affichee", "chiffre", "formule", "agent", "fictive", "indicator_id"}
    assert "origin" not in build_report_markdown(result)


# --- 5. Limite balance_sheet_inconsistent ------------------------------------------------------


@pytest.mark.contract
def test_the_schema_has_the_inconsistency_limit_code():
    assert INCONSISTENT_CODE in SCHEMA["$defs"]["limit"]["properties"]["code"]["enum"]


@pytest.mark.contract
def test_the_contract_documents_the_inconsistency_limit_code():
    contract = (ROOT / "docs" / "API_CONTRACT.md").read_text(encoding="utf-8")
    v2_part = contract.split("# Analysis contract v2 (CTR-02)", 1)[1]
    assert f"`{INCONSISTENT_CODE}`" in v2_part


@pytest.mark.integration
def test_an_error_inconsistency_gives_a_structured_limit(sheet):
    sheet = inconsistent(sheet)
    errors = [a for a in validate(sheet) if a["severity"] == "error"]
    assert errors
    result, _llm = analyse(sheet, [text("b")])
    limits = [lim for lim in result.limits if lim["code"] == INCONSISTENT_CODE]
    assert [lim["text"] for lim in limits] == [INCONSISTENCY_PREFIX + a["message"] for a in errors]
    for limit, anomaly in zip(limits, errors, strict=True):
        assert anomaly["field"] in limit["fields"]
        assert limit["text"] in result.answer             # la même phrase que dans « Limites »
        assert errors_of(LIMIT, limit) == [], limit


@pytest.mark.integration
def test_inconsistency_limits_come_before_the_indicator_limits(sheet):
    result, _llm = analyse(inconsistent(sheet), [text("b")])
    codes = [lim["code"] for lim in result.limits]
    assert INCONSISTENT_CODE in codes and NOT_COMPUTABLE_CODE in codes
    assert codes == sorted(codes, key=lambda code: code != INCONSISTENT_CODE)
    for limit in result.limits:
        assert errors_of(LIMIT, limit) == [], limit


@pytest.mark.integration
def test_every_inconsistency_gets_a_structured_limit_without_the_prose_cap(sheet):
    from agents.limits import MAX_INCONSISTENCY_LINES

    for path in ("balance_sheet.assets.intangible_assets", "balance_sheet.assets.inventories",
                 "balance_sheet.assets.cash", "balance_sheet.equity.share_capital",
                 "balance_sheet.liabilities.trade_payables", "income_statement.revenue",
                 "income_statement.personnel_costs"):
        sheet = changed(sheet, path, "n", -1)
    errors = [a for a in validate(sheet) if a["severity"] == "error"]
    assert len(errors) > MAX_INCONSISTENCY_LINES
    result, _llm = analyse(sheet, [text("b")])
    assert len([lim for lim in result.limits if lim["code"] == INCONSISTENT_CODE]) == len(errors)


@pytest.mark.integration
def test_inconsistency_limits_exist_even_when_the_bilan_is_not_called(sheet):
    result, _llm = analyse(inconsistent(sheet), [text("b")], orchestrator=[text("Réponse directe.")])
    assert [lim["code"] for lim in result.limits] and all(
        lim["code"] == INCONSISTENT_CODE for lim in result.limits)


@pytest.mark.integration
def test_a_warning_alone_gives_no_inconsistency_limit(sheet):
    sheet = changed(sheet, "income_statement.income_tax", "n", 22000)
    assert [a for a in validate(sheet) if a["severity"] == "warning"]
    result, _llm = analyse(sheet, [text("b")])
    assert result.limits == []


# --- 6. Fichier enregistré : clé ctr02, rechargement, fichier forgé ---------------------------


def _saved(sheet, *constats):
    result, _llm = analyse(sheet, [record(*constats), text("b")])
    return result, json.loads(dumps_analysis(result))


@pytest.fixture
def saved(sheet):
    """Analyse sur un bilan incohérent : constats computed et ai, limites des deux codes."""
    return _saved(inconsistent(sheet), finding("bon", NET_MARGIN), finding("bon", "solvency.equity_ratio_pct"),
                  finding("action", NET_MARGIN, texte="Suivre la marge."), finding("action", texte="Agir."))


@pytest.mark.integration
def test_the_saved_file_has_a_ctr02_block_next_to_unchanged_v1_findings(saved):
    result, data = saved
    assert [set(item) for item in data["findings"]] == [V1_FINDING_KEYS] * len(result.findings)
    assert data["version"] == 1
    assert set(data["ctr02"]) == {"findings", "limits"}
    assert [set(item) for item in data["ctr02"]["findings"]] == [CTR02_FINDING_KEYS] * len(result.findings)
    assert all("origin" not in item for item in data["ctr02"]["findings"])   # jamais écrit : déduit au chargement
    assert data["ctr02"]["limits"] == result.limits


@pytest.mark.integration
def test_a_reloaded_analysis_keeps_its_ctr02_fields_origins_ids_and_limits(saved):
    result, data = saved
    loaded = loads_analysis(json.dumps(data))
    assert loaded.findings == result.findings
    assert [f.origin for f in loaded.findings] == [COMPUTED_ORIGIN, COMPUTED_ORIGIN, AI_ORIGIN, AI_ORIGIN]
    assert v2(loaded.findings) == v2(result.findings)
    assert loaded.limits == result.limits


@pytest.mark.integration
def test_a_reloaded_analysis_saved_again_gives_the_same_ctr02_block(saved):
    _result, data = saved
    again = json.loads(dumps_analysis(loads_analysis(json.dumps(data))))
    assert again["ctr02"] == data["ctr02"]


@pytest.mark.integration
def test_a_file_saved_before_dat09_loads_with_every_finding_ai(saved):
    result, data = saved
    del data["ctr02"]
    loaded = loads_analysis(json.dumps(data))
    assert [f.origin for f in loaded.findings] == [AI_ORIGIN] * len(result.findings)
    assert [f.chiffre for f in loaded.findings] == [f.chiffre for f in result.findings]   # affichage v1 gardé
    assert loaded.limits == []


@pytest.mark.integration
def test_an_analysis_without_balance_sheet_round_trips_as_ai():
    result, _specs = successful_analysis([])
    data = json.loads(dumps_analysis(result))
    loaded = loads_analysis(json.dumps(data))
    assert [f.origin for f in loaded.findings] == [AI_ORIGIN]
    assert loaded.findings == result.findings


# Corruptions du bloc ctr02 : chacune doit donner le message propre d'un fichier invalide


def _set(path_and_value):
    def corrupt(data):
        *keys, last = path_and_value[0]
        target = data
        for key in keys:
            target = target[key]
        target[last] = path_and_value[1]
    return corrupt


def _first_finding(**changes):
    def corrupt(data):
        data["ctr02"]["findings"][0].update(changes)
    return corrupt


def _value_on_the_action(data):
    data["ctr02"]["findings"][2] = copy.deepcopy(data["ctr02"]["findings"][0])   # F3 est une action


def _one_ctr02_finding_less(data):
    data["ctr02"]["findings"].pop()


def _drop_key(data):
    del data["ctr02"]["findings"][0]["inputs"]


CORRUPT_CTR02 = {
    "ctr02_not_an_object": _set((["ctr02"], "computed")),
    "findings_not_a_list": _set((["ctr02", "findings"], {"F1": {}})),
    "limits_not_a_list": _set((["ctr02", "limits"], "aucune")),
    "finding_not_an_object": _set((["ctr02", "findings", 0], ["computed"])),
    "fewer_ctr02_findings_than_v1_findings": _one_ctr02_finding_less,
    "forged_origin": _first_finding(origin="computed"),
    "unknown_key": _first_finding(chiffre="99 %"),
    "missing_key": _drop_key,
    "value_on_an_action": _value_on_the_action,
    "value_without_inputs": _first_finding(inputs=[]),
    "number_as_text": _first_finding(value={"number": "6.5", "unit": "percent"}),
    "inputs_not_a_list": _first_finding(inputs="bilan.pdf"),
    "limit_without_code": _set((["ctr02", "limits", 0], {"text": "Limite."})),
    "limit_with_unknown_code": _set((["ctr02", "limits", 0], {"code": "autre", "text": "Limite."})),
    "limit_with_blank_text": _set((["ctr02", "limits", 0], {"code": INCONSISTENT_CODE, "text": "  "})),
}


def _today_invalid_file(data):
    """Fichier invalide déjà refusé avant DAT-09 : un constat v1 sans texte."""
    del data["findings"][0]["texte"]


@pytest.mark.integration
def test_reference_a_file_invalid_today_gives_the_invalid_saved_message(saved):
    _result, data = saved
    _today_invalid_file(data)
    with pytest.raises(ValueError, match=f"^{INVALID_SAVED_PREFIX} : "):
        loads_analysis(json.dumps(data))


@pytest.mark.integration
@pytest.mark.parametrize("name", list(CORRUPT_CTR02))
def test_an_inconsistent_ctr02_block_gives_the_invalid_saved_message(saved, name):
    _result, data = saved
    CORRUPT_CTR02[name](data)
    with pytest.raises(ValueError, match=f"^{INVALID_SAVED_PREFIX} : "):
        loads_analysis(json.dumps(data, allow_nan=False))


@pytest.mark.contract
@pytest.mark.parametrize("name", ["reference_today", *CORRUPT_CTR02])
def test_the_api_refuses_an_inconsistent_ctr02_block_like_an_invalid_file(saved, name):
    _result, data = saved
    (_today_invalid_file if name == "reference_today" else CORRUPT_CTR02[name])(data)
    response = post(client_for(), "/api/analysis/saved", content=json.dumps(data).encode("utf-8"),
                    headers={"Content-Type": "application/json"})
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "invalid_saved"
    assert error["message"].startswith("Analyse enregistrée invalide : ")
