"""What the extraction reads in each layout, field by field (DAT-03). Not a test file.

Two questions, never mixed:

1. **the code**: given the right line, does it read the right amount, year, unit and page? Measured
   without any model: ``perfect_reader`` answers the line that prints each field.
2. **the model**: does it find the right line for each field? Only the real model can tell (``--model``).

    python jarvis_tests/extraction_matrix.py            # question 1: free, prints the tables
    python jarvis_tests/extraction_matrix.py --write    # the same, written in docs/EXTRACTION_MATRIX.md
    python jarvis_tests/extraction_matrix.py --model    # question 2: 4 paid calls, provider and key of .env

A value is ``right`` (the amount, its unit, its page and its label), ``not read`` (Echo says that it is
missing or ambiguous) or ``wrong`` (another value given as read).
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))  # run as a script; pytest.ini does it for the tests

from extraction import ExtractionError, ModelUnavailableError, extract_balance_sheet
from extraction.validation import faulty_inputs, validate
from extraction_fakes import MappingLLM, load_fixture, walk_line_items
from indicators import REGISTRY, compute_all
from indicators.balance_sheet import LINE_ITEMS, LINE_NAMES_FR
from layout_pdfs import ACCOUNTS, COMPANY, FOLDER, LAYOUTS
from providers.base import LLMProvider

REPORT = ROOT / "docs" / "EXTRACTION_MATRIX.md"
RIGHT, NOT_READ, WRONG = "right", "not read", "wrong"
PERIODS = ("n", "n_minus_1")
DEMO = "bilan"


@dataclass(frozen=True)
class Document:
    """A PDF, and what a careful reader writes after reading it."""

    path: Path
    title: str                                      # in the tables
    sources: dict[str, list[tuple[int, str]]]       # line of CTR-01 -> (page, label), two when it is split
    amounts: dict[str, tuple[int, int]]             # line of CTR-01 -> (N, N-1) in the unit of the document
    unit: int = 1


def _demo() -> Document:
    sheet = load_fixture("balance_sheet_demo.json")
    sections = {key: sheet[key] for key in ("balance_sheet", "income_statement")}
    sources = {path: [(item["n"]["source"]["page"], item["n"]["source"]["label"])]
               for path, item in walk_line_items(sections)}
    return Document(ROOT / "data" / "bilan.pdf", "Demo PDF", sources, ACCOUNTS)


TITLES = {"accountant_booklet": "Accountant's booklet", "management_sheet": "Owner's sheet, k€",
          "bank_file": "Bank file"}
DOCUMENTS = {DEMO: _demo(), **{
    name: Document(FOLDER / f"{name}.pdf", TITLES[name], layout.sources(), layout.amounts, layout.unit)
    for name, layout in LAYOUTS.items()
}}


@dataclass
class Reading:
    """The outcome of every value of one document: 37 lines for N and N-1, and what describes the document."""

    results: dict[tuple[str, str], str] = field(default_factory=dict)   # (field, period) -> outcome
    said: dict[tuple[str, str], str] = field(default_factory=dict)      # what Echo gave instead
    refused: set[tuple[str, str]] = field(default_factory=set)          # wrong, but stopped by DAT-02
    indicators: dict[str, float] = field(default_factory=dict)          # those computed for N
    tokens: int = 0

    def count(self, outcome: str) -> int:
        return Counter(self.results.values())[outcome]


def perfect_reader(document: Document) -> MappingLLM:
    """A model that never takes one line for another: it lets the reading of the code be measured alone.

    It follows the prompt: the line that prints the field, the list of both when the document splits the
    amount, null when no such line was offered.
    """
    def answer(sources: list[tuple[int, str]]):
        def lines_that_print_it(lines: list[tuple[str, int, str]]):
            ids = [line_id for line_id, page, text in lines if line_id.startswith("L") and (page, text) in sources]
            return ids if len(ids) > 1 else ids[0] if ids else None
        return lines_that_print_it

    return MappingLLM({path: answer(sources) for path, sources in document.sources.items()}, company=f"@{COMPANY}")


def _expected(document: Document) -> dict[tuple[str, str], object]:
    expected: dict[tuple[str, str], object] = {
        ("document.company_name", ""): COMPANY, ("document.currency", ""): "EUR",
        ("document.unit_multiplier", ""): document.unit,
        ("document.fiscal_years.n", ""): "2025-12-31", ("document.fiscal_years.n_minus_1", ""): "2024-12-31",
    }
    for path in LINE_ITEMS:
        for period, amount in zip(PERIODS, document.amounts[path], strict=True):
            expected[path, period] = amount
    return expected


def read(document: Document, llm: LLMProvider) -> Reading:
    """Raises ModelUnavailableError only: a document that Echo refuses is a document not read."""
    reading, expected = Reading(), _expected(document)
    try:
        result = extract_balance_sheet(document.path, llm)
    except ModelUnavailableError:
        raise
    except ExtractionError as refusal:
        reading.results, reading.said = dict.fromkeys(expected, NOT_READ), dict.fromkeys(expected, str(refusal))
        reading.tokens = getattr(refusal, "usage", None).total_tokens if getattr(refusal, "usage", None) else 0
        return reading
    stopped = faulty_inputs(validate(result.balance_sheet))
    reading.tokens = result.usage.total_tokens
    for (path, period), wanted in expected.items():
        node = result.balance_sheet
        for key in (*path.split("."), *([period] if period else [])):
            node = node[key]
        place = (path, period)
        source = node["source"] and (node["source"]["page"], node["source"]["label"])
        if node["status"] != "reported":
            reading.results[place], reading.said[place] = NOT_READ, node["reason"]
        elif node["value"] == wanted and (not period or source in document.sources[path]):
            reading.results[place] = RIGHT
        else:
            reading.results[place], reading.said[place] = WRONG, f"{node['value']} ({source[1]}, p. {source[0]})"
            if place in stopped:
                reading.refused.add(place)
    reading.indicators = {name: found.value["number"] for name, found in compute_all(result.balance_sheet).items()
                          if found.value is not None}
    return reading


def measure(reader: Callable[[Document], LLMProvider] = perfect_reader) -> dict[str, Reading]:
    return {name: read(document, reader(document)) for name, document in DOCUMENTS.items()}


# --- tables of docs/EXTRACTION_MATRIX.md --------------------------------------------------------


def _table(rows: list[list[str]]) -> str:
    head, *body = rows
    return "\n".join("| " + " | ".join(row) + " |" for row in (head, ["---"] * len(head), *body))


def largest_gap(reading: Reading, reference: Reading) -> float:
    """Largest relative gap between the indicators of two documents, in percent (rounding to k€ gives some)."""
    return max((abs(value - reference.indicators[name]) / abs(reference.indicators[name]) * 100
                for name, value in reading.indicators.items()), default=0)


def summary_table(readings: dict[str, Reading]) -> str:
    rows = [["Document", "Right", "Not read", "Wrong", "Indicators computed for N", "Largest gap with the demo PDF"]]
    for name, reading in readings.items():
        wrong = str(reading.count(WRONG))
        if reading.refused:
            wrong += f" ({len(reading.refused)} stopped by the consistency checks)"
        gap = largest_gap(reading, readings[DEMO])
        rows.append([DOCUMENTS[name].title, f"{reading.count(RIGHT)} of {len(reading.results)}",
                     str(reading.count(NOT_READ)), wrong, f"{len(reading.indicators)} of {len(REGISTRY)}",
                     f"{gap:.2f} %" if gap else "none"])
    return _table(rows)


def field_table(readings: dict[str, Reading]) -> str:
    """Right values out of the printed ones: 2 for a line (N and N-1), 1 for what describes the document."""
    rows = [["Field", *(DOCUMENTS[name].title for name in readings)]]
    for path in dict.fromkeys(path for path, _period in readings[DEMO].results):
        cells = []
        for reading in readings.values():
            outcomes = [outcome for (name, _period), outcome in reading.results.items() if name == path]
            cell = f"{outcomes.count(RIGHT)}/{len(outcomes)}"
            if outcomes.count(RIGHT) < len(outcomes):
                cell = f"**{cell}**" + (" wrong" if WRONG in outcomes else "")
            cells.append(cell)
        rows.append([LINE_NAMES_FR.get(path, path.removeprefix("document.")), *cells])
    return _table(rows)


def details(readings: dict[str, Reading]) -> str:
    """Every value that is not right, with what Echo says about it."""
    lines = []
    for name, reading in readings.items():
        for (path, period), outcome in reading.results.items():
            if outcome != RIGHT:
                lines.append(f"- {DOCUMENTS[name].title}, `{path}`{f' ({period})' if period else ''}: "
                             f"{outcome}. {reading.said[path, period]}")
    return "\n".join(lines)


def blocks(readings: dict[str, Reading]) -> dict[str, str]:
    return {"summary": summary_table(readings), "fields": field_table(readings)}


def with_blocks(text: str, prefix: str, tables: dict[str, str]) -> str:
    """``text`` with each table between its two markers: ``<!-- code:summary -->`` ... ``<!-- /code:summary -->``."""
    for name, table in tables.items():
        start, end = f"<!-- {prefix}:{name} -->", f"<!-- /{prefix}:{name} -->"
        before, after = text.partition(start)[0], text.rpartition(end)[2]
        if start not in text or end not in text:
            raise ValueError(f"Repère absent de {REPORT.name} : {start}")
        text = f"{before}{start}\n{table}\n{end}{after}"
    return text


def _real_model() -> Callable[[Document], LLMProvider]:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")  # before importing config, so the .env settings are used
    import config
    from providers.factory import build_llm

    llm = build_llm(config.ROLE_AGENTS)
    print(f"Fournisseur : {config.provider()} | modèle : {config.model_for(config.ROLE_AGENTS)}\n")
    return lambda _document: llm


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mesure l'extraction sur quatre mises en page des mêmes comptes.")
    parser.add_argument("--model", action="store_true", help="avec le vrai modèle : 4 appels payants")
    parser.add_argument("--write", action="store_true", help=f"écrit les tableaux dans docs/{REPORT.name}")
    args = parser.parse_args(argv)
    try:
        readings = measure(_real_model()) if args.model else measure()
    except (ExtractionError, ValueError) as exc:  # no key, provider failure: readable messages
        print(f"Mesure impossible : {exc}")
        return 1
    tables = blocks(readings)
    print("\n\n".join([*tables.values(), details(readings)]))
    if args.model:
        print(f"\nTokens : {sum(reading.tokens for reading in readings.values())}")
    if args.write:
        text = REPORT.read_text(encoding="utf-8")
        REPORT.write_text(with_blocks(text, "model" if args.model else "code", tables), encoding="utf-8")
        print(f"\n{REPORT.name} : tableaux écrits")
    return 0


if __name__ == "__main__":
    sys.exit(main())
