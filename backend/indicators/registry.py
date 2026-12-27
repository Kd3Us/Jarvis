"""Les 12 indicateurs financiers (DAT-04) : identifiants, unités et arrondis de CTR-02.

Chaque formule lit des lignes CTR-01 « reported » (le contrôle est fait par base.Indicator).
cur(champ) est la valeur de la période calculée, prev(champ) celle de l'exercice précédent.
Les valeurs de growth.revenue_yoy_pct, profitability.net_margin_pct et
efficiency.receivables_days concordent avec jarvis_tests/fixtures/analysis_v2.json.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from .base import CURRENCY, Getter, Indicator, IndicatorResult, NotComputable, divide

HUNDRED = Decimal(100)
DAYS = Decimal(365)

REVENUE = "income_statement.revenue"
COGS = "income_statement.cost_of_goods_sold"
EXTERNAL = "income_statement.external_charges"
OPERATING_INCOME = "income_statement.operating_income"
NET_INCOME = "income_statement.net_income"
CURRENT_ASSETS = "balance_sheet.assets.total_current_assets"
FIXED_ASSETS = "balance_sheet.assets.total_fixed_assets"
TOTAL_ASSETS = "balance_sheet.assets.total_assets"
INVENTORIES = "balance_sheet.assets.inventories"
RECEIVABLES = "balance_sheet.assets.trade_receivables"
EQUITY = "balance_sheet.equity.total_equity"
BANK_LOANS = "balance_sheet.liabilities.bank_loans"
OVERDRAFTS = "balance_sheet.liabilities.bank_overdrafts"
PAYABLES = "balance_sheet.liabilities.trade_payables"
TAX_SOCIAL = "balance_sheet.liabilities.tax_and_social_liabilities"
OTHER_LIABILITIES = "balance_sheet.liabilities.other_liabilities"
# Dettes à court terme = total des dettes − emprunts bancaires (vérifié sur la fixture)
SHORT_TERM = (OVERDRAFTS, PAYABLES, TAX_SOCIAL, OTHER_LIABILITIES)

SHORT_TERM_LATEX = (r"\text{Découverts}_{N} + \text{Dettes fournisseurs}_{N}"
                    r" + \text{Dettes fiscales et sociales}_{N} + \text{Autres dettes}_{N}")

# Hypothèses partagées
# UX-10 : les hypothèses sont lues par le dirigeant (panneau UX-03) : aucun identifiant interne
CONSUMED_PURCHASES = ("Achats consommés de marchandises : ils intègrent la variation de stock, que les "
                      "données lues dans le bilan ne donnent pas séparément ; ce ne sont donc pas les "
                      "achats facturés.")
LOANS_LONG_TERM = ("Emprunts bancaires supposés à plus d'un an : les données lues dans le bilan ne "
                   "donnent pas leurs échéances.")
SHORT_TERM_DEBTS = ("Dettes à court terme : découverts, dettes fournisseurs, dettes fiscales et "
                    "sociales et autres dettes, supposées à moins d'un an.")
# DAT-06 : l'indicateur des créances est un agrégat ; son explication vient en tête des hypothèses
RECEIVABLES_EXPLANATION = (
    "Indicateur agrégé : rapport entre le solde des créances clients à la clôture et le chiffre d'affaires "
    "de l'exercice, un agrégat et non une mesure client par client. L'analyse par client exige les données "
    "facture par facture (feuille de route).")
RECEIVABLES_CASH_EFFECT = (
    "Effet sur la trésorerie entre N-1 et N : CA N / 365 × écart de jours, à chiffre d'affaires "
    "constant. CA HT et créances TTC : le montant est la variation des créances TTC ; il ne se "
    "compare pas à un délai contractuel sans correction de TVA, dont le taux est inconnu.")


def _short_term(cur: Getter) -> Decimal:
    return sum((cur(path) for path in SHORT_TERM), Decimal(0))


def _growth(cur: Getter, prev: Getter) -> Decimal:
    return divide(cur(REVENUE) - prev(REVENUE), prev(REVENUE), f"{REVENUE} (n_minus_1)") * HUNDRED


def _gross_margin(cur: Getter, _prev: Getter) -> Decimal:
    return divide(cur(REVENUE) - cur(COGS), cur(REVENUE), REVENUE) * HUNDRED


def _operating_margin(cur: Getter, _prev: Getter) -> Decimal:
    return divide(cur(OPERATING_INCOME), cur(REVENUE), REVENUE) * HUNDRED


def _net_margin(cur: Getter, _prev: Getter) -> Decimal:
    return divide(cur(NET_INCOME), cur(REVENUE), REVENUE) * HUNDRED


def _current_ratio(cur: Getter, _prev: Getter) -> Decimal:
    return divide(cur(CURRENT_ASSETS), _short_term(cur), "short-term liabilities")


def _quick_ratio(cur: Getter, _prev: Getter) -> Decimal:
    return divide(cur(CURRENT_ASSETS) - cur(INVENTORIES), _short_term(cur), "short-term liabilities")


def _working_capital(cur: Getter, _prev: Getter) -> Decimal:
    return cur(EQUITY) + cur(BANK_LOANS) - cur(FIXED_ASSETS)


def _financial_debt_to_equity(cur: Getter, _prev: Getter) -> Decimal:
    if cur(EQUITY) < 0:
        raise NotComputable(f"non-positive {EQUITY}, ratio not meaningful")
    return divide(cur(BANK_LOANS) + cur(OVERDRAFTS), cur(EQUITY), EQUITY)


def _equity_ratio(cur: Getter, _prev: Getter) -> Decimal:
    return divide(cur(EQUITY), cur(TOTAL_ASSETS), TOTAL_ASSETS) * HUNDRED


def _receivables_days(cur: Getter, _prev: Getter) -> Decimal:
    return divide(cur(RECEIVABLES), cur(REVENUE), REVENUE) * DAYS


def _payables_days(cur: Getter, _prev: Getter) -> Decimal:
    return divide(cur(PAYABLES), cur(COGS) + cur(EXTERNAL), "purchases") * DAYS


def _inventory_days(cur: Getter, _prev: Getter) -> Decimal:
    return divide(cur(INVENTORIES), cur(COGS), COGS) * DAYS


INDICATORS = (
    Indicator(
        indicator_id="growth.revenue_yoy_pct",
        name_fr="Croissance du chiffre d'affaires", name_en="Revenue growth",
        formula_latex=r"\frac{\text{CA}_{N} - \text{CA}_{N-1}}{\text{CA}_{N-1}} \times 100",
        required_fields=(REVENUE,), unit="percent", assumptions=(),
        formula=_growth, two_years=True),
    Indicator(
        indicator_id="profitability.gross_margin_pct",
        name_fr="Taux de marge brute", name_en="Gross margin",
        formula_latex=r"\frac{\text{CA}_{N} - \text{Achats consommés}_{N}}{\text{CA}_{N}} \times 100",
        required_fields=(REVENUE, COGS), unit="percent",
        assumptions=(CONSUMED_PURCHASES,
                     ("Le chiffre d'affaires peut inclure des prestations de services, sans achat "
                     "de marchandises en face.")),
        formula=_gross_margin),
    Indicator(
        indicator_id="profitability.operating_margin_pct",
        name_fr="Marge d'exploitation", name_en="Operating margin",
        formula_latex=r"\frac{\text{Résultat d'exploitation}_{N}}{\text{CA}_{N}} \times 100",
        required_fields=(OPERATING_INCOME, REVENUE), unit="percent", assumptions=(),
        formula=_operating_margin),
    Indicator(
        indicator_id="profitability.net_margin_pct",
        name_fr="Marge nette", name_en="Net margin",
        formula_latex=r"\frac{\text{Résultat net}_{N}}{\text{CA}_{N}} \times 100",
        required_fields=(NET_INCOME, REVENUE), unit="percent", assumptions=(),
        formula=_net_margin),
    Indicator(
        indicator_id="liquidity.current_ratio",
        name_fr="Ratio de liquidité générale", name_en="Current ratio",
        formula_latex=r"\frac{\text{Actif circulant}_{N}}{" + SHORT_TERM_LATEX + "}",
        required_fields=(CURRENT_ASSETS, *SHORT_TERM), unit="ratio",
        assumptions=(LOANS_LONG_TERM, SHORT_TERM_DEBTS),
        formula=_current_ratio),
    Indicator(
        indicator_id="liquidity.quick_ratio",
        name_fr="Ratio de liquidité réduite", name_en="Quick ratio",
        formula_latex=r"\frac{\text{Actif circulant}_{N} - \text{Stocks}_{N}}{" + SHORT_TERM_LATEX + "}",
        required_fields=(CURRENT_ASSETS, INVENTORIES, *SHORT_TERM), unit="ratio",
        assumptions=(LOANS_LONG_TERM, SHORT_TERM_DEBTS,
                     "Seuls les stocks sont retirés de l'actif circulant."),
        formula=_quick_ratio),
    Indicator(
        indicator_id="liquidity.working_capital",
        name_fr="Fonds de roulement", name_en="Working capital",
        formula_latex=(r"\text{Capitaux propres}_{N} + \text{Emprunts bancaires}_{N}"
                       r" - \text{Actif immobilisé}_{N}"),
        required_fields=(EQUITY, BANK_LOANS, FIXED_ASSETS), unit=CURRENCY,
        assumptions=(("Fonds de roulement par le haut du bilan : capitaux propres et emprunts "
                     "bancaires, moins l'actif immobilisé net."),
                     LOANS_LONG_TERM,
                     ("Montant en unités monétaires : valeur imprimée multipliée par l'unité des "
                      "montants indiquée dans le bilan.")),
        formula=_working_capital),
    Indicator(
        indicator_id="solvency.financial_debt_to_equity",
        name_fr="Dette financière sur capitaux propres", name_en="Financial debt to equity",
        formula_latex=(r"\frac{\text{Emprunts bancaires}_{N} + \text{Découverts}_{N}}"
                       r"{\text{Capitaux propres}_{N}}"),
        required_fields=(BANK_LOANS, OVERDRAFTS, EQUITY), unit="ratio",
        assumptions=(("Dette financière brute : emprunts bancaires et découverts, sans déduire la "
                     "trésorerie."),
                     "Non calculé si les capitaux propres sont négatifs : le ratio n'aurait pas de sens."),
        formula=_financial_debt_to_equity),
    Indicator(
        indicator_id="solvency.equity_ratio_pct",
        name_fr="Autonomie financière", name_en="Equity ratio",
        formula_latex=r"\frac{\text{Capitaux propres}_{N}}{\text{Total actif}_{N}} \times 100",
        required_fields=(EQUITY, TOTAL_ASSETS), unit="percent",
        assumptions=(("Capitaux propres de clôture rapportés au total actif de clôture ; négatif si "
                     "les capitaux propres le sont."),),
        formula=_equity_ratio),
    Indicator(
        indicator_id="efficiency.receivables_days",
        name_fr="Créances clients en jours de chiffre d'affaires (agrégé)",
        name_en="Receivable days (aggregate)",
        formula_latex=r"\frac{\text{Créances clients}_{N}}{\text{CA}_{N}} \times 365",
        required_fields=(RECEIVABLES, REVENUE), unit="days",
        assumptions=(RECEIVABLES_EXPLANATION,
                     "Base de 365 jours.",
                     ("Créances clients TTC rapportées à un chiffre d'affaires HT : les deux bases "
                     "ne sont pas homogènes."),
                     "Solde de clôture des créances, pas une moyenne de l'exercice.",
                     RECEIVABLES_CASH_EFFECT),
        formula=_receivables_days),
    Indicator(
        indicator_id="efficiency.payables_days",
        name_fr="Dettes fournisseurs en jours d'achats",
        name_en="Trade payables in days of purchases",
        formula_latex=(r"\frac{\text{Dettes fournisseurs}_{N}}"
                       r"{\text{Achats consommés}_{N} + \text{Charges externes}_{N}} \times 365"),
        required_fields=(PAYABLES, COGS, EXTERNAL), unit="days",
        assumptions=("Année comptée pour 365 jours d'achats.",
                     ("Dettes fournisseurs TTC rapportées à des achats HT : les deux montants n'ont "
                     "pas la même base."),
                     "Dettes fournisseurs au solde de clôture, non moyennées sur l'exercice.",
                     ("Achats = achats consommés de marchandises plus autres achats et charges "
                     "externes ; les achats consommés intègrent la variation de stock, que les données "
                     "lues dans le bilan ne donnent pas séparément : ce ne sont donc pas les achats "
                     "facturés.")),
        formula=_payables_days),
    Indicator(
        indicator_id="efficiency.inventory_days",
        name_fr="Stocks en jours d'achats consommés",
        name_en="Inventories in days of consumed purchases",
        formula_latex=r"\frac{\text{Stocks}_{N}}{\text{Achats consommés}_{N}} \times 365",
        required_fields=(INVENTORIES, COGS), unit="days",
        assumptions=("Base de 365 jours.",
                     "Solde de clôture des stocks, pas une moyenne de l'exercice.",
                     CONSUMED_PURCHASES),
        formula=_inventory_days),
)

REGISTRY: dict[str, Indicator] = {indicator.indicator_id: indicator for indicator in INDICATORS}


def compute(indicator_id: str, balance_sheet: dict[str, Any], period: str = "n") -> IndicatorResult:
    """Calcule un indicateur ; un identifiant inconnu est une erreur de programmation."""
    if indicator_id not in REGISTRY:
        raise ValueError(f"indicateur inconnu : {indicator_id!r}")
    return REGISTRY[indicator_id].compute(balance_sheet, period)


def compute_all(balance_sheet: dict[str, Any], period: str = "n") -> dict[str, IndicatorResult]:
    """Les 12 indicateurs pour une période, dans l'ordre du registre."""
    return {indicator_id: indicator.compute(balance_sheet, period)
            for indicator_id, indicator in REGISTRY.items()}
