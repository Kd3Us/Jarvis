"""Contract for findings ("constats") produced by the agents.

Field names stay in French: they are part of the contract shown to the model
and to the user.
"""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

FINDING_TYPES: tuple[str, ...] = ("bon", "mauvais", "action")
ACTION_TYPE = "action"

# CTR-02 origin (DAT-09): deduced from the fields the code filled, never a field of its own
ORIGIN_EXTRACTED = "extracted"
ORIGIN_COMPUTED = "computed"
ORIGIN_AI = "ai"
ORIGINS: tuple[str, ...] = (ORIGIN_EXTRACTED, ORIGIN_COMPUTED, ORIGIN_AI)
_ALLOWED_CONTROL_CHARS = frozenset("\n\t")

# Added by the code to the source of every finding of an agent flagged donnees_fictives
FICTITIOUS_MARKER = "DONNÉES FICTIVES"
FICTITIOUS_SOURCE_PREFIX = f"{FICTITIOUS_MARKER} (démo, pas l'entreprise analysée) — "


def is_fictitious(finding: Finding) -> bool:
    return FICTITIOUS_MARKER in finding.source


def has_fictitious_source(finding: Finding) -> bool:
    """DAT-08: at least one typed source of the finding is fictitious."""
    return any(source.get("fictitious") is True for source in finding.sources)

_FINDING_ITEM_SCHEMA: dict = {
    "type": "object",
    "properties": {
        # Descriptions kept short: this schema is sent with every specialist call
        "type": {"type": "string", "enum": list(FINDING_TYPES)},
        "texte": {"type": "string"},
        "source": {"type": "string", "description": "document, poste ou outil"},
        "chiffre": {"type": "string"},
        "formule": {"type": "string"},
    },
    "required": ["type", "texte", "source"],
    "additionalProperties": False,
}

# Fields of a finding in the v1 format (screen, report, saved file): the CTR-02 fields that
# follow them on Finding are filled by the code only (DAT-07) and are not part of v1.
V1_FIELDS: tuple[str, ...] = ("type", "texte", "source", "chiffre", "formule", "agent")

# JSON Schema of a list of findings: {"constats": [Finding, ...]}
FINDINGS_SCHEMA: dict = {
    "type": "object",
    "properties": {"constats": {"type": "array", "items": _FINDING_ITEM_SCHEMA}},
    "required": ["constats"],
    "additionalProperties": False,
}


def _is_filled_string(value: object) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _control_char(text: str) -> str | None:
    """First control character of ``text`` (line break and tab allowed), else None."""
    for char in text:
        if unicodedata.category(char) == "Cc" and char not in _ALLOWED_CONTROL_CHARS:
            return char
    return None


@dataclass
class Finding:
    """One finding. Invalid values raise ValueError at creation.

    ``agent`` is set by the agent that records the finding, never by the model.

    DAT-07 (CTR-02, filled by the code from the indicator library, never by the model; empty
    for every finding recorded without a normalized balance sheet): ``indicator_id``,
    ``period``, ``value`` ``{number, unit}``, ``formula_latex``, ``inputs`` and
    ``assumptions``. An action keeps only the ``indicator_id`` it targets.

    DAT-08 (CTR-02, filled by the code from the register of evidence, ``agents.finding_sources``):
    ``sources`` (typed sources, ``none`` only alone and never with a structured value) and
    ``text_numbers`` (each number of ``texte`` with the indexes of its sources, or a ``no_source`` /
    ``ambiguous`` marker and its reason). Both empty: recorded without register (before DAT-08, or
    built outside ``enregistrer_constats``); ``agents.findings_v2`` then derives them.

    DAT-09: ``origin`` (CTR-02) is a read-only property deduced from these fields, so neither the
    model, nor a caller, nor a saved file can give it. It qualifies ``value``, never ``texte``:
    the numbers a model writes in its sentence (and the v1 ``chiffre`` / ``formule`` it writes
    without a normalized balance sheet) stay ``ai``. The combinations CTR-02 forbids raise
    ValueError (a value on an action, a value without its inputs, a formula without a value...).
    """

    type: str
    texte: str
    source: str
    chiffre: str = ""
    formule: str = ""
    agent: str = ""
    indicator_id: str = ""
    period: str = ""
    value: dict[str, Any] | None = None
    formula_latex: str = ""
    inputs: list[dict[str, Any]] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    sources: list[dict[str, Any]] = field(default_factory=list)
    text_numbers: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not isinstance(self.type, str) or self.type not in FINDING_TYPES:
            raise ValueError(f"type invalide : {self.type!r} (attendu : {', '.join(FINDING_TYPES)})")
        for name in ("texte", "source"):
            if not _is_filled_string(getattr(self, name)):
                raise ValueError(f"{name} doit être un texte non vide")
        for name in ("chiffre", "formule", "agent"):
            if not isinstance(getattr(self, name), str):
                # Contract: any invalid value raises ValueError, including a wrong type
                raise ValueError(f"{name} doit être un texte")  # noqa: TRY004
        # Seen live: the model wrote "\u000e9" instead of "é" in its JSON arguments
        for name in ("texte", "source", "chiffre", "formule", "agent"):
            char = _control_char(getattr(self, name))
            if char is not None:
                raise ValueError(
                    f"{name} contient un caractère de contrôle (U+{ord(char):04X}) : renvoie tous les "
                    "constats en écrivant les accents directement (é, è, à), sans séquence \\u"
                )
        self._check_ctr02()
        _check_sources(self)
        _check_text_numbers(self)

    @property
    def origin(self) -> str:
        """CTR-02 origin of ``value``: computed (formula), extracted (one input read as is) or ai."""
        if self.value is None:
            return ORIGIN_AI
        return ORIGIN_COMPUTED if self.formula_latex else ORIGIN_EXTRACTED

    def _check_ctr02(self) -> None:
        """The CTR-02 fields filled by the code must agree with each other (DAT-09)."""
        for name in ("indicator_id", "period", "formula_latex"):
            if not isinstance(getattr(self, name), str):
                raise ValueError(f"{name} doit être un texte")  # noqa: TRY004
        if not isinstance(self.inputs, list) or not all(isinstance(i, dict) for i in self.inputs):
            raise ValueError("inputs doit être une liste d'objets")
        if not isinstance(self.assumptions, list) or not all(isinstance(a, str) for a in self.assumptions):
            raise ValueError("assumptions doit être une liste de textes")
        if self.value is None:
            if self.formula_latex or self.inputs:
                raise ValueError("formula_latex et inputs n'existent qu'avec une valeur calculée par le code")
            return
        if self.type == ACTION_TYPE:
            raise ValueError("une action ne porte aucune valeur structurée (origin ai)")
        if not _is_filled_string(self.indicator_id):
            raise ValueError("une valeur structurée doit nommer son indicator_id")
        _check_value(self.value)
        if not self.inputs:
            raise ValueError("une valeur structurée doit avoir ses entrées (inputs)")
        if not self.formula_latex and len(self.inputs) != 1:
            raise ValueError("une valeur extraite a exactement une entrée")


def _check_value(value: object) -> None:
    """``{number, unit}``: a finite number (not a boolean) and a non-empty unit."""
    if not isinstance(value, dict) or set(value) != {"number", "unit"}:
        raise ValueError("value doit être un objet {number, unit}")
    number = value["number"]
    if isinstance(number, bool) or not isinstance(number, int | float) or not math.isfinite(number):
        raise ValueError("value.number doit être un nombre fini")
    if not _is_filled_string(value["unit"]):
        raise ValueError("value.unit doit être un texte non vide")


# --- DAT-08: typed sources and numbers of the text ----------------------------------------------

_STRING_FIELDS = {
    "balance_sheet": ("document", "label"),
    "internal": ("document", "locator"),
    "external": ("provider", "dataset", "locator"),
    "finding": (),
    "none": ("reason",),
}
SOURCE_KEYS: dict[str, frozenset[str]] = {
    "balance_sheet": frozenset({"type", "document", "page", "label", "fictitious"}),
    "internal": frozenset({"type", "document", "locator", "fictitious"}),
    "external": frozenset({"type", "provider", "dataset", "locator", "data_date", "retrieved_at", "fictitious"}),
    "finding": frozenset({"type", "finding_id", "fictitious"}),
    "none": frozenset({"type", "reason"}),
}
TEXT_NUMBER_KEYS = frozenset({"text", "start", "end", "value", "unit", "status", "source_refs", "reason"})
TEXT_NUMBER_STATUSES = ("sourced", "no_source", "ambiguous")
_TEXT_NUMBER_UNITS = ("percent", "points", "days")
_FINDING_ID = re.compile(r"^F[0-9]+$")
_DATA_DATE = re.compile(r"^[0-9]{4}(-(0[1-9]|1[0-2])(-(0[1-9]|[12][0-9]|3[01]))?)?$")
_ISO_DATE = re.compile(r"^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$")
_CURRENCY = re.compile(r"^[A-Z]{3}$")


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _check_source(source: object) -> None:
    if not isinstance(source, dict) or source.get("type") not in SOURCE_KEYS:
        raise ValueError(f"source de type inconnu : {source!r}")
    kind = source["type"]
    if set(source) != SOURCE_KEYS[kind]:
        raise ValueError(f"une source {kind} a exactement les champs {', '.join(sorted(SOURCE_KEYS[kind]))}")
    if not all(_is_filled_string(source[name]) for name in _STRING_FIELDS[kind]):
        raise ValueError(f"source {kind} avec un champ texte vide")
    if kind != "none" and not isinstance(source["fictitious"], bool):
        raise ValueError(f"fictitious d'une source {kind} doit être un booléen")
    if kind == "balance_sheet" and not (_is_int(source["page"]) and source["page"] >= 1):
        raise ValueError("page d'une source balance_sheet : entier à partir de 1")
    if kind == "finding" and not (isinstance(source["finding_id"], str) and _FINDING_ID.match(source["finding_id"])):
        raise ValueError("finding_id d'une source finding : F suivi d'un nombre")
    if kind == "external" and not (isinstance(source["data_date"], str) and _DATA_DATE.match(source["data_date"])
                                   and isinstance(source["retrieved_at"], str)
                                   and _ISO_DATE.match(source["retrieved_at"])):
        raise ValueError("data_date ou retrieved_at d'une source external mal formé")


def _check_sources(finding: Finding) -> None:
    sources = finding.sources
    if not isinstance(sources, list):
        raise ValueError("sources doit être une liste")  # noqa: TRY004 - contract: always ValueError
    for source in sources:
        _check_source(source)
    kinds = [source["type"] for source in sources]
    if "none" in kinds and len(kinds) > 1:
        raise ValueError("une source « none » est toujours seule")
    if "none" in kinds and finding.value is not None:
        raise ValueError("une valeur structurée cite ses sources, jamais « none »")
    if finding.text_numbers and not sources:
        raise ValueError("sources vide alors que des nombres du texte sont repérés")


def _check_unit(unit: object) -> bool:
    return unit is None or unit in _TEXT_NUMBER_UNITS or (isinstance(unit, str) and bool(_CURRENCY.match(unit)))


def _check_text_number(finding: Finding, item: object) -> None:
    if not isinstance(item, dict) or set(item) != TEXT_NUMBER_KEYS:
        raise ValueError(f"chaque nombre du texte a exactement les champs {', '.join(sorted(TEXT_NUMBER_KEYS))}")
    start, end, text = item["start"], item["end"], item["text"]
    if not (_is_int(start) and _is_int(end) and 0 <= start < end <= len(finding.texte)
            and _is_filled_string(text) and finding.texte[start:end] == text):
        raise ValueError(f"nombre du texte mal placé : {text!r}")
    value = item["value"]
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        raise ValueError(f"valeur du nombre {text!r} : un nombre fini")
    if not _check_unit(item["unit"]) or item["status"] not in TEXT_NUMBER_STATUSES:
        raise ValueError(f"unité ou statut inconnu pour le nombre {text!r}")
    refs = item["source_refs"]
    if not isinstance(refs, list) or not all(_is_int(r) for r in refs) or len(set(refs)) != len(refs):
        raise ValueError(f"source_refs du nombre {text!r} : liste d'indices distincts")
    if item["status"] == "sourced":
        if not refs or item["reason"] is not None:
            raise ValueError(f"le nombre sourcé {text!r} renvoie à au moins une source, sans raison d'absence")
        for ref in refs:
            if not 0 <= ref < len(finding.sources) or finding.sources[ref]["type"] == "none":
                raise ValueError(f"le nombre {text!r} renvoie à une source absente ou « none »")
    elif refs or not _is_filled_string(item["reason"]):
        raise ValueError(f"le nombre sans source {text!r} n'a aucune référence et donne sa raison")


def _check_text_numbers(finding: Finding) -> None:
    if not isinstance(finding.text_numbers, list):
        raise ValueError("text_numbers doit être une liste")  # noqa: TRY004 - contract: always ValueError
    for item in finding.text_numbers:
        _check_text_number(finding, item)
