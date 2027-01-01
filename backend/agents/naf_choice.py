"""Which NAF code the Benchmark uses, and the « Limites » sentences of that choice (BEN-01, D31; BEN-06, D63).

Priority: the code typed by the user, then the Sirene code of the typed SIREN / SIRET (else of
the SIREN read in the document), then the agent's proposal from the activity of the balance
sheet (the former behavior, NAF_LINE unchanged).
- A typed code: no lookup at all.
- A document that says « Entreprise fictive »: no lookup, no Sirene data attached to it.
- A code of the NAF 2025, typed or read in Sirene, is converted with the table of the Insee
  (``services.activity_codes``). One class: the Benchmark gets it (``read_code`` keeps the code that was
  read). Several: the agent proposes one, among them only (``candidates``). None: as without a code.
- The activity picked on the screen among several comes with the code it was picked for, ``47.24Y>47.81Z``:
  the sentence names both.
- A Sirene code of neither version: shown in the sentence, never given to the Benchmark.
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
from services.activity_codes import (
    Activity,
    Conversion,
    convert,
    edition,
    only_in_2025,
)
from services.company_lookup import (
    CompanyLookup,
    CompanyLookupError,
    normalize_identifier,
    siren_of,
)
from services.naf_neighbours import UnknownNafCode, close_codes, naf_label

ORIGIN_USER = "saisi"
ORIGIN_SIRENE = "sirene"
ORIGIN_PICKED = "choisi"   # BEN-06: on the screen, among the equivalents of a code of the NAF 2025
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
# BEN-06: a code that is not of the NAF rév. 2 (code of limit NAF_NOT_REV2_CODE)
UNKNOWN_NAF_LINE = ("Code NAF {code} lu dans le répertoire Sirene le {date} : Echo ne le trouve ni dans la NAF rév. 2, celle des "
                    "ratios des secteurs, ni dans la NAF 2025 ; il n'a pas été transmis au Benchmark.")
CONVERTED_NAF_LINE = ("{code} est un code de la nouvelle nomenclature (NAF 2025). Les ratios des secteurs sont encore dans "
                      "l'ancienne (NAF rév. 2) : la comparaison se fait avec la classe {naf_class}, d'après la table de "
                      "correspondance de l'Insee ({edition}).")
PICKED_NAF_LINE = ("Code NAF {code} choisi par l'utilisateur parmi les activités que la table de correspondance de l'Insee "
                   "({edition}) donne pour {read_code}, un code de la nouvelle nomenclature (NAF 2025). Les ratios des "
                   "secteurs sont encore dans l'ancienne (NAF rév. 2).")
SEVERAL_NAF_LINE = ("{code} est un code de la nouvelle nomenclature (NAF 2025). Dans l'ancienne (NAF rév. 2), celle des ratios "
                    "des secteurs, il correspond à plusieurs activités d'après la table de l'Insee ({edition}) : {codes}. "
                    "Pour choisir la vôtre, écrivez {code} dans « Code NAF » avant une nouvelle analyse, puis prenez-la "
                    "dans la liste.")
NO_EQUIVALENT_NAF_LINE = ("{code} est un code de la nouvelle nomenclature (NAF 2025). La table de correspondance de l'Insee "
                          "({edition}) ne lui donne pas d'équivalent dans l'ancienne (NAF rév. 2), celle des ratios des "
                          "secteurs : il n'a pas été transmis au Benchmark.")
MAX_CODES_SHOWN = 8   # in a sentence; the agent and the screen have them all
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
NAF_CANDIDATES_TAG = "codes_naf_possibles"
NAF_CANDIDATES_INSTRUCTION = (
    "Codes NAF rév. 2 possibles pour cette entreprise, d'après la table de l'Insee : passe en code_naf à "
    "lire_reference_secteur celui qui correspond à l'activité lue, aucun autre ; dans la source, remplace la mention du "
    "code NAF par mention_code de l'outil."
)
INVALID_NAF_MESSAGE = "Code NAF invalide : format attendu 00.00A (par exemple 46.69C)."
NOT_IN_NAF_2025_MESSAGE = "Ce code n'est pas dans la nomenclature NAF 2025."
PICK_MARK = ">"

_NAF_CODE = re.compile(r"[0-9]{2}\.[0-9]{2}[A-Z]")
_CURRENT: ContextVar[NafChoice | None] = ContextVar("naf_choice", default=None)


class InvalidNafCode(ValueError):
    def __init__(self, message: str = INVALID_NAF_MESSAGE) -> None:
        super().__init__(message)


@dataclass(frozen=True)
class NafChoice:
    """``code``: the code given to the Benchmark (None: the agent proposes one). ``limits``: CTR-02 limits.
    BEN-06: ``read_code``, the code of the NAF 2025 behind this choice; ``candidates``, the only activities that the agent
    may propose (empty: any)."""

    code: str | None
    origin: str
    limits: tuple[dict[str, str], ...] = ()
    read_code: str | None = None
    candidates: tuple[Activity, ...] = ()

    @property
    def lines(self) -> list[str]:
        return [limit["text"] for limit in self.limits]

    @property
    def candidate_classes(self) -> tuple[str, ...]:
        """The classes of ``candidates`` (« 47.24 »): what is compared is a class."""
        return tuple(dict.fromkeys(activity.code[:-1] for activity in self.candidates))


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


def _codes_text(codes: list[str]) -> str:
    """« A, B et C »; beyond ``MAX_CODES_SHOWN``: « A, B, … et 30 autres »."""
    if len(codes) > MAX_CODES_SHOWN:
        codes = [*codes[:MAX_CODES_SHOWN], f"{len(codes) - MAX_CODES_SHOWN} autres"]
    return f"{', '.join(codes[:-1])} et {codes[-1]}"


def _converted(conversion: Conversion, origin: str, first: list[dict[str, str]], last: list[dict[str, str]]) -> NafChoice:
    """The choice for a code of the NAF 2025. ``first``: what was read or typed; ``last``: said after the conversion."""
    code, old = conversion.code, [activity.code for activity in conversion.equivalents]
    if conversion.compared_class is not None:
        line = CONVERTED_NAF_LINE.format(code=code, naf_class=conversion.compared_class, edition=edition())
    elif old:
        line = SEVERAL_NAF_LINE.format(code=code, codes=_codes_text(old), edition=edition())
    else:
        line = NO_EQUIVALENT_NAF_LINE.format(code=code, edition=edition())
    limits = (*first, _limit(NAF_NOT_REV2_CODE, line), *last)
    if conversion.rev2_code is not None:
        return NafChoice(conversion.rev2_code, origin, limits, read_code=code)
    return NafChoice(None, ORIGIN_AGENT, limits, read_code=code, candidates=conversion.equivalents)


def _typed(raw: Any) -> tuple[str, Conversion | None, str | None]:
    """The typed code, its conversion if it is of the NAF 2025, and the activity picked among its equivalents."""
    first, mark, second = raw.partition(PICK_MARK) if isinstance(raw, str) else (raw, "", "")
    code = validate_naf_code(first)
    conversion = convert(code)
    if conversion is None:
        if only_in_2025(code):
            raise InvalidNafCode(NOT_IN_NAF_2025_MESSAGE)
        if mark:
            raise InvalidNafCode
    picked = validate_naf_code(second) if mark else None
    if picked is not None and picked not in [activity.code for activity in conversion.equivalents]:
        raise InvalidNafCode
    return code, conversion, picked


def typed_naf_code(raw: Any) -> str:
    """``X-Echo-Naf``, cleaned: a code, or ``47.24Y>47.81Z`` (BEN-06). Raises InvalidNafCode for another format, a pair that is
    not in the table of the Insee, or a code that only the NAF 2025 could have and that it does not have."""
    code, _, picked = _typed(raw)
    return code if picked is None else f"{code}{PICK_MARK}{picked}"


def choose_naf(manual_code: str | None, typed_identifier: str | None, document: DocumentCompany | None,
               lookup: CompanyLookup) -> NafChoice:
    """The NAF choice of one analysis. Raises InvalidNafCode / InvalidIdentifier on a wrong typed value."""
    if manual_code is not None:
        code, conversion, picked = _typed(manual_code)
        if picked is not None:
            line = PICKED_NAF_LINE.format(code=picked, read_code=code, edition=edition())
            return NafChoice(picked, ORIGIN_PICKED, (_limit(NAF_NOT_REV2_CODE, line),), read_code=code)
        said = _limit(NAF_USER_CODE, USER_NAF_LINE.format(code=code))
        return (NafChoice(code=code, origin=ORIGIN_USER, limits=(said,)) if conversion is None
                else _converted(conversion, ORIGIN_USER, [said], []))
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
    if profile.conversion is None and profile.naf_for_benchmark is None:
        return _agent(*limits, _limit(NAF_NOT_REV2_CODE, UNKNOWN_NAF_LINE.format(code=profile.code_naf, date=day)))
    limits.append(_limit(NAF_SIRENE_CODE, SIRENE_NAF_LINE.format(code=profile.code_naf, date=day)))
    ceased = [] if profile.active else [_limit(NAF_SIRENE_CODE, CEASED_LINE)]
    if profile.conversion is not None:
        return _converted(profile.conversion, ORIGIN_SIRENE, limits, ceased)
    return NafChoice(code=profile.naf_for_benchmark, origin=ORIGIN_SIRENE, limits=(*limits, *ceased))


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


def candidate_codes() -> list[str]:
    """BEN-06: the only codes that the agent may propose for this analysis; empty: any."""
    choice = _CURRENT.get()
    return [activity.code for activity in choice.candidates] if choice is not None else []


def candidates_notice() -> str:
    """Block added by the code to the Benchmark task when the agent has to choose among some activities; "" otherwise."""
    choice = _CURRENT.get()
    if choice is None or not choice.candidates:
        return ""
    lines = "\n".join(f"{activity.code} {activity.label}" for activity in choice.candidates)
    return f"<{NAF_CANDIDATES_TAG}>\n{lines}\n</{NAF_CANDIDATES_TAG}>\n{NAF_CANDIDATES_INSTRUCTION}"


def naf_notice(code: str) -> str:
    """Block added by the code to the Benchmark task when the NAF code is given."""
    return f"<{NAF_TAG}>\n{code}\n</{NAF_TAG}>\n{NAF_GIVEN_INSTRUCTION}"


__all__ = [
    "CEASED_LINE",
    "CONVERTED_NAF_LINE",
    "FICTITIOUS_DOCUMENT_CODE",
    "FICTITIOUS_DOCUMENT_LINE",
    "LOOKUP_FAILED_LINE",
    "MAX_CODES_SHOWN",
    "NAF_CANDIDATES_INSTRUCTION",
    "NAF_GIVEN_INSTRUCTION",
    "NAF_LIMIT_CODES",
    "NAF_LOOKUP_FAILED_CODE",
    "NAF_NOT_REV2_CODE",
    "NAF_SIRENE_CODE",
    "NAF_USER_CODE",
    "NOT_IN_NAF_2025_MESSAGE",
    "NO_EQUIVALENT_NAF_LINE",
    "ORIGIN_AGENT",
    "ORIGIN_PICKED",
    "ORIGIN_SIRENE",
    "ORIGIN_USER",
    "PICKED_NAF_LINE",
    "SEVERAL_NAF_LINE",
    "SIRENE_NAF_LINE",
    "SIREN_MISMATCH_CODE",
    "SIREN_MISMATCH_LINE",
    "UNKNOWN_NAF_LINE",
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
    "typed_naf_code",
    "validate_naf_code",
]
