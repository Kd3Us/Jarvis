"""End of source added by the code to every Benchmark finding (BEN-03, D32).

``reading_from_result`` keeps, from a successful ``lire_reference_secteur`` result, the year of the
data, the day of reading, the origin (source or local copy) and whether the data are stale. The agent
keeps the last reading of each agent (``RunState.sector_readings``) and ``with_sector_date`` ends the
source of each of its findings with ``date_suffix``: added by the code, whatever the model copied.

Never doubled: an end of the same form already there (copied by the model, or added before) is
replaced. Never cut: ``shorten_source`` shortens the text of the model and keeps the end whole.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Any

from tools.sector_benchmark import GROSS_MARGIN, ORIGIN_LOCAL_COPY, ORIGIN_SOURCE

SECTOR_TOOL_NAME = "lire_reference_secteur"
SOURCE_SUFFIX = " — données de l'exercice {year}, lues sur data.economie.gouv.fr le {day}"
COPY_SUFFIX = " — données de l'exercice {year}, copie locale du {day} (source data.economie.gouv.fr indisponible)"
ELLIPSIS = "…"

_DAY = r"[0-9]{2}/[0-9]{2}/[0-9]{4}"
_SUFFIX = re.compile(
    r" — données de l'exercice [0-9]{4}, "
    rf"(?:lues sur data\.economie\.gouv\.fr le {_DAY}|copie locale du {_DAY} \(source data\.economie\.gouv\.fr indisponible\))"
    r"\Z"
)
_YEAR = re.compile(r"[0-9]{4}")


@dataclass(frozen=True)
class SectorReading:
    """What the code knows of a successful sector reading. ``retrieved_at``: ``YYYY-MM-DD``. ``gross_margin``: whether the
    reading gives the one of the sector (BEN-07: only for the companies that resell goods)."""

    data_year: str
    retrieved_at: str
    origin: str
    stale: bool
    gross_margin: bool = True


def french_day(iso_day: str) -> str:
    """``"2026-12-27"`` -> ``"27/12/2026"`` (as the other sentences of « Limites »)."""
    return date.fromisoformat(iso_day).strftime("%d/%m/%Y")


def reading_from_result(output: Any) -> SectorReading | None:
    """The reading of a ``lire_reference_secteur`` result; None for a failure or an unexpected result."""
    if not isinstance(output, dict) or output.get("disponible") is not True:
        return None
    year, day = output.get("data_year"), output.get("retrieved_at")
    origin, stale = output.get("origine"), output.get("donnees_anciennes")
    if not isinstance(year, str) or not _YEAR.fullmatch(year) or not isinstance(stale, bool):
        return None
    if origin not in (ORIGIN_SOURCE, ORIGIN_LOCAL_COPY) or not isinstance(day, str):
        return None
    try:
        french_day(day)
    except ValueError:
        return None
    return SectorReading(data_year=year, retrieved_at=day, origin=origin, stale=stale,
                         gross_margin=GROSS_MARGIN in output.get("indicateurs", (GROSS_MARGIN,)))


def date_suffix(reading: SectorReading) -> str:
    template = COPY_SUFFIX if reading.origin == ORIGIN_LOCAL_COPY else SOURCE_SUFFIX
    return template.format(year=reading.data_year, day=french_day(reading.retrieved_at))


def without_sector_date(source: str) -> str:
    """``source`` without its end of source, if it has one."""
    return _SUFFIX.sub("", source)


def with_sector_date(source: str, reading: SectorReading) -> str:
    """``source`` ended by the end of source of ``reading``, exactly once."""
    return without_sector_date(source) + date_suffix(reading)


def shorten_source(source: str, limit: int) -> str:
    """``source`` cut to ``limit`` characters with « … »; an end of source is kept whole."""
    if len(source) <= limit:
        return source
    match = _SUFFIX.search(source)
    room = limit - len(match.group(0)) - len(ELLIPSIS) if match is not None else -1
    if match is None or room < 0:
        return source[: max(limit - 1, 0)] + ELLIPSIS
    return source[: match.start()][:room] + ELLIPSIS + match.group(0)


__all__ = [
    "SECTOR_TOOL_NAME",
    "SectorReading",
    "date_suffix",
    "french_day",
    "reading_from_result",
    "shorten_source",
    "with_sector_date",
    "without_sector_date",
]
