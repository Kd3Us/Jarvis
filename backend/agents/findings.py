"""Contract for findings ("constats") produced by the agents.

Field names stay in French: they are part of the contract shown to the model
and to the user.
"""

from __future__ import annotations

import math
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
