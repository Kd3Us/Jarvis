"""The columns of amounts of a table: which amounts are one above the other, and under which title.

A PDF has no columns, only texts at their positions, and a line with a blank has fewer amounts than there
are titles. So the columns are found from all the lines of the table (``_columns``), then named:

1. as many columns as titles, all placed the same way under them: first with first, second with second
   (``_same_rank``). This reads a spreadsheet, whose titles are on the left and numbers on the right;
2. else, a column takes the title printed above its amounts, or at their right end (``_names``).

Any doubt leaves a column without a year, and its lines are ambiguous: an amount is never given to a year by
elimination. What is read and what is not: docs/EXTRACTION_MATRIX.md.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from .amounts import DASH, is_number, is_percentage, parse_amount
from .pdf_lines import Cell, Line

N, N_MINUS_1 = "n", "n_minus_1"
PERIODS = (N, N_MINUS_1)
NOTES, IGNORED, UNKNOWN = "notes", "ignored", "unknown"

# pypdf's layout mode leaves 1.25 character per printed character: « 1 588 800,00 » (12) is drawn over about 15,
# and seems to end 3 characters before « N ». The real width depends on the rest of the page (about 1 beside labels in
# capitals). SURE: the least, DRAWN: the usual one, WIDEST: the most.
SURE, DRAWN, WIDEST = 0.9, 1.25, 1.5
CLOSE, SAME_DISTANCE = 2, 4     # characters
MAX_COLUMNS, MAX_PLACES = 12, 100   # of one table: beyond, it is not a statement and nothing is read

_NOTE = re.compile(r"[1-9]\d?($| \d{1,2} \d{3}\b)")     # « 14 », or « 14 1 945 800 » read as one text
_MAYBE_BOTH = re.compile(r"\d{1,3} \d")                 # « 22 345 000 »: note 22 and 345 000?

Place = tuple[int, int]     # where an amount starts, and its number of characters


@dataclass(frozen=True)
class Column:
    """A title of a table: its place, and what its column holds."""

    start: int
    end: int
    kind: str  # N, N_MINUS_1, NOTES, IGNORED or UNKNOWN


def _place(cell: Cell) -> Place:
    return cell.start, cell.end - cell.start


def _in_line(one: Place, other: Place) -> bool:
    """May these two amounts be in one column? On its left, on its right or in the middle, two amounts of one
    length start at the same place, and a shorter one starts there or further right."""
    (start, length), (start_of_long, longest) = sorted((one, other), key=lambda place: place[1])
    return -1 <= start - start_of_long <= WIDEST * (longest - length) + 1


def _columns(lines: list[list[Place]]) -> list[Counter[Place]]:
    """The amounts of a table, column by column, left to right: the most numerous amounts in line first."""
    places = Counter(place for line in lines for place in line)
    if len(places) > MAX_PLACES:
        return []
    apart = {(one, other) for line in lines for one in line for other in line if one != other}

    def in_line_with(one: Place, among: Counter[Place]) -> Counter[Place]:
        return Counter({place: count for place, count in among.items() if _in_line(place, one) and (place, one) not in apart})

    columns: list[Counter[Place]] = []
    left = Counter(dict(sorted(places.items(), key=lambda item: -item[0][1])))
    while left and len(columns) < MAX_COLUMNS:
        column = max((in_line_with(place, left) for place in left), key=Counter.total)
        # Without the amounts that are in line with less than half of the others
        column = Counter({place: count for place, count in column.items()
                          if 2 * in_line_with(place, column).total() > column.total()})
        columns.append(column)
        left -= column
    return sorted(columns, key=_longest)


def _longest(column: Counter[Place]) -> Place:
    return max(column, key=lambda place: place[1])


def _at(place: Place, side: float) -> float:
    """The left (0), the middle (0.5) or the right (1) of a text."""
    return place[0] + side * DRAWN * place[1]


def _same_rank(columns: list[Counter[Place]], titles: list[Column]) -> bool:
    """Is the first column the one of the first title, the second of the second...?

    Only with one column per title, of amounts of about the same length, all at the same distance from their
    title, and when no column touches the title of another one.
    """
    amounts = [_longest(column) for column in columns]
    texts = [(title.start, title.end - title.start) for title in titles]
    lengths = [length for (_start, length), title in zip(amounts, titles, strict=False)
               if title.kind not in (NOTES, IGNORED)]
    if len(columns) != len(titles) or len(columns) < 2 or 2 * min(lengths, default=0) < max(lengths, default=1):
        return False
    # How the amounts are aligned in their column: the side where they differ the least
    side = min((1, 0, 0.5), key=lambda side: sum(max(_at(place, side) for place in column)
                                                 - min(_at(place, side) for place in column) for column in columns))
    for index, (amount, text) in enumerate(zip(amounts, texts, strict=True)):
        if (side == 1 and _at(text, 1) > _at(amount, 1) + CLOSE) or (side == 0 and text[0] < amount[0] - CLOSE):
            return False    # a title does not go beyond its amounts on the side where they are aligned
        if index and text[0] < _at(amounts[index - 1], 1) - CLOSE - 1:
            return False    # the column before is under this title
    distances = [[_at(amount, side) - _at(text, side_of_title) for amount, text in zip(amounts, texts, strict=True)]
                 for side_of_title in (0, 0.5, 1)]
    return any(max(distance) - min(distance) <= SAME_DISTANCE for distance in distances)


def _titles_above(column: Counter[Place], titles: list[Column]) -> list[Column]:
    """The titles printed over an amount of the column, by two characters or more."""
    return [title for title in titles
            if any(min(title.end, start + SURE * length) - max(title.start, start) >= min(CLOSE, title.end - title.start)
                   for start, length in column)]


def _names(columns: list[Counter[Place]], titles: list[Column]) -> list[str]:
    """Kind of each column of amounts: that of its title, UNKNOWN without any or under two of them."""
    if _same_rank(columns, titles):
        return [title.kind for title in titles]
    names = [_titles_above(column, titles) for column in columns]
    for index, column in enumerate(columns):
        if names[index]:
            continue
        # « 1 588 800,00 » seems to end before the short « N » printed above its end. Such a title is taken only if the
        # titles on its left have their columns: else the amounts could be theirs. A few amounts of another table,
        # lower on the page, take no title.
        taken = [title for other, above in zip(columns, names, strict=True) for title in above
                 if 2 * other.total() >= column.total()]
        first, last = min(start for start, _length in column), max(_at(place, 1) for place in column)
        before = [title for title in titles if title.start < first and title.kind not in (NOTES, IGNORED)]
        after = [title for title in titles if title.start >= first][:1]
        if after and last >= after[0].end - 1 and after[0] not in taken and set(before) <= set(taken):
            names[index] = after
    return [above[0].kind if len(above) == 1 else UNKNOWN for above in names]


@dataclass
class AmountColumns:
    """The columns of amounts of one table, found from all its rows, then named by its titles."""

    kinds: dict[Place, str]     # of the amounts; no kind: they have no title, or a doubtful one
    dashes: list[tuple[float, float, str]]  # where a dash is a nil amount: from, to, kind of the column

    @classmethod
    def of(cls, table: list[Line], rows: list[Line], titles: list[Column]) -> AmountColumns:
        """``rows``: the lines of ``table`` that hold amounts."""
        labels_end = max((row.cells[0].end for row in rows), default=0)
        titles = [title for title in titles if title.kind != UNKNOWN or title.start >= labels_end]
        amounts = [[_place(cell) for cell in row.cells[1:]
                    if is_number(parse_amount(cell.text)) or is_percentage(cell.text)] for row in rows]
        columns = _columns(amounts)
        names = _names(columns, titles)
        # Two amounts of one line in one column: it is two columns, too close to be told apart
        names = [UNKNOWN if any(sum(place in column for place in line) > 1 for line in amounts) else kind
                 for column, kind in zip(columns, names, strict=True)]
        kinds = {place: kind for column, kind in zip(columns, names, strict=True) for place in column}
        # Some programs draw a whole line at once: its amounts move with the length of the label, in no column.
        # Then fewer than two amounts out of three are in as many columns as the longest line has amounts
        most = sorted(column.total() for column in columns)[-max(map(len, amounts), default=0):]
        if 3 * sum(most) < 2 * sum(map(len, amounts)):
            kinds = {}
        # « 22 345 000 » where the number of a note starts on another line may be note 22 and 345 000
        notes = {cell.start for line in table for cell in line.cells[1:] if _NOTE.match(cell.text)}
        doubtful = {cell.start for row in rows for cell in row.cells[1:] if _MAYBE_BOTH.match(cell.text) and cell.start in notes}
        kinds = {place: kind for place, kind in kinds.items() if place[0] not in doubtful}
        return cls(kinds, [(min(start for start, _length in column), max(_at(place, 1) for place in column), kind)
                           for column, kind in zip(columns, names, strict=True)]
                   + [(title.start, title.start + DRAWN * (title.end - title.start) + 1, title.kind) for title in titles])

    def kind_of(self, cell: Cell) -> str | None:
        """None: a dash that is in no column."""
        if parse_amount(cell.text) is DASH:
            return next((kind for first, last, kind in self.dashes if first <= cell.start < last), None)
        return self.kinds.get(_place(cell), UNKNOWN)
