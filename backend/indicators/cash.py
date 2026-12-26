"""Trésorerie immobilisée par un écart de jours de chiffre d'affaires (DAT-06).

cash_tied_up(CA, jours_avant, jours_après) = CA / 365 × (jours_après − jours_avant), en Decimal,
arrondi à 2 décimales demi loin de zéro (comme base.round_half_up). Positif : trésorerie
immobilisée ; négatif : trésorerie libérée.

Le CA du bilan est hors taxes et les créances clients sont TTC : entre deux valeurs de
efficiency.receivables_days, le montant est la variation des créances TTC à chiffre d'affaires
constant. Face à un délai contractuel (base réelle), il faudrait corriger de la TVA, dont le taux
n'est pas dans CTR-01 : aucune correction n'est faite ici.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

DAYS = Decimal(365)
CENT = Decimal("0.01")

Number = int | float | Decimal


def _decimal(value: Number, what: str) -> Decimal:
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{what} : nombre attendu, reçu {value!r}") from exc
    if not number.is_finite():
        raise ValueError(f"{what} : nombre fini attendu, reçu {value!r}")
    return number


def cash_tied_up(revenue: Number, days_from: Number, days_to: Number) -> Decimal:
    """CA / 365 × (days_to − days_from), arrondi au centime ; CA strictement positif."""
    revenue_d = _decimal(revenue, "chiffre d'affaires")
    if revenue_d <= 0:
        raise ValueError(f"chiffre d'affaires strictement positif attendu, reçu {revenue!r}")
    gap = _decimal(days_to, "jours après") - _decimal(days_from, "jours avant")
    return (revenue_d / DAYS * gap).quantize(CENT, rounding=ROUND_HALF_UP)
