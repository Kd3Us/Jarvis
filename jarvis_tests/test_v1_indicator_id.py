"""UX-10 (D1 = A) : le constat JSON v1 porte un ``indicator_id`` optionnel, id ou null.

L'écran y lit les libellés simples et les explications de son dictionnaire FR/EN. Seul ajout au
format v1 : les sept champs existants ne changent pas. ``null`` quand le constat ne porte sur aucun
indicateur (le ``Finding`` a alors ``indicator_id == ""``). Une analyse enregistrée garde le sien
(bloc ``ctr02``) ; un fichier plus ancien, sans bloc ``ctr02``, donne ``null``.
Écrit avant l'implémentation (D13).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from agents.findings import Finding
from agents.orchestrator import AnalysisResult
from agents.saved_analysis import CTR02_KEY, dumps_analysis, loads_analysis
from api import result_json

ROOT = Path(__file__).resolve().parent.parent
CONTRACT_FILE = ROOT / "docs" / "API_CONTRACT.md"

GROWTH = "growth.revenue_yoy_pct"
CURRENT_RATIO = "liquidity.current_ratio"
V1_JSON_KEYS = {"texte", "source", "source_affichee", "chiffre", "formule", "agent", "fictive", "indicator_id"}


def rows_of(result: AnalysisResult) -> list[dict]:
    return [row for group in result_json(result)["groups"] for row in group["findings"]]


def analysis(*findings: Finding) -> AnalysisResult:
    return AnalysisResult(answer="Synthèse.", findings=list(findings))


@pytest.mark.contract
def test_a_finding_on_an_indicator_carries_its_id():
    good = Finding("bon", "Le chiffre d'affaires progresse.", "bilan.pdf", agent="bilan", indicator_id=GROWTH)
    [row] = rows_of(analysis(good))
    assert row["indicator_id"] == GROWTH


@pytest.mark.contract
def test_an_action_carries_the_id_it_targets():
    action = Finding("action", "Négocier un découvert plus court.", "bilan.pdf", agent="bilan",
                     indicator_id=CURRENT_RATIO)
    [row] = rows_of(analysis(action))
    assert row["indicator_id"] == CURRENT_RATIO


@pytest.mark.contract
def test_a_finding_without_indicator_gives_null():
    other = Finding("mauvais", "Un client pèse lourd.", "crm_clients.csv", agent="interne")
    [row] = rows_of(analysis(other))
    assert row["indicator_id"] is None


@pytest.mark.contract
def test_the_v1_keys_are_the_seven_of_before_plus_indicator_id():
    good = Finding("bon", "Le chiffre d'affaires progresse.", "bilan.pdf", agent="bilan", indicator_id=GROWTH)
    [row] = rows_of(analysis(good))
    assert set(row) == V1_JSON_KEYS


@pytest.mark.integration
def test_a_saved_analysis_keeps_the_indicator_id():
    good = Finding("bon", "Le chiffre d'affaires progresse.", "bilan.pdf", agent="bilan", indicator_id=GROWTH)
    loaded = loads_analysis(dumps_analysis(analysis(good)))
    [row] = rows_of(loaded)
    assert row["indicator_id"] == GROWTH


@pytest.mark.integration
def test_an_older_saved_file_without_ctr02_block_gives_null():
    good = Finding("bon", "Le chiffre d'affaires progresse.", "bilan.pdf", agent="bilan", indicator_id=GROWTH)
    data = json.loads(dumps_analysis(analysis(good)))
    del data[CTR02_KEY]
    [row] = rows_of(loads_analysis(json.dumps(data, ensure_ascii=False)))
    assert row["indicator_id"] is None


def _view_section() -> str:
    text = CONTRACT_FILE.read_text(encoding="utf-8")
    start = text.index("\n## View")
    end = text.index("\n## Chat about the finished analysis", start)
    return text[start:end]


@pytest.mark.contract
def test_the_contract_shows_indicator_id_in_the_v1_finding_example():
    assert '"indicator_id":' in _view_section()


@pytest.mark.contract
def test_the_contract_explains_indicator_id_of_the_v1_finding():
    # The bullet and its continuation lines (indented), up to the next bullet or blank line
    bullets = _view_section().split("\n- ")
    found = [bullet.split("\n\n", 1)[0] for bullet in bullets if bullet.startswith("`indicator_id`")]
    assert found, "aucune puce « - `indicator_id` » dans la section View de API_CONTRACT.md"
    explanation = " ".join(found)
    assert "null" in explanation
    assert "UX-10" in explanation
