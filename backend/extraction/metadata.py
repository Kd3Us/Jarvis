"""Document fields read by the code alone: unit multiplier, currency, fiscal years, SIREN.

Only text lines and column headers are read, never the rows of amounts. Nothing is assumed:
- unit and currency come from an explicit statement (« Montants en euros », « (en milliers
  d'euros) », « k€ » in a header...). A « € » after an amount in a note is not a statement.
- fiscal years: « le JJ/MM/AAAA (N) » / « (N-1) » markers; without markers, dates of a line that
  says « clos », the most recent being N.
- SIREN: 9 digits right after the word SIREN.
"""

from __future__ import annotations

import datetime
import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from .tables import Layout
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


def fiscal_years(lines: list[tuple[int, str]]) -> tuple[dict[str, Any], dict[str, Any]]:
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

