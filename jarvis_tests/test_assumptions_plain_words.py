"""UX-10 : les hypothèses du registre DAT-04 sont lues par le dirigeant (panneau UX-03).

Aucune ne cite un identifiant interne : nom de contrat ou de ticket (« CTR-01 », « DAT-04 »),
nom de champ du code (« unit_multiplier ») ou chemin pointé (« balance_sheet.assets.cash »).
Le sens ne change pas (les fragments exigés par test_indicators.py restent). La fixture CTR-02
analysis_v2.json est figée : ses hypothèses (créances) ne citent déjà aucun identifiant.
Écrit avant l'implémentation (D13).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from indicators import REGISTRY, compute_all

FIXTURES = Path(__file__).resolve().parent / "fixtures"
WORKING_CAPITAL = "liquidity.working_capital"

INTERNAL_IDS = (
    re.compile(r"\b[A-Z]{2,4}-\d+\b"),                    # CTR-01, DAT-04, UX-03
    re.compile(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b"),     # unit_multiplier, indicator_id
    re.compile(r"\b[a-z_]+(?:\.[a-z0-9_]+)+\b"),           # balance_sheet.assets.cash
)


def internal_ids(text: str) -> list[str]:
    return [match.group(0) for pattern in INTERNAL_IDS for match in pattern.finditer(text)]


@pytest.mark.unit
@pytest.mark.parametrize("text", ["que CTR-01 ne donne pas", "multipliée par unit_multiplier",
                                  "le champ balance_sheet.assets.cash", "voir DAT-04"])
def test_the_check_sees_an_internal_identifier(text):
    assert internal_ids(text)


@pytest.mark.unit
@pytest.mark.parametrize("text", ["Base de 365 jours.", "Emprunts bancaires supposés à plus d'un an.",
                                  "Effet sur la trésorerie entre N-1 et N : CA N / 365.", "p. 2"])
def test_the_check_lets_plain_french_through(text):
    assert internal_ids(text) == []


@pytest.mark.unit
@pytest.mark.parametrize("indicator_id", list(REGISTRY))
def test_no_assumption_cites_an_internal_identifier(indicator_id):
    for assumption in REGISTRY[indicator_id].assumptions:
        assert internal_ids(assumption) == [], assumption


@pytest.mark.unit
def test_the_computed_results_carry_the_same_plain_assumptions():
    sheet = json.loads((FIXTURES / "balance_sheet_complete.json").read_text(encoding="utf-8"))
    for indicator_id, result in compute_all(sheet).items():
        for assumption in result.assumptions:
            assert internal_ids(assumption) == [], (indicator_id, assumption)


@pytest.mark.unit
def test_the_frozen_fixture_cites_no_internal_identifier_either():
    analysis = json.loads((FIXTURES / "analysis_v2.json").read_text(encoding="utf-8"))
    for finding in analysis["findings"]:
        for assumption in finding["assumptions"]:
            assert internal_ids(assumption) == [], (finding["id"], assumption)


@pytest.mark.unit
def test_the_amount_assumption_keeps_its_meaning():
    text = " ".join(REGISTRY[WORKING_CAPITAL].assumptions)
    assert "unités monétaires" in text
    assert "valeur imprimée multipliée" in text
    assert "unité des montants" in text


@pytest.mark.unit
@pytest.mark.parametrize("indicator_id", ["liquidity.current_ratio", "liquidity.quick_ratio", WORKING_CAPITAL])
def test_the_maturity_assumption_keeps_its_meaning(indicator_id):
    text = " ".join(REGISTRY[indicator_id].assumptions)
    assert "plus d'un an" in text and "échéances" in text
