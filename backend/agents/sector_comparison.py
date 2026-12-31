"""What the Benchmark may compare to its sector, computed by the code (BEN-04, D33).

Comparability, from the official field descriptions of the INPI/BCE dataset ``ratios_inpi_bce``
(company level, data.economie.gouv.fr, read on 2026-12-27). The sector dataset
``ratios_inpi_bce_sectors`` describes none of its fields: that it uses the same formulas is a
deduction from the field names, and the division of the two margins by the revenue is published
nowhere.

- ``marge_brute_pct``: INPI gross margin = FL - (FS + FT + FU + FV), also minus the consumed raw
  materials; ours is revenue minus consumed goods only. Comparable, with a reserve.
- ``marge_nette_pct``: INPI net income = HN (or DI); the denominator of the sector ratio is not
  published. Comparable, with a reserve.
- ``delai_clients_jours`` / ``delai_fournisseurs_jours``: TTC over TTC on 360 days at the INPI (VAT
  20 % when the VAT line is missing), billed purchases for the suppliers; ours are TTC over HT on
  365 days, on consumed purchases. Never compared (a conversion is a possible follow-up, D33).

The reserve of each margin is written by the code at the end of the text of the finding, never left
to the model. With a normalized balance sheet (v2), ``compare`` computes the company value (indicator
library, DAT-05), the gap to the median and the position in the quartiles, and
``comparison_chiffre`` writes the line with the year of the sector data.

Two cautions (BEN-07, D73): the reserve says first when the median of the year is unusual (``unusual_year``), with those of the years
before; the gross margin of a company that does not resell goods is not in the reading, so it is not compared.

Good or bad (INT-01, ``sector_side``): for both margins higher is better, so a margin under the median is
« mauvais », else « bon ». Checked only for the screen analysis (``by_median``): a real analysis had recorded
« bon » for a gross margin under the median, next to « mauvais » for its fall.
"""

from __future__ import annotations

import copy
import re
from collections.abc import Callable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from indicators.base import COMPUTED
from tools.sector_benchmark import EARLIER_MEDIANS_KEY, INDICATORS, SOURCE_NAME

from agents.calculator_tool import Inputs, checked_compute
from agents.evidence import Evidence, indicator_sources, sector_evidence, unique
from agents.findings import FINDING_TYPES, FINDINGS_SCHEMA, Finding
from agents.text_numbers import PERCENT, POINTS

COMPARABLE: dict[str, str] = {
    "marge_brute_pct": "profitability.gross_margin_pct",
    "marge_nette_pct": "profitability.net_margin_pct",
}
NOT_COMPARED: tuple[str, ...] = ("delai_clients_jours", "delai_fournisseurs_jours")
_DEDUCTION = "formule sectorielle déduite de celle du jeu INPI par entreprise"
RESERVES: dict[str, str] = {
    "marge_brute_pct": ("Réserve : l'INPI retire aussi de la marge brute les matières premières consommées, "
                        f"que notre calcul ne déduit pas ; {_DEDUCTION}."),
    "marge_nette_pct": ("Réserve : le dénominateur du ratio sectoriel n'est pas publié par l'INPI "
                        f"(chiffre d'affaires supposé) ; {_DEDUCTION}."),
}

# BEN-07 (D73): first in the reserve when the median of the year is unusual (``evidence.QUOTING_RESERVE`` is its start)
UNUSUAL_YEAR = "données de {year}, année inhabituelle (de {first} à {last}, la médiane du secteur était {was} %)"

BELOW_Q1 = "sous le 1er quartile"
Q1_TO_MEDIAN = "entre le 1er quartile et la médiane"
AT_MEDIAN = "à la médiane"
MEDIAN_TO_Q3 = "entre la médiane et le 3e quartile"
ABOVE_Q3 = "au-dessus du 3e quartile"

SECTOR_FIELD = "indicateur_secteur"
ACTION = "action"
_CENT = Decimal("0.01")

MISSING_SECTOR_INDICATOR = (
    "un constat « bon » ou « mauvais » du Benchmark doit porter indicateur_secteur "
    f"({' ou '.join(COMPARABLE)}) : renvoie tous les constats."
)
NOT_COMPARED_REFUSAL = ("{indicator} n'est pas comparable au secteur (définitions INPI différentes) : "
                        "aucun constat dessus, renvoie les autres.")
NO_LINE_REFUSAL = ("{indicator} : aucune ligne de comparaison calculée par le code (indicateur de "
                   "l'entreprise non calculable ou ratio du secteur absent) : renvoie les autres constats.")
WRONG_SIDE_REFUSAL = ("{indicator} : {line}. Par rapport au secteur, ce constat est « {side} » : renvoie tous les "
                      "constats, avec ce type et un texte qui va dans ce sens.")


# --- comparison computed by the code -------------------------------------------------------------


@dataclass(frozen=True)
class ComparisonLine:
    """One sector indicator compared: company value, sector quartiles, gap, position, year."""

    indicator: str
    indicator_id: str
    company: float
    median: float
    q25: float | None
    q75: float | None
    gap: float
    position: str | None
    data_year: str
    reserve: str


def position(value: float, q25: float | None, q50: float | None, q75: float | None) -> str | None:
    """Position of ``value`` in the quartiles; q25 and q75 belong to the inner intervals."""
    if q25 is None or q50 is None or q75 is None:
        return None
    if value < q25:
        return BELOW_Q1
    if value < q50:
        return Q1_TO_MEDIAN
    if value == q50:
        return AT_MEDIAN
    if value <= q75:
        return MEDIAN_TO_Q3
    return ABOVE_Q3


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value)


def compare(output: Any, balance_sheet: dict[str, Any], blocked: Inputs | None = None) -> list[ComparisonLine]:
    """Lines of the comparable indicators of a successful sector reading, in a fixed order.

    No line for an indicator whose sector median is missing or whose company value the code
    cannot compute; the delays are never compared, whatever the reading holds.
    """
    if not isinstance(output, dict) or output.get("disponible") is not True:
        return []
    indicators, year = output.get("indicateurs"), output.get("data_year")
    if not isinstance(indicators, dict) or not isinstance(year, str):
        return []
    lines = []
    for name, indicator_id in COMPARABLE.items():
        quantiles = indicators.get(name)
        if not isinstance(quantiles, dict):
            continue
        q25, q50, q75 = (_number(quantiles.get(q)) for q in ("q25", "q50", "q75"))
        if q50 is None:
            continue
        result = checked_compute(indicator_id, balance_sheet, "n", blocked)
        if result.status != COMPUTED:
            continue
        company = float(result.value["number"])
        gap = float((Decimal(str(company)) - Decimal(str(q50))).quantize(_CENT, rounding=ROUND_HALF_UP))
        lines.append(ComparisonLine(name, indicator_id, company, q50, q25, q75, gap,
                                    position(company, q25, q50, q75), year, RESERVES[name]))
    return lines


def _french(number: float) -> str:
    return f"{number:,.2f}".replace(",", " ").replace(".", ",")


def comparison_chiffre(line: ComparisonLine) -> str:
    """« 27,13 % contre une médiane de 25,00 % (exercice 2021), écart +2,13 points, … »."""
    sign = "+" if line.gap > 0 else ""
    text = (f"{_french(line.company)} % contre une médiane de {_french(line.median)} % "
            f"(exercice {line.data_year}), écart {sign}{_french(line.gap)} points")
    return f"{text}, {line.position}" if line.position else text


def sector_side(line: ComparisonLine) -> str:
    """« mauvais » under the median of the sector, « bon » from the median up (INT-01)."""
    return "mauvais" if line.company < line.median else "bon"


def comparisons_for_model(lines: list[ComparisonLine]) -> list[dict[str, str]]:
    """The lines as the tool result and the task show them to the model."""
    return [{SECTOR_FIELD: line.indicator, "ligne": comparison_chiffre(line)} for line in lines]


def any_margin_computable(balance_sheet: dict[str, Any], blocked: Inputs | None = None) -> bool:
    return any(checked_compute(indicator_id, balance_sheet, "n", blocked).status == COMPUTED
               for indicator_id in COMPARABLE.values())


# --- findings of the Benchmark -------------------------------------------------------------------


def unusual_year(output: dict[str, Any] | None, indicator: str) -> str:
    """What the reserve of ``indicator`` says when the median of the year is unusual (BEN-07), else an empty text."""
    found = (output or {}).get(EARLIER_MEDIANS_KEY, {}).get(indicator)
    if found is None:
        return ""
    low, high = (_french(found[end]["indicateurs"][indicator]["q50"]) for end in ("basse", "haute"))
    return UNUSUAL_YEAR.format(year=output["data_year"], first=found["de"], last=found["a"],
                               was=f"de {low}" if low == high else f"entre {low} et {high}")


def with_reserve(texte: str, indicator: str, year: str = "") -> str:
    """``texte`` ended by the reserve of ``indicator``, exactly once, with ``year`` (see ``unusual_year``) in the first place."""
    usual = RESERVES[indicator]
    reserve = usual.replace("Réserve : ", f"Réserve : {year} ; ", 1) if year else usual
    base = texte.replace(reserve, "").replace(usual, "").rstrip()
    return f"{base} {reserve}" if base else reserve


# From the label to the words that end every reserve, whatever the code writes between them
_ANY_RESERVE = re.compile(rf"Réserve : (?:(?!Réserve : ).)*?{re.escape(_DEDUCTION)}\.", re.DOTALL)


def without_reserve(texte: str) -> str:
    """``texte`` as the other agents read it: the reserve is for the reader. The Synthèse had made an action of it (UX-13)."""
    return _ANY_RESERVE.sub("", texte).rstrip()


def _sector_property() -> dict:
    return {"type": "string", "enum": list(COMPARABLE)}


def _v1_schema() -> dict:
    schema = copy.deepcopy(FINDINGS_SCHEMA)
    schema["properties"]["constats"]["items"]["properties"][SECTOR_FIELD] = _sector_property()
    return schema


SECTOR_FINDINGS_SCHEMA: dict = _v1_schema()
SECTOR_V2_FINDINGS_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "constats": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "type": {"type": "string", "enum": list(FINDING_TYPES)},
                    "texte": {"type": "string"},
                    SECTOR_FIELD: _sector_property(),
                },
                "required": ["type", "texte"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["constats"],
    "additionalProperties": False,
}


def _indicator_of(item: dict[str, Any]) -> str | None:
    """The sector indicator of a finding; refuses a missing one (not an action) or a delay."""
    indicator = item.get(SECTOR_FIELD)
    if indicator is None:
        if item.get("type") != ACTION:
            raise ValueError(MISSING_SECTOR_INDICATOR)
        return None
    if indicator not in COMPARABLE:
        raise ValueError(NOT_COMPARED_REFUSAL.format(indicator=indicator))
    return indicator


def sector_findings_builder(outputs: dict[str, dict]) -> Callable[[list, str], list[Finding]]:
    """v1 (no normalized balance sheet): the model's finding, its reserve appended by the code. ``outputs``: as below. A margin that the
    tool did not give is left out, and refused when nothing else is left (BEN-07)."""
    def build(constats: list, agent: str) -> list[Finding]:
        output, found, left_out = outputs.get(agent), [], None
        for item in constats:
            indicator = _indicator_of(item)
            if indicator is not None and output is not None and indicator not in output["indicateurs"]:
                left_out = indicator
                continue
            fields = {name: value for name, value in item.items() if name != SECTOR_FIELD}
            finding = Finding(**fields, agent=agent)
            if indicator is not None:
                finding.texte = with_reserve(finding.texte, indicator, unusual_year(output, indicator))
            found.append(finding)
        if left_out is not None and not found:
            raise ValueError(NOT_COMPARED_REFUSAL.format(indicator=left_out))
        return found

    return build


def _median_source(output: dict[str, Any], indicator: str) -> list[dict[str, Any]]:
    field_name = f"champ {INDICATORS[indicator]}_q50"
    return [source for evidence in sector_evidence(output) for source in evidence.sources
            if source["locator"].endswith(field_name)]


def comparison_evidence(output: dict[str, Any], balance_sheet: dict[str, Any],
                        blocked: Inputs | None = None) -> list[Evidence]:
    """The numbers of the comparison lines the sector reading does not hold (INT-01): the company value
    (its balance sheet lines) and the gap (the median and those lines)."""
    found = []
    for line in compare(output, balance_sheet, blocked):
        company = indicator_sources(line.indicator_id, balance_sheet)
        found += [Evidence(line.company, PERCENT, tuple(company), line.indicator_id),
                  Evidence(line.gap, POINTS, tuple(unique([*_median_source(output, line.indicator), *company])),
                           line.indicator_id)]
    return found


def sector_v2_findings_builder(outputs: dict[str, dict], balance_sheet: dict[str, Any], blocked: Inputs | None,
                               by_median: bool = False) -> Callable[[list, str], list[Finding]]:
    """v2: the model sends type, texte and indicateur_secteur; the code fills chiffre, source, sources.

    ``outputs``: agent name -> its last successful sector reading (``RunState.sector_outputs``).
    ``by_median`` (INT-01): refuse a type that contradicts ``sector_side``.
    """
    def build(constats: list, agent: str) -> list[Finding]:
        output = outputs.get(agent)
        lines = {line.indicator: line for line in compare(output, balance_sheet, blocked)}
        source = f"{output['source']} ; {output['mention_code']}" if output else SOURCE_NAME
        found = []
        for item in constats:
            indicator = _indicator_of(item)
            texte = item["texte"]
            if indicator is None:
                found.append(Finding(item["type"], texte, source, agent=agent))
                continue
            if indicator not in lines:
                raise ValueError(NO_LINE_REFUSAL.format(indicator=indicator))
            line = lines[indicator]
            if by_median and item["type"] not in (ACTION, sector_side(line)):
                raise ValueError(WRONG_SIDE_REFUSAL.format(indicator=indicator, line=comparison_chiffre(line),
                                                           side=sector_side(line)))
            sources = unique([*_median_source(output, indicator),
                              *indicator_sources(line.indicator_id, balance_sheet)])
            found.append(Finding(item["type"], with_reserve(texte, indicator, unusual_year(output, indicator)), source,
                                 chiffre=comparison_chiffre(line), agent=agent, sources=sources))
        return found

    return build


__all__ = [
    "ABOVE_Q3",
    "AT_MEDIAN",
    "BELOW_Q1",
    "COMPARABLE",
    "MEDIAN_TO_Q3",
    "NOT_COMPARED",
    "Q1_TO_MEDIAN",
    "RESERVES",
    "SECTOR_FIELD",
    "SECTOR_FINDINGS_SCHEMA",
    "SECTOR_V2_FINDINGS_SCHEMA",
    "ComparisonLine",
    "any_margin_computable",
    "compare",
    "comparison_chiffre",
    "comparison_evidence",
    "comparisons_for_model",
    "position",
    "sector_findings_builder",
    "sector_side",
    "sector_v2_findings_builder",
    "with_reserve",
    "without_reserve",
]
