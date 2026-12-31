"""Register of evidence (DAT-08): the values the code produced or read during an agent's run.

Every ``Evidence`` holds a number, its unit and the CTR-02 typed sources it comes from. The
register of an agent (``RunState.evidence[agent]``) is filled by the code only:

- ``calculer`` with an indicator: result N and N-1, their gap and every input (amount × unit
  multiplier), recomputed from the balance sheet (full labels, never the cut text sent to the model);
  for ``efficiency.receivables_days``, also the amount of ``effet_tresorerie`` (DAT-06);
- ``calculer`` with a free formula: its result only when **every operand** is itself evidence (or a
  neutral constant 100, 365, 360, 12): the sources are those of the operands;
- ``lire_table``: every numeric cell, located by its row key and column;
- ``rechercher_rag``: the numbers of the excerpts, located by their e-mail or note;
- ``lire_reference_secteur``: every sector ratio, dated (exercice, day of reading of the tool:
  that of the local copy when it was used, BEN-03);
- the existing findings the agent is given (``value`` and the sourced numbers of their text);
- the CA N the code adds to the Benchmark task; the indicator the Bilan builder computes itself.

``match_numbers`` compares the numbers of a text with the register. A number matches an evidence
when the gap stays within half a unit of its last written digit (``agents.text_numbers``), in
absolute value, with a compatible unit. Several matches: the entries of the finding's indicator
win, then an exact match wins over a rounding; the same value is cited with all its sources;
different values make the number ambiguous and no source is chosen. No match: no source, never
the closest evidence.
"""

from __future__ import annotations

import ast
import logging
import math
import re
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from externals_api.data_economie import SECTOR_RATIOS_DATASET
from indicators.balance_sheet import PREVIOUS_PERIOD, document_value, line_value
from indicators.base import COMPUTED, IndicatorResult
from tools.sector_benchmark import EARLIER_MEDIANS_KEY, INDICATORS, SOURCE_NAME

from agents.calculator_tool import (
    cash_effect_amount,
    checked_compute,
    current_balance_sheet,
    current_blocked,
)
from agents.findings import Finding, has_fictitious_source, is_fictitious
from agents.text_numbers import PERCENT, POINTS, TextNumber, find_numbers

log = logging.getLogger(__name__)

SOURCED, NO_SOURCE, AMBIGUOUS = "sourced", "no_source", "ambiguous"
SECTOR_PROVIDER = "data.economie.gouv.fr"
INTERNAL_PREFIX = "data/internal/"
NEUTRAL_CONSTANTS = frozenset({100.0, 365.0, 360.0, 12.0})
EVIDENCE_TOOLS = frozenset({"calculer", "lire_table", "rechercher_rag", "lire_reference_secteur"})
QUOTING_RESERVE = "Réserve : données de "   # BEN-07: the start of a reserve of the code that quotes the medians of other years
_EXERCICE = re.compile(r"exercice ([0-9]{4})")
_CENT = Decimal("0.01")


@dataclass(frozen=True)
class Evidence:
    """A value produced or read by the code, with its typed sources (aligned ``periods`` if known). ``quoted`` (BEN-07): only the
    source of the figure that the code quotes in a reserve, never the proof of another number."""

    number: float
    unit: str | None
    sources: tuple[dict[str, Any], ...]
    indicator_id: str | None = None
    periods: tuple[str | None, ...] = ()
    quoted: bool = False


@dataclass(frozen=True)
class NumberMatch:
    """What the code found for one number of a text. ``evidence``: the evidence cited (if sourced)."""

    number: TextNumber
    status: str
    sources: list[dict[str, Any]]
    reason: str | None
    evidence: list[Evidence] = field(default_factory=list)


def today() -> date:
    """Day of reading of an external source (a function, so a test can fix it)."""
    return date.today()


def french_number(number: float) -> str:
    """« 79,06 », « 78,9 », « 1 083 000 », « -12,5 »."""
    text = f"{abs(number):,.2f}".rstrip("0").rstrip(".")
    text = text.replace(",", " ").replace(".", ",")
    return f"-{text}" if number < 0 else text


def unique(sources: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for source in sources:
        if source not in out:
            out.append(source)
    return out


# --- comparison ---------------------------------------------------------------------------------


def _unit_ok(written: str | None, unit: str | None) -> bool:
    if written is None:
        return True
    if written == POINTS:
        return unit in (PERCENT, POINTS)
    return written == unit


def _closeness(number: TextNumber, evidence: Evidence) -> tuple[bool, bool]:
    """(matches within the rounding, matches exactly), in absolute value."""
    target = abs(evidence.number)
    matched = exact = False
    for reading, tolerance in zip(number.readings, number.tolerances, strict=True):
        epsilon = 1e-9 * max(1.0, abs(reading))
        gap = abs(abs(reading) - target)
        matched = matched or gap <= tolerance + epsilon
        exact = exact or gap <= epsilon
    return matched, exact


def _match_one(number: TextNumber, register: list[Evidence], indicator_id: str | None) -> NumberMatch:
    candidates = []
    for evidence in register:
        if _unit_ok(number.unit, evidence.unit):
            matched, exact = _closeness(number, evidence)
            if matched:
                candidates.append((evidence, exact))
    if not candidates:
        return NumberMatch(number, NO_SOURCE, [], f"« {number.text} » ne correspond à aucune donnée lue "
                                                    "par le code (outils, constats existants, bilan).")
    if indicator_id:
        own = [c for c in candidates if c[0].indicator_id == indicator_id]
        candidates = own or candidates
    exact = [c for c in candidates if c[1]]
    candidates = exact or candidates
    values = sorted({abs(c[0].number) for c in candidates})
    if len(values) > 1:
        listed = ", ".join(french_number(v) for v in values)
        return NumberMatch(number, AMBIGUOUS, [], f"« {number.text} » correspond à plusieurs valeurs "
                                                   f"différentes ({listed}) : aucune n'est choisie.")
    chosen = [c[0] for c in candidates]
    return NumberMatch(number, SOURCED, unique(s for e in chosen for s in e.sources), None, chosen)


def _is_quoted(text: str, start: int) -> bool:
    """Whether the number at ``start`` is a median of another year, quoted by the reserve at the end of ``text`` (BEN-07)."""
    return 0 <= text.rfind(QUOTING_RESERVE) < start


def match_numbers(text: str, evidence: Iterable[Evidence], indicator_id: str | None = None) -> list[NumberMatch]:
    """Each number of ``text`` with its sources, or a marker (``no_source`` / ``ambiguous``)."""
    register = list(evidence)
    return [_match_one(number, [e for e in register if e.quoted == _is_quoted(text, number.start)], indicator_id)
            for number in find_numbers(text)]


# --- evidence of the balance sheet --------------------------------------------------------------


def _balance_source(document: str, entry: dict[str, Any]) -> dict[str, Any]:
    return {"type": "balance_sheet", "document": document, "page": entry["source"]["page"],
            "label": entry["source"]["label"], "fictitious": False}


def _reported(balance_sheet: dict[str, Any], name: str) -> Any:
    value = document_value(balance_sheet, name)
    return value["value"] if value["status"] == "reported" else None


def _result_evidence(result: IndicatorResult, multiplier: float, currency: str | None) -> list[Evidence]:
    sources = tuple(i["source"] for i in result.inputs)
    periods = tuple(i["period"] for i in result.inputs)
    found = [Evidence(result.value["number"], result.value["unit"], sources, result.indicator_id, periods)]
    found += [Evidence(i["value"] * multiplier, currency, (i["source"],), result.indicator_id, (i["period"],))
              for i in result.inputs]
    return found


def indicator_evidence(indicator_id: str, balance_sheet: dict[str, Any], period: str = "n",
                       blocked: Any = None) -> list[Evidence]:
    """Result, previous year, gap and inputs of an indicator, tagged with its id. Not computable: []."""
    current = checked_compute(indicator_id, balance_sheet, period, blocked)
    if current.status != COMPUTED:
        return []
    multiplier = float(_reported(balance_sheet, "unit_multiplier") or 1)
    currency = _reported(balance_sheet, "currency")
    found = _result_evidence(current, multiplier, currency)
    if period in PREVIOUS_PERIOD:
        previous = checked_compute(indicator_id, balance_sheet, PREVIOUS_PERIOD[period], blocked)
        if previous.status == COMPUTED:
            found += _result_evidence(previous, multiplier, currency)
            gap = Decimal(str(current.value["number"])) - Decimal(str(previous.value["number"]))
            unit = POINTS if current.value["unit"] == PERCENT else current.value["unit"]
            inputs = (*current.inputs, *previous.inputs)
            found.append(Evidence(float(gap.quantize(_CENT, rounding=ROUND_HALF_UP)), unit,
                                  tuple(i["source"] for i in inputs), indicator_id,
                                  tuple(i["period"] for i in inputs)))
            amount = cash_effect_amount(indicator_id, balance_sheet, period, blocked)
            if amount:   # DAT-06: the effet_tresorerie of calculer, written without sign
                found.append(Evidence(float(abs(amount)), currency,
                                      tuple(i["source"] for i in inputs), indicator_id,
                                      tuple(i["period"] for i in inputs)))
    return found


def revenue_evidence(balance_sheet: dict[str, Any]) -> list[Evidence]:
    """The CA N the code gives to the Benchmark (revenue N × unit multiplier, both reported)."""
    entry = line_value(balance_sheet, "income_statement.revenue", "n")
    multiplier = _reported(balance_sheet, "unit_multiplier")
    if entry["status"] != "reported" or multiplier is None:
        return []
    source = _balance_source(balance_sheet["document"]["source_file"], entry)
    return [Evidence(float(entry["value"]) * float(multiplier), _reported(balance_sheet, "currency"),
                     (source,), None, ("n",))]


def indicator_sources(indicator_id: str, balance_sheet: dict[str, Any], period: str = "n") -> list[dict]:
    """Sources of the inputs of an indicator (an action that targets it without quoting a number)."""
    result = checked_compute(indicator_id, balance_sheet, period)
    return unique(i["source"] for i in result.inputs) if result.status == COMPUTED else []


# --- evidence of the tools ----------------------------------------------------------------------


def _is_number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


def _suffix_unit(name: str) -> str | None:
    if name.endswith("_pct"):
        return PERCENT
    if name.endswith("_eur"):
        return "EUR"
    if name.endswith("_jours"):
        return "days"
    return None


def _formula_parts(formula: str) -> tuple[list[float], bool]:
    """(constants, has a product or a division) of a free formula; ValueError if unreadable."""
    try:
        tree = ast.parse(formula, mode="eval")
    except SyntaxError as exc:
        raise ValueError(formula) from exc
    constants = [float(n.value) for n in ast.walk(tree) if isinstance(n, ast.Constant) and _is_number(n.value)]
    scaled = any(isinstance(n, ast.BinOp) and isinstance(n.op, ast.Mult | ast.Div) for n in ast.walk(tree))
    return constants, scaled


def free_formula_evidence(formula: str, result: object, register: list[Evidence]) -> list[Evidence]:
    """The result of a free formula, only when every operand is evidence (or a neutral constant)."""
    if not _is_number(result):
        return []
    try:
        constants, scaled = _formula_parts(formula)
    except ValueError:
        return []
    operands: list[list[Evidence]] = []
    for constant in constants:
        same = [e for e in register if not e.quoted and math.isclose(abs(e.number), abs(constant), rel_tol=0, abs_tol=1e-9)]
        if same:
            operands.append(same)
        elif constant not in NEUTRAL_CONSTANTS:
            return []   # an operand typed by the model that no evidence backs
    if not operands:
        return []
    units = {e.unit for same in operands for e in same}
    unit = units.pop() if not scaled and len(units) == 1 else None
    sources = tuple(unique(s for same in operands for e in same for s in e.sources))
    return [Evidence(float(result), unit, sources)]


def table_evidence(output: dict[str, Any]) -> list[Evidence]:
    document = str(output["source"]).removeprefix(INTERNAL_PREFIX)
    columns = output["colonnes"]
    fictitious = bool(output.get("donnees_fictives", True))
    found = []
    for row in output["lignes"]:
        for column, cell in zip(columns[1:], row[1:], strict=False):
            if _is_number(cell):
                source = {"type": "internal", "document": document,
                          "locator": f"{columns[0]} {row[0]}, colonne {column}", "fictitious": fictitious}
                found.append(Evidence(float(cell), _suffix_unit(column), (source,)))
    return found


def rag_evidence(output: dict[str, Any]) -> list[Evidence]:
    found = []
    for item in output.get("resultats", []):
        document = str(item["source"]).split(" § ", 1)[0]
        kind = "e-mail" if Path(document).parts[:1] == ("emails",) else "note"
        source = {"type": "internal", "document": document,
                  "locator": f"{kind} du {item.get('date')}, client {item.get('client')}",
                  "fictitious": True}   # data/internal/ is invented (agents/README.md, section 14)
        found += [Evidence(n.value, n.unit, (source,)) for n in find_numbers(str(item.get("extrait", "")))]
    return found


def _day_of_reading(value: object) -> str:
    """BEN-03: the day the tool read its rows (that of the local copy when it was used), else today."""
    if isinstance(value, str):
        try:
            return date.fromisoformat(value).isoformat()
        except ValueError:
            pass
    return today().isoformat()


def sector_evidence(output: dict[str, Any]) -> list[Evidence]:
    if output.get("disponible") is not True:
        return []
    text = str(output["source"])
    year = _EXERCICE.search(text)
    if year is None:
        return []
    base = text.removeprefix(f"{SOURCE_NAME}, ")
    retrieved_at = _day_of_reading(output.get("retrieved_at"))
    found = []
    for name, quantiles in output["indicateurs"].items():
        for quantile, value in quantiles.items():
            if _is_number(value) and name in INDICATORS:
                source = {"type": "external", "provider": SECTOR_PROVIDER, "dataset": SECTOR_RATIOS_DATASET,
                          "locator": f"{base}, champ {INDICATORS[name]}_{quantile}", "data_date": year.group(1),
                          "retrieved_at": retrieved_at, "fictitious": False}
                found.append(Evidence(float(value), _suffix_unit(name), (source,)))
    return found


def earlier_medians_evidence(output: dict[str, Any]) -> list[Evidence]:
    """BEN-07: the two medians that the reserve quotes when the year is unusual, each with the source of its own year."""
    return [replace(evidence, quoted=True) for found in output.get(EARLIER_MEDIANS_KEY, {}).values() for end in ("basse", "haute")
            for evidence in sector_evidence(found[end])]


def tool_evidence(tool: str, arguments: dict[str, Any], output: object, register: list[Evidence]) -> list[Evidence]:
    """Evidence of one successful tool call (nothing for a tool that reads no number)."""
    if not isinstance(output, dict):
        return []
    if tool == "calculer":
        balance_sheet = current_balance_sheet()
        if "indicator_id" in arguments and "resultat" in output and balance_sheet is not None:
            return indicator_evidence(arguments["indicator_id"], balance_sheet,
                                      arguments.get("period", "n"), current_blocked())
        if "formule" in output and "resultat" in output:
            return free_formula_evidence(str(output["formule"]), output["resultat"], register)
        return []
    readers = {"lire_table": table_evidence, "rechercher_rag": rag_evidence,
               "lire_reference_secteur": lambda read: sector_evidence(read) + earlier_medians_evidence(read)}
    return readers[tool](output) if tool in readers else []


def record_tool_evidence(register: list[Evidence], tool: str, arguments: dict[str, Any], output: object) -> None:
    """Add the evidence of a tool call to ``register``. A reading problem loses evidence, never the call."""
    try:
        register.extend(tool_evidence(tool, arguments, output, register))
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        log.warning("evidence_unreadable tool=%s error=%s", tool, type(exc).__name__)


# --- evidence of the existing findings ----------------------------------------------------------


def findings_evidence(findings: list[Finding], visible: list[Finding]) -> list[Evidence]:
    """``value`` and sourced numbers of the findings the agent is given, cited as ``finding``."""
    shown = {id(f) for f in visible}
    found = []
    for position, finding in enumerate(findings, start=1):
        if id(finding) not in shown:
            continue
        source = {"type": "finding", "finding_id": f"F{position}",
                  "fictitious": is_fictitious(finding) or has_fictitious_source(finding)}
        if finding.value is not None:
            found.append(Evidence(float(finding.value["number"]), finding.value["unit"], (source,)))
        found += [Evidence(float(n["value"]), n["unit"], (source,))
                  for n in finding.text_numbers if n["status"] == SOURCED and not _is_quoted(finding.texte, n["start"])]
    return found


__all__ = [
    "AMBIGUOUS",
    "EVIDENCE_TOOLS",
    "NO_SOURCE",
    "SOURCED",
    "Evidence",
    "NumberMatch",
    "findings_evidence",
    "french_number",
    "indicator_evidence",
    "indicator_sources",
    "match_numbers",
    "record_tool_evidence",
    "revenue_evidence",
    "tool_evidence",
]
