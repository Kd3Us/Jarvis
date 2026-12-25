"""CTR-01 value objects: reported, missing, ambiguous (docs/schemas/balance_sheet.md)."""

from __future__ import annotations

from typing import Any


def source(page: int, label: str) -> dict[str, Any]:
    return {"page": page, "label": label}


def reported(value: Any, page: int, label: str) -> dict[str, Any]:
    return {"status": "reported", "value": value, "source": source(page, label)}


def missing(reason: str) -> dict[str, Any]:
    return {"status": "missing", "value": None, "source": None, "reason": reason}


def ambiguous(reason: str, candidates: list[dict[str, Any]]) -> dict[str, Any]:
    """``candidates``: ``[{value, source}]``, at least two (else the caller writes ``missing``)."""
    return {"status": "ambiguous", "value": None, "source": None, "reason": reason, "candidates": candidates}


def candidate(value: Any, page: int, label: str) -> dict[str, Any]:
    return {"value": value, "source": source(page, label)}


def from_candidates(candidates: list[dict[str, Any]], what: str) -> dict[str, Any]:
    """One distinct value: reported (first source). Several: ambiguous. None: missing."""
    distinct: list[dict[str, Any]] = []
    for item in candidates:
        if all(item["value"] != kept["value"] for kept in distinct):
            distinct.append(item)
    if not distinct:
        return missing(f"{what} : aucune mention explicite dans le document.")
    if len(distinct) == 1:
        first = distinct[0]
        return reported(first["value"], first["source"]["page"], first["source"]["label"])
    return ambiguous(f"{what} : le document donne plusieurs valeurs différentes.", distinct)
