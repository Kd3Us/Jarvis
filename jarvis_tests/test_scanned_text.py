"""DAT-10 (D58): a scan that already holds a text is refused when it is uploaded, a normal PDF with pictures is not.

Decision of the project lead, 2026-12-28. The text of a scan was written by a reading program (OCR): nobody sees it on the
page, and it can hold « 620 000 » for « 820 000 ». Written before the implementation (D13).
"""

from __future__ import annotations

import importlib
import io
import logging
import time
from pathlib import Path

import pytest
from agents.documents import DocumentError, load_document
from analysis_view import check_upload
from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject,
    BooleanObject,
    DictionaryObject,
    IndirectObject,
    NameObject,
    NullObject,
    NumberObject,
)
from scan_pdfs import FULL_PAGE, LINES, Page, make_pdf
from test_api import (
    CountingFactory,
    client_for,
    error_code,
    no_real_client,  # noqa: F401 - autouse fixture: no Groq client, no .env
    upload,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).parent / "fixtures"
# A page of data/bilan.pdf printed at 100 dots per inch, then read by Tesseract 5.3.4 (« bilan » in French)
REAL_SCAN = FIXTURES / "scan_tesseract.pdf"
A_QUARTER = [(0, 842 * n / 4, 595, 842 * (n + 1) / 4) for n in range(4)]


@pytest.fixture
def scans():
    """The module, imported here so that each test fails on its own while it is missing."""
    return importlib.import_module("tools.scanned_pdf")


def strips(count: int = 40) -> Page:
    """Many scanners cut the page into strips."""
    page = Page()
    for number in range(count):
        page.picture((0, 842 * number / count, 595, 842 * (number + 1) / count), pixels=(1654, 60))
    return page


def damaged(page: Page, damage) -> bytes:
    """The file of ``page``, changed by ``damage(page of pypdf, writer)``."""
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(make_pdf(page))))
    damage(writer.pages[0], writer)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


# --- refused ------------------------------------------------------------------------------------------

SCANS = {
    "invisible text over the picture (Tesseract)": Page().picture().text(LINES, mode=3),
    "invisible text under the picture": Page().text(LINES, mode=3).picture(),
    "ordinary text hidden under the picture": Page().text(LINES).picture(),
    "transparent text": Page().picture().text(LINES, alpha=0),
    "picture in strips": strips().text(LINES, mode=3),
    "ordinary text hidden under four pictures": Page().text(LINES).picture(A_QUARTER[0]).picture(A_QUARTER[1])
    .picture(A_QUARTER[2]).picture(A_QUARTER[3]),
    "with white margins": Page().picture((60, 84, 535, 758)).text(LINES, mode=3),
    "in a landscape page": Page((842, 595)).picture((0, 0, 842, 595), pixels=(2339, 1654)).text(LINES, mode=3, at=(40, 560)),
    "everything in a form": Page().group(Page().picture().text(LINES, mode=3)),
    "with a printed page number": Page().picture().text(LINES, mode=3).text(["Page 1 / 1"], at=(280, 20)),
    "through a window as large as the page": Page().text(LINES).picture(cut=b"0 0 595 842 re"),
    "invisible text, with two bytes for each letter": Page().picture().text(LINES, mode=3, wide=True),
    "almost transparent text": Page().picture().text(LINES, alpha=0.001),
    "text in a transparent form": Page().picture().group(Page().text(LINES, alpha=1), alpha=0),
    "ordinary text hidden under the picture, after a closed layer": Page().text(LINES).raw(b"/OC /Layer BDC EMC").picture(),
    "ordinary text under a picture put a quarter turn": Page().text(LINES).raw(b"q 0 1 -1 0 595 0 cm").picture((0, 0, 842, 595))
    .raw(b"Q"),
    "ordinary text under a form that says it is twice as large": Page().text(LINES)
    .group(Page((298, 421)).picture((0, 0, 298, 421)), scale=2),
    "a picture that says it is not a stencil": Page().text(LINES).picture(ImageMask=BooleanObject(False)),
    "two layers (background and letters)": Page().picture(pixels=(827, 1170)).picture(soft_mask=True).text(LINES, mode=3),
}


@pytest.mark.parametrize("page", SCANS.values(), ids=SCANS.keys())
def test_a_scan_that_holds_a_text_is_refused(scans, page):
    data = make_pdf(page)
    assert scans.scanned_pages(data) == [1]
    with pytest.raises(DocumentError) as refused:
        load_document("bilan.pdf", data)
    assert "scanné" in str(refused.value)


def test_a_real_scan_read_by_tesseract_is_refused(scans):
    assert scans.scanned_pages(REAL_SCAN.read_bytes()) == [1]


def test_pages_that_are_pictures_with_the_name_of_the_application_are_refused(scans):
    """The free scanning applications write their name on each page: it is the only text of the file."""
    page = Page().picture().text(["Numérisé avec une application gratuite"], at=(200, 12))
    assert scans.scanned_pages(make_pdf(page, page, page)) == [1, 2, 3]


def test_a_scan_whose_page_box_is_written_upside_down_is_refused(scans):
    def upside_down(found, _writer):
        found[NameObject("/MediaBox")] = ArrayObject([NumberObject(side) for side in (0, 842, 595, 0)])

    assert scans.scanned_pages(damaged(Page().picture().text(LINES, mode=3), upside_down)) == [1]


def test_one_scanned_page_among_the_others_is_enough_and_is_named(scans):
    normal, scanned = Page().text(LINES), Page().picture().text(LINES, mode=3)
    data = make_pdf(normal, scanned, normal, scanned)
    assert scans.scanned_pages(data) == [2, 4]
    with pytest.raises(DocumentError, match="pages 2 et 4"):
        load_document("bilan.pdf", data)


# --- accepted -----------------------------------------------------------------------------------------

LOGO = (40, 780, 160, 825)
BELOW = {"at": (40, 740)}
NORMAL = {
    "no picture": Page().text(LINES),
    "a logo": Page().picture(LOGO, pixels=(400, 150)).text(LINES, **BELOW),
    "a logo in very high resolution": Page().picture(LOGO, pixels=(3000, 1125)).text(LINES, **BELOW),
    "a full-page background, under the text": Page().picture().text(LINES),
    "a full-page background in a form": Page().group(Page().picture()).text(LINES),
    "a watermark over the text, with a soft mask": Page().text(LINES).picture(soft_mask=True),
    "a watermark over the text, almost transparent": Page().text(LINES).picture(alpha=0.15),
    "a stamp over the text, that darkens it": Page().text(LINES).picture(blend="Multiply"),
    "a big chart painted last, beside the text": Page().text(LINES).picture((0, 0, 595, 430)),
    "a logo cut out of a large picture": Page().text(LINES).picture(cut=b"400 780 85 57 re"),
    "a logo cut out by a drawn shape": Page().text(LINES).picture(cut=b"400 700 m 595 0 l 0 0 l h"),
    "a header and a footer cut out of one picture": Page().text(LINES).picture(cut=b"0 0 595 60 re 0 810 595 32 re"),
    "a large stamp put at an angle": Page().text(LINES).raw(b"q 0.7 0.7 -0.7 0.7 300 0 cm").picture((0, 0, 500, 500)).raw(b"Q"),
    "a logo that is a part of a form": Page().text(LINES).group(Page().picture(), box=(400, 780, 485, 837)),
    "a logo cut out by letters": Page().text(LINES).raw(b"q BT 7 Tr /F1 40 Tf 40 800 Td (SOCIETE) Tj ET").picture().raw(b"Q"),
    "a watermark made transparent from outside": Page().text(LINES).group(Page().picture(alpha=1), alpha=0.15),
    "a stamp that darkens the text, from outside": Page().text(LINES).group(Page().picture(blend="Normal"), blend="Multiply"),
    "a picture that fades out": Page().text(LINES).group(Page().picture(), mask=True),
    "a picture in a layer that can be switched off": Page().text(LINES).raw(b"/OC /Layer BDC").picture().raw(b"EMC"),
    "a picture that is itself such a layer": Page().text(LINES).picture(OC=DictionaryObject({NameObject("/Type"): NameObject("/OCG")})),
    "a picture with one transparent colour": Page().text(LINES).picture(Mask=ArrayObject([NumberObject(200), NumberObject(255)])),
    "a picture that holds its own transparency (JPEG 2000)": Page().text(LINES).picture(SMaskInData=NumberObject(1)),
    "a stencil over the text": Page().text(LINES).picture(ImageMask=BooleanObject(True)),
    "a shadow under the letters (Chrome)": Page().picture().text(LINES, alpha=0).text(LINES, alpha=0).text(LINES),
    "letters drawn as shapes, with a transparent copy (Chrome)": Page().picture().text(LINES, alpha=0)
    .raw(b"0 0 m 5 9 l 9 0 l h f\n" * 900),
    "the same copy, with two bytes for each letter (Chrome)": Page().picture().text(LINES, alpha=0, wide=True).text(LINES),
    "letters that are a mask over a colour, with a transparent copy (Chrome)": Page().picture().text(LINES, alpha=0)
    .group(Page().picture(), mask=True),
    "a title cut in a photo": Page().picture().text(["Comptes annuels"], mode=7, at=(200, 420)).text(LINES),
    "a background and a hidden reference": Page().picture().text(LINES).text(["GED-2025-000042"], mode=3, at=(10, 5)),
    "letters filled and outlined": Page().picture().text(LINES, mode=2),
    "a long hidden text, but no picture of the page": Page().picture(LOGO, pixels=(3000, 1125)).text(LINES[:3], **BELOW)
    .text(LINES, mode=3, at=(40, 600)),
}


@pytest.mark.parametrize("page", NORMAL.values(), ids=NORMAL.keys())
def test_a_normal_pdf_with_pictures_is_accepted(scans, page):
    data = make_pdf(page)
    assert scans.scanned_pages(data) == []
    assert "Ligne 24 du bilan" in load_document("bilan.pdf", data).parts[0]


@pytest.mark.parametrize("mode", [0, 3], ids=["a title", "a hidden reference"])
def test_a_cover_page_that_is_a_photo_is_accepted(scans, mode):
    cover = Page().picture().text(["Comptes annuels 2025"], mode=mode, at=(200, 420))
    assert scans.scanned_pages(make_pdf(cover, Page().text(LINES))) == []


@pytest.mark.parametrize("path", [ROOT / "data" / "bilan.pdf", *sorted((FIXTURES / "layouts").glob("*.pdf"))],
                         ids=lambda path: path.name)
def test_the_pdfs_of_the_project_are_accepted(scans, path):
    assert scans.scanned_pages(path.read_bytes()) == []


def test_a_pdf_without_picture_is_not_read_a_second_time(scans, monkeypatch):
    """Almost every balance sheet: the check costs nothing."""
    read = []
    monkeypatch.setattr(scans, "ContentStream", lambda *_args: read.append(1))
    with_logo = Page().picture(LOGO, pixels=(400, 300)).text(LINES, **BELOW)

    def under_two_names(found, _writer):
        pictures = found["/Resources"]["/XObject"]
        pictures[NameObject("/Same")] = pictures.raw_get("/Im1")

    for data in (make_pdf(Page().text(LINES)), make_pdf(with_logo), damaged(with_logo, under_two_names)):
        assert scans.scanned_pages(data) == [] and not read


# --- the message --------------------------------------------------------------------------------------


@pytest.mark.parametrize(("pages", "words", "remedy"), [
    (make_pdf(Page().picture().text(LINES, mode=3)), "ce document est scanné", "expert-comptable."),
    (make_pdf(Page().text(LINES), Page().picture().text(LINES, mode=3)), "la page 2 est scannée",
     "expert-comptable, ou le même fichier sans cette page."),
    (make_pdf(Page().text(LINES), *[Page().picture().text(LINES, mode=3)] * 3), "les pages 2, 3 et 4 sont scannées",
     "expert-comptable, ou le même fichier sans ces pages."),
], ids=["all", "one", "several"])
def test_the_message_says_which_pages_why_and_what_to_do(pages, words, remedy):
    documents, problem = check_upload("bilan 2025.pdf", pages)
    assert documents is None
    assert problem.startswith("Fichier « bilan 2025.pdf » : ") and words in problem
    assert "peut se tromper" in problem                    # why
    assert "logiciel de comptabilité" in problem           # what to do
    assert problem.endswith(remedy)


def test_the_screen_refuses_it_before_any_model():
    factory = CountingFactory()
    client = client_for(factory=factory)
    response = upload(client, data=make_pdf(Page().picture().text(LINES, mode=3)), name="scan.pdf")
    assert (response.status_code, error_code(response)) == (400, "document_refuse")
    assert "scanné" in response.json()["error"]["message"]
    assert factory.calls == 0
    assert client.get("/api/analysis").json()["status"] == "vide"


# --- strange files ------------------------------------------------------------------------------------


@pytest.mark.parametrize("operations", [
    b"q q q Q Q Q Q Q Q", b"/Nothing Do", b"/Nothing gs", b"1 0 0 cm", b"(x) Tr", b"BT /F1 9 Tf (a) Tj", b"Tj TJ ' \" T* Td Tm",
    b"BT [(a) -200 (b) 3 [(c)]] TJ ET", b"0 0 0 0 0 0 cm /Im1 Do", b"\xff\x00[<<", b"EMC EMC W n re m l 1 c",
], ids=repr)
def test_a_strange_page_never_stops_the_upload(scans, operations):
    data = make_pdf(Page().picture().text(LINES).raw(operations))
    assert scans.scanned_pages(data) == []


def test_a_check_that_fails_accepts_the_file_and_says_so_in_the_logs(scans, monkeypatch, caplog):
    def broken(*_args):
        raise RecursionError("raw text")

    monkeypatch.setattr(scans, "ContentStream", broken)
    caplog.set_level(logging.INFO)
    assert scans.scanned_pages(make_pdf(Page().picture().text(LINES, mode=3))) == []
    assert "scan_check_failed page=1 error=RecursionError" in caplog.text and "raw text" not in caplog.text


def test_a_page_that_cannot_be_checked_does_not_hide_the_scan_beside_it(scans, monkeypatch):
    real, seen = scans._is_scan, []

    def broken_first(looker, page):
        seen.append(page)
        if len(seen) == 1:
            raise RuntimeError
        return real(looker, page)

    monkeypatch.setattr(scans, "_is_scan", broken_first)
    assert scans.scanned_pages(make_pdf(Page().text(LINES), Page().picture().text(LINES, mode=3))) == [2]


@pytest.mark.parametrize("drawing", [b"0 0 m 1 1 l S\n" * 70_000, b"[" + b"0 " * 2_200_000 + b"] 0 d"],
                         ids=["many operations", "many bytes"])
def test_a_page_too_long_to_follow_is_accepted(scans, caplog, drawing):
    """A map or a plan drawn over a background, before the text: what was seen until then would look like a scan."""
    caplog.set_level(logging.INFO)
    assert scans.scanned_pages(make_pdf(Page().picture().raw(drawing).text(LINES))) == []
    assert "scan_check_stopped page=1" in caplog.text


@pytest.mark.parametrize("missing", [lambda writer: IndirectObject(9999, 0, writer), lambda _writer: NullObject()], ids=["lost", "null"])
def test_a_scan_with_a_missing_piece_is_still_refused(scans, missing):
    """A picture or a part of the page that the file names but does not hold: the page is still what it was."""
    page = Page().picture().picture(LOGO, pixels=(400, 150)).text(LINES, mode=3)

    def picture(found, writer):
        found["/Resources"]["/XObject"][NameObject("/Im2")] = missing(writer)

    def contents(found, writer):
        found[NameObject("/Contents")] = ArrayObject([found.raw_get("/Contents"), missing(writer)])

    assert scans.scanned_pages(damaged(page, picture)) == [1]
    assert scans.scanned_pages(damaged(page, contents)) == [1]


def test_forms_nested_too_deep_are_accepted(scans):
    """What is inside is not looked at: the text could be in sight."""
    page = Page().text(LINES)
    for _ in range(12):
        page = Page().group(page)
    assert scans.scanned_pages(make_pdf(Page().picture().group(page))) == []


def test_many_layers_and_many_pictures_do_not_block_echo(scans):
    data = make_pdf(Page().text(LINES).raw(b"/A BMC\n" * 60_000).picture().raw(b"/Im1 Do\n" * 60_000))
    started = time.perf_counter()
    assert scans.scanned_pages(data) == [1]
    assert time.perf_counter() - started < 10


def test_a_form_painted_many_times_is_read_once_and_counts_each_time(scans, monkeypatch, caplog):
    """A file of 10 KB could block Echo for hours."""
    caplog.set_level(logging.INFO)
    real, read = scans.ContentStream, []
    monkeypatch.setattr(scans, "ContentStream", lambda *args: read.append(1) or real(*args))
    page = Page().picture().text(LINES).group(Page().raw(b"[" + b"0 " * 50_000 + b"] 0 d"))
    page.raw(b"/Fm1 Do\n" * 500)
    assert scans.scanned_pages(make_pdf(page)) == []
    assert len(read) == 2
    assert "scan_check_stopped page=1" in caplog.text


def test_forms_that_call_each_other_many_times_do_not_block_echo(scans):
    inner = Page().raw(b"0 0 m\n" * 50)
    for _ in range(7):
        outer = Page().group(inner)
        outer.raw(b"/Fm1 Do\n" * 9)
        inner = outer
    data = make_pdf(Page().picture().text(LINES).group(inner))   # 10 million times the first one
    started = time.perf_counter()
    assert scans.scanned_pages(data) == []
    assert time.perf_counter() - started < 5


def test_page_and_text_sizes_are_the_expected_ones():
    assert FULL_PAGE == (0, 0, 595, 842) and len("".join(LINES)) > 500   # else the cases above prove nothing
