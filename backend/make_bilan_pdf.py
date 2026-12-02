"""Generate data/bilan.pdf: fictitious annual accounts of Mirabel Équipements SAS (MVP-21).

Standard library only. The output is reproducible byte for byte (no date, no
random id), written in binary with LF line endings and an exact xref table, so
pypdf reads it without any warning.

    python backend/make_bilan_pdf.py            # writes data/bilan.pdf
    python backend/make_bilan_pdf.py --check    # 0 if data/bilan.pdf is up to date, else 1

Figures: revenue and purchases come from data/internal/ventes_mensuelles.csv,
customer receivables from the CRM payment delays; the other items are invented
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


COMPANY = "Mirabel Équipements SAS"
PERIOD = (
    "Comptes annuels – exercices clos le 31/12/2025 (N) et le 31/12/2024 (N-1). "
    "Montants en euros. Entreprise fictive."
)
ACTIVITY = (
    "Activité : distribution d'équipements de cuisine professionnelle (fours, froid, laverie) aux "
    "restaurants, hôtels, cantines et établissements de santé, avec livraison, installation et "
    "contrats de maintenance."
)
NOTE = (
    "Note : sur le résultat N-1 (234 000 €), 100 000 € ont été distribués en dividendes et "
    "134 000 € mis en réserves, d'où des réserves N de 314 000 €."
)
COLUMNS = ("Poste", "N (2025)", "N-1 (2024)")

ACTIF = (
    Row("Immobilisations incorporelles", 30000, 30000),
    Row("Immobilisations corporelles (nettes)", 260000, 270000),
    Row("Immobilisations financières", 20000, 20000),
    Row("Total actif immobilisé", 310000, 320000, bold=True),
    Row("Stocks de marchandises", 420000, 380000),
    Row("Créances clients", 1083000, 527800),
    Row("Autres créances", 40000, 35000),
    Row("Disponibilités", 12000, 200000),
    Row("Total actif circulant", 1555000, 1142800, bold=True),
    Row("TOTAL ACTIF", 1865000, 1462800, bold=True),
)
PASSIF = (
    Row("Capital social", 300000, 300000),
    Row("Réserves", 314000, 180000),
    Row("Résultat de l'exercice", 67200, 234000),
    Row("Total capitaux propres", 681200, 714000, bold=True),
    Row("Emprunts bancaires", 150000, 200000),
    Row("Concours bancaires courants (découvert)", 244500, 0),
    Row("Dettes fournisseurs", 599300, 368800),
    Row("Dettes fiscales et sociales", 165000, 160000),
    Row("Autres dettes", 25000, 20000),
    Row("Total dettes", 1183800, 748800, bold=True),
    Row("TOTAL PASSIF", 1865000, 1462800, bold=True),
)
RESULTAT = (
    Row("Chiffre d'affaires net", 5000000, 4200000),
    Row("Autres produits d'exploitation", 25000, 20000),
    Row("Total produits d'exploitation", 5025000, 4220000, bold=True),
    Row("Achats consommés de marchandises", 3643400, 2771500),
    Row("Autres achats et charges externes", 450000, 380500),
    Row("Impôts et taxes", 50000, 45000),
    Row("Salaires et charges sociales", 700000, 640000),
    Row("Dotations aux amortissements", 65000, 60000),
    Row("Total charges d'exploitation", 4908400, 3897000, bold=True),
    Row("Résultat d'exploitation", 116600, 323000, bold=True),
    Row("Produits financiers", 1000, 1000),
    Row("Charges financières (intérêts)", 28000, 12000),
    Row("Résultat financier", -27000, -11000, bold=True),
    Row("Résultat courant avant impôt", 89600, 312000, bold=True),
    Row("Impôt sur les bénéfices (25 %)", 22400, 78000),
    Row("RÉSULTAT NET", 67200, 234000, bold=True),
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
    """« 1 083 000 », « -27 000 »: thousands separated by a plain space."""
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


def _objects(contents: list[bytes]) -> list[bytes]:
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
                       % (PAGE_WIDTH, PAGE_HEIGHT, resources, content_id))
    for name in (b"Helvetica", b"Helvetica-Bold"):
        objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /%s /Encoding /WinAnsiEncoding >>" % name)
    for content in contents:
        objects.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(content), content))
    objects.append(b"<< /Title %s /Producer (Jarvis backend/make_bilan_pdf.py) >>"
                   % pdf_string(f"Comptes annuels {COMPANY}"))
    return objects


def build_pdf() -> bytes:
    """The whole file, built in memory: every xref offset is the real position of its object."""
    objects = _objects(_pages())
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Génère data/bilan.pdf (Mirabel Équipements SAS, fictif).")
    parser.add_argument("--check", action="store_true", help="vérifie le fichier sans l'écrire (0 = à jour)")
    parser.add_argument("--output", type=Path, default=OUTPUT, help="fichier PDF (défaut : data/bilan.pdf)")
    args = parser.parse_args(argv)
    data = build_pdf()
    if args.check:
        up_to_date = args.output.is_file() and args.output.read_bytes() == data
        print(f"{args.output} : {'à jour' if up_to_date else 'différent du générateur'}")
        return 0 if up_to_date else 1
    args.output.write_bytes(data)
    print(f"{args.output} : {len(data)} octets écrits")
    return 0


if __name__ == "__main__":
    sys.exit(main())
