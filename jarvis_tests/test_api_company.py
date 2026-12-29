"""BEN-01: company routes of the React screen API. Fake LLM, fake lookup transport, no network.

- POST /api/company {"id": "<SIREN|SIRET>"}: the profile (NAF code, legal form, headcount, region), or a
  clear error with the manual path.
- GET /api/naf-2025?code=46.39Y (BEN-06): what a code of the NAF 2025 is in the NAF rév. 2.
- POST /api/analysis: optional ``X-Echo-Siren`` and ``X-Echo-Naf``, checked before anything
  starts; the server does the lookup itself (never trusts an origin sent by the client).
"""

from __future__ import annotations

import logging
from urllib.parse import quote

import pytest
from agents.naf_choice import (
    CONVERTED_NAF_LINE,
    FICTITIOUS_DOCUMENT_LINE,
    LOOKUP_FAILED_LINE,
    PICKED_NAF_LINE,
    SIRENE_NAF_LINE,
    USER_NAF_LINE,
)
from api import create_app
from company_fakes import (
    BAD_KEY_SIREN,
    LA_POSTE_SIREN,
    LA_POSTE_SIRET,
    UNASSIGNED_SIREN,
    Clock,
    FakeFetch,
    Today,
    la_poste_fields,
)
from externals_api.base_api import ExternalApiError
from extraction_fakes import table_line
from fastapi.testclient import TestClient
from pdf_samples import make_text_pdf
from services.company_lookup import MANUAL_PATH, CompanyLookup
from test_api import (  # noqa: F401
    BASE_URL,
    ECHO,
    SAMPLE,
    CountingFactory,
    error_code,
    no_real_client,
    wait_done,
)
from test_app import fake_llm

REAL_PDF = make_text_pdf([["Société Exemple SAS", "SIREN : 356 000 000",
                           ("Comptes annuels - exercices clos le 31/12/2025 (N) et le 31/12/2024 (N-1). "
                            "Montants en euros."),
                           table_line("Poste", "N (2025)", "N-1 (2024)"),
                           table_line("Disponibilités", "12", "200")]])
FRONTEND = "http://127.0.0.1:5173"


def build(answers=None, error=None, factory=None):
    fetch = FakeFetch(answers if answers is not None else {LA_POSTE_SIREN: la_poste_fields(),
                                                           LA_POSTE_SIRET: la_poste_fields()}, error=error)
    lookup = CompanyLookup(fetch=fetch, clock=Clock(), today=Today())
    factory = factory or CountingFactory(fake_llm())
    client = TestClient(create_app(llm_factory=factory, company_lookup=lookup), base_url=BASE_URL)
    return client, fetch, factory


def start(client, data=SAMPLE, **headers):
    all_headers = {**ECHO, "Content-Type": "application/pdf", "X-Echo-Filename": quote("bilan.pdf"), **headers}
    return client.post("/api/analysis", content=data, headers=all_headers)


def answer_after(client, response) -> str:
    assert response.status_code == 202, response.text
    view = wait_done(client)
    assert view["result"]["error"] is None, view["result"]["error"]
    return view["result"]["answer"]


# --- POST /api/company -------------------------------------------------------------------------------


@pytest.mark.contract
def test_a_siren_gives_the_company_profile():
    client, fetch, factory = build()
    response = client.post("/api/company", json={"id": "356 000 000"}, headers=ECHO)
    assert response.status_code == 200
    assert response.json() == {"company": {
        "siren": LA_POSTE_SIREN,
        "code_naf": "53.10Z",
        "nomenclature": "rév. 2",
        "naf_transmis": True,
        "conversion": None,
        "forme_juridique": {"code": "5510", "libelle": "Société anonyme à conseil d'administration"},
        "effectif": {"code": "53", "libelle": "10 000 salariés et plus", "annee": "2024"},
        "region": {"code": "11", "libelle": "Île-de-France"},
        "active": True,
        "consulte_le": "2026-12-27",
    }}
    assert fetch.calls == [LA_POSTE_SIREN]
    assert factory.calls == 0                                        # no model for a lookup


@pytest.mark.contract
def test_a_siret_is_accepted():
    client, fetch, _ = build()
    assert client.post("/api/company", json={"id": LA_POSTE_SIRET}, headers=ECHO).status_code == 200
    assert fetch.calls == [LA_POSTE_SIRET]


@pytest.mark.contract
def test_a_second_lookup_uses_the_cache():
    client, fetch, _ = build()
    client.post("/api/company", json={"id": LA_POSTE_SIREN}, headers=ECHO)
    client.post("/api/company", json={"id": LA_POSTE_SIREN}, headers=ECHO)
    assert fetch.calls == [LA_POSTE_SIREN]


@pytest.mark.contract
@pytest.mark.parametrize("params", [{"id": BAD_KEY_SIREN}, {"id": "12345"}, {"id": ""}, {}])
def test_a_wrong_identifier_is_refused_before_any_call(params):
    client, fetch, _ = build()
    response = client.post("/api/company", json=params, headers=ECHO)
    assert response.status_code == 400
    assert error_code(response) == "invalid_identifier"
    assert "SIREN" in response.json()["error"]["message"]
    assert fetch.calls == []


@pytest.mark.contract
def test_an_unknown_company_says_so_with_the_manual_path():
    client, _, _ = build(answers={})
    response = client.post("/api/company", json={"id": UNASSIGNED_SIREN}, headers=ECHO)
    assert response.status_code == 404
    assert error_code(response) == "company_not_found"
    assert response.json()["error"]["message"].endswith(MANUAL_PATH)


@pytest.mark.contract
@pytest.mark.parametrize("failure", [
    ExternalApiError("timeout", "délai dépassé"),
    ExternalApiError("network", "réseau indisponible"),
    ExternalApiError("rate_limit", "trop de requêtes (HTTP 429)"),
    ExternalApiError("invalid", "réponse illisible"),
])
def test_a_failing_api_gives_a_clear_message_and_the_manual_path(failure):
    client, _, _ = build(error=failure)
    response = client.post("/api/company", json={"id": LA_POSTE_SIREN}, headers=ECHO)
    assert response.status_code == 503
    assert error_code(response) == "company_lookup_unavailable"
    message = response.json()["error"]["message"]
    assert message.endswith(MANUAL_PATH)
    assert LA_POSTE_SIREN not in message


@pytest.mark.security
def test_the_lookup_route_refuses_another_origin():
    client, fetch, _ = build()
    response = client.post("/api/company", json={"id": LA_POSTE_SIREN}, headers={**ECHO, "Origin": "https://evil.example"})
    assert response.status_code == 403
    assert fetch.calls == []


@pytest.mark.security
def test_the_company_headers_are_allowed_by_cors():
    client, _, _ = build()
    response = client.options("/api/analysis", headers={
        "Origin": FRONTEND, "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type,x-echo,x-echo-filename,x-echo-siren,x-echo-naf"})
    assert response.status_code == 200
    allowed = response.headers["access-control-allow-headers"].lower()
    assert "x-echo-siren" in allowed and "x-echo-naf" in allowed


@pytest.mark.security
def test_the_lookup_logs_never_contain_the_siren(caplog):
    caplog.set_level(logging.DEBUG)
    client, _, _ = build()
    client.post("/api/company", json={"id": LA_POSTE_SIREN}, headers=ECHO)
    assert not any(LA_POSTE_SIREN in record.getMessage() for record in caplog.records)


# --- NAF 2025 (BEN-06) ---------------------------------------------------------------------------------


@pytest.mark.contract
def test_the_profile_of_a_company_in_naf_2025_gives_the_activities_to_choose_from():
    client, _, factory = build(answers={LA_POSTE_SIREN: la_poste_fields(activite_principale="47.24Y")})
    company = client.post("/api/company", json={"id": LA_POSTE_SIREN}, headers=ECHO).json()["company"]
    assert (company["code_naf"], company["nomenclature"], company["naf_transmis"]) == ("47.24Y", "2025", False)
    assert company["conversion"]["compared_class"] is None
    assert [old["code"] for old in company["conversion"]["equivalents"]] == ["10.71B", "47.24Z", "47.81Z", "47.91B", "47.99A", "47.99B"]
    assert factory.calls == 0


@pytest.mark.contract
@pytest.mark.parametrize("typed", ["46.39Y", " 46.39y "])
def test_a_naf_2025_code_is_explained_without_any_call(typed):
    client, fetch, factory = build()
    response = client.get("/api/naf-2025", params={"code": typed})
    assert response.status_code == 200
    assert response.json() == company_conversion("46.39Y") and response.json()["compared_class"] == "46.39"
    assert fetch.calls == [] and factory.calls == 0


def company_conversion(code: str) -> dict:
    """The same object as in the profile of a company: the screen has one component for both."""
    client, _, _ = build(answers={LA_POSTE_SIREN: la_poste_fields(activite_principale=code)})
    return client.post("/api/company", json={"id": LA_POSTE_SIREN}, headers=ECHO).json()["company"]["conversion"]


@pytest.mark.contract
@pytest.mark.parametrize(("code", "status", "error"), [
    ("46.39", 400, "invalid_naf"), ("", 400, "invalid_naf"), ("46.39Y<script>", 400, "invalid_naf"),
    ("46.39B", 404, "naf_not_found"),        # a code of the old version has nothing to convert
    ("99.99Y", 404, "naf_not_found"),
])
def test_what_is_not_a_naf_2025_code_is_refused(code, status, error):
    client, _, _ = build()
    response = client.get("/api/naf-2025", params={"code": code})
    assert (response.status_code, error_code(response)) == (status, error)
    assert "script" not in response.json()["error"]["message"]


@pytest.mark.integration
def test_a_typed_naf_2025_code_is_converted_for_the_analysis():
    client, fetch, _ = build()
    answer = answer_after(client, start(client, data=REAL_PDF, **{"X-Echo-Naf": "46.39Y"}))
    assert USER_NAF_LINE.format(code="46.39Y") in answer
    assert CONVERTED_NAF_LINE.format(code="46.39Y", naf_class="46.39", edition="octobre 2026") in answer
    assert fetch.calls == []


@pytest.mark.integration
def test_the_activity_picked_on_the_screen_goes_to_the_report_with_the_code_that_was_read():
    client, fetch, _ = build(answers={LA_POSTE_SIREN: la_poste_fields(activite_principale="47.24Y")})
    answer = answer_after(client, start(client, data=REAL_PDF, **{"X-Echo-Siren": LA_POSTE_SIREN, "X-Echo-Naf": "47.24Y>47.81Z"}))
    assert PICKED_NAF_LINE.format(code="47.81Z", read_code="47.24Y", edition="octobre 2026") in answer
    assert fetch.calls == []


@pytest.mark.contract
@pytest.mark.parametrize("naf", ["47.24Y>62.01Z", "46.39B>46.39A", "47.24Y>", "46.71Y"])
def test_a_wrong_pick_or_a_code_that_does_not_exist_starts_nothing(naf):
    client, fetch, factory = build()
    response = start(client, data=REAL_PDF, **{"X-Echo-Naf": naf})
    assert (response.status_code, error_code(response)) == (400, "invalid_naf")
    assert fetch.calls == [] and factory.calls == 0


@pytest.mark.integration
def test_the_siren_of_a_real_document_works_after_the_switch():
    client, fetch, _ = build(answers={LA_POSTE_SIREN: la_poste_fields(activite_principale="53.10Y")})
    answer = answer_after(client, start(client, data=REAL_PDF))
    assert fetch.calls == [LA_POSTE_SIREN]
    assert CONVERTED_NAF_LINE.format(code="53.10Y", naf_class="53.10", edition="octobre 2026") in answer


# --- POST /api/analysis with a SIREN or a NAF code ----------------------------------------------------


@pytest.mark.contract
@pytest.mark.parametrize(("headers", "code"), [
    ({"X-Echo-Naf": "4639"}, "invalid_naf"),
    ({"X-Echo-Naf": "46.69C; x"}, "invalid_naf"),
    ({"X-Echo-Siren": BAD_KEY_SIREN}, "invalid_identifier"),
    ({"X-Echo-Siren": "abc"}, "invalid_identifier"),
])
def test_a_wrong_header_is_refused_before_the_analysis_starts(headers, code):
    client, fetch, factory = build()
    response = start(client, **headers)
    assert response.status_code == 400
    assert error_code(response) == code
    assert factory.calls == 0
    assert fetch.calls == []
    assert client.get("/api/analysis").json()["status"] != "en_cours"


@pytest.mark.integration
def test_a_typed_naf_code_is_used_without_any_lookup():
    client, fetch, _ = build()
    answer = answer_after(client, start(client, data=REAL_PDF, **{"X-Echo-Naf": "46.69C",
                                                                   "X-Echo-Siren": LA_POSTE_SIREN}))
    assert USER_NAF_LINE.format(code="46.69C") in answer
    assert fetch.calls == []


@pytest.mark.integration
def test_the_demo_pdf_never_gets_sirene_data_even_with_a_typed_siren():
    client, fetch, _ = build()
    answer = answer_after(client, start(client, **{"X-Echo-Siren": LA_POSTE_SIREN}))
    assert FICTITIOUS_DOCUMENT_LINE in answer
    assert fetch.calls == []


@pytest.mark.integration
def test_the_demo_pdf_with_nothing_typed_is_unchanged():
    client, fetch, _ = build()
    answer = answer_after(client, start(client))
    assert FICTITIOUS_DOCUMENT_LINE not in answer
    assert "Sirene" not in answer
    assert fetch.calls == []


@pytest.mark.integration
def test_the_siren_of_a_real_document_is_looked_up_by_the_server():
    client, fetch, _ = build()
    answer = answer_after(client, start(client, data=REAL_PDF))
    assert fetch.calls == [LA_POSTE_SIREN]
    assert SIRENE_NAF_LINE.format(code="53.10Z", date="27/12/2026") in answer


@pytest.mark.integration
def test_a_typed_siren_is_looked_up_for_a_real_document():
    client, fetch, _ = build()
    answer_after(client, start(client, data=REAL_PDF, **{"X-Echo-Siren": "356 000 000 00048"}))
    assert fetch.calls == [LA_POSTE_SIRET]


@pytest.mark.integration
def test_a_failing_lookup_does_not_stop_the_analysis():
    client, _, _ = build(error=ExternalApiError("timeout", "délai dépassé"))
    answer = answer_after(client, start(client, data=REAL_PDF))
    assert LOOKUP_FAILED_LINE.format(reason="service indisponible") in answer


@pytest.mark.security
def test_the_analysis_logs_never_contain_the_siren(caplog):
    caplog.set_level(logging.DEBUG)
    client, _, _ = build()
    answer_after(client, start(client, data=REAL_PDF, **{"X-Echo-Siren": LA_POSTE_SIREN}))
    assert not any(LA_POSTE_SIREN in record.getMessage() for record in caplog.records)
