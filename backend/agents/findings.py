"""Contract for findings ("constats") produced by the agents."""

from __future__ import annotations

FINDING_TYPES: tuple[str, ...] = ("bon", "mauvais", "action")

# JSON Schema of a list of findings: {"constats": [Finding, ...]}
FINDINGS_SCHEMA: dict = {}


class Finding:
    def __init__(
        self,
        type: str,
        texte: str,
        source: str,
        chiffre: str = "",
        formule: str = "",
        agent: str = "",
    ) -> None:
        raise NotImplementedError
