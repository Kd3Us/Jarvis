"""Figures as they are said (VOI-03): amounts, percentages, dates, ranks, codes and short calculations, in words.

``say_figures`` gets one line without its Markdown marks. **A figure must never change**, nor lose its sign: every
format a model was seen to write, or could write, has a test in jarvis_tests/test_speech_text.py. The order of the
steps matters: a date, a code or an hour is recognised before the plain numbers it is made of.
"""

from __future__ import annotations

import re

from voice.french_numbers import (
    NUMBER_WORDS,
    integer_words,
    number_words,
    ordinal_words,
)

CALCULATION_ON_SCREEN = "calcul affiché à l'écran"
MONTHS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
          "novembre", "décembre")

NUMBER = r"\d{1,3}(?: \d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?"   # 7 200 000,50 or 1.26
ALONE = r"(?<![\w,.])"                                       # not the end of a word or of another number


def _pause(match: re.Match) -> str:
    """A comma when a figure follows: « N-1 120 000 € », « CL-001 840 000 € » hold two numbers, not one."""
    return "," if re.match(r" \d", match.string[match.end():match.end() + 2]) else ""


# --- 1. the years of the accounts, then one way to write a figure -----------------------------------------

_YEAR_BEFORE = re.compile(r"\b([Nn]) ?[-−–] ?(\d)\b")
_YEAR_AFTER = re.compile(r"\b([NnJM]) ?\+ ?(\d{1,3})\b")
# 1.083.000: dots between the thousands. Sure with two of them, before a decimal comma or before a currency
_DOTS = re.compile(rf"{ALONE}\d{{1,3}}(?:(?:\.\d{{3}}){{2,}}(?![\d.])|(?:\.\d{{3}})+(?=,\d| ?(?:€|euros?\b|EUR\b)))")
_GLUED = re.compile(rf"{ALONE}({NUMBER})(x|Mds?|M|k|K|ans?|jours?|kg|km)\b")   # 7,2M, 2,3x
_TIMES = re.compile(r"(?<=\d) ?x\b|\bx ?(?=\d)")
_CURRENCY = r"€|EUR|\$|USD|euros?|dollars?|d'"
_SCALE = re.compile(rf"(?<=\d) (Mds?|M|k|K)\b(?! ?(?:{_CURRENCY}))")           # 7,2 M, no currency after it
_SCALE_WORDS = {"k": "mille", "K": "mille", "M": "millions", "Md": "milliards", "Mds": "milliards"}
_UNIT_ALONE = re.compile(r"(?<!\d)(?<!\d )\b(Mds?|M|k|K)€")                    # « Montant (k€) », title of a column
_UNIT_WORDS = {"k": "milliers", "K": "milliers", "M": "millions", "Md": "milliards", "Mds": "milliards"}


def _account_years(line: str) -> str:
    """N-1, N+1 and J+10."""
    line = _YEAR_BEFORE.sub(lambda m: f"{m[1]} moins {integer_words(int(m[2]))}{_pause(m)}", line)
    return _YEAR_AFTER.sub(lambda m: f"{m[1]} plus {integer_words(int(m[2]))}", line)


def _one_format(line: str) -> str:
    line = _DOTS.sub(lambda m: m[0].replace(".", ""), line)
    line = _TIMES.sub(" fois ", _GLUED.sub(r"\1 \2", line))
    line = _UNIT_ALONE.sub(lambda m: f"{_UNIT_WORDS[m[1]]} d'euros", line)
    return _SCALE.sub(lambda m: f" {_SCALE_WORDS[m[1]]}", line)


# --- 2. dates, hours, codes, ranks ------------------------------------------------------------------------

_DATE = re.compile(r"(?<![\d./])(\d{1,2})([/.])(\d{1,2})\2(\d{4}|\d{2})\b(?![./]\d)")
_ISO_DATE = re.compile(r"\b(\d{4})[-/](\d{2})[-/](\d{2})\b")
_MONTH = re.compile(r"\b(0?[1-9]|1[0-2])/((?:19|20)\d{2})\b")
_YEARS = re.compile(r"\b((?:19|20)\d{2})/((?:19|20)\d{2}|\d{2})\b")
_PHONE = re.compile(r"\b0\d(?:\.\d{2}){4}\b")
_NAF = re.compile(r"\b(\d{2})\.(\d{2})([A-Z])\b")
_CODE = re.compile(r"\b([^\W\d_]{1,20})-(\d{1,20})\b")
_HOUR = re.compile(r"\b(\d{1,2}) ?h(?: ?(\d{2}))?\b|\b([01]\d|2[0-3]):([0-5]\d)\b")
_RANK = re.compile(r"\b(\d{1,3}) ?(ers?|re|ère|e|es|ème|èmes|eme)\b(?!-\w)")   # 2e client, not 3 e-mails


def _date(day: str, month: str, year: str, raw: str) -> str:
    """The date in words, ``raw`` when it is not one."""
    if not (1 <= int(day) <= 31 and 1 <= int(month) <= 12):
        return raw
    year = year if len(year) == 4 else f"20{year}"
    return f"{'premier' if int(day) == 1 else int(day)} {MONTHS[int(month) - 1]} {year}"


def _hour(match: re.Match) -> str:
    hours, minutes = (match[1], match[2]) if match[1] else (match[3], match[4])
    return f"{int(hours)} heure{'s' if int(hours) > 1 else ''} {minutes or ''}"


def _rank(match: re.Match) -> str:
    return ordinal_words(int(match[1]), feminine=match[2] in ("re", "ère")) if int(match[1]) else match[0]


def _dates_and_codes(line: str) -> str:
    line = _DATE.sub(lambda m: _date(m[1], m[3], m[4], m[0].replace("/", ", ")), line)   # 30/60/90 jours
    line = _ISO_DATE.sub(lambda m: _date(m[3], m[2], m[1], m[0]), line)
    line = _MONTH.sub(lambda m: f"{MONTHS[int(m[1]) - 1]} {m[2]}", line)
    line = _YEARS.sub(r"\1 \2", line)
    line = _PHONE.sub(lambda m: m[0].replace(".", " "), line)
    line = _NAF.sub(r"\1 \2 \3", line)
    line = _CODE.sub(lambda m: f"{m[1]} {number_words(m[2])}{_pause(m)}", line)
    return _RANK.sub(_rank, _HOUR.sub(_hour, line))


# --- 3. calculations, signs, ranges ------------------------------------------------------------------------

_OPERAND = rf"\(?[-−]?(?:{NUMBER})\)?"
_CALCULATION = re.compile(rf"{ALONE}{_OPERAND}(?: ?[*/×÷+−-] ?{_OPERAND}){{1,40}}(?!\w)")
_DIVISION = re.compile(r"(?<=[^\W\d]|\)) / (?=[^\W\d]|\()")                   # résultat net / CA
_LOSS = re.compile(rf"(?<!\w)\(({NUMBER})\)(?= ?(?:Mds?|M|k|K)?€)")          # (45 000) €: a loss, in accounting
_DIFFERENCE = re.compile(r"(?<=\d) [-−–] (?=\d[\d ,.]*=)")                    # 27 - 25 = 2
_RANGE = re.compile(r"(?<=\d)(?:[-–]| [-–] )(?=\d)|(?<=\d[%€])[-–](?=\d)|(?<=\d [%€])[-–](?=\d)")   # 30-45, 10 %-15 %
_MINUS = re.compile(r"(?<![\w)])(?:[-−–](?=\d)|[-−] (?=\d))|(?<=\d)−(?=\d)")
_PLUS = re.compile(r"(?<![\w)])\+ ?(?=\d)")


def _calculation(match: re.Match) -> str:
    """« 12/20 » and « 3 × 500 » are said; a longer calculation is on the screen."""
    text = match[0]
    if not re.search(r"[*/×÷]", text):
        return text   # « 30-45 », « 27 - 25 »: a range or a difference, read below
    if sum(text.count(sign) for sign in "+*/×÷−-") == 1 and "(" not in text and ")" not in text:
        if "×" in text or "*" in text:
            return re.sub(r" ?[×*] ?", " fois ", text)
        if "/" in text and max(len(part.strip()) for part in text.split("/")) < 4:
            return re.sub(r" ?/ ?", " sur ", text)
    whole = text[0] == "(" and text[-1] == ")"
    return f", {CALCULATION_ON_SCREEN}, " if whole else f" {CALCULATION_ON_SCREEN} "


def _operations(line: str) -> str:
    line = _LOSS.sub(r" -\1", _CALCULATION.sub(_calculation, _DIVISION.sub(" sur ", line)))
    line = _RANGE.sub(" à ", _DIFFERENCE.sub(" moins ", line))
    return _PLUS.sub(" plus ", _MINUS.sub(" moins ", line))


# --- 4. amounts and plain numbers --------------------------------------------------------------------------------

_PER = re.compile(r"(?<=[€%$]) ?/ ?|/ ?(?=(?:ans?|mois|jours?|semaines?|trimestres?|heures?|clients?|salariés?)\b)")
_AMOUNT = re.compile(rf"{ALONE}({NUMBER}) ?(Mds?|M|k|K|milliards?|millions?)? ?(?:d'|de )?"
                     r"(€|euros?\b|EUR\b|\$|dollars?\b|USD\b)")
_PLAIN = re.compile(rf"{ALONE}({NUMBER})(?!\w|[.,]\d)")
_BIG = {"M": "million", "Md": "milliard", "Mds": "milliard", "million": "million", "millions": "million",
        "milliard": "milliard", "milliards": "milliard"}
_THOUSANDS = ("k", "K")
_LONGEST_AMOUNT = 12   # digits; above, it is a reference, said digit by digit
# « un » in front of these words can only come from a figure
_ONE_FEMININE = re.compile(r"\bun(?= (?:actions?|années?|créances?|dettes?|entreprises?|étapes?|factures?|heures?|"
                           r"limites?|questions?|remises?|semaines?|sources?)\b)")


def _digits(number: str) -> tuple[str, str]:
    """« 7 200 000,50 » -> ("7200000", "50")."""
    whole, _, decimals = number.replace(" ", "").replace(".", ",").partition(",")
    return whole, decimals


def _amount(match: re.Match) -> str:
    whole, decimals = _digits(match[1])
    scale, unit = match[2], match[3]
    if len(whole) > _LONGEST_AMOUNT:
        return f" {number_words(whole)} {scale or ''}{unit} "
    euros = not unit.startswith(("$", "dollar", "USD"))
    currency, of = ("euro", "d'") if euros else ("dollar", "de ")
    if scale in _BIG:   # 1,1 M€ is « un virgule un million d'euros »
        return f" {number_words(whole, decimals)} {_BIG[scale]}{'s' if int(whole) > 1 else ''} {of}{currency}s "
    if scale in _THOUSANDS:   # 1,5 k€ is « mille cinq cents euros »
        whole, decimals = str(round(float(f"{whole}.{decimals or 0}") * 1000)), ""
    units = int(whole)
    plural = "s" if units > 1 else ""
    if len(decimals.rstrip("0")) > 2:   # 0,1582 €: a unit price is not cut to the cents
        return f" {number_words(whole, decimals)} {currency}{plural} "
    cents = int((decimals + "00")[:2])
    if units == 0 and cents:
        return f" {integer_words(cents)} centime{'s' if cents > 1 else ''} "
    round_millions = units >= 10 ** 6 and units % 10 ** 6 == 0   # « deux millions d'euros »
    words = f" {integer_words(units)} {of if round_millions else ''}{currency}{plural} "
    return f"{words}{integer_words(cents)} " if cents else words


def _numbers(line: str) -> str:
    line = _AMOUNT.sub(_amount, _PER.sub(" par ", line))
    line = _PLAIN.sub(lambda m: number_words(*_digits(m[1])), line)
    return _ONE_FEMININE.sub("une", line)


def say_figures(line: str) -> str:
    """``line`` with its figures in French words."""
    return _numbers(_operations(_dates_and_codes(_one_format(_account_years(line)))))


def between_figures(before: str, after: str) -> bool:
    """True when both words belong to a number in words: a long sentence is not cut there."""
    return all(part in NUMBER_WORDS for word in (before, after) for part in word.split("-"))
