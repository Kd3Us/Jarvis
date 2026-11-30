"""Contract for findings ("constats") produced by the agents.

Field names stay in French: they are part of the contract shown to the model
and to the user.
"""

from __future__ import annotations

from dataclasses import dataclass

FINDING_TYPES: tuple[str, ...] = ("bon", "mauvais", "action")

_FINDING_ITEM_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "type": {
            "type": "string",
            "enum": list(FINDING_TYPES),
            "description": "bon = point fort, mauvais = point faible, action = chose à faire",
        },
        "texte": {"type": "string", "description": "Le constat, en une ou deux phrases"},
        "source": {
            "type": "string",
            "description": "D'où vient le constat : document, poste, ligne ou outil",
        },
        "chiffre": {"type": "string", "description": "Valeur clé, si elle existe (ex. « 4,2 % »)"},
        "formule": {"type": "string", "description": "Calcul utilisé, si il y en a un (ex. « RN / CA »)"},
    },
    "required": ["type", "texte", "source"],
    "additionalProperties": False,
}

# JSON Schema of a list of findings: {"constats": [Finding, ...]}
FINDINGS_SCHEMA: dict = {
    "type": "object",
    "properties": {"constats": {"type": "array", "items": _FINDING_ITEM_SCHEMA}},
    "required": ["constats"],
    "additionalProperties": False,
}


def _is_filled_string(value: object) -> bool:
    return isinstance(value, str) and value.strip() != ""


@dataclass
class Finding:
    """One finding. Invalid values raise ValueError at creation.

    ``agent`` is set by the agent that records the finding, never by the model.
    """

    type: str
    texte: str
    source: str
    chiffre: str = ""
    formule: str = ""
    agent: str = ""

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
