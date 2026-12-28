"""Tables of the statements: column headers, rows of amounts, and the ids shown to the model.

- A **header** line has at least two cells, at least one naming a period (``N``, ``N-1``,
  ``Net N``, ``Exercice N-1``, a year, a date) and no amount. ``Brut``, ``Amortissements`` and
  ``Variation`` columns are recognised and ignored, so are note references (``Notes``,
  ``Renvois``). Years only: the most recent is N, the next one N-1. A header applies to the rows
  below it, on its page. Its titles may take two lines (``net_columns``). A title that names another
  period (``Budget 2026``, ``Exercice précédent``), or two at once, names no column.
- A **row** is a label followed by amounts (or dashes); percentages are left out. The columns of
  amounts are found from all the rows of the table, then named by their titles (``AmountColumns``).
  An amount without a title, under an unknown one, or two amounts for one period make the whole row
  ambiguous: the code never chooses which number is N.
- Every other line is **text** (titles, notes, company name...).
- Two tables printed **side by side** are read one after the other (``one_table_at_a_time``).

Rows get ids ``L1, L2...`` and text lines ``T1, T2...``, in reading order.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field

from .amounts import (
    DASH,
    EMPTY,
    INVALID,
    is_number,
    is_percentage,
    parse_amount,
)
from .columns import (
    IGNORED,
    N_MINUS_1,
    NOTES,
    PERIODS,
    UNKNOWN,
    AmountColumns,
    Column,
    N,
)
from .pdf_lines import Cell, Line

YEAR = "year"
OTHER_PERIOD = "other period"  # « Budget 2026 », « Exercice précédent », two titles read as one
_N_MINUS_1 = re.compile(r"(?<![A-Za-z])N\s*-\s*1(?!\d)")
_N = re.compile(r"(?<![A-Za-z])N(?![A-Za-z\-])")
_YEAR = re.compile(r"(?<!\d)((?:19|20)\d{2})(?!\d)")
_NOTES = re.compile(r"^(n[°º].*|notes?|renvois?|réf\.?|références?)$", re.IGNORECASE)
_PRINTED = re.compile(r"^(édité|imprimé|généré|signé|fait|tiré)", re.IGNORECASE)   # « Édité le 12/02/2026 »
_IGNORED = re.compile(r"^(brut|amort|dépréc|deprec|provision|var(iations?)?\b|[ée]carts?\b|[ée]vol|%)",
                      re.IGNORECASE)
_FORECAST = re.compile(r"\b(budget|pr[ée]v|objectif|projection|estim)", re.IGNORECASE)
_PERIOD = re.compile(r"(exercice|ann[ée]e|p[ée]riode)\b", re.IGNORECASE)
_TWO_YEARS = re.compile(r"((?:19|20)\d{2})(?!\s*(?:au|à|-|–|/)).*(?!\1)(?:19|20)\d{2}")   # but « 2024-2025 », « du... au... »
_SAME_WORD_TWICE = re.compile(r"\b(exercice|net)\b.*\1", re.IGNORECASE)   # « Net NNet N-1 »
_NET = re.compile(r"^(?:(?:montant|valeur)s?\s+)?nett?e?s?\b", re.IGNORECASE)


@dataclass(frozen=True)
class TableRow:
    id: str
    page: int
    label: str
    slots: dict[str, object]  # period -> number, EMPTY or DASH (empty when ``problem`` is set)
    problem: str | None = None  # the row cannot be split into N and N-1
    numbers: tuple[int | float, ...] = ()  # every amount of a row with a problem (candidates)
    printed: tuple[str, ...] = ()  # its amounts as the document writes them: « 12 k€ »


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
    """(kind, year): kind is N, N_MINUS_1, YEAR (with its year), OTHER_PERIOD, NOTES, IGNORED or UNKNOWN."""
    text = text.strip()
    if _NOTES.match(text):
        return NOTES, None
    if _IGNORED.match(text):
        return IGNORED, None
    if _PRINTED.match(text):
        return UNKNOWN, None
    n_minus_1, n, year = _N_MINUS_1.search(text), _N.search(_N_MINUS_1.sub("", text)), _YEAR.search(text)
    if _FORECAST.search(text) or (n_minus_1 and n) or _TWO_YEARS.search(text) or _SAME_WORD_TWICE.search(text):
        return OTHER_PERIOD, None
    if n_minus_1 or n:
        return (N_MINUS_1 if n_minus_1 else N), None
    if year:
        return YEAR, int(year.group(1))
    return (OTHER_PERIOD if _PERIOD.match(text) else UNKNOWN), None


def _is_bare_year(cell: Cell) -> bool:
    value = parse_amount(cell.text)
    return isinstance(value, int) and len(cell.text.strip()) == 4 and 1900 <= value <= 2100


def header_columns(line: Line) -> list[Column] | None:
    """The columns of ``line`` if it is a header, else None."""
    if len(line.cells) < 2:
        return None
    classified = [(cell, *classify_header_cell(cell.text)) for cell in line.cells]
    # Without the title of the labels (« Poste », « Actif »...)
    titles = classified[1:] if classified[0][1] in (UNKNOWN, OTHER_PERIOD) else classified
    for cell, _kind, _year in titles:
        if is_number(parse_amount(cell.text)) and not _is_bare_year(cell):
            return None  # an amount: this is a row, not a header
    if not any(kind in (N, N_MINUS_1, YEAR, OTHER_PERIOD) for _cell, kind, _year in titles):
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
        elif kind == OTHER_PERIOD:
            kind = UNKNOWN
        columns.append(Column(cell.start, cell.end, kind))
    for period in PERIODS:  # two columns for one period: neither is trusted
        if sum(column.kind == period for column in columns) > 1:
            columns = [Column(c.start, c.end, UNKNOWN) if c.kind == period else c for c in columns]
    return columns


def net_columns(above: Line, below: Line) -> list[Column] | None:
    """The columns of a header on two lines: closing dates on one, « Brut, Amort., Net, Net » on the other.

    The k-th « Net » is the k-th period, only when there are as many of them. None otherwise.
    """
    for dates, titles in ((above, below), (below, above)):
        periods = [column.kind for column in header_columns(dates) or [] if column.kind in PERIODS]
        nets = [cell for cell in titles.cells if _NET.match(cell.text)]
        if not periods or len(nets) != len(periods) or len(titles.cells) < 2 or is_row(titles):
            continue
        period_of = dict(zip(nets, periods, strict=True))
        return [Column(cell.start, cell.end, period_of.get(cell) or classify_header_cell(cell.text)[0])
                for cell in titles.cells]
    return None


# --- two tables side by side --------------------------------------------------------------------


def _second_title(line: Line) -> int | None:
    """« ACTIF | N | N-1 | PASSIF | N | N-1 »: the index of « PASSIF ». Both tables have the same periods."""
    if header_columns(line) is None:
        return None
    kinds = [classify_header_cell(cell.text) for cell in line.cells]

    def periods(part):
        return {kind for kind in part if kind[0] in (N, N_MINUS_1, YEAR)}

    for index in range(2, len(kinds) - 1):
        if kinds[index][0] == UNKNOWN and periods(kinds[:index]) == periods(kinds[index + 1:]) != set():
            return index
    return None


def _cut(line: Line, index: int) -> tuple[Line, Line]:
    """Two lines out of one, their cells at their own positions."""
    middle = line.cells[index].start
    return (Line(line.page, line.text[:middle].rstrip(), line.cells[:index]),
            Line(line.page, line.text[middle:], line.cells[index:]))


def one_table_at_a_time(lines: list[Line]) -> list[Line]:
    """Tables printed side by side put one under the other: the left one, then the right one."""
    result: list[Line] = []
    right: list[Line] = []
    edge: int | None = None     # end of the last column of the left table
    for line in lines:
        index = _second_title(line)
        if index is not None or header_columns(line) or (result and result[-1].page != line.page):
            result += right
            right, edge = [], None
        if index is not None:
            edge = line.cells[index - 1].end
        elif edge is not None:
            index = next((i for i, cell in enumerate(line.cells) if cell.start >= edge
                          and parse_amount(cell.text) is INVALID and not is_percentage(cell.text)), None)
        if index is None:
            result.append(line)
            continue
        left, other = _cut(line, index)
        if left.cells:
            result.append(left)
        right.append(other)
    return result + right


# --- rows ---------------------------------------------------------------------------------------


def is_row(line: Line) -> bool:
    """A label followed by amounts or dashes only (percentages do not count)."""
    if len(line.cells) < 2 or parse_amount(line.cells[0].text) is not INVALID:
        return False
    values = [parse_amount(cell.text) for cell in line.cells[1:] if not is_percentage(cell.text)]
    return all(is_number(value) or value is DASH for value in values) and any(map(is_number, values))


def resolve_row(cells: tuple[Cell, ...], columns: AmountColumns | None, dash_is_nil: bool) -> dict[str, object]:
    """``slots``, ``problem``, ``numbers`` and ``printed`` of a row, ``columns`` being those of its table.

    ``dash_is_nil``: the document writes « -23 000 » in one piece, so a dash before an amount is not its sign.
    Else only a dash in a column that is left out (« Amort. ») is known to be a nil amount.
    """
    cells = tuple(cell for cell in cells if not is_percentage(cell.text))
    slots: dict[str, object] = {}
    kept: list[Cell] = []
    problem = None if columns else "aucun en-tête de colonnes N / N-1 reconnu au-dessus de cette ligne"
    unidentified = False
    for index, cell in enumerate(cells):
        value, kind = parse_amount(cell.text), columns.kind_of(cell) if columns else UNKNOWN
        if value is DASH and index + 1 < len(cells) and not (kind and dash_is_nil) and kind != IGNORED:
            unidentified = True     # « -     23 000 »: the accounting format of a spreadsheet prints the sign apart
        if kind in (NOTES, IGNORED):
            continue
        if is_number(value):
            kept.append(cell)
        if kind in slots:  # a second amount for the same period
            unidentified = True
        elif kind in PERIODS:
            slots[kind] = value
        elif is_number(value):
            unidentified = True
    if unidentified and columns:
        problem = "une colonne de montants n'est pas identifiée : impossible de savoir lequel est N ou N-1"
    return {"slots": {} if problem else {period: slots.get(period, EMPTY) for period in PERIODS},
            "problem": problem,
            "numbers": tuple(parse_amount(cell.text) for cell in kept) if problem else (),
            "printed": tuple(cell.text for cell in kept)}


# --- whole document -----------------------------------------------------------------------------


def _tables(lines: list[Line]) -> Iterator[tuple[list[Column] | None, list[Line], bool]]:
    """(titles, lines, header) in reading order: the lines below a header, up to the next one or the page end.

    ``header``: the first line is the header itself (or its second line)."""
    titles: list[Column] | None = None
    table: list[Line] = []
    starts_with_header = False
    for line in one_table_at_a_time(lines):
        previous = table[-1] if table and table[-1].page == line.page else None
        header = (net_columns(previous, line) if previous else None) or header_columns(line)
        if header is None and previous is not None:
            table.append(line)
            continue
        yield titles, table, starts_with_header
        titles, table, starts_with_header = header, [line], header is not None   # never across pages
    yield titles, table, starts_with_header


def parse_layout(lines: list[Line]) -> Layout:
    layout = Layout()
    tables: list[tuple[list[Line], AmountColumns | None]] = []
    years: list[object] = []    # every amount of N or N-1
    for titles, table, starts_with_header in _tables(lines):
        if starts_with_header:
            layout.metadata_lines.append((table[0].page, table[0].text.strip()))
            table = table[1:]
        rows = [line for line in table if is_row(line)]
        columns = AmountColumns.of(table, rows, titles) if titles is not None else None
        tables.append((table, columns))
        if columns:
            years += [parse_amount(cell.text) for row in rows for cell in row.cells[1:] if columns.kind_of(cell) in PERIODS]
    dash_is_nil = any(is_number(amount) and amount < 0 for amount in years)
    for table, columns in tables:
        for line in table:
            if not is_row(line):
                text_id = f"T{len(layout.texts) + 1}"
                layout.texts[text_id] = TextLine(text_id, line.page, line.text.strip())
                layout.order.append(text_id)
                layout.metadata_lines.append((line.page, line.text.strip()))
                continue
            row_id = f"L{len(layout.rows) + 1}"
            layout.rows[row_id] = TableRow(row_id, line.page, line.cells[0].text, **resolve_row(line.cells[1:], columns, dash_is_nil))
            layout.order.append(row_id)
    return layout
