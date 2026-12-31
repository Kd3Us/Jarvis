"""What the code guarantees about the findings of the screen analysis (INT-01, D36).

``FindingRules`` is given to ``run_analysis`` by the API (``SCREEN_RULES``) and by ``model_benchmark``: without it nothing
here runs. The model still chooses its findings and writes its sentences; the code completes, corrects and refuses.

- ``required_indicators``: once a specialist has finished, the indicators it left out although the code can
  compute them get a finding written by the code (``missing_indicator_items`` for the Bilan,
  ``missing_sector_items`` for the Benchmark). ``agents.agent.record_findings`` records it through the tool
  of the model, so its value, sources and trace are the same;
- ``action_agents``: the other agents are not offered the type « action » (``without_actions``): one action
  has one author, the Synthèse;
- ``corrects_findings``: « bon » or « hausse de 5 points » for a margin that lost 5 points is replaced by the sentence of
  the code (``judged_items``, DAT-14);
- with any rule, a finding of the Benchmark has the side of the median (``sector_comparison.sector_side``).

Good or bad is not an opinion here: the favourable direction and the threshold are those of the table of
``prompts/balance_sheet_indicators.md`` (a test compares both), the sector side is the one of the median.
"""

from __future__ import annotations

import copy
import logging
import re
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
from agents.text_numbers import DAYS, EUR, PERCENT, POINTS, TextNumber, find_numbers

log = logging.getLogger(__name__)

GOOD, BAD = "bon", "mauvais"
GROWTH = "growth.revenue_yoy_pct"
RECEIVABLES = "efficiency.receivables_days"
INVENTORY = "efficiency.inventory_days"

# +1: a rise is favourable; -1: a fall is
FAVORABLE: dict[str, int] = {
    GROWTH: 1,
    "profitability.gross_margin_pct": 1,
    "profitability.operating_margin_pct": 1,
    "profitability.net_margin_pct": 1,
    "liquidity.current_ratio": 1,
    RECEIVABLES: -1,
}
# Every indicator the table of the prompt judges: the required ones and five others (DAT-14)
DIRECTIONS: dict[str, int] = {
    **FAVORABLE,
    "liquidity.quick_ratio": 1,
    "liquidity.working_capital": 1,
    "solvency.financial_debt_to_equity": -1,
    "solvency.equity_ratio_pct": 1,
    INVENTORY: -1,
}
RISK_BELOW: dict[str, float] = {"liquidity.current_ratio": 1.0}

_NAMES: dict[str, str] = {
    "profitability.gross_margin_pct": "Le taux de marge brute",
    "profitability.operating_margin_pct": "La marge d'exploitation",
    "profitability.net_margin_pct": "La marge nette",
    "liquidity.current_ratio": "Le ratio de liquidité générale",
    "liquidity.quick_ratio": "Le ratio de liquidité réduite",
    "liquidity.working_capital": "Le fonds de roulement",
    "solvency.financial_debt_to_equity": "La dette financière rapportée aux capitaux propres",
    "solvency.equity_ratio_pct": "L'autonomie financière",
}
# « Les stocks représentent 19,01 jours d'achats consommés »
_DAYS_OF: dict[str, tuple[str, str]] = {
    RECEIVABLES: ("Les créances clients", "de chiffre d'affaires"),
    INVENTORY: ("Les stocks", "d'achats consommés"),
}
UNDER_THRESHOLD = ", sous le seuil de risque"


@dataclass(frozen=True)
class FindingRules:
    """``required_indicators``: indicators the code can judge (``FAVORABLE``), in the order of their findings.
    ``action_agents``: the agents that may record an « action »; None: all of them. ``corrects_findings``: off, the
    mistakes of the model stay (``model_benchmark`` counts them)."""

    required_indicators: tuple[str, ...] = ()
    action_agents: tuple[str, ...] | None = None
    corrects_findings: bool = False

    def __post_init__(self) -> None:
        unknown = [name for name in self.required_indicators if name not in FAVORABLE]
        if unknown:
            raise ValueError(f"no direction nor threshold for: {', '.join(unknown)}")

    def allows_actions(self, agent: str) -> bool:
        return self.action_agents is None or agent in self.action_agents


SCREEN_RULES = FindingRules(required_indicators=tuple(FAVORABLE), action_agents=("synthese",), corrects_findings=True)


def without_actions(schema: dict) -> dict:
    """A copy of a findings schema whose ``type`` no longer offers « action »."""
    restricted = copy.deepcopy(schema)
    kind = restricted["properties"]["constats"]["items"]["properties"]["type"]
    kind["enum"] = [name for name in kind["enum"] if name != ACTION_TYPE]
    return restricted


# --- the Bilan -------------------------------------------------------------------------------------------


def _shown(number: float, unit: str) -> str:
    """« 20,00 % », « 5,00 points », « 1,50 jour », « 1,26 » (a ratio has no unit), « 58 500 EUR » (an amount)."""
    if unit not in ("percent", "points", "days", "ratio"):
        return format_chiffre({"number": number, "unit": unit})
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
    if indicator_id in _DAYS_OF:
        balance, base = _DAYS_OF[indicator_id]
        texte = f"{balance} représentent {_shown(value, unit)} {base} cette année"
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
    bad = at_risk or gap * DIRECTIONS[indicator_id] < 0
    return {"type": BAD if bad else GOOD, "texte": readable_text(texte), "indicator_id": indicator_id}


def missing_indicator_items(rules: FindingRules, balance_sheet: dict[str, Any], blocked: Inputs,
                            recorded: Iterable[Finding]) -> list[dict[str, str]]:
    """The findings, as the model would send them, of the required indicators nobody recorded."""
    known = {finding.indicator_id for finding in recorded if finding.type != ACTION_TYPE}
    items = [_indicator_item(name, balance_sheet, blocked) for name in rules.required_indicators if name not in known]
    return [item for item in items if item is not None]


# --- the side and the direction of a finding of the model (DAT-14) ----------------------------------------

_WORDS = {
    # « une baisse progressive » is no progress; « liquidité réduite » is the name of a ratio
    "up": r"hausses?|augment\w*|progress(?!i[fv])\w*|croissances?|cro[iî](?:t|ssent)|accro[iî]\w*|remont\w*"
          r"|mont(?:e|ent|ée?s?)|grimp\w*",
    "down": r"baiss\w*|diminu\w*|recul\w*|replis?|chut\w*|(?<!liquidité.)rédui\w*|réductions?|contract\w*",
    "better": r"amélior\w*|redress\w*",
    "worse": r"dégrad\w*|détérior\w*",
    "won": r"(?:re)?gagn\w*|gains?",
    "lost": r"perd\w*|pertes?",
}
_BETWEEN = r"[^\w.,;:!?]"   # a space, a quote, a bracket, a star: what may stand between two words of a group
_MOVE = re.compile(
    rf"\b(?:{'|'.join(f'(?P<{kind}>{words})' for kind, words in _WORDS.items())})"
    # one free word before « de »: « une hausse sensible de », « augmente nettement de ». Never « n'augmente pas de », « une
    # progression négative de », nor after « croissance », the name of an indicator too (« la croissance ralentit de »)
    rf"(?:(?<!croissance){_BETWEEN}+(?!(?:pas|jamais|négati\w*)\b)\w+(?={_BETWEEN}+(?:de|d)\b))?"
    rf"(?:{_BETWEEN}+(?:de|d|environ|près|plus|moins|presque|quelque))*{_BETWEEN}*$", re.IGNORECASE)
_MORE_OR_LESS = re.compile(r"\s*(?:de|en)\s+(?:(?P<up>plus)|(?P<down>moins))\b", re.IGNORECASE)
_LONGEST_MOVE = 50   # characters read before a number, never the whole text (UX-05)
# With a negative figure, these words turn the others round: « la perte diminue » is a margin that rises
_LOSS = re.compile(r"\b(?:pertes?|perd\w*|déficit\w*|insuffisan\w*|besoins?)\b", re.IGNORECASE)


def _evolution_of(indicator_id: str, value: float, balance_sheet: dict[str, Any], blocked: Inputs) -> float:
    """What the figure gained or lost in one year; 0 when there is no year before."""
    if indicator_id == GROWTH:
        return value
    previous = _value(indicator_id, balance_sheet, "n_minus_1", blocked)
    return round(value - previous[0], 2) if previous is not None else 0.0


def _numbers_of_the_gap(texte: str, indicator_id: str, unit: str, gap: float) -> list[TextNumber]:
    """The figures of the sentence that can be the evolution: same value, once rounded, in one of its units."""
    numbers = find_numbers(texte)
    if indicator_id == GROWTH:
        units: tuple[str | None, ...] = (PERCENT, None)
    elif unit == "percent":   # « baisse de 5 % » for 5 points; next to a figure in points, « 5 % » is something else
        units = (POINTS, None) if any(n.unit == POINTS for n in numbers) else (PERCENT, None)
    else:
        units = {"days": (DAYS, None), "ratio": (None, POINTS, EUR)}.get(unit, (unit, None))
    return [n for n in numbers if n.unit in units
            and any(abs(abs(reading) - abs(gap)) <= tolerance + 1e-9
                    for reading, tolerance in zip(n.readings, n.tolerances, strict=True))]


def _said_move(texte: str, number: TextNumber, indicator_id: str) -> int:
    """What the words around the figure say of the indicator: +1 it rises, -1 it falls, 0 nothing clear."""
    direction, sign = DIRECTIONS[indicator_id], number.text[0]
    move = _MOVE.search(texte, max(0, number.start - _LONGEST_MOVE), number.start)
    if move is not None:
        said = {"up": 1, "down": -1, "better": direction, "worse": -direction,
                # « gagner 5 jours » can be a rise or a fall of the days: only read where a rise is good news
                "won": max(direction, 0), "lost": min(-direction, 0)}[move.lastgroup]
        return -said if said > 0 and sign in "-−" else said   # « une progression de -5 % »
    if sign == "+" and (number.unit != PERCENT or indicator_id == GROWTH):   # « +3 % » can be the margin of this year
        return 1
    if sign in "-−" and (number.unit in (POINTS, DAYS) or indicator_id == GROWTH):   # not a level: « -59 500 € »
        return -1
    after = _MORE_OR_LESS.match(texte, number.end)
    return 0 if after is None else 1 if after["up"] else -1


def _says_the_opposite(texte: str, indicator_id: str, unit: str, value: float, gap: float) -> bool:
    """« hausse de 5 points » for a fall of 5 points. Only the words next to the figure of the evolution count:
    « des ventes en hausse de 20 % » says nothing of a margin that lost 5 points. When the right word is written with
    this figure too, the other one is about something else (« après une hausse de 5 points l'année d'avant »)."""
    if indicator_id != GROWTH and min(value, value - gap) < 0 and _LOSS.search(texte):
        return False
    said = [_said_move(texte, number, indicator_id) * gap for number in _numbers_of_the_gap(texte, indicator_id, unit, gap)]
    return any(move < 0 for move in said) and not any(move > 0 for move in said)


def _judged(item: dict[str, Any], balance_sheet: dict[str, Any], blocked: Inputs) -> dict[str, Any]:
    indicator_id, side = item.get("indicator_id"), item["type"]
    if side not in (GOOD, BAD) or indicator_id not in DIRECTIONS:
        return item
    own = _indicator_item(indicator_id, balance_sheet, blocked)
    if own is None:   # not computable, or no year before: nothing to judge it with
        return item
    value, unit = _value(indicator_id, balance_sheet, "n", blocked)
    may_be_severe = side == BAD and value < 0   # a loss that shrinks is still a loss: the model may say so
    if side != own["type"] and not may_be_severe:
        reason = "side"
    elif item.get("period", "n") == "n" and _says_the_opposite(
            item["texte"], indicator_id, unit, value, _evolution_of(indicator_id, value, balance_sheet, blocked)):
        own, reason = {**own, "type": side}, "direction"
    else:
        return item
    log.info("finding_corrected indicator=%s reason=%s", indicator_id, reason)
    return own


def judged_items(items: Iterable[dict[str, Any]], balance_sheet: dict[str, Any], blocked: Inputs,
                 recorded: Iterable[Finding] = ()) -> list[dict[str, Any]]:
    """The findings sent by the Bilan, each one that contradicts the figures replaced by the one of the code.

    A finding of the year before takes the side of the indicator too: one indicator has one side (INT-01), and the
    sentence of the code gives both years. It is written once, and not at all when the indicator is already
    ``recorded``: the model called again repeats its mistake, and its other findings are kept."""
    known = {finding.indicator_id for finding in recorded if finding.type != ACTION_TYPE}
    judged: list[dict[str, Any]] = []
    for item in items:
        new = _judged(item, balance_sheet, blocked)
        if new is item or (new not in judged and new["indicator_id"] not in known):
            judged.append(new)
    return judged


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
    "DIRECTIONS",
    "FAVORABLE",
    "RISK_BELOW",
    "SCREEN_RULES",
    "FindingRules",
    "judged_items",
    "missing_indicator_items",
    "missing_sector_items",
    "without_actions",
]
