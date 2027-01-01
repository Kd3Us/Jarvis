"""Numbers written by a model in the text of a finding (DAT-08), found by the code.

``find_numbers(text)`` returns each figure of the sentence with its value, unit and rounding
tolerance, so that ``agents.evidence`` can compare it with the values the code produced or read.

- French formats: thousands separated by a space, a no-break space (U+00A0) or a narrow no-break
  space (U+202F); decimal comma. A dot is a thousands separator only in repeated groups of three
  digits (``1.083.000``); ``1.083`` is ambiguous and keeps both readings; ``1.50`` is a decimal.
- Signs ``-``, ``−`` (U+2212) and ``+``.
- Units: ``%`` (percent), ``points`` / ``pts`` (points, a gap between two percentages), ``jours``
  / ``j`` (days), ``€`` / ``EUR`` / ``euros`` (EUR), with ``k€``, ``M€``, ``Md€``, ``millions``,
  ``milliers``, ``milliards`` applied to the value. A range (« entre 40 et 60 jours », « de 40 à
  60 jours ») gives its unit to both numbers.
- Not figures: years (1900 to 2100 written alone, but « 2000 € » is an amount), dates
  (``2025-10-20``, ``2025-10``, ``20/10/2025``), NAF codes (``46.69B``), identifiers glued to
  letters (``CL-001``, ``F7``, ``N-1``), ordinals (``1er``), dotted identifiers
  (``efficiency.receivables_days``), order numbers right after « Priorité » (« Priorité 1 — … »;
  « priorité aux 3 clients » and an amount after the label stay figures).
- Not detected: numbers written in words (« trois », « la moitié », « deux fois »).

``tolerance`` is half a unit of the last written digit, multiplier applied: « 79 » 0.5, « 79,1 »
0.05, « 1,1 M€ » 50 000. It is the rounding the writer may have done, nothing more.
"""

from __future__ import annotations

import re
from collections.abc import Collection
from dataclasses import dataclass

PERCENT, POINTS, DAYS, EUR = "percent", "points", "days", "EUR"

SPACE = "[ \u00a0\u202f]"
NUMBER = re.compile(
    r"(?P<sign>[-−+])?"
    rf"(?P<int>\d{{1,3}}(?:{SPACE}\d{{3}})+(?!\d)|\d{{1,3}}(?:\.\d{{3}}){{2,}}(?!\d)|\d+)"
    r"(?:(?P<sep>[,.])(?P<dec>\d+))?"
)
# Longest first: (pattern, multiplier, unit)
_UNITS: tuple[tuple[re.Pattern[str], float, str | None], ...] = tuple(
    (re.compile(rf"{SPACE}*(?:{pattern})"), multiplier, unit) for pattern, multiplier, unit in (
        (r"Mds?\s?€|milliards?\s+d['’]euros\b", 1e9, EUR),
        (r"M€|millions?\s+d['’]euros\b|millions?\s+(?:€|EUR\b)", 1e6, EUR),
        (r"[kK]€|milliers?\s+d['’]euros\b", 1e3, EUR),
        (r"€|EUR\b|euros?\b", 1.0, EUR),
        (r"%", 1.0, PERCENT),
        (r"points?\b|pts?\b", 1.0, POINTS),
        (r"jours?\b|j\b", 1.0, DAYS),
        (r"milliards?\b", 1e9, None),
        (r"millions?\b", 1e6, None),
        (r"milliers?\b", 1e3, None),
    )
)
# Spans that are never figures
_NOT_FIGURES = re.compile(
    r"\b(?:19|20)\d{2}-\d{2}(?:-\d{2})?\b"
    r"|\b\d{1,2}/\d{1,2}/\d{4}\b"
    r"|\b\d{2}\.\d{2}[A-Z]\b"
    r"|\b[a-z_]+(?:\.[a-z0-9_]+)+\b"
)
# « Priorité 1 », « priorité 2 » : the number that follows is an order number
_PRIORITY_LABEL = re.compile(r"\b[Pp]riorit[ée]$")
_LONGEST_LABEL = 12   # characters, more than any label searched before a number
_RANGE_LINK = re.compile(r"^\s*(?:et|à|a|-|–)\s*$")
_YEARS = range(1900, 2101)


@dataclass(frozen=True)
class TextNumber:
    """One figure of a text. ``readings``: every possible value (two for an ambiguous dot)."""

    text: str
    start: int
    end: int
    value: float
    unit: str | None
    tolerance: float
    readings: tuple[float, ...]
    tolerances: tuple[float, ...]
    multiplier: float = 1.0


def label_before(label: re.Pattern[str], text: str, position: int) -> bool:
    """Whether ``label`` (a pattern that ends with « $ ») is written just before ``position``, spaces set aside. Only these
    characters are read: with the whole beginning of the text for each number, a long text blocked Echo (UX-05)."""
    while position > 0 and text[position - 1] in " \u00a0\u202f":
        position -= 1
    return label.search(text, max(0, position - _LONGEST_LABEL), position) is not None


def _unit_at(text: str, position: int) -> tuple[int, float, str | None] | None:
    """(end, multiplier, unit) of the unit written right after ``position``, else None."""
    for pattern, multiplier, unit in _UNITS:
        match = pattern.match(text, position)
        if match is not None:
            return match.end(), multiplier, unit
    return None


def _readings(match: re.Match[str]) -> list[tuple[float, int]]:
    """(value, decimals) of each possible reading, before sign and multiplier."""
    whole = re.sub(rf"{SPACE}|\.", "", match["int"])
    sep, dec = match["sep"], match["dec"]
    if dec is None:
        return [(float(whole), 0)]
    decimal = (float(f"{whole}.{dec}"), len(dec))
    plain_int = match["int"].isdigit()
    if sep == "." and plain_int and len(dec) == 3:   # 1.083: decimal or thousands
        return [decimal, (float(whole + dec), 0)]
    return [decimal]


def _number(text: str, match: re.Match[str]) -> TextNumber | None:
    start = match.start("sign") if match["sign"] else match.start("int")
    before = text[start - 1] if start > 0 else ""
    if before and (before.isalnum() or before in "_.,"):    # F7, CL-001, N-1, inside a code
        return None
    if match["sign"] and before == "-":
        return None
    end = match.end()
    unit_found = _unit_at(text, end)
    if unit_found is None:
        after = text[end] if end < len(text) else ""
        if after.isalpha() or after == "_":                  # 1er, 46.69B, 2M
            return None
    readings = _readings(match)
    is_plain_integer = match["dec"] is None and match["int"].isdigit() and not match["sign"]
    if unit_found is None and is_plain_integer and int(match["int"]) in _YEARS:
        return None                                          # a year, not a figure
    if unit_found is None and is_plain_integer and label_before(_PRIORITY_LABEL, text, start):
        return None                                          # « Priorité 1 » : an order number
    multiplier, unit = 1.0, None
    if unit_found is not None:
        end, multiplier, unit = unit_found
    sign = -1.0 if match["sign"] in ("-", "−") else 1.0
    values = tuple(sign * value * multiplier for value, _d in readings)
    tolerances = tuple(0.5 * 10 ** (-decimals) * multiplier for _v, decimals in readings)
    return TextNumber(text[start:end], start, end, values[0], unit, tolerances[0], values, tolerances, multiplier)


def _with_unit(number: TextNumber, unit_source: TextNumber) -> TextNumber:
    """``number`` (written without unit) with the unit and multiplier of the end of its range."""
    multiplier = unit_source.multiplier
    values = tuple(v * multiplier for v in number.readings)
    tolerances = tuple(t * multiplier for t in number.tolerances)
    return TextNumber(number.text, number.start, number.end, values[0], unit_source.unit, tolerances[0],
                      values, tolerances, multiplier)


def find_numbers(text: str) -> list[TextNumber]:
    """Every figure of ``text``, in order (see the module docstring for what counts)."""
    excluded = _NOT_FIGURES.finditer(text)
    skipped = next(excluded, None)
    numbers: list[TextNumber] = []
    for match in NUMBER.finditer(text):
        while skipped is not None and skipped.end() <= match.start():   # both lists are in the order of the text
            skipped = next(excluded, None)
        if skipped is not None and skipped.start() < match.end():
            continue
        number = _number(text, match)
        if number is not None:
            numbers.append(number)
    for i in range(len(numbers) - 1):
        first, second = numbers[i], numbers[i + 1]
        if first.unit is None and second.unit is not None and _RANGE_LINK.match(text[first.end:second.start]):
            numbers[i] = _with_unit(first, second)
    return numbers


def without_figures(text: str, units: Collection[str] | None = None) -> str:
    """``text`` with « … » in the place of each figure, or of those in one of ``units`` only."""
    for number in reversed(find_numbers(text)):
        if units is None or number.unit in units:
            text = f"{text[:number.start]}…{text[number.end:]}"
    return text


__all__ = ["DAYS", "EUR", "NUMBER", "PERCENT", "POINTS", "SPACE", "TextNumber", "find_numbers", "label_before", "without_figures"]
