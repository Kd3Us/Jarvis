"""Read one table cell as an amount, exactly as printed (never multiplied, never guessed).

``parse_amount`` returns an ``int`` (no decimals), a ``float`` (comma decimals), or one of three
markers: ``EMPTY`` (blank cell), ``DASH`` (a dash: zero or nothing, the document does not say),
``INVALID`` (anything else, including odd formats such as ``1.083``, and ``12,000``: twelve in
French, twelve thousand in English). A currency printed after the amount (« 12 000 € », « 12 k€ »)
is not part of the number: ``currency_of`` gives it (DAT-03).
"""

from __future__ import annotations

import re


class _Marker:
    __slots__ = ("name",)

    def __init__(self, name: str) -> None:
        self.name = name

    def __repr__(self) -> str:
        return self.name


EMPTY = _Marker("EMPTY")
DASH = _Marker("DASH")
INVALID = _Marker("INVALID")

DASHES = frozenset({"-", "‐", "‑", "‒", "–", "—", "−"})
MINUS_SIGNS = ("-", "−", "–")
NARROW_SPACES = {" ": " ", " ": " ", " ": " "}
_NUMBER = re.compile(r"^(\d{1,3}(?: \d{3})+|\d+)(?:,(\d+))?$")
_ENGLISH_THOUSANDS = re.compile(r"^\d{1,3},\d{3}$")
_CURRENCY = re.compile(r"\s*(k€|m€|€|keur|meur|eur|euros?)$", re.IGNORECASE)
_PERCENTAGE = re.compile(r"^\(?[+\-−–]?\s*\d[\d ]*(?:[.,]\d+)?\s*%\)?$")


def normalize_spaces(text: str) -> str:
    """Non-breaking and thin spaces become plain spaces (same length, positions kept)."""
    for char, plain in NARROW_SPACES.items():
        text = text.replace(char, plain)
    return text


def currency_of(cell: str) -> str | None:
    """« k€ » for « 12 k€ » or « (12 k€) », None when no currency follows the amount."""
    match = _CURRENCY.search(normalize_spaces(cell).strip().removesuffix(")"))
    return match.group(1) if match else None


def is_percentage(cell: str) -> bool:
    """« 12 % », « +137,2 % »: never an amount, whatever the title of its column."""
    return bool(_PERCENTAGE.match(normalize_spaces(cell).strip()))


TOO_LARGE = 10 ** 10  # « 895 800 804 500 » is two amounts read as one


def parse_amount(cell: str) -> int | float | _Marker:
    text = normalize_spaces(cell).strip()
    if not text:
        return EMPTY
    text = _CURRENCY.sub("", text)
    if text in DASHES:
        return DASH
    negative = False
    if text.startswith("(") and text.endswith(")"):
        negative, text = True, _CURRENCY.sub("", text[1:-1].strip())
    elif text.startswith(MINUS_SIGNS):
        negative, text = True, text[1:].strip()
    match = _NUMBER.match(text)
    if not match or _ENGLISH_THOUSANDS.match(text):
        return INVALID
    integer = int(match.group(1).replace(" ", ""))
    if integer >= TOO_LARGE:
        return INVALID
    number: int | float = float(f"{integer}.{match.group(2)}") if match.group(2) else integer
    return -number if negative else number


def is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)
