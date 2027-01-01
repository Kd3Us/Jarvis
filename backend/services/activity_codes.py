"""The two versions of the NAF, and the official passage from the new one to the old one (BEN-06, D63).

From 5-6 January 2027 the directory of the companies gives the codes of the NAF 2025, while the sector ratios stay in NAF
rév. 2. The table of the Insee (data/sector/naf_2025_to_rev2.json, made by jarvis_tests/make_naf_2025.py) says which old
codes a new one corresponds to.

- **A code says by itself which version it comes from**: none belongs to both (checked by the tests). No date is needed.
- The sector ratios are those of a class (``46.39``). When all the old codes are in the same class, the comparison is the
  same whichever is right: there is nothing to choose. Otherwise nothing is chosen here: ``compared_class`` is None.

A table that cannot be read makes every version unknown: no official code is used, and the agent proposes one, as when the
directory does not answer.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

FILE = Path(__file__).resolve().parents[2] / "data" / "sector" / "naf_2025_to_rev2.json"
REV2, NAF_2025, UNKNOWN = "rév. 2", "2025", "inconnue"
LETTERS_OF_2025 = frozenset("GHJKLY")   # last character; the NAF rév. 2 has A to F, and Z
_CLASS = 5   # characters of « 46.39 »


@dataclass(frozen=True)
class Activity:
    code: str
    label: str

    def to_json(self) -> dict[str, str]:
        return {"code": self.code, "label": self.label}


@dataclass(frozen=True)
class Conversion:
    """A code of the NAF 2025 and what it corresponds to in the NAF rév. 2, in the order of the table."""

    code: str
    label: str
    equivalents: tuple[Activity, ...]

    @property
    def compared_class(self) -> str | None:
        """The class of the sector ratios (``46.39``) when there is only one; None: several, or no equivalent."""
        classes = {activity.code[:_CLASS] for activity in self.equivalents}
        return classes.pop() if len(classes) == 1 else None

    @property
    def rev2_code(self) -> str | None:
        """A code of ``compared_class``: the tool of the Benchmark takes a whole code and only uses its class."""
        return self.equivalents[0].code if self.compared_class else None

    def to_json(self) -> dict[str, Any]:
        return {"code": self.code, "label": self.label, "equivalents": [old.to_json() for old in self.equivalents],
                "compared_class": self.compared_class}


@cache
def read_table() -> dict[str, Any]:
    try:
        table = json.loads(FILE.read_text(encoding="utf-8"))
        return {name: table[name] for name in ("edition", "rev2", "naf_2025")}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        log.error("naf_table_unreadable error=%s", type(exc).__name__)
        return {"edition": "", "rev2": {}, "naf_2025": {}}


def edition() -> str:
    """As the Insee writes it: « octobre 2026 »."""
    return read_table()["edition"]


def version_of(code: str | None) -> str:
    table = read_table()
    if code in table["rev2"]:
        return REV2
    return NAF_2025 if code in table["naf_2025"] else UNKNOWN


def only_in_2025(code: str) -> bool:
    """Whether the NAF rév. 2 could not have this code: right or wrong, it was meant as one of the NAF 2025."""
    return code[-1:] in LETTERS_OF_2025


def convert(code: str | None) -> Conversion | None:
    """None when ``code`` is not one of the NAF 2025."""
    table = read_table()
    entry = table["naf_2025"].get(code)
    if entry is None:
        return None
    return Conversion(code, entry["label"], tuple(Activity(old, table["rev2"][old]) for old in entry["rev2"]))


__all__ = ["NAF_2025", "REV2", "UNKNOWN", "Activity", "Conversion", "convert", "edition", "only_in_2025", "version_of"]
