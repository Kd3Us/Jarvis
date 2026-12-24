"""CTR-06: the product is renamed Jarvis -> Echo in every name the code exposes.

HTTP headers (no former X-Jarvis accepted), API title, error base class (no
JarvisError alias), downloaded file names, user agents, PDF metadata, prompts,
loggers, analysis thread, temporary files. The ``jarvis_tests/`` folder keeps its name.
"""

import threading
from pathlib import Path

import api
import api_session
import make_bilan_pdf
import pytest
from agents import documents
from agents.report import REPORT_FILE_NAME
from agents.specialists import ACTIVE_SPECIALISTS
from externals_api import base_api
from fastapi.testclient import TestClient
from providers import together_provider
from services import error_translator
from services.temp_files import TempFileManager
from test_api import (
    BASE_URL,
    WAIT_SECONDS,
    BlockingLLM,
    CountingFactory,
    client_for,
    error_code,
    no_real_client,  # noqa: F401 - autouse fixture: no Groq client, no .env
    upload,
    wait_done,
)
from test_app import fake_llm

ROOT = Path(__file__).resolve().parents[1]
BILAN_PDF = ROOT / "data" / "bilan.pdf"
PROMPTS_DIR = ROOT / "backend" / "prompts"
FRONTEND_ORIGIN = "http://127.0.0.1:5173"


# --- 12. HTTP headers -------------------------------------------------------------------------


@pytest.mark.security
def test_a_post_with_the_echo_header_is_accepted():
    response = client_for().post("/api/analysis/example", headers={"X-Echo": "1"})
    assert response.status_code == 200, response.text


@pytest.mark.security
def test_the_former_jarvis_header_alone_is_refused():
    response = client_for().post("/api/analysis/example", headers={"X-Jarvis": "1"})
    assert response.status_code == 403
    assert error_code(response) == "missing_header"
    assert "X-Echo" in response.json()["error"]["message"]


@pytest.mark.security
def test_the_cors_preflight_allows_the_echo_headers():
    response = client_for().options("/api/analysis", headers={
        "Origin": FRONTEND_ORIGIN, "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type, x-echo, x-echo-filename"})
    assert response.status_code == 200, response.text
    allowed = response.headers["access-control-allow-headers"].lower()
    assert "x-echo" in allowed and "x-echo-filename" in allowed
    assert "jarvis" not in allowed


# --- 13. API title and error base class -------------------------------------------------------


@pytest.mark.unit
def test_the_api_title_is_echo():
    assert api.create_app(llm_factory=CountingFactory(fake_llm())).title == "Echo API"


@pytest.mark.unit
def test_the_errors_derive_from_echo_error_without_a_jarvis_alias():
    assert hasattr(error_translator, "EchoError")
    assert not hasattr(error_translator, "JarvisError")
    for name in ("AuthError", "RateLimitError", "ProviderTimeoutError", "ProviderUnavailableError",
                 "RequestTooLargeError", "CreditExhaustedError", "ModelAccessDeniedError", "ModelNotFoundError"):
        assert issubclass(getattr(error_translator, name), error_translator.EchoError), name


# --- 14. downloaded file names ----------------------------------------------------------------


@pytest.mark.unit
def test_the_downloaded_files_are_named_after_echo():
    assert REPORT_FILE_NAME == "rapport_echo.md"
    assert api.SAVED_FILE_NAME == "analyse_echo.json"


# --- 15. user agents (base_api and together_provider only) ------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize("module", [base_api, together_provider], ids=["base_api", "together_provider"])
def test_the_user_agents_are_named_after_echo(module):
    agent = module.USER_AGENT
    assert agent.lower().startswith("echo")
    assert "jarvis" not in agent.lower()
    assert "@" not in agent   # still a generic client name, no contact detail


# --- 16. data/bilan.pdf metadata --------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize("source", ["committed", "generator"])
def test_the_pdf_producer_is_echo(source):
    data = BILAN_PDF.read_bytes() if source == "committed" else make_bilan_pdf.build_pdf()
    assert b"/Producer (Echo backend/make_bilan_pdf.py)" in data
    assert b"Jarvis" not in data


# --- 17. prompts ------------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize("path", sorted(PROMPTS_DIR.glob("*.md")), ids=lambda p: p.name)
def test_the_prompt_files_do_not_name_jarvis(path):
    assert "jarvis" not in path.read_text(encoding="utf-8").lower()


@pytest.mark.unit
@pytest.mark.parametrize("spec", ACTIVE_SPECIALISTS, ids=lambda s: s["name"])
def test_the_specialist_prompts_name_echo(spec):
    prompt = spec["system_prompt"]
    assert "jarvis" not in prompt.lower()
    assert "Echo" in prompt


# --- internal names: loggers, analysis thread, temporary files, context variable --------------


@pytest.mark.unit
def test_the_api_loggers_are_named_after_echo():
    assert api.log.name == "echo.api"
    assert api_session.log.name == "echo.api"


@pytest.mark.integration
def test_the_analysis_thread_is_named_after_echo():
    llm = BlockingLLM(fake_llm())
    client = TestClient(api.create_app(llm_factory=CountingFactory(llm)), base_url=BASE_URL)
    assert upload(client).status_code == 202
    try:
        assert llm.started.wait(WAIT_SECONDS)
        names = {thread.name for thread in threading.enumerate()}
        assert "echo-analysis" in names
        assert "jarvis-analysis" not in names
    finally:
        llm.release.set()
        wait_done(client)


@pytest.mark.unit
def test_temporary_files_start_with_echo():
    with TempFileManager() as manager:
        assert manager.create(b"x").name.startswith("echo_")


@pytest.mark.unit
def test_the_documents_context_variable_is_named_after_echo():
    assert documents._CURRENT.name == "echo_documents"
