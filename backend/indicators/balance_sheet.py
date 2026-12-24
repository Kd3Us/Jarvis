"""Lecture d'un bilan normalisé CTR-01 (docs/schemas/balance_sheet.schema.json).

Ce module ne fait que lire : il ne remplace jamais une valeur missing ou ambiguous par 0, un
défaut ou un candidat (règle 1 de docs/schemas/balance_sheet.md).
"""

from __future__ import annotations

from typing import Any

PERIODS = ("n", "n_minus_1")
PREVIOUS_PERIOD = {"n": "n_minus_1"}

# Les 37 lignes financières de CTR-01, dans l'ordre du schéma
LINE_ITEMS = (
    "balance_sheet.assets.intangible_assets",
    "balance_sheet.assets.tangible_assets_net",
    "balance_sheet.assets.financial_assets",
    "balance_sheet.assets.total_fixed_assets",
    "balance_sheet.assets.inventories",
    "balance_sheet.assets.trade_receivables",
    "balance_sheet.assets.other_receivables",
    "balance_sheet.assets.cash",
    "balance_sheet.assets.total_current_assets",
    "balance_sheet.assets.total_assets",
    "balance_sheet.equity.share_capital",
    "balance_sheet.equity.reserves",
    "balance_sheet.equity.net_income_for_year",
    "balance_sheet.equity.total_equity",
    "balance_sheet.liabilities.bank_loans",
    "balance_sheet.liabilities.bank_overdrafts",
    "balance_sheet.liabilities.trade_payables",
    "balance_sheet.liabilities.tax_and_social_liabilities",
    "balance_sheet.liabilities.other_liabilities",
    "balance_sheet.liabilities.total_liabilities",
    "balance_sheet.total_equity_and_liabilities",
    "income_statement.revenue",
    "income_statement.other_operating_income",
    "income_statement.total_operating_income",
    "income_statement.cost_of_goods_sold",
    "income_statement.external_charges",
    "income_statement.taxes_other_than_income",
    "income_statement.personnel_costs",
    "income_statement.depreciation",
    "income_statement.total_operating_expenses",
    "income_statement.operating_income",
    "income_statement.financial_income",
    "income_statement.financial_expenses",
    "income_statement.financial_result",
    "income_statement.income_before_tax",
    "income_statement.income_tax",
    "income_statement.net_income",
)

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
