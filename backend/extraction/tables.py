"""Tables of the statements: column headers, rows of amounts, and the ids shown to the model.

- A **header** line has at least two cells, at least one naming a period (``N``, ``N-1``,
  ``Net N``, ``Exercice N-1``, a year, a date) and no amount. ``Brut`` and ``Amortissements``
  columns are recognised and ignored, so are note references (``Notes``, ``Renvois``). Years only:
  the most recent is N, the next one N-1. A header applies to the rows below it, on its page.
- A **row** is a label followed by amounts (or dashes). Each amount belongs to the header column
  it lies under (pypdf layout positions). An amount under no column, under an unknown column
  (``Variation``...), or two amounts for one period make the whole row ambiguous: the code never
  chooses which number is N.
- Every other line is **text** (titles, notes, company name...).

Rows get ids ``L1, L2...`` and text lines ``T1, T2...``, in reading order.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .amounts import DASH, EMPTY, INVALID, is_number, parse_amount
from .pdf_lines import Cell, Line

N, N_MINUS_1 = "n", "n_minus_1"
PERIODS = (N, N_MINUS_1)
NOTES, IGNORED, UNKNOWN, YEAR = "notes", "ignored", "unknown", "year"
POSITION_TOLERANCE = 2  # characters: a right-aligned amount may end just before its header

_N_MINUS_1 = re.compile(r"(?<![A-Za-z])N\s*-\s*1(?!\d)")
_N = re.compile(r"(?<![A-Za-z])N(?![A-Za-z\-])")
_YEAR = re.compile(r"(?<!\d)((?:19|20)\d{2})(?!\d)")
_NOTES = re.compile(r"^(notes?|renvois?|réf\.?|références?)$", re.IGNORECASE)
_IGNORED = re.compile(r"^(brut|amort|dépréc|deprec|provision)", re.IGNORECASE)


@dataclass(frozen=True)
class Column:
    start: int
    end: int
    kind: str  # N, N_MINUS_1, NOTES, IGNORED or UNKNOWN


@dataclass(frozen=True)
class TableRow:
    id: str
    page: int
    label: str
    slots: dict[str, object]  # period -> number, EMPTY or DASH (empty when ``problem`` is set)
    problem: str | None = None  # the row cannot be split into N and N-1
    numbers: tuple[int | float, ...] = ()  # every amount of a row with a problem (candidates)


@dataclass(frozen=True)
class TextLine:
    id: str
    page: int
    text: str


@dataclass
class Layout:
    rows: dict[str, TableRow] = field(default_factory=dict)
    texts: dict[str, TextLine] = field(default_factory=dict)
    order: list[str] = field(default_factory=list)  # ids of rows and text lines, reading order
    # (page, text) of the text lines and the column headers, reading order (never the rows)
    metadata_lines: list[tuple[int, str]] = field(default_factory=list)


# --- headers ------------------------------------------------------------------------------------


def classify_header_cell(text: str) -> tuple[str, int | None]:
    """(kind, year): kind is N, N_MINUS_1, YEAR (with its year), NOTES, IGNORED or UNKNOWN."""
    text = text.strip()
    if _NOTES.match(text):
        return NOTES, None
    if _IGNORED.match(text):
        return IGNORED, None
    if _N_MINUS_1.search(text):
        return N_MINUS_1, None
    if _N.search(text):
        return N, None
    year = _YEAR.search(text)
    if year:
        return YEAR, int(year.group(1))
    return UNKNOWN, None


def _is_bare_year(cell: Cell) -> bool:
    value = parse_amount(cell.text)
    return isinstance(value, int) and len(cell.text.strip()) == 4 and 1900 <= value <= 2100


def header_columns(line: Line) -> list[Column] | None:
    """The columns of ``line`` if it is a header, else None."""
    if len(line.cells) < 2:
        return None
    classified = [(cell, *classify_header_cell(cell.text)) for cell in line.cells]
    if classified[0][1] == UNKNOWN:  # the label column header (« Poste », « Actif »...)
        classified = classified[1:]
    for cell, _kind, _year in classified:
        if is_number(parse_amount(cell.text)) and not _is_bare_year(cell):
            return None  # an amount: this is a row, not a header
    if not any(kind in (N, N_MINUS_1, YEAR) for _cell, kind, _year in classified):
        return None
    return _resolve_periods(classified)


def _resolve_periods(classified: list[tuple[Cell, str, int | None]]) -> list[Column]:
    kinds = [kind for _cell, kind, _year in classified]
    explicit = N in kinds or N_MINUS_1 in kinds
    years = sorted({year for _cell, kind, year in classified if kind == YEAR}, reverse=True)
    year_kind = {} if explicit else dict(zip(years, PERIODS, strict=False))
    year_count = {year: [y for _c, k, y in classified if k == YEAR].count(year) for year in years}
    columns = []
    for cell, kind, year in classified:
        if kind == YEAR:
            kind = year_kind.get(year, UNKNOWN) if year_count[year] == 1 else UNKNOWN
        columns.append(Column(cell.start, cell.end, kind))
    for period in PERIODS:  # two columns for one period: neither is trusted
        if sum(column.kind == period for column in columns) > 1:
            columns = [Column(c.start, c.end, UNKNOWN) if c.kind == period else c for c in columns]
    return columns


# --- rows ---------------------------------------------------------------------------------------


def is_row(line: Line) -> bool:
    """A label followed by amounts or dashes only."""
    if len(line.cells) < 2 or parse_amount(line.cells[0].text) is not INVALID:
        return False
    values = [parse_amount(cell.text) for cell in line.cells[1:]]
    return all(is_number(value) or value is DASH for value in values) and any(map(is_number, values))


def _columns_under(cell: Cell, columns: list[Column]) -> list[Column]:
    return [c for c in columns
            if cell.start < c.end + POSITION_TOLERANCE and c.start < cell.end + POSITION_TOLERANCE]


def resolve_row(cells: tuple[Cell, ...], columns: list[Column] | None):
    """(slots, problem, numbers) of the amount cells of a row under ``columns``."""
    numbers = tuple(v for v in (parse_amount(c.text) for c in cells) if is_number(v))
    if columns is None:
        return {}, "aucun en-tête de colonnes N / N-1 reconnu au-dessus de cette ligne", numbers
    slots: dict[str, object] = {}
    kept: list[int | float] = []
    unidentified = False
    for cell in cells:
        value = parse_amount(cell.text)
        under = _columns_under(cell, columns)
        kind = under[0].kind if len(under) == 1 else UNKNOWN  # under no column or under two
        if kind in (NOTES, IGNORED):
            continue
        if is_number(value):
            kept.append(value)
        if kind in slots:  # a second amount for the same period
            unidentified = True
        elif kind == UNKNOWN:
            unidentified = unidentified or is_number(value)  # a dash there says nothing
        else:
            slots[kind] = value
    if unidentified:
        reason = "une colonne de montants n'est pas identifiée : impossible de savoir lequel est N ou N-1"
        return {}, reason, tuple(kept)
    return {period: slots.get(period, EMPTY) for period in PERIODS}, None, ()


# --- whole document -----------------------------------------------------------------------------


def parse_layout(lines: list[Line]) -> Layout:
    layout = Layout()
    columns: list[Column] | None = None
    page = 0
    for line in lines:
        if line.page != page:  # a header never applies across pages
            columns, page = None, line.page
        header = header_columns(line)
        if header is not None:
            columns = header
            layout.metadata_lines.append((line.page, line.text.strip()))
        elif is_row(line):
            slots, problem, numbers = resolve_row(line.cells[1:], columns)
            row_id = f"L{len(layout.rows) + 1}"
            layout.rows[row_id] = TableRow(row_id, line.page, line.cells[0].text, slots, problem, numbers)
            layout.order.append(row_id)
        else:
            text_id = f"T{len(layout.texts) + 1}"
            layout.texts[text_id] = TextLine(text_id, line.page, line.text.strip())
            layout.order.append(text_id)
            layout.metadata_lines.append((line.page, line.text.strip()))
    return layout
