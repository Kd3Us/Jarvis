"""BEN-06: the two versions of the NAF, and the official passage from the new one to the old one. No network.

1. The table of the Insee (data/sector/naf_2025_to_rev2.json): its source, its counts, and what makes the rest possible: no
   code belongs to both versions, so a code says by itself which one it comes from.
2. ``version_of`` and ``convert``: one class, several classes, no equivalent, unknown code.
3. The script that makes the table from the file of the Insee.
"""

from __future__ import annotations

import importlib
import io
import json
import logging
import re
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

import make_naf_2025
import pytest

TABLE = Path(__file__).resolve().parents[1] / "data" / "sector" / "naf_2025_to_rev2.json"
BAKERY = ["10.71B", "47.24Z", "47.81Z", "47.91B", "47.99A", "47.99B"]


@pytest.fixture
def codes():
    return importlib.import_module("services.activity_codes")


@pytest.fixture(scope="module")
def table() -> dict:
    return json.loads(TABLE.read_text(encoding="utf-8"))


# --- 1. the table ------------------------------------------------------------------------------------------------


def test_the_table_says_where_it_comes_from(table):
    assert table["source"] == "Insee" and table["page"] == "https://www.insee.fr/fr/information/8617910"
    assert table["file"] == "Correspondances_inversees_NAF2025-NAFrev2.xlsx" and table["edition"] == "octobre 2026"
    assert re.fullmatch(r"[0-9a-f]{64}", table["sha256"]) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", table["retrieved_at"])
    assert table["license"] == "Licence Ouverte 2.0 (Etalab)"


def test_the_table_is_complete(table):
    """Counted in the file of the Insee: 1,244 rows, one of them without any code of the NAF rév. 2."""
    new = table["naf_2025"]
    assert (len(new), len(table["rev2"]), sum(len(entry["rev2"]) for entry in new.values())) == (747, 732, 1243)
    assert [code for code, entry in new.items() if not entry["rev2"]] == ["46.89Y"]
    assert all(old in table["rev2"] for entry in new.values() for old in entry["rev2"])
    assert all(label.strip() for label in [*table["rev2"].values(), *(entry["label"] for entry in new.values())])


def test_a_code_belongs_to_one_version_only(table):
    """The reason why no date is needed. The letters are not even the same, which the screen relies on."""
    assert not table["rev2"].keys() & table["naf_2025"].keys()
    assert {code[-1] for code in table["rev2"]} == set("ABCDEFZ")
    assert {code[-1] for code in table["naf_2025"]} == set("GHJKLY")


def test_the_letter_is_enough_to_know_the_version_of_a_typed_code(codes, table):
    assert all(codes.only_in_2025(code) for code in table["naf_2025"]) and not any(codes.only_in_2025(code) for code in table["rev2"])
    assert codes.only_in_2025("99.99Y") and not codes.only_in_2025("46.39X")


# --- 2. version and conversion -----------------------------------------------------------------------------------


@pytest.mark.parametrize(("code", "version"), [
    ("53.10Z", "rév. 2"), ("46.39B", "rév. 2"), ("53.10Y", "2025"), ("47.92J", "2025"), ("46.89Y", "2025"),
    ("00.00Z", "inconnue"), ("46.39X", "inconnue"), ("", "inconnue"), (None, "inconnue"),
])
def test_the_version_is_read_from_the_code(codes, code, version):
    assert codes.version_of(code) == version
    assert (codes.REV2, codes.NAF_2025, codes.UNKNOWN) == ("rév. 2", "2025", "inconnue")


def test_a_code_with_one_equivalent(codes):
    """La Poste: the directory gives 53.10Z today, and 53.10Y next to it."""
    found = codes.convert("53.10Y")
    assert found.label == "Activités de poste dans le cadre d’une obligation de service universel"
    assert [(old.code, old.label) for old in found.equivalents] == [
        ("53.10Z", "Activités de poste dans le cadre d'une obligation de service universel")]
    assert (found.compared_class, found.rev2_code) == ("53.10", "53.10Z")


def test_several_equivalents_of_one_class_give_the_same_comparison(codes):
    """The sector ratios are those of a class: frozen food or not, 46.39 is compared as a whole."""
    found = codes.convert("46.39Y")
    assert [old.code for old in found.equivalents] == ["46.39A", "46.39B"]
    assert (found.compared_class, found.rev2_code) == ("46.39", "46.39A")


def test_several_classes_are_never_chosen_by_the_code(codes):
    found = codes.convert("47.24Y")
    assert [old.code for old in found.equivalents] == BAKERY
    assert (found.compared_class, found.rev2_code) == (None, None)


def test_a_code_without_equivalent(codes):
    found = codes.convert("46.89Y")
    assert (found.equivalents, found.compared_class, found.rev2_code) == ((), None, None)


@pytest.mark.parametrize("code", ["53.10Z", "46.39X", "", None])
def test_only_a_code_of_the_naf_2025_is_converted(codes, code):
    assert codes.convert(code) is None


def test_most_codes_need_no_choice(codes, table):
    """The figures written in the decision D63."""
    found = [codes.convert(code) for code in table["naf_2025"]]
    assert sum(len(conversion.equivalents) == 1 for conversion in found) == 514
    assert sum(conversion.compared_class is not None for conversion in found) == 543


def test_the_json_for_the_screen(codes):
    assert codes.convert("46.39Y").to_json() == {
        "code": "46.39Y", "label": "Commerce de gros non spécialisé de denrées, boissons et tabac",
        "equivalents": [
            {"code": "46.39A", "label": "Commerce de gros (commerce interentreprises) de produits surgelés"},
            {"code": "46.39B", "label": "Commerce de gros (commerce interentreprises) alimentaire non spécialisé"},
        ],
        "compared_class": "46.39",
    }


@pytest.mark.parametrize("content", [None, "not json", '{"rev2": {}}'], ids=["missing", "damaged", "incomplete"])
def test_without_a_readable_table_every_version_is_unknown(codes, monkeypatch, tmp_path, caplog, content):
    """Then no official code is used: the agent proposes one, as when the directory does not answer."""
    file = tmp_path / "table.json"
    if content is not None:
        file.write_text(content, encoding="utf-8")
    monkeypatch.setattr(codes, "FILE", file)
    codes.read_table.cache_clear()
    try:
        with caplog.at_level(logging.ERROR):
            assert codes.version_of("53.10Z") == codes.version_of("53.10Y") == codes.UNKNOWN
            assert codes.convert("53.10Y") is None
        assert caplog.text.count("naf_table_unreadable") == 1
    finally:
        codes.read_table.cache_clear()


# --- 3. the script -----------------------------------------------------------------------------------------------


HEADER = ["Sous-classes NAF 2025\ncodes", "Sous-classes NAF 2025\n\nintitulés", "Contenu commun\ndes sous-classes en correspondance",
          "Sous-classes NAF rév. 2\ncodes", "Sous-classes NAF rév. 2\n\nintitulés", "Type de correspondance"]
ROWS = [["10.11Y", "Une  activité\n", "toute la sous-classe", "10.11Z", "Ancienne activité ", "Unique"],
        ["10.12Y", "Deux activités", "- une partie", "10.12A", "Première", "Multiple"],
        ["10.12Y", "Deux activités", "- l'autre", "10.13B", "Seconde", "Multiple"],
        ["10.14Y", "Sans équivalent", "pas de correspondance", None, None, None]]


def workbook(rows: list[list[str | None]]) -> bytes:
    """The two parts of an .xlsx file that the script reads, as Excel writes them."""
    space = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    texts = [text for row in rows for text in row if text is not None]
    lines, index = [], 0
    for number, row in enumerate(rows, start=1):
        cells = ""
        for letter, text in zip("ABCDEF", row, strict=True):
            cells += f'<c r="{letter}{number}"/>' if text is None else f'<c r="{letter}{number}" t="s"><v>{index}</v></c>'
            index += text is not None
        lines.append(f'<row r="{number}">{cells}</row>')
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as book:
        book.writestr("xl/sharedStrings.xml", f"<sst {space}>{''.join(f'<si><t>{escape(text)}</t></si>' for text in texts)}</sst>")
        book.writestr("xl/worksheets/sheet1.xml", f"<worksheet {space}><sheetData>{''.join(lines)}</sheetData></worksheet>")
    return buffer.getvalue()


def test_the_script_copies_the_codes_and_cleans_the_spaces_only():
    assert make_naf_2025.build_table(make_naf_2025.read_rows(workbook([HEADER, *ROWS]))) == {
        "rev2": {"10.11Z": "Ancienne activité", "10.12A": "Première", "10.13B": "Seconde"},
        "naf_2025": {"10.11Y": {"label": "Une activité", "rev2": ["10.11Z"]},
                     "10.12Y": {"label": "Deux activités", "rev2": ["10.12A", "10.13B"]},
                     "10.14Y": {"label": "Sans équivalent", "rev2": []}},
    }


@pytest.mark.parametrize(("rows", "reason"), [
    ([], "n'est pas la table"),
    ([[*HEADER[3:5], HEADER[2], *HEADER[:2], HEADER[5]], *ROWS], "n'est pas la table"),   # the table in the other direction
    ([HEADER, ["10.1Y", *ROWS[0][1:]]], "ligne 2"),
    ([HEADER, ROWS[0], ["10.11Y", "Un autre intitulé", *ROWS[1][2:]]], "deux intitulés"),
    ([HEADER, ["10.11Z", "Même code", "", "10.11Z", "Ancienne activité", "Unique"]], "deux nomenclatures"),
], ids=["empty", "the other direction", "bad code", "two labels", "same code twice"])
def test_the_script_refuses_what_it_does_not_understand(tmp_path, capsys, rows, reason):
    source, out = tmp_path / "table.xlsx", tmp_path / "table.json"
    source.write_bytes(workbook(rows))
    assert make_naf_2025.main([str(source), "--edition", "octobre 2026", "--out", str(out)]) == 1
    assert reason in capsys.readouterr().err and not out.exists()


def test_the_script_refuses_a_damaged_file(tmp_path, capsys):
    source, out = tmp_path / "table.xlsx", tmp_path / "table.json"
    whole = bytearray(workbook([HEADER, *ROWS]))
    with zipfile.ZipFile(io.BytesIO(bytes(whole))) as archive:
        strings = next(item for item in archive.infolist() if item.filename.endswith("sharedStrings.xml"))
    start = strings.header_offset + 30 + len(strings.filename)
    whole[start:start + 12] = bytes(byte ^ 0xFF for byte in whole[start:start + 12])
    for data in (bytes(whole), bytes(whole[:200]), b"<html>"):
        source.write_bytes(data)
        assert make_naf_2025.main([str(source), "--edition", "octobre 2026", "--out", str(out)]) == 1
        assert "Table non écrite" in capsys.readouterr().err and not out.exists()


def test_the_script_writes_the_file_that_echo_reads(tmp_path, codes, monkeypatch):
    source, out = tmp_path / "table.xlsx", tmp_path / "table.json"
    source.write_bytes(workbook([HEADER, *ROWS]))
    assert make_naf_2025.main([str(source), "--edition", "un essai", "--out", str(out)]) == 0
    monkeypatch.setattr(codes, "FILE", out)
    codes.read_table.cache_clear()
    try:
        assert codes.convert("10.11Y").rev2_code == "10.11Z" and codes.edition() == "un essai"
    finally:
        codes.read_table.cache_clear()


def test_the_table_of_the_repository_is_written_by_the_script(table):
    """Same form: a new edition is a readable difference, one code a line."""
    header = {name: value for name, value in table.items() if name not in ("rev2", "naf_2025")}
    assert make_naf_2025.dumps_table({"rev2": table["rev2"], "naf_2025": table["naf_2025"]}, **header) == TABLE.read_text(encoding="utf-8")
