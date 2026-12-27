"""API Recherche d'entreprises (recherche-entreprises.api.gouv.fr): a company by SIREN or SIRET (BEN-01).

Public address, no key: a constant of the code. Facts of the official documentation
(openapi.json, read on 2026-12-27):
- ``q`` of exactly 9 digits (SIREN) or 14 digits (SIRET) is a direct search;
- ``minimal=true`` leaves out the secondary fields; ``include`` asks for some of them back.
  ``dirigeants`` is never asked for: the managers never reach this process;
- 7 requests per second per IP at most, HTTP 429 above.

Only ``KEPT_FIELDS`` leave this module: never a name (for an individual entrepreneur the
name of the company is a person's name), an address or the NAF 2025 field.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from externals_api.base_api import ExternalApiError, get_json

RECHERCHE_ENTREPRISES_BASE_URL = "https://recherche-entreprises.api.gouv.fr"
SEARCH_PATH = "/search"
KEPT_FIELDS: tuple[str, ...] = (
    "siren",
    "activite_principale",
    "nature_juridique",
    "tranche_effectif_salarie",
    "annee_tranche_effectif_salarie",
    "etat_administratif",
    "region",
)
_UNIT_FIELDS = KEPT_FIELDS[:-1]          # read on the legal unit; the region on an establishment
_IDENTIFIER = re.compile(r"[0-9]{9}|[0-9]{14}")
SIREN_LENGTH = 9


def _check(identifier: Any) -> str:
    if not isinstance(identifier, str) or not _IDENTIFIER.fullmatch(identifier):
        raise ValueError("identifiant invalide : SIREN (9 chiffres) ou SIRET (14 chiffres) attendu")
    return identifier


def search_params(identifier: str) -> dict[str, Any]:
    """Query of a direct search: minimal answer, head office, and the matching establishment of a SIRET."""
    _check(identifier)
    if len(identifier) == SIREN_LENGTH:
        return {"q": identifier, "minimal": "true", "include": "siege", "per_page": 1}
    return {"q": identifier, "minimal": "true", "include": "siege,matching_etablissements",
            "per_page": 1, "limite_matching_etablissements": 1}


def _text(value: Any) -> str | None:
    return value if isinstance(value, str) else None


def _establishment(result: dict, siret: str) -> dict | None:
    """The establishment of ``siret`` in the answer: a matching one, else the head office."""
    candidates = result.get("matching_etablissements")
    for item in candidates if isinstance(candidates, list) else []:
        if isinstance(item, dict) and item.get("siret") == siret:
            return item
    siege = result.get("siege")
    if isinstance(siege, dict) and siege.get("siret") == siret:
        return siege
    return None


def _region(result: dict, identifier: str) -> str | None:
    if len(identifier) == SIREN_LENGTH:
        place = result.get("siege")
    else:
        place = _establishment(result, identifier)
    return _text(place.get("region")) if isinstance(place, dict) else None


def fetch_company(identifier: str, get: Callable[..., dict[str, Any]] = get_json) -> dict[str, str | None] | None:
    """Kept fields of the company of ``identifier`` (9 or 14 digits), or None when it is not found.

    Not found: no result, a result about another SIREN, or a result without activity code (the
    API answers an empty shell for some numbers). Raises ``ExternalApiError`` (transport, or an
    answer of an unexpected structure) and ValueError (identifier of another format, no request).
    """
    params = search_params(identifier)
    data = get(RECHERCHE_ENTREPRISES_BASE_URL, SEARCH_PATH, params)
    results = data.get("results")
    if not isinstance(results, list) or any(not isinstance(item, dict) for item in results):
        raise ExternalApiError("invalid", "réponse illisible")
    if not results:
        return None
    result = results[0]
    if result.get("siren") != identifier[:SIREN_LENGTH] or _text(result.get("activite_principale")) is None:
        return None
    company: dict[str, str | None] = {field: _text(result.get(field)) for field in _UNIT_FIELDS}
    company["region"] = _region(result, identifier)
    return company


__all__ = ["KEPT_FIELDS", "RECHERCHE_ENTREPRISES_BASE_URL", "SEARCH_PATH", "fetch_company", "search_params"]
