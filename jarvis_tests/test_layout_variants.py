"""DAT-03: the same accounts printed in other ways give the same balance sheet.

1. The three PDFs of fixtures/layouts are those of the generator, and their figures are the demo's.
2. The reading rules found missing by the matrix: each one alone, with its counter-examples.
3. The matrix: what the code reads in each layout, and docs/EXTRACTION_MATRIX.md says the same.
4. The known failures of the document: Echo says that it does not know, it never gives another amount.
5. Random layouts of the same accounts: never a wrong amount.

No model here: ``extraction_matrix.perfect_reader`` answers the right lines, so only the code is measured.
"""

from __future__ import annotations

import io
import logging
import random

import extraction_matrix as matrix
import layout_pdfs
import pytest
from extraction.amounts import (
    DASH,
    EMPTY,
    INVALID,
    currency_of,
    is_number,
    parse_amount,
)
from extraction.builder import build_document
from extraction.columns import (
    IGNORED,
    MAX_COLUMNS,
    MAX_PLACES,
    N_MINUS_1,
    NOTES,
    UNKNOWN,
    AmountColumns,
    Column,
    N,
    _columns,
)
from extraction.errors import (
    ModelUnavailableError,
    NoStatementTableError,
    ScannedPdfError,
)
from extraction.llm_mapping import Mapping
from extraction.metadata import read_metadata
from extraction.pdf_lines import Cell, read_lines
from extraction.pdf_lines import Line as PdfLine
from extraction.tables import classify_header_cell, parse_layout
from extraction.validation import ERROR, validate
from extraction_fakes import MappingLLM
from layout_pdfs import (
    ACCOUNTS,
    COMPANY,
    LAYOUTS,
    Layout,
    Line,
    Table,
    amount,
    draw,
    text_width,
)
from pdf_samples import make_blank_pdf
from providers.errors import ProviderHTTPError
from pypdf import PdfReader

INTRO = (COMPANY, "Comptes annuels – exercices clos le 31/12/2025 et le 31/12/2024, en euros")
PERIODS = ("n", "n_minus_1")


def printed(*headers, lines, columns=(330, 430), intro=INTRO, pages=None):
    """The layout read in a PDF of one table (or of ``pages``): labels on the left, amounts on the right."""
    table = Table("", headers, columns, tuple(Line(label, cells) for label, *cells in lines))
    contents = pages if pages is not None else ((table,),)
    return parse_layout(read_lines(draw(Layout("test", intro, contents, {}))))


def slots(layout, label):
    [row] = [row for row in layout.rows.values() if row.label == label]
    return "ambiguous" if row.problem else (row.slots["n"], row.slots["n_minus_1"])


# 1. The generated PDFs ----------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize("name", LAYOUTS)
def test_the_stored_pdf_is_the_one_of_the_generator(name, caplog):
    data = (layout_pdfs.FOLDER / f"{name}.pdf").read_bytes()
    assert data == draw(LAYOUTS[name])
    with caplog.at_level(logging.WARNING):
        reader = PdfReader(io.BytesIO(data))
        assert COMPANY in reader.pages[0].extract_text()
        assert "fictive" in reader.pages[0].extract_text()
    assert not caplog.records
    assert reader.metadata.producer == layout_pdfs.PRODUCER


@pytest.mark.unit
def test_the_generator_checks_and_writes_the_files(tmp_path, capsys):
    assert layout_pdfs.main(["--check"]) == 0
    assert layout_pdfs.main(["--check", "--folder", str(tmp_path)]) == 1
    assert layout_pdfs.main(["--folder", str(tmp_path / "new")]) == 0
    assert layout_pdfs.main(["--check", "--folder", str(tmp_path / "new")]) == 0


@pytest.mark.unit
def test_the_two_lines_of_a_split_amount_add_up_to_the_accounts():
    booklet = (*layout_pdfs.BOOKLET_INCOME, *layout_pdfs.BOOKLET_LIABILITIES,
               *((label, path, gross - less, n1) for label, path, gross, less, n1 in layout_pdfs.BOOKLET_ASSETS))
    for path, expected in ACCOUNTS.items():
        lines = [(n, n1) for _label, field, n, n1 in booklet if field == path]
        assert tuple(map(sum, zip(*lines, strict=True))) == expected, path


@pytest.mark.unit
@pytest.mark.parametrize("name", LAYOUTS)
def test_every_layout_prints_the_37_lines_with_other_words_and_another_order(name):
    demo, other = matrix.DOCUMENTS[matrix.DEMO].sources, matrix.DOCUMENTS[name].sources
    assert set(other) == set(demo) == set(ACCOUNTS)
    assert list(other) != list(demo)
    same = [path for path in demo if other[path][0][1].lower() == demo[path][0][1].lower()]
    assert len(same) == (7 if name == "accountant_booklet" else 0)     # « Disponibilités », « Autres créances »...


# 2. Reading rules ---------------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize(("cell", "value", "currency"), [
    ("12 000 €", 12000, "€"), ("12\xa0000\xa0€", 12000, "€"), ("(23 000 €)", -23000, "€"), ("(23 000) €", -23000, "€"),
    ("-23 000,50 €", -23000.5, "€"), ("12 k€", 12, "k€"), ("7,2 M€", 7.2, "M€"), ("12 000 EUR", 12000, "EUR"),
    ("- €", DASH, "€"), ("€", INVALID, "€"), ("12 000 $", INVALID, None), ("12 000", 12000, None),
    ("Chauffeur", INVALID, "eur"),
])
def test_a_currency_after_an_amount_is_not_part_of_the_number(cell, value, currency):
    assert parse_amount(cell) == value
    assert currency_of(cell) == currency


@pytest.mark.unit
@pytest.mark.parametrize("cell", ["12,000", "669,800", "1,588,800", "1.588.800"])
def test_a_number_that_means_two_things_is_not_read(cell):
    assert parse_amount(cell) is INVALID     # « 12,000 »: twelve in French, twelve thousand in English


@pytest.mark.unit
def test_the_unit_may_be_printed_after_the_amounts_only():
    intro = (COMPANY, "Exercice clos le 31/12/2025")
    layout = printed(("", "2025", "2024"), lines=[("Clients", "1 589 k€", "670 k€")], intro=intro)
    assert slots(layout, "Clients") == (1589, 670)
    unit = read_metadata(layout).unit_multiplier
    assert (unit["status"], unit["value"], unit["source"]["label"]) == ("reported", 1000, "1 589 k€")
    assert read_metadata(layout).currency["value"] == "EUR"


@pytest.mark.unit
def test_a_unit_after_the_amounts_against_the_unit_of_the_title_is_ambiguous():
    layout = printed(("", "2025", "2024"), lines=[("Clients", "1 589 k€", "670 k€")])    # INTRO: « en euros »
    assert read_metadata(layout).unit_multiplier["status"] == "ambiguous"


@pytest.mark.unit
def test_a_unit_printed_on_some_lines_only_is_not_the_one_of_the_others():
    """« 7 200 k€ » above « 200 000 »: thousands for the first, but nothing says it for the second."""
    layout = printed(("", "2025", "2024"), intro=(COMPANY, "Exercice clos le 31/12/2025"),
                     lines=[("Ventes", "7 200 k€", "6 000 k€"), ("Capital", "200 000", "200 000")])
    metadata = read_metadata(layout)
    assert metadata.unit_multiplier["status"] == "missing"
    sheet, _notes = build_document(layout, metadata, Mapping(lines={"income_statement.revenue": "L1"}), "essai.pdf")
    assert sheet["income_statement"]["revenue"]["n"]["value"] == 7200      # read, but nothing is computed without a unit


@pytest.mark.unit
@pytest.mark.parametrize(("line", "status"), [
    (("Résultat par action", "15,75 €", "94,50 €"), "missing"),     # euros, in a document in thousands
    (("Total du bilan", "2 291 k€", "1 515 k€"), "reported"),       # the same unit, written again
    (("Écart", "12 €", "3 k€"), "missing"),
])
def test_a_line_in_another_unit_than_the_document_is_not_read(line, status):
    layout = printed(("", "2025", "2024"), lines=[("Ventes", "7 200", "6 000"), line],
                     intro=(COMPANY, "Exercice clos le 31/12/2025, en k€"))
    metadata = read_metadata(layout)
    assert metadata.unit_multiplier["value"] == 1000
    [row] = [row_id for row_id, row in layout.rows.items() if row.label == line[0]]
    sheet, _notes = build_document(layout, metadata, Mapping(lines={"income_statement.net_income": row}), "essai.pdf")
    value = sheet["income_statement"]["net_income"]["n"]
    assert value["status"] == status
    assert status == "reported" or "unité" in value["reason"]


@pytest.mark.unit
def test_the_date_of_the_printing_is_not_a_closing_date():
    intro = (COMPANY, "Exercice clos le 31/12/2025, édité le 12/02/2026", "Fait à Lyon, le 15/03/2026, comptes clos",
             "Comptes de l'exercice clos, approuvés le 30/06/2026")
    metadata = read_metadata(printed(("", "N", "N-1"), lines=[("Clients", "1 588 800", "669 800")], intro=intro))
    assert metadata.fiscal_n["value"] == "2025-12-31"
    assert metadata.fiscal_n_minus_1["status"] == "missing"
    intro = (COMPANY, "Comptes édités pour l'exercice clos le 31/12/2025, comparés à l'exercice clos le 31/12/2024")
    metadata = read_metadata(printed(("", "N", "N-1"), lines=[("Clients", "1 588 800", "669 800")], intro=intro))
    assert (metadata.fiscal_n["value"], metadata.fiscal_n_minus_1["value"]) == ("2025-12-31", "2024-12-31")


@pytest.mark.unit
@pytest.mark.parametrize("titles", [("N", "N-1"), ("2025", "2024"), ("N (2025)", "N-1 (2024)"),
                                    ("Exercice clos le 31/12/2025", "31/12/2024")])
def test_an_amount_longer_or_shorter_than_its_title_is_under_it(titles):
    layout = printed(("", *titles), lines=[("Clients", "1 588 800,00", "669 800,00"), ("Découvert", "0", "0")])
    assert slots(layout, "Clients") == (1588800, 669800)
    assert slots(layout, "Découvert") == (0, 0)


@pytest.mark.unit
def test_an_amount_of_a_column_without_a_title_is_never_taken_for_a_year():
    layout = printed(("", "", "31/12/2025", "31/12/2024"), columns=(300, 344, 390), lines=[
        ("Clients", "4", "1 588 800", "669 800"), ("Stocks", "", "300 000", "260 000"), ("Découvert", "12", "", "180 000")])
    assert slots(layout, "Clients") == "ambiguous"
    assert slots(layout, "Stocks") == (300000, 260000)
    assert slots(layout, "Découvert") == "ambiguous"    # « 12 » touches the title, the column of « 4 » does not have it


@pytest.mark.unit
@pytest.mark.parametrize("title", ["Variation", "Var.", "Écart", "Évolution N/N-1", "% CA"])
def test_a_column_of_variations_is_never_a_year(title):
    layout = printed(("", "N", "N-1", title), lines=[("Clients", "1 588 800", "669 800", "919 000")],
                     columns=(300, 390, 480))
    assert slots(layout, "Clients") == (1588800, 669800)


@pytest.mark.unit
def test_a_percentage_neither_hides_its_line_nor_counts_as_an_amount():
    layout = printed(("", "N", "N-1", ""), columns=(250, 330, 420),
                     lines=[("Clients", "1 588 800", "669 800", "+137,2 %"), ("Marge", "20 %", "25 %", "")])
    assert slots(layout, "Clients") == (1588800, 669800)
    assert [row.label for row in layout.rows.values()] == ["Clients"]


NET_LINES = [("Clients", "1 600 000", "11 200", "1 588 800", "669 800"), ("Caisse", "12 000", "", "12 000", "180 000")]
NET_COLUMNS = (250, 330, 410, 490)


@pytest.mark.unit
@pytest.mark.parametrize("headers", [
    (("", "", "31/12/2025", "", "31/12/2024"), ("ACTIF", "Brut", "Amort.", "Net", "Net")),      # centred date
    (("ACTIF", "", "", "Exercice N", "Exercice N-1"), ("", "Brut", "Provisions", "Net", "Net")),
    (("ACTIF", "Brut", "Amort.", "Net au", "Net au"), ("", "", "", "31/12/2025", "31/12/2024")),
    (("", "", "", "2025", "2024"), ("", "Brut", "Amort.", "Valeur nette", "Valeur nette")),
])
def test_titles_on_two_lines_give_the_net_columns(headers):
    layout = printed(*headers, lines=NET_LINES, columns=NET_COLUMNS)
    assert slots(layout, "Clients") == (1588800, 669800)
    assert slots(layout, "Caisse") == (12000, 180000)


@pytest.mark.unit
def test_net_columns_follow_the_order_of_the_years():
    layout = printed(("", "", "31/12/2024", "", "31/12/2025"), ("", "Net", "Brut", "Amort.", "Net"),
                     lines=[("Clients", "669 800", "1 600 000", "11 200", "1 588 800")], columns=NET_COLUMNS)
    assert slots(layout, "Clients") == (1588800, 669800)


@pytest.mark.unit
@pytest.mark.parametrize("second", [("", "Brut", "Amort.", "Net", ""), ("", "Net", "Net", "Net", "Net")])
def test_net_columns_in_another_number_than_the_years_are_not_guessed(second):
    layout = printed(("", "", "31/12/2025", "", "31/12/2024"), second, lines=NET_LINES[:1], columns=NET_COLUMNS)
    assert slots(layout, "Clients") == "ambiguous"


@pytest.mark.unit
def test_a_line_called_net_above_a_title_is_a_line():
    first = Table("", (("Paie", "2025"),), (330,), (Line("Net imposable", ("12 000",)),))
    second = Table("", (("Banque", "2025"),), (330,), (Line("Net payé", ("9 000",)),), top=700)
    layout = printed(lines=(), pages=((first, second),))
    assert [row.slots["n"] for row in layout.rows.values()] == [12000, 9000]


def side_by_side(left_title, right_title, left, right, years=("2025", "2024")):
    def table(title, rows, x):
        return Table("", ((title, *years),), (x + 150, x + 215), tuple(Line(label, cells) for label, *cells in rows),
                     left=x, top=700)
    return ((table(left_title, left, 50), table(right_title, right, 300)),)


ASSETS = [("Clients", "1 588 800", "669 800"), ("Caisse", "12 000", "180 000"), ("Total actif", "2 290 800", "1 514 800")]
DEBTS = [("Capital", "200 000", "200 000"), ("Fournisseurs", "694 400", "495 800")]


@pytest.mark.unit
def test_two_tables_side_by_side_are_read_one_after_the_other():
    layout = printed(lines=(), pages=side_by_side("ACTIF", "PASSIF", ASSETS, DEBTS))
    assert [row.label for row in layout.rows.values()] == ["Clients", "Caisse", "Total actif", "Capital", "Fournisseurs"]
    assert slots(layout, "Clients") == (1588800, 669800)
    assert slots(layout, "Fournisseurs") == (694400, 495800)


@pytest.mark.unit
def test_a_table_under_two_tables_side_by_side_keeps_its_own_columns():
    below = Table("Compte de résultat", (("", "2024", "2025"),), (330, 430), (Line("Ventes", ("6 000 000", "7 200 000")),),
                  top=600)
    [tables] = side_by_side("ACTIF", "PASSIF", ASSETS, DEBTS)
    layout = printed(lines=(), pages=((*tables, below),))
    assert slots(layout, "Fournisseurs") == (694400, 495800)
    assert slots(layout, "Ventes") == (7200000, 6000000)
    assert [row.label for row in layout.rows.values()][-1] == "Ventes"


@pytest.mark.unit
def test_the_right_table_stays_on_its_page():
    [tables] = side_by_side("ACTIF", "PASSIF", ASSETS, DEBTS)
    last = Table("Annexe", (), (330, 430), (Line("Effectif", ("20", "19")),))
    layout = printed(lines=(), pages=(tables, (last,)))
    pages = [(layout.rows.get(line) or layout.texts.get(line)).page for line in layout.order]
    assert pages == sorted(pages)
    assert slots(layout, "Effectif") == "ambiguous"


@pytest.mark.unit
def test_an_unknown_column_between_two_years_is_not_a_second_table():
    layout = printed(("Poste", "N", "Budget", "N-1"), lines=[("Clients", "1 588 800", "700 000", "669 800")],
                     columns=(300, 390, 480))
    assert slots(layout, "Clients") == "ambiguous"
    layout = printed(("Poste", "N", "Avis", "N-1"), lines=[("Clients", "1 588 800", "en hausse", "669 800")],
                     columns=(300, 390, 480))
    assert layout.rows == {}    # not a line « en hausse » worth 669 800


def columns_of(titles, *rows):
    """Kinds of the columns of amounts, left to right, from the positions of the titles and of the cells."""
    lines = [PdfLine(1, "", (Cell("Poste", 0, 5), *(Cell(text, start, start + len(text)) for text, start in row)))
             for row in rows]
    kinds = AmountColumns.of(lines, lines, [Column(*title) for title in titles]).kinds
    columns = []
    for (start, _length), kind in sorted(kinds.items()):
        if not columns or start - columns[-1][0] > 1:   # the next column
            columns.append((start, kind))
    return [kind for _start, kind in columns]


@pytest.mark.unit
def test_columns_are_named_from_the_whole_table():
    titles = [(20, 30, N), (40, 50, N_MINUS_1)]
    assert columns_of(titles, [("1 588 800", 22), ("669 800", 43)]) == [N, N_MINUS_1]
    # The column without a title is close to N-1, which already has its own: a blank there changes nothing
    assert columns_of(titles, [("300 000", 24), ("260 000", 43), ("4", 52)], [("12 000", 25), ("9", 52)]) == \
        [N, N_MINUS_1, UNKNOWN]
    # A note number just after the end of « Renvois » in bold (seen in PDFs of Chrome and LibreOffice)
    assert columns_of([(36, 43, NOTES), (50, 60, N)], [("1", 45), ("200 000 €", 51)]) == [NOTES, N]
    # Two columns just after the end of one title: neither is chosen
    assert columns_of([(20, 40, N)], [("4", 41), ("7", 43)]) == [UNKNOWN, UNKNOWN]
    # A column just before a title is not under it
    assert columns_of([(45, 55, N)], [("12", 41)]) == [UNKNOWN]
    # Nor a column far from the only title
    assert columns_of([(20, 30, N)], [("1 588 800", 80)]) == [UNKNOWN]
    # One column under two titles: which one is not known, even if one has more amounts than the other
    titles = [(20, 22, N), (25, 28, N_MINUS_1)]
    assert columns_of(titles, [("1 588 800", 19)]) == [UNKNOWN]
    kinds = columns_of(titles, [("1 588 800,00", 19)], [("7 200 000,00", 19)], [("669 800,00", 21)], [("5,00", 26)])
    assert set(kinds) == {UNKNOWN}


@pytest.mark.unit
def test_a_percentage_does_not_join_the_column_beside_it():
    titles = [(20, 30, N), (40, 50, N_MINUS_1), (52, 56, IGNORED)]
    assert columns_of(titles, [("1 588 800", 22), ("669 800", 43), ("+137,2 %", 51)]) == [N, N_MINUS_1, IGNORED]


# Positions read in real PDFs of LibreOffice, whose defaults are those of any spreadsheet: a text on the left
# of its cell, a number on its right. The rule under test: an amount is never given to another year.


def placed(*lines):
    """The layout of lines of (text, position of its first character)."""
    return parse_layout([PdfLine(1, "", tuple(Cell(text, start, start + len(text)) for text, start in line))
                         for line in lines])


OVERDRAFT = "Concours bancaires courants"


@pytest.mark.unit
def test_titles_on_the_left_of_amounts_on_the_right():
    """The defaults of a spreadsheet: 635 900 is the overdraft of N, and stands right before « N-1 »."""
    titles = [("PASSIF", 0), ("N", 54), ("N-1", 74)]
    layout = placed(titles, [("Capital", 0), ("200 000", 65), ("200 000", 85)], [(OVERDRAFT, 0), ("635 900", 65)],
                    [("Dettes", 0), ("1 700 300", 63), ("895 800", 85)])
    assert slots(layout, OVERDRAFT) == (635900, EMPTY)
    assert slots(layout, "Dettes") == (1700300, 895800)
    # First year of a company: nothing shows that the amounts are not those of N-1
    first_year = placed([("PASSIF", 0), ("N", 57), ("N-1", 75)], [("CAPITAL SOCIAL", 0), ("200 000", 66)],
                        [("TOTAL DETTES", 0), ("1 480 300", 64)], [("TOTAL PASSIF", 0), ("1 711 800", 64)])
    assert {slots(first_year, row.label) for row in first_year.rows.values()} == {"ambiguous"}


@pytest.mark.unit
def test_amounts_on_the_left_under_years_on_the_right():
    layout = placed([("PASSIF", 0), ("2025", 73), ("2024", 92)], [("Capital", 0), ("200 000", 60), ("200 000", 79)],
                    [(OVERDRAFT, 0), ("80 000", 79)], [("Dettes", 0), ("1 700 300", 60), ("895 800", 79)])
    assert slots(layout, OVERDRAFT) == (EMPTY, 80000)       # of 2024, although it stands right after « 2025 »


# As many columns as titles, but not those of the titles: each case breaks one condition of ``_same_rank``. Taken from
# random tables where the rule gave a wrong amount without this condition.


@pytest.mark.unit
@pytest.mark.parametrize(("titles", "rows"), [
    # Numbers of notes, then N-1; the column of N is empty: numbers of very different lengths
    ([("2025", 30), ("2024", 41)], [("Résultat", ("21", 27), ("260 000,00", 35)), ("Dotations", ("23", 27), ("60 000,00", 35))]),
    # N and its variation, « N-1 » is empty: « N » stands at the end of the first column
    ([("N-1", 22), ("N", 45)], [("Clients", ("1 588 800,00 €", 31), ("919 000,00 €", 53)), ("Dettes", ("694 400,00 €", 33), ("98 600,00 €", 54))]),
    # The same, further from one title than from the other
    ([("N", 30), ("N-1", 50)], [("Clients", ("1 588 800", 28), ("919 000", 72)), ("Dettes", ("694 400", 30), ("198 600", 72))]),
    # Amounts on the left: the title of the last column starts before them, it is the one of the column before
    ([("N-1", 45), ("N", 80)], [("Emprunts", ("150 000", 50), ("-50 000", 83)), ("Achats", ("5 760 000", 50), ("1 260 000", 83))]),
])
def test_as_many_columns_as_titles_is_not_enough(titles, rows):
    layout = placed([("ACTIF", 0), *titles], *[[(label, 0), *cells] for label, *cells in rows])
    assert {slots(layout, label) for label, *_cells in rows} == {"ambiguous"}


@pytest.mark.unit
def test_an_empty_year_after_a_column_without_a_title_stays_empty():
    layout = placed([("PASSIF", 0), ("N", 42), ("N-1", 58)], [("Logiciels", 0), ("20 000", 36)], [("Produits", 0), ("1 205 000", 45)],
                    [("Intérêts", 0), ("24 000", 36)])
    assert slots(layout, "Logiciels") == (20000, EMPTY)
    assert slots(layout, "Produits") == "ambiguous"     # the variation, between N and an empty N-1
    # The same variation, just before « N-1 »: « N » has no amount, they could be its own
    layout = placed([("PASSIF", 0), ("N", 19), ("N-1", 74)], [("Impôt", 0), ("-52 500,00", 66)])
    assert slots(layout, "Impôt") == "ambiguous"


@pytest.mark.unit
def test_titles_of_other_lengths_do_not_hide_the_distance_to_the_columns():
    layout = placed([("PASSIF", 0), ("Budget", 28), ("2024", 58), ("2025", 91)], [("Ventes", 0), ("6 500 000", 47), ("6 015 000", 78), ("7 220 000", 111)],
                    [("Dettes", 0), ("5 000", 51), ("25 000", 82), ("30 000", 114)])
    assert layout.rows["L1"].numbers == (6500000, 6015000, 7220000)     # the budget is not a year: ambiguous
    layout = placed([("PASSIF", 0), ("Budget", 28), ("2024", 58), ("2025", 91)], [("Ventes", 0), ("6 015 000", 78), ("7 220 000", 111)],
                    [("Dettes", 0), ("5 000", 51), ("25 000", 82), ("30 000", 114)])
    assert slots(layout, "Ventes") == (7220000, 6015000)


@pytest.mark.unit
def test_an_amount_before_a_title_is_not_under_it():
    layout = placed([("PASSIF", 0), ("N (2025)", 23), ("N-1 (2024)", 55)], [("Résultat", 0), ("-23 000,00 €", 23), ("-15 000,00 €", 41)])
    assert slots(layout, "Résultat") == "ambiguous"     # the second amount is a variation, « N-1 » is empty


@pytest.mark.unit
def test_two_columns_too_close_to_be_told_apart_are_not_read():
    layout = placed([("ACTIF", 0), ("31/12/2025", 34), ("31/12/2024", 67)], [("Résultat", 0), ("31 500,00", 34), ("189", 67), ("000,00", 72)],
                    [("Immobilisations", 0), ("6 310 000,00", 32), ("330 000,00", 67)])
    assert slots(layout, "Immobilisations") == "ambiguous"


@pytest.mark.unit
def test_a_title_has_one_column():
    layout = placed([("ACTIF", 0), ("N", 34), ("N-1", 48)], [("Emprunts", 0), ("150 000,00", 37)], [("Achats", 0), ("24", 31), ("4 500 000,00", 49)],
                    [("Clients", 0), ("22", 31), ("1 588 800,00", 36), ("669 800,00", 51)], [("Charges", 0), ("1", 33), ("24 000,00", 38), ("9 000,00", 53)])
    assert slots(layout, "Emprunts") == slots(layout, "Clients") == "ambiguous"
    # The title « Budget » is under no amount, so « 796 000 » is not known to be the budget
    layout = placed([("PASSIF", 0), ("N", 34), ("N-1", 49), ("Budget", 57)], [("Total", 0), ("1 945 800", 34), ("796 000", 57)])
    assert slots(layout, "Total") == "ambiguous"


@pytest.mark.unit
def test_a_minus_sign_printed_on_the_left_of_the_cell_is_not_lost():
    """« Comptabilité » format of a spreadsheet: a loss was read as a profit."""
    layout = placed([("31/12/2025", 86), ("31/12/2024", 125)], [("Ventes", 0), ("7 200 000,00 €", 82), ("6 000 000,00 €", 121)],
                    [("Résultat financier", 0), ("-", 64), ("23 000,00 €", 86), ("-", 103), ("8 000,00 €", 127)],
                    [("Résultat net", 0), ("-", 64), ("1 310 500,00 €", 81), ("189 000,00 €", 124)])
    assert slots(layout, "Ventes") == (7200000, 6000000)
    assert slots(layout, "Résultat net") == slots(layout, "Résultat financier") == "ambiguous"
    # Even if another line has its sign in one piece: this dash is in no column
    layout = placed([("31/12/2025", 86), ("31/12/2024", 125)], [("Ventes", 0), ("7 200 000,00 €", 82), ("6 000 000,00 €", 121)],
                    [("Impôt", 0), ("-10 500,00 €", 85), ("63 000,00 €", 125)], [("Résultat net", 0), ("-", 64), ("1 310 500,00 €", 81)])
    assert slots(layout, "Impôt") == (-10500, 63000)
    assert slots(layout, "Résultat net") == "ambiguous"
    # After the last amount, a dash cannot be its sign
    layout = placed([("31/12/2025", 82), ("31/12/2024", 115)], [("Résultat net", 0), ("-", 67), ("1 310 500", 84), ("189 000", 120)],
                    [("Provisions", 0), ("45 000", 89), ("-", 132)])
    assert slots(layout, "Provisions") == (45000, EMPTY)


@pytest.mark.unit
@pytest.mark.parametrize("titles", [[("31/12/2025", 40), ("31/12/2024", 56)], [("Notes", 40), ("31/12/2024", 56)]])
def test_a_sign_printed_apart_is_not_a_nil_amount_of_the_column_before(titles):
    """Beside labels in capitals the columns are close: the sign of the last amount stands at the end of the one before."""
    table = [("ACTIF", 0), *titles], [("VENTES", 0), ("7 200 000,00 €", 38), ("6 000 000,00 €", 54)], [("RÉSULTAT NET", 0), ("-", 52), ("1 310 500,00 €", 54)]
    assert slots(placed(*table), "RÉSULTAT NET") == "ambiguous"
    # The mark of a note and a variation do not tell how the amounts of a year are written
    other = [("STOCKS", 0), ("2025", 30), ("Variation", 50)], [("Marchandises (1)", 0), ("300 000", 28), ("-75", 55)], [("Renvois", 0), ("(1)", 80)]
    assert slots(placed(*table, *other), "RÉSULTAT NET") == "ambiguous"


@pytest.mark.unit
def test_a_dash_under_a_year_is_still_a_nil_amount():
    """Only if the document prints its negative amounts in one piece: « (23) », « -8 000 »."""
    lines = [("k€", 0), ("2024", 26), ("2025", 36)], [("Ventes", 0), ("6 000", 25), ("7 200", 35)], [("Découvert", 0), ("-", 30), ("636", 37)]
    assert slots(placed(*lines, [("Résultat financier", 0), ("(8)", 28), ("(23)", 38)]), "Découvert") == (636, DASH)
    assert slots(placed(*lines), "Découvert") == "ambiguous"
    # Nothing follows the last dash: it is not a sign
    assert slots(placed(*lines, [("Provisions", 0), ("45", 28), ("-", 40)]), "Provisions") == (DASH, 45)
    # In the column, but on the right of its short title; then under a title whose column has dashes only
    layout = placed([("k€", 0), ("N", 40), ("N-1", 60)], [("Ventes", 0), ("1 588 800", 36), ("669 800", 58)], [("Impôt", 0), ("-", 46), ("45 000", 59)],
                    [("Résultat financier", 0), ("-23 000", 38), ("-8 000", 60)])
    assert slots(layout, "Impôt") == (DASH, 45000)
    layout = placed([("k€", 0), ("2024", 60), ("2025", 80)], [("Ventes", 0), ("-", 62), ("7 200 000", 78)], [("Découvert", 0), ("-", 62), ("635 900", 80)],
                    [("Résultat financier", 0), ("-", 62), ("-23 000", 80)])
    assert slots(layout, "Découvert") == (635900, DASH)


@pytest.mark.unit
def test_an_untitled_column_between_the_years_is_never_a_year():
    layout = placed([("Poste", 0), ("Exercice N", 33), ("Exercice N-1", 57)], [("IMPÔT", 0), ("-52 500", 48)],
                    [("PRODUITS", 0), ("7 220 000", 34), ("1 205 000", 45), ("6 015 000", 60)],
                    [("CLIENTS", 0), ("919 000", 47), ("669 800", 62)], [("CAPITAL", 0), ("200 000", 36), ("200 000", 62)],
                    [("BRUT", 0), ("345 000", 36), ("-20 000", 48), ("365 000", 62)])
    assert slots(layout, "IMPÔT") == slots(layout, "CLIENTS") == "ambiguous"    # variations, N is blank
    assert slots(layout, "CAPITAL") == (200000, 200000)


@pytest.mark.unit
def test_close_columns_beside_labels_in_capitals_are_two_columns():
    layout = placed([("ACTIF", 0), ("Exercice N", 37), ("Exercice N-1", 50)],
                    [("CHARGES EXTERNES", 0), ("400 000,00", 37), ("330 000,00", 52)],
                    [("PRODUITS", 0), ("7 220 000,00", 36), ("6 015 000,00", 50)],
                    [("RÉSULTAT FINANCIER", 0), ("-23 000,00", 38), ("-8 000,00", 54)])
    assert slots(layout, "PRODUITS") == (7220000, 6015000)
    assert slots(layout, "RÉSULTAT FINANCIER") == (-23000, -8000)


@pytest.mark.unit
def test_lines_of_another_table_do_not_hide_the_table_above_them():
    table = [[(label, 0), ("590 500,00", 87), ("619 000,00", 110)] for label in ("Capital", "Dettes", "Clients", "Stocks")]
    layout = placed([("ACTIF", 0), ("Exercice N", 87), ("Exercice N-1", 108)], *table, [("Total", 0), ("2 290 800,00", 85), ("1 514 800,00", 107)],
                    [("Échéancier", 0), ("2 290 800,00", 95), ("45 000,00", 133), ("5,00", 199)])
    assert slots(layout, "Capital") == (590500, 619000)
    assert slots(layout, "Total") == (2290800, 1514800)
    assert slots(layout, "Échéancier") == "ambiguous"
    # Short titles, at the right end of the amounts: the last line does not take « N » from them
    layout = placed([("ACTIF", 0), ("N", 111), ("N-1", 145)], [("Achats", 0), ("5 760 000,00", 98), ("4 500 000,00", 134)],
                    [("Impôts", 0), ("50 000,00", 101), ("45 000,00", 138)], [("Total", 0), ("2 290 800,00", 98), ("1 514 800,00", 134)],
                    [("Échéancier", 0), ("1 200,00", 61), ("2 290 800,00", 105)])
    assert slots(layout, "Achats") == (5760000, 4500000)


@pytest.mark.unit
def test_a_note_number_beside_an_amount_is_not_part_of_it():
    layout = placed([("ACTIF", 0), ("31/12/2025", 38), ("31/12/2024", 50)], [("Résultat", 0), ("14 1 945 800", 35), ("260 000", 50)],
                    [("Immobilisations", 0), ("22 345 000", 35), ("365 000", 50)], [("Capital", 0), ("590 500", 38), ("619 000", 50)])
    assert slots(layout, "Immobilisations") == "ambiguous"      # note 22, 345 000 €
    assert slots(layout, "Capital") == (590500, 619000)


@pytest.mark.unit
def test_a_note_number_joined_to_an_amount_is_found_with_the_other_notes():
    layout = placed([("ACTIF", 0), ("31/12/2025", 32), ("31/12/2024", 47)], [("Clients", 0), ("8", 29), ("65 000", 32), ("260 000", 47)],
                    [("Stocks", 0), ("281 945 800", 29), ("1 149 800", 47)], [("Capital", 0), ("150 000", 32), ("200 000", 47)])
    assert slots(layout, "Stocks") == slots(layout, "Clients") == "ambiguous"       # note 28, 1 945 800 €
    assert slots(layout, "Capital") == (150000, 200000)
    # A nil amount in a column aligned on the left is not a note: nothing follows it before the end of the column
    layout = placed([("ACTIF", 0), ("2025", 32), ("2024", 47)], [("Clients", 0), ("1 588 800", 32), ("669 800", 47)],
                    [("Découvert", 0), ("635 900", 32), ("0", 47)], [("Provisions", 0), ("0", 32), ("12 000", 47)])
    assert (slots(layout, "Clients"), slots(layout, "Provisions")) == ((1588800, 669800), (0, 12000))


@pytest.mark.unit
def test_two_amounts_read_as_one_are_not_an_amount():
    assert parse_amount("895 800 804 500") is parse_amount("-20 000 330 000 €") is INVALID
    assert parse_amount("9 999 999 999,00") == 9999999999


@pytest.mark.unit
def test_amounts_that_move_with_their_label_are_in_no_column():
    """Some programs draw a whole line at once: the place of an amount says nothing of its year."""
    names = ["Clients", "Emprunts bancaires", "Dettes fiscales et sociales", "Autres dettes", "Total", "Dettes fournisseurs"]
    lines = [[(name, 0), ("345 000", len(name) + 9), ("260 000", len(name) + 22)] for name in names]
    layout = placed([("ACTIF", 0), ("Net N", 31), ("Net N-1", 43)], *lines, [("Découvert", 0), ("635 900", 32)])
    assert {slots(layout, row.label) for row in layout.rows.values()} == {"ambiguous"}


@pytest.mark.unit
def test_a_page_full_of_scattered_numbers_is_refused_without_a_long_computation():
    lines = [[(f"Ligne {i}", 0), ("1 588 800", 20 + 3 * i), ("669 800", 40 + 7 * i)] for i in range(400)]
    layout = placed([("ACTIF", 0), ("N", 31), ("N-1", 43)], *lines)
    assert {slots(layout, row.label) for row in layout.rows.values()} == {"ambiguous"}
    assert _columns([[(20 * i, 9)] for i in range(MAX_PLACES + 1)]) == []       # not even looked at
    assert len(_columns([[(20 * i, 9)] for i in range(MAX_PLACES)])) == MAX_COLUMNS


@pytest.mark.unit
@pytest.mark.parametrize("titles", [
    [("Exercice clos le 31/12/2025 Exercice clos le 31/12/2024", 30)],      # two titles read as one
    [("Exercice N Exercice N-1", 38)], [("Net NNet N-1", 38)], [("Exercice précédent", 32), ("Exercice", 62)],
    [("Budget 2026", 35), ("Prévisionnel 2027", 57)],
])
def test_titles_that_name_no_known_year_give_no_year(titles):
    above = [[("ACTIF", 0), ("2025", 40), ("2024", 65)], [("Clients", 0), ("1 588 800", 35), ("669 800", 62)]]
    layout = placed(*above, [("PASSIF", 0), *titles], [("Dettes", 0), ("694 400", 37), ("495 800", 62)], [("Découvert", 0), ("635 900", 62)])
    assert slots(layout, "Clients") == (1588800, 669800)
    assert slots(layout, "Dettes") == slots(layout, "Découvert") == "ambiguous"     # not the years of the table above


@pytest.mark.unit
@pytest.mark.parametrize("title", ["Exercice clos le 31/12/2025 Exercice clos le 31/12/2024", "Exercice N Exercice N-1",
                                   "31/12/2025 31/12/2024", "N N-1", "Net NNet N-1", "Exercice NExercice N-1"])
def test_two_titles_read_as_one_are_no_title(title):
    layout = placed([("ACTIF", 0), (title, 30)], [("Total", 0), ("7 220 000", 30), ("6 015 000", 41)], [("Capital", 0), ("590 500", 31)],
                    [("Découvert", 0), ("12 345", 42)])
    assert slots(layout, "Capital") == slots(layout, "Découvert") == "ambiguous"
    assert classify_header_cell("Exercice du 01/01/2025 au 31/12/2025") == classify_header_cell("Exercice 2025-2026") == ("year", 2025)


@pytest.mark.unit
def test_a_line_of_text_does_not_end_the_table_above_it():
    layout = placed([("ACTIF", 0), ("2025", 40), ("2024", 65)], [("Exercice de 12 mois", 0), ("page 2", 60)], [("Clients", 0), ("1 588 800", 35), ("669 800", 62)])
    assert slots(layout, "Clients") == (1588800, 669800)


@pytest.mark.unit
def test_a_budget_beside_the_years_is_never_a_year():
    layout = placed([("CHARGES", 0), ("2025", 40), ("Budget 2026", 58)], [("Loyers", 0), ("120 000", 37), ("125 000", 62)], [("Primes", 0), ("9 000", 39)])
    assert (slots(layout, "Loyers"), slots(layout, "Primes")) == ("ambiguous", (9000, EMPTY))
    # The corner of the table is empty: « Budget » is not the title of the labels
    layout = placed([("Budget", 22), ("2025", 33), ("2024", 42)], [("CLIENTS", 0), ("5 000,00", 25), ("40 000,00", 38)],
                    [("TOTAL", 0), ("776 000,00", 23)])
    assert slots(layout, "CLIENTS") == slots(layout, "TOTAL") == "ambiguous"


@pytest.mark.unit
def test_a_column_of_numbers_and_the_date_of_the_printing_are_not_years():
    layout = placed([("Bilan", 0), ("Exercice clos le 31/12/2025", 20), ("Édité le 12/02/2026", 60)], [("Clients", 0), ("1 588 800", 35), ("669 800", 62)],
                    [("ACTIF", 0), ("N°", 25), ("2025", 40)], [("Stocks", 0), ("7", 26), ("300 000", 38)])
    assert slots(layout, "Clients") == "ambiguous"
    assert slots(layout, "Stocks") == (300000, EMPTY)


@pytest.mark.unit
def test_a_line_that_starts_with_net_above_one_year_is_not_its_title():
    layout = placed([("Montants nets en euros", 0)], [("ACTIF", 0), ("2025", 76)], [("Clients", 0), ("1 588 800", 71)])
    assert slots(layout, "Clients") == (1588800, EMPTY)


# 3. The matrix ------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def readings():
    return matrix.measure()


@pytest.mark.integration
def test_no_layout_gives_a_wrong_value(readings):
    for name, reading in readings.items():
        assert reading.count(matrix.WRONG) == 0, (name, reading.said)
        assert len(reading.results) == 79


@pytest.mark.integration
def test_what_is_not_read_is_what_the_document_does_not_print(readings):
    def not_read(name):
        return {place for place, outcome in readings[name].results.items() if outcome == matrix.NOT_READ}

    overdraft = ("balance_sheet.liabilities.bank_overdrafts", "n_minus_1")   # zero: a blank or a dash
    split = {path for path, sources in matrix.DOCUMENTS["accountant_booklet"].sources.items() if len(sources) == 2}
    assert len(split) == 4
    assert not_read(matrix.DEMO) == not_read("bank_file") == set()
    assert not_read("management_sheet") == {overdraft}
    assert not_read("accountant_booklet") == {
        overdraft, ("document.fiscal_years.n_minus_1", ""), *((path, period) for path in split for period in PERIODS)}


@pytest.mark.integration
def test_the_indicators_are_those_of_the_demo(readings):
    demo = readings[matrix.DEMO]
    assert len(demo.indicators) == 12
    for name in LAYOUTS:
        assert matrix.largest_gap(readings[name], demo) <= (0.2 if name == "management_sheet" else 0), name
    lost = set(demo.indicators) - set(readings["accountant_booklet"].indicators)
    assert lost == {"profitability.gross_margin_pct", "efficiency.inventory_days", "efficiency.payables_days"}
    assert len(readings["management_sheet"].indicators) == len(readings["bank_file"].indicators) == 12


@pytest.mark.integration
@pytest.mark.parametrize("name", matrix.DOCUMENTS)
def test_the_consistency_checks_find_nothing_wrong(name):
    document = matrix.DOCUMENTS[name]
    result = matrix.extract_balance_sheet(document.path, matrix.perfect_reader(document))
    assert [found for found in validate(result.balance_sheet) if found["severity"] == ERROR] == []


@pytest.mark.integration
def test_the_document_holds_the_measured_tables(readings):
    text = matrix.REPORT.read_text(encoding="utf-8")
    assert matrix.with_blocks(text, "code", matrix.blocks(readings)) == text, \
        "run: python jarvis_tests/extraction_matrix.py --write"


@pytest.mark.unit
def test_a_line_taken_for_another_is_counted_wrong():
    document = matrix.DOCUMENTS[matrix.DEMO]
    reader = matrix.perfect_reader(document)
    cash, stock = "balance_sheet.assets.cash", "balance_sheet.assets.inventories"
    reader.fields[cash], reader.fields[stock] = reader.fields[stock], reader.fields[cash]
    reading = matrix.read(document, reader)
    assert {place for place, outcome in reading.results.items() if outcome == matrix.WRONG} == {
        (path, period) for path in (cash, stock) for period in PERIODS}
    assert reading.refused == set()     # their sum does not change: the checks cannot see it
    reader.fields[cash], reader.fields["income_statement.revenue"] = reader.fields["income_statement.revenue"], None
    assert (cash, "n") in matrix.read(document, reader).refused
    assert "stopped by the consistency checks" in matrix.summary_table(
        {matrix.DEMO: matrix.read(document, reader)})


@pytest.mark.unit
def test_the_right_amount_of_another_line_is_not_right():
    document = matrix.DOCUMENTS["accountant_booklet"]
    reader = matrix.perfect_reader(document)
    reader.fields["income_statement.revenue"] = "@Ventes de marchandises"    # the same amounts, one line above
    reading = matrix.read(document, reader)
    assert reading.results["income_statement.revenue", "n"] == matrix.WRONG
    assert "Ventes de marchandises, p. 1" in reading.said["income_statement.revenue", "n"]


@pytest.mark.unit
def test_a_refused_document_is_a_document_not_read_and_a_dead_provider_stops_the_measure():
    document = matrix.DOCUMENTS[matrix.DEMO]
    unreadable = MappingLLM({}, before=["rien", "rien"])
    assert matrix.read(document, unreadable).count(matrix.NOT_READ) == 79

    class DeadModel(MappingLLM):
        def complete(self, messages, params=None, tools=None):
            raise ProviderHTTPError(401)

    with pytest.raises(ModelUnavailableError):
        matrix.read(document, DeadModel({}))


@pytest.mark.unit
def test_the_tables_are_written_between_their_markers():
    text = "a\n<!-- code:x -->\nold\n<!-- /code:x -->\nb\n"
    assert matrix.with_blocks(text, "code", {"x": "| new |"}) == "a\n<!-- code:x -->\n| new |\n<!-- /code:x -->\nb\n"
    with pytest.raises(ValueError, match="Repère absent"):
        matrix.with_blocks(text, "model", {"x": "| new |"})


# 4. Known failures (docs/EXTRACTION_MATRIX.md, « What is still not read ») ------------------------


@pytest.mark.integration
@pytest.mark.parametrize("cells", [("BX", "1 600 000", "BY", "11 200", "1 588 800"), ("1.588.800", "669.800", "", "", ""),
                                   ("1,588,800", "669,800", "", "", "")])
def test_a_tax_return_and_other_number_formats_are_refused(cells):
    layout = printed(("", "", "Brut", "", "Amort.", "Net N"), lines=[("Clients", *cells)],
                     columns=(230, 300, 340, 410, 480))
    assert layout.rows == {}


@pytest.mark.integration
def test_a_document_without_a_readable_table_is_refused_in_words(tmp_path):
    table = Table("", (("", "N", "N-1"),), (330, 430), (Line("Clients", ("1.588.800", "669.800")),))
    with pytest.raises(NoStatementTableError, match="aucun tableau"):
        matrix.extract_balance_sheet(draw(Layout("test", INTRO, ((table,),), {})), MappingLLM({}))
    with pytest.raises(ScannedPdfError, match="images"):
        matrix.extract_balance_sheet(make_blank_pdf(1), MappingLLM({}))


@pytest.mark.unit
def test_the_box_numbers_of_the_simplified_tax_return_make_its_lines_ambiguous():
    layout = printed(("ACTIF", "", "Brut", "", "Amort.", "Net N", "Net N-1"), columns=(200, 270, 300, 360, 430, 500),
                     lines=[("Clients", "068", "1 600 000", "070", "11 200", "1 588 800", "669 800")])
    assert slots(layout, "Clients") == "ambiguous"


@pytest.mark.unit
def test_titles_printed_on_the_first_page_only_make_the_next_lines_ambiguous():
    first = Table("", (("", "N", "N-1"),), (330, 430), (Line("Clients", ("1 588 800", "669 800")),))
    layout = printed(lines=(), pages=((first,), (Table("", (), (330, 430), (Line("Caisse", ("12 000", "180 000")),)),)))
    assert slots(layout, "Clients") == (1588800, 669800)
    assert slots(layout, "Caisse") == "ambiguous"


@pytest.mark.unit
def test_a_label_on_two_lines_keeps_the_part_beside_the_amounts():
    layout = printed(("", "N", "N-1"), lines=[("TOTAL DE L'ACTIF", "345 000", "365 000"), ("IMMOBILISÉ", "", "")])
    assert slots(layout, "TOTAL DE L'ACTIF") == (345000, 365000)
    assert [text.text for text in layout.texts.values()][-1] == "IMMOBILISÉ"     # the model sees both, in order


@pytest.mark.unit
@pytest.mark.parametrize("second_line", [[], [("Brut", 25), ("Net", 43), ("Net", 63), ("Net", 123), ("Net", 143)]])
def test_two_tables_side_by_side_need_a_title_for_the_labels_of_the_second(second_line):
    dates = [("31/12/2025", 40), ("31/12/2024", 60), ("PASSIF", 80), ("31/12/2025", 120), ("31/12/2024", 140)]
    row = [("Clients", 0), ("1 588 800", 38), ("669 800", 60), ("Dettes", 80), ("694 400", 120), ("495 800", 140)]
    layout = placed([("ACTIF", 0), *dates], second_line, row)
    assert (slots(layout, "Clients"), slots(layout, "Dettes")) == ((1588800, 669800), (694400, 495800))
    layout = placed([*dates[:2], *dates[3:]], second_line, row)
    assert {slots(layout, row.label) for row in layout.rows.values()} <= {"ambiguous"}


@pytest.mark.unit
@pytest.mark.parametrize("unit", ["francs suisses", "milliers"])
def test_another_currency_or_half_a_unit_gives_no_unit_so_no_indicator(unit):
    intro = (COMPANY, f"Exercices clos le 31/12/2025 et le 31/12/2024. Montants en {unit}.")
    layout = printed(("", "N", "N-1"), lines=[("Clients", "1 588 800", "669 800")], intro=intro)
    assert read_metadata(layout).unit_multiplier["status"] == "missing"


# 5. Random layouts --------------------------------------------------------------------------------

YEARS = [("N", "N-1"), ("N (2025)", "N-1 (2024)"), ("Exercice N", "Exercice N-1"), ("31/12/2025", "31/12/2024"),
         ("2025", "2024"), ("Net N", "Net N-1")]
FORMS = [amount, lambda v: amount(v) + ",00", lambda v: amount(v).replace(" ", "\xa0") + " €",
         lambda v: f"({amount(-v)})" if v < 0 else amount(v)]


def short_name(path: str) -> str:
    return path.rpartition(".")[2]


def random_layout(seed: int) -> Layout:
    """The 37 lines in a random order of tables, columns and years, with a random form of the amounts."""
    pick = random.Random(seed)
    form, font, titles = pick.choice(FORMS), pick.choice([6, 7, 8, 9, 10]), list(pick.choice(YEARS))
    years = list(zip(titles, (0, 1), strict=True))
    columns = years if pick.random() < .7 else years[::-1]
    gross, notes = pick.random() < .4, pick.random() < .3
    if gross:
        columns = [("Brut", "gross"), ("Amort.", "less"), *columns]
    if notes:
        columns = [("Notes", "note"), *columns]
    columns += [column for column in (("Variation", "change"), ("%", "percent")) if pick.random() < .3]

    def cell(kind, path):
        now, before = ACCOUNTS[path]
        percent = f"{(now - before) / abs(before) * 100:+.1f} %".replace(".", ",") if before else ""
        return {0: form(now), 1: form(before), "gross": form(abs(now) + 1500), "less": form(1500),
                "note": pick.choice(["", "4"]), "change": form(now - before), "percent": percent}[kind]

    names = [name for name, _kind in columns]
    step = max(text_width(text, font) for text in (*names, form(7_220_000))) + pick.uniform(8, 25)
    edges = tuple(230 + step * (number + 1) for number in range(len(columns)))
    two_lines = gross and pick.random() < .5
    headers = [("Poste", *names)]
    if two_lines:
        headers = [("", *("" if kind not in (0, 1) else name for name, kind in columns)),
                   ("Poste", *("Net" if kind in (0, 1) else name for name, kind in columns))]
    groups = [[path for path in ACCOUNTS if path.startswith(start)] for start in
              ("balance_sheet.assets", "balance_sheet.equity", "balance_sheet.liabilities", "balance_sheet.total",
               "income_statement")]
    pick.shuffle(groups)
    tables = [Table("", tuple(headers), edges, tuple(
        Line(short_name(path), tuple(cell(kind, path) for _name, kind in columns)) for path in paths)) for paths in groups]
    return Layout(f"random_{seed}", INTRO, tuple((table,) for table in tables), ACCOUNTS,
                  size=(max(595, edges[-1] + 20), 842), font=font)


@pytest.mark.integration
@pytest.mark.parametrize("seed", range(40))
def test_random_layouts_never_give_a_wrong_amount(seed):
    layout = random_layout(seed)
    rows = {row.label: row for row in parse_layout(read_lines(draw(layout))).rows.values()}
    read = {(path, period): rows[path].slots.get(period) for path in rows for period in PERIODS}
    right = {(short_name(path), period): value for path, pair in ACCOUNTS.items()
             for period, value in zip(PERIODS, pair, strict=True)}
    assert set(rows) == {name for name, _period in right}
    assert {place for place, value in read.items() if is_number(value) and value != right[place]} == set()
    assert sum(is_number(value) for value in read.values()) >= len(right) - 2
