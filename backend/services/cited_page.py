"""The page of the PDF a figure comes from, with its line highlighted (UX-04).

``open_at`` gives what the screen shows: the PDF, where to open it, and what is highlighted. The highlight is made in a
copy, in memory; the PDF of the user is never changed. The line is looked for on the cited page with its label and its
amount, both as the extraction read them. **Never a guess**: when it is not found, or found twice, the PDF is given as
it is and the screen opens the page only.
"""

from __future__ import annotations

import io
import logging
import re
from dataclasses import dataclass
from threading import Lock

from extraction.amounts import parse_amount
from pypdf import PageObject, PdfReader, PdfWriter
from pypdf.annotations import Highlight
from pypdf.constants import AnnotationFlag
from pypdf.generic import ArrayObject, FloatObject, NameObject, NumberObject

log = logging.getLogger("echo.api")

HIGHLIGHT_VALUE, HIGHLIGHT_LINE, HIGHLIGHT_NONE = "value", "line", "none"
LINE_COLOR, VALUE_COLOR = "ffec99", "ffd43b"
ROOM_ABOVE = 130   # points left above the line when the viewer opens, to see the header of its table
MAX_UNPACKED_BYTES = 5 * 1024 * 1024   # of compressed objects, all read by a copy

# In parts of the font size. The widths are those of Helvetica and Arial: near enough for a highlighter
BELOW, ABOVE, SAME_LINE, MARGIN = 0.25, 0.95, 0.5, 0.25   # 0.5: a raised note number, « (1) », is on its line
DIGIT_WIDTH, NARROW_WIDTH, LETTER_WIDTH = 0.556, 0.278, 0.52
_NARROW = frozenset(" ,.;:'’()-iljt")
_LEADING_ZERO = re.compile(r"\W*0\d")
_ONE_AT_A_TIME = Lock()   # a copy holds the whole PDF, sometimes several times its size: never five of them at once


@dataclass(frozen=True)
class Box:
    """In points, from the bottom left corner of the page."""

    left: float
    bottom: float
    right: float
    top: float


@dataclass(frozen=True)
class Mark:
    line: Box
    value: Box | None = None   # the amount, when it is written on its own and once on the line


@dataclass(frozen=True)
class OpenedPage:
    pdf: bytes
    highlight: str   # HIGHLIGHT_*
    view: str        # what follows « # » in the address of the PDF, for the viewer of the browser


@dataclass(frozen=True)
class _Piece:
    """A piece of text and where it starts, on the base line of the letters."""

    text: str
    x: float
    y: float
    size: float
    placed: bool = True   # False: ``x`` is where something written before it starts

    @property
    def end(self) -> float:
        widths = (DIGIT_WIDTH if c.isdigit() else NARROW_WIDTH if c in _NARROW else LETTER_WIDTH for c in self.text)
        return self.x + self.size * sum(widths)


def _compact(text: str) -> str:
    return re.sub(r"\s+", "", text).casefold()


def _pieces(page: PageObject) -> list[_Piece]:
    """Every horizontal text of the page. Turned texts are left out: they are no line of a table for this module."""
    found: list[_Piece] = []

    def keep(text: str, cm: list[float], tm: list[float], _font: object, size: float) -> None:
        clean = " ".join(text.split())
        a, b = tm[0] * cm[0] + tm[1] * cm[2], tm[0] * cm[1] + tm[1] * cm[3]
        d = tm[2] * cm[1] + tm[3] * cm[3]
        if clean and a > 0 and d > 0 and abs(b) < 0.01 * a:
            x, y = tm[4] * cm[0] + tm[5] * cm[2] + cm[4], tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
            # Unknown place: after several spaces (the « accounting » format of a spreadsheet), or after another text
            # without a move of its own
            follows = bool(found) and (found[-1].x, found[-1].y) == (x, y)
            found.append(_Piece(clean, x, y, abs(size) * d, not follows and len(text) - len(text.lstrip()) < 3))

    page.extract_text(visitor_text=keep)
    return found


def _lines(pieces: list[_Piece]) -> list[list[_Piece]]:
    """The pieces of each line, from left to right."""
    lines: list[list[_Piece]] = []
    for piece in sorted(pieces, key=lambda p: -p.y):
        if lines and abs(lines[-1][0].y - piece.y) <= SAME_LINE * max(lines[-1][0].size, piece.size):
            lines[-1].append(piece)
        else:
            lines.append([piece])
    return [sorted(line, key=lambda p: p.x) for line in lines]


def _is_labelled(line: list[_Piece], label: str) -> bool:
    """The line starts with the whole label: « Total » is not the label of « Total dettes »."""
    text = _compact("".join(piece.text for piece in line))
    return text.startswith(label) and not text[len(label):len(label) + 1].isalpha()


def _amounts(line: list[_Piece], value: float) -> list[tuple[_Piece, _Piece]]:
    """(first, last) piece of each place of the line where this amount is written."""
    found = []
    for first in range(len(line)):
        for last in range(first, min(first + 6, len(line))):   # « 1 588 800 » may be written in several pieces
            text = " ".join(piece.text for piece in line[first:last + 1])
            # « 000 330 000 » is the end of an amount and the next one, not 330 000
            if parse_amount(text) == value and not _LEADING_ZERO.match(text):
                found.append((line[first], line[last]))
    return found


def _box(line: list[_Piece], left: float, right: float) -> Box:
    size, y = max(piece.size for piece in line), line[0].y
    return Box(left - MARGIN * size, y - BELOW * size, right + MARGIN * size, y + ABOVE * size)


def _mark(page: PageObject, label: str, value: float | None) -> Mark | None:
    pieces = _pieces(page)
    lines = [line for line in _lines(pieces) if _is_labelled(line, _compact(label))]
    if len(lines) > 1:   # the same label twice on the page: only the amount can tell
        lines = [line for line in lines if value is not None and _amounts(line, value)]
    if len(lines) != 1:
        return None
    line = lines[0]
    places = _amounts(line, value) if value is not None else []
    known = len(places) == 1 and all(piece.placed for piece in places[0])
    # Where the line ends is not known either when one of its pieces has no known place: up to the end of the longest line
    ends = line if all(piece.placed for piece in line) else pieces
    return Mark(_box(line, line[0].x, max(piece.end for piece in ends)),
                _box(line, places[0][0].x, places[0][1].end) if known else None)


def find_line(data: bytes, page: int, label: str, value: float | None = None) -> Mark | None:
    """Where the line ``label`` is written on the page (1 for the first one), or None."""
    return _mark(PdfReader(io.BytesIO(data)).pages[page - 1], label, value)


def _note(box: Box, color: str) -> Highlight:
    left, bottom, right, top = (FloatObject(round(side, 2)) for side in (box.left, box.bottom, box.right, box.top))
    note = Highlight(rect=(left, bottom, right, top), highlight_color=color,
                     quad_points=ArrayObject([left, top, right, top, left, bottom, right, bottom]))
    note[NameObject("/F")] = NumberObject(AnnotationFlag.READ_ONLY | AnnotationFlag.LOCKED)   # shown, never printed
    return note


def _highlighted(reader: PdfReader, page: int, mark: Mark) -> bytes:
    writer = PdfWriter(clone_from=reader)
    writer.add_annotation(page - 1, _note(mark.line, LINE_COLOR))
    if mark.value is not None:
        writer.add_annotation(page - 1, _note(mark.value, VALUE_COLOR))
    copy = io.BytesIO()
    writer.write(copy)
    return copy.getvalue()


def _view(page: int, line: Box | None, frame: Box | None) -> str:
    """The parameters of the viewers: Chrome reads ``view`` (distance from the top of the page, in 1/96 inch), Firefox
    reads ``zoom`` (distance from the bottom, in points). Each one ignores the other's."""
    start = f"page={page}&navpanes=0"
    if line is None or frame is None:
        return f"{start}&view=FitH&pagemode=none&zoom=page-width"
    top = min(line.top + ROOM_ABOVE, frame.top)
    return f"{start}&view=FitH,{(frame.top - top) * 96 / 72:.0f}&pagemode=none&zoom=page-width,0,{top:.0f}"


def _unpacks_too_much(reader: PdfReader) -> bool:
    """A copy reads every object of the file, and a few KB can hold megabytes of them, compressed."""
    size = 0
    for number in {place[0] for place in reader.xref_objStm.values()}:
        size += len(reader.get_object(number).get_data())
        if size > MAX_UNPACKED_BYTES:
            return True
    return False


def open_at(data: bytes, page: int, label: str, value: float | None = None) -> OpenedPage:
    """The PDF for the screen. ValueError (readable) when the page does not exist."""
    reader = PdfReader(io.BytesIO(data))
    if not 1 <= page <= len(reader.pages):
        raise ValueError(f"La page {page} n'existe pas dans ce PDF.")
    try:
        with _ONE_AT_A_TIME:
            # A protected PDF is shown as it is: its copy would have lost the protection
            mark = None if reader.is_encrypted or _unpacks_too_much(reader) else _mark(reader.pages[page - 1], label, value)
            if mark is not None:
                sides = reader.pages[page - 1].cropbox
                frame = Box(float(sides.left), float(sides.bottom), float(sides.right), float(sides.top))
                return OpenedPage(_highlighted(reader, page, mark), HIGHLIGHT_VALUE if mark.value else HIGHLIGHT_LINE,
                                  _view(page, mark.line, frame))
    except Exception as exc:  # noqa: BLE001 - whatever is odd in this PDF, its page can still be shown
        log.warning("highlight_failed error=%s", type(exc).__name__)
    return OpenedPage(data, HIGHLIGHT_NONE, _view(page, None, None))


__all__ = ["HIGHLIGHT_LINE", "HIGHLIGHT_NONE", "HIGHLIGHT_VALUE", "Box", "Mark", "OpenedPage", "find_line", "open_at"]
