"""PDFs with pictures, built in memory with pypdf, for the scans of DAT-10. A helper module, not a test file.

A page is a list of operations, painted in this order, as in a real file: what comes later is on top.
"""

from __future__ import annotations

import io
import zlib

from pypdf import PdfWriter
from pypdf.generic import (
    ArrayObject,
    DictionaryObject,
    FloatObject,
    NameObject,
    NumberObject,
    PdfObject,
    StreamObject,
)

A4 = (595, 842)
FULL_PAGE = (0, 0, *A4)
LINES = ["Bilan au 31/12/2025"] + [f"Ligne {n} du bilan  {n} 250 000  {n} 100 000" for n in range(1, 25)]


def _name(text: str) -> NameObject:
    return NameObject(f"/{text}")


def _stream(data: bytes, entries: dict) -> StreamObject:
    stream = StreamObject()
    stream.set_data(zlib.compress(data, 9))
    stream.update({_name("Filter"): _name("FlateDecode"), **entries})
    return stream


class Page:
    """``Page().picture(...).text(...)``: each call paints over the previous ones."""

    def __init__(self, size: tuple[int, int] = A4) -> None:
        self.size = size
        self.operations: list[bytes] = []
        self.pictures: dict[str, dict] = {}
        self.states: dict[str, dict] = {}
        self.forms: dict[str, Page] = {}
        self.box: tuple[int, int, int, int] = (0, 0, *size)   # when it is a form
        self.apart = False
        self.scale = 1

    def text(self, lines: list[str], mode: int = 0, alpha: float | None = None, at: tuple[int, int] = (40, 790),
             step: int = 14, wide: bool = False) -> Page:
        """``mode`` 0: seen, 3: invisible. ``alpha`` 0: transparent. ``wide``: a font with two bytes for each letter."""
        if wide:
            shown = [f"<{line.encode('utf-16-be').hex()}> Tj T*".encode() for line in lines]
        else:
            shown = [b"(" + line.replace("(", "\\(").replace(")", "\\)").encode("cp1252") + b") Tj T*" for line in lines]
        state = b"" if alpha is None else f"/{self._state(ca=alpha)} gs ".encode()
        font = "F2" if wide else "F1"
        self.operations.append(b"q " + state + f"BT {mode} Tr /{font} 9 Tf {step} TL {at[0]} {at[1]} Td ".encode()
                               + b"\n".join(shown) + b" ET Q")
        return self

    def picture(self, box: tuple[float, float, float, float] = FULL_PAGE, pixels: tuple[int, int] = (1654, 2339),
                alpha: float | None = None, blend: str | None = None, soft_mask: bool = False, cut: bytes = b"",
                **entries: PdfObject) -> Page:
        """A grey picture, ``box`` = left, bottom, right, top. ``cut``: a path, the only place where the picture is seen.
        ``entries`` go into the object of the picture as they are."""
        name = f"Im{len(self.pictures) + 1}"
        self.pictures[name] = {"pixels": pixels, "soft_mask": soft_mask, "entries": entries}
        state = b"" if alpha is None and blend is None else f"/{self._state(ca=alpha, blend=blend)} gs ".encode()
        state += cut + b" W n " if cut else b""
        left, bottom, right, top = box
        self.operations.append(b"q " + state + f"{right - left} 0 0 {top - bottom} {left} {bottom} cm /{name} Do Q".encode())
        return self

    def group(self, inner: Page, alpha: float | None = None, blend: str | None = None, mask: bool = False,
              box: tuple[int, int, int, int] | None = None, scale: int = 1) -> Page:
        """``inner`` in a form, as many programs do for a background or a whole page. With ``alpha``, ``blend`` or ``mask``,
        the form is seen through as a whole, whatever its content says. ``scale``: the form says that it is drawn larger."""
        name = f"Fm{len(self.forms) + 1}"
        self.forms[name] = inner
        inner.box, inner.scale = box or (0, 0, *inner.size), scale
        through = alpha is not None or blend is not None or mask
        inner.apart = through
        state = f"/{self._state(ca=alpha, blend=blend, mask=mask)} gs ".encode() if through else b""
        self.operations.append(b"q " + state + f"/{name} Do Q".encode())
        return self

    def raw(self, operations: bytes) -> Page:
        self.operations.append(operations)
        return self

    def _state(self, ca: float | None = None, blend: str | None = None, mask: bool = False) -> str:
        name = f"Gs{len(self.states) + 1}"
        self.states[name] = {"ca": ca, "blend": blend, "mask": mask}
        return name


def _picture_object(writer: PdfWriter, spec: dict):
    width, height = spec["pixels"]
    entries = {_name("Type"): _name("XObject"), _name("Subtype"): _name("Image"), _name("Width"): NumberObject(width),
               _name("Height"): NumberObject(height), _name("BitsPerComponent"): NumberObject(8),
               _name("ColorSpace"): _name("DeviceGray")}
    entries.update({_name(name): value for name, value in spec["entries"].items()})
    if spec["soft_mask"]:
        entries[_name("SMask")] = _picture_object(writer, {"pixels": spec["pixels"], "soft_mask": False, "entries": {}})
    return writer._add_object(_stream(b"\xdd" * (width * height), entries))


def _form(writer: PdfWriter, inner: Page):
    entries = {_name("Type"): _name("XObject"), _name("Subtype"): _name("Form"), _name("Resources"): _resources(writer, inner),
               _name("BBox"): ArrayObject([NumberObject(side) for side in inner.box])}
    if inner.scale != 1:
        entries[_name("Matrix")] = ArrayObject([NumberObject(side) for side in (inner.scale, 0, 0, inner.scale, 0, 0)])
    if inner.apart:
        entries[_name("Group")] = DictionaryObject({_name("S"): _name("Transparency")})
    return writer._add_object(_stream(b"\n".join(inner.operations), entries))


def _resources(writer: PdfWriter, page: Page) -> DictionaryObject:
    font = DictionaryObject({_name("Type"): _name("Font"), _name("Subtype"): _name("Type1"),
                             _name("BaseFont"): _name("Helvetica"), _name("Encoding"): _name("WinAnsiEncoding")})
    letters = DictionaryObject({_name("Type"): _name("Font"), _name("Subtype"): _name("CIDFontType2"),
                                _name("BaseFont"): _name("Helvetica")})
    wide = DictionaryObject({_name("Type"): _name("Font"), _name("Subtype"): _name("Type0"), _name("BaseFont"): _name("Helvetica"),
                             _name("Encoding"): _name("Identity-H"), _name("DescendantFonts"): ArrayObject([letters])})
    states = DictionaryObject()
    for name, spec in page.states.items():
        state = DictionaryObject()
        if spec["ca"] is not None:
            state[_name("ca")] = FloatObject(spec["ca"])
        if spec["blend"] is not None:
            state[_name("BM")] = _name(spec["blend"])
        if spec["mask"]:
            state[_name("SMask")] = DictionaryObject({_name("S"): _name("Luminosity"), _name("G"): _form(writer, Page())})
        states[_name(name)] = state
    objects = DictionaryObject({_name(name): _picture_object(writer, spec) for name, spec in page.pictures.items()})
    for name, inner in page.forms.items():
        objects[_name(name)] = _form(writer, inner)
    return DictionaryObject({_name("Font"): DictionaryObject({_name("F1"): font, _name("F2"): wide}), _name("ExtGState"): states,
                             _name("XObject"): objects})


def make_pdf(*pages: Page) -> bytes:
    writer = PdfWriter()
    for page in pages:
        added = writer.add_blank_page(*page.size)
        added[_name("Resources")] = _resources(writer, page)
        added[_name("Contents")] = writer._add_object(_stream(b"\n".join(page.operations), {}))
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()
