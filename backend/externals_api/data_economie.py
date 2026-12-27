"""data.economie.gouv.fr (Opendatasoft API v2.1): sector ratios INPI-BCE (MVP-14).

Public addresses, no key: constants of the code, no environment variable.
Only a validated four-digit NAF class is ever inserted in the ``where`` clause.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import date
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
_ISO_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(?:$|T)")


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


def _iso_day(value: object) -> str | None:
    """``"2023-02-27T14:54:50+00:00"`` -> ``"2023-02-27"``; None for anything else."""
    if not isinstance(value, str) or not _ISO_DAY.match(value):
        return None
    try:
        return date.fromisoformat(value[:10]).isoformat()
    except ValueError:
        return None


def fetch_dataset_info(get: Callable[..., dict[str, Any]] = get_json) -> dict[str, str]:
    """BEN-03: licence and both dates of the dataset (cited with the local copy, Licence Ouverte).

    ``dataset_modified`` is the date declared by the producer, ``data_processed`` the last processing
    of the data by the portal: both are kept, neither is chosen over the other. Raises ``ExternalApiError``.
    """
    data = get(DATA_ECONOMIE_BASE_URL, f"/catalog/datasets/{SECTOR_RATIOS_DATASET}", {})
    metas = data.get("metas") if isinstance(data, dict) else None
    default = metas.get("default") if isinstance(metas, dict) else None
    if not isinstance(default, dict):
        raise ExternalApiError("invalid", "réponse illisible")
    info = {
        "license": default.get("license"),
        "license_url": default.get("license_url"),
        "dataset_modified": _iso_day(default.get("modified")),
        "data_processed": _iso_day(default.get("data_processed")),
    }
    if not all(isinstance(value, str) and value.strip() for value in info.values()):
        raise ExternalApiError("invalid", "réponse illisible")
    return info
