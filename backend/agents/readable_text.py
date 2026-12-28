"""Readable sentences (INT-01, D36): how a text of the agents is written, never what it is worth.

``readable_text(text)`` is applied by the code:
- to the ``texte`` of a finding when it is recorded, before its numbers are attached to their sources;
- to the final answer;
- to the figure of a finding where it is shown (the recorded ``chiffre`` stays as it was written).

What it changes, line by line:
- numbers: decimal comma, thousands separated by a space, one space before the unit, « € » for « EUR »,
  no « ratio » after a decimal number;
- « vs » becomes « contre »;
- the name of a technical file (``.md``, ``.csv``, ``.json``) leaves the sentence: the source of a finding
  is in its ``source``. The uploaded PDF keeps its name.

What is not a figure stays as it is (``agents.text_numbers``): years, dates, NAF codes, identifiers. So do
an ambiguous number (« 1.083 »), a formula (« 54000/6000000*100 ») and a number that follows a reference
word (« classe 46.39 »). When the values read before and after differ, the line keeps its numbers as written.
"""

from __future__ import annotations

import re

from agents.text_numbers import NUMBER, SPACE, TextNumber, find_numbers, label_before

# --- numbers ----------------------------------------------------------------------------------------

# A number without unit right after one of these words is a reference, not a figure
_REFERENCE_LABEL = re.compile(
    r"(?:\b(?:NAF|APE|SIREN|SIRET|codes?|classes?|articles?|versions?|pages?|lignes?|comptes?|factures?"
    r"|commandes?|contrats?|numéros?|références?)|\bp\.|\bréf\.|n°|§)$", re.IGNORECASE)
# A number without unit glued to an operator (formula), a dash (range) or a dot (« 31.12.2025 »)
_OPERATOR_BEFORE = re.compile(r"[\d)][*/×÷+^]$")
_OPERATOR_AFTER = re.compile(r"[*/×÷+^][\d(]|-\d|\.\d")
_MONTH_AND_YEAR = re.compile(r"(?:0?[1-9]|1[0-2])\.(?:19|20)\d{2}")
_LARGE_AMOUNT_DIGITS = (6, 7)   # without unit: 5 digits may be a postal code, 9 a SIREN, 14 a SIRET
_RATIO_WORD = re.compile(rf"(?<=\d)(,\d+){SPACE}+ratios?\b(?!{SPACE}+(?:d['’]|de\b|du\b|des\b|sectoriel))")
_VERSUS = re.compile(r"\bvs\b\.?")


def _unit_text(number: TextNumber) -> str:
    return number.text[NUMBER.match(number.text).end():].strip()


def _is_figure(text: str, number: TextNumber) -> bool:
    """False: the number stays exactly as written."""
    if len(number.readings) > 1:
        return False
    if _unit_text(number):
        return True
    return not (_OPERATOR_BEFORE.search(text, max(0, number.start - 2), number.start)
                or _OPERATOR_AFTER.match(text, number.end)
                or label_before(_REFERENCE_LABEL, text, number.start) or _MONTH_AND_YEAR.fullmatch(number.text))


def _french_number(number: TextNumber) -> str:
    parts = NUMBER.match(number.text)
    digits, decimals, unit = re.sub(r"\D", "", parts["int"]), parts["dec"], _unit_text(number)
    grouped = (unit or number.unit or decimals or not parts["int"].isdigit()
               or len(digits) in _LARGE_AMOUNT_DIGITS)
    if grouped and not digits.startswith("0"):
        digits = f"{int(digits):,}".replace(",", " ")
    return (f"{parts['sign'] or ''}{digits}{',' + decimals if decimals else ''}"
            f"{' ' + unit.replace('EUR', '€') if unit else ''}")


def _with_french_numbers(line: str) -> str:
    numbers = find_numbers(line)
    pieces, copied = [], 0
    for number in numbers:
        if _is_figure(line, number):
            pieces += [line[copied:number.start], _french_number(number)]
            copied = number.end
    readable = "".join([*pieces, line[copied:]])
    if [n.value for n in find_numbers(readable)] != [n.value for n in numbers]:
        return line
    return readable


# --- file names -------------------------------------------------------------------------------------

_FILE = r"[\w./\\-]{0,120}\w\.(?:md|csv|json)\b"
_FILE_OR_QUOTED = rf"(?:«{SPACE}*{_FILE}{SPACE}*»|“{_FILE}”|\"{_FILE}\"|`{_FILE}`|{_FILE})"
_HAS_FILE = re.compile(_FILE)
# From the first space only: tried again from each one, a long blank blocked Echo (UX-05)
_FIRST_SPACES = rf"(?:(?<!{SPACE}){SPACE}+)?"
_PARENTHESIS = re.compile(rf"{_FIRST_SPACES}\(([^()]*)\)")
_SEPARATOR = re.compile(rf"({_FIRST_SPACES}(?:;|,(?!\d)){SPACE}*)")
_NAMED_FILE = re.compile(rf"\b(fiches?|fichiers?|documents?|notes?|tableaux?)(?:{SPACE}+internes?)?{SPACE}+"
                         rf"{_FILE_OR_QUOTED}", re.IGNORECASE)
_FILE_ALONE = re.compile(rf"(?:\b(de|le|du|au|ce){SPACE}+)?{_FILE_OR_QUOTED}", re.IGNORECASE)


def _only_names_a_file(segment: str) -> bool:
    return bool(_HAS_FILE.search(segment)) and not any(number.unit for number in find_numbers(segment))


def _without_file_segments(match: re.Match[str]) -> str:
    """« (bilan.pdf, page 2 ; repère : x.md) » → « (bilan.pdf, page 2) »; nothing left: no parenthesis."""
    if not _HAS_FILE.search(match[1]):
        return match[0]
    pieces = _SEPARATOR.split(match[1])   # segment, separator, segment, …
    kept = ""
    for i in range(0, len(pieces), 2):
        if not _only_names_a_file(pieces[i]):
            kept += (pieces[i - 1] if kept else "") + pieces[i]
    return match[0].replace(match[1], kept) if kept.strip() else ""


def _named_file(match: re.Match[str]) -> str:
    noun = match[1]
    return f"{noun} interne{'s' if noun[-1].lower() in 'sx' else ''}"


def _file_alone(match: re.Match[str]) -> str:
    article = match[1]
    if article is None:
        start = match.string[:match.start()].rstrip()
        return "Un document interne" if not start or start[-1] in ".!?" else "un document interne"
    if article.lower() == "de":
        return f"{article[0]}'un document interne"
    return f"{article} document interne"


def _without_file_names(line: str) -> str:
    if not _HAS_FILE.search(line):
        return line
    cleaned = _PARENTHESIS.sub(_without_file_segments, line)
    cleaned = _FILE_ALONE.sub(_file_alone, _NAMED_FILE.sub(_named_file, cleaned))
    if not line.startswith(" "):
        cleaned = cleaned.lstrip(" ")
    return cleaned if cleaned.strip() else line   # a text is never emptied


# --- both -------------------------------------------------------------------------------------------


def readable_text(text: str) -> str:
    """``text`` with readable numbers and no technical file name. A second pass changes nothing."""
    lines = []
    for line in text.split("\n"):
        line = _with_french_numbers(_without_file_names(line))
        lines.append(_VERSUS.sub("contre", _RATIO_WORD.sub(r"\1", line)))
    return "\n".join(lines)


__all__ = ["readable_text"]
