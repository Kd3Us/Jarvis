"""Company profile from a SIREN or a SIRET (BEN-01): NAF code, legal form, headcount, region.

- Identifier: spaces removed, 9 or 14 ASCII digits, Luhn key; refused before any call.
- Labels: INSEE tables copied as written (sources below); an unknown code keeps its code only.
- Version of the NAF code: the Sirene API gives the activity of active units in NAF 2025
  from 5-6 January 2027, with the same format (https://www.insee.fr/fr/information/9053325),
  while the sector ratios are in NAF rev. 2. The code itself says its version, and the table of the
  Insee converts it (``services.activity_codes``, BEN-06, D63): the Benchmark gets a code only when
  it leads to a single class.
- Cache in memory: 24 h, ``MAX_CACHE_ENTRIES`` at most. « Not found » is cached, a failure never.
  It holds ``CompanyProfile`` only: no name, no address.
- Logs: ``company_lookup ok=… reason=… cached=… duration_ms=…``, never the identifier.

INSEE sources (read on 2026-12-27):
- legal categories, level II: https://www.insee.fr/fr/statistiques/fichier/2028129/cj_septembre_2022.xls
  (update of 1 September 2022); 00 and 10 carry the label of their level I row;
- regions: https://www.insee.fr/fr/statistiques/fichier/8740222/v_region_2026.csv (COG 2026);
- headcount bands: https://www.insee.fr/fr/information/1896441, modalities of EFF_TR.
"""

from __future__ import annotations

import logging
import re
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from externals_api.base_api import ExternalApiError
from externals_api.recherche_entreprises import fetch_company

from services.retention import elapsed_seconds

log = logging.getLogger(__name__)

CACHE_SECONDS = 24 * 3600
MAX_CACHE_ENTRIES = 256
NOMENCLATURE_REV2 = "rév. 2"      # the words of services.activity_codes
NOMENCLATURE_2025 = "2025"
MANUAL_PATH = "Saisissez le code NAF à la main (format 00.00A)."
INVALID_IDENTIFIER_MESSAGE = ("Identifiant invalide : saisissez un SIREN (9 chiffres) ou un SIRET (14 chiffres) "
                              "dont la clé de contrôle est correcte.")

LEGAL_FORMS: dict[str, str] = {
    "00": "Organisme de placement collectif en valeurs mobilières sans personnalité morale",
    "10": "Entrepreneur individuel",
    "21": "Indivision",
    "22": "Société créée de fait",
    "23": "Société en participation",
    "24": "Fiducie",
    "27": "Paroisse hors zone concordataire",
    "28": "Assujetti unique à la TVA",
    "29": "Autre groupement de droit privé non doté de la personnalité morale",
    "31": "Personne morale de droit étranger, immatriculée au RCS (registre du commerce et des sociétés)",
    "32": "Personne morale de droit étranger, non immatriculée au RCS",
    "41": "Etablissement public ou régie à caractère industriel ou commercial",
    "51": "Société coopérative commerciale particulière",
    "52": "Société en nom collectif",
    "53": "Société en commandite",
    "54": "Société à responsabilité limitée (SARL)",
    "55": "Société anonyme à conseil d'administration",
    "56": "Société anonyme à directoire",
    "57": "Société par actions simplifiée",
    "58": "Société européenne",
    "61": "Caisse d'épargne et de prévoyance",
    "62": "Groupement d'intérêt économique",
    "63": "Société coopérative agricole",
    "64": "Société d'assurance mutuelle",
    "65": "Société civile",
    "69": "Autre personne morale de droit privé inscrite au registre du commerce et des sociétés",
    "71": "Administration de l'état",
    "72": "Collectivité territoriale",
    "73": "Etablissement public administratif",
    "74": "Autre personne morale de droit public administratif",
    "81": "Organisme gérant un régime de protection sociale à adhésion obligatoire",
    "82": "Organisme mutualiste",
    "83": "Comité d'entreprise",
    "84": "Organisme professionnel",
    "85": "Organisme de retraite à adhésion non obligatoire",
    "91": "Syndicat de propriétaires",
    "92": "Association loi 1901 ou assimilé",
    "93": "Fondation",
    "99": "Autre personne morale de droit privé",
}
REGIONS: dict[str, str] = {
    "01": "Guadeloupe", "02": "Martinique", "03": "Guyane", "04": "La Réunion", "06": "Mayotte",
    "11": "Île-de-France", "24": "Centre-Val de Loire", "27": "Bourgogne-Franche-Comté", "28": "Normandie",
    "32": "Hauts-de-France", "44": "Grand Est", "52": "Pays de la Loire", "53": "Bretagne",
    "75": "Nouvelle-Aquitaine", "76": "Occitanie", "84": "Auvergne-Rhône-Alpes",
    "93": "Provence-Alpes-Côte d'Azur", "94": "Corse",
}
HEADCOUNT_BANDS: dict[str, str] = {
    "NN": "Effectif inconnu", "00": "Effectif nul", "01": "1 à 2", "02": "3 à 5", "03": "6 à 9",
    "11": "10 à 19", "12": "20 à 49", "21": "50 à 99", "22": "100 à 199 salariés",
    "31": "200 à 249 salariés", "32": "250 à 499 salariés", "41": "500 à 999 salariés",
    "42": "1000 à 1999 salariés", "51": "2000 à 4999 salariés", "52": "5000 à 9999 salariés",
    "53": "10 000 salariés et plus",
}

_DIGITS = re.compile(r"[0-9]{9}|[0-9]{14}")
_SPACES = re.compile(r"[ \u00a0\u202f]")
_NAF_CODE = re.compile(r"[0-9]{2}\.[0-9]{2}[A-Z]")
_SHORT_CODE = re.compile(r"[0-9A-Z]{1,6}")
SIREN_LENGTH = 9

_MESSAGES = {
    "not_found": "Entreprise introuvable ou non diffusible dans le répertoire Sirene.",
    "unavailable": "Le service Recherche d'entreprises ne répond pas.",
    "rate_limit": "Trop de recherches en peu de temps : réessayez dans un moment.",
    "invalid": "Réponse illisible du service Recherche d'entreprises.",
}


class InvalidIdentifier(ValueError):
    """The typed or read identifier is not a valid SIREN / SIRET: no call is made."""

    def __init__(self) -> None:
        super().__init__(INVALID_IDENTIFIER_MESSAGE)


class CompanyLookupError(Exception):
    """The lookup gave no profile. ``code``: not_found, unavailable, rate_limit, invalid.
    ``message``: French, ends with the manual path, never contains the identifier."""

    def __init__(self, code: str) -> None:
        self.code = code
        self.message = f"{_MESSAGES[code]} {MANUAL_PATH}"
        super().__init__(self.message)


def luhn_valid(digits: str) -> bool:
    total = 0
    for index, char in enumerate(reversed(digits)):
        value = int(char) * (2 if index % 2 else 1)
        total += value - 9 if value > 9 else value
    return total % 10 == 0


def normalize_identifier(raw: Any) -> str:
    """``" 356 000 000 "`` -> ``"356000000"``. Raises InvalidIdentifier on anything else."""
    if not isinstance(raw, str):
        raise InvalidIdentifier
    digits = _SPACES.sub("", raw.strip())
    if not _DIGITS.fullmatch(digits) or not luhn_valid(digits):
        raise InvalidIdentifier
    return digits


def siren_of(identifier: str) -> str:
    return identifier[:SIREN_LENGTH]


@dataclass(frozen=True)
class CompanyProfile:
    """What the analysis and the screen may know about a company: codes and INSEE labels, no name."""

    siren: str
    code_naf: str | None
    nomenclature: str
    forme_juridique_code: str | None
    forme_juridique: str | None
    effectif_code: str | None
    effectif: str | None
    effectif_annee: str | None
    region_code: str | None
    region: str | None
    active: bool
    consulted_on: date

    @property
    def conversion(self) -> Any:
        """BEN-06: what a code of the NAF 2025 is in NAF rev. 2 (``activity_codes.Conversion``); None for any other code."""
        from services.activity_codes import convert

        return convert(self.code_naf)

    @property
    def naf_for_benchmark(self) -> str | None:
        """The code the Benchmark may use: a code of the NAF rev. 2, read or converted to a single class."""
        conversion = self.conversion
        if conversion is not None:
            return conversion.rev2_code
        return self.code_naf if self.nomenclature == NOMENCLATURE_REV2 else None

    def to_json(self) -> dict[str, Any]:
        conversion = self.conversion
        return {
            "siren": self.siren,
            "code_naf": self.code_naf,
            "nomenclature": self.nomenclature,
            "naf_transmis": self.naf_for_benchmark is not None,
            "conversion": conversion.to_json() if conversion is not None else None,
            "forme_juridique": {"code": self.forme_juridique_code, "libelle": self.forme_juridique},
            "effectif": {"code": self.effectif_code, "libelle": self.effectif, "annee": self.effectif_annee},
            "region": {"code": self.region_code, "libelle": self.region},
            "active": self.active,
            "consulte_le": self.consulted_on.isoformat(),
        }


def _code(value: Any) -> str | None:
    """A short code of the API (``5510``, ``53``, ``11``), anything else dropped."""
    return value if isinstance(value, str) and _SHORT_CODE.fullmatch(value) else None


def _year(value: Any) -> str | None:
    return value if isinstance(value, str) and re.fullmatch(r"[0-9]{4}", value) else None


def build_profile(siren: str, fields: dict[str, Any], day: date) -> CompanyProfile:
    """Profile from the kept fields of ``fetch_company``; labels from the INSEE tables."""
    from services.activity_codes import version_of

    read = fields.get("activite_principale")
    naf = read if isinstance(read, str) and _NAF_CODE.fullmatch(read) else None
    legal = _code(fields.get("nature_juridique"))
    band = _code(fields.get("tranche_effectif_salarie"))
    region = _code(fields.get("region"))
    return CompanyProfile(
        siren=siren,
        code_naf=naf,
        nomenclature=version_of(naf),
        forme_juridique_code=legal,
        forme_juridique=LEGAL_FORMS.get(legal[:2]) if legal and len(legal) == 4 else None,
        effectif_code=band,
        effectif=HEADCOUNT_BANDS.get(band) if band else None,
        effectif_annee=_year(fields.get("annee_tranche_effectif_salarie")),
        region_code=region,
        region=REGIONS.get(region) if region else None,
        active=fields.get("etat_administratif") != "C",
        consulted_on=day,
    )


def _failure_code(error: ExternalApiError) -> str:
    if error.code == "rate_limit":
        return "rate_limit"
    if error.code in ("invalid", "empty"):
        return "invalid"
    return "unavailable"


class CompanyLookup:
    """``lookup(identifier) -> CompanyProfile``; ``fetch``, ``clock`` and ``today`` are replaced in the tests."""

    def __init__(self, fetch: Callable[[str], dict | None] = fetch_company,
                 clock: Callable[[], float] = elapsed_seconds,
                 today: Callable[[], date] = date.today) -> None:
        self._fetch, self._clock, self._today = fetch, clock, today
        self._cache: OrderedDict[str, tuple[float, CompanyProfile | None]] = OrderedDict()

    @property
    def cache_size(self) -> int:
        return len(self._cache)

    def _cached(self, key: str) -> tuple[bool, CompanyProfile | None]:
        entry = self._cache.get(key)
        if entry is None or self._clock() - entry[0] >= CACHE_SECONDS:
            self._cache.pop(key, None)
            return False, None
        return True, entry[1]

    def _store(self, key: str, profile: CompanyProfile | None) -> None:
        self._cache[key] = (self._clock(), profile)
        self._cache.move_to_end(key)
        while len(self._cache) > MAX_CACHE_ENTRIES:
            self._cache.popitem(last=False)

    def drop_expired(self, max_age_s: float = CACHE_SECONDS) -> int:
        """Forget the lookups older than ``max_age_s``, 24 hours at most (QUA-05), even if nobody asks for them again."""
        limit = self._clock() - min(max_age_s, CACHE_SECONDS)
        expired = [key for key, (stored_at, _profile) in list(self._cache.items()) if stored_at <= limit]
        for key in expired:
            self._cache.pop(key, None)
        return len(expired)

    def lookup(self, raw: Any) -> CompanyProfile:
        """Raises InvalidIdentifier (no call) or CompanyLookupError (with its message)."""
        identifier = normalize_identifier(raw)
        started = time.perf_counter()
        hit, profile = self._cached(identifier)
        if not hit:
            try:
                fields = self._fetch(identifier)
            except ExternalApiError as exc:
                self._log(False, exc.code, False, started)
                raise CompanyLookupError(_failure_code(exc)) from None
            profile = build_profile(siren_of(identifier), fields, self._today()) if fields is not None else None
            self._store(identifier, profile)
        if profile is None:
            self._log(False, "not_found", hit, started)
            raise CompanyLookupError("not_found")
        self._log(True, "-", hit, started)
        return profile

    @staticmethod
    def _log(ok: bool, reason: str, cached: bool, started: float) -> None:
        log.info("company_lookup ok=%s reason=%s cached=%s duration_ms=%d",
                 ok, reason, cached, round((time.perf_counter() - started) * 1000))


__all__ = [
    "CACHE_SECONDS",
    "HEADCOUNT_BANDS",
    "LEGAL_FORMS",
    "MANUAL_PATH",
    "MAX_CACHE_ENTRIES",
    "NOMENCLATURE_2025",
    "NOMENCLATURE_REV2",
    "REGIONS",
    "CompanyLookup",
    "CompanyLookupError",
    "CompanyProfile",
    "InvalidIdentifier",
    "build_profile",
    "luhn_valid",
    "normalize_identifier",
    "siren_of",
]
