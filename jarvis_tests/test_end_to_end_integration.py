"""INT-01 (D36): from the PDF to the report through the real API, on the demo company (data/bilan.pdf).

- the uploaded PDF is read once by the extraction, then the agents work on the normalized balance
  sheet: computed figures, limits, comparison to the sector, gross margin named;
- an extraction that fails never loses the analysis: the agents read the document as before and
  « Limites » say why;
- the extraction is one step of the progress, its calls and tokens are in the totals.

The model is fake (one script per agent, one for the extraction), the sector source is down (no
network in the tests), so the real local copy of the class 4639 answers. Written before the
implementation (D13).
"""

from __future__ import annotations

import logging
from pathlib import Path
from urllib.parse import quote

import api
import api_session
import pytest
from agents.agent import FINDINGS_TOOL_NAME
from agents.specialists import ACTIVE_SPECIALISTS
from agents.specialists.bilan import SPEC as BILAN_SPEC
from analysis_view import ProgressLLM
from api import create_app
from extraction.llm_mapping import system_prompt
from extraction_fakes import MappingLLM, demo_fields
from fakes import FakeLLMProvider
from fastapi.testclient import TestClient
from pdf_samples import make_blank_pdf, make_text_pdf
from providers.base import LLMProvider
from services.balance_sheet_reader import SheetReading, read_balance_sheet
from test_agents_orchestrator import (
    RoutedFakeLLM,
    rate_limit_error,
    record,
    text,
    tool_call,
    tool_names,
)
from test_api import (  # noqa: F401 - no_real_client: autouse fixture, no Groq client, no .env
    BASE_URL,
    ECHO,
    error_code,
    no_real_client,
    post,
    wait_done,
)
from test_result_v2 import problems

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = (ROOT / "data" / "bilan.pdf").read_bytes()
LETTER = make_text_pdf([["Courrier à l'attention du gérant", "Merci pour votre commande du mois dernier."]])
NAF = "46.39B"
GROWTH = "growth.revenue_yoy_pct"
GROSS = "profitability.gross_margin_pct"
CURRENT = "liquidity.current_ratio"
RECEIVABLES = "efficiency.receivables_days"
ANSWER = ("## Ce qui va bien\nLe chiffre d'affaires progresse de 20,00 % (bilan.pdf).\n## Ce qui va mal\n"
          "Le taux de marge brute passe de 25,00 % à 20,00 % (bilan.pdf).\n## Quoi faire\nRevoir les remises.")


class PipelineLLM(LLMProvider):
    """The extraction calls go to ``mapping``, every other call to ``agents``."""

    def __init__(self, mapping: LLMProvider, agents: RoutedFakeLLM):
        self.mapping, self.agents = mapping, agents

    def complete(self, messages, params=None, tools=None):
        target = self.mapping if messages[0]["content"] == system_prompt() else self.agents
        return target.complete(messages, params=params, tools=tools)

    def stream(self, messages, params=None):
        raise NotImplementedError


def agents_llm(**scripts) -> RoutedFakeLLM:
    """The four real specialists. The Bilan forgets the gross margin, as on the real analysis."""
    routes = [*ACTIVE_SPECIALISTS, *({"name": s["name"], "system_prompt": s["prompt_avec_bilan"]}
                                     for s in ACTIVE_SPECIALISTS if "prompt_avec_bilan" in s)]
    calls = [tool_call(f"agent_{name}", call_id=name, mission="m")
             for name in ("bilan", "interne", "benchmark", "synthese")]
    growth = {"type": "bon", "texte": "Le chiffre d'affaires progresse de 20,00 %.", "indicator_id": GROWTH}
    current = {"type": "mauvais", "texte": "Le ratio de liquidité générale passe de 1,65 à 1,26.",
               "indicator_id": CURRENT}
    v1 = {"type": "bon", "texte": "Le chiffre d'affaires progresse de 20 %.", "source": "bilan.pdf",
          "chiffre": "20 %", "formule": "(7200000-6000000)/6000000*100"}
    margin = {"type": "mauvais", "texte": "Le taux de marge brute est sous la médiane du secteur.",
              "indicateur_secteur": "marge_brute_pct"}
    internal = {"type": "mauvais", "texte": "Un client pèse 38 % des ventes.", "source": "crm_clients.csv"}
    action = {"type": "action", "texte": "Revoir les remises.", "source": "constat du Bilan"}
    return RoutedFakeLLM(routes, [*calls, text(ANSWER)], **{
        "bilan": [record(growth, current), record(v1)], "interne": [record(internal)],
        "benchmark": [record(margin)],
        "synthese": [record(action), tool_call("exporter_rapport", format="markdown"), text("Fini.")], **scripts})


def client_with(llm: LLMProvider, sheet_reader=read_balance_sheet) -> TestClient:
    return TestClient(create_app(llm_factory=lambda: llm, sheet_reader=sheet_reader), base_url=BASE_URL)


def upload(client: TestClient, data: bytes = SAMPLE, naf: str | None = NAF):
    headers = {**ECHO, "Content-Type": "application/pdf", "X-Echo-Filename": quote("bilan.pdf")}
    if naf is not None:
        headers["X-Echo-Naf"] = naf
    return client.post("/api/analysis", content=data, headers=headers)


def analysed(mapping: LLMProvider | None = None, agents: RoutedFakeLLM | None = None, data: bytes = SAMPLE,
             **options) -> tuple[TestClient, dict, PipelineLLM]:
    llm = PipelineLLM(mapping or MappingLLM(demo_fields()), agents or agents_llm())
    client = client_with(llm, **options)
    response = upload(client, data)
    assert response.status_code == 202, response.text
    return client, wait_done(client), llm


def v2(client: TestClient) -> dict:
    return client.get("/api/analysis", params={"contract": "2"}).json()["result"]


# --- 1. from the PDF to the report -----------------------------------------------------------------------


@pytest.mark.integration
def test_the_demo_company_goes_from_the_pdf_to_the_report():
    client, view, llm = analysed()
    assert view["result"]["error"] is None and view["result"]["incomplete"] is False
    result = v2(client)
    assert problems(result) == []

    bilan = {f["indicator_id"]: f for f in result["findings"] if f["agent"] == "bilan"}
    assert {f["origin"] for f in bilan.values()} == {"computed"}
    assert (bilan[GROSS]["kind"], bilan[GROSS]["value"]["number"]) == ("bad", 20.0)
    assert "25,00 %" in bilan[GROSS]["text"]
    assert bilan[RECEIVABLES]["value"] == {"number": 80.54, "unit": "days"}
    assert bilan[CURRENT]["value"]["number"] == 1.26
    figures = [f["figure_text"] for f in result["findings"] if f["agent"] == "benchmark"]
    assert figures[0].startswith("20,00 % contre une médiane de 20,44 % (exercice 2021)")
    assert figures[1].startswith("0,44 % contre une médiane de 3,13 % (exercice 2021)")
    assert [f["kind"] for f in result["findings"]].count("action") == 1

    codes = [limit["code"] for limit in result["limits"]]
    assert codes[0] == "naf_user_input" and codes[-1] == "fictitious_data"
    assert "sector_year" in codes and "balance_sheet_not_used" not in codes

    assert client.get("/api/analysis/report").status_code == 403   # a human decides first
    assert post(client, "/api/analysis/pending/0/approve").status_code == 200
    report = client.get("/api/analysis/report").text
    for expected in ("20,00 %", "80,54 jours", "1,26", "20,44 %"):
        assert expected in report, expected
    assert " EUR" not in report and " ratio." not in report

    # the Bilan worked from the normalized balance sheet, the extraction asked the model once
    first = llm.agents.calls_of("bilan")[0]
    assert first["messages"][0]["content"] == BILAN_SPEC["prompt_avec_bilan"]
    assert len(llm.mapping.calls) == 1


@pytest.mark.integration
def test_the_extraction_is_the_first_step_and_is_counted():
    client, view, llm = analysed()
    steps = [step["agent"] for step in view["progress"]]
    assert steps[:3] == ["extraction", "orchestrateur", "bilan"]
    assert set(steps) == {"extraction", "orchestrateur", "bilan", "interne", "benchmark", "synthese"}
    assert [step["call_number"] for step in view["progress"]] == list(range(1, len(steps) + 1))
    assert view["result"]["llm_calls"] == len(steps) == len(llm.agents.calls) + 1
    state = client.app.state.session.result.state
    assert state.calls_by_agent["extraction"] == 1
    assert state.usage_by_agent["extraction"].total_tokens == 15
    assert view["result"]["total_tokens"] == sum(u.total_tokens for u in state.usage_by_agent.values())


@pytest.mark.integration
def test_the_same_figures_after_a_save_and_a_reload_and_the_approval_is_asked_again():
    client, _view, _llm = analysed()
    post(client, "/api/analysis/pending/0/approve")
    before = v2(client)
    saved = client.get("/api/analysis/saved-file").content
    other = client_with(FakeLLMProvider(error=AssertionError("no model call for a saved analysis")))
    response = post(other, "/api/analysis/saved", content=saved, params={"contract": "2"},
                    headers={"Content-Type": "application/json"})
    after = response.json()["result"]
    assert problems(after) == []
    for name in ("findings", "limits", "answer", "llm_calls", "total_tokens"):
        assert after[name] == before[name], name
    assert (before["pending_actions"][0]["status"], after["pending_actions"][0]["status"]) == ("approved", "pending")
    assert other.get("/api/analysis/report").status_code == 403


@pytest.mark.integration
def test_no_agent_but_the_synthesis_is_offered_an_action():
    _client, _view, llm = analysed()
    for call in llm.agents.calls:
        for schema in call["tools"] or []:
            if schema["name"] == FINDINGS_TOOL_NAME:
                types = schema["parameters"]["properties"]["constats"]["items"]["properties"]["type"]["enum"]
                assert ("action" in types) is (call["agent"] == "synthese"), call["agent"]


# --- 2. a failed extraction never loses the analysis --------------------------------------------------------


FAILURES = {
    "no table": (LETTER, lambda: MappingLLM({}), 0, "aucun tableau de montants reconnu"),
    "model down": (SAMPLE, lambda: FakeLLMProvider(error=rate_limit_error()), 0, "modèle d'extraction indisponible"),
    "unreadable answer": (SAMPLE, lambda: FakeLLMProvider(["Je ne sais pas."]), 2,
                          "réponse du modèle d'extraction illisible"),
    "nothing to compute": (SAMPLE, lambda: MappingLLM({}), 1, "aucun indicateur calculable"),
}


@pytest.mark.integration
@pytest.mark.parametrize("name", list(FAILURES))
def test_a_failed_extraction_keeps_the_analysis_and_says_why(name):
    data, mapping, calls, cause = FAILURES[name]
    v1 = {"type": "bon", "texte": "Le chiffre d'affaires progresse de 20 %.", "source": "bilan.pdf",
          "chiffre": "20 %", "formule": "(7200000-6000000)/6000000*100"}
    client, view, llm = analysed(mapping(), agents_llm(bilan=[record(v1)], benchmark=[text("Pas de comparaison.")]),
                                 data=data)
    result = view["result"]
    assert result["error"] is None
    assert [g["type"] for g in result["groups"]] == ["bon", "mauvais", "action"]
    assert "20 %" in [f["chiffre"] for g in result["groups"] for f in g["findings"]]
    limits = result["answer"].split("## Limites", 1)[1]
    assert f"Tableaux du bilan non exploités ({cause}" in limits
    [structured] = [limit for limit in client.app.state.session.result.limits
                    if limit["code"] == "balance_sheet_not_used"]
    assert structured["text"] in limits
    # as before INT-01: the Bilan reads the document itself
    first = llm.agents.calls_of("bilan")[0]
    assert first["messages"][0]["content"] == BILAN_SPEC["system_prompt"]
    assert "lire_document" in tool_names(first)
    assert client.app.state.session.result.state.calls_by_agent.get("extraction", 0) == calls
    # no computed figure: the screen gets v1 even when it asks for v2
    assert "groups" in v2(client)


@pytest.mark.integration
def test_a_scanned_pdf_is_refused_at_upload_before_any_model_call():
    llm = PipelineLLM(MappingLLM(demo_fields()), agents_llm())
    response = upload(client_with(llm), make_blank_pdf(2))
    assert (response.status_code, error_code(response)) == (400, "document_refuse")
    assert "texte" in response.json()["error"]["message"]
    assert llm.mapping.calls == [] and llm.agents.calls == []


@pytest.mark.integration
def test_a_reader_that_crashes_never_breaks_the_analysis(caplog):
    def broken(_name, _data, _llm):
        raise RuntimeError("contenu du document")

    with caplog.at_level(logging.INFO):
        _client, view, _llm = analysed(agents=agents_llm(bilan=[record(
            {"type": "bon", "texte": "CA en hausse.", "source": "bilan.pdf"})]), sheet_reader=broken)
    assert view["result"]["error"] is None
    assert "Tableaux du bilan non exploités (la lecture a échoué)" in view["result"]["answer"]
    assert "contenu du document" not in caplog.text


@pytest.mark.integration
def test_a_provider_down_for_everything_still_gives_its_readable_error():
    down = FakeLLMProvider(error=rate_limit_error())
    client = client_with(down)
    assert upload(client).status_code == 202
    assert wait_done(client)["result"]["error"]["code"] == "RATE_LIMIT"


# --- 3. where it is plugged ------------------------------------------------------------------------------------


@pytest.mark.integration
def test_an_injected_provider_without_reader_behaves_as_before():
    llm = PipelineLLM(MappingLLM(demo_fields()), agents_llm(bilan=[record(
        {"type": "bon", "texte": "CA en hausse.", "source": "bilan.pdf"})]))
    client = TestClient(create_app(llm_factory=lambda: llm), base_url=BASE_URL)
    upload(client)
    view = wait_done(client)
    assert llm.mapping.calls == []
    assert "extraction" not in [step["agent"] for step in view["progress"]]
    assert "Tableaux du bilan" not in view["result"]["answer"]


@pytest.mark.integration
def test_the_real_providers_read_the_balance_sheet_with_the_model_of_the_agents(monkeypatch):
    llm = PipelineLLM(MappingLLM(demo_fields()), agents_llm())
    unused = FakeLLMProvider(error=AssertionError("the role providers are used, never this one"))
    asked = []

    def llm_for_role(role):
        asked.append(role)
        return llm

    monkeypatch.setattr(api, "build_default_llm", lambda: unused)
    monkeypatch.setattr(api, "build_default_role_llms", lambda: llm_for_role)
    client = TestClient(create_app(), base_url=BASE_URL)
    assert upload(client).status_code == 202
    view = wait_done(client)
    assert view["result"]["error"] is None
    assert asked[0] == "agents"
    assert len(llm.mapping.calls) == 1
    assert v2(client)["contract_version"] == "2.0.0"


@pytest.mark.integration
def test_the_reader_gets_the_name_the_bytes_and_a_reported_provider():
    seen = []

    def reader(name, data, llm):
        seen.append((name, data == SAMPLE, isinstance(llm, ProgressLLM)))
        return SheetReading(reason="no_statement_table")

    analysed(agents=agents_llm(bilan=[record({"type": "bon", "texte": "CA.", "source": "bilan.pdf"})]),
             sheet_reader=reader)
    assert seen == [("bilan.pdf", True, True)]


@pytest.mark.unit
def test_a_wrapped_provider_can_have_a_fixed_agent_name():
    seen = []
    progress = ProgressLLM(FakeLLMProvider(["ok"]), lambda agent, number: seen.append((agent, number)))
    messages = [{"role": "system", "content": BILAN_SPEC["system_prompt"]}, {"role": "user", "content": "x"}]
    progress.wrap(FakeLLMProvider(["ok"]), agent="extraction").complete(messages)
    progress.wrap(FakeLLMProvider(["ok"])).complete(messages)
    messages[0]["content"] = BILAN_SPEC["prompt_avec_bilan"]
    progress.complete(messages)
    assert seen == [("extraction", 1), ("bilan", 2), ("bilan", 3)]


@pytest.mark.integration
def test_the_logs_hold_no_amount_nor_document_text(caplog):
    with caplog.at_level(logging.INFO):
        analysed()
    done = [r.getMessage() for r in caplog.records if r.name == "echo.api" and "analysis_done" in r.getMessage()]
    assert len(done) == 1 and "error_code=-" in done[0]
    for word in ("Sorvenac", "7200000", "7 200 000", "1588800", "marge brute est de"):
        assert word not in caplog.text, word
    assert api_session.REQUEST not in caplog.text
