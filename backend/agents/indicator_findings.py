"""Findings of the Bilan built by the code from the indicator library (DAT-07).

With a normalized balance sheet (CTR-01), the model sends only ``type``, ``texte``,
``indicator_id`` and ``period`` for each finding. The code fills everything else:

- CTR-02 fields: ``value``, ``formula_latex``, ``inputs`` (with their balance sheet sources)
  and ``assumptions``, from ``indicators`` (computed again here: the model's copy is never read);
- v1 fields, so the screen, the report and the saved file keep working: ``chiffre`` (French
  format, « 79,06 jours »), ``formule`` (numeric formula in currency units, the one
  ``agents/revenue.py`` used to read) and ``source`` (document, year, labels and pages).

A ``bon`` or ``mauvais`` finding must name an indicator computed by the code; a not computable
or inconsistent indicator is refused (the code writes its limit). An ``action`` may target an
indicator: it then shows that indicator's ``chiffre``, ``formule`` and ``source`` but carries
no structured value (``ai`` in CTR-02). ``origin`` is deduced by ``Finding`` and ``id`` given
by ``agents.findings_v2`` (DAT-09). DAT-08: typed CTR-02 ``sources`` are set when the batch is
recorded (``agents.finding_sources``); an action that quotes numbers then gets the v1 ``source`` of
those numbers (``action_source``) instead of its indicator's.

INT-01: one indicator is never both ``bon`` and ``mauvais``, in one batch or against a finding already
recorded: the batch is refused and the model chooses.

DAT-14: with the rules of the screen, its choice is then compared with the figures (``judge``,
``agents.finding_rules.judged_items``).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from indicators import REGISTRY, IndicatorResult
from indicators.balance_sheet import PERIODS
from indicators.base import COMPUTED

from agents.calculator_tool import Inputs, checked_compute, numeric_formula
from agents.findings import FINDING_TYPES, Finding
from agents.limit_causes import technical_cause

ACTION = "action"
PERIOD_LABELS = {"n": "N", "n_minus_1": "N-1"}
UNIT_SUFFIXES = {"percent": " %", "days": " jours", "ratio": ""}
NORMALIZED_SOURCE_SUFFIX = "bilan normalisé"

INDICATOR_FINDINGS_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "constats": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "type": {"type": "string", "enum": list(FINDING_TYPES)},
                    "texte": {"type": "string"},
                    "indicator_id": {"type": "string", "enum": list(REGISTRY)},
                    "period": {"type": "string", "enum": list(PERIODS)},
                },
                "required": ["type", "texte"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["constats"],
    "additionalProperties": False,
}

MISSING_INDICATOR = ("un constat « bon » ou « mauvais » doit porter indicator_id : un indicateur "
                     "calculé par le code. Renvoie tous les constats avec leur indicator_id.")
NOT_COMPUTABLE_REFUSAL = ("{indicator_id} ({period}) non calculable : {cause} N'enregistre aucun "
                          "constat sur cet indicateur (le code écrit la limite) et renvoie les autres.")
TWO_SIDES_REFUSAL = ("{indicator_id} est à la fois « bon » et « mauvais » : un indicateur n'a qu'un seul type. "
                     "Choisis-le d'après l'évolution et le seuil du tableau, puis renvoie tous les constats.")


def _french_number(number: float, decimals: int) -> str:
    return f"{number:,.{decimals}f}".replace(",", " ").replace(".", ",")


def format_chiffre(value: dict[str, Any]) -> str:
    """``{number, unit}`` as shown in v1: « 19,05 % », « 79,06 jours », « 1,50 », « 521 200 EUR »."""
    number, unit = value["number"], value["unit"]
    if unit in UNIT_SUFFIXES:
        return _french_number(number, 2) + UNIT_SUFFIXES[unit]
    decimals = 0 if float(number).is_integer() else 2   # an amount, unit = ISO 4217 code
    return f"{_french_number(number, decimals)} {unit}"


def _source(result: IndicatorResult, document: str) -> str:
    labels = ", ".join(f"{i['source']['label']} ({PERIOD_LABELS[i['period']]}, p. {i['source']['page']})"
                       for i in result.inputs)
    return f"{document}, {NORMALIZED_SOURCE_SUFFIX} : {labels}"


def action_source(document: str, labels: list[tuple[str, str | None, int]]) -> str:
    """v1 source of an action that quotes numbers (DAT-08): the lines behind the numbers found, only.

    ``labels``: (label, period, page) of each balance sheet line; empty when no number was found.
    """
    shown = ", ".join(f"{label} ({PERIOD_LABELS[period]}, p. {page})" if period in PERIOD_LABELS
                      else f"{label} (p. {page})" for label, period, page in labels)
    base = f"{document}, {NORMALIZED_SOURCE_SUFFIX}"
    return f"{base} : {shown}" if shown else base


def _computed(indicator_id: str, period: str, balance_sheet: dict[str, Any], blocked: Inputs) -> IndicatorResult:
    result = checked_compute(indicator_id, balance_sheet, period, blocked)
    if result.status != COMPUTED:
        cause = f"{technical_cause(result.reason or '')}."
        raise ValueError(NOT_COMPUTABLE_REFUSAL.format(indicator_id=indicator_id, period=period, cause=cause))
    return result


def _build_one(item: dict[str, Any], agent: str, balance_sheet: dict[str, Any], blocked: Inputs) -> Finding:
    kind, texte = item["type"], item["texte"]
    indicator_id = item.get("indicator_id")
    period = item.get("period", "n")
    document = balance_sheet["document"]["source_file"]
    if indicator_id is None:
        if kind != ACTION:
            raise ValueError(MISSING_INDICATOR)
        return Finding(kind, texte, f"{document}, {NORMALIZED_SOURCE_SUFFIX}", agent=agent)

    result = _computed(indicator_id, period, balance_sheet, blocked)
    shown = {"source": _source(result, document), "chiffre": format_chiffre(result.value),
             "formule": numeric_formula(indicator_id, balance_sheet, period)}
    if kind == ACTION:   # targets the indicator, no structured value of its own
        return Finding(kind, texte, agent=agent, indicator_id=indicator_id, **shown)
    return Finding(kind, texte, agent=agent, indicator_id=indicator_id, period=period,
                   value=dict(result.value), formula_latex=result.formula_latex,
                   inputs=[dict(i) for i in result.inputs], assumptions=list(result.assumptions), **shown)


def _check_one_side(findings: list[Finding]) -> None:
    """INT-01: ValueError when an indicator is both « bon » and « mauvais » (an action has no side)."""
    sides: dict[str, str] = {}
    for finding in findings:
        if not finding.indicator_id or finding.type == ACTION:
            continue
        if sides.setdefault(finding.indicator_id, finding.type) != finding.type:
            raise ValueError(TWO_SIDES_REFUSAL.format(indicator_id=finding.indicator_id))


def indicator_findings_builder(balance_sheet: dict[str, Any], blocked: Inputs,
                               recorded: Sequence[Finding] = (),
                               judge: Callable[[list], list] | None = None):
    """``findings_builder`` of ``Agent`` for the Bilan with a normalized balance sheet.

    ``recorded``: the findings of the analysis, read again at each batch (``RunState.findings``).
    ``judge``: gives back the batch with the findings that contradict the figures replaced (DAT-14).
    """
    def build(constats: list, agent: str) -> list[Finding]:
        found = [_build_one(item, agent, balance_sheet, blocked) for item in constats]
        if judge is not None:
            _check_one_side(found)   # two sides in one batch: the model chooses, its choice is judged after
            found = [_build_one(item, agent, balance_sheet, blocked) for item in judge(constats)]
        _check_one_side([*recorded, *found])
        return found

    return build


__all__ = [
    "INDICATOR_FINDINGS_SCHEMA",
    "action_source",
    "format_chiffre",
    "indicator_findings_builder",
]
