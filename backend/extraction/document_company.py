"""SIREN and « Entreprise fictive » of an uploaded PDF, read by the code alone (BEN-01).

No LLM: the lines of the PDF, then ``read_metadata`` (9 digits right after the word SIREN). The
SIREN is kept only when the document gives a single one and its Luhn key is valid. A document
that says « Entreprise fictive » gets no Sirene data (DECISIONS.md, D31). An unreadable
document gives nothing and never raises: the upload checks already said what was wrong.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from services.company_lookup import luhn_valid

from .metadata import read_metadata
from .pdf_lines import read_lines
from .tables import parse_layout

log = logging.getLogger(__name__)

_FICTITIOUS = re.compile(r"\bentreprise\s+fictive\b", re.IGNORECASE)


@dataclass(frozen=True)
class DocumentCompany:
    siren: str | None
    fictitious: bool


def read_document_company(pdf: bytes) -> DocumentCompany:
    try:
        lines = read_lines(pdf)
        siren = read_metadata(parse_layout(lines)).siren
    except Exception as exc:  # noqa: BLE001 - an unreadable document only means « nothing read »
        log.info("document_company_unread error=%s", type(exc).__name__)
        return DocumentCompany(siren=None, fictitious=False)
    value = siren.get("value") if siren.get("status") == "reported" else None
    kept = value if isinstance(value, str) and luhn_valid(value) else None
    fictitious = any(_FICTITIOUS.search(line.text) for line in lines)
    return DocumentCompany(siren=kept, fictitious=fictitious)


__all__ = ["DocumentCompany", "read_document_company"]
