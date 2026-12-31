"""INT-01 (D36): the analysis served in the CTR-02 format, on request, next to v1.

- ``?contract=2`` on the routes that return the analysis; v1 stays the default and does not change;
- v2 is served only when it says as much as v1: at least one figure computed by the code, and a code
  for every sentence of « Limites ». Otherwise v1 comes back, even if v2 was asked;
- v2 ``answer`` has no « ## Limites » section: ``limits`` has one entry per sentence, same text, same order;
- ``figure_text``: the figure of a finding without structured value, as v1 shows it.

Fake model, no network. Written before the implementation (D13).
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from agents.findings import Finding
from agents.journal import summarize_arguments
from agents.limits import (
    LIMIT_CODES,
    LIMITS_TITLE,
    AnalysisLimits,
    add_limits,
    limits_sentences,
    split_limits,
)
from agents.limits_v2 import limit_code, limits_v2
from agents.naf_choice import (
    CEASED_LINE,
    FICTITIOUS_DOCUMENT_CODE,
    FICTITIOUS_DOCUMENT_LINE,
)
from agents.orchestrator import run_analysis
from agents.saved_analysis import dumps_analysis, loads_analysis
from agents.sector_date import SectorReading
from agents.specialists import bilan, interne, synthese
from analysis_v2 import result_v2
from api import create_app, result_json
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
from services.balance_sheet_reader import REASONS
from test_agents_orchestrator import RoutedFakeLLM, record, text, tool_call
from test_api import BASE_URL, error_code, no_real_client, post  # noqa: F401 - autouse fixture
from test_bilan_normalized import missing
from test_saved_analysis import successful_analysis
from tools.sector_benchmark import ORIGIN_LOCAL_COPY

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
SCHEMA = json.loads((ROOT / "docs" / "schemas" / "analysis_v2.schema.json").read_text(encoding="utf-8"))

GROWTH = "growth.revenue_yoy_pct"
GROSS = "profitability.gross_margin_pct"
PAYABLES = "balance_sheet.liabilities.trade_payables"
ANSWER = ("## Ce qui va bien\nCA en hausse de 20,00 %.\n## Ce qui va mal\nMarge brute de 20,00 %.\n"
          "## Quoi faire\nRevoir les remises.")


def problems(served: dict) -> list[str]:
    return [f"{list(e.path)} {e.message}" for e in Draft202012Validator(SCHEMA).iter_errors(served)]


def demo_sheet() -> dict:
    return json.loads((FIXTURES / "balance_sheet_demo.json").read_text(encoding="utf-8"))


def analysis(sheet=None):
    """Bilan (indicators), Interne (fictitious, a written figure), Synthèse (action, export)."""
    specs = [{**s, "tools": []} for s in (bilan.SPEC, interne.SPEC)] + [synthese.SPEC]
    routes = [*specs, {"name": "bilan", "system_prompt": bilan.SPEC["prompt_avec_bilan"]}]
    good = {"type": "bon", "texte": "Le chiffre d'affaires progresse de 20,00 %.", "indicator_id": GROWTH}
    bad = {"type": "mauvais", "texte": "La marge brute passe de 25,00 % à 20,00 %.", "indicator_id": GROSS}
    internal = {"type": "mauvais", "texte": "Un client pèse 38 % des ventes.", "source": "crm_clients.csv, CL-001",
                "chiffre": "809900 EUR vs 192300 EUR"}
    action = {"type": "action", "texte": "Revoir les remises.", "source": "constat du Bilan"}
    calls = [tool_call(f"agent_{name}", call_id=name, mission="m") for name in ("bilan", "interne", "synthese")]
    llm = RoutedFakeLLM(routes, [*calls, text(ANSWER)], bilan=[record(good, bad)], interne=[record(internal)],
                        synthese=[record(action), tool_call("exporter_rapport", format="markdown"), text("ok")])
    return run_analysis("Analyse", llm, specialists=specs, balance_sheet=sheet or demo_sheet())


def served(result, contract="2") -> dict:
    return result_json(result, contract)


def sentences_of(answer: str) -> list[str]:
    return [line for line in answer.split(LIMITS_TITLE, 1)[1].split("\n") if line.strip()]


# --- 1. the format -----------------------------------------------------------------------------------


@pytest.mark.contract
def test_an_analysis_with_computed_figures_follows_the_schema():
    result = served(analysis())
    assert problems(result) == []
    assert result["contract_version"] == "2.0.0"
    assert "groups" not in result and "pending" not in result
    assert [f["id"] for f in result["findings"]] == ["F1", "F2", "F3", "F4"]
    assert [f["origin"] for f in result["findings"]] == ["computed", "computed", "ai", "ai"]
    assert [f["fictitious"] for f in result["findings"]] == [False, False, True, False]
    assert result["findings"][1]["value"] == {"number": 20.0, "unit": "percent"}


@pytest.mark.contract
def test_the_limits_are_those_of_v1_and_leave_the_answer():
    result = analysis()
    v1, v2 = served(result, "1"), served(result)
    assert LIMITS_TITLE in v1["answer"] and LIMITS_TITLE not in v2["answer"]
    assert v1["answer"].startswith(v2["answer"])
    assert [limit["text"] for limit in v2["limits"]] == sentences_of(v1["answer"])
    assert v2["limits"][-1]["code"] == "fictitious_data"


@pytest.mark.contract
def test_the_common_part_is_the_same_in_both_formats():
    result = analysis()
    v1, v2 = served(result, "1"), served(result)
    for name in ("saved", "saved_notice", "error", "incomplete", "fictitious_agents", "fictitious_notice",
                 "report_available", "can_save", "trace", "trace_problems", "llm_calls", "total_tokens", "documents"):
        assert v1[name] == v2[name], name
    assert "contract_version" not in v1


@pytest.mark.contract
def test_the_figure_of_a_finding_without_value_is_a_readable_text():
    findings = served(analysis())["findings"]
    assert findings[2]["figure_text"] == "809 900 € contre 192 300 €"
    assert findings[2]["value"] is None
    assert all("figure_text" not in f for f in (findings[0], findings[1], findings[3]))


@pytest.mark.contract
def test_the_schema_refuses_a_figure_text_next_to_a_value_or_blank():
    result = served(analysis())
    both, blank = copy.deepcopy(result), copy.deepcopy(result)
    both["findings"][0]["figure_text"] = "20,00 %"
    blank["findings"][2]["figure_text"] = "  "
    assert problems(both) != [] and problems(blank) != []


@pytest.mark.contract
def test_an_action_to_approve_keeps_its_place_and_its_status():
    result = analysis()
    [pending] = served(result)["pending_actions"]
    [v1_pending] = served(result, "1")["pending"]
    assert (pending["index"], pending["tool"], pending["status"], pending["finding_ids"]) == (
        0, "exporter_rapport", "pending", [])
    assert pending["arguments"] == v1_pending["arguments"]


# --- 2. v1 when v2 would say less -----------------------------------------------------------------------


@pytest.mark.contract
def test_without_any_computed_figure_v1_is_served_even_when_v2_is_asked():
    result, _specs = successful_analysis([])
    assert all(f.value is None for f in result.findings)
    assert served(result) == served(result, "1")


@pytest.mark.contract
def test_a_limit_sentence_without_code_is_never_dropped():
    result = analysis()
    result.answer += "\n\nUne phrase ajoutée à la main dans un fichier enregistré."
    assert "contract_version" not in served(result)
    assert "Une phrase ajoutée à la main" in served(result)["answer"]


@pytest.mark.unit
def test_v2_is_none_when_it_cannot_be_served():
    result, _specs = successful_analysis([])
    assert result_v2(result, {}) is None


# --- 3. every sentence of « Limites » has a code ----------------------------------------------------------


def every_limit() -> AnalysisLimits:
    """Every fact that writes a sentence, at once (agents/limits.py)."""
    source = "INPI, exercice 2021"
    return AnalysisLimits(
        incomplete=True, missing_sections=True,
        partial_agents=[("bilan", ("FINDINGS_MISSING",), "MAX_TURNS", True), ("interne", (), "")],
        silent_agents=["benchmark", "interne"], not_called=["synthese"], revenue_missing=True,
        synthesis_impossible=True, fictitious_agents=["interne"],
        findings=[Finding("bon", "t", source, agent="benchmark")],
        balance_sheet_invalid=True, balance_sheet_reason="no_statement_table",
        inconsistencies=[f"Total actif (N) : écart {n}." for n in range(7)],
        check_warnings=["Résultat net (N) : écart."],
        indicator_lines=["Taux de marge brute (N) non calculable : ligne absente."],
        naf_lines=[FICTITIOUS_DOCUMENT_LINE],
        sector_reading=SectorReading("2021", "2026-12-27", ORIGIN_LOCAL_COPY, True, gross_margin=False),
        sector_class_missing="4639")


@pytest.mark.contract
def test_every_sentence_the_code_can_write_has_a_code():
    limits = every_limit()
    structured = [
        {"code": "indicator_not_computable", "text": limits.indicator_lines[0], "indicator_id": GROSS,
         "fields": ["income_statement.cost_of_goods_sold"]},
        {"code": FICTITIOUS_DOCUMENT_CODE, "text": FICTITIOUS_DOCUMENT_LINE},
    ]
    sentences = limits_sentences(limits)
    found = limits_v2(sentences, structured)
    assert found is not None, [s for s in sentences if limits_v2([s], structured) is None]
    assert [limit["text"] for limit in found] == sentences
    assert {limit["code"] for limit in found} <= set(LIMIT_CODES)
    assert found[-1]["code"] == "fictitious_data"
    entries = {"$ref": "#/$defs/limit", "$defs": SCHEMA["$defs"]}
    assert [e.message for limit in found for e in Draft202012Validator(entries).iter_errors(limit)] == []


@pytest.mark.contract
@pytest.mark.parametrize(("facts", "code"), [
    ({"incomplete": True}, "incomplete"),
    ({"missing_sections": True}, "incomplete"),
    ({"partial_agents": [("bilan", (), "")]}, "incomplete"),
    ({"not_called": ["synthese"]}, "incomplete"),
    ({"silent_agents": ["interne"]}, "silent_agents"),
    ({"revenue_missing": True}, "revenue_missing"),
    ({"synthesis_impossible": True}, "no_synthesis"),
    ({"balance_sheet_invalid": True}, "balance_sheet_not_used"),
    ({"inconsistencies": ["Total actif (N) : écart."]}, "balance_sheet_inconsistent"),
    ({"check_warnings": ["Résultat net (N) : écart."]}, "balance_sheet_inconsistent"),
    ({"sector_class_missing": "4639"}, "sector_class_missing"),
    ({"fictitious_agents": ["interne"]}, "fictitious_data"),
])
def test_each_fact_has_its_code(facts, code):
    [sentence] = limits_sentences(AnalysisLimits(**facts))
    assert limit_code(sentence) == code


@pytest.mark.contract
@pytest.mark.parametrize("reason", [*REASONS, "code_inconnu"])
def test_a_balance_sheet_not_used_says_why_in_plain_words(reason):
    [sentence] = limits_sentences(AnalysisLimits(balance_sheet_reason=reason))
    assert limit_code(sentence) == "balance_sheet_not_used"
    assert sentence.startswith("Tableaux du bilan non exploités (")
    assert "_" not in sentence and reason not in sentence


@pytest.mark.unit
def test_an_unknown_sentence_has_no_code():
    assert limit_code("Une phrase inconnue.") is None
    assert limit_code(CEASED_LINE) is None   # only known through the structured limits of the NAF choice
    assert limits_v2(["Une phrase inconnue."], []) is None
    assert limits_v2([], []) == []


@pytest.mark.unit
def test_split_limits_is_the_reverse_of_add_limits():
    limits = AnalysisLimits(incomplete=True, not_called=["synthese"])
    assert split_limits(add_limits(ANSWER, limits)) == (ANSWER, limits_sentences(limits))
    assert split_limits(ANSWER) == (ANSWER, [])
    assert split_limits(add_limits("", limits)) == ("", limits_sentences(limits))


# --- 4. the routes -----------------------------------------------------------------------------------------


def loaded(result, **params) -> tuple[TestClient, dict]:
    client = TestClient(create_app(), base_url=BASE_URL)
    response = post(client, "/api/analysis/saved", content=dumps_analysis(result).encode("utf-8"), params=params,
                    headers={"Content-Type": "application/json"})
    assert response.status_code == 200, response.text
    return client, response.json()["result"]


@pytest.mark.contract
def test_v1_is_the_default_of_every_route():
    client, result = loaded(analysis())
    assert "contract_version" not in result
    assert "contract_version" not in client.get("/api/analysis").json()["result"]
    assert client.get("/api/analysis", params={"contract": "1"}).json() == client.get("/api/analysis").json()


@pytest.mark.contract
def test_v2_is_served_on_request_after_a_reload_with_the_same_figures():
    before = served(analysis())
    client, result = loaded(analysis(), contract="2")
    assert problems(result) == []
    assert result["saved"] is True and "Analyse enregistrée" in result["saved_notice"]
    assert "Analyse enregistrée" not in result["answer"]
    for name in ("findings", "limits", "answer"):
        assert result[name] == before[name], name
    assert client.get("/api/analysis", params={"contract": "2"}).json()["result"] == result


@pytest.mark.contract
@pytest.mark.parametrize(("decision", "status"), [("approve", "approved"), ("reject", "rejected")])
def test_a_decision_answers_in_the_asked_format(decision, status):
    client, _result = loaded(analysis())
    response = post(client, f"/api/analysis/pending/0/{decision}", params={"contract": "2"})
    assert response.status_code == 200
    result = response.json()["result"]
    assert problems(result) == []
    assert result["pending_actions"][0]["status"] == status
    assert result["report_available"] is (status == "approved")


@pytest.mark.contract
def test_the_example_without_computed_figure_stays_v1():
    client = TestClient(create_app(), base_url=BASE_URL)
    response = post(client, "/api/analysis/example", params={"contract": "2"})
    assert response.status_code == 200
    assert "groups" in response.json()["result"]


@pytest.mark.contract
@pytest.mark.parametrize("value", ["3", "v2", ""])
def test_an_unknown_contract_is_refused(value):
    client = TestClient(create_app(), base_url=BASE_URL)
    response = client.get("/api/analysis", params={"contract": value})
    assert (response.status_code, error_code(response)) == (400, "invalid_request")


@pytest.mark.contract
def test_an_analysis_with_a_not_computable_indicator_names_it_in_v2():
    result = served(analysis(missing(demo_sheet(), PAYABLES, "n")))
    assert problems(result) == []
    codes = [limit["code"] for limit in result["limits"]]
    assert "indicator_not_computable" in codes
    named = next(limit for limit in result["limits"] if limit["code"] == "indicator_not_computable")
    assert named["indicator_id"] and named["fields"]


@pytest.mark.contract
def test_the_saved_file_accepts_the_new_limit_code():
    result = analysis()
    result.limits.append({"code": "balance_sheet_not_used", "text": "Tableaux du bilan non exploités (essai)."})
    assert loads_analysis(dumps_analysis(result)).limits == result.limits


@pytest.mark.unit
def test_the_trace_still_hides_the_arguments():
    step = next(s for s in served(analysis())["trace"] if s["tool"] == "enregistrer_constats")
    assert "Revoir" not in step["arguments"] and "crm" not in step["arguments"]
    assert summarize_arguments("enregistrer_constats", {"constats": []})["constats"]["nombre"] == 0
