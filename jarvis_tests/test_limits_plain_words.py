"""UX-10 : le texte d'une limite est lu par le dirigeant (section « Limites »).

Aucune limite tirée du bilan ne cite un identifiant interne : contrat (« CTR-01 »), champ du code
(« unit_multiplier », « document.currency »), chemin (« balance_sheet.assets.inventories »), ni un
mot anglais du moteur (« missing »). Une ligne du bilan y porte son nom français
(``LINE_NAMES_FR``), pour les 37 lignes de CTR-01.

Ce qui ne change pas : ``fields`` garde les chemins CTR-01, et le modèle reçoit mot pour mot les
mêmes motifs (``motif`` de calculer, refus de enregistrer_constats), recopiés ici avant le
changement. Écrit avant l'implémentation (D13).
"""

from __future__ import annotations

import copy
import math
import re
from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from typing import Any, NamedTuple

import pytest
from agents import limits as limit_sentences
from agents.calculator_tool import (
    balance_sheet_available,
    checked_compute,
    indicator_limit,
    indicator_limits,
    indicator_result,
)
from agents.indicator_findings import indicator_findings_builder
from agents.orchestrator import check_balance_sheet
from indicators import REGISTRY
from indicators.balance_sheet import LINE_ITEMS, NEGATIVE_ALLOWED
from indicators.base import divide
from test_assumptions_plain_words import internal_ids
from test_bilan_normalized import (
    CURRENT_RATIO,
    DEBT_TO_EQUITY,
    GROWTH,
    NET_MARGIN,
    WORKING_CAPITAL,
    ambiguous,
    analyse,
    changed,
    limits_part,
    load,
    missing,
    node,
    text,
)

INVENTORY_DAYS = "efficiency.inventory_days"
PAYABLES_DAYS = "efficiency.payables_days"

REVENUE = "income_statement.revenue"
COGS = "income_statement.cost_of_goods_sold"
EXTERNAL = "income_statement.external_charges"
NET_INCOME = "income_statement.net_income"
CASH = "balance_sheet.assets.cash"
INVENTORIES = "balance_sheet.assets.inventories"
CURRENT_ASSETS = "balance_sheet.assets.total_current_assets"
EQUITY = "balance_sheet.equity.total_equity"
PAYABLES = "balance_sheet.liabilities.trade_payables"
SHORT_TERM = ("balance_sheet.liabilities.bank_overdrafts", PAYABLES,
              "balance_sheet.liabilities.tax_and_social_liabilities",
              "balance_sheet.liabilities.other_liabilities")

PERIOD_LABELS = {"n": "N", "n_minus_1": "N-1"}

# Mots des motifs anglais du moteur (indicators/base.py) : le texte affiché est en français
ENGLISH_WORDS = re.compile(
    r"\b(?:missing|ambiguous|negative|inconsistent|reported|by zero|non-positive|short-term|purchases|year)\b")
PUBLIC_SITE = "data.economie.gouv.fr"   # source publique, citée telle quelle


@pytest.fixture
def complete():
    return load("balance_sheet_complete")


def french_names() -> dict[str, str]:
    """Import ici : chaque test échoue seul tant que la table manque."""
    from indicators.balance_sheet import LINE_NAMES_FR

    return LINE_NAMES_FR


def assert_plain(sentence: str) -> None:
    assert internal_ids(sentence) == [], sentence
    assert ENGLISH_WORDS.search(sentence) is None, sentence
    assert "(n)" not in sentence, sentence


# --- 1. Un nom français pour chacune des 37 lignes ----------------------------------------------

PLAINER_WORDS = {"trésorerie", "bilan"}   # ajoutés aux mots imprimés pour être plus clair


def words(label: str) -> set[str]:
    """Mots d'au moins 4 lettres, sans casse ni « s » final."""
    return {word.rstrip("s") for word in re.findall(r"[^\W\d_]{4,}", label.lower())}


@pytest.mark.unit
def test_each_of_the_37_lines_has_its_own_french_name():
    names = french_names()
    assert tuple(names) == LINE_ITEMS
    assert len(set(names.values())) == 37
    for path, name in names.items():
        assert name.strip(), path
        assert_plain(name)


@pytest.mark.unit
def test_a_name_uses_the_words_printed_on_the_balance_sheet(complete):
    """Le dirigeant doit retrouver la ligne dans son document."""
    for path, name in french_names().items():
        printed = words(node(complete, path)["n"]["source"]["label"])
        assert words(name) - printed <= PLAINER_WORDS, (path, name)


# --- 2. Les 37 lignes, dans les deux familles de limites ----------------------------------------


def reading_only(path: str):
    """La marge nette, mais qui ne lit que cette ligne : le motif vient du vrai moteur."""
    return replace(REGISTRY[NET_MARGIN], required_fields=(path,),
                   formula=lambda cur, _prev: divide(Decimal(1), cur(path), path))


@pytest.mark.unit
@pytest.mark.parametrize("path", LINE_ITEMS)
def test_a_not_computable_limit_names_the_line_in_french(monkeypatch, complete, path):
    monkeypatch.setitem(REGISTRY, NET_MARGIN, reading_only(path))
    for period in PERIOD_LABELS:
        cases = {
            "missing": (missing(complete, path, period), frozenset()),
            "ambiguous": (ambiguous(complete, path, period, [1, 2]), frozenset()),
            "by zero": (changed(complete, path, period, 0), frozenset()),
            "inconsistent": (complete, frozenset({(path, period)})),
        }
        if path not in NEGATIVE_ALLOWED:
            cases["negative"] = (changed(complete, path, period, -1), frozenset())
        for problem, (sheet, blocked) in cases.items():
            result = checked_compute(NET_MARGIN, sheet, period, blocked)
            assert problem in result.reason          # le motif attendu, avec le chemin
            assert path in result.reason
            limit = indicator_limit(result)
            assert_plain(limit["text"])
            assert f"« {french_names()[path]} »" in limit["text"]
            assert limit["fields"] == [path]


@pytest.mark.unit
@pytest.mark.parametrize("path", LINE_ITEMS)
def test_an_inconsistency_limit_names_the_line_in_french(complete, path):
    """Montant illisible (NaN) une année, négatif l'autre : contrôles de extraction.validation."""
    for broken, negative in (("n", "n_minus_1"), ("n_minus_1", "n")):
        sheet = changed(changed(complete, path, broken, math.nan), path, negative, -1)
        checked = check_balance_sheet(sheet)
        limits = [*checked.inconsistency_limits, *indicator_limits(checked.usable, checked.blocked)]
        for sentence in [*(limit["text"] for limit in limits), *checked.check_warnings]:
            assert_plain(sentence)
        named = [limit for limit in checked.inconsistency_limits if f"« {french_names()[path]} »" in limit["text"]]
        assert len(named) == (1 if path in NEGATIVE_ALLOWED else 2)
        assert all(limit["fields"] == [path] for limit in named)


# --- 3. Les champs de document ------------------------------------------------------------------

# Champ -> deux lectures possibles, et les mots de ses limites (None : aucun indicateur ne le lit)
DOCUMENT_FIELDS = {
    "document.company_name": (["Exemple SAS", "Exemple SARL"], None),
    "document.siren": (["000000000", "999999999"], None),
    "document.currency": (["EUR", "USD"], "devise des montants"),
    "document.unit_multiplier": ([1, 1000], "unité des montants"),
    "document.fiscal_years.n": (["2025-12-31", "2025-06-30"], None),
    "document.fiscal_years.n_minus_1": (["2024-12-31", "2024-06-30"], None),
}


def fields_with_a_status(part: dict[str, Any], path: str) -> list[str]:
    if "status" in part:
        return [path]
    return [found for name, child in part.items() if isinstance(child, dict)
            for found in fields_with_a_status(child, f"{path}.{name}")]


@pytest.mark.unit
def test_every_document_field_is_checked_below(complete):
    assert sorted(fields_with_a_status(complete["document"], "document")) == sorted(DOCUMENT_FIELDS)


@pytest.mark.unit
@pytest.mark.parametrize("status", ["missing", "ambiguous"])
@pytest.mark.parametrize("field", DOCUMENT_FIELDS)
def test_no_limit_cites_a_document_field(complete, field, status):
    readings, expected = DOCUMENT_FIELDS[field]
    parent, last = field.rsplit(".", 1)
    sheet = (missing(complete, parent, last) if status == "missing"
             else ambiguous(complete, parent, last, readings))
    checked = check_balance_sheet(sheet)
    assert checked.usable is not None            # schéma respecté : ce sont bien ses limites
    texts = [limit["text"] for limit in indicator_limits(checked.usable, checked.blocked)]
    assert bool(texts) == (expected is not None)
    for sentence in [*texts, *checked.inconsistencies, *checked.check_warnings]:
        assert_plain(sentence)
    assert all(expected in sentence for sentence in texts)


# --- 4. Chaque motif : inchangé pour le modèle, en français courant pour le dirigeant -----------


class Case(NamedTuple):
    sheet: Callable[[dict], dict]
    indicator_id: str
    period: str
    reason: str                       # motif de calculer, après « not computable: »
    refusal: str                      # cause du refus de enregistrer_constats
    shown: str                        # cause lue dans « Limites »
    blocked: frozenset = frozenset()


def all_zero(sheet: dict, paths: tuple[str, ...]) -> dict:
    for path in paths:
        sheet = changed(sheet, path, "n", 0)
    return sheet


UNREAD = "lignes du bilan manquantes ou ambiguës : "
CASES = {
    "missing": Case(
        lambda s: missing(s, NET_INCOME, "n"), NET_MARGIN, "n",
        f"missing {NET_INCOME} (n)",
        f"{UNREAD}missing {NET_INCOME} (n).",
        "montant non lu dans le bilan pour « résultat net » (N)."),
    "two_missing": Case(
        lambda s: missing(missing(s, NET_INCOME, "n"), REVENUE, "n"), NET_MARGIN, "n",
        f"missing {NET_INCOME} (n), missing {REVENUE} (n)",
        f"{UNREAD}missing {NET_INCOME} (n), missing {REVENUE} (n).",
        "montants non lus dans le bilan pour « résultat net » (N), « chiffre d'affaires » (N)."),
    "ambiguous": Case(
        lambda s: ambiguous(s, NET_INCOME, "n_minus_1", [1, 2]), NET_MARGIN, "n_minus_1",
        f"ambiguous {NET_INCOME} (n_minus_1)",
        f"{UNREAD}ambiguous {NET_INCOME} (n_minus_1).",
        "plusieurs montants possibles dans le bilan pour « résultat net » (N-1)."),
    "missing_and_ambiguous": Case(
        lambda s: ambiguous(missing(s, REVENUE, "n"), REVENUE, "n_minus_1", [1, 2]), GROWTH, "n",
        f"missing {REVENUE} (n), ambiguous {REVENUE} (n_minus_1)",
        f"{UNREAD}missing {REVENUE} (n), ambiguous {REVENUE} (n_minus_1).",
        "montant non lu dans le bilan pour « chiffre d'affaires » (N) ; plusieurs montants possibles "
        "dans le bilan pour « chiffre d'affaires » (N-1)."),
    "negative": Case(
        lambda s: changed(s, INVENTORIES, "n", -1), INVENTORY_DAYS, "n",
        f"negative {INVENTORIES} (n)",
        f"montant négatif non autorisé (negative {INVENTORIES} (n)).",
        "montant négatif anormal pour « stocks » (N)."),
    "zero": Case(
        lambda s: changed(s, REVENUE, "n", 0), NET_MARGIN, "n",
        f"division by zero ({REVENUE})",
        f"division par zéro ({REVENUE}).",
        "division par zéro, car « chiffre d'affaires » vaut 0."),
    "zero_the_year_before": Case(
        lambda s: changed(s, REVENUE, "n_minus_1", 0), GROWTH, "n",
        f"division by zero ({REVENUE} (n_minus_1))",
        f"division par zéro ({REVENUE} (n_minus_1)).",
        "division par zéro, car « chiffre d'affaires » (N-1) vaut 0."),
    "zero_short_term_debts": Case(
        lambda s: all_zero(s, SHORT_TERM), CURRENT_RATIO, "n",
        "division by zero (short-term liabilities)",
        "division par zéro (short-term liabilities).",
        "division par zéro, car « dettes à court terme » vaut 0."),
    "zero_purchases": Case(
        lambda s: all_zero(s, (COGS, EXTERNAL)), PAYABLES_DAYS, "n",
        "division by zero (purchases)",
        "division par zéro (purchases).",
        "division par zéro, car « achats consommés et charges externes » vaut 0."),
    "negative_equity": Case(
        lambda s: changed(s, EQUITY, "n", -1), DEBT_TO_EQUITY, "n",
        f"non-positive {EQUITY}, ratio not meaningful",
        "capitaux propres négatifs : le ratio n'aurait pas de sens.",
        "capitaux propres négatifs : le ratio n'aurait pas de sens."),
    "inconsistent": Case(
        lambda s: s, CURRENT_RATIO, "n",
        f"inconsistent {CURRENT_ASSETS} (n), {PAYABLES} (n)",
        f"incohérence comptable du bilan normalisé sur {CURRENT_ASSETS} (n), {PAYABLES} (n) "
        "(contrôles de cohérence).",
        "incohérence entre les montants du bilan, qui touche « total de l'actif circulant » (N), "
        "« dettes fournisseurs » (N).",
        blocked=frozenset({(CURRENT_ASSETS, "n"), (PAYABLES, "n")})),
    "no_year_before": Case(
        lambda s: s, GROWTH, "n_minus_1",
        "no previous year for n_minus_1 (CTR-01 has no n_minus_2)",
        "pas d'exercice N-2 dans le bilan normalisé.",
        "pas d'exercice N-2 dans le bilan."),
    "unit_missing": Case(
        lambda s: missing(s, "document", "unit_multiplier"), NET_MARGIN, "n",
        "unit_multiplier not reported (missing)",
        "unité des montants (unit_multiplier) non lue dans le bilan (missing).",
        "unité des montants non lue dans le bilan."),
    "unit_ambiguous": Case(
        lambda s: ambiguous(s, "document", "unit_multiplier", [1, 1000]), NET_MARGIN, "n",
        "unit_multiplier not reported (ambiguous)",
        "unité des montants (unit_multiplier) non lue dans le bilan (ambiguous).",
        "unité des montants incertaine, plusieurs lectures possibles du bilan."),
    "currency_missing": Case(
        lambda s: missing(s, "document", "currency"), WORKING_CAPITAL, "n",
        "missing document.currency",
        "devise des montants (document.currency) non lue dans le bilan.",
        "devise des montants non lue dans le bilan."),
    "currency_ambiguous": Case(
        lambda s: ambiguous(s, "document", "currency", ["EUR", "USD"]), WORKING_CAPITAL, "n",
        "ambiguous document.currency",
        "devise des montants (document.currency) non lue dans le bilan.",
        "devise des montants incertaine, plusieurs lectures possibles du bilan."),
}


@pytest.mark.unit
@pytest.mark.parametrize("case", CASES.values(), ids=list(CASES))
def test_the_model_receives_the_same_reasons_as_before(complete, case):
    sheet = case.sheet(complete)
    with balance_sheet_available(sheet, case.blocked):
        answer = indicator_result(case.indicator_id, sheet, case.period)
    assert answer["motif"] == f"not computable: {case.reason}"

    record = indicator_findings_builder(sheet, case.blocked)
    constat = {"type": "mauvais", "texte": "Constat de test.", "indicator_id": case.indicator_id,
               "period": case.period}
    with pytest.raises(ValueError) as refused:
        record([constat], "bilan")
    assert str(refused.value) == (
        f"{case.indicator_id} ({case.period}) non calculable : {case.refusal} N'enregistre aucun "
        "constat sur cet indicateur (le code écrit la limite) et renvoie les autres.")


@pytest.mark.unit
@pytest.mark.parametrize("case", CASES.values(), ids=list(CASES))
def test_the_user_reads_the_cause_in_everyday_french(complete, case):
    result = checked_compute(case.indicator_id, case.sheet(complete), case.period, case.blocked)
    sentence = indicator_limit(result)["text"]
    assert sentence == (f"{REGISTRY[case.indicator_id].name_fr} ({PERIOD_LABELS[case.period]}) "
                        f"non calculable : {case.shown}")
    assert_plain(sentence)


@pytest.mark.unit
def test_a_reason_without_translation_is_never_shown_as_it_is(complete):
    result = checked_compute(NET_MARGIN, missing(complete, NET_INCOME, "n"), "n")
    unknown = replace(result, reason="not computable: some_new_check failed on document.siren")
    sentence = indicator_limit(unknown)["text"]
    assert_plain(sentence)
    assert sentence == "Marge nette (N) non calculable : donnée du bilan non utilisable."


# --- 5. Phrases fixes et section « Limites » entière --------------------------------------------


@pytest.mark.unit
def test_no_fixed_sentence_of_the_limits_cites_an_internal_identifier():
    sentences = {name: value for name, value in vars(limit_sentences).items()
                 if name.endswith(("_LINE", "_PREFIX")) and isinstance(value, str)}
    assert "BALANCE_SHEET_INVALID_LINE" in sentences
    for name, sentence in sentences.items():
        assert internal_ids(sentence.replace(PUBLIC_SITE, "")) == [], name


@pytest.mark.unit
def test_an_unusable_balance_sheet_still_says_what_was_not_done():
    sentence = limit_sentences.BALANCE_SHEET_INVALID_LINE
    assert "bilan" in sentence and "pas été utilisées" in sentence
    assert "aucun indicateur n'a été calculé" in sentence


@pytest.mark.unit
def test_the_net_income_warning_keeps_its_explanation(complete):
    [warning] = check_balance_sheet(changed(complete, "income_statement.income_tax", "n", 22000)).check_warnings
    assert_plain(warning)
    assert "résultat exceptionnel" in warning and "participation des salariés" in warning


def without_cash_line(sheet: dict) -> dict:
    sheet = copy.deepcopy(sheet)
    del sheet["balance_sheet"]["assets"]["cash"]
    return sheet


@pytest.mark.integration
@pytest.mark.parametrize("broken", [
    lambda s: missing(s, NET_INCOME, "n"),
    lambda s: ambiguous(s, "document", "currency", ["EUR", "USD"]),
    lambda s: missing(s, "document", "unit_multiplier"),
    lambda s: changed(s, CASH, "n", 12100),
    lambda s: changed(s, CASH, "n", math.nan),
    lambda s: changed(s, INVENTORIES, "n", -1),
    lambda s: changed(s, "income_statement.income_tax", "n", 22000),
    without_cash_line,
], ids=["line", "currency", "unit", "wrong_total", "not_a_number", "negative", "net_income", "schema"])
def test_the_whole_limites_section_is_plain(complete, broken):
    result, _llm = analyse(broken(complete), [text("b")])
    assert_plain(limits_part(result.answer))
    for limit in result.limits:
        assert_plain(limit["text"])
