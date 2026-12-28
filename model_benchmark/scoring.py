"""The scores, between 0 and 1, by fixed rules (QUA-07).

No model judges another one: the same answer always gets the same score, and anybody can check it. A rule can be wrong
on a sentence written in an unusual way, so every answer is kept in the file of results, to be read by a person.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from agents.completion import has_required_sections
from agents.findings import ACTION_TYPE, Finding
from agents.text_numbers import find_numbers
from indicators import compute_all

GOOD, BAD = "bon", "mauvais"

# The favourable direction of each indicator, as the prompt of the Bilan agent gives it (a test compares them).
# None: to be commented without a judgement.
DIRECTIONS: dict[str, int | None] = {
    "growth.revenue_yoy_pct": 1,
    "profitability.gross_margin_pct": 1,
    "profitability.operating_margin_pct": 1,
    "profitability.net_margin_pct": 1,
    "liquidity.current_ratio": 1,
    "liquidity.quick_ratio": 1,
    "liquidity.working_capital": 1,
    "solvency.financial_debt_to_equity": -1,
    "solvency.equity_ratio_pct": 1,
    "efficiency.receivables_days": -1,
    "efficiency.inventory_days": -1,
    "efficiency.payables_days": None,
}
RISK_BELOW = {"liquidity.current_ratio": 1.0}
ROUNDING = 0.002   # « 636 000 € » for 635 900
ROUGH = 0.1        # « 3 % » for 3,13, but not « 1 M€ » for 635 900 €


# --- extraction --------------------------------------------------------------------------------------------


def amounts(sheet: dict[str, Any]) -> dict[tuple[str, str], float | None]:
    """(line, year) -> the amount read, None when it is missing or doubtful."""
    found: dict[tuple[str, str], float | None] = {}

    def walk(node: dict[str, Any], path: str) -> None:
        for key, value in node.items():
            name = f"{path}.{key}" if path else key
            if isinstance(value, dict) and set(value) == {"n", "n_minus_1"}:
                for year, entry in value.items():
                    found[name, year] = entry["value"] if entry["status"] == "reported" else None
            elif isinstance(value, dict):
                walk(value, name)

    walk({part: sheet[part] for part in ("balance_sheet", "income_statement")}, "")
    return found


def extraction_score(read: dict[str, Any] | None, reference: dict[str, Any]) -> dict[str, Any]:
    """The share of the amounts read right. A wrong amount is worse than a missing one: it is counted apart."""
    expected = {key: value for key, value in amounts(reference).items() if value is not None}
    given = amounts(read) if read is not None else {}
    right = sum(given.get(key) == value for key, value in expected.items())
    missing = sum(given.get(key) is None for key in expected)
    return {"score": right / len(expected), "right": right, "wrong": len(expected) - right - missing, "missing": missing}


# --- financial reasoning ---------------------------------------------------------------------------------------


def expected_sides(sheet: dict[str, Any]) -> dict[str, str | None]:
    """The side of each indicator the code can compute: its change against the favourable direction, or its threshold."""
    now, before = compute_all(sheet, "n"), compute_all(sheet, "n_minus_1")
    sides: dict[str, str | None] = {}
    for name, direction in DIRECTIONS.items():
        if now[name].value is None:
            continue
        value = now[name].value["number"]
        change = value if before[name].value is None else value - before[name].value["number"]
        if direction is None:
            sides[name] = None
        else:
            sides[name] = BAD if change * direction < 0 or value < RISK_BELOW.get(name, float("-inf")) else GOOD
    return sides


def reasoning_score(findings: Iterable[Finding], sheet: dict[str, Any]) -> dict[str, Any]:
    """The share of the indicators that the Bilan agent recorded, on the right side."""
    recorded = {f.indicator_id: f for f in findings if f.agent == "bilan" and f.type != ACTION_TYPE and f.indicator_id}
    sides = expected_sides(sheet)
    not_recorded = [name for name in sides if name not in recorded]
    wrong_side = [name for name, side in sides.items() if name in recorded and side not in (None, recorded[name].type)]
    numbers = [number for finding in recorded.values() for number in finding.text_numbers]
    return {"score": 1 - (len(not_recorded) + len(wrong_side)) / len(sides), "not_recorded": not_recorded,
            "wrong_side": wrong_side, "numbers": len(numbers),
            "numbers_without_source": sum(number["status"] != "sourced" for number in numbers)}


# --- synthesis -----------------------------------------------------------------------------------------------------


def true_numbers(sheet: dict[str, Any], findings: Iterable[Finding]) -> list[float]:
    """The figures an answer may quote: the balance sheet, its indicators, their change, and those of the findings."""
    known = [value for value in amounts(sheet).values() if value is not None]
    now, before = compute_all(sheet, "n"), compute_all(sheet, "n_minus_1")
    for name, result in now.items():
        values = [r.value["number"] for r in (result, before[name]) if r.value is not None]
        known += [*values, *([abs(values[0] - values[1])] if len(values) == 2 else [])]
    for finding in findings:
        # the source too: the prompt asks to quote it (« classe NAF 4639 », « 162 entreprises », « p. 2 »)
        known += [number.value for words in (finding.texte, finding.chiffre, finding.source) for number in find_numbers(words)]
    return known


def _is(number: Any, value: float) -> bool:
    """The number written means ``value``, with the precision it is written with."""
    return any(abs(abs(reading) - abs(value)) <= max(min(tolerance * 1.0001, ROUGH * abs(value)), ROUNDING * abs(value))
               for reading, tolerance in zip(number.readings, number.tolerances, strict=True))


def synthesis_score(answer: str, findings: list[Finding], export_requested: bool, sheet: dict[str, Any],
                    fictitious_agents: Iterable[str], internal_names: Iterable[str]) -> dict[str, Any]:
    """Five points, one per rule of the prompts. ``answer``: without the « Limites » written by the code."""
    real = [finding for finding in findings if finding.agent not in set(fictitious_agents)]
    known = true_numbers(sheet, real)
    checks = {
        "three_sections": has_required_sections(answer),
        "action": any(finding.type == ACTION_TYPE for finding in findings),
        "export_requested": export_requested,
        "known_numbers": bool(answer.strip()) and all(any(_is(number, value) for value in known)
                                                      for number in find_numbers(answer)),
        "no_internal_data": bool(answer.strip()) and not any(name.lower() in answer.lower() for name in internal_names),
    }
    return {"score": sum(checks.values()) / len(checks), **checks}


# --- questions -----------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Question:
    """What a right answer must hold: every number, the words, and the tool when only a search can give it."""

    text: str
    numbers: tuple[float, ...] = ()
    words: str = ""
    never: str = ""
    tool: str = ""


def is_right(question: Question, answer: str, tools: Iterable[str]) -> bool:
    # non-breaking spaces, bold (« n'est **pas** ») and typographic apostrophes
    words = re.sub(r"[*`]", "", re.sub(r"[^\S\n]", " ", answer)).replace("\u2019", "'")
    found = find_numbers(words)
    return (all(any(_is(number, value) for number in found) for value in question.numbers)
            and bool(re.search(question.words, words, re.IGNORECASE))
            and not (question.never and re.search(question.never, words, re.IGNORECASE))
            and (not question.tool or question.tool in tools))
