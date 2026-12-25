"""PDF bytes -> lines of text per page, each split into cells with their character positions.

pypdf's plain mode joins the columns with a single space (« 1 083 000 527 800 » cannot be
split); the layout mode keeps the gaps, so cells are separated by two spaces or more and a
right-aligned amount keeps its position under its column header.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass

from pypdf import PdfReader
from pypdf.errors import FileNotDecryptedError, PdfReadError

from .amounts import normalize_spaces
from .errors import ExtractionError, ScannedPdfError

PDF_SIGNATURE = b"%PDF"
MAX_PAGES = 20
_CELL = re.compile(r"\S+(?: \S+)*")


@dataclass(frozen=True)
class Cell:
    text: str
    start: int
    end: int


@dataclass(frozen=True)
class Line:
    page: int
    text: str
    cells: tuple[Cell, ...]


def split_cells(text: str) -> tuple[Cell, ...]:
    """Groups of words separated by single spaces; two spaces or more end a cell."""
    return tuple(Cell(match.group(0), match.start(), match.end()) for match in _CELL.finditer(text))


def read_lines(data: bytes) -> list[Line]:
    """Every non-blank line of every page, in reading order. Raises ExtractionError (readable)."""
    if not data.startswith(PDF_SIGNATURE):
        raise ExtractionError("Ce fichier n'est pas un PDF. Seul le format PDF est accepté.")
    try:
        reader = PdfReader(io.BytesIO(data))
        if len(reader.pages) > MAX_PAGES:
            raise ExtractionError(
                f"Ce PDF fait {len(reader.pages)} pages : la limite est de {MAX_PAGES} pages."
            )
        texts = [page.extract_text(extraction_mode="layout") or "" for page in reader.pages]
    except FileNotDecryptedError as exc:
        raise ExtractionError("Ce PDF est protégé par un mot de passe, impossible de le lire.") from exc
    except PdfReadError as exc:
        raise ExtractionError("Ce PDF est corrompu ou endommagé, impossible de le lire.") from exc
    lines: list[Line] = []
    for number, text in enumerate(texts, start=1):
        for raw in text.splitlines():
            clean = normalize_spaces(raw.replace("\t", " ")).rstrip()
            if clean.strip():
                lines.append(Line(number, clean, split_cells(clean)))
    if not lines:
        raise ScannedPdfError(
            "Ce PDF ne contient que des images (PDF scanné), sans texte lisible : "
            "ce cas n'est pas encore pris en charge (DAT-03)."
        )
    return lines
