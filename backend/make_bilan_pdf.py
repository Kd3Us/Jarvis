"""Generate data/bilan.pdf: fictitious annual accounts of Sorvenac Distribution SAS (MVP-21, DAT-11).

Standard library only. The output is reproducible byte for byte (no date, no
random id), written in binary with LF line endings and an exact xref table, so
pypdf reads it without any warning.

    python backend/make_bilan_pdf.py            # writes data/bilan.pdf
    python backend/make_bilan_pdf.py --check    # 0 if data/bilan.pdf is up to date, else 1

Figures: revenue and purchases are the totals of data/internal/ventes_mensuelles.csv,
customer receivables follow the CRM payment delays (both written here by hand and
checked by jarvis_tests/test_bilan_pdf.py); the other items are invented
(data/internal/README.md). The activity is written in plain words, never as an
APE or NAF code: the Benchmark agent has to infer it.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

OUTPUT = Path(__file__).resolve().parents[1] / "data" / "bilan.pdf"


@dataclass(frozen=True)
class Row:
    label: str
    n: int
    n1: int
    bold: bool = False


COMPANY = "Sorvenac Distribution SAS"
PERIOD = (
    "Comptes annuels – exercices clos le 31/12/2025 (N) et le 31/12/2024 (N-1). "
    "Montants en euros. Entreprise fictive."
)
ACTIVITY = (
    "Activité : commerce de gros alimentaire non spécialisé (épicerie, produits frais, surgelés et "
    "boissons), livré depuis un entrepôt lyonnais aux restaurants, cantines, hôtels, traiteurs et "
    "commerces de bouche de la région, avec une vingtaine de salariés."
)
NOTE = (
    "Note : sur le résultat N-1 (189 000 €), 60 000 € ont été distribués en dividendes et "
    "129 000 € mis en réserves, d'où des réserves N de 359 000 €."
)
COLUMNS = ("Poste", "N (2025)", "N-1 (2024)")

ACTIF = (
    Row("Immobilisations incorporelles", 20000, 20000),
    Row("Immobilisations corporelles (nettes)", 310000, 330000),
    Row("Immobilisations financières", 15000, 15000),
    Row("Total actif immobilisé", 345000, 365000, bold=True),
    Row("Stocks de marchandises", 300000, 260000),
    Row("Créances clients", 1588800, 669800),
    Row("Autres créances", 45000, 40000),
    Row("Disponibilités", 12000, 180000),
    Row("Total actif circulant", 1945800, 1149800, bold=True),
    Row("TOTAL ACTIF", 2290800, 1514800, bold=True),
)
PASSIF = (
    Row("Capital social", 200000, 200000),
    Row("Réserves", 359000, 230000),
    Row("Résultat de l'exercice", 31500, 189000),
    Row("Total capitaux propres", 590500, 619000, bold=True),
    Row("Emprunts bancaires", 150000, 200000),
    Row("Concours bancaires courants (découvert)", 635900, 0),
    Row("Dettes fournisseurs", 694400, 495800),
    Row("Dettes fiscales et sociales", 190000, 175000),
    Row("Autres dettes", 30000, 25000),
    Row("Total dettes", 1700300, 895800, bold=True),
    Row("TOTAL PASSIF", 2290800, 1514800, bold=True),
)
RESULTAT = (
    Row("Chiffre d'affaires net", 7200000, 6000000),
    Row("Autres produits d'exploitation", 20000, 15000),
    Row("Total produits d'exploitation", 7220000, 6015000, bold=True),
    Row("Achats consommés de marchandises", 5760000, 4500000),
    Row("Autres achats et charges externes", 400000, 330000),
    Row("Impôts et taxes", 50000, 45000),
    Row("Salaires et charges sociales", 880000, 820000),
    Row("Dotations aux amortissements", 65000, 60000),
    Row("Total charges d'exploitation", 7155000, 5755000, bold=True),
    Row("Résultat d'exploitation", 65000, 260000, bold=True),
    Row("Produits financiers", 1000, 1000),
    Row("Charges financières (intérêts)", 24000, 9000),
    Row("Résultat financier", -23000, -8000, bold=True),
    Row("Résultat courant avant impôt", 42000, 252000, bold=True),
    Row("Impôt sur les bénéfices (25 %)", 10500, 63000),
    Row("RÉSULTAT NET", 31500, 189000, bold=True),
)
SECTIONS = (("Bilan – Actif", ACTIF), ("Bilan – Passif", PASSIF), ("Compte de résultat", RESULTAT))

# Layout (points, A4 portrait)
PAGE_WIDTH, PAGE_HEIGHT = 595.28, 841.89
LEFT, TOP = 50, 790
N_RIGHT, N1_RIGHT = 430, 545          # right edge of the two amount columns
LINE, SIZE, TITLE_SIZE, HEADING_SIZE = 14, 9, 14, 11
WRAP_CHARS = 100                      # long sentences wrapped at about 100 characters
# Helvetica and Helvetica-Bold widths (1/1000 em) of the characters right-aligned
_WIDTHS = {**dict.fromkeys("0123456789", 556), " ": 278, "-": 333, "(": 333, ")": 333, "N": 722}


def amount(value: int) -> str:
    """« 1 588 800 », « -23 000 »: thousands separated by a plain space."""
    sign = "-" if value < 0 else ""
    return sign + f"{abs(value):,}".replace(",", " ")


def pdf_string(text: str) -> bytes:
    """A PDF literal string in WinAnsi (cp1252); refuses any other character."""
    raw = text.encode("cp1252")  # UnicodeEncodeError (a ValueError) outside cp1252
    escaped = raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
    return b"(" + escaped + b")"


def _width(text: str, size: float) -> float:
    return sum(_WIDTHS[char] for char in text) * size / 1000


def _wrap(text: str, limit: int = WRAP_CHARS) -> list[str]:
    lines, current = [], ""
    for word in text.split():
        if current and len(current) + 1 + len(word) > limit:
            lines.append(current)
            current = word
        else:
            current = f"{current} {word}" if current else word
    return [*lines, current]


class _Page:
    """Text operators of one page, written top-down."""

    def __init__(self) -> None:
        self.ops: list[bytes] = []
        self.y = TOP

    def text(self, x: float, text: str, size: float = SIZE, bold: bool = False) -> None:
        font = b"/F2" if bold else b"/F1"
        self.ops.append(b"BT %s %g Tf %.2f %.2f Td %s Tj ET\n" % (font, size, x, self.y, pdf_string(text)))

    def right(self, x_right: float, text: str, bold: bool = False) -> None:
        self.text(x_right - _width(text, SIZE), text, bold=bold)

    def line(self, text: str, size: float = SIZE, bold: bool = False, gap: float = LINE) -> None:
        self.text(LEFT, text, size, bold)
        self.y -= gap

    def paragraph(self, text: str) -> None:
        for part in _wrap(text):
            self.line(part)

    def row(self, label: str, n: str, n1: str, bold: bool = False) -> None:
        self.text(LEFT, label, bold=bold)
        self.right(N_RIGHT, n, bold)
        self.right(N1_RIGHT, n1, bold)
        self.y -= LINE

    def table(self, title: str, rows: tuple[Row, ...]) -> None:
        self.y -= LINE / 2
        self.line(title, HEADING_SIZE, bold=True, gap=LINE + 4)
        self.row(*COLUMNS, bold=True)
        for row in rows:
            self.row(row.label, amount(row.n), amount(row.n1), row.bold)

    def content(self) -> bytes:
        return b"".join(self.ops)


def _pages() -> list[bytes]:
    first = _Page()
    first.line(COMPANY, TITLE_SIZE, bold=True, gap=LINE + 6)
    first.paragraph(PERIOD)
    first.paragraph(ACTIVITY)
    for title, rows in SECTIONS[:2]:
        first.table(title, rows)
    second = _Page()
    title, rows = SECTIONS[2]
    second.table(title, rows)
    second.y -= LINE / 2
    second.paragraph(NOTE)
    return [first.content(), second.content()]


def _objects(contents: list[bytes], title: str, producer: str, size: tuple[float, float]) -> list[bytes]:
    """PDF objects 1..n: catalog, pages, the pages, fonts, contents, info."""
    count = len(contents)
    page_ids = [3 + i for i in range(count)]
    font_id = 3 + count
    content_ids = [font_id + 2 + i for i in range(count)]
    resources = b"<< /Font << /F1 %d 0 R /F2 %d 0 R >> >>" % (font_id, font_id + 1)
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [%s] /Count %d >>" % (b" ".join(b"%d 0 R" % i for i in page_ids), count),
    ]
    for content_id in content_ids:
        objects.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.2f %.2f] /Resources %s /Contents %d 0 R >>"
                       % (*size, resources, content_id))
    for name in (b"Helvetica", b"Helvetica-Bold"):
        objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /%s /Encoding /WinAnsiEncoding >>" % name)
    for content in contents:
        objects.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(content), content))
    objects.append(b"<< /Title %s /Producer %s >>" % (pdf_string(title), pdf_string(producer)))
    return objects


def write_pdf(contents: list[bytes], title: str, producer: str,
              size: tuple[float, float] = (PAGE_WIDTH, PAGE_HEIGHT)) -> bytes:
    """A whole file, built in memory: every xref offset is the real position of its object.

    ``contents``: the text operators of each page, fonts /F1 (Helvetica) and /F2 (Helvetica-Bold).
    Also used by jarvis_tests/layout_pdfs.py (DAT-03).
    """
    objects = _objects(contents, title, producer, size)
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R /Info %d 0 R >>\n" % (len(objects) + 1, len(objects))
    out += b"startxref\n%d\n%%%%EOF\n" % xref
    return bytes(out)


def build_pdf() -> bytes:
    return write_pdf(_pages(), f"Comptes annuels {COMPANY}", "Echo backend/make_bilan_pdf.py")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Génère data/bilan.pdf (Sorvenac Distribution SAS, fictif).")
    parser.add_argument("--check", action="store_true", help="vérifie le fichier sans l'écrire (0 = à jour)")
    parser.add_argument("--output", type=Path, default=OUTPUT, help="fichier PDF (défaut : data/bilan.pdf)")
    args = parser.parse_args(argv)
    data = build_pdf()
    if args.check:
        up_to_date = args.output.is_file() and args.output.read_bytes() == data
        print(f"{args.output} : {'à jour' if up_to_date else 'différent du générateur'}")
        return 0 if up_to_date else 1
    if args.output.exists() and args.output.resolve() != OUTPUT.resolve():   # QUA-06: maybe a real balance sheet
        parser.error(f"{args.output.name} existe déjà : il n'est pas remplacé. Choisissez un autre nom.")
    args.output.write_bytes(data)
    print(f"{args.output} : {len(data)} octets écrits")
    return 0


if __name__ == "__main__":
    sys.exit(main())
