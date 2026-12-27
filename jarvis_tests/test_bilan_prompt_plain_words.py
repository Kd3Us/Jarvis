"""UX-10 : la phrase d'un constat du Bilan est écrite en mots courants.

Dans les deux prompts du Bilan (balance_sheet_indicators.md, balance_sheet.md), la consigne
« texte : » demande « cette année » et « l'année précédente » au lieu de N et N-1, et « hausse de X
points » ou « baisse de X points » au lieu de « écart ». Les chiffres restent ceux de calculer,
recopiés exactement (l'écart sans son signe) ; les règles de classement bon / mauvais ne changent
pas. Les contrôles DAT-08 (agents.evidence) acceptent ces phrases : un nombre se compare en valeur
absolue, et « points » désigne un écart entre deux pourcentages.
Écrit avant l'implémentation (D13).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from agents.calculator_tool import indicator_result
from agents.evidence import SOURCED, indicator_evidence, match_numbers

ROOT = Path(__file__).resolve().parents[1]
PROMPTS = ROOT / "backend" / "prompts"
INDICATOR_PROMPT = PROMPTS / "balance_sheet_indicators.md"
LEGACY_PROMPT = PROMPTS / "balance_sheet.md"
FIXTURES = Path(__file__).resolve().parent / "fixtures"

CLASSIFICATION = {
    INDICATOR_PROMPT: ("3. Lis le signe de l'écart (croissance : signe de la valeur N) : positif = hausse, "
                       "négatif = baisse. Si l'évolution va dans le sens de la colonne « Évolution favorable », "
                       "le constat est bon ; sinon, il est mauvais. Un seuil franchi rend aussi le constat mauvais."),
    LEGACY_PROMPT: ("4. Lis le signe de l'écart (croissance du CA : signe de la valeur N) : positif = hausse, "
                    "négatif = baisse. Si l'évolution va dans le sens de la colonne « Évolution favorable », "
                    "le constat est bon ; sinon, il est mauvais. Un seuil franchi rend aussi le constat mauvais."),
}


def text_instruction(path: Path) -> str:
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("- texte :")]
    assert len(lines) == 1, f"{path.name} : une seule consigne « - texte : » attendue"
    return lines[0]


BOTH = pytest.mark.parametrize("path", [INDICATOR_PROMPT, LEGACY_PROMPT], ids=["indicateurs", "legacy"])


@pytest.mark.unit
@BOTH
def test_the_sentence_says_this_year_and_the_previous_year(path):
    line = text_instruction(path)
    assert "« cette année »" in line
    assert "« l'année précédente »" in line
    assert "valeur N" not in line


@pytest.mark.unit
@BOTH
def test_the_sentence_says_rise_or_fall_of_x_points(path):
    line = text_instruction(path)
    assert "« hausse de X points »" in line
    assert "« baisse de X points »" in line
    assert "écart -" not in line and "écart +" not in line


@pytest.mark.unit
@BOTH
def test_the_numbers_stay_those_of_calculer_copied_exactly(path):
    line = text_instruction(path)
    assert "recopiés exactement" in line
    assert "sans son signe" in line


@pytest.mark.unit
@BOTH
def test_the_classification_rules_do_not_change(path):
    assert CLASSIFICATION[path] in path.read_text(encoding="utf-8")


# --- DAT-08 : les phrases en mots courants restent sourcées --------------------------------------


def french(number: float) -> str:
    return f"{abs(number):.2f}".rstrip("0").rstrip(".").replace(".", ",")


def sentence(indicator_id: str, subject: str, unit: str) -> tuple[str, dict]:
    sheet = json.loads((FIXTURES / "balance_sheet_complete.json").read_text(encoding="utf-8"))
    result = indicator_result(indicator_id, sheet)
    current, previous, gap = result["resultat"], result["n_moins_1"]["resultat"], result["ecart"]
    trend = "hausse" if gap > 0 else "baisse"
    gap_unit = " points" if unit == " %" else unit
    text = (f"{subject} {french(current)}{unit} cette année, contre {french(previous)}{unit} l'année "
            f"précédente : {trend} de {french(gap)}{gap_unit}.")
    return text, sheet


@pytest.mark.unit
@pytest.mark.parametrize(("indicator_id", "subject", "unit"), [
    ("profitability.net_margin_pct", "La marge nette est de", " %"),
    ("efficiency.receivables_days", "Les créances clients représentent", " jours"),
    ("liquidity.current_ratio", "Le ratio de liquidité générale est de", ""),
])
def test_dat08_sources_every_number_of_a_plain_sentence(indicator_id, subject, unit):
    text, sheet = sentence(indicator_id, subject, unit)
    matches = match_numbers(text, indicator_evidence(indicator_id, sheet), indicator_id)
    assert len(matches) == 3, text
    assert [m.status for m in matches] == [SOURCED] * 3, [(m.number.text, m.reason) for m in matches]


@pytest.mark.unit
def test_the_words_of_the_years_are_not_numbers():
    text, sheet = sentence("profitability.net_margin_pct", "La marge nette est de", " %")
    assert "N-1" not in text and " N " not in text
    assert [m.number.text for m in match_numbers(text, indicator_evidence("profitability.net_margin_pct", sheet))] \
        == ["1,34 %", "5,57 %", "4,23 points"]
