"""data.economie.gouv.fr (Opendatasoft API v2.1): sector ratios INPI-BCE (MVP-14).

Public addresses, no key: constants of the code, no environment variable.
Only a validated four-digit NAF class is ever inserted in the ``where`` clause.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from externals_api.base_api import ExternalApiError, get_json

DATA_ECONOMIE_BASE_URL = "https://data.economie.gouv.fr/api/explore/v2.1"
SECTOR_RATIOS_DATASET = "ratios_inpi_bce_sectors"
SECTOR_RATIO_FIELDS: tuple[str, ...] = (
    "part_ca_marge_brute",
    "part_ca_resultat_net",
    "credit_clients_jours",
    "credit_fournisseurs_jours",
)
QUANTILES: tuple[str, ...] = ("q25", "q50", "q75")
MAX_RECORDS = 100  # one class has a few dozen rows (exercice x revenue band)

_NAF_CLASS = re.compile(r"[0-9]{4}")


def _selected_fields() -> str:
    ratios = [f"{field}_{quantile}" for field in SECTOR_RATIO_FIELDS for quantile in QUANTILES]
    return ",".join(["exercice", "classe_ca", "cohorte", *ratios])


def fetch_sector_ratios(naf_class: str, get: Callable[..., dict[str, Any]] = get_json) -> list[dict]:
    """Rows of one NAF class (``"4669"``), latest exercice first. Raises ``ExternalApiError``."""
    if not isinstance(naf_class, str) or not _NAF_CLASS.fullmatch(naf_class):
        raise ValueError("classe NAF invalide : 4 chiffres attendus")
    params = {
        "select": _selected_fields(),
        "where": f'classe_naf = "{naf_class}"',
        "order_by": "exercice desc",
        "limit": MAX_RECORDS,
    }
    data = get(DATA_ECONOMIE_BASE_URL, f"/catalog/datasets/{SECTOR_RATIOS_DATASET}/records", params)
    results = data.get("results")
    if not isinstance(results, list):
        raise ExternalApiError("invalid", "réponse illisible")
    return [row for row in results if isinstance(row, dict)]
