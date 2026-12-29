"""DAT-03: an amount printed on several lines is never given by one of them, whatever the model answers.

With the booklet of an accountant, the real model pointed at « Achats de marchandises » and forgot « Variation de stock »
(4 times out of 4 on 2026-12-28): the gross margin was 19.44 % instead of 20 %. The code now looks for these lines itself.

1. The booklet: every possible answer for the purchases, and no margin.
2. The words that show such lines, and the ones that look like them.
3. The line that prints their sum is accepted, no other one.
4. What the document does not say clearly.
5. The staff costs, which are in the same total.
"""

from __future__ import annotations

import itertools
import random
import re

import extraction_matrix as matrix
import pytest
from extraction.builder import build_document, line_items
from extraction.llm_mapping import Mapping
from extraction.metadata import read_metadata
from extraction.pdf_lines import read_lines
from extraction.split_amounts import (
    BOUGHT,
    CHANGE,
    OTHER,
    SOCIAL,
    STOCK,
    WAGES,
    kind_of,
)
from extraction.tables import parse_layout
from extraction.validation import ERROR, validate
from indicators import compute_all
from indicators.balance_sheet import LINE_ITEMS
from layout_pdfs import COMPANY, Layout, Line, Table, draw

PURCHASES, STAFF = "income_statement.cost_of_goods_sold", "income_statement.personnel_costs"
MARGIN, STOCK_DAYS, SUPPLIER_DAYS = NEED_THE_PURCHASES = (
    "profitability.gross_margin_pct", "efficiency.inventory_days", "efficiency.payables_days")
PERIODS = ("n", "n_minus_1")
INTRO = (COMPANY, "Comptes annuels – exercices clos le 31/12/2025 et le 31/12/2024, en euros")
BOOKLET = matrix.DOCUMENTS["accountant_booklet"]


# --- 1. the booklet, every answer ------------------------------------------------------------------------


@pytest.fixture(scope="module")
def booklet():
    """Its lines, and the answer of a model that points at the right ones."""
    layout = parse_layout(read_lines(BOOKLET.path.read_bytes()))
    ids = {(row.page, row.label): row.id for row in layout.rows.values()}
    answer = {path: [ids[source] for source in sources] for path, sources in BOOKLET.sources.items()}
    return layout, answer


def indicators(layout, answer):
    sheet, _notes = build_document(layout, read_metadata(layout), Mapping(lines=answer), "booklet.pdf")
    return sheet, {name: found.value["number"] for name, found in compute_all(sheet).items() if found.value}


def every_answer(layout):
    ids = list(layout.rows)
    return [None, [], "", 5_800_000, "5 800 000", "L999", "T1", ["L5", "L999"], *ids,
            *([one, other] for one, other in itertools.combinations(ids, 2))]


@pytest.mark.integration
def test_no_answer_of_the_model_gives_a_margin_when_the_purchases_are_on_two_lines(booklet):
    layout, answer = booklet
    answers = every_answer(layout)
    assert len(layout.rows) == 42 and len(answers) == 8 + 42 + 861
    for given in answers:
        items, _notes = line_items(layout, Mapping(lines={**answer, PURCHASES: given}))
        assert [items[PURCHASES][period]["status"] for period in PERIODS] == ["ambiguous", "ambiguous"], given
    for given in answers[:50]:      # all of them but the pairs, up to the indicators
        _sheet, computed = indicators(layout, {**answer, PURCHASES: given})
        assert computed and not set(NEED_THE_PURCHASES) & set(computed), given


@pytest.mark.integration
@pytest.mark.parametrize("seed", range(60))
def test_neither_does_an_answer_that_is_wrong_everywhere(booklet, seed):
    layout, _answer = booklet
    pick = random.Random(seed)
    ids = list(layout.rows)
    answer = {path: pick.choice([None, pick.choice(ids), pick.choice(ids), pick.sample(ids, 2), "L999"]) for path in LINE_ITEMS}
    sheet, computed = indicators(layout, answer)
    assert [value_of(sheet, PURCHASES, period)["status"] for period in PERIODS] == ["ambiguous", "ambiguous"]
    assert not set(NEED_THE_PURCHASES) & set(computed)


@pytest.mark.integration
def test_the_answer_of_the_real_model_gives_no_margin_and_says_why(booklet):
    """One line for the purchases, both for the staff costs: the total of the charges could not be checked either."""
    layout, answer = booklet
    sheet, computed = indicators(layout, {**answer, PURCHASES: "L5"})
    assert layout.rows["L5"].label == "Achats de marchandises (y compris droits de douane)"
    assert MARGIN not in computed
    now = sheet["income_statement"]["cost_of_goods_sold"]["n"]
    assert now["reason"] == ("Montant imprimé sur plusieurs lignes, que l'application n'additionne pas : « Achats de marchandises "
                             "(y compris droits de douane) », « Variation de stock (marchandises) ».")
    assert [(found["value"], found["source"]["page"]) for found in now["candidates"]] == [(5_800_000, 1), (-40_000, 1)]


@pytest.mark.integration
def test_the_other_lines_of_the_booklet_are_read_as_before(booklet):
    layout, answer = booklet
    sheet, computed = indicators(layout, {**answer, PURCHASES: "L5"})
    assert len(computed) == 9
    read = {path for path in LINE_ITEMS if value_of(sheet, path)["status"] == "reported"}
    assert set(LINE_ITEMS) - read == {path for path, sources in BOOKLET.sources.items() if len(sources) == 2}


def value_of(sheet, path, period="n"):
    for key in path.split("."):
        sheet = sheet[key]
    return sheet[period]


@pytest.mark.integration
@pytest.mark.parametrize("path", ["balance_sheet.assets.tangible_assets_net", "balance_sheet.equity.reserves"])
def test_the_two_other_split_amounts_are_stopped_by_their_own_total(booklet, path):
    """Why they need no rule here: the total of the fixed assets, and the one of the equity, are read and do not match."""
    layout, answer = booklet
    for line in answer[path]:
        sheet, _computed = indicators(layout, {**answer, path: line})
        found = [anomaly["check"] for anomaly in validate(sheet) if anomaly["severity"] == ERROR and anomaly["period"] == "n"]
        assert found in (["total_fixed_assets"], ["total_equity"])


# --- 2. the words --------------------------------------------------------------------------------------


def item(lines, chosen, path=PURCHASES, pages=None):
    """The CTR-01 value of ``path`` when the model points at the lines called ``chosen``. ``lines``: (label, N, N-1)."""
    tables = [Table("", (("", "N", "N-1"),), (430, 540), tuple(Line(label, cells) for label, *cells in table))
              for table in pages or [lines]]
    layout = parse_layout(read_lines(draw(Layout("test", INTRO, tuple((table,) for table in tables), {}))))
    ids = {row.label: row.id for row in layout.rows.values()}
    refs = [ids[label] for label in ([chosen] if isinstance(chosen, str) else chosen)]
    answer = Mapping(lines={path: refs[0] if len(refs) == 1 else refs or None})
    sheet, _notes = build_document(layout, read_metadata(layout), answer, "test.pdf")
    return {period: value_of(sheet, path, period) for period in PERIODS}


def amounts(found):
    return tuple(found[period]["value"] for period in PERIODS)


WORDS = [
    (PURCHASES, BOUGHT, [
        "Achats", "Achat de marchandises", "ACHATS MARCH.", "Achats de matières et fournitures", "Achats appro. et transports",
        "Achats d'approvisionnements et petit matériel", "Achats (variation de stock comprise)", "Total des achats",
        "Achats fournisseurs France", "Achats marchandises TVA 20 %", "Achats de stocks", "Achats et variation", "Ach\u00adats",
        "Coût d'achat des marchandises vendues", "Coût des marchandises vendues", "Coûts des marchandises revendues", "Coûts matières",
        "Matières consommées", "Approvisionnements consommés", "Consommations de matières", "Conso. matières",
        "Marchandises consommées, variation de stock comprise", "601000 Matières premières", "602100 Emballages", "607 Marchandises",
        "608000 Frais accessoires", "609700 Rabais obtenus", "210 Achats de marchandises"]),
    (PURCHASES, OTHER, [
        "Achats de fournitures", "Achats de sous-traitance", "Achats d'études", "Achats de prestations", "Achats de services",
        "Achats de transports", "Achats de matériel", "Achats d'outillage", "Achats d'équipements", "Achats de travaux", "Achats d'énergie",
        "Achats d'électricité", "Achats d'eau", "Achats de gaz", "Achats de carburant", "Achats de logiciels", "Achats de licences",
        "Achats de publicité", "Achats d'espaces publicitaires"]),
    (PURCHASES, CHANGE, [
        "Variation de stock", "Variat. stocks", "Var. stk", "Vrt. stocks", "Solde des stocks",
        "Prélèvement sur stock", "Mouvement de stock", "Mvts de stocks", "Augmentation des stocks",
        "Diminution des stocks", "Hausse des stocks", "Baisse des stocks", "Évolution des stocks", "Différence de stock",
        "Écart d'inventaire", "Ajustement de stock", "Régularisation de stock", "Changement de stock", "Effet stock", "Delta stock",
        "Incidence des stocks", "Entrées en stock", "Sorties de stock", "Déstockage", "Stock initial - stock final",
        "Stock final - stock initial", "Variation des marchandises", "Var. march.", "+/- Stock", "+/− Stock", "+/– Stock", "-/+ marchandises",
        "−/+ Stock", "–/+ Stock", "± Stocks", "Variation de stock de produits alimentaires", "Variation des stocks et en-cours",
        "Variation des stocks et encours", "Variation de stock (marchandises, en-cours)", "Variation de stock, provisions comprises",
        "Variation de stock des points de vente", "Variation de stock d'achats", "Variation de stock de matières consommées",
        "603700 Marchandises", "220 Variation de stock"]),
    (PURCHASES, STOCK, ["Stocks", "Consommation de stock", "Stock initial", "Stck final", "Stk N-1", "Stock au 31/12/2025", "Inventaire au 30/06"]),
    (PURCHASES, None, [
        "Autres achats", "Aut. achats", "Autres achats et charges externes", "Achats et ch. ext.", "Achats externes", "Achats non stockés",
        "604000 Achats de prestations", "606100 Électricité", "713500 Variation des stocks", "dont achats importés", "y compris achats",
        "Variation des achats de marchandises", "Évolution des achats", "Achats d'immobilisations", "Achats d'actions propres",
        "Achats de titres de participation", "Achats de valeurs mobilières", "Achats de placements",
        # a debt, a tax, another charge
        "Dettes sur achats", "Créances sur achats", "Avances sur achats", "Acomptes sur achats", "Fournisseurs d'achats", "TVA sur achats",
        "Taxes sur achats", "Impôts sur achats", "Provisions pour stocks", "Dépréciation des stocks", "Variation des dépréciations de stocks",
        "Reprises sur stocks", "Transfert de stocks", "Remboursement d'achats", "Organisme d'achats", "Honoraires d'achat",
        "Cotisation centrale d'achats", "Groupement d'achats", "Transports sur achats", "Escomptes sur achats", "Achats à payer",
        "Achats TTC", "Évolution des ventes de marchandises",
        # a ratio, a result
        "Prix d'achat", "Marchandises, prix d'achat", "Nombre d'achats", "Budget d'achats", "Achats prévus au budget", "Achats / CA", "Poids des achats",
        "Part des achats", "Part du stock", "Ratio d'achats", "Taux d'achat", "Délai d'achat", "Rotation des stocks", "Stocks en jours d'achats",
        "Achats par jour", "Achats par mois", "Achats mensuels", "Consommation mensuelle de matières", "Achats moyens", "Quantité moyenne en stock",
        "Marge sur achats", "Marge brute après variation de stock", "Résultat avant variation de stock", "Rés. avant variation de stock",
        "Bénéfice avant variation de stock", "Excédent avant variation de stock", "EBE avant variation de stock",
        "EBITDA avant variation de stock", "Valeur ajoutée avant variation de stock", "II - Résultat avant variation de stock",
        # the stock of what a company makes
        "Variation de stock de produits finis", "Variation des stocks de produits intermédiaires", "Variation stock prod. finis",
        "Variation de semi-produits en stock (produits semi-finis)", "Variation des stocks PF", "Production stockée (variation de stock)",
        "Variation de stock, travaux", "Variation des stocks d'en-cours", "Variation des stocks d'encours",
        "Frais de stockage", "Marchandises", "Variation des créances"]),
    (STAFF, WAGES, ["Salaires et traitements", "Salaire du gérant", "Sal.", "Rémunération du personnel", "Appointements",
                    "Salaires et charges sociales", "641100 Personnel", "644000 Exploitant"]),
    (STAFF, SOCIAL, ["Charges sociales", "Ch. soc.", "Charg. sociales", "Chges sociales", "Cotisations sociales", "Cot. sociales",
                     "Cotis. sociales", "Cotisations aux organismes sociaux", "Charges patronales", "Charges salariales",
                     "Cotisations de retraite", "Cotisations aux mutuelles", "Cotisations de prévoyance", "URSSAF", "Sécurité sociale",
                     "Charges sociales part patronale", "Part patronale des charges sociales", "Charges sociales et taxes sur salaires",
                     "Charges sociales (y compris provisions congés payés)", "645000 Caisses", "646000 Exploitant",
                     "647500 Médecine du travail", "648000 Autres"]),
    (STAFF, None, ["Charges de personnel", "Taxe sur les salaires", "Impôts sur rémunérations", "Dettes sociales et salaires", "Salaires à payer",
                   "Charges sociales dues", "Organismes de charges sociales", "Provision pour charges sociales", "Charges externes",
                   "Rémunérations d'intermédiaires", "Honoraires et rémunérations", "Cap. soc.", "622600 Rémunérations", "dont salaires",
                   "Transfert de charges sociales", "Remboursement de charges sociales", "Nombre de salaires", "Budget salaires",
                   "Salaires / CA", "Poids des salaires", "Part des salaires", "Ratio salaires", "Taux de charges sociales",
                   "Salaires par mois", "Salaire mensuel", "Rémunération mensuelle", "Salaire moyen", "Rémunération moyenne",
                   "Rémunération des comptes courants"]),
]


@pytest.mark.unit
@pytest.mark.parametrize(("path", "kind", "labels"), WORDS)
def test_the_words_that_say_what_a_line_is(path, kind, labels):
    in_the_singular = [re.sub(r"\b(?!mois|sous|[Pp]oids|compris|cours|encours|[RC]\w+s\.)(\w+)s\b", r"\1", label) for label in labels]
    labels = [*labels, *in_the_singular]
    assert {label: kind_of(path, label) for label in labels} == dict.fromkeys(labels, kind)


BEFORE = ("Chiffre d'affaires net", "7 200 000", "6 000 000")
AFTER = ("Autres achats et charges externes", "400 000", "330 000")


@pytest.mark.integration
@pytest.mark.parametrize("change", [
    "Variation de stock", "Variation des stocks de marchandises", "VARIATION DE STOCKS", "Var. stock", "Var. de stocks (march.)",
    "6037 Variation des stocks", "+/- Variation de stock", "+/- Stock", "Mouvement de stock", "Variation du stock de matières",
    "Écart de stock", "Déstockage de marchandises", "Variation (stock initial - stock final)", "Stock initial - stock final",
    "Variat. stocks march.", "VAR.STOCK.MARCH", "Var. stk", "Mouv. stock", "Diminution (augmentation) des stocks", "Hausse des stocks",
    "Variation des marchandises", "Variation d'inventaire", "Variation de stock produits alimentaires", "Variation des stocks et en-cours",
    "Total variation de stock", "Variation de stock nette des dépréciations", "Régularisation de stock", "603700 Marchandises",
    "Changement de stock", "Effet stock", "Entrées et sorties de stock",
])
@pytest.mark.parametrize("bought", ["Achats de marchandises", "607 Achats marchandises", "ACHATS", "Achats consommés", "607000 Marchandises"])
def test_a_variation_of_stock_beside_the_purchases_is_a_part_of_them(bought, change):
    lines = [BEFORE, (bought, "5 800 000", "4 480 000"), (change, "-40 000", "20 000"), AFTER]
    for chosen in (bought, change, [bought, change], AFTER[0]):
        assert amounts(item(lines, chosen)) == (None, None), chosen
        assert amounts(item([lines[0], lines[2], lines[1], lines[3]], chosen)) == (None, None), chosen


@pytest.mark.integration
@pytest.mark.parametrize(("one", "other"), [
    ("Achats de marchandises", "Achats de matières premières et autres approvisionnements"),
    ("Achats France", "Achats Union européenne"),
    ("Achats de marchandises", "Rabais, remises et ristournes sur achats"),
    ("Achats consommés de marchandises", "Achats consommés de matières premières"),
    ("Achats de marchandises", "Achats de matières et fournitures"),
    ("Achats de marchandises (variation de stock comprise)", "Achats de matières (variation de stock comprise)"),
    ("Achats consommés", "Achats de marchandises importées"),
])
def test_two_lines_of_purchases_are_two_parts(one, other):
    lines = [BEFORE, (one, "3 000 000", "2 500 000"), (other, "2 760 000", "2 000 000"), AFTER]
    for chosen in (one, other, [one, other]):
        assert amounts(item(lines, chosen)) == (None, None), chosen


@pytest.mark.integration
@pytest.mark.parametrize(("bought", "beside"), [
    ("Achats consommés de marchandises", "Autres achats et charges externes"),
    ("Achats conso. march.", "Aut. achats et ch. ext."),
    ("Achats de marchandises", "Autres achats"),
    ("Achats de marchandises", "Achats et charges externes"),
    ("Achats de marchandises", "Achats non stockés de matières et fournitures"),
    ("Achats de marchandises", "Achats de sous-traitance"),
    ("Achats de marchandises", "Fournitures et petit matériel"),
    ("Achats de marchandises", "Transports sur achats"),
    ("Achats de marchandises", "Dettes sur achats de marchandises"),
    ("Achats de marchandises", "TVA sur achats"),
    ("Achats HT", "Achats TTC"),
    ("Achats de marchandises", "Variation des achats de marchandises"),
    ("Achats de marchandises", "Achats de marchandises par jour"),
    ("Achats consommés", "Marge brute (CA - achats consommés)"),
    ("Achats consommés", "Prix d'achat résiduel du matériel loué"),
    ("Achats de marchandises", "604000 Achats de prestations"),
    ("Achats consommés", "713500 Variation des stocks de produits"),
    ("Achats consommés", "Évolution des ventes de marchandises"),
    ("Achats consommés", "dont variation de stock"),
    ("Achats consommés", "Variation des stocks de produits finis et en-cours"),
    ("Achats consommés", "Production stockée (variation de stock)"),
    ("Achats consommés", "Variation des provisions pour dépréciation des stocks"),
    ("Achats consommés", "Stocks de marchandises"),
    ("Achats consommés", "Stock final"),
    ("Achats (variation de stock comprise)", "Frais de stockage"),
    ("Coût d'achat des marchandises vendues", "Marge commerciale"),
    ("Coût des marchandises vendues", "Autres achats et charges externes"),
])
def test_other_lines_beside_the_purchases_take_nothing_from_them(bought, beside):
    lines = [BEFORE, (bought, "5 760 000", "4 500 000"), (beside, "40 000", "30 000")]
    assert amounts(item(lines, bought)) == (5_760_000, 4_500_000)
    assert item(lines, bought)["n"]["source"] == {"page": 1, "label": bought}


@pytest.mark.integration
@pytest.mark.parametrize("bought", ["Marchandises", "Coût des marchandises", "Consommations"])
def test_purchases_under_another_name_beside_a_variation_of_stock(bought):
    lines = [BEFORE, (bought, "5 800 000", "4 480 000"), ("Variation de stock", "-40 000", "20 000"), AFTER]
    for chosen in (bought, "Variation de stock"):
        assert amounts(item(lines, chosen)) == (None, None), chosen


@pytest.mark.integration
@pytest.mark.parametrize("stock", ["Variation de stock", "Stock initial", "Stock final"])
def test_a_line_of_stock_is_never_the_purchases_even_alone(stock):
    lines = [BEFORE, (stock, "40 000", "20 000")]
    for given in (lines, [*lines, ("Variation de stock de matières", "5 000", "2 000")]):
        found = item(given, stock)
        assert amounts(found) == (None, None)
        assert found["n"]["reason"] == f"« {stock} » n'est qu'une partie de ce montant."


@pytest.mark.integration
def test_the_reason_of_another_answer_stays_the_one_of_this_answer():
    one_line = [BEFORE, ("Achats de marchandises", "5 760 000", "4 500 000"), AFTER]
    assert item(one_line, [])["n"]["reason"] == "Aucune ligne correspondante dans le document."
    lines = [("Variation de stock", "40 000", "20 000"), AFTER]
    found = item(lines, ["Variation de stock", AFTER[0]])["n"]
    assert (found["status"], found["reason"]) == ("ambiguous", "Plusieurs lignes du document peuvent correspondre à ce champ.")


# --- 3. the line that prints their sum --------------------------------------------------------------------


SPLIT = [BEFORE, ("Achats de marchandises", "5 800 000", "4 480 000"), ("Variation de stock", "-40 000", "20 000")]


@pytest.mark.integration
@pytest.mark.parametrize("consumed", [
    "Coût d'achat des marchandises vendues", "Coût des ventes", "Coût des biens vendus", "Achats consommés", "Marchandises consommées",
    "Consommation de marchandises", "Consommations", "Achats conso.",
])
def test_the_line_that_prints_the_sum_is_accepted(consumed):
    lines = [*SPLIT, (consumed, "5 760 000", "4 500 000"), AFTER]
    assert amounts(item(lines, consumed)) == (5_760_000, 4_500_000)
    for chosen in ("Achats de marchandises", "Variation de stock", AFTER[0], BEFORE[0]):
        assert amounts(item(lines, chosen)) == (None, None), chosen


@pytest.mark.integration
def test_a_total_printed_with_its_lines_is_not_one_more_line():
    lines = [("Achats France", "3 000 000", "2 500 000"), ("Achats Union européenne", "2 760 000", "2 000 000"),
             ("Total des achats", "5 760 000", "4 500 000"), AFTER]
    assert amounts(item(lines, "Total des achats")) == (5_760_000, 4_500_000)
    assert amounts(item(lines, "Achats France")) == (None, None)
    lines = [*lines[:3], ("Variation de stock", "-40 000", "20 000"), ("Achats consommés", "5 720 000", "4 520 000"), AFTER]
    assert amounts(item(lines, "Achats consommés")) == (5_720_000, 4_520_000)
    assert amounts(item(lines, "Total des achats")) == (None, None)
    lines[3] = ("Consommation de stock", "-40 000", "20 000")       # a variation, not one more line of what was consumed
    assert amounts(item(lines, "Achats consommés")) == (5_720_000, 4_520_000)


@pytest.mark.integration
@pytest.mark.parametrize("place", [0, 1, 3])
def test_a_line_called_purchases_that_prints_the_sum_is_accepted(place):
    """The usual table of a note: « Achats de marchandises », « Variation de stock », « Achats consommés »."""
    lines = [*SPLIT, AFTER]
    lines.insert(place, ("Achats consommés", "5 760 000", "4 500 000"))
    assert amounts(item(lines, "Achats consommés")) == (5_760_000, 4_500_000)
    for chosen in ("Achats de marchandises", "Variation de stock", ["Achats de marchandises", "Achats consommés"]):
        assert amounts(item(lines, chosen)) == (None, None), chosen


@pytest.mark.integration
@pytest.mark.parametrize(("bought", "net"), [
    ("Marchandises achetées", "Achats consommés"), ("Total des achats", "Achats consommés"), ("Achats nets", "Achats consommés"),
    ("Coût des ventes", "Achats consommés"), ("Marchandises achetées", "Achats"), ("Coût d'achat des marchandises", "Achats"),
    ("Consommables", "Achats"), ("Achats de marchandises destinées aux ventes", "Coût d'achat"),
])
@pytest.mark.parametrize("change", [("-40 000", "20 000"), ("40 000", "-20 000")])
def test_the_purchases_are_not_the_sum_of_what_was_consumed_and_the_variation(bought, net, change):
    """5 800 = 5 760 + 40 as well: the amounts alone do not tell which line is the sum."""
    lines = [BEFORE, (bought, "5 800 000", "4 480 000"), ("Variation de stock", *change), (net, "5 760 000", "4 500 000")]
    assert amounts(item(lines, bought)) == (None, None)
    assert amounts(item([lines[0], lines[3], lines[2], lines[1]], bought)) == (None, None)


@pytest.mark.integration
def test_three_purchases_are_not_a_sum_when_they_match_one_year_only():
    lines = [("Achats France", "12", "9"), ("Achats Europe", "7", "8"), ("Achats Asie", "5", "4")]      # thousands of euros
    assert amounts(item(lines, "Achats France")) == (None, None)
    assert amounts(item([("Achats France", "12", ""), *lines[1:]], "Achats France")) == (None, None)
    one_year = [(label, now, "") for label, now, _before in lines]
    assert amounts(item(one_year, "Achats France")) == (None, None)
    assert amounts(item([("Achats France", "12", "9"), ("Achats Europe", "12", "9")], "Achats France")) == (None, None)


@pytest.mark.integration
def test_a_sum_that_does_not_match_is_refused_year_by_year():
    lines = [*SPLIT, ("Coût des ventes", "5 760 000", "4 510 000")]
    assert amounts(item(lines, "Coût des ventes")) == (5_760_000, None)
    lines = [*SPLIT, ("Achats consommés", "5 750 000", "4 500 000")]
    assert amounts(item(lines, "Achats consommés")) == (None, 4_500_000)
    lines = [*SPLIT, ("Coût des ventes", "5 760 001,50", "4 500 001,60")]     # half a unit for each of the three amounts
    assert amounts(item(lines, "Coût des ventes")) == (5_760_001.5, None)


@pytest.mark.integration
def test_a_part_is_not_taken_for_the_sum_because_the_other_one_is_small():
    lines = [("Achats", "58", "45"), ("Var. stock", "-1", "0"), ("Coût des ventes", "57", "45")]     # thousands of euros
    assert amounts(item(lines, "Achats")) == (None, 45)
    assert amounts(item(lines, "Coût des ventes")) == (57, 45)
    lines = [("Achats", "80", "60"), ("Variation de stock", "40", "30")]
    assert amounts(item(lines, "Variation de stock")) == (None, None)
    lines = [("Achats bruts", "58", "45"), ("Rabais sur achats", "-1", "0"), ("Coût des ventes", "57", "45")]
    assert amounts(item(lines, "Achats bruts")) == (None, 45)


@pytest.mark.integration
def test_amounts_that_look_alike_in_thousands_of_euros():
    """12 is nearly 7 + 4, and goods and materials may both be 12."""
    lines = [("Achats France", "12", "9"), ("Achats Union européenne", "7", "5"), ("Achats Asie", "4", "3")]
    assert amounts(item(lines, "Achats France")) == (None, None)
    lines = [("Achats de marchandises", "12", "9"), ("Achats consommés de matières", "12", "5")]
    for chosen, _now, _before in lines:
        assert amounts(item(lines, chosen)) == (None, None), chosen


@pytest.mark.integration
def test_the_total_of_one_place_does_not_hide_what_another_place_adds():
    """« Total » of a detail by country, on another page: the income statement also prints a variation of stock."""
    countries = [("Achats France", "3 000 000", "2 480 000"), ("Achats Union européenne", "2 800 000", "2 000 000"),
                 ("Total par pays", "5 800 000", "4 480 000")]
    statement = [*SPLIT, *others(4), ("Résultat net", "31 500", "189 000")]
    assert amounts(item(None, "Total par pays", pages=[statement, countries])) == (None, None)
    assert amounts(item(None, "Total par pays", pages=[countries])) == (5_800_000, 4_480_000)


@pytest.mark.integration
def test_the_detail_of_the_purchases_does_not_hide_the_line_of_what_was_consumed():
    countries = [("Achats France", "3 000 000", "2 480 000"), ("Achats Union européenne", "2 800 000", "2 000 000")]
    statement = [*SPLIT, ("Coût des ventes", "5 760 000", "4 500 000"), *others(4), ("Résultat net", "31 500", "189 000")]
    assert amounts(item(None, "Coût des ventes", pages=[statement, countries])) == (5_760_000, 4_500_000)


@pytest.mark.integration
def test_the_goods_of_a_company_that_also_makes_products_are_not_all_its_purchases():
    """Its statement prints four lines; further, the goods alone have a cost of their own."""
    statement = [("Achats de marchandises", "620 000", "560 000"), ("Variation de stock (marchandises)", "-20 000", "-10 000"),
                 ("Achats de matières premières", "910 000", "830 000"), ("Variation de stock (matières premières)", "-10 000", "5 000"),
                 *others(4), ("Résultat net", "31 500", "189 000")]
    goods = [("Achats", "620 000", "560 000"), ("Variation de stock", "-20 000", "-10 000"),
             ("Coût d'achat des marchandises vendues", "600 000", "550 000"), ("Marge commerciale", "400 000", "350 000")]
    for pages in ([statement, goods], [goods, others(4), statement]):
        assert amounts(item(None, "Coût d'achat des marchandises vendues", pages=pages)) == (None, None)


@pytest.mark.integration
def test_what_was_consumed_is_one_more_part_when_it_is_not_the_sum_of_the_others():
    """Goods on two lines, materials on one: « Achats consommés de matières » is not the total of the goods."""
    goods = [("Achats de marchandises", "650 000", "530 000"), ("Variation de stock", "-50 000", "20 000")]
    materials = ("Achats consommés de matières", "900 000", "800 000")
    cost = ("Coût d'achat des marchandises vendues", "600 000", "550 000")
    nothing_before = [(label, now, "0") for label, now, _before in (*goods, materials, cost)]
    lines = [BEFORE, *nothing_before[:3], *others(4), ("Résultat net", "31 500", "189 000"), nothing_before[3]]
    assert amounts(item(lines, cost[0])) == (None, 0)
    margins = [("Ventes de marchandises", "1 000 000", "900 000"), cost, ("Marge commerciale", "400 000", "350 000")]
    for pages in ([[*goods, materials], margins], [[materials, *goods], margins], [[*goods, cost, materials]], [[materials, cost, *goods]]):
        assert amounts(item(None, cost[0], pages=pages)) == amounts(item(None, materials[0], pages=pages)) == (None, None)
    materials = [("Achats de matières", "880 000", "810 000"), ("Variation de stock de matières", "20 000", "-10 000"), materials]
    for lines in ([*goods, cost, *materials], [cost, *goods, materials[2], *materials[:2]]):
        for chosen in (cost, materials[2]):
            assert amounts(item(lines, chosen[0])) == (None, None)
        whole = [*lines, ("Total des achats consommés", "1 500 000", "1 350 000")]
        assert amounts(item(whole, "Total des achats consommés")) == (1_500_000, 1_350_000)
        assert amounts(item(whole, cost[0])) == (None, None)


@pytest.mark.integration
@pytest.mark.parametrize(("shops", "accepted"), [(40, True), (41, False)])
def test_a_document_made_to_be_slow_is_refused(shops, accepted):
    """Each line of what was consumed is compared with all the others, so their number is limited."""
    page = [(f"Achats, magasin {shop}", str(100 + shop), str(200 + shop)) for shop in range(shops)]
    stock = [(f"Variation de stock, magasin {shop}", "-1", "2") for shop in range(shops)]
    consumed = [(f"Achats consommés, magasin {shop}", str(99 + shop), str(202 + shop)) for shop in range(shops)]
    lines = [line for shop in zip(page, stock, consumed, strict=True) for line in shop]
    now, before = sum(99 + shop for shop in range(shops)), sum(202 + shop for shop in range(shops))
    pages = [*(lines[start:start + 30] for start in range(0, len(lines), 30)), [("Coût des ventes", f"{now:,}".replace(",", " "), f"{before:,}".replace(",", " "))]]
    assert amounts(item(None, "Coût des ventes", pages=pages)) == ((now, before) if accepted else (None, None))


@pytest.mark.integration
@pytest.mark.parametrize("cells", [("-40 000", "20 000"), ("40 000", "-20 000"), ("-40 000", "-20 000"), ("-40 000", "")])
def test_a_negative_stock_is_a_variation(cells):
    """No stock is below zero. With two positive amounts, « Stocks » may be the one of the balance sheet."""
    lines = [("Achats", "5 800 000", "4 480 000"), ("Stocks", *cells), ("Coût des ventes", "5 760 000", "4 500 000")]
    assert amounts(item(lines, "Achats")) == (None, None)
    assert amounts(item(lines, "Coût des ventes"))[0] == 5_760_000
    lines = [("Achats consommés", "5 760 000", "4 500 000"), ("Stocks", "300 000", "260 000")]
    assert amounts(item(lines, "Achats consommés")) == (5_760_000, 4_500_000)


@pytest.mark.integration
def test_the_sign_of_a_variation_has_no_convention():
    lines = [("Achats de marchandises", "5 800 000", "4 480 000"), ("Variation de stock", "40 000", "-20 000"),
             ("Coût des ventes", "5 760 000", "4 500 000")]
    assert amounts(item(lines, "Coût des ventes")) == (5_760_000, 4_500_000)
    assert amounts(item(lines, "Achats de marchandises")) == (None, None)


@pytest.mark.integration
@pytest.mark.parametrize("closing", ["300 000", "-300 000", "(300 000)"])
@pytest.mark.parametrize(("first", "last"), [
    ("Stock initial", "Stock final"), ("Stock au 01/01", "Stock au 31/12"), ("Stocks de début d'exercice", "Stocks de fin d'exercice"),
    ("Stock d'ouverture", "Stock de clôture"), ("Stock au 31/12/2024", "Stock au 31/12/2025"), ("Stock N-1", "Stock N"),
])
def test_the_opening_and_closing_stocks_are_parts_too(first, last, closing):
    lines = [BEFORE, (first, "260 000", "280 000"), ("Achats", "5 800 000", "4 480 000"),
             (last, closing, closing.replace("30", "26")), ("Coût des ventes", "5 760 000", "4 500 000")]
    assert amounts(item(lines, "Coût des ventes")) == (5_760_000, 4_500_000)
    for chosen in ("Achats", first, last):
        assert amounts(item(lines, chosen)) == (None, None), chosen
    lines.insert(4, ("Variation de stock", "-40 000", "20 000"))      # the two stocks, then what they change
    assert amounts(item(lines, "Coût des ventes")) == (5_760_000, 4_500_000)


@pytest.mark.integration
def test_the_same_split_printed_twice_is_one_split_and_the_total_may_be_elsewhere():
    detail = [("607 Achats de marchandises", "5 500 000", "4 200 000"), ("6071 Achats intracommunautaires", "300 000", "280 000"),
              ("6037 Variation des stocks", "-40 000", "20 000")]
    margin = [("Ventes de marchandises", "7 200 000", "6 000 000"),
              ("Coût d'achat des marchandises vendues", "5 760 000", "4 500 000"), ("Marge commerciale", "1 440 000", "1 500 000")]
    pages = [[*SPLIT, AFTER], margin, detail]
    assert amounts(item(None, "Coût d'achat des marchandises vendues", pages=pages)) == (5_760_000, 4_500_000)
    for chosen in ("Achats de marchandises", "607 Achats de marchandises", "Marge commerciale"):
        assert amounts(item(None, chosen, pages=pages)) == (None, None), chosen


@pytest.mark.integration
@pytest.mark.parametrize("cell", ["", "-"])
def test_a_sum_shows_that_a_blank_adds_nothing(cell):
    lines = [BEFORE, ("Achats de marchandises", "5 800 000", "4 500 000"), ("Variation de stock", "-40 000", cell),
             ("Coût des ventes", "5 760 000", "4 500 000")]
    assert amounts(item(lines, "Coût des ventes")) == (5_760_000, 4_500_000)
    assert amounts(item([*lines[:3], ("Coût des ventes", "5 760 000", "4 520 000")], "Coût des ventes")) == (5_760_000, None)


@pytest.mark.integration
def test_a_variation_of_zero_leaves_the_purchases_whole():
    lines = [BEFORE, ("Achats de marchandises", "5 800 000", "4 480 000"), ("Variation de stock", "0", "20 000"), AFTER]
    assert amounts(item(lines, "Achats de marchandises")) == (5_800_000, None)
    assert amounts(item(lines, "Variation de stock")) == (None, None)


# --- 4. what the document does not say clearly ----------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.parametrize("cell", ["", "-"])
def test_a_blank_beside_the_purchases_of_one_year_gives_nothing_for_that_year(cell):
    lines = [BEFORE, ("Achats de marchandises", "5 800 000", "4 480 000"), ("Variation de stock", "-40 000", cell), AFTER]
    found = item(lines, "Achats de marchandises")
    assert amounts(found) == (None, None)
    assert (found["n"]["status"], found["n_minus_1"]["status"]) == ("ambiguous", "missing")
    assert "« Variation de stock »" in found["n_minus_1"]["reason"]


@pytest.mark.integration
@pytest.mark.parametrize("cells", [("", ""), ("-", "-")])
def test_a_line_printed_without_any_amount_is_not_a_part(cells):
    """Accounting software prints every line of the chart of accounts, used or not."""
    lines = [BEFORE, ("Achats de marchandises", "5 800 000", "4 480 000"), ("Variation de stock", *cells),
             ("Achats de matières premières", *cells), AFTER]
    assert amounts(item(lines, "Achats de marchandises")) == (5_800_000, 4_480_000)


@pytest.mark.integration
def test_the_number_of_a_note_is_not_an_amount():
    table = Table("", (("", "Notes", "N", "N-1"),), (330, 430, 540), (
        Line("Chiffre d'affaires net", ("1", "7 200 000", "6 000 000")), Line("Achats de marchandises", ("2", "5 800 000", "4 480 000")),
        Line("Variation de stock", ("3", "", "")), Line("(hors taxes) Loyers", ("", "90 000", "80 000"))))
    layout = parse_layout(read_lines(draw(Layout("test", INTRO, ((table,),), {}))))
    assert layout.rows["L3"].label == "Variation de stock"
    sheet, _notes = build_document(layout, read_metadata(layout), Mapping(lines={PURCHASES: "L2"}), "test.pdf")
    assert [value_of(sheet, PURCHASES, period)["value"] for period in PERIODS] == [5_800_000, 4_480_000]


@pytest.mark.integration
@pytest.mark.parametrize("cells", [
    ("-40 000 (1)", "20 000 (1)"), ("40,000", "20,000"), ("-40 k€", "20 k€"), ("40,000 EUR", "20,000 EUR"), ("40,000 euros", "20,000 euros"),
    ("40,000 k€", "20,000 k€"),
])
def test_an_amount_that_cannot_be_read_is_still_a_part(cells):
    lines = [BEFORE, ("Achats de marchandises", "5 800 000", "4 480 000"), ("Variation de stock", *cells), AFTER]
    for cost in (("5 760 000", "4 500 000"), ("5 800 000", "4 480 000")):
        for chosen in ("Achats de marchandises", "Coût des ventes"):
            assert amounts(item([*lines, ("Coût des ventes", *cost)], chosen)) == (None, None), chosen


@pytest.mark.integration
def test_a_line_that_cannot_be_read_is_not_the_sum_of_the_others():
    lines = [("Achats France", "3 000 000", "2 500 000"), ("Achats Union européenne", "2 760 000", "2 000 000"),
             ("Achats Asie", "40,000", "20,000"), ("Total", "5 760 000", "4 500 000")]
    assert amounts(item(lines, "Total")) == (None, None)


@pytest.mark.integration
def test_a_page_between_the_two_lines_changes_nothing():
    pages = [[BEFORE, ("Achats de marchandises", "5 800 000", "4 480 000")], [("Variation de stock", "-40 000", "20 000"), AFTER]]
    for chosen in ("Achats de marchandises", "Variation de stock", AFTER[0]):
        assert amounts(item(None, chosen, pages=pages)) == (None, None), chosen


def others(count):
    return [(f"{number} Frais de port", "10 000", "9 000") for number in range(1, count + 1)]


RESULTS = ["Résultat d'exploitation", "Rés. expl.", "Marge commerciale", "BÉNÉFICE NET", "EBE", "EBITDA", "Valeur ajoutée",
           "Excédent brut d'exploitation", "II - Résultat financier"]
NOT_RESULTS = ["Sous-traitance de production", "Marges arrières", "Total charges variables", "Frais sur résultat"]


@pytest.mark.integration
@pytest.mark.parametrize("result", RESULTS)
def test_a_result_separates_two_lines_that_are_far_from_each_other(result):
    """A cash flow table also has a « Variation des stocks », below the net income. The purchases are whole."""
    bought, change = ("Achats consommés", "5 760 000", "4 500 000"), ("Variation de stock", "-40 000", "20 000")
    between = [*others(3), (result, "65 000", "260 000")]
    assert amounts(item([BEFORE, bought, *between, change], "Achats consommés")) == (5_760_000, 4_500_000)
    assert amounts(item([BEFORE, bought, *between[1:], change], "Achats consommés")) == (None, None)       # one line less: too close


@pytest.mark.integration
@pytest.mark.parametrize("other", NOT_RESULTS)
def test_nothing_else_separates_them(other):
    lines = [BEFORE, ("Achats de marchandises", "5 800 000", "4 480 000"), *others(9), (other, "65 000", "60 000"),
             ("Variation de stock", "-40 000", "20 000"), AFTER]
    for chosen in ("Achats de marchandises", "Variation de stock", other):
        assert amounts(item(lines, chosen)) == (None, None), chosen


@pytest.mark.integration
def test_two_places_only_when_a_result_stands_right_between_them():
    goods = [("Achats de marchandises", "650 000", "530 000"), ("Marge commerciale", "350 000", "370 000"), ("Variation de stock", "-50 000", "20 000")]
    materials = [("Achats de matières", "880 000", "810 000"), ("Variation de stock de matières", "20 000", "-10 000"),
                 ("Total des achats consommés", "1 500 000", "1 350 000")]
    lines = [*goods, *others(6), *materials]      # the result is above, between two lines close to each other
    assert amounts(item(lines, "Total des achats consommés")) == (1_500_000, 1_350_000)
    unreadable = ("Résultat du mois", "40,000", "30,000")
    lines = [("Achats", "5 800 000", "4 480 000"), *others(3), unreadable, *others(3), ("Variation de stock", "-40 000", "20 000")]
    assert amounts(item(lines, "Achats")) == (None, None)


@pytest.mark.integration
def test_accounts_in_the_order_of_their_numbers():
    """The variation of stock (603) is then far above the purchases (607)."""
    lines = [("603700 Variation des stocks de marchandises", "-40 000", "20 000"), ("604000 Achats de prestations", "90 000", "80 000"),
             ("605000 Achats de matériel et travaux", "10 000", "9 000"), ("606100 Électricité", "12 000", "11 000"),
             ("606300 Petit équipement", "8 000", "7 000"), ("607000 Achats de marchandises", "5 800 000", "4 480 000")]
    for chosen in ("607000 Achats de marchandises", "603700 Variation des stocks de marchandises", "604000 Achats de prestations"):
        assert amounts(item(lines, chosen)) == (None, None), chosen


@pytest.mark.integration
@pytest.mark.parametrize("pages", [
    [("Achats de marchandises", "", ""), ("607000 Marchandises", "5 760 000", "4 500 000")],
    [("Achats de marchandises", "5 760 000", "4 500 000"), ("Total des achats", "5 760 000", "4 500 000")],
    [("Achats de marchandises", "5 760 000", "4 500 000"), ("TOT. ACHATS", "5 760 000", "4 500 000")],
    [("Achats de marchandises", "5 760 000", "4 500 000"), ("Totaux achats", "5 760 000", "4 500 000")],
    [("Achats de marchandises", "5 760 000", "4 500 000"),
     *[(f"6070{country:02} Achats, pays {country}", "192 000", "150 000") for country in range(1, 31)]],
    [("Achats consommés", "5 760 000", "4 500 000"), ("ACHATS CONSOMMÉS", "5 760 000", "4 500 000")],
    [("Achats de marchandises", "5 760 000", "4 500 000"), ("607000 Achats de marchandises", "5 760 000", "4 500 000")],
    [("Achats de marchandises", "5 760 000", "4 500 000"), ("607000 Achats France", "3 000 000", "2 500 000"),
     ("607100 Achats Europe", "2 800 000", "2 050 000"), ("609700 Rabais obtenus", "-40 000", "-50 000")],
])
def test_a_heading_above_its_accounts_is_not_one_more_line(pages):
    lines = [BEFORE, *pages, AFTER]
    chosen = pages[1][0] if not pages[0][1] else pages[0][0]
    assert amounts(item(lines, chosen)) == (5_760_000, 4_500_000)


@pytest.mark.integration
def test_a_heading_and_its_only_account_in_the_first_year_of_a_company():
    lines = [("Achats de marchandises", "200 000", ""), ("607000 Achats de marchandises", "200 000", ""), ("Loyers", "20 000", "")]
    assert amounts(item(lines, "Achats de marchandises")) == (200_000, None)
    assert amounts(item([("Achats France", "200 000", ""), ("Achats Europe", "200 000", "")], "Achats France")) == (None, None)


@pytest.mark.integration
def test_a_detail_by_account_does_not_hide_the_cost_of_the_goods_sold():
    """Statement, detail by account under each heading, then the line of the intermediate results: this one is the sum."""
    end = [*others(4), ("Résultat d'exploitation", "65 000", "260 000")]
    detail = [("Achats de marchandises", "5 800 000", "4 480 000"), ("607000 Achats France", "3 000 000", "2 480 000"),
              ("607100 Achats Europe", "2 800 000", "2 000 000"), ("Variation de stock", "-40 000", "20 000"),
              ("603700 Variation des stocks", "-40 000", "20 000"), *end]
    results = [("Ventes de marchandises", "7 200 000", "6 000 000"),
               ("Coût d'achat des marchandises vendues", "5 760 000", "4 500 000"), ("Marge commerciale", "1 440 000", "1 500 000")]
    pages = [[*SPLIT, AFTER, *end], detail, results]
    assert amounts(item(None, "Coût d'achat des marchandises vendues", pages=pages)) == (5_760_000, 4_500_000)
    for chosen in ("Achats de marchandises", "607000 Achats France", "Ventes de marchandises"):
        assert amounts(item(None, chosen, pages=pages)) == (None, None), chosen


@pytest.mark.integration
@pytest.mark.parametrize("label", [
    ["Variation de stock (matières premières et", "approvisionnements)"], ["Variation de stock", "(marchandises)"],
    ["Variation de stock (matières", "premières et", "approvisionnements)"], ["VARIATION DE STOCK (MATIÈRES", "PREMIÈRES)"],
])
def test_a_label_printed_on_two_or_three_lines_is_read_whole(label):
    """The amounts are beside the last line, as a spreadsheet prints them."""
    lines = [BEFORE, ("Achats de marchandises (y compris droits", "", ""), ("de douane)", "5 800 000", "4 480 000"),
             *[(part, "", "") for part in label[:-1]], (label[-1], "-40 000", "20 000"), AFTER]
    for chosen in ("de douane)", label[-1], AFTER[0]):
        found = item(lines, chosen)
        assert amounts(found) == (None, None), chosen
        assert f"« {' '.join(label)[:55]}" in found["n"]["reason"]


@pytest.mark.integration
def test_a_line_in_small_letters_is_not_always_the_end_of_the_line_above():
    bought, title = ("Achats consommés", "5 760 000", "4 500 000"), ("Achats de marchandises", "", "")
    assert amounts(item([BEFORE, bought, title, ("dont importées", "900 000", "800 000")], "Achats consommés")) == (5_760_000, 4_500_000)
    lines = [*SPLIT, ("charges externes", "400 000", "330 000"), ("Coût des ventes", "5 760 000", "4 500 000")]
    assert amounts(item(lines, "Coût des ventes")) == (5_760_000, 4_500_000)
    nil = ("Variation de stock", "-", "-")
    assert amounts(item([bought, nil, ("(hors taxes) Loyers", "90 000", "80 000")], "Achats consommés")) == (5_760_000, 4_500_000)


@pytest.mark.integration
def test_amounts_printed_between_the_two_lines_of_their_label():
    lines = [BEFORE, ("Achats de matières premières", "5 800 000", "4 480 000"), ("Variation de stock (matières premières et", "", ""),
             ("", "-40 000", "20 000"), ("approvisionnements)", "", ""), AFTER]
    found = item(lines, "Achats de matières premières")
    assert amounts(found) == (None, None)
    assert "« Variation de stock (matières premières et »" in found["n"]["reason"]


@pytest.mark.integration
def test_labels_in_small_letters_are_not_the_end_of_the_line_above():
    lines = [("chiffre d'affaires", "7 200 000", "6 000 000"), ("achats de marchandises", "5 760 000", "4 500 000"),
             ("variation de stock", "", ""), ("charges externes", "400 000", "330 000"), ("salaires", "880 000", "820 000")]
    assert amounts(item(lines, "achats de marchandises")) == (5_760_000, 4_500_000)


@pytest.mark.integration
@pytest.mark.parametrize(("sign", "label"), [
    ("+/-", "Variation de stock"), ("•", "Variation de stock"), ("-", "Variation de stock"), ("b)", "Variation de stock"),
    ("6037", "Variation de stock"), ("Variation", "de stock 2025"),
])
def test_a_label_cut_in_two_by_the_page(sign, label):
    """« +/- » or the number of the account in a column of its own: the line has two texts, so the tables do not read it."""
    def read(change):
        table = Table("", (("", "", "N", "N-1"),), (200, 430, 540), (
            Line("Chiffre d'affaires net", ("", "7 200 000", "6 000 000")), Line("Achats de marchandises", ("", "5 800 000", "4 480 000")),
            Line(sign, (label, *change)), Line("(hors taxes) Loyers", ("", "90 000", "80 000"))))
        layout = parse_layout(read_lines(draw(Layout("test", INTRO, ((table,),), {}))))
        assert not {sign, label} & {row.label for row in layout.rows.values()} and layout.rows["L2"].label == "Achats de marchandises"
        sheet, _notes = build_document(layout, read_metadata(layout), Mapping(lines={PURCHASES: "L2"}), "test.pdf")
        return [value_of(sheet, PURCHASES, period)["value"] for period in PERIODS]
    assert read(("-40 000", "20 000")) == [None, None]
    assert read(("-", "-")) == [5_800_000, 4_480_000]       # nothing to add


@pytest.mark.integration
def test_goods_and_materials_under_a_heading():
    lines = [BEFORE, ("Achats", "", ""), ("Marchandises", "5 800 000", "4 480 000"), ("Matières premières", "900 000", "800 000"),
             ("Variation de stocks", "", ""), ("Marchandises", "-40 000", "20 000"), ("Matières premières", "10 000", "-5 000"), AFTER]
    for chosen in ("Marchandises", "Matières premières"):       # the last ones of these names, then the first ones
        assert amounts(item(lines, chosen)) == amounts(item([*lines[:4], AFTER], chosen)) == (None, None)
    assert amounts(item([*lines[:3], *lines[4:6], AFTER], "Marchandises")) == (None, None)
    assert amounts(item([*lines[:3], ("Transports de marchandises", "90 000", "80 000")], "Marchandises")) == (5_800_000, 4_480_000)
    cost = [*lines[:3], ("Marchandises, variation de stock", "40 000", "-20 000"), ("Coût des ventes", "5 760 000", "4 500 000")]
    assert amounts(item(cost, "Coût des ventes")) == (5_760_000, 4_500_000)


@pytest.mark.integration
@pytest.mark.parametrize("text", [
    "Stocks", "Stocks et en-cours", "Les marchandises sont évaluées au coût d'achat", "au coût d'achat", "Achats", "I - Achats :",
    "Achats de l'exercice et des deux exercices précédents, en euros", "Achats de l'année 2025", "Variation de stock",
])
def test_goods_in_another_table(text):
    """The stocks of a balance sheet, or of a note: a sentence that speaks of purchases is not a heading."""
    stocks = [(text, "", ""), ("Marchandises", "180 000", "150 000"), ("Matières premières", "120 000", "110 000")]
    lines = [BEFORE, ("Achats consommés", "5 760 000", "4 500 000"), AFTER, *stocks]
    heading = text in ("Achats", "I - Achats :", "Achats de l'année 2025", "Variation de stock")
    assert amounts(item(lines, "Achats consommés")) == ((None, None) if heading else (5_760_000, 4_500_000))


@pytest.mark.integration
def test_services_are_the_purchases_of_a_company_that_prints_no_others():
    lines = [BEFORE, ("Achats de matériel", "3 000 000", "2 500 000"), ("Achats de fournitures", "2 760 000", "2 000 000"), AFTER]
    for chosen in ("Achats de matériel", "Achats de fournitures"):
        assert amounts(item(lines, chosen)) == (None, None)
        assert amounts(item([*lines, ("Achats de marchandises", "900 000", "800 000")], "Achats de marchandises")) == (900_000, 800_000)


@pytest.mark.integration
def test_the_same_amount_under_two_names():
    lines = [BEFORE, ("Achats", "5 760 000", "4 500 000"), ("Coût des marchandises vendues", "5 760 000", "4 500 000")]
    for chosen in ("Achats", "Coût des marchandises vendues"):
        assert amounts(item(lines, chosen)) == (5_760_000, 4_500_000)
        assert amounts(item([(label, now, "") for label, now, _before in lines], chosen)) == (5_760_000, None)


@pytest.mark.integration
def test_a_total_may_be_rounded_and_another_line_may_not():
    lines = [("Achats France", "3 000", "2 500"), ("Achats Union européenne", "2 760", "2 000"), ("Total des achats", "5 761", "4 501")]
    assert amounts(item(lines, "Total des achats")) == (5_761, 4_501)
    assert amounts(item([*lines[:2], ("Total des achats", "5 762", "4 502")], "Total des achats")) == (None, None)
    assert amounts(item([*lines[:2], ("Achats Asie", "5 761", "4 501")], "Achats Asie")) == (None, None)
    cents = [("Achats France", "3 000,40", "2 500,40"), ("Achats Union européenne", "2 760", "2 000"), ("Achats Asie", "5 760", "4 500")]
    assert amounts(item(cents, "Achats Asie")) == (None, None)


@pytest.mark.integration
@pytest.mark.parametrize(("label", "accepted"), [
    ("Achats et variation de stocks", True), ("Achats (variation de stock comprise)", True), ("Achats nets de variation", True),
    ("Achats hors variation de stock", False), ("Achats avant variation de stock", False), ("Achats sans la variation de stock", False),
    ("Achats bruts de la variation de stock", False), ("Achats", False),
])
def test_a_label_that_counts_the_variation_of_stock(label, accepted):
    """One line in the income statement, its detail in a note."""
    whole, detail = (label, "5 760 000", "4 500 000"), SPLIT[1:]
    for pages in ([[BEFORE, whole, AFTER], detail], [detail, [BEFORE, whole, AFTER]]):
        assert amounts(item(None, label, pages=pages)) == ((5_760_000, 4_500_000) if accepted else (None, None))


CASH_FLOW = [("Résultat net", "31 500", "189 000"), ("Dotations aux amortissements", "65 000", "60 000"), ("Variation des stocks", "-40 000", "20 000"),
             ("Variation des créances clients", "-90 000", "-50 000"), ("Variation des dettes", "30 000", "10 000"),
             ("Acquisitions d'immobilisations", "-80 000", "-60 000"), ("Emprunts souscrits", "100 000", "50 000")]


@pytest.mark.integration
@pytest.mark.parametrize("turnover", [
    "Chiffre d'affaires net", "Chiffres d'affaires nets", "Montant net du chiffre d'affaires", "CA", "Ventes de marchandises", "Vente de biens",
    "Production vendue", "Recettes", "Recette de la boutique",
])
@pytest.mark.parametrize("above", [
    CASH_FLOW, CASH_FLOW[2:3], [("Stocks de matières premières", "120 000", "110 000"), ("Stocks de marchandises", "180 000", "150 000")],
])
def test_the_stocks_above_the_turnover_are_the_ones_of_another_table(above, turnover):
    statement = [(turnover, "7 200 000", "6 000 000"), ("Achats consommés", "5 760 000", "4 500 000"), AFTER]
    assert amounts(item(None, "Achats consommés", pages=[above, statement])) == (5_760_000, 4_500_000)
    split = [statement[0], *SPLIT[1:], AFTER]
    assert amounts(item(None, "Achats de marchandises", pages=[above, split])) == (None, None)


@pytest.mark.integration
def test_the_purchases_of_two_activities_are_two_parts():
    """Each activity begins with its sales: they do not separate purchases from other purchases."""
    lines = [("Ventes boutique", "4 000 000", "3 500 000"), ("Achats boutique", "3 000 000", "2 500 000"), *others(6),
             ("Ventes en ligne", "3 200 000", "2 500 000"), ("Achats en ligne", "2 760 000", "2 000 000")]
    for chosen in ("Achats boutique", "Achats en ligne"):
        assert amounts(item(lines, chosen)) == (None, None)


@pytest.mark.integration
def test_the_variation_of_stock_of_a_cash_flow_table_is_another_matter():
    lines = [BEFORE, ("Achats consommés", "5 760 000", "4 500 000"), AFTER, ("Impôts et taxes", "50 000", "45 000"),
             ("Charges de personnel", "880 000", "820 000"), ("Résultat net", "31 500", "189 000"),
             ("Dotations aux amortissements", "65 000", "60 000"), ("Variation des stocks de marchandises", "-40 000", "20 000"),
             ("Variation des stocks de matières", "-5 000", "2 000"), ("Variation des créances clients", "-919 000", "-50 000")]
    assert amounts(item(lines, "Achats consommés")) == (5_760_000, 4_500_000)


@pytest.mark.integration
def test_words_of_a_sentence_are_not_lines():
    lines = [BEFORE, ("Achats consommés", "5 760 000", "4 500 000"),
             ("La variation de stock de 40 000 euros est comprise dans les achats", "", "")]
    assert amounts(item(lines, "Achats consommés")) == (5_760_000, 4_500_000)


@pytest.mark.integration
def test_lines_without_any_readable_amount_do_not_hide_the_one_that_has_some():
    unreadable = [("Achats de marchandises", "5,800,000", "4,480,000"), ("Variation de stock", "40,000", "20,000")]
    bought = ("Achats consommés", "5 760 000", "4 500 000")
    end = [*others(4), ("Résultat net", "31 500", "189 000")]
    assert amounts(item([bought, *end, *unreadable], "Achats consommés")) == (5_760_000, 4_500_000)
    assert amounts(item([bought, *unreadable], "Achats consommés")) == (None, None)


@pytest.mark.integration
def test_the_page_numbers_of_a_table_of_contents_are_not_amounts():
    contents = Table("", (), (430,), tuple(Line(label, (page,)) for label, page in (
        ("Achats consommés", "12"), ("Variation des stocks", "13"), ("Résultat net", "14"), ("Emprunts", "15"), ("Engagements", "16"))))
    accounts = Table("", (("", "N", "N-1"),), (430, 540), tuple(Line(label, cells) for label, *cells in (
        BEFORE, ("Achats de l'exercice", "5 760 000", "4 500 000"), AFTER)))
    layout = parse_layout(read_lines(draw(Layout("test", INTRO, ((contents,), (accounts,)), {}))))
    [bought] = [row for row in layout.rows.values() if row.label == "Achats de l'exercice"]
    assert layout.rows["L1"].label == "Achats consommés"
    sheet, _notes = build_document(layout, read_metadata(layout), Mapping(lines={PURCHASES: bought.id}), "test.pdf")
    assert value_of(sheet, PURCHASES)["value"] == 5_760_000


@pytest.mark.integration
def test_the_reason_stays_short_with_many_long_lines():
    long = "Achats de marchandises importées, y compris les droits de douane et frais"
    lines = [(f"{number} {long}", f"{number}0 000", "9 000") for number in range(1, 9)]
    found = item(lines, f"1 {long}")["n"]
    assert len(found["reason"]) < 360 and "les droits de … »" in found["reason"] and found["reason"].endswith(" et 4 autres.")
    assert len(found["candidates"]) == 8
    assert item(lines[:5], f"1 {long}")["n"]["reason"].endswith(" et 1 autre.")


@pytest.mark.integration
def test_percentages_beside_a_label_are_not_amounts():
    lines = [BEFORE, ("Achats consommés", "5 760 000", "4 500 000"), ("Achats de l'année / total", "80,0 %", "75,0 %"), AFTER]
    assert amounts(item(lines, "Achats consommés")) == (5_760_000, 4_500_000)


# --- 5. the staff costs -------------------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.parametrize(("wages", "social"), [
    ("Salaires et traitements", "Charges sociales"), ("641 Rémunérations du personnel", "645 Cotisations sociales"),
    ("Sal.", "Ch. soc."), ("Salaires bruts", "Charges patronales"), ("Salaires", "Rémunération du gérant"),
    ("641100 Salaires, appointements", "645100 Cotisations à l'Urssaf"), ("Salaires", "Cotisations de retraite"), ("641 Brut", "645 Urssaf"),
    ("Salaires bruts", "URSSAF"),
])
def test_wages_and_social_charges_are_two_parts_of_the_staff_costs(wages, social):
    lines = [("Impôts et taxes", "50 000", "45 000"), (wages, "650 000", "605 000"), (social, "230 000", "215 000"),
             ("Total des frais de personnel", "880 000", "820 000"), ("Dotations aux amortissements", "65 000", "60 000")]
    for chosen in (wages, social, [wages, social], "Impôts et taxes"):
        assert amounts(item(lines, chosen, STAFF)) == (None, None), chosen
    assert amounts(item(lines, "Total des frais de personnel", STAFF)) == (880_000, 820_000)


@pytest.mark.integration
@pytest.mark.parametrize(("staff", "beside"), [
    ("Salaires et charges sociales", "Dotations aux amortissements"), ("Sal. et ch. soc.", "Dot. amort."),
    ("Charges de personnel", "dont charges sociales"), ("Salaires", "Dettes fiscales et sociales"),
    ("Salaires", "Charges sociales à payer"), ("Cotisations sociales de l'exploitant", "Impôts et taxes"),
    ("Salaires", "Charges externes"), ("Salaires", "Cap. soc."), ("Salaires et charges sociales", "Taxe sur les salaires"),
    ("Salaires et charges sociales", "Rémunérations d'intermédiaires et honoraires"), ("Charges de personnel", "622600 Honoraires"),
])
def test_other_lines_beside_the_staff_costs_take_nothing_from_them(staff, beside):
    lines = [BEFORE, (staff, "880 000", "820 000"), (beside, "65 000", "60 000")]
    assert amounts(item(lines, staff, STAFF)) == (880_000, 820_000)


@pytest.mark.integration
@pytest.mark.parametrize("whole", ["Charges de personnel", "Salaires et charges sociales"])
def test_a_heading_that_prints_the_sum_of_the_staff_costs_is_accepted(whole):
    lines = [BEFORE, (whole, "880 000", "820 000"), ("Salaires", "650 000", "605 000"), ("Charges sociales", "230 000", "215 000")]
    assert amounts(item(lines, whole, STAFF)) == (880_000, 820_000)
    for chosen in ("Salaires", "Charges sociales"):
        assert amounts(item(lines, chosen, STAFF)) == (None, None), chosen


@pytest.mark.integration
@pytest.mark.parametrize("whole", ["Total charges de personnel", "Frais de personnel", "Coût du personnel", "Dépenses de personnel"])
def test_the_name_of_the_staff_costs_may_count_other_lines(whole):
    parts = [("Salaires", "-650 000", "605 000"), ("Charges sociales", "-230 000", "215 000"), ("Participation des salariés", "-20 000", "9 000")]
    assert amounts(item([BEFORE, *parts, (whole, "-900 000", "829 000")], whole, STAFF)) == (-900_000, 829_000)
    assert amounts(item([BEFORE, *parts, (whole, "-300 000", "250 000")], whole, STAFF)) == (None, None)      # of one shop only
    assert amounts(item([BEFORE, *parts, ("Impôts et taxes", "-900 000", "829 000")], "Impôts et taxes", STAFF)) == (None, None)
    for part in parts[:2]:      # « Charges de personnel » may be the wages alone
        assert amounts(item([BEFORE, part, (whole, "-900 000", "829 000")], whole, STAFF)) == (None, None)
    wages = [parts[0], ("Rémunération du gérant", "-90 000", "80 000"), (whole, "-900 000", "829 000")]
    assert amounts(item([BEFORE, *wages], whole, STAFF)) == (-900_000, 829_000)
    services = [BEFORE, ("Achats France", "12 000", "9 000"), ("Achats Europe", "1 000", "500"), (whole, "880 000", "820 000")]
    assert amounts(item(services, whole)) == (None, None)       # given for the purchases
