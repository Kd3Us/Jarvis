"""The accounts of data/bilan.pdf printed in three other ways (DAT-03). Fictitious company.

The figures never change, the way to print them does: order of the statements and of the lines, labels,
abbreviations, columns, unit, form of the amounts. ``extraction_matrix.py`` measures what the extraction
reads in each of them; the result is docs/EXTRACTION_MATRIX.md. Like pdf_samples.py, not a test file.

    python jarvis_tests/layout_pdfs.py            # writes jarvis_tests/fixtures/layouts/*.pdf
    python jarvis_tests/layout_pdfs.py --check    # 0 if they are up to date, else 1

- ``accountant_booklet``: annual accounts as an accountant prints them. Income statement first, labels of
  the French chart of accounts, cents, titles of the columns on two lines (« Brut, Amort., Net, Net »
  under the closing dates), four fields printed as two lines, nothing printed for a zero.
- ``management_sheet``: one page kept by the owner. Abbreviations, thousands of euros, 2024 before 2025,
  a column of variations, brackets for a loss, a dash for a zero, most liquid lines first.
- ``bank_file``: a landscape page, liabilities and assets side by side, words of a bank, « € » after every
  amount and no other mention of the unit, a column of note numbers.
"""

from __future__ import annotations

import argparse
import json
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))  # run as a script; pytest.ini does it for the tests

from make_bilan_pdf import (
    COMPANY,
    PAGE_HEIGHT,
    PAGE_WIDTH,
    amount,
    pdf_string,
    write_pdf,
)

FOLDER = Path(__file__).resolve().parent / "fixtures" / "layouts"
DEMO_SHEET = Path(__file__).resolve().parent / "fixtures" / "balance_sheet_demo.json"
PRODUCER = "Echo jarvis_tests/layout_pdfs.py"
FICTITIOUS = "Entreprise fictive."

ASSETS, EQUITY = "balance_sheet.assets.", "balance_sheet.equity."
DEBTS, INCOME = "balance_sheet.liabilities.", "income_statement."
LEFT = 50
# Helvetica widths in 1/1000 em (an accent changes nothing), to align the amounts on the right
WIDTHS = {char: width for width, chars in {
    222: "ijl’", 278: " \xa0,./:ftI", 333: "()-r", 500: "Jcksvxyz", 556: "0123456789€–Labdeghnopqu", 584: "+",
    611: "FTZ", 667: "ABEKPSVXY", 722: "CDHNRUw", 778: "GOQ", 833: "Mm", 889: "%",
}.items() for char in chars}


@dataclass(frozen=True)
class Line:
    label: str
    cells: tuple[str, ...]      # as printed, one per column, "" for a blank cell
    field: str = ""             # line of CTR-01, "" when the schema has none
    bold: bool = False


@dataclass(frozen=True)
class Table:
    title: str
    headers: tuple[tuple[str, ...], ...]    # one or two lines; the first cell is above the labels
    columns: tuple[float, ...]              # right edge of each column of amounts, in points
    lines: tuple[Line, ...]
    left: float = LEFT
    top: float | None = None                # None: under the previous table


@dataclass(frozen=True)
class Layout:
    """A PDF, and what a reader would write in CTR-01 after reading it."""

    name: str
    intro: tuple[str, ...]
    pages: tuple[tuple[Table, ...], ...]
    amounts: dict[str, tuple[int, int]]     # line of CTR-01 -> (N, N-1), in the unit of the document
    unit: int = 1
    size: tuple[float, float] = (PAGE_WIDTH, PAGE_HEIGHT)
    font: float = 8
    step: float = 14

    def sources(self) -> dict[str, list[tuple[int, str]]]:
        """Line of CTR-01 -> (page, label) of the lines that print it (two when the amount is split)."""
        found: dict[str, list[tuple[int, str]]] = {}
        for number, tables in enumerate(self.pages, start=1):
            for line in (line for table in tables for line in table.lines if line.field):
                found.setdefault(line.field, []).append((number, line.label))
        return found


def demo_accounts() -> dict[str, tuple[int, int]]:
    """Line of CTR-01 -> (N, N-1) of data/bilan.pdf, from its fixture (DAT-11)."""
    sheet = json.loads(DEMO_SHEET.read_text(encoding="utf-8"))
    accounts: dict[str, tuple[int, int]] = {}

    def walk(node: dict, path: str) -> None:
        for key, child in node.items():
            if set(child) == {"n", "n_minus_1"}:
                accounts[path + key] = (child["n"]["value"], child["n_minus_1"]["value"])
            else:
                walk(child, f"{path}{key}.")

    walk(sheet["balance_sheet"], "balance_sheet.")
    walk(sheet["income_statement"], INCOME)
    return accounts


ACCOUNTS = demo_accounts()


# --- 1. The booklet of an accountant ------------------------------------------------------------


def _cents(value: int | None) -> str:
    return "" if not value else amount(value) + ",00"


# Label, field, N, N-1. Two lines for one field: the chart of accounts has no line for their sum
BOOKLET_INCOME = (
    ("Ventes de marchandises", "", 7_200_000, 6_000_000),
    ("Montant net du chiffre d'affaires", INCOME + "revenue", 7_200_000, 6_000_000),
    ("Autres produits", INCOME + "other_operating_income", 20_000, 15_000),
    ("TOTAL DES PRODUITS D'EXPLOITATION", INCOME + "total_operating_income", 7_220_000, 6_015_000),
    ("Achats de marchandises (y compris droits de douane)", INCOME + "cost_of_goods_sold", 5_800_000, 4_480_000),
    ("Variation de stock (marchandises)", INCOME + "cost_of_goods_sold", -40_000, 20_000),
    ("Autres achats et charges externes", INCOME + "external_charges", 400_000, 330_000),
    ("Impôts, taxes et versements assimilés", INCOME + "taxes_other_than_income", 50_000, 45_000),
    ("Salaires et traitements", INCOME + "personnel_costs", 650_000, 605_000),
    ("Charges sociales", INCOME + "personnel_costs", 230_000, 215_000),
    ("Dotations aux amortissements sur immobilisations", INCOME + "depreciation", 65_000, 60_000),
    ("TOTAL DES CHARGES D'EXPLOITATION", INCOME + "total_operating_expenses", 7_155_000, 5_755_000),
    ("RÉSULTAT D'EXPLOITATION", INCOME + "operating_income", 65_000, 260_000),
    ("Autres intérêts et produits assimilés", INCOME + "financial_income", 1_000, 1_000),
    ("Intérêts et charges assimilées", INCOME + "financial_expenses", 24_000, 9_000),
    ("RÉSULTAT FINANCIER", INCOME + "financial_result", -23_000, -8_000),
    ("RÉSULTAT COURANT AVANT IMPÔTS", INCOME + "income_before_tax", 42_000, 252_000),
    ("Impôts sur les bénéfices", INCOME + "income_tax", 10_500, 63_000),
    ("BÉNÉFICE OU PERTE", INCOME + "net_income", 31_500, 189_000),
)
# Label, field, gross and depreciation of N (their difference is the net amount), net amount of N-1
BOOKLET_ASSETS = (
    ("Concessions, brevets et droits similaires", ASSETS + "intangible_assets", 45_000, 25_000, 20_000),
    ("Installations techniques, matériel et outillage", ASSETS + "tangible_assets_net", 520_000, 310_000, 225_000),
    ("Autres immobilisations corporelles", ASSETS + "tangible_assets_net", 190_000, 90_000, 105_000),
    ("Autres immobilisations financières", ASSETS + "financial_assets", 15_000, 0, 15_000),
    ("TOTAL DE L'ACTIF IMMOBILISÉ", ASSETS + "total_fixed_assets", 770_000, 425_000, 365_000),
    ("Marchandises", ASSETS + "inventories", 300_000, 0, 260_000),
    ("Clients et comptes rattachés", ASSETS + "trade_receivables", 1_600_000, 11_200, 669_800),
    ("Autres créances", ASSETS + "other_receivables", 45_000, 0, 40_000),
    ("Disponibilités", ASSETS + "cash", 12_000, 0, 180_000),
    ("TOTAL DE L'ACTIF CIRCULANT", ASSETS + "total_current_assets", 1_957_000, 11_200, 1_149_800),
    ("TOTAL DE L'ACTIF", ASSETS + "total_assets", 2_727_000, 436_200, 1_514_800),
)
BOOKLET_LIABILITIES = (
    ("Capital social ou individuel", EQUITY + "share_capital", 200_000, 200_000),
    ("Réserve légale", EQUITY + "reserves", 20_000, 20_000),
    ("Autres réserves", EQUITY + "reserves", 339_000, 210_000),
    ("RÉSULTAT DE L'EXERCICE (bénéfice ou perte)", EQUITY + "net_income_for_year", 31_500, 189_000),
    ("TOTAL DES CAPITAUX PROPRES", EQUITY + "total_equity", 590_500, 619_000),
    ("Emprunts et dettes auprès des établissements de crédit", DEBTS + "bank_loans", 150_000, 200_000),
    ("Concours bancaires courants", DEBTS + "bank_overdrafts", 635_900, 0),
    ("Dettes fournisseurs et comptes rattachés", DEBTS + "trade_payables", 694_400, 495_800),
    ("Dettes fiscales et sociales", DEBTS + "tax_and_social_liabilities", 190_000, 175_000),
    ("Autres dettes", DEBTS + "other_liabilities", 30_000, 25_000),
    ("TOTAL DES DETTES", DEBTS + "total_liabilities", 1_700_300, 895_800),
    ("TOTAL DU PASSIF", "balance_sheet.total_equity_and_liabilities", 2_290_800, 1_514_800),
)


def _booklet() -> Layout:
    def two(rows):
        return tuple(Line(label, (_cents(n), _cents(n1)), path, label.isupper()) for label, path, n, n1 in rows)

    assets = tuple(Line(label, (_cents(gross), _cents(less), _cents(gross - less), _cents(n1)), path, label.isupper())
                   for label, path, gross, less, n1 in BOOKLET_ASSETS)
    dates = ("", "31/12/2025", "31/12/2024")
    return Layout(
        name="accountant_booklet",
        intro=(COMPANY, "Comptes annuels – Exercice clos le 31/12/2025 – Présentés en euros", FICTITIOUS),
        pages=(
            (Table("COMPTE DE RÉSULTAT", (dates,), (450, 545), two(BOOKLET_INCOME)),),
            (Table("BILAN – ACTIF", (("", "", "31/12/2025", "", "31/12/2024"),
                                     ("", "Brut", "Amort. et prov.", "Net", "Net")),
                   (330, 405, 475, 545), assets),),
            (Table("BILAN – PASSIF", (dates,), (450, 545), two(BOOKLET_LIABILITIES)),),
        ),
        amounts=ACCOUNTS,
    )


# --- 2. The sheet of the owner ------------------------------------------------------------------

SHEET_INCOME = (
    ("CA net", INCOME + "revenue"), ("Aut. prod. expl.", INCOME + "other_operating_income"),
    ("Tot. prod. expl.", INCOME + "total_operating_income"),
    ("Achats conso. march.", INCOME + "cost_of_goods_sold"),
    ("Aut. achats et ch. ext.", INCOME + "external_charges"),
    ("Imp. et taxes", INCOME + "taxes_other_than_income"),
    ("Sal. et ch. soc.", INCOME + "personnel_costs"), ("Dot. amort.", INCOME + "depreciation"),
    ("Tot. ch. expl.", INCOME + "total_operating_expenses"), ("Rés. expl.", INCOME + "operating_income"),
    ("Prod. fin.", INCOME + "financial_income"), ("Ch. fin.", INCOME + "financial_expenses"),
    ("Rés. fin.", INCOME + "financial_result"), ("RCAI", INCOME + "income_before_tax"),
    ("IS", INCOME + "income_tax"), ("Rés. net", INCOME + "net_income"),
)
SHEET_ASSETS = (
    ("Tréso.", ASSETS + "cash"), ("Créances clts", ASSETS + "trade_receivables"),
    ("Aut. créances", ASSETS + "other_receivables"), ("Stocks march.", ASSETS + "inventories"),
    ("Tot. actif circ.", ASSETS + "total_current_assets"), ("Immo. incorp.", ASSETS + "intangible_assets"),
    ("Immo. corp. nettes", ASSETS + "tangible_assets_net"), ("Immo. fin.", ASSETS + "financial_assets"),
    ("Tot. immo.", ASSETS + "total_fixed_assets"), ("Tot. actif", ASSETS + "total_assets"),
)
SHEET_LIABILITIES = (
    ("Dettes fourn.", DEBTS + "trade_payables"), ("Dettes fisc. et soc.", DEBTS + "tax_and_social_liabilities"),
    ("Découvert bq", DEBTS + "bank_overdrafts"), ("Aut. dettes", DEBTS + "other_liabilities"),
    ("Empr. bq", DEBTS + "bank_loans"), ("Tot. dettes", DEBTS + "total_liabilities"),
    ("Cap. social", EQUITY + "share_capital"), ("Rés. antérieures", EQUITY + "reserves"),
    ("Rés. de l'ex.", EQUITY + "net_income_for_year"), ("Tot. cap. propres", EQUITY + "total_equity"),
    ("Tot. passif", "balance_sheet.total_equity_and_liabilities"),
)


def thousands(value: int) -> int:
    """Rounded to the nearest thousand, half away from zero."""
    return (abs(value) + 500) // 1000 * (1 if value >= 0 else -1)


def _management() -> Layout:
    def cell(value: int) -> str:
        rounded = thousands(value)
        return "-" if not rounded else f"({amount(-rounded)})" if rounded < 0 else amount(rounded)

    def lines(rows):
        for label, path in rows:
            n, n1 = ACCOUNTS[path]
            change = f"{(n - n1) / abs(n1) * 100:+.1f} %".replace(".", ",") if n1 else ""
            yield Line(label, (cell(n1), cell(n), change), path, label.startswith("Tot."))

    header, columns = (("k€", "2024", "2025", "Var."),), (330, 410, 490)
    return Layout(
        name="management_sheet",
        intro=(COMPANY, "Suivi annuel – exercices clos le 31/12/2024 et le 31/12/2025, en k€", FICTITIOUS),
        pages=((Table("Activité", header, columns, tuple(lines(SHEET_INCOME))),
                Table("Emplois", header, columns, tuple(lines(SHEET_ASSETS))),
                Table("Ressources", header, columns, tuple(lines(SHEET_LIABILITIES)))),),
        amounts={path: (thousands(n), thousands(n1)) for path, (n, n1) in ACCOUNTS.items()},
        unit=1000, step=13.5,
    )


# --- 3. The file of a bank ----------------------------------------------------------------------

BANK_LIABILITIES = (
    ("Capital", EQUITY + "share_capital", "1"), ("Bénéfices mis en réserve", EQUITY + "reserves", ""),
    ("Bénéfice de l'année", EQUITY + "net_income_for_year", ""), ("Fonds propres", EQUITY + "total_equity", ""),
    ("Crédits à moyen terme", DEBTS + "bank_loans", "2"), ("Découverts en banque", DEBTS + "bank_overdrafts", "2"),
    ("Fournisseurs à payer", DEBTS + "trade_payables", ""),
    ("Impôts et salaires à payer", DEBTS + "tax_and_social_liabilities", ""),
    ("Créditeurs divers", DEBTS + "other_liabilities", ""), ("Endettement total", DEBTS + "total_liabilities", ""),
    ("Total des ressources", "balance_sheet.total_equity_and_liabilities", ""),
)
BANK_ASSETS = (
    ("Logiciels et fonds commercial", ASSETS + "intangible_assets", ""),
    ("Matériel et véhicules, nets", ASSETS + "tangible_assets_net", "3"),
    ("Dépôts et cautions", ASSETS + "financial_assets", ""),
    ("Valeurs immobilisées", ASSETS + "total_fixed_assets", ""), ("Marchandises en stock", ASSETS + "inventories", ""),
    ("Factures à encaisser", ASSETS + "trade_receivables", "4"), ("Débiteurs divers", ASSETS + "other_receivables", ""),
    ("Caisse et banques", ASSETS + "cash", ""), ("Valeurs circulantes", ASSETS + "total_current_assets", ""),
    ("Total des emplois", ASSETS + "total_assets", ""),
)
BANK_INCOME = (
    ("Ventes hors taxes", INCOME + "revenue", ""), ("Produits divers", INCOME + "other_operating_income", ""),
    ("Recettes d'exploitation", INCOME + "total_operating_income", ""),
    ("Coût des marchandises vendues", INCOME + "cost_of_goods_sold", ""),
    ("Loyers, transports et services", INCOME + "external_charges", ""),
    ("Taxes diverses", INCOME + "taxes_other_than_income", ""), ("Frais de personnel", INCOME + "personnel_costs", ""),
    ("Usure du matériel", INCOME + "depreciation", ""), ("Dépenses d'exploitation", INCOME + "total_operating_expenses", ""),
    ("Résultat opérationnel", INCOME + "operating_income", ""), ("Revenus de placements", INCOME + "financial_income", ""),
    ("Intérêts payés aux banques", INCOME + "financial_expenses", "2"),
    ("Résultat des opérations financières", INCOME + "financial_result", ""),
    ("Bénéfice avant impôt", INCOME + "income_before_tax", ""), ("Impôt sur les sociétés", INCOME + "income_tax", ""),
    ("Bénéfice net", INCOME + "net_income", ""),
)


def _bank() -> Layout:
    def euros(value: int) -> str:
        return amount(value).replace(" ", "\xa0") + " €"   # no line break inside an amount

    def lines(rows):
        return tuple(Line(label, (note, euros(ACCOUNTS[path][0]), euros(ACCOUNTS[path][1])), path)
                     for label, path, note in rows)

    def header(title):
        return ((title, "Renvois", "31/12/2025", "31/12/2024"),)

    top = 490
    return Layout(
        name="bank_file",
        intro=(COMPANY, "Dossier de financement – Exercice clos le 31/12/2025, comparé à l'exercice clos le 31/12/2024",
               FICTITIOUS),
        pages=((Table("", header("PASSIF"), (230, 310, 385), lines(BANK_LIABILITIES), top=top),
                Table("", header("ACTIF"), (625, 705, 780), lines(BANK_ASSETS), left=445, top=top)),
               (Table("EXPLOITATION", header("PRODUITS ET CHARGES"), (330, 450, 570), lines(BANK_INCOME)),)),
        amounts=ACCOUNTS, size=(PAGE_HEIGHT, PAGE_WIDTH),
    )


# --- drawing ------------------------------------------------------------------------------------


def text_width(text: str, size: float) -> float:
    return sum(WIDTHS[unicodedata.normalize("NFD", char)[0]] for char in text) * size / 1000


def _text(x: float, y: float, text: str, size: float, bold: bool = False) -> bytes:
    return b"BT %s %g Tf %.2f %.2f Td %s Tj ET\n" % (b"/F2" if bold else b"/F1", size, x, y, pdf_string(text))


def _row(table: Table, y: float, cells: tuple[str, ...], size: float, bold: bool) -> bytes:
    """The label on the left, every amount against the right edge of its column."""
    parts = [_text(table.left, y, cells[0], size, bold)] if cells[0] else []
    parts += [_text(right - text_width(cell, size), y, cell, size, bold)
              for right, cell in zip(table.columns, cells[1:], strict=True) if cell]
    return b"".join(parts)


def draw(layout: Layout) -> bytes:
    contents = []
    for number, tables in enumerate(layout.pages):
        y = layout.size[1] - 50
        parts = []
        for text in layout.intro if number == 0 else layout.intro[:1]:
            parts.append(_text(LEFT, y, text, layout.font + 1, bold=text == COMPANY))
            y -= layout.step
        for table in tables:
            y = table.top if table.top is not None else y - layout.step
            if table.title:
                parts.append(_text(table.left, y, table.title, layout.font + 2, bold=True))
                y -= layout.step
            for cells in table.headers:
                parts.append(_row(table, y, cells, layout.font, bold=False))
                y -= layout.step
            for line in table.lines:
                parts.append(_row(table, y, (line.label, *line.cells), layout.font, line.bold))
                y -= layout.step
        contents.append(b"".join(parts))
    return write_pdf(contents, f"{COMPANY} - {layout.name}", PRODUCER, layout.size)


LAYOUTS = {layout.name: layout for layout in (_booklet(), _management(), _bank())}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Génère les trois mises en page de test (entreprise fictive).")
    parser.add_argument("--check", action="store_true", help="vérifie les fichiers sans les écrire (0 = à jour)")
    parser.add_argument("--folder", type=Path, default=FOLDER, help="dossier des PDF")
    args = parser.parse_args(argv)
    outdated = 0
    for name, layout in LAYOUTS.items():
        path, data = args.folder / f"{name}.pdf", draw(layout)
        if args.check:
            same = path.is_file() and path.read_bytes() == data
            outdated += not same
            print(f"{path.name} : {'à jour' if same else 'différent du générateur'}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            print(f"{path.name} : {len(data)} octets écrits")
    return 1 if outdated else 0


if __name__ == "__main__":
    sys.exit(main())
