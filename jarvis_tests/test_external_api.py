"""MVP-14: HTTP client of the public APIs (standard library only). No network: urlopen is faked."""

import io
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pytest
from externals_api import base_api, data_economie
from externals_api.base_api import DEFAULT_TIMEOUT_SECONDS, ExternalApiError, get_json
from externals_api.data_economie import (
    DATA_ECONOMIE_BASE_URL,
    SECTOR_RATIO_FIELDS,
    SECTOR_RATIOS_DATASET,
    fetch_sector_ratios,
)

BACKEND = Path(__file__).resolve().parents[1] / "backend"
BASE = "https://api.example.test/v1"


class FakeResponse(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()


def fake_urlopen(monkeypatch, body=b"{}", error=None):
    """Replace urlopen; returns the list of (request, timeout) it received."""
    calls = []

    def urlopen(request, timeout=None):
        calls.append((request, timeout))
        if error is not None:
            raise error
        return FakeResponse(body)

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    return calls


def http_error(code):
    return urllib.error.HTTPError(f"{BASE}/x", code, "error", {}, io.BytesIO(b""))


def query(request):
    return urllib.parse.parse_qs(urllib.parse.urlsplit(request.full_url).query)


# --- get_json -------------------------------------------------------------------------------------


@pytest.mark.unit
def test_get_json_returns_the_decoded_object_with_one_request_and_a_5_second_timeout(monkeypatch):
    calls = fake_urlopen(monkeypatch, body=b'{"results": [{"a": 1}]}')
    assert get_json(BASE, "/records", {"limit": 2}) == {"results": [{"a": 1}]}
    assert len(calls) == 1
    request, timeout = calls[0]
    assert timeout == DEFAULT_TIMEOUT_SECONDS == 5
    assert request.full_url.startswith(f"{BASE}/records?")


@pytest.mark.unit
def test_get_json_encodes_the_parameters(monkeypatch):
    calls = fake_urlopen(monkeypatch)
    get_json(BASE, "/records", {"where": 'classe_naf = "4669"', "limit": 3})
    request, _ = calls[0]
    assert " " not in request.full_url and '"' not in request.full_url
    assert query(request) == {"where": ['classe_naf = "4669"'], "limit": ["3"]}


@pytest.mark.unit
def test_get_json_sends_a_generic_user_agent(monkeypatch):
    calls = fake_urlopen(monkeypatch)
    get_json(BASE, "/records", {})
    request, _ = calls[0]
    assert request.get_header("User-agent") == base_api.USER_AGENT
    assert "@" not in base_api.USER_AGENT


@pytest.mark.unit
@pytest.mark.parametrize(("error", "code"), [
    (TimeoutError("timed out"), "timeout"),
    (urllib.error.URLError(TimeoutError("timed out")), "timeout"),
    (urllib.error.URLError("name resolution failed"), "network"),
    (ConnectionResetError("reset"), "network"),
    (http_error(429), "rate_limit"),
    (http_error(400), "http_400"),
    (http_error(404), "http_404"),
    (http_error(500), "http_500"),
    (http_error(503), "http_503"),
])
def test_network_and_http_failures_become_one_short_error(monkeypatch, error, code):
    calls = fake_urlopen(monkeypatch, error=error)
    with pytest.raises(ExternalApiError) as raised:
        get_json(BASE, "/records", {"where": "secret-value"})
    assert raised.value.code == code
    assert len(calls) == 1                                  # a single attempt, no retry
    message = str(raised.value)
    assert "://" not in message and "example" not in message and "secret-value" not in message


@pytest.mark.unit
@pytest.mark.parametrize(("body", "code"), [
    (b"", "empty"),
    (b"   \n", "empty"),
    (b"<html>maintenance</html>", "invalid"),
    (b"[1, 2]", "invalid"),
    (b"\xff\xfe\x00", "invalid"),
])
def test_empty_or_unreadable_answers_are_refused(monkeypatch, body, code):
    fake_urlopen(monkeypatch, body=body)
    with pytest.raises(ExternalApiError) as raised:
        get_json(BASE, "/records", {})
    assert raised.value.code == code


@pytest.mark.unit
def test_an_oversized_answer_is_refused(monkeypatch):
    fake_urlopen(monkeypatch, body=b'{"x": "' + b"a" * (base_api.MAX_RESPONSE_BYTES + 1) + b'"}')
    with pytest.raises(ExternalApiError) as raised:
        get_json(BASE, "/records", {})
    assert raised.value.code == "invalid"


@pytest.mark.security
def test_the_shared_fixture_blocks_any_real_request():
    # conftest.no_network is autouse: a real call would be a network error, never a request
    with pytest.raises(ExternalApiError) as raised:
        get_json(DATA_ECONOMIE_BASE_URL, "/catalog", {})
    assert raised.value.code == "network"


# --- data.economie.gouv.fr: sector ratios ---------------------------------------------------------


@pytest.mark.unit
def test_base_url_and_dataset_are_constants_of_the_code():
    assert DATA_ECONOMIE_BASE_URL == "https://data.economie.gouv.fr/api/explore/v2.1"
    assert SECTOR_RATIOS_DATASET == "ratios_inpi_bce_sectors"
    assert SECTOR_RATIO_FIELDS == (
        "part_ca_marge_brute", "part_ca_resultat_net", "credit_clients_jours", "credit_fournisseurs_jours",
    )


@pytest.mark.unit
def test_fetch_sector_ratios_asks_only_the_needed_fields_of_one_class(monkeypatch):
    payload = {"total_count": 1, "results": [{"exercice": "2030", "classe_ca": "*", "cohorte": 7}]}
    calls = fake_urlopen(monkeypatch, body=json.dumps(payload).encode())
    assert fetch_sector_ratios("4669") == payload["results"]
    request, _ = calls[0]
    assert request.full_url.startswith(
        f"{DATA_ECONOMIE_BASE_URL}/catalog/datasets/{SECTOR_RATIOS_DATASET}/records?"
    )
    params = query(request)
    assert params["where"] == ['classe_naf = "4669"']
    assert params["order_by"] == ["exercice desc"]
    assert params["limit"] == ["100"]
    fields = params["select"][0].split(",")
    assert fields[:3] == ["exercice", "classe_ca", "cohorte"]
    assert len(fields) == 3 + 4 * 3
    assert "credit_clients_jours_q50" in fields and "part_ca_marge_brute_q75" in fields


@pytest.mark.unit
def test_fetch_sector_ratios_returns_an_empty_list_for_an_unknown_class(monkeypatch):
    fake_urlopen(monkeypatch, body=b'{"total_count": 0, "results": []}')
    assert fetch_sector_ratios("9999") == []


@pytest.mark.unit
@pytest.mark.parametrize("body", [b'{"total_count": 0}', b'{"results": "x"}'])
def test_fetch_sector_ratios_refuses_an_answer_without_a_result_list(monkeypatch, body):
    fake_urlopen(monkeypatch, body=body)
    with pytest.raises(ExternalApiError) as raised:
        fetch_sector_ratios("4669")
    assert raised.value.code == "invalid"


@pytest.mark.security
@pytest.mark.parametrize("value", ["466", "46691", "46.6", '4669" OR 1=1', "4669\n", "٤٦٦٩", "", "abcd"])
def test_fetch_sector_ratios_refuses_anything_but_four_digits_before_any_request(monkeypatch, value):
    calls = fake_urlopen(monkeypatch)
    with pytest.raises(ValueError, match="classe NAF"):
        fetch_sector_ratios(value)
    assert calls == []


@pytest.mark.unit
def test_importing_the_clients_needs_no_environment_variable_and_no_dotenv():
    code = (
        "import sys, externals_api.data_economie, externals_api.base_api; "
        "print('dotenv' in sys.modules, 'requests' in sys.modules)"
    )
    env = {key: os.environ[key] for key in ("PATH", "SYSTEMROOT") if key in os.environ}
    out = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, env=env,
                         capture_output=True, text=True, check=True)
    assert out.stdout.split() == ["False", "False"]


@pytest.mark.unit
def test_the_module_reads_no_environment_variable():
    source = Path(data_economie.__file__).read_text(encoding="utf-8")
    source += Path(base_api.__file__).read_text(encoding="utf-8")
    assert "os.environ" not in source and "getenv" not in source and "load_dotenv" not in source
