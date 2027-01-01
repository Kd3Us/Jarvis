"""Makes data/sector/naf_2025_to_rev2.json from the official table of the Insee (BEN-06, D63).

1. Download « table de correspondances inversée NAF 2025 -> NAF rév. 2 » from https://www.insee.fr/fr/information/8617910
2. From the root of the repository:

    python jarvis_tests/make_naf_2025.py Correspondances_inversees_NAF2025-NAFrev2.xlsx --edition "octobre 2026"

The codes and the labels are copied as they are written; only the spaces are cleaned. The hash of the file is kept, so that
anyone can check that this table is the one of the Insee. Standard library only. Not a test: ``test_activity_codes.py`` calls it.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
import zipfile
import zlib
from datetime import date
from pathlib import Path
from xml.etree import ElementTree

FILE = Path(__file__).resolve().parents[1] / "data" / "sector" / "naf_2025_to_rev2.json"
PAGE = "https://www.insee.fr/fr/information/8617910"
LICENSE = "Licence Ouverte 2.0 (Etalab)"
# Beginning of the title of the columns A, B, D, E: another file, or another order, is refused
TITLES = {"A": "Sous-classes NAF 2025 codes", "B": "Sous-classes NAF 2025 intitulés",
          "D": "Sous-classes NAF rév. 2 codes", "E": "Sous-classes NAF rév. 2 intitulés"}
_X = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_CODE = re.compile(r"[0-9]{2}\.[0-9]{2}[A-Z]")


def read_rows(xlsx: bytes) -> list[dict[str, str]]:
    """The rows of the first sheet, column letter -> text with clean spaces; empty cells and empty rows are left out."""
    with zipfile.ZipFile(io.BytesIO(xlsx)) as book:
        texts = ["".join(part.text or "" for part in item.iter(f"{_X}t"))
                 for item in ElementTree.fromstring(book.read("xl/sharedStrings.xml"))]
        sheet = ElementTree.fromstring(book.read("xl/worksheets/sheet1.xml"))
    rows = []
    for row in sheet.iter(f"{_X}row"):
        cells = {}
        for cell in row:
            value = cell.find(f"{_X}v")
            if cell.get("t") == "s" and value is not None and value.text:
                text = " ".join(texts[int(value.text)].split())
                if text:
                    cells[re.sub(r"[0-9]+", "", cell.get("r", ""))] = text
        if cells:
            rows.append(cells)
    return rows


def build_table(rows: list[dict[str, str]]) -> dict[str, dict]:
    """``rev2``: code -> label. ``naf_2025``: code -> its label and its codes in NAF rév. 2, in the order of the file."""
    if not rows or any(rows[0].get(column) != title for column, title in TITLES.items()):
        raise ValueError("ce fichier n'est pas la table de correspondances inversée de l'Insee")
    rev2: dict[str, str] = {}
    new: dict[str, dict] = {}
    for number, row in enumerate(rows[1:], start=2):
        code, old = row.get("A", ""), row.get("D")
        if not _CODE.fullmatch(code) or not row.get("B") or (old is not None and not (_CODE.fullmatch(old) and row.get("E"))):
            raise ValueError(f"ligne {number} illisible")
        entry = new.setdefault(code, {"label": row["B"], "rev2": []})
        if entry["label"] != row["B"] or (old is not None and rev2.setdefault(old, row["E"]) != row["E"]):
            raise ValueError(f"ligne {number} : deux intitulés pour un même code")
        if old is not None:
            entry["rev2"].append(old)
    if rev2.keys() & new.keys():
        raise ValueError("un code est dans les deux nomenclatures : il ne dit plus de laquelle il vient")
    return {"rev2": dict(sorted(rev2.items())), "naf_2025": new}


def dumps_table(table: dict[str, dict], **header: str) -> str:
    """One code a line, so that a new edition can be read as a difference."""
    def lines(codes: dict) -> str:
        return ",\n".join(f"  {json.dumps(code)}: {json.dumps(value, ensure_ascii=False)}" for code, value in codes.items())

    top = "".join(f" {json.dumps(name)}: {json.dumps(value, ensure_ascii=False)},\n" for name, value in header.items())
    return (f'{{\n{top} "rev2": {{\n{lines(table["rev2"])}\n }},\n'
            f' "naf_2025": {{\n{lines(table["naf_2025"])}\n }}\n}}\n')


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Table NAF 2025 -> NAF rév. 2 à partir du fichier de l'Insee.")
    parser.add_argument("xlsx", type=Path, help="fichier téléchargé sur insee.fr")
    parser.add_argument("--edition", required=True, help="édition écrite sur la page de l'Insee, par exemple « octobre 2026 »")
    parser.add_argument("--out", type=Path, default=FILE)
    arguments = parser.parse_args(argv)
    data = arguments.xlsx.read_bytes()
    try:
        table = build_table(read_rows(data))
    except (ValueError, KeyError, IndexError, zipfile.BadZipFile, zlib.error, ElementTree.ParseError) as exc:
        print(f"Table non écrite : {exc}", file=sys.stderr)
        return 1
    text = dumps_table(table, source="Insee", page=PAGE, file=arguments.xlsx.name, sha256=hashlib.sha256(data).hexdigest(),
                       edition=arguments.edition, license=LICENSE, retrieved_at=date.today().isoformat())
    arguments.out.write_text(text, encoding="utf-8", newline="\n")
    pairs = sum(len(entry["rev2"]) for entry in table["naf_2025"].values())
    print(f"{arguments.out} : {len(table['naf_2025'])} codes NAF 2025, {len(table['rev2'])} codes NAF rév. 2, {pairs} correspondances")
    return 0


if __name__ == "__main__":
    sys.exit(main())
