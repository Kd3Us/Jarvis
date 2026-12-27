"""Revenue N of the company, read by the code from the CA growth finding of the Bilan.

The Benchmark needs the revenue N (``chiffre_affaires_euros``) to choose the sector band,
but the findings it reads carry only ``texte``, ``source`` and ``chiffre`` (the growth
in %). The amount is in the ``formule`` of the growth finding, e.g.
``(5000000-4200000)/4200000*100``: the code extracts it, the model never guesses it.

The repeated N-1 value (``B`` in ``(A-B)/B*100``) tells the growth formula apart from a
margin formula such as ``67200/5000000*100``. Fictitious findings are never used.

Fallback, only when no growth formula is found: in ratio formulas ``X/D*100`` and
``X/D*365`` (margins, DSO...) the CA N is the usual denominator. The denominator ``D``
shared by at least 2 distinct real Bilan findings is taken as the CA N; a tie between
denominators, a single finding or ``D <= 0`` gives no CA N rather than a guess.

With a normalized balance sheet (DAT-07), the CA N is read in it instead, never in a formula:
``income_statement.revenue`` N ``reported`` × ``document.unit_multiplier`` ``reported``
(``revenue_from_balance_sheet``); anything else gives no CA N (« introuvable »).
"""

from __future__ import annotations

import math
import re
from decimal import Decimal
from typing import Any

from indicators.balance_sheet import document_value, line_value

from agents.findings import Finding, is_fictitious

BILAN_AGENT = "bilan"
REVENUE_FIELD = "income_statement.revenue"

_NUMBER = r"([0-9]+(?:\.[0-9]+)?)"
# (A-B)/B*100 and ((A-B)/B)*100, spaces removed first
_GROWTH_FORMULAS = (
    re.compile(rf"\({_NUMBER}-{_NUMBER}\)/\2\*100"),
    re.compile(rf"\(\({_NUMBER}-{_NUMBER}\)/\2\)\*100"),
)
# Fallback: X/D*100 and X/D*365, spaces removed first; group 2 is the denominator D
_RATIO_FORMULA = re.compile(rf"{_NUMBER}/{_NUMBER}\*(?:100|365)")
_MIN_RATIO_FINDINGS = 2

REVENUE_TAG = "ca_n_bilan"
REVENUE_FOUND_INSTRUCTION = (
    "CA N en euros, extrait par le code du constat de croissance du Bilan : "
    "passe ce nombre tel quel en chiffre_affaires_euros."
)
REVENUE_MISSING_VALUE = "introuvable"
REVENUE_MISSING_INSTRUCTION = (
    "Aucun CA N dans les constats du Bilan : n'appelle pas lire_reference_secteur, "
    "n'enregistre aucune comparaison et dis-le dans ton résumé."
)


def _revenue_in(formula: str) -> str | None:
    compact = "".join(formula.split())
    for pattern in _GROWTH_FORMULAS:
        match = pattern.fullmatch(compact)
        if match is not None:
            return match.group(1)
    return None


def _as_number_text(value: str) -> str:
    """``"5000000"`` and ``"5000000.0"`` -> ``"5000000"``; ``"5000000.5"`` stays as is."""
    number = float(value)
    return str(int(number)) if number.is_integer() else value


def _real_bilan_findings(findings: list[Finding]) -> list[Finding]:
    return [f for f in findings if f.agent == BILAN_AGENT and not is_fictitious(f)]


def _denominator_in(formula: str) -> str | None:
    match = _RATIO_FORMULA.fullmatch("".join(formula.split()))
    return match.group(2) if match is not None else None


def _revenue_from_ratios(findings: list[Finding]) -> str | None:
    """Denominator shared by the most distinct ratio findings (at least 2), else None.

    A tie between denominators or a denominator <= 0 gives None.
    """
    distinct: list[Finding] = []
    for finding in findings:
        if finding not in distinct:  # the same finding recorded twice counts once
            distinct.append(finding)
    counts: dict[float, int] = {}
    first_text: dict[float, str] = {}
    for finding in distinct:
        denominator = _denominator_in(finding.formule)
        if denominator is None:
            continue
        value = float(denominator)  # "5000000" and "5000000.0" are the same denominator
        counts[value] = counts.get(value, 0) + 1
        first_text.setdefault(value, denominator)
    if not counts:
        return None
    best = max(counts.values())
    leaders = [value for value, count in counts.items() if count == best]
    if best < _MIN_RATIO_FINDINGS or len(leaders) != 1 or leaders[0] <= 0:
        return None
    return _as_number_text(first_text[leaders[0]])


def find_revenue_n(findings: list[Finding]) -> str | None:
    """CA N in euros (digits only) read from the real (non-fictitious) Bilan findings, else None.

    First the growth formula of the first Bilan growth finding, then the ratio fallback.
    """
    bilan = _real_bilan_findings(findings)
    for finding in bilan:
        revenue = _revenue_in(finding.formule)
        if revenue is not None:
            return _as_number_text(revenue)
    return _revenue_from_ratios(bilan)


def revenue_from_balance_sheet(balance_sheet: dict[str, Any]) -> str | None:
    """CA N in currency units (digits only) read in the normalized balance sheet, else None.

    Needs the revenue N and the unit multiplier both ``reported`` (rules 1 and 2 of CTR-01) and
    a positive finite revenue; a missing, ambiguous or unusable value gives None, never a guess.
    """
    revenue = line_value(balance_sheet, REVENUE_FIELD, "n")
    multiplier = document_value(balance_sheet, "unit_multiplier")
    if revenue["status"] != "reported" or multiplier["status"] != "reported":
        return None
    if not math.isfinite(revenue["value"]) or revenue["value"] <= 0:
        return None
    amount = Decimal(str(revenue["value"])) * Decimal(str(multiplier["value"]))
    text = format(amount, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def revenue_notice(revenue: str | None) -> str:
    """Block added by the code to the Benchmark task: the CA N, or why there is none."""
    value, instruction = ((revenue, REVENUE_FOUND_INSTRUCTION) if revenue is not None
                          else (REVENUE_MISSING_VALUE, REVENUE_MISSING_INSTRUCTION))
    return f"<{REVENUE_TAG}>\n{value}\n</{REVENUE_TAG}>\n{instruction}"


__all__ = [
    "BILAN_AGENT",
    "REVENUE_FOUND_INSTRUCTION",
    "REVENUE_MISSING_INSTRUCTION",
    "REVENUE_MISSING_VALUE",
    "REVENUE_TAG",
    "find_revenue_n",
    "revenue_from_balance_sheet",
    "revenue_notice",
]
