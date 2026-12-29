"""UX-13 (D69): two defects of a real report, 2026-12-29, in the actions of the Synthèse.

An action wrote a formula « × 360 » while the code counts 365 days; the last one set a target on the median of the sector and asked to
set this reference aside. The exact words of this report are not in the repository: the sentences below are written from this
description. Written before the code. Fake models, no network. The third defect (the thousands in the PDF) is in
frontend/tests/unit/report-format.test.ts.
"""

from __future__ import annotations

import pytest
from agents.agent import YEAR_REFUSAL, RunState, action_on_360_days, record_findings
from agents.sector_comparison import RESERVES
from agents.specialists import synthese
from test_agents_orchestrator import record, text, tool_call, tool_results
from test_api import no_real_client  # noqa: F401 - autouse fixture
from test_end_to_end_integration import agents_llm, analysed, v2


def action(texte: str, **more) -> dict:
    return {"type": "action", "texte": texte, "source": "constat du Bilan", **more}


ON_360 = action("Ramener les créances clients à 45 jours (7 200 000 × 45 / 360 = 900 000 €).")
WITHOUT_FORMULA = action("Ramener les créances clients de 80,54 à 45 jours en relançant les retards.")


# --- 1. a year has 365 days -------------------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize("texte", [
    ON_360["texte"],
    "Suivre le délai clients (créances / CA × 360).",
    "Suivre le délai clients : (créances/CA)x360",
    "Suivre le délai clients : créances / CA * 360 = 79,44 jours",
    "Suivre le délai de stock : 360 jours × stocks / achats",
    r"Suivre le délai clients : $\frac{créances}{CA} \times 360$",
    "Suivre les créances divisées par le chiffre d'affaires et multipliées par 360.",
    "Suivre le délai sur une base de 360 jours.",
])
def test_an_action_on_360_days_is_seen(texte):
    assert action_on_360_days([WITHOUT_FORMULA, action(texte)])
    assert not action_on_360_days([{**action(texte), "type": "mauvais"}])   # only the Synthèse writes actions


@pytest.mark.unit
@pytest.mark.parametrize("texte", [
    WITHOUT_FORMULA["texte"],
    "Suivre le délai clients (créances / CA × 365).",
    "Étaler le remboursement sur 360 jours.",
    "Négocier 12 × 360 € de remise.",
    "Commander 1 360 × 2 cartons, puis en répartir 12 / 360 000.",
    "Relancer les **360** clients en retard.",
])
def test_another_360_is_not(texte):
    assert not action_on_360_days([action(texte)])


@pytest.mark.unit
def test_a_separate_formula_counts_too():
    assert action_on_360_days([action("Relancer.", chiffre="79,44 jours", formule="1588800/7200000*360")])
    assert not action_on_360_days([action("Relancer.", formule=None), "x", {"type": "action"}])


def synthesis(*sent):
    """The Synthèse sends each list of findings in turn, then asks for the export and ends."""
    calls = [record(*constats, call_id=f"f{i}") for i, constats in enumerate(sent)]
    return agents_llm(synthese=[*calls, tool_call("exporter_rapport", format="markdown"), text("Fini.")])


def actions_of(client) -> list[str]:
    return [f["text"] for f in v2(client)["findings"] if f["kind"] == "action"]


@pytest.mark.integration
def test_the_agent_writes_its_actions_again_without_the_formula():
    client, view, llm = analysed(agents=synthesis([ON_360], [WITHOUT_FORMULA]))
    assert actions_of(client) == [WITHOUT_FORMULA["texte"]]
    assert view["result"]["incomplete"] is False
    assert YEAR_REFUSAL in tool_results(llm.agents.calls_of("synthese")[1])[0]["erreur"]


@pytest.mark.integration
def test_it_is_asked_once_and_an_agent_that_insists_still_gives_its_actions():
    client, view, _llm = analysed(agents=synthesis([ON_360], [ON_360, WITHOUT_FORMULA]))
    assert actions_of(client) == [ON_360["texte"], WITHOUT_FORMULA["texte"]]
    assert view["result"]["incomplete"] is False


@pytest.mark.integration
def test_an_agent_that_sends_nothing_else_does_not_lose_its_actions():
    client, view, _llm = analysed(agents=synthesis([ON_360, WITHOUT_FORMULA]))   # then the export and the end
    assert actions_of(client) == [ON_360["texte"], WITHOUT_FORMULA["texte"]]
    assert view["result"]["incomplete"] is False


@pytest.mark.unit
def test_without_a_balance_sheet_the_calculations_are_those_of_the_model():
    state = RunState()
    assert record_findings(state, "synthese", [ON_360]) == 1


# --- 2. a target on a reference to set aside ---------------------------------------------------------------------


@pytest.mark.integration
def test_the_reserve_on_the_sector_is_for_the_reader_not_for_the_agents():
    client, _view, llm = analysed()
    sector = [f["text"] for f in v2(client)["findings"] if f["agent"] == "benchmark"]
    assert len(sector) == 2 and all(any(reserve in said for reserve in RESERVES.values()) for said in sector)
    asked = [m["content"] for agent in ("synthese", "orchestrateur") for call in llm.agents.calls_of(agent)
             for m in call["messages"] if m["role"] != "system"]
    assert any("médiane du secteur" in content for content in asked)
    assert not any("Réserve" in content for content in asked)


@pytest.mark.contract
def test_the_prompt_of_the_synthesis():
    prompt = " ".join(synthese.SPEC["system_prompt"].split())
    assert "N'écris aucune formule" in prompt and "aucun objectif sur sa médiane" in prompt
