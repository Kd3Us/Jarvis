"""BEN-01 test helpers: recorded answers of the API Recherche d'entreprises, fake transports.

The recorded answers are real (fixtures/recherche_entreprises, see its README), without names
nor addresses. Nothing here reaches the network.
"""

from __future__ import annotations

import copy
import json
from datetime import date
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "recherche_entreprises"

LA_POSTE_SIREN = "356000000"
LA_POSTE_SIRET = "35600000000048"
UNASSIGNED_SIREN = "123456782"     # passes the Luhn key, no company behind it
BAD_KEY_SIREN = "999999999"        # fails the Luhn key (fictitious number of the extraction tests)

BEFORE_NAF_2025 = date(2026, 12, 27)
LAST_REV2_DAY = date(2026, 12, 31)
FIRST_UNGUARANTEED_DAY = date(2027, 1, 1)


def recorded(name: str) -> dict:
    """A fresh copy of one recorded answer (``la_poste_siren``, ``la_poste_siret``, ``siren_non_attribue``)."""
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def empty_answer() -> dict:
    return {"results": [], "total_results": 0, "page": 1, "per_page": 1, "total_pages": 0}


class FakeGet:
    """Stands for ``externals_api.base_api.get_json``: returns ``answer`` or raises ``error``."""

    def __init__(self, answer: dict | None = None, error: Exception | None = None):
        self.answer, self.error, self.calls = answer, error, []

    def __call__(self, base_url, path, params, timeout=None):
        self.calls.append((base_url, path, dict(params)))
        if self.error is not None:
            raise self.error
        return copy.deepcopy(self.answer)


class FakeFetch:
    """Stands for ``externals_api.recherche_entreprises.fetch_company``: identifier -> dict | None."""

    def __init__(self, answers: dict | None = None, error: Exception | None = None):
        self.answers, self.error, self.calls = dict(answers or {}), error, []

    def __call__(self, identifier):
        self.calls.append(identifier)
        if self.error is not None:
            raise self.error
        answer = self.answers.get(identifier)
        return dict(answer) if answer is not None else None


def la_poste_fields(**changes) -> dict:
    """The kept fields of the recorded La Poste answer, as ``fetch_company`` returns them."""
    fields = {
        "siren": LA_POSTE_SIREN,
        "activite_principale": "53.10Z",
        "nature_juridique": "5510",
        "tranche_effectif_salarie": "53",
        "annee_tranche_effectif_salarie": "2024",
        "etat_administratif": "A",
        "region": "11",
    }
    fields.update(changes)
    return fields


class Clock:
    """Monotonic clock of the cache, moved by hand."""

    def __init__(self, now: float = 1000.0):
        self.now = now

    def __call__(self) -> float:
        return self.now


class Today:
    """Date of the consultation, moved by hand (nomenclature of the NAF code)."""

    def __init__(self, day: date = BEFORE_NAF_2025):
        self.day = day

    def __call__(self) -> date:
        return self.day
