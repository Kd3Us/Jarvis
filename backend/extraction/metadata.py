"""Document fields read by the code alone: unit multiplier, currency, fiscal years, SIREN.

Only text lines and column headers are read, never the rows of amounts (but for the currency that
may follow them). Nothing is assumed:
- unit and currency come from an explicit statement (« Montants en euros », « (en milliers
  d'euros) », « k€ » in a header...) or from the currency printed after **every** amount of the tables
  (« 12 000 € », DAT-03). On some of them only, it says nothing of the others; a line in another unit than
  the document is not read (``in_the_unit_of_the_document``).
- fiscal years: « le JJ/MM/AAAA (N) » / « (N-1) » markers; without markers, dates of a line that
  says « clos », the most recent being N. The date of the printing or of the approval is left out.
- SIREN: 9 digits right after the word SIREN.
"""

from __future__ import annotations

import datetime
import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Any

from .amounts import currency_of
from .tables import Layout, TableRow
from .values import ambiguous, candidate, from_candidates, missing

_UNIT = r"(milliers\s+d['’]euros|millions\s+d['’]euros|k€|m€|keur|meur|euros?|eur\b|€)"
_UNIT_PATTERNS = (  # most precise first: a later pattern never re-reads a matched span
    re.compile(r"\((?:montants\s+)?(?:en\s+)?" + _UNIT + r"\)", re.IGNORECASE),
    re.compile(r"(?:(?:montants|chiffres)\s+(?:exprimés\s+)?)?\ben\s+" + _UNIT, re.IGNORECASE),
    re.compile(r"(?<!\w)(k€|m€|keur|meur)(?!\w)", re.IGNORECASE),
)
_MARKED_DATE = re.compile(
    r"(?:exercices?\s+clos\s+)?\ble\s+(\d{2})/(\d{2})/(\d{4})\s*\((N(?:\s*-\s*1)?)\)", re.IGNORECASE
)
_CLOSING_DATE = re.compile(r"(?:exercices?\s+clos\s+)?\b(?:le|au)\s+(\d{2})/(\d{2})/(\d{4})", re.IGNORECASE)
# « Édité le 12/02/2026 », « Fait à Lyon, le... ». Not « arrêtés au » nor « établis au »: these are closing dates
_LATER_DATE = re.compile(r"\b(?:édité|imprimé|généré|signé|fait|tiré|approuvé|déposé)\w*\b(?:(?!clos)[^\d]){0,30}?\ble\s+\d{2}/\d{2}/\d{4}",
                            re.IGNORECASE)
_SIREN = re.compile(r"\bSIREN\b\s*:?\s*(\d{3} ?\d{3} ?\d{3})(?![ ]?\d)")


@dataclass(frozen=True)
class Metadata:
    currency: dict[str, Any]
    unit_multiplier: dict[str, Any]
    fiscal_n: dict[str, Any]
    fiscal_n_minus_1: dict[str, Any]
    siren: dict[str, Any]


def _multiplier(unit: str) -> int:
    unit = unit.lower()
    if unit.startswith(("milliers", "k")):
        return 1000
    if unit.startswith(("millions", "m")):
        return 1000000
    return 1


def unit_candidates(lines: Iterable[tuple[int, str]]) -> list[dict[str, Any]]:
    found = []
    for page, text in lines:
        taken: list[tuple[int, int]] = []
        matches = []
        for pattern in _UNIT_PATTERNS:
            for match in pattern.finditer(text):
                if any(match.start() < end and start < match.end() for start, end in taken):
                    continue
                taken.append(match.span())
                matches.append(match)
        for match in sorted(matches, key=lambda m: m.start()):
            found.append(candidate(_multiplier(match.group(1)), page, match.group(0).strip()))
    return found


def _iso(day: str, month: str, year: str) -> str | None:
    try:
        return datetime.date(int(year), int(month), int(day)).isoformat()
    except ValueError:
        return None


def in_the_unit_of_the_document(layout: Layout, metadata: Metadata) -> Layout:
    """The same layout, where a line that prints another unit (« 45 € » in k€) has no amount to give."""
    unit = metadata.unit_multiplier["value"]

    def checked(row: TableRow) -> TableRow:
        units = {_multiplier(currency) for text in row.printed if (currency := currency_of(text))}
        if unit is None or units <= {unit}:
            return row
        return replace(row, slots={}, problem="ses montants sont dans une autre unité que le reste du document", numbers=())

    return replace(layout, rows={row_id: checked(row) for row_id, row in layout.rows.items()})


def fiscal_years(lines: list[tuple[int, str]]) -> tuple[dict[str, Any], dict[str, Any]]:
    lines = [(page, _LATER_DATE.sub("", text)) for page, text in lines]
    marked: dict[str, list[dict[str, Any]]] = {"n": [], "n_minus_1": []}
    for page, text in lines:
        for match in _MARKED_DATE.finditer(text):
            iso = _iso(*match.group(1, 2, 3))
            if iso:
                period = "n_minus_1" if "1" in match.group(4) else "n"
                marked[period].append(candidate(iso, page, match.group(0)))
    if marked["n"] or marked["n_minus_1"]:
        return (from_candidates(marked["n"], "Date de clôture N"),
                from_candidates(marked["n_minus_1"], "Date de clôture N-1"))
    dated: list[dict[str, Any]] = []
    for page, text in lines:
        if "clos" not in text.lower():
            continue
        for match in _CLOSING_DATE.finditer(text):
            iso = _iso(*match.group(1, 2, 3))
            if iso and all(iso != item["value"] for item in dated):
                dated.append(candidate(iso, page, match.group(0)))
    dated.sort(key=lambda item: item["value"], reverse=True)
    if len(dated) > 2:
        reason = "Plus de deux dates de clôture dans le document : impossible de choisir."
        return ambiguous(reason, dated), ambiguous(reason, dated)
    n = from_candidates(dated[:1], "Date de clôture N")
    n1 = from_candidates(dated[1:2], "Date de clôture N-1")
    return n, n1


def read_metadata(layout: Layout) -> Metadata:
    lines = layout.metadata_lines
    units = unit_candidates(lines)
    printed = [(row.page, text) for row in layout.rows.values() for text in row.printed]
    if all(currency_of(text) for _page, text in printed):   # « 7 200 k€ » on one line says nothing of the others
        units += [candidate(_multiplier(currency_of(text)), page, text) for page, text in printed]
    currencies = [candidate("EUR", c["source"]["page"], c["source"]["label"]) for c in units]
    n, n1 = fiscal_years(lines)
    sirens = [candidate(m.group(1).replace(" ", ""), page, m.group(0))
              for page, text in lines for m in _SIREN.finditer(text)]
    siren = from_candidates(sirens, "SIREN") if sirens else missing("Aucun SIREN dans le document.")
    return Metadata(
        currency=from_candidates(currencies, "Devise"),
        unit_multiplier=from_candidates(units, "Unité des montants"),
        fiscal_n=n,
        fiscal_n_minus_1=n1,
        siren=siren,
    )

