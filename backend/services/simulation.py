"""« Et si… ? » (UX-09): the margins of the analysed company with other prices, quantities or costs.

Pure arithmetic on the normalized balance sheet of the analysis (CTR-01): no model, no file, and the balance sheet is
not changed. The margins come from the indicator library (DAT-04), like those of the report.

What each lever does, on the last financial year:
- ``selling_price_pct``: the sales, for the same quantities;
- ``volume_pct``: the sales and the cost of the goods, together;
- ``purchase_cost_pct``: the cost of the goods, for the same quantities;
- ``other_costs_pct``: the external charges and the staff costs. They do not follow the quantities.

The other lines of the income statement stay as they are. The simulation stops at the operating income: under it, the
tax would change too, with a rate the balance sheet does not give.
"""

from __future__ import annotations

import copy
from decimal import Decimal
from typing import Any

from extraction.validation import faulty_inputs, validate
from indicators import compute
from indicators.balance_sheet import NEGATIVE_ALLOWED, document_value, line_value
from indicators.base import COMPUTED, round_half_up
from indicators.registry import COGS, EXTERNAL, OPERATING_INCOME, REVENUE

STAFF = "income_statement.personnel_costs"
GROSS_MARGIN, OPERATING_MARGIN = "profitability.gross_margin_pct", "profitability.operating_margin_pct"
PRICE, VOLUME, PURCHASES, OTHER_COSTS = "selling_price_pct", "volume_pct", "purchase_cost_pct", "other_costs_pct"
LEVERS = (PRICE, VOLUME, PURCHASES, OTHER_COSTS)
MAX_CHANGE_PCT = 50

NOT_READ = "Simulation impossible : les montants du bilan n'ont pas pu être lus."
RELOADED = ("Simulation impossible : une analyse rechargée ne contient pas toutes les lignes du bilan. "
            "Relancez l'analyse avec le PDF.")
NO_MARGIN = ("Simulation impossible : le chiffre d'affaires ou le coût des marchandises manque dans le bilan, "
             "ou il n'est pas cohérent avec les autres lignes.")
NO_OTHER_COSTS = ("Simulation des autres frais impossible : les charges externes, les salaires ou le résultat "
                  "d'exploitation manquent dans le bilan, ou ne sont pas cohérents.")


class SimulationUnavailable(Exception):
    """The balance sheet does not allow it. The message is for the user."""


def read_levers(body: Any) -> dict[str, float]:
    """The change of each lever, in percent; 0 when it is not given. ValueError (readable) for anything else."""
    if not isinstance(body, dict) or set(body) - set(LEVERS):
        raise ValueError("Requête invalide : envoyez en JSON un ou plusieurs changements connus.")
    levers = {}
    for name in LEVERS:
        value = body.get(name, 0)
        # The range also refuses NaN, and an integer too long for a float
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not abs(value) <= MAX_CHANGE_PCT:
            raise ValueError(f"Un changement est un nombre, de -{MAX_CHANGE_PCT} % à +{MAX_CHANGE_PCT} %.")
        levers[name] = float(value)
    return levers


class _Lines:
    """The lines of year N that can be used: reported, not at fault for the checks of the balance sheet, and not
    negative unless it may be (CTR-01 rule 4)."""

    def __init__(self, balance_sheet: dict[str, Any]) -> None:
        self._sheet = balance_sheet
        self._blocked = faulty_inputs(validate(balance_sheet))

    def amount(self, *paths: str) -> Decimal | None:
        """Their sum; None if one of them cannot be used."""
        total = Decimal(0)
        for path in paths:
            entry = line_value(self._sheet, path, "n")
            if entry["status"] != "reported" or (path, "n") in self._blocked:
                return None
            value = Decimal(str(entry["value"]))
            if value < 0 and path not in NEGATIVE_ALLOWED:
                return None
            total += value
        return total


def _with(balance_sheet: dict[str, Any], amounts: dict[str, Decimal]) -> dict[str, Any]:
    changed = copy.deepcopy(balance_sheet)
    for path, amount in amounts.items():
        line_value(changed, path, "n")["value"] = amount   # not rounded: 0.01 is 10 000 € in a balance sheet in millions
    return changed


def _factor(percent: float) -> Decimal:
    return 1 + Decimal(str(percent)) / 100


def simulate(balance_sheet: dict[str, Any], changes: dict[str, float]) -> dict[str, Any]:
    """The answer of ``POST /api/simulate``. ``SimulationUnavailable`` when the lines it needs are not there."""
    levers = {name: float(changes.get(name, 0)) for name in LEVERS}
    lines = _Lines(balance_sheet)
    revenue, goods = lines.amount(REVENUE), lines.amount(COGS)
    if revenue is None or goods is None:
        raise SimulationUnavailable(NO_MARGIN)
    operating = lines.amount(OPERATING_INCOME)
    others = lines.amount(EXTERNAL, STAFF) if operating is not None else None
    if others is None and levers[OTHER_COSTS]:
        raise SimulationUnavailable(NO_OTHER_COSTS)

    new_revenue = revenue * _factor(levers[PRICE]) * _factor(levers[VOLUME])
    new_goods = goods * _factor(levers[PURCHASES]) * _factor(levers[VOLUME])
    amounts = [("revenue", revenue, new_revenue), ("cost_of_goods_sold", goods, new_goods),
               ("gross_profit", revenue - goods, new_revenue - new_goods)]
    changed, indicators = {REVENUE: new_revenue, COGS: new_goods}, [GROSS_MARGIN]
    if others is not None:
        new_others = others * _factor(levers[OTHER_COSTS])
        amounts.append(("other_costs", others, new_others))
    if operating is not None:
        extra = new_others - others if others is not None else Decimal(0)
        changed[OPERATING_INCOME] = operating + (new_revenue - revenue) - (new_goods - goods) - extra
        amounts.append(("operating_income", operating, changed[OPERATING_INCOME]))
        indicators.append(OPERATING_MARGIN)

    simulated_sheet = _with(balance_sheet, changed)
    values = []
    for name in indicators:
        real, simulated = compute(name, balance_sheet, "n"), compute(name, simulated_sheet, "n")
        if real.status != COMPUTED or simulated.status != COMPUTED:   # e.g. no sales: a margin has no meaning
            raise SimulationUnavailable(NO_MARGIN)
        values.append({"indicator_id": name, "real": real.value, "simulated": simulated.value})
    unit = Decimal(str(document_value(balance_sheet, "unit_multiplier")["value"]))
    currency = document_value(balance_sheet, "currency")
    return {
        "simulated": True,
        "levers": levers,
        "unavailable_levers": [] if others is not None else [OTHER_COSTS],
        "currency": currency["value"] if currency["status"] == "reported" else None,
        "amounts": [{"id": name, "real": round_half_up(before * unit), "simulated": round_half_up(after * unit)}
                    for name, before, after in amounts],
        "indicators": values,
    }


__all__ = ["LEVERS", "MAX_CHANGE_PCT", "NOT_READ", "RELOADED", "SimulationUnavailable", "read_levers", "simulate"]
