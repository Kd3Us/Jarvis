"""Moteur commun des indicateurs : contrôles, calcul en Decimal, arrondi, forme du résultat.

Contrôles, dans l'ordre (le premier qui échoue rend l'indicateur non calculable, sans nombre) :
1. document.unit_multiplier non reported : aucun calcul (règle 2 de CTR-01) ;
2. document.currency non reported : seul un indicateur monétaire est bloqué ;
3. indicateur sur deux exercices demandé pour n_minus_1 : pas de N-2 dans CTR-01 ;
4. champ requis missing ou ambiguous : jamais remplacé, jamais un candidat (règle 1) ;
5. montant négatif hors NEGATIVE_ALLOWED (règle 4) ;
6. dénominateur nul ou valeur sans signification, signalés par la formule.
Le nombre est arrondi à 2 décimales, demi loin de zéro (ROUND_HALF_UP), comme CTR-02.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Protocol

from .balance_sheet import (
    NEGATIVE_ALLOWED,
    PREVIOUS_PERIOD,
    check_period,
    document_value,
    line_value,
    schema_order,
)

COMPUTED = "computed"
NOT_COMPUTABLE = "not_computable"
CURRENCY = "currency"
UNITS = ("percent", "ratio", "days", CURRENCY)
CENT = Decimal("0.01")


class Getter(Protocol):
    """Valeur reported d'un champ CTR-01, en Decimal, pour une période fixée."""

    def __call__(self, path: str) -> Decimal: ...


class Formula(Protocol):
    """Formule d'un indicateur : cur pour la période calculée, prev pour l'exercice précédent."""

    def __call__(self, cur: Getter, prev: Getter) -> Decimal: ...


class NotComputable(Exception):
    """Levée par une formule : division par zéro ou valeur sans signification."""


def divide(numerator: Decimal, denominator: Decimal, what: str) -> Decimal:
    if denominator == 0:
        raise NotComputable(f"division by zero ({what})")
    return numerator / denominator


def round_half_up(number: Decimal) -> float:
    return float(number.quantize(CENT, rounding=ROUND_HALF_UP))


@dataclass(frozen=True)
class IndicatorResult:
    indicator_id: str
    period: str
    status: str
    value: dict[str, Any] | None
    reason: str | None
    fields: tuple[str, ...]
    inputs: tuple[dict[str, Any], ...]
    formula_latex: str
    assumptions: tuple[str, ...]


@dataclass(frozen=True)
class Indicator:
    indicator_id: str
    name_fr: str
    name_en: str
    formula_latex: str
    required_fields: tuple[str, ...]
    unit: str
    assumptions: tuple[str, ...]
    formula: Formula = field(repr=False, compare=False)
    two_years: bool = False  # lit aussi l'exercice précédent (croissance)

    def required_inputs(self, period: str) -> list[tuple[str, str]]:
        """Couples (champ CTR-01, période) lus pour cette période, dans l'ordre de la formule."""
        pairs = []
        for path in self.required_fields:
            pairs.append((path, period))
            if self.two_years:
                pairs.append((path, PREVIOUS_PERIOD[period]))
        return pairs

    def compute(self, balance_sheet: dict[str, Any], period: str = "n") -> IndicatorResult:
        check_period(period)
        reason = self._document_problem(balance_sheet, period)
        if reason:
            return self._not_computable(period, reason)

        pairs = self.required_inputs(period)
        entries = {pair: line_value(balance_sheet, *pair) for pair in pairs}

        blocking = [(path, p) for (path, p) in pairs if entries[(path, p)]["status"] != "reported"]
        if blocking:
            texts = [f"{entries[pair]['status']} {pair[0]} ({pair[1]})" for pair in blocking]
            fields = sorted({path for path, _p in blocking}, key=schema_order)
            return self._not_computable(period, ", ".join(texts), fields)

        values = {pair: Decimal(str(entries[pair]["value"])) for pair in pairs}
        negative = [f"negative {path} ({p})" for (path, p), value in values.items()
                    if value < 0 and path not in NEGATIVE_ALLOWED]
        if negative:
            return self._not_computable(period, ", ".join(negative))

        previous = PREVIOUS_PERIOD.get(period)
        try:
            number = self.formula(lambda path: values[(path, period)],
                                  lambda path: values[(path, previous)])
        except NotComputable as exc:
            return self._not_computable(period, str(exc))

        unit = self.unit
        if unit == CURRENCY:
            number *= Decimal(str(document_value(balance_sheet, "unit_multiplier")["value"]))
            unit = document_value(balance_sheet, "currency")["value"]
        source_file = balance_sheet["document"]["source_file"]
        inputs = tuple(_input(path, p, entries[(path, p)], source_file) for path, p in pairs)
        return IndicatorResult(
            indicator_id=self.indicator_id, period=period, status=COMPUTED,
            value={"number": round_half_up(number), "unit": unit}, reason=None, fields=(),
            inputs=inputs, formula_latex=self.formula_latex, assumptions=self.assumptions)

    def _document_problem(self, balance_sheet: dict[str, Any], period: str) -> str | None:
        multiplier = document_value(balance_sheet, "unit_multiplier")
        if multiplier["status"] != "reported":
            return f"unit_multiplier not reported ({multiplier['status']})"
        if self.unit == CURRENCY:
            currency = document_value(balance_sheet, "currency")
            if currency["status"] != "reported":
                return f"{currency['status']} document.currency"
        if self.two_years and period not in PREVIOUS_PERIOD:
            return f"no previous year for {period} (CTR-01 has no n_minus_2)"
        return None

    def _not_computable(self, period: str, reason: str, fields: list[str] | None = None) -> IndicatorResult:
        return IndicatorResult(
            indicator_id=self.indicator_id, period=period, status=NOT_COMPUTABLE, value=None,
            reason=f"not computable: {reason}", fields=tuple(fields or ()), inputs=(),
            formula_latex=self.formula_latex, assumptions=self.assumptions)


def _input(path: str, period: str, entry: dict[str, Any], source_file: str) -> dict[str, Any]:
    """Entrée au format CTR-02 : valeur telle qu'imprimée et source du bilan."""
    return {
        "field": path, "period": period, "value": entry["value"],
        "source": {"type": "balance_sheet", "document": source_file,
                   "page": entry["source"]["page"], "label": entry["source"]["label"],
                   "fictitious": False},
    }
