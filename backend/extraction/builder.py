"""Build the CTR-01 document from the rows read by the code and the model's line references.

A reference is used only if it names an existing row (``L``) for a line item, or an existing
text line (``T``) for the company name. Anything else gives ``missing``, never a value:
unknown id, number, free text, a list with one invalid id, the same row given to two fields.
Several valid rows give ``ambiguous`` with the amounts read by the code as candidates. So do the
purchases and the staff costs that the document prints on several lines (``split_amounts``).
All reasons are written here, never copied from the model.
"""

from __future__ import annotations

import re
from typing import Any

from indicators.balance_sheet import LINE_ITEMS

from .amounts import DASH, EMPTY, is_number
from .llm_mapping import Mapping
from .metadata import Metadata, in_the_unit_of_the_document
from .split_amounts import PURCHASES, STAFF_COSTS, without_a_part
from .tables import PERIODS, Layout, TableRow
from .values import ambiguous, candidate, missing, reported

SCHEMA_VERSION = "1.0.0"
MAX_COMPANY_CHARS = 150
_ROW_ID = re.compile(r"^L\d+$")
_TEXT_ID = re.compile(r"^T\d+$")
PERIOD_NAMES = {"n": "N", "n_minus_1": "N-1"}


def _shown(raw: Any) -> str:
    """Model text quoted in a note: short, one line."""
    return " ".join(repr(raw).split())[:60]


def _refs(raw: Any, layout: Layout) -> list[str] | None:
    """The valid row ids of one answer value; [] for null; None if anything is invalid."""
    if raw is None:
        return []
    items = raw if isinstance(raw, list) else [raw]
    refs = [item.strip() for item in items if isinstance(item, str)]
    if not items or len(refs) != len(items) or not all(_ROW_ID.match(r) and r in layout.rows for r in refs):
        return None
    return list(dict.fromkeys(refs))


def _period_value(row: TableRow, period: str) -> dict[str, Any]:
    name = PERIOD_NAMES[period]
    if row.problem:
        candidates = [candidate(number, row.page, row.label) for number in row.numbers]
        reason = f"Ligne « {row.label} » : {row.problem}."
        return ambiguous(reason, candidates) if len(candidates) >= 2 else missing(reason)
    slot = row.slots[period]
    if is_number(slot):
        return reported(slot, row.page, row.label)
    if slot is DASH:
        return missing(f"La case {name} de la ligne « {row.label} » contient un tiret : "
                       "zéro ou absence, le document ne le précise pas.")
    if slot is EMPTY:
        return missing(f"La case {name} de la ligne « {row.label} » est vide.")
    return missing(f"La case {name} de la ligne « {row.label} » n'est pas un montant lisible.")


def _several_rows(rows: list[TableRow], period: str) -> dict[str, Any]:
    candidates = [candidate(row.slots[period], row.page, row.label)
                  for row in rows if not row.problem and is_number(row.slots[period])]
    reason = "Plusieurs lignes du document peuvent correspondre à ce champ."
    return ambiguous(reason, candidates) if len(candidates) >= 2 else missing(reason)


def line_items(layout: Layout, mapping: Mapping) -> tuple[dict[str, dict], list[str]]:
    """CTR-01 path -> {n, n_minus_1}, and the notes about rejected references."""
    notes: list[str] = []
    for key in mapping.lines:
        if key not in LINE_ITEMS:
            notes.append(f"Champ inconnu dans la réponse du modèle, ignoré : {_shown(key)}.")
    for key in mapping.extra_keys:
        notes.append(f"Clé inattendue dans la réponse du modèle, ignorée : {_shown(key)}.")
    refs: dict[str, list[str] | None] = {path: _refs(mapping.lines.get(path), layout) for path in LINE_ITEMS}
    uses: dict[str, int] = {}
    for found in refs.values():
        for ref in found or []:
            uses[ref] = uses.get(ref, 0) + 1
    items: dict[str, dict] = {}
    for path, found in refs.items():
        if found is None:
            notes.append(f"Référence invalide pour {path} : {_shown(mapping.lines.get(path))}.")
            reason = "La réponse du modèle ne désigne pas une ligne de montants du document."
            items[path] = {p: missing(reason) for p in PERIODS}
        elif not found:
            items[path] = {p: missing("Aucune ligne correspondante dans le document.") for p in PERIODS}
        elif any(uses[ref] > 1 for ref in found):
            reason = "La même ligne du document a été associée à plusieurs champs."
            items[path] = {p: missing(reason) for p in PERIODS}
        elif len(found) == 1:
            items[path] = {p: _period_value(layout.rows[found[0]], p) for p in PERIODS}
        else:
            rows = [layout.rows[ref] for ref in found]
            items[path] = {p: _several_rows(rows, p) for p in PERIODS}
    for path in (PURCHASES, STAFF_COSTS):
        items[path] = without_a_part(layout, path, refs[path] or [], items[path])
    return items, notes


def company_name(layout: Layout, mapping: Mapping) -> dict[str, Any]:
    raw = mapping.company
    ref = raw.strip() if isinstance(raw, str) else None
    if ref is None or not _TEXT_ID.match(ref) or ref not in layout.texts:
        return missing("Aucune ligne de texte désignée comme nom de la société.")
    line = layout.texts[ref]
    if len(line.text) > MAX_COMPANY_CHARS:
        return missing("La ligne désignée comme nom de la société est trop longue pour en être un.")
    return reported(line.text, line.page, line.text)


def build_document(layout: Layout, metadata: Metadata, mapping: Mapping,
                   source_file: str) -> tuple[dict[str, Any], list[str]]:
    items, notes = line_items(in_the_unit_of_the_document(layout, metadata), mapping)
    sheet: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "document": {
            "source_file": source_file,
            "company_name": company_name(layout, mapping),
            "siren": metadata.siren,
            "currency": metadata.currency,
            "unit_multiplier": metadata.unit_multiplier,
            "fiscal_years": {"n": metadata.fiscal_n, "n_minus_1": metadata.fiscal_n_minus_1},
        },
        "balance_sheet": {"assets": {}, "equity": {}, "liabilities": {}},
        "income_statement": {},
    }
    for path, item in items.items():
        *parents, last = path.split(".")
        node = sheet
        for key in parents:
            node = node[key]
        node[last] = item
    return sheet, notes


def problems(sheet: dict[str, Any]) -> list[dict[str, Any]]:
    """One entry per missing or ambiguous value: {field, period, status, reason}."""
    found: list[dict[str, Any]] = []

    def add(field: str, period: str | None, value: dict[str, Any]) -> None:
        if value["status"] != "reported":
            found.append({"field": field, "period": period, "status": value["status"], "reason": value["reason"]})

    document = sheet["document"]
    for key in ("company_name", "siren", "currency", "unit_multiplier"):
        add(f"document.{key}", None, document[key])
    for period in PERIODS:
        add(f"document.fiscal_years.{period}", None, document["fiscal_years"][period])
    for path in LINE_ITEMS:
        node = sheet
        for key in path.split("."):
            node = node[key]
        for period in PERIODS:
            add(path, period, node[period])
    return found
