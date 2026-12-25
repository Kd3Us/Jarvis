"""DAT-12 : les ratios des prompts du Bilan concordent avec la bibliothèque d'indicateurs.

- Prompt sans bilan normalisé (backend/prompts/balance_sheet.md) : les dettes à court terme
  incluent les concours bancaires courants (découverts), la dette financière les emprunts et
  les découverts ; chaque ratio qui a un équivalent dans le registre lit les mêmes postes.
  Rentabilité des capitaux propres et poids de la masse salariale restent (pas dans le registre).
- Prompt avec bilan normalisé (backend/prompts/balance_sheet_indicators.md, DAT-07) : il ne
  liste que des indicator_id du registre, sans formule, sans ces deux ratios.

Écrit avant l'implémentation (D13).
"""

import re
from pathlib import Path

import pytest
from agents.orchestrator import validate_spec
from agents.specialists.bilan import SPEC
from indicators import REGISTRY
from indicators.registry import BANK_LOANS, OVERDRAFTS, SHORT_TERM

pytestmark = pytest.mark.unit

PROMPTS = Path(__file__).resolve().parents[1] / "backend" / "prompts"
LEGACY_PROMPT = PROMPTS / "balance_sheet.md"
INDICATOR_PROMPT = PROMPTS / "balance_sheet_indicators.md"
INDICATOR_PROMPT_KEY = "prompt_avec_bilan"

OVERDRAFTS_LABEL = "concours bancaires courants"
SHORT_TERM_PREFIX = "Dettes court terme ="

# Poste CTR-01 -> mot qui le désigne dans les formules du prompt sans bilan normalisé
FIELD_TERMS = {
    "income_statement.revenue": "CA",
    "income_statement.operating_income": "résultat d'exploitation",
    "income_statement.net_income": "résultat net",
    "balance_sheet.equity.total_equity": "capitaux propres",
    "balance_sheet.assets.total_assets": "total actif",
    "balance_sheet.assets.total_current_assets": "actif circulant",
    "balance_sheet.assets.trade_receivables": "créances clients",
    "balance_sheet.liabilities.bank_loans": "emprunts",
    "balance_sheet.liabilities.bank_overdrafts": "découverts",
    "balance_sheet.liabilities.trade_payables": "fournisseurs",
    "balance_sheet.liabilities.tax_and_social_liabilities": "fiscales et sociales",
    "balance_sheet.liabilities.other_liabilities": "autres dettes",
}
# Ratio du prompt sans bilan normalisé -> indicateur du registre équivalent
LEGACY_TO_REGISTRY = {
    "Croissance du CA": "growth.revenue_yoy_pct",
    "Marge d'exploitation": "profitability.operating_margin_pct",
    "Marge nette": "profitability.net_margin_pct",
    "Autonomie financière": "solvency.equity_ratio_pct",
    "Dette financière / capitaux propres": "solvency.financial_debt_to_equity",
    "Liquidité générale": "liquidity.current_ratio",
    "Créances clients en jours de CA": "efficiency.receivables_days",
}
LEGACY_ONLY = ("Rentabilité des capitaux propres", "Poids de la masse salariale")


# Outils

def read(path):
    return path.read_text(encoding="utf-8")


def block(prompt, tag):
    match = re.search(rf"<{tag}>(.*?)</{tag}>", prompt, re.DOTALL)
    assert match, f"bloc <{tag}> absent du prompt"
    return match.group(1)


def table_rows(text):
    """Lignes de tableau Markdown (sans l'en-tête ni la ligne de séparation), en cellules."""
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("|") or set(line) <= set("|- "):
            continue
        rows.append([cell.strip() for cell in line.strip("|").split("|")])
    return rows[1:]


def legacy_ratios():
    """{nom du ratio: formule} du tableau <ratios> du prompt sans bilan normalisé."""
    return {row[0]: row[1] for row in table_rows(block(read(LEGACY_PROMPT), "ratios"))}


def short_term_line():
    lines = [line for line in read(LEGACY_PROMPT).splitlines() if line.strip().startswith(SHORT_TERM_PREFIX)]
    assert len(lines) == 1, "une seule ligne « Dettes court terme = … » attendue"
    return lines[0].lower()


def indicator_ids_of_the_indicator_prompt():
    rows = table_rows(block(read(INDICATOR_PROMPT), "indicateurs"))
    return [row[0].strip("`") for row in rows]


# 1. Les découverts ne doivent plus disparaître

def test_short_term_debts_include_bank_overdrafts():
    line = short_term_line()
    assert OVERDRAFTS_LABEL in line
    for term in ("fournisseurs", "fiscales et sociales", "autres dettes"):
        assert term in line


def test_financial_debt_includes_loans_and_overdrafts():
    formula = legacy_ratios()["Dette financière / capitaux propres"].lower()
    assert "emprunts" in formula
    assert "découverts" in formula
    assert "capitaux propres" in formula


def test_the_old_debt_ratio_without_overdrafts_is_gone():
    ratios = legacy_ratios()
    assert "Endettement" not in ratios
    assert "emprunts / capitaux propres" not in read(LEGACY_PROMPT)


def test_the_registry_still_counts_overdrafts_in_short_term_and_financial_debt():
    assert OVERDRAFTS in SHORT_TERM
    assert {BANK_LOANS, OVERDRAFTS} <= set(REGISTRY["solvency.financial_debt_to_equity"].required_fields)
    assert set(SHORT_TERM) <= set(REGISTRY["liquidity.current_ratio"].required_fields)


# 2. Chaque ratio du prompt sans bilan normalisé lit les postes de l'indicateur du registre

def test_every_registry_ratio_of_the_legacy_prompt_is_there():
    assert set(LEGACY_TO_REGISTRY) <= set(legacy_ratios())


@pytest.mark.parametrize(("ratio", "indicator_id"), sorted(LEGACY_TO_REGISTRY.items()))
def test_legacy_formula_reads_the_fields_of_the_registry(ratio, indicator_id):
    original = legacy_ratios()[ratio]
    formula = original.lower()
    short_term = short_term_line()
    for field in REGISTRY[indicator_id].required_fields:
        term = FIELD_TERMS[field]
        if term == "CA":   # mot entier, en majuscules (sinon « ca » de « capitaux »)
            assert re.search(r"\bCA\b", original), f"{ratio} : CA absent de « {original} »"
        elif term.lower() in formula:   # poste écrit dans la formule (découverts de la dette financière)
            continue
        elif field in SHORT_TERM:       # sinon, compté dans la ligne « Dettes court terme = … »
            assert "dettes court terme" in formula, f"{ratio} : « {term} » ni dettes court terme dans « {original} »"
            assert term.lower() in short_term or (field == OVERDRAFTS and OVERDRAFTS_LABEL in short_term)
        else:
            raise AssertionError(f"{ratio} : « {term} » absent de « {original} »")


def test_equity_ratio_uses_total_assets_like_the_registry():
    formula = legacy_ratios()["Autonomie financière"].lower()
    assert "total actif" in formula
    assert "total passif" not in formula


def test_receivables_ratio_is_not_worded_as_a_payment_delay():
    prompt = read(LEGACY_PROMPT)
    assert "Délai clients" not in prompt
    assert "Créances clients en jours de CA" in legacy_ratios()


@pytest.mark.parametrize("ratio", LEGACY_ONLY)
def test_ratios_outside_the_registry_stay_in_the_legacy_prompt(ratio):
    assert ratio in legacy_ratios()


# 3. Prompt avec bilan normalisé : identifiants du registre seulement

def test_the_indicator_prompt_lists_only_registry_ids():
    ids = indicator_ids_of_the_indicator_prompt()
    assert ids
    assert len(ids) == len(set(ids))
    assert set(ids) <= set(REGISTRY)


def test_the_indicator_prompt_keeps_liquidity_and_financial_debt():
    ids = set(indicator_ids_of_the_indicator_prompt())
    assert {"liquidity.current_ratio", "solvency.financial_debt_to_equity"} <= ids


@pytest.mark.parametrize("ratio", [*LEGACY_ONLY, "masse salariale", "Délai clients"])
def test_the_indicator_prompt_drops_ratios_outside_the_registry(ratio):
    assert ratio.lower() not in read(INDICATOR_PROMPT).lower()


def test_the_indicator_prompt_writes_no_formula_and_asks_for_no_figure():
    prompt = read(INDICATOR_PROMPT)
    assert "indicator_id" in prompt
    table = block(prompt, "indicateurs")
    for symbol in ("/", "*", "×", "÷"):
        assert symbol not in table, f"formule dans le tableau <indicateurs> : « {symbol} »"
    assert "chiffre :" not in prompt
    assert "formule :" not in prompt


# 4. Les deux prompts dans la carte de l'agent

def test_the_spec_carries_both_prompts():
    assert SPEC["system_prompt"] == read(LEGACY_PROMPT)
    assert SPEC[INDICATOR_PROMPT_KEY] == read(INDICATOR_PROMPT)
    validate_spec(SPEC)


@pytest.mark.parametrize("value", ["", "   ", 42, None])
def test_an_invalid_indicator_prompt_is_refused(value):
    with pytest.raises(ValueError, match=INDICATOR_PROMPT_KEY):
        validate_spec({**SPEC, INDICATOR_PROMPT_KEY: value})
