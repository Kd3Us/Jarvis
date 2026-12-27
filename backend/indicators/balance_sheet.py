"""Lecture d'un bilan normalisé CTR-01 (docs/schemas/balance_sheet.schema.json).

Ce module ne fait que lire : il ne remplace jamais une valeur missing ou ambiguous par 0, un
défaut ou un candidat (règle 1 de docs/schemas/balance_sheet.md).
"""

from __future__ import annotations

from typing import Any

PERIODS = ("n", "n_minus_1")
PREVIOUS_PERIOD = {"n": "n_minus_1"}

# Les 37 lignes financières de CTR-01, dans l'ordre du schéma, et leur nom dans les textes lus par
# l'utilisateur (UX-10) : les mots imprimés sur un bilan, pour qu'il retrouve la ligne
LINE_NAMES_FR = {
    "balance_sheet.assets.intangible_assets": "immobilisations incorporelles",
    "balance_sheet.assets.tangible_assets_net": "immobilisations corporelles nettes",
    "balance_sheet.assets.financial_assets": "immobilisations financières",
    "balance_sheet.assets.total_fixed_assets": "total de l'actif immobilisé",
    "balance_sheet.assets.inventories": "stocks",
    "balance_sheet.assets.trade_receivables": "créances clients",
    "balance_sheet.assets.other_receivables": "autres créances",
    "balance_sheet.assets.cash": "trésorerie (disponibilités)",
    "balance_sheet.assets.total_current_assets": "total de l'actif circulant",
    "balance_sheet.assets.total_assets": "total de l'actif",
    "balance_sheet.equity.share_capital": "capital social",
    "balance_sheet.equity.reserves": "réserves",
    "balance_sheet.equity.net_income_for_year": "résultat de l'exercice au bilan",
    "balance_sheet.equity.total_equity": "total des capitaux propres",
    "balance_sheet.liabilities.bank_loans": "emprunts bancaires",
    "balance_sheet.liabilities.bank_overdrafts": "découverts bancaires",
    "balance_sheet.liabilities.trade_payables": "dettes fournisseurs",
    "balance_sheet.liabilities.tax_and_social_liabilities": "dettes fiscales et sociales",
    "balance_sheet.liabilities.other_liabilities": "autres dettes",
    "balance_sheet.liabilities.total_liabilities": "total des dettes",
    "balance_sheet.total_equity_and_liabilities": "total du passif",
    "income_statement.revenue": "chiffre d'affaires",
    "income_statement.other_operating_income": "autres produits d'exploitation",
    "income_statement.total_operating_income": "total des produits d'exploitation",
    "income_statement.cost_of_goods_sold": "achats consommés",
    "income_statement.external_charges": "charges externes",
    "income_statement.taxes_other_than_income": "impôts et taxes",
    "income_statement.personnel_costs": "salaires et charges sociales",
    "income_statement.depreciation": "dotations aux amortissements",
    "income_statement.total_operating_expenses": "total des charges d'exploitation",
    "income_statement.operating_income": "résultat d'exploitation",
    "income_statement.financial_income": "produits financiers",
    "income_statement.financial_expenses": "charges financières",
    "income_statement.financial_result": "résultat financier",
    "income_statement.income_before_tax": "résultat courant avant impôt",
    "income_statement.income_tax": "impôt sur les bénéfices",
    "income_statement.net_income": "résultat net",
}
LINE_ITEMS = tuple(LINE_NAMES_FR)

# Règle 4 de CTR-01 : seuls les résultats, reserves et total_equity peuvent être négatifs
NEGATIVE_ALLOWED = frozenset({
    "income_statement.operating_income",
    "income_statement.financial_result",
    "income_statement.income_before_tax",
    "income_statement.net_income",
    "balance_sheet.equity.net_income_for_year",
    "balance_sheet.equity.reserves",
    "balance_sheet.equity.total_equity",
})


def check_period(period: str) -> None:
    """Une période inconnue est une erreur de programmation, pas une donnée manquante."""
    if period not in PERIODS:
        raise ValueError(f"période inconnue : {period!r} (attendu : n ou n_minus_1)")


def line_value(balance_sheet: dict[str, Any], path: str, period: str) -> dict[str, Any]:
    """L'objet valeur CTR-01 ({status, value, source, ...}) d'une ligne pour une période."""
    if path not in LINE_ITEMS:
        raise ValueError(f"ligne CTR-01 inconnue : {path}")
    node: Any = balance_sheet
    for key in path.split("."):
        node = node[key]
    return node[period]


def document_value(balance_sheet: dict[str, Any], name: str) -> dict[str, Any]:
    """L'objet valeur CTR-01 d'un champ de document (unit_multiplier, currency...)."""
    return balance_sheet["document"][name]


def schema_order(path: str) -> int:
    return LINE_ITEMS.index(path)
