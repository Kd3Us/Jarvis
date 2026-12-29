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
from dataclasses import dataclass, replace
from typing import Any

from .amounts import DASH, is_number, is_percentage, parse_amount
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

BOUGHT, OTHER, CHANGE, STOCK = "purchases", "purchases of services", "variation of stock", "stock at a date"
WAGES, SOCIAL = "wages", "social charges"

# The number of an account says what it is, whatever its label
_ACCOUNT = re.compile(r"([67]\d\d)\d*\b")
_ACCOUNTS = {
    PURCHASES: {"601": BOUGHT, "602": BOUGHT, "603": CHANGE, "607": BOUGHT, "608": BOUGHT, "609": BOUGHT},
    STAFF_COSTS: {"641": WAGES, "644": WAGES, "645": SOCIAL, "646": SOCIAL, "647": SOCIAL, "648": SOCIAL},
}

# Else its words, in small letters and without accents
_PURCHASE = re.compile(r"\bachats?\b")
_STOCK = re.compile(r"\b(stocks?|stc?ks?|destockage|inventaires?)\b")
_GOODS = re.compile(r"\b(marchandises?|march|matieres?|approvisionnements?|appro)\b")
_WAGES = re.compile(r"\b(salaires?|sal|remunerations?|appointements?)\b")
_SOCIAL = re.compile(r"\b(charges?|charg|chges?|ch|cotisations?|cotis|cot)\b.*"
                     r"\b(sociales?|sociaux|soc|patronales?|salariales?|retraites?|mutuelles?|prevoyance)\b|\burssaf\b|\bsecurite sociale\b")
_ALL_STAFF_COSTS = re.compile(r"\b(charges?|frais|couts?|depenses?) (de |du )?personnel\b")

# Never a part of these amounts: a detail of the line above, a result, a ratio, a debt
_DETAIL = re.compile(r"(dont|y compris)\b")
_RESULT = re.compile(r"([ivx\d]+ )*(resultats?|res|marges?(?! arriere)|benefices?|excedent|ebe|ebitda|valeur ajoutee)\b")
_RATIO_OR_DEBT = re.compile(r"\b(ca|budget|jours?|par mois|mensuel(le)?s?|moyen(ne)?s?|payer|dues?|ttc|intermediaires?|comptes? courants?)\b")
# The same when these words stand before: « Dettes sur achats », « Part des salaires », but not « Achats fournisseurs »
_ABOUT = re.compile(
    r"\b(dettes?|creances?|avances?|acomptes?|fournisseurs?|tva|taxes?|impots?|provisions?|depreciations?|reprises?|transferts?|remboursements?|organismes?"
    r"|honoraires?|centrale|groupement|transports?|escomptes?|ventes?|prix|nombre|poids|part (des?|du)|ratio|taux|delais?|rotation)\b")

_EVOLUTION = re.compile(r"\b(variations?|evolution)\b")       # of the purchases: a comparison with the year before
_NOT_BOUGHT = re.compile(r"\b(aut|autres?) achats?\b|\bnon stockes?\b|\bext(ernes?)?\b"
                         r"|\b(immobilisations?|actions?|titres?|valeurs? mobilieres?|placements?)\b")
_SERVICES = re.compile(r"\b(fournitures?|sous traitance|etudes?|prestations?|services?|transports?|materiels?|outillages?|equipements?"
                       r"|travaux|energie|electricite|eau|gaz|carburants?|logiciels?|licences?|publicite|publicitaires?)\b")
_OTHER_STOCK = re.compile(r"\bprod(uits?)? (finis?|semi)\b|\b(pf|production|travaux)\b|(?<!stock et )(?<!stocks et )\b(en cours|encours)\b")
_CHANGE = re.compile(r"\b(variat\w*|var|vrt|mouv\w*|mvts?|augmentations?|diminutions?|hausses?|baisses?|evolution|differences?|ecarts?"
                     r"|ajustements?|regularisations?|changements?|effet|incidence|entrees?|sorties?|prelevements?|solde|delta|destockage)\b"
                     r"|\binitial\b.*\bfinal\b|\bfinal\b.*\binitial\b")
_MORE_OR_LESS = re.compile(r"\s*(\+\s*/\s*[-−–]|[-−–]\s*/\s*\+|±)")

# The purchases once the variation of stock is counted. « Coût d'achat des marchandises » may be the amount before it
_CONSUMED = re.compile(r"\bcouts?\b.*\b((re)?vendue?s?|ventes)\b|\bcouts? matieres?\b|\bconso(mm(ee?s?|ations?))?\b")
_WITH_CHANGE = re.compile(r"\bachats?\b.*\bvariations?\b")
_WITHOUT_CHANGE = re.compile(r"\b(avant|hors|sans|bruts?)\b")

_TOTAL = re.compile(r"\b(total|tot|totaux)\b")
_HEADING = re.compile(r"([ivx\d]+ )*(achats?|variations? (des? |du )?stocks?)( \w+){0,4}")      # not a sentence that speaks of them
_TURNOVER = re.compile(r"(montant net du )?(chiffres? d affaires?|ca|ventes?|production vendue|recettes?)\b")


def _words(label: str) -> str:
    """« Var. de stocks (matières) » -> « var de stocks matieres ». Soft hyphens and other signs without a width are left out."""
    letters = unicodedata.normalize("NFD", label[:MAX_LABEL_READ].lower())
    plain = "".join(char for char in letters if unicodedata.category(char) not in ("Mn", "Cf"))
    return " ".join(re.findall(r"[a-z0-9]+", plain))


def kind_of(path: str, label: str) -> str | None:
    """What the line called ``label`` is a part of, None when it is something else."""
    account, words = _ACCOUNT.match(label), _words(label)
    if account:
        return _ACCOUNTS[path].get(account[1])
    if _DETAIL.match(words) or _RESULT.match(words) or _RATIO_OR_DEBT.search(words):
        return None
    keys = (_WAGES, _SOCIAL) if path == STAFF_COSTS else (_PURCHASE, _STOCK, _GOODS)
    found = sorted((match for match in (key.search(words) for key in keys) if match), key=lambda match: match.start())
    if not found or _ABOUT.search(words[:found[0].start()]):
        return None
    first = found[0].re
    if path == STAFF_COSTS:
        return WAGES if first is _WAGES else SOCIAL
    bought = _PURCHASE.search(words)
    if bought and first is not _STOCK:
        if _NOT_BOUGHT.search(words) or _EVOLUTION.search(words[:bought.start()]) or _ABOUT.search(words[:bought.start()]):
            return None
        return OTHER if _SERVICES.search(words) and not _GOODS.search(words) else BOUGHT
    if _OTHER_STOCK.search(words) and not _GOODS.search(words):
        return None
    consumed, change = _CONSUMED.search(words), _CHANGE.search(words)
    if consumed and _GOODS.search(words) and not (change and change.start() < consumed.start()):
        return BOUGHT
    if change or _MORE_OR_LESS.match(label):
        return CHANGE
    return STOCK if _STOCK.search(words) else None


def _says_consumed(label: str) -> bool:
    words = _words(label)
    return bool(_CONSUMED.search(words) or (_WITH_CHANGE.search(words) and not _WITHOUT_CHANGE.search(words)))


# --- the lines of the document -------------------------------------------------------------------------------


@dataclass(frozen=True)
class Part:
    """A line that prints an amount. ``row`` is None when this amount is not in a form that can be read. ``heading``: the last
    line without any amount above it (« Achats », above « Marchandises »)."""

    label: str
    row: TableRow | None
    heading: str = ""
    kind: str | None = None

    def amount(self, period: str) -> int | float | None:
        value = self.row.slots.get(period) if self.row else None
        return value if is_number(value) else None

    @property
    def readable(self) -> bool:
        return self.row is not None and not self.row.problem


_WORD = re.compile(r"(?i)\b(?!eur)[^\W\d_]{3,}")       # of a label: « k€ » or « EUR » may follow an amount


def _cells(text: str) -> tuple[str, list[str]]:
    """The label of a line that the tables could not read, and its amounts. A label may be cut in two: « +/- », « Variation de
    stock »; or « 6037 », « Variation de stock »."""
    cells = [cell.text for cell in split_cells(text)]
    end = next((place for place, cell in enumerate(cells) if place and not _WORD.search(cell)
                and (re.search(r"\d", cell) or parse_amount(cell) is DASH)), len(cells))
    return " ".join(cells[:end]), cells[end:]


def _lines(layout: Layout) -> Iterator[Part]:
    """The lines that print an amount for N or N-1, with their whole label.

    A line without any amount is left out: accounting software prints every line of the chart of accounts, used or not. But it
    can be the beginning of the next label (« Variation de stock (matières premières et » above « approvisionnements) »), or
    the label of amounts printed just below it, between the two lines of this label."""
    in_small_letters = sum(row.label[:1].islower() for row in layout.rows.values()) * 2 > len(layout.rows)
    above = heading = ""        # ``above``: the text just above, when it prints no amount
    for line_id in layout.order:
        row = layout.rows.get(line_id)
        if row:
            label, cells = row.label, []
            printed = bool(row.problem) or any(is_number(row.slots[period]) for period in PERIODS)
        else:
            label, cells = _cells(layout.texts[line_id].text)
            printed = any(re.search(r"\d", cell) and not is_percentage(cell) for cell in cells)
            if is_number(parse_amount(label)):
                label, printed = above, True
        goes_on = (label[:1].islower() and not in_small_letters) or label[:1] == "(" or label.count(")") > label.count("(")
        if above and goes_on and not _DETAIL.match(_words(label)):
            label = f"{above} {label}"
        above = "" if row or cells else label
        if printed:
            yield Part(label, row, heading)
        heading = above or heading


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
    ones just above, or with the ones just below. « Achats consommés de matières » beside goods is one more part. Without any
    variation, the line prints the same amounts as the others for both years."""
    consumed = [index for index, part in enumerate(parts) if part.kind == BOUGHT and _says_consumed(part.label)][:MAX_CONSUMED]
    every = _gather([part for index, part in enumerate(parts) if index not in consumed])
    sums = set()
    for before, index, after in zip([-1, *consumed], consumed, [*consumed[1:], len(parts)], strict=False):
        for place in (every, _gather(parts[before + 1:index]), _gather(parts[index + 1:after])):
            years = [_is_the_whole(parts[index], place, period) for period in PERIODS if parts[index].amount(period)]
            if any(years) and (place.stock or all(years)):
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
    """Is ``part`` the sum of the first ones of ``others``, both years? To the cent, unless its label says that it is a total.
    Or is it the same line as the first one?"""
    left = [part.amount(period) for period in PERIODS]
    if others and _same_line(part.label, others[0].label) and left == [others[0].amount(period) for period in PERIODS]:
        return True
    if None in left:
        return False
    a_total = bool(_TOTAL.search(_words(part.label)))
    for count, other in enumerate(others[:MAX_ACCOUNTS], start=1):
        left = [amount - (other.amount(period) or 0) for amount, period in zip(left, PERIODS, strict=True)]
        if count > 1 and all(abs(amount) <= (HALF_UNIT * (count + 1) if a_total else 0.001) for amount in left):
            return True
    return False


def _same_line(one: str, other: str) -> bool:
    """Two labels of one amount, not two purchases of the same amount: a heading and its account, a line and its total."""
    one_account, other_account = (bool(_ACCOUNT.match(label)) for label in (one, other))
    one_total, other_total = (bool(_TOTAL.search(_words(label))) for label in (one, other))
    return one_account != other_account or one_total != other_total or _words(one) == _words(other)


def _kinds(lines: list[Part], path: str, chosen: TableRow | None) -> list[str | None]:
    kinds = [kind_of(path, line.label) for line in lines]
    for index, line in enumerate(lines):
        if kinds[index] is None and _GOODS.match(_words(line.label)) and _HEADING.fullmatch(_words(line.heading)):
            kinds[index] = kind_of(path, line.heading)
        if kinds[index] is None and line.row and line.row is chosen:
            kinds[index] = BOUGHT if path == PURCHASES else WAGES
    # « Achats de fournitures » are the purchases of a company that prints no others
    return [(None if BOUGHT in kinds else BOUGHT) if kind == OTHER else kind for kind in kinds]


def _places(lines: list[Part], path: str, chosen: TableRow | None = None) -> list[Place]:
    """``chosen``: a row to take for the purchases or the wages, whatever its label.

    A result (« Marge », « Résultat ») separates two places: a cash flow table, after the net income, has a « Variation des
    stocks » of its own. Not when the two lines are close to each other. The stocks printed above the turnover are the ones of
    another table too: a balance sheet, a cash flow table."""
    groups: list[list[Part]] = [[]]
    last, result_since = 0, False
    for position, (line, kind) in enumerate(zip(lines, _kinds(lines, path, chosen), strict=True)):
        if kind:
            if result_since and position - last > MAX_LINES_APART:
                groups.append([])
            groups[-1].append(replace(line, kind=kind))
            last, result_since = position, False
        elif line.row and _RESULT.match(_words(line.label)):
            result_since = True
        elif _TURNOVER.match(_words(line.label)) and all(part.kind in (CHANGE, STOCK) for part in groups[-1]):
            groups[-1] = []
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
    if any(part.kind in (WAGES, SOCIAL) for part in place.main) and _ALL_STAFF_COSTS.search(_words(line.label)):
        return abs(value) >= abs(place.sums(period)[0]) - tolerance     # it may count other lines: a bonus, temporary workers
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
