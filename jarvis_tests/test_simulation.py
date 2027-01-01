"""UX-09: « Et si… ? », the margins with other prices, quantities or costs (services/simulation.py, POST /api/simulate).

Pure arithmetic: no model is called, and neither the balance sheet nor the report changes. The expected figures of the
demo company were computed by hand (revenue 7 200 000, goods 5 760 000, other costs 1 280 000, operating income 65 000).
Written before the implementation (D13).
"""

from __future__ import annotations

import copy
import json
import logging

import pytest
from extraction_fakes import MappingLLM, demo_fields, load_fixture
from fakes import FakeLLMProvider
from fastapi.testclient import TestClient
from indicators import compute
from services.simulation import (
    LEVERS,
    MAX_CHANGE_PCT,
    SimulationUnavailable,
    read_levers,
    simulate,
)
from test_api import BASE_URL, ECHO, client_for, error_code, no_real_client, post  # noqa: F401 - autouse fixture
from test_end_to_end_integration import analysed, client_with, v2

GROSS, OPERATING = "profitability.gross_margin_pct", "profitability.operating_margin_pct"
URL = "/api/simulate"


def sheet(**changes) -> dict:
    """The balance sheet of the demo company. ``changes``: line of the income statement -> value, or None if missing."""
    data = load_fixture("balance_sheet_demo.json")
    for name, value in changes.items():
        entry = data["income_statement"][name]["n"]
        entry.update({"value": value} if value is not None else
                     {"status": "missing", "value": None, "source": None, "reason": "absent"})
    return data


def figures(result: dict, side: str = "simulated") -> dict:
    amounts = {line["id"]: line[side] for line in result["amounts"]}
    return {**amounts, **{line["indicator_id"]: line[side]["number"] for line in result["indicators"]}}


# --- 1. the arithmetic --------------------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize(("levers", "revenue", "goods", "gross", "operating", "gross_pct", "operating_pct"), [
    ({}, 7_200_000, 5_760_000, 1_440_000, 65_000, 20.00, 0.90),
    ({"selling_price_pct": 3}, 7_416_000, 5_760_000, 1_656_000, 281_000, 22.33, 3.79),
    ({"purchase_cost_pct": -2}, 7_200_000, 5_644_800, 1_555_200, 180_200, 21.60, 2.50),
    ({"volume_pct": -10}, 6_480_000, 5_184_000, 1_296_000, -79_000, 20.00, -1.22),
    ({"other_costs_pct": 10}, 7_200_000, 5_760_000, 1_440_000, -63_000, 20.00, -0.88),
    ({"selling_price_pct": 5, "volume_pct": -5}, 7_182_000, 5_472_000, 1_710_000, 335_000, 23.81, 4.66),
])
def test_each_lever_moves_the_amounts_it_should(levers, revenue, goods, gross, operating, gross_pct, operating_pct):
    result = simulate(sheet(), levers)
    assert figures(result) == {"revenue": revenue, "cost_of_goods_sold": goods, "gross_profit": gross,
                               "other_costs": pytest.approx(1_280_000 * (1 + levers.get("other_costs_pct", 0) / 100)),
                               "operating_income": operating, GROSS: gross_pct, OPERATING: operating_pct}
    # The real side never moves, and it is the one of the report
    assert figures(result, "real") == figures(simulate(sheet(), {}))
    assert result["levers"] == {name: float(levers.get(name, 0)) for name in LEVERS}


@pytest.mark.unit
def test_the_margins_are_those_of_the_indicator_library():
    data = sheet()
    result = simulate(data, {})
    for line in result["indicators"]:
        assert line["real"] == line["simulated"] == compute(line["indicator_id"], data, "n").value
    assert [line["indicator_id"] for line in result["indicators"]] == [GROSS, OPERATING]


@pytest.mark.security
def test_the_balance_sheet_is_never_changed():
    data = sheet()
    before = copy.deepcopy(data)
    simulate(data, dict.fromkeys(LEVERS, 12.5))
    assert data == before


@pytest.mark.unit
def test_a_balance_sheet_in_thousands_of_euros():
    data = sheet()
    data["document"]["unit_multiplier"]["value"] = 1000
    assert figures(simulate(data, {}))["revenue"] == 7_200_000_000
    assert simulate(data, {})["currency"] == "EUR"
    data["document"]["currency"] = {"status": "missing", "value": None, "source": None, "reason": "absente"}
    assert simulate(data, {})["currency"] is None


# --- 2. what is missing is said, never replaced -----------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize("line", ["revenue", "cost_of_goods_sold"])
def test_without_the_sales_or_the_goods_there_is_no_simulation(line):
    with pytest.raises(SimulationUnavailable) as refusal:
        simulate(sheet(**{line: None}), {})
    assert "bilan" in str(refusal.value)


@pytest.mark.unit
def test_without_the_operating_income_only_the_gross_margin_is_simulated():
    result = simulate(sheet(operating_income=None), {"selling_price_pct": 3})
    assert [line["indicator_id"] for line in result["indicators"]] == [GROSS]
    assert {line["id"] for line in result["amounts"]} == {"revenue", "cost_of_goods_sold", "gross_profit"}
    assert result["unavailable_levers"] == ["other_costs_pct"]


@pytest.mark.unit
@pytest.mark.parametrize("line", ["external_charges", "personnel_costs"])
def test_a_lever_without_its_lines_is_not_offered(line):
    data = sheet(**{line: None})
    result = simulate(data, {"selling_price_pct": 3})
    assert result["unavailable_levers"] == ["other_costs_pct"]
    assert figures(result)[OPERATING] == 3.79 and "other_costs" not in figures(result)
    with pytest.raises(SimulationUnavailable):
        simulate(data, {"other_costs_pct": 5})


@pytest.mark.unit
def test_an_inconsistent_line_is_not_used():
    """The report does not compute with a line at fault (DAT-02): neither does the simulation."""
    with pytest.raises(SimulationUnavailable):
        simulate(sheet(revenue=7_300_000), {})      # the total of the operating income does not follow any more


@pytest.mark.unit
@pytest.mark.parametrize("line", ["external_charges", "personnel_costs"])
def test_a_charge_read_as_negative_is_not_simulated(line):
    """CTR-01 rule 4. The total cannot catch it when another charge is missing: 10 % more costs then raised the margin."""
    amount = sheet()["income_statement"][line]["n"]["value"]
    result = simulate(sheet(**{line: -amount, "depreciation": None}), {"selling_price_pct": 3})
    assert result["unavailable_levers"] == ["other_costs_pct"] and "other_costs" not in figures(result)
    assert figures(result)[OPERATING] == 3.79


@pytest.mark.unit
def test_a_balance_sheet_in_millions_keeps_its_margins():
    data = sheet()
    for section in (data["balance_sheet"], data["income_statement"]):
        _divide(section, 1_000_000)
    data["document"]["unit_multiplier"]["value"] = 1_000_000
    for levers in ({}, {"selling_price_pct": 3}, {"other_costs_pct": 1}):
        assert figures(simulate(data, levers)) == pytest.approx(figures(simulate(sheet(), levers)))


def _divide(node: dict, by: int) -> None:
    for name, child in node.items():
        if name == "value" and isinstance(child, (int, float)):
            node[name] = child / by
        elif isinstance(child, dict):
            _divide(child, by)


@pytest.mark.unit
@pytest.mark.parametrize("revenue", [0, -20_000])
def test_a_company_without_sales_has_no_margin(revenue):
    total = revenue + 20_000
    data = sheet(revenue=revenue, total_operating_income=total, operating_income=total - 7_155_000)
    with pytest.raises(SimulationUnavailable):
        simulate(data, {})


# --- 3. the levers -----------------------------------------------------------------------------------------------------


@pytest.mark.unit
def test_the_levers_are_read_strictly():
    assert read_levers({}) == dict.fromkeys(LEVERS, 0.0)
    assert read_levers({"volume_pct": -2.5})["volume_pct"] == -2.5
    assert read_levers({"volume_pct": MAX_CHANGE_PCT})["volume_pct"] == MAX_CHANGE_PCT
    for wrong in ({"volume_pct": "3"}, {"volume_pct": True}, {"volume_pct": None}, {"volume_pct": float("nan")},
                  {"volume_pct": float("inf")}, {"volume_pct": MAX_CHANGE_PCT + 0.1}, {"volume_pct": -MAX_CHANGE_PCT - 1},
                  {"volume_pct": 10 ** 400}, {"net_income": 3}, [], "3", None):
        with pytest.raises(ValueError):
            read_levers(wrong)


# --- 4. the route ------------------------------------------------------------------------------------------------------------


def ask(client: TestClient, body: object = None, **headers):
    return client.post(URL, content=json.dumps(body if body is not None else {}),
                       headers={**ECHO, "Content-Type": "application/json", **headers})


@pytest.mark.integration
def test_after_an_analysis_the_margin_is_simulated_without_any_model():
    client, _view, llm = analysed()
    calls = len(llm.agents.calls) + len(llm.mapping.calls)
    answer = ask(client, {"selling_price_pct": 3})
    assert answer.status_code == 200
    assert answer.json()["simulated"] is True
    assert figures(answer.json())[GROSS] == 22.33 and figures(answer.json(), "real")[GROSS] == 20.00
    assert len(llm.agents.calls) + len(llm.mapping.calls) == calls


@pytest.mark.security
def test_the_analysis_the_saved_file_and_the_session_do_not_change():
    client, _view, _llm = analysed()
    session = client.app.state.session
    kept = copy.deepcopy(session.result.balance_sheet)
    before = v2(client), client.get("/api/analysis/saved-file").json()
    for change in (10, -10):
        assert ask(client, {"selling_price_pct": change, "purchase_cost_pct": change}).status_code == 200
    after = v2(client), client.get("/api/analysis/saved-file").json()
    assert [{k: v for k, v in state.items() if k != "saved_at"} for state in after] == [
        {k: v for k, v in state.items() if k != "saved_at"} for state in before]
    assert session.result.balance_sheet == kept
    assert "balance_sheet" not in before[0] and "balance_sheet" not in before[1]      # kept in memory only


@pytest.mark.integration
def test_a_new_analysis_replaces_the_balance_sheet_and_a_loaded_one_has_none():
    client, _view, _llm = analysed()
    saved = client.get("/api/analysis/saved-file").content
    loaded = client.post("/api/analysis/saved", content=saved, headers={**ECHO, "Content-Type": "application/json"})
    assert loaded.status_code == 200
    refusal = ask(client)
    assert (refusal.status_code, error_code(refusal)) == (409, "simulation_unavailable")
    assert "rechargée" in refusal.json()["error"]["message"]
    assert "toutes les lignes" in refusal.json()["error"]["message"]      # its findings still show some of the amounts


@pytest.mark.integration
def test_the_amounts_could_not_be_read():
    client, _view, _llm = analysed(mapping=FakeLLMProvider(["pas de json"] * 5))
    refusal = ask(client)
    assert (refusal.status_code, error_code(refusal)) == (409, "simulation_unavailable")


@pytest.mark.contract
def test_no_analysis_nothing_to_simulate():
    refusal = ask(client_for())
    assert (refusal.status_code, error_code(refusal)) == (409, "no_analysis")


@pytest.mark.integration
def test_no_simulation_while_an_analysis_runs(monkeypatch):
    client = client_with(MappingLLM(demo_fields()))
    session = client.app.state.session
    monkeypatch.setattr(session, "status", "en_cours")
    refusal = ask(client)
    assert (refusal.status_code, error_code(refusal)) == (409, "analysis_running")


@pytest.mark.integration
def test_a_question_of_the_chat_does_not_block_the_simulation():
    client, _view, _llm = analysed()
    client.app.state.session.begin_chat()
    assert ask(client, {"volume_pct": 1}).status_code == 200


@pytest.mark.security
@pytest.mark.parametrize("body", [b"", b"{", b"[]", b'"x"', b'{"volume_pct": "3"}', b'{"volume_pct": 51}', b'{"volume_pct": NaN}',
                                  b'{"inconnu": 1}', b"\xff", b'{"volume_pct": 1' + b"0" * 400 + b"}", b"[" * 1024])
def test_a_wrong_request_is_refused_with_a_sentence(body):
    client, _view, _llm = analysed()
    refusal = client.post(URL, content=body, headers={**ECHO, "Content-Type": "application/json"})
    assert (refusal.status_code, error_code(refusal)) == (400, "invalid_request")
    assert refusal.json()["error"]["message"].endswith(".")


@pytest.mark.security
def test_the_same_guards_as_the_other_routes():
    client, _view, _llm = analysed()
    assert client.post(URL, content=b"{}", headers={"Content-Type": "application/json"}).status_code == 403   # no X-Echo
    assert client.post(URL, content=b"{}", headers={**ECHO, "Content-Type": "text/plain"}).status_code == 415
    assert client.post(URL, content=b"{" + b" " * 2000 + b"}", headers={**ECHO, "Content-Type": "application/json"}).status_code == 413
    assert client.get(URL).status_code == 405
    foreign = TestClient(client.app, base_url=BASE_URL)
    assert foreign.post(URL, content=b"{}", headers={**ECHO, "Origin": "https://exemple.invalid"}).status_code == 403


@pytest.mark.security
def test_the_log_has_no_amount(caplog):
    client, _view, _llm = analysed()
    with caplog.at_level(logging.INFO, logger="echo.api"):
        ask(client, {"selling_price_pct": 7})
    lines = [record.getMessage() for record in caplog.records if "simulation" in record.getMessage()]
    assert lines == ["simulation levers=selling_price_pct"]
