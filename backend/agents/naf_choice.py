"""Which NAF code the Benchmark uses, and the « Limites » sentences of that choice (BEN-01, D31).

Priority: the code typed by the user, then the Sirene code of the typed SIREN / SIRET (else of
the SIREN read in the document), then the agent's proposal from the activity of the balance
sheet (the former behavior, NAF_LINE unchanged).
- A typed code: no lookup at all.
- A document that says « Entreprise fictive »: no lookup, no Sirene data attached to it.
- A Sirene code not guaranteed in NAF rev. 2 (consulted from 2027-01-01): shown in the
  sentence, never given to the Benchmark.
- A failed lookup: its reason in « Limites », the agent proposes as before.
No sentence contains the SIREN. Each sentence is also a CTR-02 limit ``{code, text}``.

``naf_available`` makes the choice readable by ``lire_reference_secteur`` and by the task of
the Benchmark during one analysis (a context variable, like ``documents_available``).
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

from extraction.document_company import DocumentCompany
from services.company_lookup import (
    CompanyLookup,
    CompanyLookupError,
    normalize_identifier,
    siren_of,
)
from services.naf_neighbours import UnknownNafCode, close_codes, naf_label

ORIGIN_USER = "saisi"
ORIGIN_SIRENE = "sirene"
ORIGIN_AGENT = "agent"

# CTR-02 limit codes (docs/schemas/analysis_v2.schema.json), added by BEN-01
NAF_USER_CODE = "naf_user_input"
NAF_SIRENE_CODE = "naf_sirene"
NAF_NOT_REV2_CODE = "naf_not_rev2"
NAF_LOOKUP_FAILED_CODE = "naf_lookup_failed"
SIREN_MISMATCH_CODE = "siren_mismatch"
FICTITIOUS_DOCUMENT_CODE = "fictitious_document"
NAF_LIMIT_CODES: tuple[str, ...] = (NAF_USER_CODE, NAF_SIRENE_CODE, NAF_NOT_REV2_CODE, NAF_LOOKUP_FAILED_CODE,
                                    SIREN_MISMATCH_CODE, FICTITIOUS_DOCUMENT_CODE)

USER_NAF_LINE = "Code NAF {code} saisi par l'utilisateur : non vérifié auprès du répertoire Sirene."
SIRENE_NAF_LINE = ("Code NAF {code} lu dans le répertoire Sirene (API Recherche d'entreprises) le {date} : "
                   "activité principale déclarée, qui peut différer de l'activité réelle.")
CEASED_LINE = "Entreprise cessée selon Sirene."
NAF_NOT_REV2_LINE = ("Code NAF {code} lu dans le répertoire Sirene le {date} : nomenclature non garantie en "
                     "NAF rév. 2, celle des ratios sectoriels ; il n'a pas été transmis au Benchmark.")
LOOKUP_FAILED_LINE = "Recherche du code NAF officiel impossible ({reason})."
SIREN_MISMATCH_LINE = "SIREN saisi différent de celui du document : le SIREN saisi a été utilisé."
FICTITIOUS_DOCUMENT_LINE = "Document déclaré fictif : aucune donnée Sirene n'a été rattachée à cette analyse."
LOOKUP_FAILED_REASONS = {
    "unavailable": "service indisponible",
    "rate_limit": "trop de recherches en peu de temps",
    "invalid": "réponse illisible",
    "not_found": "entreprise introuvable ou non diffusible",
}
UNRECOGNIZED_CODE_REASON = "code NAF non reconnu"

NAF_TAG = "code_naf"
NAF_GIVEN_INSTRUCTION = (
    "Code NAF fourni par le code : passe-le tel quel en code_naf à lire_reference_secteur, n'en déduis "
    "aucun autre ; dans la source, remplace la mention du code NAF par mention_code de l'outil."
)
INVALID_NAF_MESSAGE = "Code NAF invalide : format attendu 00.00A (par exemple 46.69C)."

_NAF_CODE = re.compile(r"[0-9]{2}\.[0-9]{2}[A-Z]")
_CURRENT: ContextVar[NafChoice | None] = ContextVar("naf_choice", default=None)


class InvalidNafCode(ValueError):
    def __init__(self) -> None:
        super().__init__(INVALID_NAF_MESSAGE)


@dataclass(frozen=True)
class NafChoice:
    """``code``: the code given to the Benchmark (None: the agent proposes one). ``limits``: CTR-02 limits."""

    code: str | None
    origin: str
    limits: tuple[dict[str, str], ...] = ()

    @property
    def lines(self) -> list[str]:
        return [limit["text"] for limit in self.limits]


def validate_naf_code(raw: Any) -> str:
    """``" 46.69c "`` -> ``"46.69C"``. Raises InvalidNafCode on any other format."""
    if not isinstance(raw, str):
        raise InvalidNafCode
    code = raw.strip().upper()
    if not _NAF_CODE.fullmatch(code):
        raise InvalidNafCode
    return code


def describe_naf(raw: Any) -> dict[str, Any]:
    """BEN-02, ``GET /api/naf``: the label of a typed code, the class that the Benchmark compares, and the closest
    activities. Raises InvalidNafCode or UnknownNafCode."""
    code = validate_naf_code(raw)
    return {"code": code, "label": naf_label(code), "compared_class": code[:5],
            "close": [activity.to_json() for activity in close_codes(code)]}


def _limit(code: str, text: str) -> dict[str, str]:
    return {"code": code, "text": text}


def _agent(*limits: dict[str, str]) -> NafChoice:
    return NafChoice(code=None, origin=ORIGIN_AGENT, limits=tuple(limits))


def choose_naf(manual_code: str | None, typed_identifier: str | None, document: DocumentCompany | None,
               lookup: CompanyLookup) -> NafChoice:
    """The NAF choice of one analysis. Raises InvalidNafCode / InvalidIdentifier on a wrong typed value."""
    if manual_code is not None:
        code = validate_naf_code(manual_code)
        return NafChoice(code=code, origin=ORIGIN_USER, limits=(_limit(NAF_USER_CODE, USER_NAF_LINE.format(code=code)),))
    identifier = normalize_identifier(typed_identifier) if typed_identifier is not None else None
    document_siren = document.siren if document is not None else None
    target = identifier or document_siren
    if target is None:
        return _agent()
    if document is not None and document.fictitious:
        return _agent(_limit(FICTITIOUS_DOCUMENT_CODE, FICTITIOUS_DOCUMENT_LINE))
    limits = []
    if identifier and document_siren and siren_of(identifier) != document_siren:
        limits.append(_limit(SIREN_MISMATCH_CODE, SIREN_MISMATCH_LINE))
    try:
        profile = lookup.lookup(target)
    except CompanyLookupError as exc:
        reason = LOOKUP_FAILED_REASONS[exc.code]
        return _agent(*limits, _limit(NAF_LOOKUP_FAILED_CODE, LOOKUP_FAILED_LINE.format(reason=reason)))
    if profile.code_naf is None:
        return _agent(*limits, _limit(NAF_LOOKUP_FAILED_CODE,
                                      LOOKUP_FAILED_LINE.format(reason=UNRECOGNIZED_CODE_REASON)))
    day = profile.consulted_on.strftime("%d/%m/%Y")
    if profile.naf_for_benchmark is None:
        return _agent(*limits, _limit(NAF_NOT_REV2_CODE, NAF_NOT_REV2_LINE.format(code=profile.code_naf, date=day)))
    limits.append(_limit(NAF_SIRENE_CODE, SIRENE_NAF_LINE.format(code=profile.code_naf, date=day)))
    if not profile.active:
        limits.append(_limit(NAF_SIRENE_CODE, CEASED_LINE))
    return NafChoice(code=profile.naf_for_benchmark, origin=ORIGIN_SIRENE, limits=tuple(limits))


@contextmanager
def naf_available(choice: NafChoice | None) -> Iterator[None]:
    """Make ``choice`` readable by the Benchmark's tool and task inside the ``with`` block only."""
    token = _CURRENT.set(choice)
    try:
        yield
    finally:
        _CURRENT.reset(token)


def current_naf_choice() -> NafChoice | None:
    return _CURRENT.get()


def given_naf_code() -> NafChoice | None:
    """The current choice when it gives a code to the Benchmark (typed or Sirene), else None."""
    choice = _CURRENT.get()
    return choice if choice is not None and choice.code is not None else None


def naf_notice(code: str) -> str:
    """Block added by the code to the Benchmark task when the NAF code is given."""
    return f"<{NAF_TAG}>\n{code}\n</{NAF_TAG}>\n{NAF_GIVEN_INSTRUCTION}"


__all__ = [
    "CEASED_LINE",
    "FICTITIOUS_DOCUMENT_CODE",
    "FICTITIOUS_DOCUMENT_LINE",
    "LOOKUP_FAILED_LINE",
    "NAF_GIVEN_INSTRUCTION",
    "NAF_LIMIT_CODES",
    "NAF_LOOKUP_FAILED_CODE",
    "NAF_NOT_REV2_CODE",
    "NAF_NOT_REV2_LINE",
    "NAF_SIRENE_CODE",
    "NAF_USER_CODE",
    "ORIGIN_AGENT",
    "ORIGIN_SIRENE",
    "ORIGIN_USER",
    "SIRENE_NAF_LINE",
    "SIREN_MISMATCH_CODE",
    "SIREN_MISMATCH_LINE",
    "USER_NAF_LINE",
    "InvalidNafCode",
    "NafChoice",
    "UnknownNafCode",
    "choose_naf",
    "current_naf_choice",
    "describe_naf",
    "given_naf_code",
    "naf_available",
    "naf_notice",
    "validate_naf_code",
]
