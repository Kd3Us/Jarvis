"""Which pages of a PDF are scans that already hold a text (DAT-10, D58).

A scan is a picture of a page. Some programs add the words they recognized in it (OCR), so that the file can be searched:
nobody sees them, because they are invisible, or painted under the picture. They can be wrong (« 620 000 » for « 820 000 »),
and nothing on the page shows it. Echo refuses these files, and never uses their figures.

A page is refused when pictures cover a good part of it **and** most of its letters cannot be seen. A normal page with a
logo, a background or a watermark keeps its letters in sight, so it passes. A file whose pages are all pictures, with a few
words such as the name of the scanning application, is refused too: there is nothing else to read in it.

**In doubt, the page is accepted**: refusing a good balance sheet would be worse. A picture hides a text only when it is
surely opaque and whole; a page too heavy to be followed, or that cannot be read, is accepted.

Only pypdf is used, on the drawing operations of the page: no picture is decoded.
"""

from __future__ import annotations

import io
import logging
from copy import copy
from dataclasses import dataclass, field
from typing import Any

from pypdf import PdfReader
from pypdf.generic import ContentStream, DictionaryObject, StreamObject

log = logging.getLogger(__name__)

PICTURE_SHARE = 1 / 3       # of the page. A scan covers it whole, or leaves margins; a logo covers much less
MIN_PIXELS = 200_000        # in all on the page, less than an A4 page at 50 dots per inch: nothing to read in it
FEW_LETTERS = 100           # « Numérisé avec … » and a page number, a title on a photo: not an account
COVERS = 50                 # pictures of a page looked at one by one, to know if they hide a text
CLEAR = 0.05                # an ink more transparent than that cannot be read
MAX_OPERATIONS = 200_000    # for a file, and
MAX_CONTENT_BYTES = 4 * 1024 * 1024   # once decompressed: a map, a trap. Beyond, the file is accepted
MAX_DEPTH = 10              # forms inside forms
INVISIBLE = 3               # text rendering mode: neither filled nor outlined. From 4 on, the letters cut what follows

Matrix = tuple[float, float, float, float, float, float]
Box = tuple[float, float, float, float]   # left, bottom, right, top
IDENTITY: Matrix = (1, 0, 0, 1, 0, 0)


class _TooHeavy(Exception):
    """The drawing is too long, or nested too deep, to be followed."""


def _times(first: Matrix, then: Matrix) -> Matrix:
    a, b, c, d, e, f = first
    g, h, i, j, k, l_ = then
    return (a * g + b * i, a * h + b * j, c * g + d * i, c * h + d * j, e * g + f * i + k, e * h + f * j + l_)


def _around(points: list[tuple[float, float]], matrix: Matrix) -> Box:
    """The upright box around ``points``, once moved by ``matrix``."""
    a, b, c, d, e, f = matrix
    across, up = [a * x + c * y + e for x, y in points], [b * x + d * y + f for x, y in points]
    return min(across), min(up), max(across), max(up)


def _corners(box: Box) -> list[tuple[float, float]]:
    left, bottom, right, top = box
    return [(left, bottom), (right, bottom), (right, top), (left, top)]


def _common(one: Box, other: Box) -> Box:
    left, bottom = max(one[0], other[0]), max(one[1], other[1])
    return left, bottom, max(left, min(one[2], other[2])), max(bottom, min(one[3], other[3]))


def _area(box: Box) -> float:
    return (box[2] - box[0]) * (box[3] - box[1])


def _upright(matrix: Matrix) -> bool:
    """Not turned, or by quarters. The small angle of a scan put straight is accepted."""
    a, b, c, d, _e, _f = (abs(value) for value in matrix)
    return max(b, c) <= 0.05 * max(a, d) or max(a, d) <= 0.05 * max(b, c)


@dataclass
class _Pen:
    """The part of the graphics state that says whether something can be seen."""

    clip: Box                  # nothing is painted outside
    matrix: Matrix = IDENTITY
    whole: bool = True         # what is painted fills its box: no other shape cuts it, nothing makes it see-through
    mode: int = 0
    alpha: float = 1.0
    veil: float = 1.0          # the transparency of the groups around
    blended: bool = False      # mixed with what is under
    masked: bool = False       # seen through a mask
    leading: float = 0.0
    two_bytes: bool = False    # for each letter, in the current font

    @property
    def opaque(self) -> bool:
        return self.whole and not self.blended and not self.masked and self.alpha == 1


@dataclass
class _Page:
    box: Box
    share: float = 0.0                                                        # of the page covered by pictures
    # Bytes and number of letters; for the texts that are painted, their place too, in the order they are painted
    texts: list[tuple[float, float, bytes, int]] = field(default_factory=list)
    invisible: list[tuple[bytes, int]] = field(default_factory=list)
    covers: list[tuple[int, Box]] = field(default_factory=list)               # number of texts painted before, place
    shapes: int = 0                                                           # drawn and filled, not rectangles
    masked: bool = False                                                      # something is seen through a drawn mask

    def add_text(self, pen: _Pen, line: Matrix, text: bytes) -> None:
        letters = len(text) // 2 if pen.two_bytes else len(text)
        if pen.mode == INVISIBLE or pen.alpha * pen.veil < CLEAR:
            self.invisible.append((text, letters))
        else:
            place = _times(line, pen.matrix)
            self.texts.append((place[4], place[5], text, letters))

    def add_picture(self, pen: _Pen, opaque: bool) -> None:
        painted = _common(_around(_corners((0, 0, 1, 1)), pen.matrix), pen.clip)   # a picture fills the square of side 1
        if not _area(painted) or pen.alpha * pen.veil < CLEAR:
            return
        self.share += _area(painted) / _area(self.box)
        if opaque and pen.opaque and _upright(pen.matrix) and len(self.covers) < COVERS:
            self.covers.append((len(self.texts), painted))

    def count(self) -> tuple[int, int]:
        """``(letters in sight, letters that nobody sees)``. A text written twice, once in sight, is seen: a browser draws
        the shadow of the letters with a second, transparent, copy of them."""
        seen, hidden = [], list(self.invisible)
        for order, (x, y, text, letters) in enumerate(self.texts):
            under = any(order < before and left <= x <= right and bottom <= y <= top
                        for before, (left, bottom, right, top) in self.covers)
            (hidden if under else seen).append((text, letters))
        in_sight = {text for text, _letters in seen}
        return (sum(letters for _text, letters in seen),
                sum(letters for text, letters in hidden if text not in in_sight))


def _entries(resources: Any, kind: str) -> Any:
    found = resources.get(kind) if resources is not None else None
    return found.get_object() if found is not None else {}


def _pixels(resources: Any, known: set[int]) -> int:
    """The pixels of all the pictures a page can paint, without reading the page."""
    total = 0
    for entry in _entries(resources, "/XObject").values():
        painted = entry.get_object()
        if not isinstance(painted, DictionaryObject) or id(painted) in known:   # missing from the file, or seen
            continue
        known.add(id(painted))
        if painted.get("/Subtype") == "/Image":
            total += int(painted["/Width"]) * int(painted["/Height"])
        elif "/Resources" in painted:
            total += _pixels(painted["/Resources"].get_object(), known)
    return total


def _numbers(values: Any) -> Any:
    return tuple(float(value) for value in values)


def _text(operands: list) -> bytes:
    pieces = operands[-1] if operands and isinstance(operands[-1], list) else operands
    return b"".join(piece if isinstance(piece, bytes) else piece.encode("utf-8", "replace")
                    for piece in pieces if isinstance(piece, (str, bytes)))


class _Reader:
    """Follows the operations of the pages of a file, in the order they are painted."""

    def __init__(self, reader: PdfReader) -> None:
        self.reader = reader
        self.operations_left, self.bytes_left = MAX_OPERATIONS, MAX_CONTENT_BYTES
        self.known: dict[int, tuple[int, list]] = {}   # a form can be painted many times: read once, counted each time

    def _operations(self, content: Any) -> list:
        size, operations = self.known.get(id(content), (0, None))
        if operations is None:
            parts = [part.get_object() for part in content] if isinstance(content, list) else [content]
            size = sum(len(part.get_data()) for part in parts if isinstance(part, StreamObject))
        self.bytes_left -= size
        if self.bytes_left < 0:
            raise _TooHeavy
        if operations is None:
            operations = ContentStream(content, self.reader, "bytes").operations   # as pypdf reads a text
            self.known[id(content)] = size, operations
        return operations

    def look(self, page: _Page, content: Any, resources: Any, pen: _Pen, depth: int = 0) -> None:
        saved: list[_Pen] = []
        line: Matrix = IDENTITY
        path: list[tuple[float, float]] = []
        shapes = 0                                 # in the path
        rectangle = cutting = False                # the path is one rectangle; it will cut what is painted next
        layers: list[bool] = []                    # a layer can be switched off: its pictures hide nothing
        off = 0                                    # how many we are in
        for operands, operator in self._operations(content):
            self.operations_left -= 1
            if self.operations_left < 0:
                raise _TooHeavy
            try:
                if operator == b"q":
                    saved.append(copy(pen))
                elif operator == b"Q":
                    pen = saved.pop() if saved else pen
                elif operator == b"cm":
                    pen.matrix = _times(_numbers(operands[:6]), pen.matrix)
                elif operator == b"gs":
                    self._state(_entries(resources, "/ExtGState")[operands[0]].get_object(), pen)
                    page.masked = page.masked or pen.masked
                elif operator == b"Tf":
                    font = _entries(resources, "/Font")[operands[0]].get_object()
                    pen.two_bytes = font.get("/Subtype") == "/Type0"
                elif operator in (b"m", b"l", b"c", b"v", b"y"):
                    points = _numbers(operands)
                    path += zip(points[::2], points[1::2], strict=True)
                    shapes += operator == b"m"
                    rectangle = False
                elif operator == b"re":
                    x, y, width, height = _numbers(operands[:4])
                    rectangle = not path
                    path += _corners((x, y, x + width, y + height))
                elif operator in (b"W", b"W*"):
                    cutting = True
                elif operator in (b"n", b"f", b"F", b"f*", b"S", b"s", b"B", b"B*", b"b", b"b*"):
                    if cutting and path:
                        pen.clip = _common(pen.clip, _around(path, pen.matrix))
                        pen.whole = pen.whole and rectangle and _upright(pen.matrix)
                    page.shapes += shapes if operator not in (b"n", b"S", b"s") else 0
                    path, shapes, rectangle, cutting = [], 0, False, False
                elif operator in (b"BDC", b"BMC"):
                    layers.append(operands[0] == "/OC")
                    off += layers[-1]
                elif operator == b"EMC":
                    off -= layers.pop()
                elif operator == b"Tr":
                    pen.mode = int(operands[0])
                    pen.whole = pen.whole and pen.mode < 4
                elif operator == b"TL":
                    pen.leading = float(operands[0])
                elif operator == b"BT":
                    line = IDENTITY
                elif operator == b"Tm":
                    line = _numbers(operands[:6])
                elif operator in (b"Td", b"TD"):
                    across, up = _numbers(operands[:2])
                    pen.leading = -up if operator == b"TD" else pen.leading
                    line = _times((1, 0, 0, 1, across, up), line)
                elif operator == b"T*":
                    line = _times((1, 0, 0, 1, 0, -pen.leading), line)
                elif operator in (b"Tj", b"TJ", b"'", b'"'):
                    if operator in (b"'", b'"'):
                        line = _times((1, 0, 0, 1, 0, -pen.leading), line)
                    page.add_text(pen, line, _text(operands))
                elif operator == b"Do":
                    painted = _entries(resources, "/XObject")[operands[0]].get_object()
                    layer = off > 0 or "/OC" in painted
                    if painted.get("/Subtype") == "/Image":
                        page.add_picture(pen, opaque=not (layer or _see_through(painted)))
                    elif painted.get("/Subtype") == "/Form":
                        if depth == MAX_DEPTH:
                            raise _TooHeavy
                        own = painted["/Resources"].get_object() if "/Resources" in painted else resources
                        self.look(page, painted, own, _inside(painted, pen, layer), depth + 1)
            except (KeyError, IndexError, TypeError, ValueError, AttributeError):
                continue   # an operation that means nothing: the others still count

    @staticmethod
    def _state(state: Any, pen: _Pen) -> None:
        if "/ca" in state:
            pen.alpha = float(state["/ca"])
        if "/BM" in state:
            pen.blended = state["/BM"] not in ("/Normal", "/Compatible")
        if "/SMask" in state:
            pen.masked = state["/SMask"] != "/None"


def _see_through(picture: Any) -> bool:
    stencil = picture.get("/ImageMask")
    return any(mask in picture for mask in ("/SMask", "/Mask", "/SMaskInData")) or getattr(stencil, "value", stencil) is True


def _inside(form: Any, pen: _Pen, layer: bool) -> _Pen:
    """The pen at the start of a form. What makes the whole form see-through stays true inside, whatever its own state."""
    inner = copy(pen)
    inner.whole = pen.opaque and not layer
    if "/Group" in form:   # painted apart, then put on the page with the transparency of outside
        inner.veil, inner.alpha, inner.blended, inner.masked = pen.veil * pen.alpha, 1.0, False, False
    if "/Matrix" in form:
        inner.matrix = _times(_numbers(form["/Matrix"]), pen.matrix)
    if "/BBox" in form:
        inner.clip = _common(pen.clip, _around(_corners(_numbers(form["/BBox"])), inner.matrix))
        inner.whole = inner.whole and _upright(inner.matrix)
    return inner


def _is_scan(looker: _Reader, page: Any) -> tuple[bool, bool]:
    """``(its text cannot be seen, it is a picture with a few words)``."""
    resources = page.get("/Resources")
    resources = resources.get_object() if resources is not None else None
    if "/Contents" not in page or _pixels(resources, set()) < MIN_PIXELS:
        return False, False
    box = _around(_corners(_numbers(page.cropbox)), IDENTITY)
    looked = _Page(box)
    looker.look(looked, page["/Contents"].get_object(), resources, _Pen(box))
    seen, hidden = looked.count()
    covered = looked.share >= PICTURE_SHARE
    # A browser can draw the letters as shapes, or through a mask, and write the same text again, transparent. A scan does not
    drawn = looked.masked or looked.shapes > hidden / 2
    unseen = covered and hidden > max(seen, FEW_LETTERS) and not drawn
    return unseen, covered and seen + looked.shapes < FEW_LETTERS and not looked.masked


def scanned_pages(data: bytes) -> list[int]:
    """The numbers of the pages that are scans, in a file to refuse; empty for a file to accept."""
    refused: list[int] = []
    pictures = pages = 0
    try:
        reader = PdfReader(io.BytesIO(data))
        looker = _Reader(reader)
        for number, page in enumerate(reader.pages, start=1):
            pages += 1
            try:
                unseen, picture = _is_scan(looker, page)
            except _TooHeavy:
                log.info("scan_check_stopped page=%d", number)
                break
            except Exception as exc:  # noqa: BLE001 - a page that cannot be checked is accepted, the others are checked
                log.warning("scan_check_failed page=%d error=%s", number, type(exc).__name__)
                continue
            pictures += picture
            if unseen:
                refused.append(number)
    except Exception as exc:  # noqa: BLE001 - its text could be read: it is not refused because of this check
        log.warning("scan_check_failed error=%s", type(exc).__name__)
        return []
    return list(range(1, pages + 1)) if pages and pictures == len(reader.pages) else refused
