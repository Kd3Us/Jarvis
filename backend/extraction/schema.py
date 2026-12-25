"""Validation of the built document against CTR-01 (docs/schemas/balance_sheet.schema.json)."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from .errors import InvalidOutputError

SCHEMA_FILE = Path(__file__).resolve().parents[2] / "docs" / "schemas" / "balance_sheet.schema.json"


@lru_cache(maxsize=1)
def validator() -> Draft202012Validator:
    return Draft202012Validator(json.loads(SCHEMA_FILE.read_text(encoding="utf-8")))


def validate(sheet: dict[str, Any]) -> None:
    """Raise InvalidOutputError (with the first errors) if ``sheet`` does not follow CTR-01."""
    errors = [f"{'/'.join(map(str, e.absolute_path))}: {e.message}" for e in validator().iter_errors(sheet)]
    if errors:
        raise InvalidOutputError("Le bilan extrait ne respecte pas le schéma CTR-01 : " + "; ".join(errors[:5]))
