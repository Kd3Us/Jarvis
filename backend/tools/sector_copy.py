"""Local copy of the INPI-BCE sector ratios (BEN-03, D32): real rows of the source, dated.

Written only by ``backend/refresh_sector_ratios.py`` from the source (``refresh_copy``), never by hand.
Read by the Benchmark agent only when the source fails (``load_copy_rows``, wired in
``agents/specialists/benchmark.py``). D17 still holds: no fictitious row, the copy holds what the
source sent for ``COPY_CLASSES``, with three added fields per row: ``classe_naf``, ``data_year``
(= ``exercice``) and ``retrieved_at`` (day of the refresh).

The header cites the source as the Licence Ouverte asks: dataset, provider, licence, its address and
both dates of the dataset (``dataset_modified`` declared by the producer, ``data_processed`` by the
portal). A copy that is not exactly in this format is refused as a whole (``ExternalApiError``
``copy_unreadable``): the tool then keeps the failure of the source.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

from externals_api.base_api import ExternalApiError
from externals_api.data_economie import (
    QUANTILES,
    SECTOR_RATIO_FIELDS,
    SECTOR_RATIOS_DATASET,
)

COPY_PATH = Path(__file__).resolve().parents[2] / "data" / "sector" / "ratios_inpi_bce_sectors.json"
COPY_CLASSES: tuple[str, ...] = ("4669", "4639")   # former demo class (MVP-21), then the demo class (DAT-11)
COPY_ERROR_CODE = "copy_unreadable"
COPY_ERROR_REASON = "copie locale illisible"
PROVIDER = "data.economie.gouv.fr"
HEADER_FIELDS: tuple[str, ...] = ("dataset", "provider", "license", "license_url", "dataset_modified",
                                  "data_processed", "retrieved_at")
INFO_FIELDS: tuple[str, ...] = ("license", "license_url", "dataset_modified", "data_processed")
SOURCE_ROW_FIELDS: tuple[str, ...] = (
    "exercice", "classe_ca", "cohorte",
    *(f"{field}_{quantile}" for field in SECTOR_RATIO_FIELDS for quantile in QUANTILES),
)
ROW_FIELDS = frozenset({*SOURCE_ROW_FIELDS, "classe_naf", "data_year", "retrieved_at"})
_DATE_FIELDS = ("dataset_modified", "data_processed", "retrieved_at")

_NAF_CLASS = re.compile(r"[0-9]{4}")
_YEAR = re.compile(r"[0-9]{4}")
_ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


# --- checks -------------------------------------------------------------------------------------


def _is_iso_date(value: Any) -> bool:
    if not isinstance(value, str) or not _ISO_DATE.fullmatch(value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _check_row(row: Any, classes: list[str]) -> None:
    if not isinstance(row, dict) or set(row) != ROW_FIELDS:
        raise ValueError("ligne de la copie : champs inattendus")
    if row["classe_naf"] not in classes:
        raise ValueError("ligne de la copie : classe NAF hors de la copie")
    exercice = row["exercice"]
    if not isinstance(exercice, str) or not _YEAR.fullmatch(exercice) or row["data_year"] != exercice:
        raise ValueError("ligne de la copie : data_year différent de l'exercice")
    if not _is_iso_date(row["retrieved_at"]):
        raise ValueError("ligne de la copie : retrieved_at mal formé")


def check_copy(copy: Any) -> None:
    """Raise ValueError unless ``copy`` is exactly a copy written by ``build_copy``.

    Contract: any defect of the copy, a wrong type included, is a ValueError, turned into
    ``copy_unreadable`` by ``load_copy_rows``.
    """
    if not isinstance(copy, dict):
        raise ValueError("copie : objet attendu")  # noqa: TRY004 - contract above
    for name in HEADER_FIELDS:
        if not isinstance(copy.get(name), str) or not copy[name].strip():
            raise ValueError(f"copie : {name} manquant")
    if (copy["dataset"], copy["provider"]) != (SECTOR_RATIOS_DATASET, PROVIDER):
        raise ValueError("copie : jeu de données inattendu")
    if not all(_is_iso_date(copy[name]) for name in _DATE_FIELDS):
        raise ValueError("copie : date mal formée")
    classes = copy.get("classes")
    if not isinstance(classes, list) or not classes or not all(
            isinstance(naf, str) and _NAF_CLASS.fullmatch(naf) for naf in classes):
        raise ValueError("copie : classes NAF mal formées")
    rows = copy.get("rows")
    if not isinstance(rows, list):
        raise ValueError("copie : lignes manquantes")  # noqa: TRY004 - contract above
    for row in rows:
        _check_row(row, classes)


# --- build, write, refresh (the refresh script only) ----------------------------------------------


def build_copy(classes: tuple[str, ...] | list[str], fetch: Callable[[str], list[dict]], info: dict[str, str],
               retrieved_at: date) -> dict[str, Any]:
    """The copy of ``classes``, from ``fetch`` (rows of the source) and ``info`` (``fetch_dataset_info``).

    Raises ValueError when a class comes back empty: an incomplete copy is never written.
    """
    day = retrieved_at.isoformat()
    rows: list[dict[str, Any]] = []
    for naf in classes:
        fetched = fetch(naf)
        if not fetched:
            raise ValueError(f"classe NAF {naf} : aucune ligne reçue de la source, copie non écrite")
        for source_row in fetched:
            row = {name: source_row.get(name) for name in SOURCE_ROW_FIELDS}
            rows.append({**row, "classe_naf": naf, "data_year": row["exercice"], "retrieved_at": day})
    copy = {"dataset": SECTOR_RATIOS_DATASET, "provider": PROVIDER,
            **{name: info.get(name) for name in INFO_FIELDS},
            "retrieved_at": day, "classes": list(classes), "rows": rows}
    check_copy(copy)
    return copy


def write_copy(copy: dict[str, Any], path: Path) -> None:
    """Write ``copy`` atomically (temporary file, then replace): a failure leaves the old file intact."""
    check_copy(copy)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.tmp")
    try:
        temporary.write_text(json.dumps(copy, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def refresh_copy(path: Path, fetch: Callable[[str], list[dict]], info: Callable[[], dict[str, str]],
                 today: date, classes: tuple[str, ...] = COPY_CLASSES) -> dict[str, Any]:
    """Build the copy from the source, then write it. Any failure (``ExternalApiError``, ValueError)
    is raised before anything is written."""
    copy = build_copy(classes, fetch, info(), today)
    write_copy(copy, path)
    return copy


# --- read (the Benchmark tool, when the source fails) -----------------------------------------------


def load_copy_rows(naf_class: str, path: Path = COPY_PATH) -> list[dict]:
    """Rows of ``naf_class`` in the copy ([] when the class is not in it). Raises ``ExternalApiError``
    ``copy_unreadable`` when the file is missing, unreadable or not exactly in the expected format."""
    try:
        copy = json.loads(path.read_text(encoding="utf-8"))
        check_copy(copy)
    except (OSError, ValueError) as exc:     # JSONDecodeError is a ValueError
        raise ExternalApiError(COPY_ERROR_CODE, COPY_ERROR_REASON) from exc
    return [dict(row) for row in copy["rows"] if row["classe_naf"] == naf_class]


__all__ = [
    "COPY_CLASSES",
    "COPY_ERROR_CODE",
    "COPY_PATH",
    "HEADER_FIELDS",
    "build_copy",
    "check_copy",
    "load_copy_rows",
    "refresh_copy",
    "write_copy",
]
