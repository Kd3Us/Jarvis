"""Amounts that a document prints on several lines: the purchases and the staff costs (DAT-03).

The French chart of accounts has no line for the purchases consumed: a booklet prints « Achats de marchandises » and
« Variation de stock », and the amount is their sum. In the same way, « Salaires et traitements » and « Charges sociales ».
One of these lines alone is a wrong amount that looks right, and a model can point at one of them only. So the code looks
for them itself, by the numbers of the accounts or by the usual words, **whatever the model answered**:

- such an amount is never given, and Echo gives no sum of its own: the lines are the candidates of an ``ambiguous`` value;
- one line is accepted: the one that prints their sum, checked by the code. With a variation of stock, its label must also
  say so (« Coût d'achat des marchandises vendues », « Achats consommés »): 5 760 = 5 800 - 40 is also 5 800 = 5 760 + 40,
  and the sign of a variation has no convention, so the amounts alone do not tell which line is the sum.

Only these two fields. Both are in the total of the operating expenses: when one is not read, this total can no longer show
that the other is wrong (DAT-02). The other amounts often split, tangible assets and reserves, are in other totals.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from .amounts import is_number, is_percentage, parse_amount
from .pdf_lines import split_cells
from .tables import PERIODS, Layout, TableRow
from .values import ambiguous, candidate, missing

PURCHASES, STAFF_COSTS = "income_statement.cost_of_goods_sold", "income_statement.personnel_costs"
MAX_LINES_APART = 4     # so close, two parts always go together; further apart, only when no result stands between them
HALF_UNIT = 0.5         # a printed amount may be rounded by that much, as in validation.py
MAX_ACCOUNTS = 40       # lines of accounts under one heading
MAX_CONSUMED = 40       # lines « Achats consommés » to compare with all the others: beyond, they are parts like the others
MAX_LABELS, MAX_LABEL_CHARS = 4, 60     # in a reason
MAX_LABEL_READ = 200

# --- what a line is a part of --------------------------------------------------------------------------------

BOUGHT, CHANGE, STOCK = "purchases", "variation of stock", "stock at a date"
WAGES, SOCIAL = "wages", "social charges"

# The number of an account says what it is, whatever its label
_ACCOUNT = re.compile(r"([67]\d\d)\d*\b")
_ACCOUNTS = {
    PURCHASES: {"601": BOUGHT, "602": BOUGHT, "603": CHANGE, "607": BOUGHT, "608": BOUGHT, "609": BOUGHT},
    STAFF_COSTS: {"641": WAGES, "644": WAGES, "645": SOCIAL, "646": SOCIAL, "647": SOCIAL, "648": SOCIAL},
}
# Else its words, in small letters and without accents
_DETAIL = re.compile(r"(dont|y compris)\b")             # of the line above
_TOTAL = re.compile(r"\b(total|tot|totaux)\b")
_RESULT = re.compile(r"([ivx\d]+ )*(resultats?|res|marges?(?! arrieres?)|benefices?|excedent|ebe|ebitda|valeur ajoutee)\b")

_PURCHASE = re.compile(r"\bachats?\b")
_GOODS = re.compile(r"\b(marchandises?|march|matieres?|approvisionnements?|appro)\b")
_SERVICES = re.compile(r"\b(fournitures?|sous traitance|etudes?|prestations?|services?|transports?|materiels?|outillages?|equipements?"
                       r"|travaux|energie|electricite|eau|gaz|carburants?|escomptes?)\b")     # other purchases of the charts of accounts
_NOT_BOUGHT = re.compile(
    r"\b(aut|autres?) achats?\b|\bnon stockes?\b|\bext(ernes?)?\b|^(?!.*\bstocks?\b).*\b(variations?|evolution)\b"
    r"|\b(dettes?|fournisseurs?|tva|ttc|immobilisations?|payer|prix|nombre|budget|marges?|ca|poids|part|ratio|taux|delais?|jours?"
    r"|mois|mensuels?|moyens?)\b")      # a debt, a ratio, an average...

_STOCK = re.compile(r"\b(stocks?|stc?ks?|destockage|inventaires?)\b")
_OTHER_STOCK = re.compile(r"\b(produits? (finis?|intermediaires?|semi)|production|ventes?)\b"
                          r"|\b(depreciations?|provisions?|reprises?)\b.*\bstocks?\b")
_CHANGE = re.compile(r"\b(variat\w*|var|vrt|mouv\w*|mvts?|augmentations?|diminutions?|hausses?|baisses?|evolution|differences?|ecarts?"
                     r"|ajustements?|regularisations?|changements?|effet|incidence|entrees?|sorties?|prelevements?|solde|delta|destockage)\b"
                     r"|\binitial\b.*\bfinal\b|\bfinal\b.*\binitial\b")
_MORE_OR_LESS = re.compile(r"^\s*(\+\s*/\s*[-−–]|[-−–]\s*/\s*\+|±)")
# The purchases once the variation of stock is counted. « Coût d'achat des marchandises » may be the amount before it
_CONSUMED = re.compile(r"\bcouts?\b.*\b(vendue?s?|ventes)\b|\bconso(mm(ee?s?|ations?))?\b")

_WAGES = re.compile(r"\b(salaires?|sal|remunerations?|appointements?)\b")
_SOCIAL = re.compile(r"\b(charges?|ch|cotisations?|cot)\b.*\b(sociales?|soc|patronales?|retraites?|mutuelles?|prevoyance)\b|\burssaf\b")
_NOT_STAFF_COSTS = re.compile(
    r"\b(taxes?|impots?|dettes?|payer|dues?|organismes?|provisions?|intermediaires?|honoraires?|transferts?|remboursements?"
    r"|nombre|budget|ca|poids|part|ratio|taux|mois|mensuel(le)?s?|moyen(ne)?s?)\b")


def _words(label: str) -> str:
    """« Var. de stocks (matières) » -> « var de stocks matieres »."""
    letters = unicodedata.normalize("NFD", label[:MAX_LABEL_READ].lower())
    plain = "".join(char for char in letters if not unicodedata.combining(char))
    return " ".join(re.findall(r"[a-z0-9]+", plain))


def kind_of(path: str, label: str) -> str | None:
    """What the line called ``label`` is a part of, None when it is something else."""
    account, words = _ACCOUNT.match(label), _words(label)
    if account:
        return _ACCOUNTS[path].get(account[1])
    if _DETAIL.match(words):
        return None
    if path == STAFF_COSTS:
        if _NOT_STAFF_COSTS.search(words):
            return None
        return WAGES if _WAGES.search(words) else SOCIAL if _SOCIAL.search(words) else None
    if _PURCHASE.search(words):
        services = _SERVICES.search(words) and not _GOODS.search(words)
        return None if services or _NOT_BOUGHT.search(words) else BOUGHT
    if _OTHER_STOCK.search(words):
        return None
    if (_STOCK.search(words) or _GOODS.search(words)) and (_CHANGE.search(words) or _MORE_OR_LESS.match(label)):
        return CHANGE
    return STOCK if _STOCK.search(words) else None


def _says_consumed(label: str) -> bool:
    return bool(_CONSUMED.search(_words(label)))


# --- the lines of the document -------------------------------------------------------------------------------


@dataclass(frozen=True)
class Part:
    """A line that prints an amount. ``row`` is None when this amount is not in a form that can be read."""

    label: str
    row: TableRow | None
    kind: str | None = None

    def amount(self, period: str) -> int | float | None:
        value = self.row.slots.get(period) if self.row else None
        return value if is_number(value) else None

    @property
    def readable(self) -> bool:
        return self.row is not None and not self.row.problem


def _lines(layout: Layout) -> Iterator[Part]:
    """The lines that print an amount for N or N-1, with their whole label.

    A line without any amount is left out: accounting software prints every line of the chart of accounts, used or not. But it
    can be the beginning of the next label (« Variation de stock (matières premières et » above « approvisionnements) »), or
    the label of amounts printed just below it, between the two lines of this label."""
    in_small_letters = sum(row.label[:1].islower() for row in layout.rows.values()) * 2 > len(layout.rows)
    above = ""      # the text just above, when it prints no amount
    for line_id in layout.order:
        row = layout.rows.get(line_id)
        if row:
            label, cells = row.label, []
            printed = bool(row.problem) or any(is_number(row.slots[period]) for period in PERIODS)
        else:
            label, *cells = [cell.text for cell in split_cells(layout.texts[line_id].text)] or [""]
            printed = any(re.search(r"\d", cell) and not is_percentage(cell) for cell in cells)
            if is_number(parse_amount(label)):
                label, printed = above, True
        goes_on = (label[:1].islower() and not in_small_letters) or label[:1] == "(" or label.count(")") > label.count("(")
        if above and goes_on and not _DETAIL.match(_words(label)):
            label = f"{above} {label}"
        above = "" if row or cells else label
        if printed:
            yield Part(label, row)


# --- the places that print the amount on several lines --------------------------------------------------------


@dataclass(frozen=True)
class Place:
    """Several lines of one amount: ``main`` (purchases, or wages and social charges) and ``stock``."""

    main: list[Part]
    stock: list[Part]

    def sums(self, period: str) -> tuple[int | float, int | float]:
        """What the lines add up to, with either sign for the variation of stock. A blank counts for nothing: if an amount
        were missing there, no line would print the same sum."""
        bought = sum(part.amount(period) or 0 for part in self.main)
        stock = [part.amount(period) or 0 for part in self.stock]
        levels = len(stock) > 1 and self.stock[0].kind == STOCK
        change = abs(stock[0]) - abs(stock[-1]) if levels else sum(stock)
        return bought + change, bought - change


def _place(parts: list[Part]) -> Place | None:
    """None when ``parts`` do not print the amount on several lines."""
    place = _gather(_without_what_was_consumed(parts))
    if len(place.main) + len(place.stock) < 2 or not any(part.kind in (BOUGHT, WAGES) for part in place.main):
        return None
    return place if any(part.readable for part in parts) else None      # else a table of contents


def _gather(parts: list[Part]) -> Place:
    """Each amount once. A stock at a date counts with another one, or when it is negative: « Stocks : - 40 000 »."""
    levels = [part for part in parts if part.kind == STOCK]
    if len(levels) == 1 and all((levels[0].amount(period) or 0) >= 0 for period in PERIODS):
        levels = []
    stock = [part for part in parts if part.kind == CHANGE] or levels
    return Place(_once([part for part in parts if part.kind not in (CHANGE, STOCK)]), _once(stock))


def _without_what_was_consumed(parts: list[Part]) -> list[Part]:
    """Without the lines that print the purchases and their variation of stock together: with all the other lines, with the
    ones just above, or with the ones just below. « Achats consommés de matières » beside goods is one more part."""
    consumed = [index for index, part in enumerate(parts) if part.kind == BOUGHT and _says_consumed(part.label)][:MAX_CONSUMED]
    every = _gather([part for index, part in enumerate(parts) if index not in consumed])
    sums = set()
    for before, index, after in zip([-1, *consumed], consumed, [*consumed[1:], len(parts)], strict=False):
        places = [place for place in (every, _gather(parts[before + 1:index]), _gather(parts[index + 1:after])) if place.stock]
        if any(parts[index].amount(period) and _is_the_whole(parts[index], place, period) for place in places for period in PERIODS):
            sums.add(index)
    return [part for index, part in enumerate(parts) if index not in sums]


def _once(parts: list[Part]) -> list[Part]:
    """Without the lines that print again the amounts of their neighbours: a heading above its accounts, a total below."""
    kept: list[Part] = []
    for index, part in enumerate(parts):
        if not _adds_up(part, parts[index + 1:]) and not _adds_up(part, kept[::-1]):
            kept.append(part)
    return kept


def _adds_up(part: Part, others: list[Part]) -> bool:
    """Is ``part`` the sum of the first ones of ``others``, both years and to the cent? Or the same line as the first one?"""
    left = [part.amount(period) for period in PERIODS]
    if others and _same_line(part.label, others[0].label) and left == [others[0].amount(period) for period in PERIODS]:
        return True
    if None in left:
        return False
    for count, other in enumerate(others[:MAX_ACCOUNTS], start=1):
        left = [amount - (other.amount(period) or 0) for amount, period in zip(left, PERIODS, strict=True)]
        if count > 1 and all(abs(amount) < 0.01 for amount in left):
            return True
    return False


def _same_line(one: str, other: str) -> bool:
    """Two labels of one amount, not two purchases of the same amount: a heading and its account, a line and its total."""
    one_account, other_account = (bool(_ACCOUNT.match(label)) for label in (one, other))
    one_total, other_total = (bool(_TOTAL.search(_words(label))) for label in (one, other))
    return one_account != other_account or one_total != other_total or _words(one) == _words(other)


def _places(lines: list[Part], path: str, chosen: TableRow | None = None) -> list[Place]:
    """``chosen``: a row to take for the purchases or the wages, whatever its label.

    A result (« Marge », « Résultat ») separates two places: a cash flow table, after the net income, has a « Variation des
    stocks » of its own. Not when the two lines are close to each other."""
    groups: list[list[Part]] = [[]]
    last, result_since = 0, False
    for position, line in enumerate(lines):
        kind = kind_of(path, line.label)
        if kind is None and chosen is not None and line.row is chosen:
            kind = BOUGHT if path == PURCHASES else WAGES
        if kind:
            if result_since and position - last > MAX_LINES_APART:
                groups.append([])
            groups[-1].append(Part(line.label, line.row, kind))
            last, result_since = position, False
        elif line.row and _RESULT.match(_words(line.label)):
            result_since = True
    return [place for place in map(_place, groups) if place]


# --- the answer of the model ---------------------------------------------------------------------------------


def _is_the_whole(line: Part, place: Place, period: str) -> bool:
    """Does ``line`` print the sum of the lines of ``place``? One of these lines: only if the others print zero."""
    value = line.amount(period)
    if value is None or not all(part.readable for part in place.main + place.stock):
        return False
    if any(part.amount(period) != 0 for part in place.stock) and (
            not _says_consumed(line.label) or any(_says_consumed(part.label) for part in place.main)):
        return False
    others = [part for part in place.main if part.row is not line.row]
    if len(others) < len(place.main) and any(part.amount(period) != 0 for part in others):
        return False
    tolerance = HALF_UNIT * (len(place.main) + len(place.stock) + 1)
    return any(abs(value - total) <= tolerance for total in place.sums(period))


def _refusal(place: Place, period: str) -> dict[str, Any]:
    parts = place.main + place.stock
    names = [f"« {part.label if len(part.label) <= MAX_LABEL_CHARS else part.label[:MAX_LABEL_CHARS] + '…'} »" for part in parts]
    more = len(names) - MAX_LABELS
    shown = ", ".join(names[:MAX_LABELS]) + (f" et {more} autre{'s' if more > 1 else ''}" if more > 0 else "")
    reason = f"Montant imprimé sur plusieurs lignes, que l'application n'additionne pas : {shown}."
    candidates = [candidate(part.amount(period), part.row.page, part.row.label)
                  for part in parts if part.amount(period) is not None]
    return ambiguous(reason, candidates) if len(candidates) >= 2 else missing(reason)


def without_a_part(layout: Layout, path: str, chosen: list[str], item: dict[str, dict]) -> dict[str, dict]:
    """``item`` (value for N and N-1, read in the lines ``chosen`` by the model) unless it is only a part of the amount."""
    lines = list(_lines(layout))
    row = layout.rows[chosen[0]] if len(chosen) == 1 else None
    line = next((line for line in lines if row and line.row is row), None)
    # A line with another name (« Marchandises ») beside a « Variation de stock »: the model says that it is the purchases
    places = _places(lines, path) or (_places(lines, path, row) if row else [])
    if not places and line and kind_of(path, line.label) in (CHANGE, STOCK):
        return {period: missing(f"« {line.label[:MAX_LABEL_CHARS]} » n'est qu'une partie de ce montant.") for period in PERIODS}
    if not places:
        return item
    places = [place for place in places if place.stock] or places       # a detail by country does not say what was consumed
    return {period: item[period] if line and all(_is_the_whole(line, place, period) for place in places)
            else _refusal(places[0], period) for period in PERIODS}
