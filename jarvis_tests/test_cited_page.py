"""UX-04: the PDF opened at the page a figure comes from, with its line highlighted.

The expected positions are read in the drawing instructions of the demo PDF (backend/make_bilan_pdf.py), not with the
code that is tested. Written before the implementation (D13).
"""

from __future__ import annotations

import copy
import io
import json
import logging
import re
import time
import zlib
from concurrent.futures import ThreadPoolExecutor

import make_bilan_pdf as demo
import pytest
from extraction_fakes import MappingLLM, demo_fields
from fastapi.testclient import TestClient
from pypdf import PdfReader, PdfWriter
from pypdf.constants import AnnotationFlag
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from services import cited_page
from services.cited_page import (
    HIGHLIGHT_LINE,
    HIGHLIGHT_NONE,
    HIGHLIGHT_VALUE,
    find_line,
    open_at,
)
from test_api import BASE_URL, ECHO, client_for, error_code, no_real_client, post  # noqa: F401 - autouse fixture
from test_end_to_end_integration import SAMPLE, analysed, client_with, v2

URL = "/api/analysis/document"
_DRAWN = re.compile(rb"BT /F(\d) ([\d.]+) Tf ([\d.]+) ([\d.]+) Td \((.*)\) Tj ET\n")


def drawn(page: int) -> list[tuple[float, float, str]]:
    """(x, y, text) of everything written on a page of the demo PDF."""
    return [(float(x), float(y), raw.decode("cp1252").replace("\\(", "(").replace("\\)", ")"))
            for _font, _size, x, y, raw in _DRAWN.findall(demo._pages()[page - 1])]


def rows() -> list[tuple[int, demo.Row]]:
    return [(page, row) for page, section in ((1, demo.ACTIF), (1, demo.PASSIF), (2, demo.RESULTAT)) for row in section]


def pdf(content: str, rotate: int = 0) -> bytes:
    """One A4 page with these drawing instructions, font /F1 = Helvetica."""
    writer = PdfWriter()
    page = writer.add_blank_page(595, 842)
    stream = DecodedStreamObject()
    stream.set_data(content.encode("cp1252"))
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica"),
                             NameObject("/Encoding"): NameObject("/WinAnsiEncoding")})
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})})
    page[NameObject("/Contents")] = writer._add_object(stream)
    if rotate:
        page.rotate(rotate)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def put(x: float, y: float, text: str, size: float = 9) -> str:
    return f"BT /F1 {size} Tf {x} {y} Td ({text}) Tj ET\n"


# --- 1. the line ----------------------------------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize("page, row", rows(), ids=lambda value: getattr(value, "label", None))
def test_every_line_of_the_demo_balance_sheet_is_found_where_it_is_drawn(page, row):
    texts = drawn(page)
    y = next(y for _x, y, text in texts if text == row.label)
    others = {other for _x, other, _text in texts if other != y}
    for value, right in ((row.n, demo.N_RIGHT), (row.n1, demo.N1_RIGHT)):
        mark = find_line(SAMPLE, page, row.label, value)
        assert mark is not None
        assert mark.line.bottom < y < mark.line.top
        assert not any(mark.line.bottom < other < mark.line.top for other in others)      # one line, not its neighbours
        assert mark.line.left < demo.LEFT and mark.line.right > demo.N1_RIGHT
        if row.n == row.n1:
            assert mark.value is None      # the same amount twice on the line: which one is not guessed
            continue
        left = next(x for x, other, text in texts if other == y and text == demo.amount(value))
        assert mark.value.left == pytest.approx(left, abs=3) and mark.value.right == pytest.approx(right, abs=3)


@pytest.mark.unit
def test_without_the_amount_the_line_only():
    mark = find_line(SAMPLE, 1, "Créances clients")
    assert mark is not None and mark.value is None


@pytest.mark.unit
@pytest.mark.parametrize("page, label", [(1, "Créances"), (1, "Total"), (2, "Créances clients"), (1, "1 588 800"), (1, " "),
                                         (1, "Trésorerie nette")])
def test_a_line_that_is_not_on_the_page_is_not_guessed(page, label):
    """« Créances » is only the beginning of a label, « Total » of three of them."""
    assert find_line(SAMPLE, page, label, 1_588_800) is None


@pytest.mark.unit
def test_a_label_in_the_middle_of_a_line_is_not_the_label_of_this_line():
    page = pdf(put(50, 700, "CA 10") + put(120, 700, "Net") + put(300, 700, "1 200"))
    assert find_line(page, 1, "Net", 1_200) is None


@pytest.mark.unit
def test_two_lines_with_the_same_label_are_told_apart_by_the_amount_or_not_at_all():
    page = pdf(put(50, 700, "Divers") + put(300, 700, "1 200") + put(50, 600, "Divers") + put(300, 600, "3 400"))
    assert find_line(page, 1, "Divers") is None
    assert find_line(page, 1, "Divers", 9_999) is None
    assert find_line(page, 1, "Divers", 3_400).line.bottom < 600 < find_line(page, 1, "Divers", 3_400).line.top
    same = pdf(put(50, 700, "Divers") + put(300, 700, "1 200") + put(50, 600, "Divers") + put(300, 600, "1 200"))
    assert find_line(same, 1, "Divers", 1_200) is None


@pytest.mark.unit
@pytest.mark.parametrize("content", [
    # each word alone, not in reading order, on a baseline that is not quite the same
    put(330, 700.4, "800") + put(50, 700, "Créances") + put(300, 700, "1") + put(310, 700, "588") + put(100, 700.2, "clients"),
    # the size is in the matrix, like many accounting programs do
    "BT /F1 1 Tf 9 0 0 9 50 700 Tm (Créances clients) Tj ET\nBT /F1 1 Tf 9 0 0 9 300 700 Tm (1 588 800) Tj ET\n",
    # axes from the top of the page, like the printer of Chrome
    ("q .75 0 0 -.75 0 842 cm BT /F1 12 Tf 1 0 0 -1 66.667 189.333 Tm (Créances clients) Tj ET "
     "BT /F1 12 Tf 1 0 0 -1 400 189.333 Tm (1 588 800) Tj ET Q\n"),
], ids=["words", "matrix", "axes"])
def test_the_ways_other_programs_write_a_table(content):
    mark = find_line(pdf(content), 1, "Créances clients", 1_588_800)
    assert mark.line.bottom < 700 < mark.line.top and mark.line.top - mark.line.bottom < 14
    assert mark.value.left == pytest.approx(300, abs=3) and 335 < mark.value.right < 350


@pytest.mark.unit
def test_a_line_written_in_one_piece_is_highlighted_as_a_whole():
    mark = find_line(pdf(put(50, 700, "Créances clients     1 588 800     669 800")), 1, "Créances clients", 1_588_800)
    assert mark is not None and mark.value is None


@pytest.mark.unit
@pytest.mark.parametrize("printed, value", [("\\(23 000\\)", -23_000), ("-23 000", -23_000), ("1 588 800,50", 1_588_800.5)])
def test_the_amounts_as_the_extraction_reads_them(printed, value):
    assert find_line(pdf(put(50, 700, "Résultat financier") + put(300, 700, printed)), 1, "Résultat financier", value).value


@pytest.mark.unit
def test_a_raised_note_number_is_on_its_line():
    content = put(50, 700, "Créances clients") + put(120, 704, "\\(1\\)", 6) + put(300, 700, "1 588 800")
    mark = find_line(pdf(content + put(50, 686, "Autres créances") + put(300, 686, "45 000")), 1, "Créances clients (1)", 1_588_800)
    assert mark is not None and mark.value is not None


@pytest.mark.unit
@pytest.mark.parametrize("content", [
    # the « accounting » format of a spreadsheet, exported by LibreOffice: spaces, then the amount
    put(50, 700, "Créances clients") + put(250, 700, " " * 20 + "1 588 800"),
    # the amount follows the label in the same text, in another size or font
    "BT /F1 9 Tf 50 700 Td (Créances clients          ) Tj /F1 10 Tf (1 588 800) Tj ET\n",
], ids=["spaces", "same text"])
def test_an_amount_whose_place_is_not_known_is_not_highlighted(content):
    header = put(400, 750, "N (2025)")
    mark = find_line(pdf(header + content), 1, "Créances clients", 1_588_800)
    assert mark is not None and mark.value is None
    assert mark.line.right > 430      # up to the end of the longest line: the amounts are under the highlight


@pytest.mark.unit
def test_the_end_of_an_amount_is_not_the_beginning_of_the_next_one():
    """« 310 | 000 | 330 | 000 »: « 000 330 000 » reads 330 000 too, over the two columns."""
    line = "".join(put(x, 700, text) for x, text in ((50, "Stocks"), (300, "310"), (317, "000"), (400, "330"), (417, "000")))
    assert find_line(pdf(line), 1, "Stocks", 330_000).value.left == pytest.approx(400, abs=3)
    glued = "".join(put(x, 700, text) for x, text in ((50, "Stocks 310"), (317, "000 330"), (417, "000")))
    assert find_line(pdf(glued), 1, "Stocks", 330_000).value is None


@pytest.mark.unit
def test_a_text_that_is_turned_is_not_highlighted():
    turned = "BT /F1 9 Tf 0 1 -1 0 300 50 Tm (Créances clients) Tj ET\nBT /F1 9 Tf 0 1 -1 0 300 400 Tm (1 588 800) Tj ET\n"
    assert find_line(pdf(turned, rotate=90), 1, "Créances clients", 1_588_800) is None


# --- 2. the copy ----------------------------------------------------------------------------------------------------


def notes_of(data: bytes) -> list[list]:
    return [[note.get_object() for note in page.get("/Annots") or []] for page in PdfReader(io.BytesIO(data)).pages]


@pytest.mark.unit
def test_the_copy_is_the_same_document_with_two_highlights():
    opened = open_at(SAMPLE, 1, "Créances clients", 1_588_800)
    assert opened.highlight == HIGHLIGHT_VALUE and opened.pdf != SAMPLE
    first, second = notes_of(opened.pdf)
    assert [note["/Subtype"] for note in first] == ["/Highlight", "/Highlight"] and second == []
    mark = find_line(SAMPLE, 1, "Créances clients", 1_588_800)
    for note, box in zip(first, (mark.line, mark.value), strict=True):
        assert [float(v) for v in note["/Rect"]] == pytest.approx([box.left, box.bottom, box.right, box.top], abs=0.1)
    texts = [[page.extract_text() for page in PdfReader(io.BytesIO(data)).pages] for data in (SAMPLE, opened.pdf)]
    assert texts[0] == texts[1]
    # Read only, and never printed: on paper the document is the one of the user
    assert {note["/F"] for note in first} == {AnnotationFlag.READ_ONLY | AnnotationFlag.LOCKED}


@pytest.mark.unit
def test_the_line_only_then_the_page_only():
    assert open_at(SAMPLE, 1, "Créances clients").highlight == HIGHLIGHT_LINE
    opened = open_at(SAMPLE, 2, "Créances clients", 1_588_800)
    assert (opened.highlight, opened.pdf) == (HIGHLIGHT_NONE, SAMPLE)      # the PDF of the user, as it is


@pytest.mark.unit
def test_the_address_opens_the_viewer_at_the_line():
    """Chrome counts from the top of the page in 1/96 inch (view=), Firefox from the bottom in points (zoom=)."""
    view = open_at(SAMPLE, 1, "Créances clients", 1_588_800).view
    assert re.fullmatch(r"page=1&navpanes=0&view=FitH,(\d+)&pagemode=none&zoom=page-width,0,(\d+)", view)
    from_top, from_bottom = (int(n) for n in re.findall(r",(\d+)(?:&|$)", view))
    from_top *= 72 / 96
    assert from_top + from_bottom == pytest.approx(demo.PAGE_HEIGHT, abs=2)
    assert 0 < demo.PAGE_HEIGHT - 591 - from_top < 200      # the line (y = 591) is under the top of the view, not over it
    assert open_at(SAMPLE, 2, "Créances clients").view == "page=2&navpanes=0&view=FitH&pagemode=none&zoom=page-width"


@pytest.mark.unit
def test_a_line_at_the_top_of_the_page_opens_the_top_of_the_page():
    top = pdf(put(50, 820, "Créances clients") + put(300, 820, "1 588 800"))
    assert "view=FitH,0&" in open_at(top, 1, "Créances clients", 1_588_800).view


@pytest.mark.unit
def test_a_page_that_does_not_exist():
    for page in (0, 3, -1):
        with pytest.raises(ValueError, match="page"):
            open_at(SAMPLE, page, "Créances clients")


@pytest.mark.unit
def test_when_the_copy_fails_the_page_is_shown_all_the_same(monkeypatch, caplog):
    def broken(*_args, **_kwargs):
        raise RuntimeError("Créances clients")

    monkeypatch.setattr(cited_page, "PdfWriter", broken)
    with caplog.at_level(logging.WARNING, logger="echo.api"):
        opened = open_at(SAMPLE, 1, "Créances clients", 1_588_800)
    assert (opened.highlight, opened.pdf) == (HIGHLIGHT_NONE, SAMPLE) and opened.view.startswith("page=1&")
    assert "RuntimeError" in caplog.text and "clients" not in caplog.text


@pytest.mark.unit
def test_a_protected_pdf_is_never_copied():
    """It opens without a password but its author limited what can be done with it: a copy would drop that."""
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(SAMPLE)))
    writer.encrypt(user_password="", owner_password="proprietaire")
    buffer = io.BytesIO()
    writer.write(buffer)
    protected = buffer.getvalue()
    opened = open_at(protected, 1, "Créances clients", 1_588_800)
    assert (opened.highlight, opened.pdf) == (HIGHLIGHT_NONE, protected)


def packed_pdf(size: int) -> bytes:
    """A line of a table, and a text of ``size`` letters that no page uses, packed in an object stream."""
    line = (put(50, 700, "Créances clients") + put(300, 700, "1 588 800")).encode("cp1252")
    packed = zlib.compress(b"6 0 (" + b"a" * size + b")")
    objects = {1: b"<</Type/Catalog/Pages 2 0 R/Unused 6 0 R>>", 2: b"<</Type/Pages/Count 1/Kids[3 0 R]>>",
               3: b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 5 0 R/Resources<</Font<</F1 4 0 R>>>>>>",
               4: b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>",
               5: b"<</Length %d>>stream\n%s\nendstream" % (len(line), line),
               7: b"<</Type/ObjStm/N 1/First 4/Filter/FlateDecode/Length %d>>stream\n%s\nendstream" % (len(packed), packed)}
    out, places = b"%PDF-1.5\n", {}
    for number, body in objects.items():
        places[number] = len(out)
        out += b"%d 0 obj%s\nendobj\n" % (number, body)
    places[8] = len(out)
    rows = [b"\0" * 6] + [b"\1" + places[n].to_bytes(4, "big") + b"\0" if n in places else b"\2" + (7).to_bytes(4, "big") + b"\0"
                          for n in range(1, 9)]
    return out + (b"8 0 obj<</Type/XRef/Size 9/W[1 4 1]/Root 1 0 R/Length 54>>stream\n%s\nendstream\nendobj\nstartxref\n%d\n%%%%EOF"
                  % (b"".join(rows), places[8]))


@pytest.mark.security
def test_a_small_pdf_that_unpacks_to_megabytes_of_objects_is_never_copied():
    """The copy reads every object of the file: 70 KB of packed objects took more than 3 GB of memory."""
    assert open_at(packed_pdf(1_000), 1, "Créances clients", 1_588_800).highlight == HIGHLIGHT_VALUE
    heavy = packed_pdf(cited_page.MAX_UNPACKED_BYTES)
    assert len(heavy) < 10_000
    opened = open_at(heavy, 1, "Créances clients", 1_588_800)
    assert (opened.highlight, opened.pdf) == (HIGHLIGHT_NONE, heavy)


@pytest.mark.security
def test_two_copies_are_never_made_at_the_same_time(monkeypatch):
    """Five clicks on a 20-page file took 700 MB: a copy waits for the one before."""
    running, most = [], []
    real = cited_page._highlighted

    def slow(*args):
        running.append(1)
        most.append(len(running))
        time.sleep(0.02)
        running.pop()
        return real(*args)

    monkeypatch.setattr(cited_page, "_highlighted", slow)
    with ThreadPoolExecutor(4) as pool:
        opened = list(pool.map(lambda _click: open_at(SAMPLE, 1, "Créances clients", 1_588_800), range(4)))
    assert [page.highlight for page in opened] == [HIGHLIGHT_VALUE] * 4
    assert most == [1, 1, 1, 1]


# --- 3. the route ---------------------------------------------------------------------------------------------------


def ask(client: TestClient, body: object = None, **headers):
    body = {"page": 1, "label": "Créances clients", "value": 1_588_800} if body is None else body
    return client.post(URL, content=json.dumps(body), headers={**ECHO, "Content-Type": "application/json", **headers})


@pytest.mark.integration
def test_every_figure_of_the_report_opens_its_page():
    client, view, _llm = analysed()
    assert view["document"] == {"name": "bilan.pdf", "viewable": True}
    inputs = [i for finding in v2(client)["findings"] for i in finding["inputs"] if i["source"]["type"] == "balance_sheet"]
    assert len(inputs) >= 6
    for item in inputs:
        answer = ask(client, {"page": item["source"]["page"], "label": item["source"]["label"], "value": item["value"]})
        assert answer.status_code == 200 and answer.headers["content-type"] == "application/pdf"
        assert answer.headers["x-echo-highlight"] in (HIGHLIGHT_VALUE, HIGHLIGHT_LINE)
        assert answer.headers["x-echo-view"].startswith(f"page={item['source']['page']}&")
        assert len(PdfReader(io.BytesIO(answer.content)).pages) == 2


@pytest.mark.integration
def test_before_the_analysis_nothing_and_a_loaded_analysis_has_no_pdf():
    empty = client_for()
    assert empty.get("/api/analysis").json()["document"] is None
    refusal = ask(empty)
    assert (refusal.status_code, error_code(refusal)) == (409, "document_unavailable")

    client, _view, _llm = analysed()
    saved = client.get("/api/analysis/saved-file").content
    client.post("/api/analysis/saved", content=saved, headers={**ECHO, "Content-Type": "application/json"})
    view = client.get("/api/analysis").json()
    assert view["document"] is None or view["document"]["viewable"] is False
    refusal = ask(client)
    assert (refusal.status_code, error_code(refusal)) == (409, "document_unavailable")


@pytest.mark.integration
def test_once_the_document_is_forgotten_the_pdf_is_gone_with_its_text():
    """The 24 hour deletion (QUA-05) empties ``documents``: the PDF must not survive anywhere else."""
    client, _view, _llm = analysed()
    session = client.app.state.session
    session.documents = []
    assert client.get("/api/analysis").json()["document"]["viewable"] is False
    assert error_code(ask(client)) == "document_unavailable"
    assert not any(isinstance(value, bytes) for value in vars(session).values())


@pytest.mark.integration
def test_the_pdf_of_another_analysis_is_never_shown_as_the_source():
    """Two tabs: the second one started another analysis, the first one still shows the figures of the previous PDF."""
    client, _view, _llm = analysed()
    source = {"page": 1, "label": "Créances clients", "value": 1_588_800}
    assert ask(client, {**source, "document": "bilan.pdf"}).status_code == 200
    refusal = ask(client, {**source, "document": "bilan 2024.pdf"})
    assert (refusal.status_code, error_code(refusal)) == (409, "document_unavailable")
    assert error_code(ask(client, {**source, "document": 3})) == "invalid_request"


@pytest.mark.integration
def test_not_during_an_analysis(monkeypatch):
    client = client_with(MappingLLM(demo_fields()))
    monkeypatch.setattr(client.app.state.session, "status", "en_cours")
    refusal = ask(client)
    assert (refusal.status_code, error_code(refusal)) == (409, "analysis_running")


@pytest.mark.integration
def test_a_question_of_the_chat_does_not_block_the_page():
    client, _view, _llm = analysed()
    client.app.state.session.begin_chat()
    assert ask(client).status_code == 200


@pytest.mark.security
@pytest.mark.parametrize("body", [[], {}, {"page": 1}, {"label": "x"}, {"page": "1", "label": "x"}, {"page": True, "label": "x"},
                                  {"page": 1.0, "label": "x"}, {"page": 1, "label": 3}, {"page": 1, "label": " "},
                                  {"page": 1, "label": "x" * 501}, {"page": 1, "label": "x", "value": "3"},
                                  {"page": 1, "label": "x", "value": True}, {"page": 1, "label": "x", "value": float("nan")},
                                  {"page": 1, "label": "x", "other": 1}, {"page": 0, "label": "x"}, {"page": 3, "label": "x"}])
def test_a_wrong_request_is_refused_with_a_sentence(body):
    client, _view, _llm = analysed()
    refusal = ask(client, body)
    assert (refusal.status_code, error_code(refusal)) == (400, "invalid_request")
    assert refusal.json()["error"]["message"].endswith(".")


@pytest.mark.security
def test_an_amount_too_large_for_a_float_is_only_not_found():
    client, _view, _llm = analysed()
    answer = ask(client, {"page": 1, "label": "Créances clients", "value": 10 ** 400})
    assert (answer.status_code, answer.headers["x-echo-highlight"]) == (200, HIGHLIGHT_LINE)


@pytest.mark.security
def test_the_same_guards_as_the_other_routes():
    client, _view, _llm = analysed()
    json_type = {"Content-Type": "application/json"}
    assert client.post(URL, content=b"{}", headers=json_type).status_code == 403      # no X-Echo: no page of another site
    assert client.post(URL, content=b"{}", headers={**ECHO, "Content-Type": "text/plain"}).status_code == 415
    assert client.post(URL, content=b"{" + b" " * 5000 + b"}", headers={**ECHO, **json_type}).status_code == 413
    assert client.post(URL, content=b"\xff", headers={**ECHO, **json_type}).status_code == 400
    assert client.get(URL).status_code == 405
    assert ask(client, Origin="https://exemple.invalid").status_code == 403
    answer = ask(client)
    assert answer.headers["x-content-type-options"] == "nosniff" and answer.headers["cache-control"] == "no-store"


@pytest.mark.security
def test_the_analysis_does_not_change_and_the_log_has_no_line_of_the_balance_sheet(caplog):
    client, _view, _llm = analysed()
    session = client.app.state.session
    before = copy.deepcopy(v2(client))
    with caplog.at_level(logging.INFO, logger="echo.api"):
        ask(client)
    assert v2(client) == before and session.documents[0].data == SAMPLE
    lines = [record.getMessage() for record in caplog.records if "document_page" in record.getMessage()]
    assert lines == ["document_page page=1 highlight=value"]
    assert "%PDF" not in repr(session.documents[0])


@pytest.mark.security
def test_the_saved_file_never_has_the_pdf():
    client, _view, _llm = analysed()
    assert "JVBERi" not in client.get("/api/analysis/saved-file").text and "%PDF" not in client.get("/api/analysis/saved-file").text
    assert TestClient(client.app, base_url=BASE_URL).get("/api/analysis").status_code == 200
