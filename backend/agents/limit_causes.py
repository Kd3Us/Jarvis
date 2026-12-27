"""Cause of a not computable indicator, in two wordings (UX-10).

The indicator engine gives a technical reason (``indicators.base``, ``checked_compute``), such as
« not computable: missing income_statement.revenue (n) ». Two readers, two texts:

- ``plain_cause``: the user, in « Limites ». Everyday French, every balance sheet line by its name
  (``LINE_NAMES_FR``), never an internal identifier;
- ``technical_cause``: the model, in the refusal of ``enregistrer_constats``. It keeps the CTR-01
  paths, the ones ``calculer`` returns.
"""

from __future__ import annotations

import logging
import re

from indicators.balance_sheet import LINE_NAMES_FR

log = logging.getLogger(__name__)

REASON_PREFIX = "not computable: "
INCONSISTENT = "inconsistent"   # reason of an indicator that reads a line at fault (DAT-07)
PERIOD_LABELS = {"n": "N", "n_minus_1": "N-1"}
UNKNOWN_CAUSE = "donnée du bilan non utilisable"

# A line in a reason: « missing income_statement.revenue (n_minus_1) »; status and period optional
_LINE = re.compile(r"(?:(missing|ambiguous) )?((?:balance_sheet|income_statement)(?:\.[a-z_]+)+)"
                   r"(?: \((n|n_minus_1)\))?")
# Sums named by the registry formulas themselves: not CTR-01 lines
_SUMS_FR = {"short-term liabilities": "dettes à court terme",
            "purchases": "achats consommés et charges externes"}


def _lines(cause: str, status: str = "") -> list[str]:
    """French names of the lines of a reason that have this status: « stocks » (N)."""
    return [f"« {LINE_NAMES_FR[path]} »" + (f" ({PERIOD_LABELS[period]})" if period else "")
            for found, path, period in _LINE.findall(cause) if found == status]


def _document_value(name: str, cause: str) -> str:
    """A value of ``document`` (unit, currency) not read, or read in several ways."""
    if "ambiguous" in cause:
        return f"{name} incertaine, plusieurs lectures possibles du bilan"
    return f"{name} non lue dans le bilan"


def _unread_lines(cause: str) -> str:
    """Lines not read, then lines with several possible amounts; empty when the reason has none."""
    parts = []
    if missing := _lines(cause, "missing"):
        amounts = "montant non lu" if len(missing) == 1 else "montants non lus"
        parts.append(f"{amounts} dans le bilan pour {', '.join(missing)}")
    if ambiguous := _lines(cause, "ambiguous"):
        parts.append(f"plusieurs montants possibles dans le bilan pour {', '.join(ambiguous)}")
    return " ; ".join(parts)


def plain_cause(reason: str) -> str:
    """Cause for the user. A reason without a wording here is logged, never shown as it is."""
    cause = reason.removeprefix(REASON_PREFIX)
    if cause.startswith("unit_multiplier not reported"):
        return _document_value("unité des montants", cause)
    if cause.endswith("document.currency"):
        return _document_value("devise des montants", cause)
    if cause.startswith("no previous year"):
        return "pas d'exercice N-2 dans le bilan"
    if cause.startswith("division by zero"):
        zero = _lines(cause) or [f"« {name} »" for what, name in _SUMS_FR.items() if what in cause]
        return f"division par zéro, car {', '.join(zero)} vaut 0" if zero else "division par zéro"
    if cause.startswith("non-positive"):
        return "capitaux propres négatifs : le ratio n'aurait pas de sens"
    if cause.startswith(INCONSISTENT):
        return f"incohérence entre les montants du bilan, qui touche {', '.join(_lines(cause))}"
    if cause.startswith("negative"):
        return f"montant négatif anormal pour {', '.join(_lines(cause))}"
    unread = _unread_lines(cause)
    if not unread:
        log.warning("limit_cause_unknown reason=%s", cause)
    return unread or UNKNOWN_CAUSE


def technical_cause(reason: str) -> str:
    """Cause for the model, with the CTR-01 names."""
    cause = reason.removeprefix(REASON_PREFIX)
    if cause.startswith("unit_multiplier not reported"):
        status = cause.removeprefix("unit_multiplier not reported").strip()
        return f"unité des montants (unit_multiplier) non lue dans le bilan {status}".strip()
    if cause.endswith("document.currency"):
        return "devise des montants (document.currency) non lue dans le bilan"
    if cause.startswith("no previous year"):
        return "pas d'exercice N-2 dans le bilan normalisé"
    if cause.startswith("division by zero"):
        return "division par zéro " + cause.removeprefix("division by zero").strip()
    if cause.startswith("non-positive"):
        return "capitaux propres négatifs : le ratio n'aurait pas de sens"
    if cause.startswith(INCONSISTENT):
        lines = cause.removeprefix(INCONSISTENT).strip()
        return f"incohérence comptable du bilan normalisé sur {lines} (contrôles de cohérence)"
    if cause.startswith("negative"):
        return f"montant négatif non autorisé ({cause})"
    return f"lignes du bilan manquantes ou ambiguës : {cause}"


__all__ = ["INCONSISTENT", "PERIOD_LABELS", "plain_cause", "technical_cause"]
