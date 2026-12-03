"""React screen API (backend/api.py): one test per security guard.

- Host: only 127.0.0.1 / localhost (DNS rebinding).
- Origin: only the local frontend (another site cannot drive the API).
- Every POST needs ``X-Jarvis: 1`` (forces a CORS preflight, refused for other sites).
- Human validation is enforced server side: no report without an approval.
- The PDF stays in memory; the Groq key and raw errors never reach a response.
"""

from __future__ import annotations

import builtins
import tempfile

import api
import pytest
from agents.saved_analysis import dumps_analysis
from api import create_app
from fastapi.testclient import TestClient
from test_api import (
    BASE_URL,
    SAMPLE,
    CountingFactory,
    analysed,
    client_for,
    error_code,
    no_real_client,  # noqa: F401 - autouse fixture: no Groq client, no .env
    post,
    upload,
    wait_done,
)
from test_app import fake_llm
from test_saved_analysis import successful_analysis

FRONTEND_ORIGINS = ("http://127.0.0.1:5173", "http://localhost:5173")
EVIL_ORIGIN = "https://evil.example"


def post_routes() -> list[tuple[str, dict]]:
    pdf = {"content": SAMPLE, "headers": {"Content-Type": "application/pdf", "X-Jarvis-Filename": "bilan.pdf"}}
    saved = {"content": b"{}", "headers": {"Content-Type": "application/json"}}
    return [
        ("/api/analysis", pdf),
        ("/api/analysis/example", {}),
        ("/api/analysis/saved", saved),
        ("/api/analysis/pending/0/approve", {}),
        ("/api/analysis/pending/0/reject", {}),
    ]


# --- listening address ------------------------------------------------------------------------


@pytest.mark.security
def test_the_api_listens_on_the_loopback_only():
    assert api.HOST == "127.0.0.1"


# --- Host -------------------------------------------------------------------------------------


@pytest.mark.security
@pytest.mark.parametrize("host", ["evil.example", "127.0.0.1.evil.example", "192.168.1.20:8000"])
def test_an_unknown_host_is_refused(host):
    client = client_for()
    response = client.get("/api/health", headers={"Host": host})
    assert response.status_code == 400


@pytest.mark.security
@pytest.mark.parametrize("base_url", ["http://127.0.0.1:8000", "http://localhost:8000"])
def test_the_local_hosts_are_accepted(base_url):
    client = TestClient(create_app(llm_factory=CountingFactory(fake_llm())), base_url=base_url)
    assert client.get("/api/health").status_code == 200


# --- Origin and CORS --------------------------------------------------------------------------


@pytest.mark.security
@pytest.mark.parametrize("path", ["/api/analysis", "/api/analysis/report", "/api/analysis/saved-file"])
def test_a_read_from_another_site_is_refused(path):
    response = client_for().get(path, headers={"Origin": EVIL_ORIGIN})
    assert response.status_code == 403
    assert error_code(response) == "origin_refused"
    assert "access-control-allow-origin" not in response.headers


@pytest.mark.security
@pytest.mark.parametrize(("path", "kwargs"), post_routes())
def test_a_post_from_another_site_is_refused_even_with_the_header(path, kwargs):
    llm = fake_llm()
    client = client_for(llm)
    headers = {**kwargs.get("headers", {}), "Origin": EVIL_ORIGIN}
    response = post(client, path, content=kwargs.get("content"), headers=headers)
    assert response.status_code == 403
    assert error_code(response) == "origin_refused"
    assert llm.calls == []
    assert client.get("/api/analysis").json()["status"] == "vide"


@pytest.mark.security
def test_a_cors_preflight_from_another_site_gets_no_permission():
    response = client_for().options("/api/analysis/example", headers={
        "Origin": EVIL_ORIGIN, "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "x-jarvis"})
    assert response.headers.get("access-control-allow-origin") is None


@pytest.mark.security
@pytest.mark.parametrize("origin", FRONTEND_ORIGINS)
def test_the_local_frontend_passes_the_cors_preflight(origin):
    response = client_for().options("/api/analysis/example", headers={
        "Origin": origin, "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "x-jarvis"})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin


@pytest.mark.security
@pytest.mark.parametrize("origin", FRONTEND_ORIGINS)
def test_the_local_frontend_can_post(origin):
    response = post(client_for(), "/api/analysis/example", headers={"Origin": origin})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin


# --- X-Jarvis header --------------------------------------------------------------------------


@pytest.mark.security
@pytest.mark.parametrize(("path", "kwargs"), post_routes())
@pytest.mark.parametrize("value", [None, "0", ""])
def test_a_post_without_the_jarvis_header_is_refused(path, kwargs, value):
    llm = fake_llm()
    client = client_for(llm)
    headers = dict(kwargs.get("headers", {}))
    if value is not None:
        headers["X-Jarvis"] = value
    response = client.post(path, content=kwargs.get("content"), headers=headers)
    assert response.status_code == 403
    assert error_code(response) == "missing_header"
    assert llm.calls == []
    assert client.get("/api/analysis").json()["status"] == "vide"


# --- human validation enforced by the server --------------------------------------------------


@pytest.mark.security
def test_no_report_without_any_analysis():
    response = client_for().get("/api/analysis/report")
    assert response.status_code == 403
    assert error_code(response) == "approval_required"


@pytest.mark.security
def test_no_report_before_the_export_is_approved():
    client, _ = analysed()
    response = client.get("/api/analysis/report")
    assert response.status_code == 403
    assert error_code(response) == "approval_required"


@pytest.mark.security
def test_no_report_after_the_export_is_rejected():
    client, _ = analysed()
    post(client, "/api/analysis/pending/0/reject")
    response = client.get("/api/analysis/report")
    assert response.status_code == 403
    assert error_code(response) == "approval_required"


@pytest.mark.security
def test_a_saved_file_claiming_an_approval_does_not_unlock_the_report():
    """Editing the JSON (status « approuvée ») must not replace the human decision."""
    result, _ = successful_analysis([])
    text = dumps_analysis(result).replace('"status": "en attente"', '"status": "approuvée"')
    assert '"approuvée"' in text
    client = client_for()
    response = post(client, "/api/analysis/saved", content=text.encode("utf-8"),
                    headers={"Content-Type": "application/json"})
    assert response.status_code == 200
    assert response.json()["result"]["report_available"] is False
    assert client.get("/api/analysis/report").status_code == 403


# --- PDF in memory, key and raw errors never shown --------------------------------------------


@pytest.mark.security
def test_the_uploaded_pdf_is_never_written_to_disk(monkeypatch):
    real_open = builtins.open

    def no_disk(*args, **kwargs):
        raise AssertionError("a temporary file was created")

    def read_only_open(file, mode="r", *args, **kwargs):
        if any(flag in mode for flag in "wax+"):
            raise AssertionError(f"file opened for writing: {file}")
        return real_open(file, mode, *args, **kwargs)

    client = client_for()
    for name in ("SpooledTemporaryFile", "NamedTemporaryFile", "TemporaryFile", "mkstemp"):
        monkeypatch.setattr(tempfile, name, no_disk)
    monkeypatch.setattr(builtins, "open", read_only_open)
    assert upload(client).status_code == 202
    view = wait_done(client)
    monkeypatch.undo()
    assert view["result"]["error"] is None


@pytest.mark.security
def test_the_groq_key_never_appears_in_a_response(monkeypatch):
    secret = "gsk_should_never_leak_42"
    monkeypatch.setenv("GROQ_KEY", secret)
    factory = CountingFactory(error=RuntimeError(f"invalid api key {secret}"))
    client = client_for(factory=factory)
    responses = [upload(client), client.get("/api/analysis"), client.get("/api/health")]
    assert all(secret not in r.text for r in responses)


@pytest.mark.security
def test_responses_forbid_content_sniffing():
    client, _ = analysed()
    post(client, "/api/analysis/pending/0/approve")
    for response in (client.get("/api/analysis"), client.get("/api/analysis/report")):
        assert response.headers["x-content-type-options"] == "nosniff"


@pytest.mark.security
def test_the_default_app_builds_no_model_and_reads_no_env_at_import(monkeypatch):
    calls = []
    monkeypatch.setattr(api, "build_default_llm", lambda: calls.append(1))
    client = TestClient(create_app(), base_url=BASE_URL)
    client.get("/api/analysis")
    post(client, "/api/analysis/example")
    assert calls == []
