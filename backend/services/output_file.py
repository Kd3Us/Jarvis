"""Files written by the scripts run by hand (QUA-06): JSON only, so that no balance sheet can be overwritten."""

from __future__ import annotations

from pathlib import Path

NOT_JSON = "le fichier de sortie doit finir par .json : Echo n'écrit jamais dans un bilan ({name})"


def json_file(path: str | Path) -> Path:
    """``path`` when its name ends with .json, else ValueError (readable)."""
    path = Path(path)
    if path.suffix.lower() != ".json":
        raise ValueError(NOT_JSON.format(name=path.name))
    return path
