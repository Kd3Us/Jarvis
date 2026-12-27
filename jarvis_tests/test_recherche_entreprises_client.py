"""BEN-01: HTTP client of the API Recherche d'entreprises (externals_api/recherche_entreprises.py).

Recorded real answers (fixtures/recherche_entreprises), never the network: ``get`` is a fake,
or ``urlopen`` is faked to check what the real ``get_json`` sends.
Facts of the official documentation (openapi.json, read on 2026-12-27): a query of exactly
9 or 14 digits is a direct SIREN / SIRET search; ``minimal=true`` leaves out the secondary
fields, ``include`` asks for some of them back (``dirigeants`` is never asked for).
"""

import copy
import urllib.error

import pytest
from company_fakes import (
    LA_POSTE_SIREN,
    LA_POSTE_SIRET,
    UNASSIGNED_SIREN,
    FakeGet,
    empty_answer,
    recorded,
)
from externals_api.base_api import DEFAULT_TIMEOUT_SECONDS, USER_AGENT, ExternalApiError
from externals_api.recherche_entreprises import (
    KEPT_FIELDS,
    RECHERCHE_ENTREPRISES_BASE_URL,
    SEARCH_PATH,
    fetch_company,
    search_params,
)
from test_external_api import fake_urlopen, http_error, query

EXPECTED_FIELDS = ("siren", "activite_principale", "nature_juridique", "tranche_effectif_salarie",
                   "annee_tranche_effectif_salarie", "etat_administratif", "region")
PERSONAL = ("NOM FICTIF", "PRENOM FICTIF", "1 RUE FICTIVE")


def with_personal_data(answer: dict) -> dict:
    """The recorded answer with invented names, address and managers added back in."""
    answer = copy.deepcopy(answer)
    result = answer["results"][0]
    result["nom_complet"] = "NOM FICTIF"
    result["nom_raison_sociale"] = "NOM FICTIF"
    result["dirigeants"] = [{"nom": "NOM FICTIF", "prenoms": "PRENOM FICTIF", "annee_de_naissance": "1970",
                             "type_dirigeant": "personne physique"}]
    result["siege"]["adresse"] = "1 RUE FICTIVE"
    return answer


# --- address and parameters --------------------------------------------------------------------------


@pytest.mark.unit
def test_the_address_is_the_official_one_and_a_constant():
    assert RECHERCHE_ENTREPRISES_BASE_URL == "https://recherche-entreprises.api.gouv.fr"
    assert SEARCH_PATH == "/search"


@pytest.mark.unit
def test_a_siren_asks_for_the_minimal_answer_with_the_head_office_only():
    assert search_params(LA_POSTE_SIREN) == {"q": LA_POSTE_SIREN, "minimal": "true", "include": "siege",
                                             "per_page": 1}


@pytest.mark.unit
def test_a_siret_also_asks_for_its_matching_establishment_only():
    assert search_params(LA_POSTE_SIRET) == {
        "q": LA_POSTE_SIRET, "minimal": "true", "include": "siege,matching_etablissements",
        "per_page": 1, "limite_matching_etablissements": 1,
    }


@pytest.mark.security
@pytest.mark.parametrize("identifier", [LA_POSTE_SIREN, LA_POSTE_SIRET])
def test_the_managers_are_never_asked_for(identifier):
    params = search_params(identifier)
    assert params["minimal"] == "true"
    assert "dirigeants" not in params["include"]


@pytest.mark.unit
def test_fetch_sends_one_get_to_the_search_path():
    get = FakeGet(recorded("la_poste_siren"))
    fetch_company(LA_POSTE_SIREN, get=get)
    assert get.calls == [(RECHERCHE_ENTREPRISES_BASE_URL, SEARCH_PATH, search_params(LA_POSTE_SIREN))]


@pytest.mark.security
def test_the_real_transport_sends_the_query_with_a_5_second_timeout_and_the_generic_user_agent(monkeypatch):
    calls = fake_urlopen(monkeypatch, body=b'{"results": [], "total_results": 0}')
    assert fetch_company(LA_POSTE_SIREN) is None
    assert len(calls) == 1
    request, timeout = calls[0]
    assert timeout == DEFAULT_TIMEOUT_SECONDS == 5
    assert request.full_url.startswith("https://recherche-entreprises.api.gouv.fr/search?")
    assert query(request) == {"q": [LA_POSTE_SIREN], "minimal": ["true"], "include": ["siege"], "per_page": ["1"]}
    assert request.get_header("User-agent") == USER_AGENT == "echo-demo"


@pytest.mark.security
@pytest.mark.parametrize("identifier", ["", "35600000", "3560000000", "356 000 000", "35600000A", "356000000\n",
                                        "356000000&q=x", None, 356000000])
def test_anything_else_than_9_or_14_digits_is_refused_before_any_request(identifier):
    get = FakeGet(recorded("la_poste_siren"))
    with pytest.raises(ValueError):
        fetch_company(identifier, get=get)
    assert get.calls == []


@pytest.mark.security
def test_no_test_reaches_the_network():
    """conftest.py blocks urlopen: the client sees a network error, never a real answer."""
    with pytest.raises(ExternalApiError) as error:
        fetch_company(LA_POSTE_SIREN)
    assert error.value.code == "network"


# --- answer: kept fields only ------------------------------------------------------------------------


@pytest.mark.unit
def test_the_recorded_siren_answer_gives_the_kept_fields():
    assert KEPT_FIELDS == EXPECTED_FIELDS
    assert fetch_company(LA_POSTE_SIREN, get=FakeGet(recorded("la_poste_siren"))) == {
        "siren": "356000000",
        "activite_principale": "53.10Z",
        "nature_juridique": "5510",
        "tranche_effectif_salarie": "53",
        "annee_tranche_effectif_salarie": "2024",
        "etat_administratif": "A",
        "region": "11",
    }


@pytest.mark.unit
def test_the_naf_2025_field_is_never_kept():
    company = fetch_company(LA_POSTE_SIREN, get=FakeGet(recorded("la_poste_siren")))
    assert "53.10Y" not in company.values()
    assert set(company) == set(EXPECTED_FIELDS)


@pytest.mark.unit
def test_a_siret_takes_the_region_of_its_matching_establishment():
    answer = recorded("la_poste_siret")
    answer["results"][0]["siege"]["region"] = "84"                     # head office elsewhere
    answer["results"][0]["matching_etablissements"][0]["region"] = "53"
    company = fetch_company(LA_POSTE_SIRET, get=FakeGet(answer))
    assert company["region"] == "53"
    assert company["siren"] == LA_POSTE_SIREN


@pytest.mark.unit
def test_a_siret_without_its_establishment_in_the_answer_has_no_region():
    answer = recorded("la_poste_siret")
    answer["results"][0]["matching_etablissements"] = []
    answer["results"][0]["siege"]["siret"] = "35600000000055"          # not the SIRET asked for
    assert fetch_company(LA_POSTE_SIRET, get=FakeGet(answer))["region"] is None


@pytest.mark.security
@pytest.mark.parametrize("name", ["la_poste_siren", "la_poste_siret"])
def test_names_address_and_managers_of_the_answer_are_dropped(name):
    identifier = LA_POSTE_SIREN if name == "la_poste_siren" else LA_POSTE_SIRET
    company = fetch_company(identifier, get=FakeGet(with_personal_data(recorded(name))))
    assert set(company) == set(EXPECTED_FIELDS)
    assert not any(text in repr(company) for text in PERSONAL)


@pytest.mark.security
def test_a_field_of_an_unexpected_type_becomes_none():
    answer = recorded("la_poste_siren")
    answer["results"][0]["nature_juridique"] = 5510
    answer["results"][0]["tranche_effectif_salarie"] = ["53"]
    answer["results"][0]["siege"]["region"] = {"code": "11"}
    company = fetch_company(LA_POSTE_SIREN, get=FakeGet(answer))
    assert company["nature_juridique"] is None
    assert company["tranche_effectif_salarie"] is None
    assert company["region"] is None


# --- not found ---------------------------------------------------------------------------------------


@pytest.mark.unit
def test_an_empty_answer_is_not_found():
    assert fetch_company(LA_POSTE_SIREN, get=FakeGet(empty_answer())) is None


@pytest.mark.unit
def test_the_recorded_shell_of_an_unassigned_number_is_not_found():
    """Real answer: total_results 1, every business field null."""
    assert recorded("siren_non_attribue")["total_results"] == 1
    assert fetch_company(UNASSIGNED_SIREN, get=FakeGet(recorded("siren_non_attribue"))) is None


@pytest.mark.security
def test_an_answer_about_another_siren_is_not_found():
    assert fetch_company("552100554", get=FakeGet(recorded("la_poste_siren"))) is None


# --- errors ------------------------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize("answer", [{"results": "x"}, {"total_results": 1}, {"results": ["x"]}])
def test_an_unexpected_structure_is_an_unreadable_answer(answer):
    with pytest.raises(ExternalApiError) as error:
        fetch_company(LA_POSTE_SIREN, get=FakeGet(answer))
    assert error.value.code == "invalid"


@pytest.mark.unit
@pytest.mark.parametrize(("failure", "code"), [
    (http_error(429), "rate_limit"),
    (http_error(503), "http_503"),
    (TimeoutError("timed out"), "timeout"),
    (urllib.error.URLError("unreachable"), "network"),
])
def test_transport_errors_come_out_as_external_api_errors(monkeypatch, failure, code):
    fake_urlopen(monkeypatch, error=failure)
    with pytest.raises(ExternalApiError) as error:
        fetch_company(LA_POSTE_SIREN)
    assert error.value.code == code
    assert LA_POSTE_SIREN not in str(error.value)


@pytest.mark.security
def test_an_answer_over_the_size_limit_is_refused(monkeypatch):
    fake_urlopen(monkeypatch, body=b'{"results": [' + b" " * 1_000_001 + b"]}")
    with pytest.raises(ExternalApiError) as error:
        fetch_company(LA_POSTE_SIREN)
    assert error.value.code == "invalid"
