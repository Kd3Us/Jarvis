"""Revenue N of the company, read by the code from the CA growth finding of the Bilan.

The Benchmark needs the revenue N (``chiffre_affaires_euros``) to choose the sector band,
but the findings it reads carry only ``texte``, ``source`` and ``chiffre`` (the growth
in %). The amount is in the ``formule`` of the growth finding, e.g.
``(5000000-4200000)/4200000*100``: the code extracts it, the model never guesses it.

The repeated N-1 value (``B`` in ``(A-B)/B*100``) tells the growth formula apart from a
margin formula such as ``67200/5000000*100``. Fictitious findings are never used.
"""

from __future__ import annotations

import re

from agents.findings import Finding, is_fictitious

BILAN_AGENT = "bilan"

_NUMBER = r"([0-9]+(?:\.[0-9]+)?)"
# (A-B)/B*100 and ((A-B)/B)*100, spaces removed first
_GROWTH_FORMULAS = (
    re.compile(rf"\({_NUMBER}-{_NUMBER}\)/\2\*100"),
    re.compile(rf"\(\({_NUMBER}-{_NUMBER}\)/\2\)\*100"),
)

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


def find_revenue_n(findings: list[Finding]) -> str | None:
    """CA N in euros (digits only) of the first non-fictitious Bilan growth finding, else None."""
    for finding in findings:
        if finding.agent != BILAN_AGENT or is_fictitious(finding):
            continue
        revenue = _revenue_in(finding.formule)
        if revenue is not None:
            return _as_number_text(revenue)
    return None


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
    "revenue_notice",
]
