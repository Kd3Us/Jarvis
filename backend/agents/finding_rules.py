"""What the code guarantees about the findings of the screen analysis (INT-01, D36).

``FindingRules`` is given to ``run_analysis`` by the API only (``SCREEN_RULES``): without it nothing here
runs. The model still chooses its findings and writes its sentences; the code only completes and refuses.

- ``required_indicators``: once a specialist has finished, the indicators it left out although the code can
  compute them get a finding written by the code (``missing_indicator_items`` for the Bilan,
  ``missing_sector_items`` for the Benchmark). ``agents.agent.record_findings`` records it through the tool
  of the model, so its value, sources and trace are the same;
- ``action_agents``: the other agents are not offered the type « action » (``without_actions``): one action
  has one author, the Synthèse;
- with any rule, a finding of the Benchmark has the side of the median (``sector_comparison.sector_side``).

Good or bad is not an opinion here: the favourable direction and the threshold are those of the table of
``prompts/balance_sheet_indicators.md`` (a test compares both), the sector side is the one of the median.
"""

from __future__ import annotations

import copy
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from indicators.base import COMPUTED

from agents.calculator_tool import Inputs, cash_effect, checked_compute
from agents.findings import ACTION_TYPE, Finding
from agents.indicator_findings import format_chiffre
from agents.readable_text import readable_text
from agents.sector_comparison import (
    SECTOR_FIELD,
    ComparisonLine,
    comparison_chiffre,
    sector_side,
)

GOOD, BAD = "bon", "mauvais"
GROWTH = "growth.revenue_yoy_pct"
RECEIVABLES = "efficiency.receivables_days"

# +1: a rise is favourable; -1: a fall is
FAVORABLE: dict[str, int] = {
    GROWTH: 1,
    "profitability.gross_margin_pct": 1,
    "profitability.operating_margin_pct": 1,
    "profitability.net_margin_pct": 1,
    "liquidity.current_ratio": 1,
    RECEIVABLES: -1,
}
RISK_BELOW: dict[str, float] = {"liquidity.current_ratio": 1.0}

_NAMES: dict[str, str] = {
    "profitability.gross_margin_pct": "Le taux de marge brute",
    "profitability.operating_margin_pct": "La marge d'exploitation",
    "profitability.net_margin_pct": "La marge nette",
    "liquidity.current_ratio": "Le ratio de liquidité générale",
}
UNDER_THRESHOLD = ", sous le seuil de risque"


@dataclass(frozen=True)
class FindingRules:
    """``required_indicators``: indicators the code can judge (``FAVORABLE``), in the order of their findings.
    ``action_agents``: the agents that may record an « action »; None: all of them."""

    required_indicators: tuple[str, ...] = ()
    action_agents: tuple[str, ...] | None = None

    def __post_init__(self) -> None:
        unknown = [name for name in self.required_indicators if name not in FAVORABLE]
        if unknown:
            raise ValueError(f"no direction nor threshold for: {', '.join(unknown)}")

    def allows_actions(self, agent: str) -> bool:
        return self.action_agents is None or agent in self.action_agents


SCREEN_RULES = FindingRules(required_indicators=tuple(FAVORABLE), action_agents=("synthese",))


def without_actions(schema: dict) -> dict:
    """A copy of a findings schema whose ``type`` no longer offers « action »."""
    restricted = copy.deepcopy(schema)
    kind = restricted["properties"]["constats"]["items"]["properties"]["type"]
    kind["enum"] = [name for name in kind["enum"] if name != ACTION_TYPE]
    return restricted


# --- the Bilan -------------------------------------------------------------------------------------------


def _shown(number: float, unit: str) -> str:
    """« 20,00 % », « 5,00 points », « 1,50 jour », « 1,26 » (a ratio has no unit)."""
    figure = format_chiffre({"number": number, "unit": "ratio"})
    word = {"percent": "%", "points": "point", "days": "jour"}.get(unit, "")
    plural = "s" if word in ("point", "jour") and number >= 2 else ""   # French: plural from 2
    return f"{figure} {word}{plural}".rstrip()


def _evolution(gap: float, unit: str) -> str:
    if gap == 0:
        return "stable"
    return f"{'hausse' if gap > 0 else 'baisse'} de {_shown(abs(gap), 'points' if unit == 'percent' else unit)}"


def _growth_item(value: float) -> dict[str, str]:
    if value == 0:
        texte = "Le chiffre d'affaires est stable cette année."
    else:
        verb = "progresse" if value > 0 else "recule"
        texte = f"Le chiffre d'affaires {verb} de {_shown(abs(value), 'percent')} cette année."
    return {"type": BAD if value < 0 else GOOD, "texte": texte, "indicator_id": GROWTH}


def _value(indicator_id: str, balance_sheet: dict[str, Any], period: str, blocked: Inputs) -> tuple[float, str] | None:
    result = checked_compute(indicator_id, balance_sheet, period, blocked)
    return (float(result.value["number"]), result.value["unit"]) if result.status == COMPUTED else None


def _indicator_item(indicator_id: str, balance_sheet: dict[str, Any], blocked: Inputs) -> dict[str, str] | None:
    """The finding of one indicator, or None: not computable, or nothing to judge it with."""
    current = _value(indicator_id, balance_sheet, "n", blocked)
    if current is None:
        return None
    value, unit = current
    if indicator_id == GROWTH:
        return _growth_item(value)
    previous = _value(indicator_id, balance_sheet, "n_minus_1", blocked)
    at_risk = value < RISK_BELOW.get(indicator_id, float("-inf"))
    if previous is None and not at_risk:
        return None
    if indicator_id == RECEIVABLES:
        texte = f"Les créances clients représentent {_shown(value, unit)} de chiffre d'affaires cette année"
    else:
        texte = f"{_NAMES[indicator_id]} est de {_shown(value, unit)} cette année"
    gap = 0.0
    if previous is not None:
        gap = round(value - previous[0], 2)
        texte += f", contre {_shown(previous[0], unit)} l'année précédente : {_evolution(gap, unit)}"
        effect = cash_effect(indicator_id, balance_sheet, "n", blocked)   # DAT-06, receivables only
        if effect is not None:
            amount = format_chiffre({"number": effect["montant"], "unit": effect["unite"]})
            texte += f", soit {amount} de {effect['formulation']}"
    texte += f"{UNDER_THRESHOLD if at_risk else ''}."
    bad = at_risk or gap * FAVORABLE[indicator_id] < 0
    return {"type": BAD if bad else GOOD, "texte": readable_text(texte), "indicator_id": indicator_id}


def missing_indicator_items(rules: FindingRules, balance_sheet: dict[str, Any], blocked: Inputs,
                            recorded: Iterable[Finding]) -> list[dict[str, str]]:
    """The findings, as the model would send them, of the required indicators nobody recorded."""
    known = {finding.indicator_id for finding in recorded if finding.type != ACTION_TYPE}
    items = [_indicator_item(name, balance_sheet, blocked) for name in rules.required_indicators if name not in known]
    return [item for item in items if item is not None]


# --- the Benchmark ---------------------------------------------------------------------------------------


def _sector_item(line: ComparisonLine) -> dict[str, str]:
    if line.company == line.median:
        side = "à"
    else:
        side = "sous" if line.company < line.median else "au-dessus de"
    where = f", {line.position}" if line.position and line.company != line.median else ""
    texte = (f"{_NAMES[line.indicator_id]} ({_shown(line.company, 'percent')}) est {side} la médiane du secteur "
             f"({_shown(line.median, 'percent')}){where}.")
    return {"type": sector_side(line), "texte": texte, SECTOR_FIELD: line.indicator}


def missing_sector_items(rules: FindingRules, lines: Iterable[ComparisonLine],
                         recorded: Iterable[Finding]) -> list[dict[str, str]]:
    """The findings of the comparison lines (required indicators only) nobody recorded."""
    known = {finding.chiffre for finding in recorded if finding.type != ACTION_TYPE}
    return [_sector_item(line) for line in lines
            if line.indicator_id in rules.required_indicators and comparison_chiffre(line) not in known]


__all__ = [
    "FAVORABLE",
    "RISK_BELOW",
    "SCREEN_RULES",
    "FindingRules",
    "missing_indicator_items",
    "missing_sector_items",
    "without_actions",
]
