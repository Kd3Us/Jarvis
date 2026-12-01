"""React screen API (backend/api.py): contract, run with a fake provider, human validation.

The provider comes from ``create_app(llm_factory=...)``: no key, no network, no real
analysis. The analysis runs in a background thread; ``wait_done`` polls the state.
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from urllib.parse import quote

import pytest
from agents import orchestrator
from agents.findings import FICTITIOUS_SOURCE_PREFIX
from agents.report import REPORT_FILE_NAME
from agents.saved_analysis import dumps_analysis, loads_analysis
from agents.specialists import ACTIVE_SPECIALISTS
from analysis_view import MISSING_KEY_MESSAGE, RATE_LIMIT_MESSAGE, SETUP_MESSAGE
from api import create_app
from fastapi.testclient import TestClient
from pdf_samples import make_blank_pdf, make_text_pdf
from providers.base import LLMProvider
from test_agents_orchestrator import (
    RoutedFakeLLM,
    rate_limit_error,
    record,
    spec,
    text,
    tool_call,
)
from test_app import fake_llm
from test_saved_analysis import successful_analysis

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = (ROOT / "data" / "bilan.pdf").read_bytes()
BASE_URL = "http://127.0.0.1:8000"
JARVIS = {"X-Jarvis": "1"}
WAIT_SECONDS = 10


# --- helpers ----------------------------------------------------------------------------------


class CountingFactory:
    """``llm_factory`` that counts how many times the provider is built."""

    def __init__(self, llm: LLMProvider | None = None, error: Exception | None = None):
        self.llm = llm
        self.error = error
        self.calls = 0

    def __call__(self) -> LLMProvider:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.llm


class BlockingLLM(LLMProvider):
    """Holds every model call until ``release`` is set: an analysis stays « en cours »."""

    def __init__(self, inner: LLMProvider):
        self.inner = inner
        self.started = threading.Event()
        self.release = threading.Event()

    def complete(self, messages, params=None, tools=None):
        self.started.set()
        if not self.release.wait(WAIT_SECONDS):
            raise TimeoutError("test provider never released")
        return self.inner.complete(messages, params=params, tools=tools)

    def stream(self, messages, params=None):
        raise NotImplementedError


class SwitchLLM(LLMProvider):
    """The provider is built once per app: this one lets a test change the script behind it."""

    def __init__(self, inner: LLMProvider):
        self.inner = inner

    def complete(self, messages, params=None, tools=None):
        return self.inner.complete(messages, params=params, tools=tools)

    def stream(self, messages, params=None):
        raise NotImplementedError


def client_for(llm: LLMProvider | None = None, factory: CountingFactory | None = None) -> TestClient:
    factory = factory or CountingFactory(llm or fake_llm())
    return TestClient(create_app(llm_factory=factory), base_url=BASE_URL)


def upload(client: TestClient, data: bytes = SAMPLE, name: str | None = "bilan.pdf",
           content_type: str = "application/pdf"):
    headers = {**JARVIS, "Content-Type": content_type}
    if name is not None:
        headers["X-Jarvis-Filename"] = quote(name, safe="")
    return client.post("/api/analysis", content=data, headers=headers)


def wait_done(client: TestClient) -> dict:
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        view = client.get("/api/analysis").json()
        if view["status"] != "en_cours":
            return view
        time.sleep(0.02)
    raise AssertionError("analysis still running")


def analysed(llm: LLMProvider | None = None, name: str = "bilan.pdf") -> tuple[TestClient, dict]:
    client = client_for(llm)
    response = upload(client, name=name)
    assert response.status_code == 202, response.text
    return client, wait_done(client)


def error_code(response) -> str:
    return response.json()["error"]["code"]


def all_findings(view: dict) -> list[dict]:
    return [f for group in view["result"]["groups"] for f in group["findings"]]


def post(client: TestClient, path: str, **kwargs):
    return client.post(path, headers={**JARVIS, **kwargs.pop("headers", {})}, **kwargs)


@pytest.fixture(autouse=True)
def no_real_client(monkeypatch):
    """No Groq client and no .env read, even if a test forgot to inject a provider."""
    import dotenv
    import providers.groq_provider

    def refuse(api_key=None):
        raise ValueError("GROQ_KEY absente : ajoute-la dans le fichier .env")

    monkeypatch.setattr(providers.groq_provider, "build_groq_client", refuse)
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *args, **kwargs: False)


# --- health and empty state -------------------------------------------------------------------


@pytest.mark.contract
def test_health_answers_ok():
    response = client_for().get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.contract
def test_the_initial_state_is_empty_and_builds_no_model():
    factory = CountingFactory(fake_llm())
    view = client_for(factory=factory).get("/api/analysis").json()
    assert view["status"] == "vide"
    assert view["result"] is None
    assert view["document"] is None
    assert view["progress"] == []
    assert factory.calls == 0


# --- new analysis -----------------------------------------------------------------------------


@pytest.mark.contract
def test_an_analysis_starts_runs_and_returns_its_result():
    client = client_for()
    response = upload(client)
    assert response.status_code == 202
    assert response.json()["status"] in ("en_cours", "terminee")
    view = wait_done(client)
    assert view["status"] == "terminee"
    result = view["result"]
    assert result["error"] is None
    assert result["saved"] is False
    assert "Ce qui va bien" in result["answer"]
    assert [d["name"] for d in result["documents"]] == ["bilan.pdf"]
    assert isinstance(result["documents"][0]["pages"], int)
    assert result["llm_calls"] > 0
    assert result["total_tokens"] > 0


@pytest.mark.contract
def test_findings_are_grouped_bon_mauvais_a_faire_in_this_order():
    _, view = analysed()
    groups = view["result"]["groups"]
    assert [g["type"] for g in groups] == ["bon", "mauvais", "action"]
    assert [g["title"] for g in groups] == ["Bon", "Mauvais", "À faire"]


@pytest.mark.contract
def test_each_finding_carries_text_source_figure_formula_and_agent():
    _, view = analysed()
    finding = next(f for f in all_findings(view) if f["agent"] == "bilan")
    assert set(finding) >= {"texte", "source", "source_affichee", "chiffre", "formule", "agent", "fictive"}
    assert finding["texte"] == "Trésorerie positive de 85 000 €."
    assert finding["chiffre"] == "85 000 €"
    assert finding["formule"] == "poste trésorerie"


@pytest.mark.contract
def test_finding_text_and_source_are_never_cut(monkeypatch):
    """Test specs, not the real specialists: one agent on real data, one on demo data."""
    specs = [spec("reel"), {**spec("demo"), "donnees_fictives": True}]
    monkeypatch.setattr(orchestrator, "ACTIVE_SPECIALISTS", specs)   # what the API runs by default
    real_text = "Les créances clients pèsent lourd. " * 30
    real_source = "bilan.pdf, partie 1/1, actif circulant, créances clients et comptes rattachés " * 5
    demo_text = "La trésorerie couvre deux mois de charges, selon l'exemple. " * 20
    demo_source = "exemple, bilan de démonstration, trésorerie et charges mensuelles " * 6
    llm = RoutedFakeLLM(specs, orchestrator=[
        tool_call("agent_reel", call_id="o1", mission="Analyse le bilan."),
        tool_call("agent_demo", call_id="o2", mission="Montre un exemple."),
        text("Synthèse."),
    ], reel=[record({"type": "mauvais", "texte": real_text, "source": real_source})],
        demo=[record({"type": "bon", "texte": demo_text, "source": demo_source})])
    _, view = analysed(llm)
    findings = {f["agent"]: f for f in all_findings(view)}
    real, demo = findings["reel"], findings["demo"]
    assert real["texte"] == real_text
    assert real["source"] == real_source
    assert real["source_affichee"] == real_source
    assert demo["texte"] == demo_text
    assert demo["source"] == FICTITIOUS_SOURCE_PREFIX + demo_source
    assert demo["source_affichee"] == demo_source


@pytest.mark.contract
def test_fictitious_findings_are_flagged_without_repeating_the_prefix(monkeypatch):
    """Test specs, not the real specialists: one agent on real data, one on demo data."""
    specs = [spec("reel"), {**spec("demo"), "donnees_fictives": True}]
    monkeypatch.setattr(orchestrator, "ACTIVE_SPECIALISTS", specs)   # what the API runs by default
    llm = RoutedFakeLLM(specs, orchestrator=[
        tool_call("agent_reel", call_id="o1", mission="Analyse le bilan."),
        tool_call("agent_demo", call_id="o2", mission="Montre un exemple."),
        text("Synthèse."),
    ], reel=[record({"type": "mauvais", "texte": "Délai clients de 96 jours.", "source": "bilan.pdf, partie 1/1",
                     "chiffre": "96 j", "formule": "créances clients / CA * 365"})],
        demo=[record({"type": "bon", "texte": "Trésorerie de deux mois.", "source": "exemple, trésorerie",
                      "chiffre": "2 mois", "formule": "trésorerie / charges mensuelles"})])
    _, view = analysed(llm)
    result = view["result"]
    assert result["fictitious_agents"] == ["demo"]
    assert result["fictitious_notice"] and "FICTIVES" in result["fictitious_notice"]
    assert "demo" in result["fictitious_notice"]
    findings = {f["agent"]: f for f in all_findings(view)}
    demo = findings["demo"]
    assert demo["fictive"] is True
    assert demo["source"].startswith(FICTITIOUS_SOURCE_PREFIX)   # the information is never lost
    assert not demo["source_affichee"].startswith(FICTITIOUS_SOURCE_PREFIX.strip())
    assert demo["source_affichee"] == demo["source"][len(FICTITIOUS_SOURCE_PREFIX):] == "exemple, trésorerie"
    real = findings["reel"]
    assert real["fictive"] is False
    assert real["source_affichee"] == real["source"] == "bilan.pdf, partie 1/1"


@pytest.mark.contract
def test_real_findings_keep_their_source_as_is():
    result, _ = successful_analysis([])
    client = client_for()
    response = post(client, "/api/analysis/saved", content=dumps_analysis(result).encode("utf-8"),
                    headers={"Content-Type": "application/json"})
    assert response.status_code == 200, response.text
    finding = all_findings(response.json())[0]
    assert finding["fictive"] is False
    assert finding["source_affichee"] == finding["source"]
    assert response.json()["result"]["fictitious_notice"] is None


@pytest.mark.contract
def test_trace_lists_agents_and_tools_in_order():
    _, view = analysed()
    trace = view["result"]["trace"]
    assert [step["number"] for step in trace] == list(range(1, len(trace) + 1))
    assert set(trace[0]) >= {"number", "agent", "event", "tool", "arguments", "duration_ms"}
    tools = [step["tool"] for step in trace]
    assert tools.index("lire_poste_bilan") < tools.index("agent_bilan")   # a step is written at the end of its call
    assert isinstance(view["result"]["trace_problems"], list)


@pytest.mark.contract
def test_progress_tells_which_agent_calls_the_model_while_running():
    blocking = BlockingLLM(fake_llm())
    client = client_for(blocking)
    try:
        assert upload(client).status_code == 202
        assert blocking.started.wait(WAIT_SECONDS)
        view = client.get("/api/analysis").json()
        assert view["status"] == "en_cours"
        assert view["document"]["name"] == "bilan.pdf"
        assert view["progress"] == [{"agent": "orchestrateur", "call_number": 1}]
        assert view["elapsed_s"] >= 0
        assert view["result"] is None
    finally:
        blocking.release.set()
    view = wait_done(client)
    agents = [step["agent"] for step in view["progress"]]
    assert agents[0] == "orchestrateur"
    assert "bilan" in agents
    assert [step["call_number"] for step in view["progress"]] == list(range(1, len(agents) + 1))


@pytest.mark.contract
def test_the_model_is_built_once_and_only_when_an_analysis_starts():
    factory = CountingFactory(fake_llm())
    client = client_for(factory=factory)
    client.get("/api/analysis")
    post(client, "/api/analysis/example")
    assert factory.calls == 0
    upload(client)
    wait_done(client)
    upload(client)
    wait_done(client)
    assert factory.calls == 1


# --- file name --------------------------------------------------------------------------------


@pytest.mark.contract
def test_a_file_name_with_accents_and_spaces_works():
    name = "bilan société 2025 (révisé).pdf"
    _, view = analysed(name=name)
    assert view["document"]["name"] == name
    assert view["result"]["documents"][0]["name"] == name


@pytest.mark.security
def test_a_hostile_file_name_is_cleaned():
    name = "../<script>alert(1)</script>\r\nbilan.pdf"
    _, view = analysed(name=name)
    for shown in (view["document"]["name"], view["result"]["documents"][0]["name"]):
        assert not any(char in shown for char in "<>/\\\r\n")
        assert shown.endswith("bilan.pdf")


@pytest.mark.contract
def test_a_missing_file_name_is_refused():
    llm = fake_llm()
    response = upload(client_for(llm), name=None)
    assert response.status_code == 400
    assert error_code(response) == "invalid_request"
    assert llm.calls == []


@pytest.mark.contract
def test_a_badly_encoded_file_name_is_refused():
    client = client_for()
    response = client.post("/api/analysis", content=SAMPLE, headers={
        **JARVIS, "Content-Type": "application/pdf", "X-Jarvis-Filename": "bilan%E9.pdf"})
    assert response.status_code == 400
    assert error_code(response) == "invalid_request"


# --- refused uploads --------------------------------------------------------------------------


@pytest.mark.contract
def test_a_file_that_is_not_a_pdf_is_refused_with_a_readable_message():
    llm = fake_llm()
    client = client_for(llm)
    response = upload(client, data=b"ceci n'est pas un PDF", name="notes.pdf")
    assert response.status_code == 400
    assert error_code(response) == "document_refuse"
    assert "notes.pdf" in response.json()["error"]["message"]
    assert client.get("/api/analysis").json()["status"] == "vide"
    assert llm.calls == []


@pytest.mark.contract
def test_a_pdf_over_20_pages_is_refused():
    response = upload(client_for(), data=make_blank_pdf(21))
    assert response.status_code == 400
    assert error_code(response) == "document_refuse"
    assert "20 pages" in response.json()["error"]["message"]


@pytest.mark.contract
def test_a_pdf_over_5_mb_is_refused_before_any_model_call():
    llm = fake_llm()
    response = upload(client_for(llm), data=b"%PDF-1.4\n" + b"0" * (5 * 1024 * 1024))
    assert response.status_code == 413
    assert error_code(response) == "payload_too_large"
    assert "5 Mo" in response.json()["error"]["message"]
    assert llm.calls == []


@pytest.mark.contract
def test_an_empty_upload_is_refused():
    response = upload(client_for(), data=b"")
    assert response.status_code == 400


@pytest.mark.contract
def test_an_upload_that_is_not_sent_as_pdf_is_refused():
    response = upload(client_for(), content_type="multipart/form-data; boundary=x")
    assert response.status_code == 415
    assert error_code(response) == "unsupported_media_type"


# --- one analysis at a time, no automatic retry -----------------------------------------------


@pytest.mark.contract
def test_only_one_analysis_runs_at_a_time():
    blocking = BlockingLLM(fake_llm())
    client = client_for(blocking)
    try:
        assert upload(client).status_code == 202
        assert blocking.started.wait(WAIT_SECONDS)
        second = upload(client, data=make_text_pdf([["Autre bilan fictif", "Disponibilités 1 000"]]))
        assert second.status_code == 409
        assert error_code(second) == "analysis_running"
        assert post(client, "/api/analysis/example").status_code == 409
        assert post(client, "/api/analysis/pending/0/approve").status_code == 409
    finally:
        blocking.release.set()
    assert wait_done(client)["status"] == "terminee"


@pytest.mark.contract
def test_a_new_pdf_clears_the_previous_result_and_its_approval():
    blocking = BlockingLLM(fake_llm())
    switch = SwitchLLM(fake_llm())
    client = client_for(switch)
    upload(client)
    wait_done(client)
    assert post(client, "/api/analysis/pending/0/approve").status_code == 200
    switch.inner = blocking
    try:
        upload(client)
        assert blocking.started.wait(WAIT_SECONDS)
        view = client.get("/api/analysis").json()
        assert view["result"] is None
        assert client.get("/api/analysis/report").status_code == 403
    finally:
        blocking.release.set()
    view = wait_done(client)
    assert view["result"]["report_available"] is False


@pytest.mark.contract
def test_a_rate_limit_gives_the_quota_message_and_is_not_retried():
    llm = RoutedFakeLLM(ACTIVE_SPECIALISTS, orchestrator=[rate_limit_error()])
    client, view = analysed(llm)
    error = view["result"]["error"]
    assert error["code"] == "RATE_LIMIT"
    assert error["message"] == RATE_LIMIT_MESSAGE
    assert len(llm.calls_of("orchestrateur")) == 1
    assert view["result"]["can_save"] is False
    assert "gsk_secret123" not in client.get("/api/analysis").text


@pytest.mark.contract
def test_a_missing_key_gives_a_readable_message_and_starts_nothing():
    factory = CountingFactory(error=ValueError("GROQ_KEY absente : ajoute-la dans le fichier .env"))
    client = client_for(factory=factory)
    response = upload(client)
    assert response.status_code == 503
    assert error_code(response) == "setup_error"
    assert response.json()["error"]["message"] == MISSING_KEY_MESSAGE
    assert client.get("/api/analysis").json()["status"] == "vide"


@pytest.mark.security
def test_an_unknown_setup_error_never_shows_its_raw_text():
    factory = CountingFactory(error=RuntimeError("Traceback secret detail /home/x"))
    response = upload(client_for(factory=factory))
    assert response.status_code == 503
    assert response.json()["error"]["message"] == SETUP_MESSAGE
    assert "secret detail" not in response.text


# --- human validation and report --------------------------------------------------------------


@pytest.mark.contract
def test_the_export_waits_for_a_human_decision():
    _, view = analysed()
    pending = view["result"]["pending"]
    assert pending[0]["index"] == 0
    assert pending[0]["tool"] == "exporter_rapport"
    assert pending[0]["agent"] == "synthese"
    assert pending[0]["status"] == "en attente"
    assert view["result"]["report_available"] is False


@pytest.mark.contract
def test_approving_the_export_unlocks_the_markdown_report():
    client, _ = analysed()
    response = post(client, "/api/analysis/pending/0/approve")
    assert response.status_code == 200
    result = response.json()["result"]
    assert result["pending"][0]["status"] == "approuvée"
    assert result["report_available"] is True
    report = client.get("/api/analysis/report")
    assert report.status_code == 200
    assert report.headers["content-type"].startswith("text/markdown")
    assert REPORT_FILE_NAME in report.headers["content-disposition"]
    assert "attachment" in report.headers["content-disposition"]
    assert report.text.startswith("# Rapport d'analyse Jarvis")


@pytest.mark.contract
def test_rejecting_the_export_keeps_the_report_locked():
    client, _ = analysed()
    response = post(client, "/api/analysis/pending/0/reject")
    assert response.status_code == 200
    assert response.json()["result"]["pending"][0]["status"] == "rejetée"
    assert client.get("/api/analysis/report").status_code == 403


@pytest.mark.contract
@pytest.mark.parametrize("decision", ["approve", "reject"])
def test_deciding_twice_or_on_an_unknown_index_is_refused(decision):
    client, _ = analysed()
    assert post(client, f"/api/analysis/pending/0/{decision}").status_code == 200
    again = post(client, f"/api/analysis/pending/0/{decision}")
    assert again.status_code == 409
    assert error_code(again) == "not_pending"
    assert post(client, f"/api/analysis/pending/7/{decision}").status_code == 409


@pytest.mark.contract
def test_deciding_without_any_result_is_refused():
    response = post(client_for(), "/api/analysis/pending/0/approve")
    assert response.status_code == 409


# --- saved analysis ---------------------------------------------------------------------------


@pytest.mark.contract
def test_the_fictitious_example_loads_without_building_the_model():
    factory = CountingFactory(fake_llm())
    client = client_for(factory=factory)
    response = post(client, "/api/analysis/example")
    assert response.status_code == 200
    view = response.json()
    assert view["status"] == "terminee"
    result = view["result"]
    assert result["saved"] is True
    assert "Analyse enregistrée" in result["saved_notice"]
    assert not result["answer"].startswith("> **")
    assert result["fictitious_agents"]
    assert factory.calls == 0


@pytest.mark.contract
def test_the_example_export_can_be_approved_then_downloaded():
    client = client_for()
    post(client, "/api/analysis/example")
    assert client.get("/api/analysis/report").status_code == 403
    assert post(client, "/api/analysis/pending/0/approve").status_code == 200
    assert client.get("/api/analysis/report").status_code == 200


@pytest.mark.contract
def test_a_saved_file_loads_back_as_a_saved_analysis():
    result, _ = successful_analysis([])
    client = client_for()
    response = post(client, "/api/analysis/saved", content=dumps_analysis(result).encode("utf-8"),
                    headers={"Content-Type": "application/json"})
    assert response.status_code == 200
    assert response.json()["result"]["saved"] is True


@pytest.mark.contract
@pytest.mark.parametrize("content", [b"{pas du json", b'{"format": "autre"}', "é".encode("latin-1")])
def test_an_unreadable_saved_file_is_refused_with_a_readable_message(content):
    response = post(client_for(), "/api/analysis/saved", content=content,
                    headers={"Content-Type": "application/json"})
    assert response.status_code == 400
    assert error_code(response) == "invalid_saved"
    message = response.json()["error"]["message"]
    assert message[:1].isupper()


@pytest.mark.contract
def test_a_saved_file_over_the_limit_is_refused():
    response = post(client_for(), "/api/analysis/saved", content=b" " * (2 * 1024 * 1024 + 1),
                    headers={"Content-Type": "application/json"})
    assert response.status_code == 413


@pytest.mark.contract
def test_a_successful_analysis_can_be_saved_as_json():
    client, view = analysed()
    assert view["result"]["can_save"] is True
    response = client.get("/api/analysis/saved-file")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    assert "analyse_jarvis.json" in response.headers["content-disposition"]
    assert loads_analysis(response.text).findings


@pytest.mark.contract
def test_nothing_to_save_without_a_successful_analysis():
    client = client_for()
    assert client.get("/api/analysis/saved-file").status_code == 409
    llm = RoutedFakeLLM(ACTIVE_SPECIALISTS, orchestrator=[rate_limit_error()])
    failed, _ = analysed(llm)
    response = failed.get("/api/analysis/saved-file")
    assert response.status_code == 409
    assert error_code(response) == "nothing_to_save"


@pytest.mark.contract
def test_json_responses_keep_untrusted_text_as_plain_strings():
    malicious = "[clic](https://evil.example) <img src=x onerror=alert(1)>"
    llm = RoutedFakeLLM(ACTIVE_SPECIALISTS, orchestrator=[
        tool_call("agent_bilan", call_id="o1", mission="Analyse le bilan."),
        text(malicious),
    ], bilan=[record({"type": "bon", "texte": malicious, "source": "bilan"})])
    client, view = analysed(llm)
    response = client.get("/api/analysis")
    assert response.headers["content-type"].startswith("application/json")
    assert all_findings(view)[0]["texte"] == malicious
    assert json.loads(response.text)["result"]["answer"].startswith(malicious)
