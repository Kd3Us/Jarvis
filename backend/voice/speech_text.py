"""The text a voice can say (VOI-03): plain French sentences, from a Markdown answer full of symbols.

``spoken_sentences`` removes the marks (titles, bold, lists, links, emojis), reads a table line by line, says
that a formula is on the screen instead of spelling it, and writes the figures as they are said
(``voice.spoken_figures``). What is left goes through a list of allowed characters: a symbol the rules forgot is
never pronounced.

Pure functions, no network. Nothing here changes what the screen shows. The result is sent to the speech model,
which reads French words better than figures and signs.
"""

from __future__ import annotations

import html
import re
import unicodedata

from voice.spoken_figures import between_figures, say_figures

FORMULA_ON_SCREEN = "formule affichée à l'écran"
LINK_ON_SCREEN = "un lien affiché à l'écran"
ADDRESS_ON_SCREEN = "une adresse affichée à l'écran"
REST_OF_TABLE = "La suite du tableau est à l'écran."
REST_ON_SCREEN = "La suite est à l'écran."
MAX_TABLE_ROWS = 5
MAX_SENTENCE_CHARS = 300
MAX_SPOKEN_CHARS = 12_000   # numbers in words can make a text ten times longer (time and cost)

# --- 1. characters, HTML and LaTeX ------------------------------------------------------------------

_INVISIBLE = re.compile("[\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff\ufe0e\ufe0f\u20e3]")
_LINE_BREAKS = re.compile("[\u2028\u2029]")
_HYPHENS = re.compile("[\u2010-\u2012\u207b\ufe63\uff0d]")   # typographic hyphens of « N-1 » and « -5 % »
_SPACES = re.compile(r"[^\S\n]+")
_HTML_TAG = re.compile(r"</?[a-zA-Z][\w-]*(?: [^<>\n]{0,200})?/?>")
_FENCE = re.compile(r"^\s*(?:```|~~~).*$", re.MULTILINE)
_DISPLAY_MATH = re.compile(r"\$\$([^$]{1,2000})\$\$|\\\[([\s\S]{1,2000}?)\\\]|\\\(([^\n]{1,2000}?)\\\)")
_INLINE_MATH = re.compile(r"\$(?=[^\s$])([^$\n]{1,500}?)(?<=[^\s$])\$(?!\d)")
_LATEX_SPACE = re.compile(r"\\[,;:! ]|\{,\}|~")


def _math(match: re.Match) -> str:
    """A formula that is only a figure is read; any other one is on the screen."""
    inside = next(group for group in match.groups() if group is not None)
    plain = _LATEX_SPACE.sub(lambda m: "," if m.group() == "{,}" else " ", inside).replace("\\%", "%")
    return f" {plain} " if re.fullmatch(r"[\d\s.,%€+-]+", plain) else f" {FORMULA_ON_SCREEN} "


def _characters(text: str) -> str:
    """One kind of space, of hyphen and of line break; no HTML, no fence, no formula."""
    text = unicodedata.normalize("NFC", _LINE_BREAKS.sub("\n", text))
    text = _HTML_TAG.sub(" ", html.unescape(_INVISIBLE.sub("", text)))
    text = _FENCE.sub("", _SPACES.sub(" ", _HYPHENS.sub("-", text)))
    return _SPACES.sub(" ", _INLINE_MATH.sub(_math, _DISPLAY_MATH.sub(_math, text)))


# --- 2. lines and tables --------------------------------------------------------------------------------

_RULE = re.compile(r"^\s*(?:[-*_=]\s*){3,}$")
_LINE_MARK = re.compile(r"^\s*(?:#{1,6}(?=\s|$)|>(?!=| ?\d)|[-*+•◦▪‣·](?=\s)|\d{1,3}[.)](?=\s))\s*")   # not « > 10 % »
_TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)*\|?\s*$")
_LOSS_CELL = re.compile(r"^\((?=\d)([\d ,.]+(?: ?[kKM]?€)?)\)(?= ?[kKM]?€?$)")   # (45 000): a loss, in accounting
_YES_NO = {"❌": "non", "✗": "non", "✘": "non", "✖": "non", "✅": "oui", "✓": "oui", "✔": "oui", "☑": "oui"}


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _cell(cell: str) -> str:
    """The words of a cell that follows a title, "" when there is nothing to say."""
    cell = _YES_NO.get(cell, _LOSS_CELL.sub(r"-\1", cell))
    return cell if any(char.isalnum() for char in cell) else ""


def _table_sentences(rows: list[str]) -> list[str]:
    """« first cell, header, value, header, value. » for each row; the header alone when there is no row."""
    has_header = len(rows) > 1 and _TABLE_RULE.match(rows[1]) is not None
    header = _cells(rows[0]) if has_header else []
    body = [_cells(row) for row in rows[2 if has_header else 0:] if not _TABLE_RULE.match(row)]
    said = []
    for cells in body[:MAX_TABLE_ROWS]:
        parts = [cells[0]]
        for index, cell in enumerate(map(_cell, cells[1:]), start=1):
            if cell:
                parts += [header[index], cell] if index < len(header) else [cell]
        said.append(", ".join(part for part in parts if part))
    return said + ([REST_OF_TABLE] if len(body) > MAX_TABLE_ROWS else [])


def _lines(text: str) -> list[str]:
    """The lines to say, marks of line removed, tables turned into lines."""
    lines, table = [], []
    for line in [*text.split("\n"), ""]:
        if line.lstrip().startswith("|") and line.count("|") > 1:
            table.append(line)
            continue
        if table:
            lines += _table_sentences(table)
            table = []
        if _RULE.match(line):
            continue
        while (mark := _LINE_MARK.match(line)) and mark.end():   # « > - text »: several marks
            line = line[mark.end():]
        lines.append(line)
    return lines


# --- 3. one line: links, abbreviations, marks, signs ----------------------------------------------------------

_IMAGE_OR_LINK = re.compile(r"!?\[([^\[\]\n]{0,300})\]\([^()\s]{0,2000}\)")
_ADDRESS = re.compile(r"\b[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63}){1,4}")
_URL = re.compile(r"<?\b(?:https?://|www\.)[^\s<>()]{1,2000}(?<![.,;:!?])>?")
_FILE = re.compile(r"\b([\w-]{1,100})\.(?:pdf|csv|md|json|xlsx?|docx?|txt|png|jpe?g)\b", re.IGNORECASE)
_REFERENCE = re.compile(r"\[\d{1,3}\]| ?\([a-z]{1,40}(?:_[a-z]{1,40})+\)")   # [1], (technical_name)
_CAPITAL = "[A-ZÀ-Ý]"

# Read in this order, before the figures
_WORDS = tuple((re.compile(pattern), words) for pattern, words in (
    (rf"(?<!\d )(?<!\d)\bM\. (?={_CAPITAL})", "Monsieur "),          # not « 7,2 M. La marge »
    (r"\bMme\b\.?", "Madame"),
    (rf"\betc\.(?=\s*$|\s+{_CAPITAL})", "et cetera."), (r"\betc\b\.?", "et cetera"),
    (r"\b[cC]f\b\.?", "voir"), (r"\bvs\b\.?", "contre"), (r"\benv\. ", "environ "),
    (r"\bp(?:ar|\.) ex\.", "par exemple"), (r"\bmax\.(?= )", "maximum"),
    (r"\bpp?\. ?(?=\d)", "page "), (r"\b[nN]° ?", "numéro "), (r"\bet/ou\b", "et ou"),
    (r"\bCA\b", "chiffre d'affaires"), (r"\bBFR\b", "besoin en fonds de roulement"),
    (r"\bEBE\b", "excédent brut d'exploitation"), (r"\bHT\b", "hors taxes"), (r"\bTTC\b", "toutes taxes comprises"),
    (r"(?<=\d) ?pts?\b", " points"), (r"(?<=\d) ?j\b", " jours"),
    # Signs made of several characters, or that depend on what is around them
    (r"\+ ?/ ?[-−–]", "±"), (r" ?(?:-{1,2}|={1,2})> ?", " → "), (r"(?<=\*\*) [-–] ", ", "),
    (r"(?<=[\w)%€]) \*+ (?=[\w(])", " × "), (r"(?<!~)~ ?(?=[-−\d])", "≈"),
))
_MARKS = re.compile(r"(?<!\d)\*+|\*+(?!\d)|`|~~")

# Read after the figures; two characters before one
_SIGNS = (
    ("’", "'"), ("‘", "'"), ("…", "."), ("%", " pour cent "), ("‰", " pour mille "), ("€", " euros "),
    ("$", " dollars "), ("&", " et "), ("≥", " supérieur ou égal à "), (">=", " supérieur ou égal à "),
    ("≤", " inférieur ou égal à "), ("<=", " inférieur ou égal à "), ("≈", " environ "), ("≠", " différent de "),
    (">", " supérieur à "), ("<", " inférieur à "), ("=", " égale "), ("×", " fois "), ("÷", " divisé par "),
    ("±", " plus ou moins "), ("²", " au carré "), ("³", " au cube "), ("½", " un demi "), ("¼", " un quart "),
    ("¾", " trois quarts "), ("⅓", " un tiers "), ("⅔", " deux tiers "),
    ("↑", " en hausse "), ("↗", " en hausse "), ("▲", " en hausse "),
    ("↓", " en baisse "), ("↘", " en baisse "), ("▼", " en baisse "),
    ("→", ", "), ("⇒", ", "), ("—", ", "), ("–", ", "), ("(", ", "), (")", ", "), (":", ", "), (";", ", "), ("|", ", "),
)
_PAUSES = re.compile(r"[ ,]*,[ ,]*")


def _file_name(match: re.Match) -> str:
    """« crm-clients.csv » is « crm clients »; « 2025-12-11 » keeps its hyphens, to be read as a date."""
    return re.sub(r"(\d{4}-\d{2}-\d{2})|-", lambda m: m[1] or " ", match[1])


def _allowed(char: str) -> bool:
    return char.isdigit() or char in " .,!?'-" or unicodedata.category(char)[0] in "LM"


def _plain(line: str) -> str:
    """One line of text without any mark or symbol, its figures in words."""
    line = _URL.sub(LINK_ON_SCREEN, _ADDRESS.sub(ADDRESS_ON_SCREEN, _IMAGE_OR_LINK.sub(r"\1", line)))
    line = _REFERENCE.sub("", _FILE.sub(_file_name, line))
    for pattern, words in _WORDS:
        line = pattern.sub(words, line)
    line = say_figures(_MARKS.sub("", line).replace("_", " "))
    line = line.replace(" - ", ", ")
    for sign, words in _SIGNS:
        line = line.replace(sign, words)
    line = "".join(char if _allowed(char) else " " for char in line)
    # The punctuation left by what was removed
    line = re.sub(r"(?<!\w)['-]+|['-]+(?!\w)", " ", line)
    line = _PAUSES.sub(", ", _SPACES.sub(" ", line))
    line = re.sub(r"[ ,.]*([.!?])[ .,]*(?=[.!?])", "", line)   # « ?!. » keeps its last mark
    line = re.sub(r"[ ,]+\.", ".", line)
    line = re.sub(r"([.!?]),", r"\1", line)
    return line.strip(" ,-'").lstrip(".!? ,")


# --- 4. sentences ------------------------------------------------------------------------------------------------

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
_CUT_AT = re.compile(r"(?<=,) ")


def _cut(piece: str) -> int:
    """Where to cut ``piece``, longer than the limit: at the last space that is not inside a number."""
    spaces = [index for index, char in enumerate(piece[:MAX_SENTENCE_CHARS]) if char == " "]
    for index in reversed(spaces):
        if index and not between_figures(piece[:index].rpartition(" ")[2], piece[index + 1:].partition(" ")[0]):
            return index
    return spaces[-1] if spaces and spaces[-1] else MAX_SENTENCE_CHARS


def _short_enough(sentence: str) -> list[str]:
    """A sentence over the limit is cut at a comma, else at a space."""
    if len(sentence) <= MAX_SENTENCE_CHARS:
        return [sentence]
    parts, current = [], ""
    for piece in _CUT_AT.split(sentence):
        while len(piece) > MAX_SENTENCE_CHARS:
            cut = _cut(piece)
            parts += [current] if current else []
            parts.append(piece[:cut])
            current, piece = "", piece[cut:].strip()
        if current and len(current) + 1 + len(piece) > MAX_SENTENCE_CHARS:
            parts.append(current)
            current = piece
        else:
            current = f"{current} {piece}".strip()
    return [*parts, current] if current else parts


def _with_end(sentence: str) -> str:
    """The sentence and its last mark, "" when it has no word."""
    sentence = sentence.strip(" ,").lstrip(".!? ,")
    if not any(char.isalnum() for char in sentence):
        return ""
    return sentence if sentence[-1] in ".!?" else f"{sentence}."


def spoken_sentences(text: str) -> list[str]:
    """The sentences to say, in order. Empty when there is nothing to say (symbols only)."""
    sentences, total = [], 0
    for line in _lines(_characters(text)):
        for sentence in _SENTENCE_END.split(_plain(line)):
            for part in filter(None, map(_with_end, _short_enough(sentence))):
                total += len(part)
                if total > MAX_SPOKEN_CHARS:
                    return [*sentences, REST_ON_SCREEN]
                sentences.append(part)
    return sentences
