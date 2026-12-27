"""DAT-02 : contrôle de cohérence du bilan normalisé (CTR-01), avant toute analyse.

``validate(normalized) -> list[dict]`` renvoie une anomalie par problème :
``{code, severity, field, period, check, message}``.

- Le schéma est contrôlé d'abord (validateur de ``extraction/schema.py``) ; s'il échoue, seules
  les anomalies SCHEMA_INVALID sont renvoyées.
- 14 identités comptables, pour N et N-1, calculées en unité imprimée.
- Tolérance d'arrondi : 0,5 × nombre de montants imprimés dans l'identité (chaque montant peut
  être arrondi à ±0,5 unité imprimée), sans multiplier par ``unit_multiplier``.
- Une valeur missing ou ambiguous n'est jamais remplacée par 0 ni par un candidat : le contrôle
  devient IDENTITY_UNVERIFIABLE (info), différent de IDENTITY_MISMATCH.
- Contrôle 13 (résultat net) : un écart est un warning, car un résultat exceptionnel ou une
  participation, absents de CTR-01, peuvent l'expliquer.
- La fonction ne modifie jamais l'entrée et ne lève pas d'exception sur un document invalide.

Écrit avant l'implémentation (D13).
"""

import copy
import json
import math
from collections import Counter
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

FIXTURES = Path(__file__).resolve().parent / "fixtures"
COMPLETE_FILE = FIXTURES / "balance_sheet_complete.json"
PARTIAL_FILE = FIXTURES / "balance_sheet_partial.json"

PERIODS = ("n", "n_minus_1")
KEYS = {"code", "severity", "field", "period", "check", "message"}
SEVERITIES = {"error", "warning", "info"}
CODES = {
    "SCHEMA_INVALID": "error",
    "IDENTITY_MISMATCH": None,  # error, sauf le contrôle 13 (warning)
    "IDENTITY_UNVERIFIABLE": "info",
    "NEGATIVE_AMOUNT": "error",
    "NON_FINITE_AMOUNT": "error",
    "UNIT_MULTIPLIER_NOT_REPORTED": "warning",
    "N_MINUS_1_ABSENT": "warning",
}
IDENTITY_CODES = {"IDENTITY_MISMATCH", "IDENTITY_UNVERIFIABLE"}

# check -> champ porté par l'anomalie
CHECKS = {
    "total_fixed_assets": "balance_sheet.assets.total_fixed_assets",
    "total_current_assets": "balance_sheet.assets.total_current_assets",
    "total_assets": "balance_sheet.assets.total_assets",
    "total_equity": "balance_sheet.equity.total_equity",
    "total_liabilities": "balance_sheet.liabilities.total_liabilities",
    "total_equity_and_liabilities": "balance_sheet.total_equity_and_liabilities",
    "assets_equal_liabilities": "balance_sheet.total_equity_and_liabilities",
    "total_operating_income": "income_statement.total_operating_income",
    "total_operating_expenses": "income_statement.total_operating_expenses",
    "operating_income": "income_statement.operating_income",
    "financial_result": "income_statement.financial_result",
    "income_before_tax": "income_statement.income_before_tax",
    "net_income": "income_statement.net_income",
    "net_income_matches_balance_sheet": "balance_sheet.equity.net_income_for_year",
}

ASSETS = ["intangible_assets", "tangible_assets_net", "financial_assets", "total_fixed_assets",
          "inventories", "trade_receivables", "other_receivables", "cash",
          "total_current_assets", "total_assets"]
EQUITY = ["share_capital", "reserves", "net_income_for_year", "total_equity"]
LIABILITIES = ["bank_loans", "bank_overdrafts", "trade_payables", "tax_and_social_liabilities",
               "other_liabilities", "total_liabilities"]
INCOME = ["revenue", "other_operating_income", "total_operating_income", "cost_of_goods_sold",
          "external_charges", "taxes_other_than_income", "personnel_costs", "depreciation",
          "total_operating_expenses", "operating_income", "financial_income", "financial_expenses",
          "financial_result", "income_before_tax", "income_tax", "net_income"]
LINE_ITEMS = (
    [f"balance_sheet.assets.{n}" for n in ASSETS]
    + [f"balance_sheet.equity.{n}" for n in EQUITY]
    + [f"balance_sheet.liabilities.{n}" for n in LIABILITIES]
    + ["balance_sheet.total_equity_and_liabilities"]
    + [f"income_statement.{n}" for n in INCOME]
)
# Règle 4 du guide : seuls ces montants peuvent être négatifs.
MAY_BE_NEGATIVE = {
    "income_statement.operating_income", "income_statement.financial_result",
    "income_statement.income_before_tax", "income_statement.net_income",
    "balance_sheet.equity.net_income_for_year", "balance_sheet.equity.reserves",
    "balance_sheet.equity.total_equity",
}
MUST_BE_POSITIVE = [p for p in LINE_ITEMS if p not in MAY_BE_NEGATIVE]


# Outils

def run(document):
    """Appelle la fonction testée (import ici : chaque test échoue seul tant qu'elle manque)."""
    from extraction.validation import validate

    return validate(document)


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def complete():
    return load(COMPLETE_FILE)


@pytest.fixture
def partial():
    return load(PARTIAL_FILE)


def node(document, path):
    for key in path.split("."):
        document = document[key]
    return document


def set_amount(document, path, period, value):
    """Remplace un montant reported (la source d'origine est gardée)."""
    node(document, path)[period]["value"] = value


def make_missing(document, path, period):
    node(document, path)[period] = {"status": "missing", "value": None, "source": None,
                                    "reason": "Ligne illisible (test)."}


def make_ambiguous(document, path, period, values):
    label = path.rsplit(".", 1)[-1]
    node(document, path)[period] = {
        "status": "ambiguous", "value": None, "source": None,
        "reason": "Deux lignes possibles (test).",
        "candidates": [{"value": v, "source": {"page": 1, "label": f"{label} {i}"}}
                       for i, v in enumerate(values)],
    }


def summary(anomalies):
    """(code, severity, field, period, check), pour comparer sans le message."""
    return Counter((a["code"], a["severity"], a["field"], a["period"], a["check"]) for a in anomalies)


def of_code(anomalies, code):
    return [a for a in anomalies if a["code"] == code]


def assert_well_formed(anomalies):
    assert isinstance(anomalies, list)
    for a in anomalies:
        assert isinstance(a, dict)
        assert set(a) == KEYS
        assert a["code"] in CODES
        assert a["severity"] in SEVERITIES
        expected = CODES[a["code"]]
        if expected is not None:
            assert a["severity"] == expected, a
        assert a["period"] in (*PERIODS, None)
        assert a["field"] is None or (isinstance(a["field"], str) and a["field"])
        assert isinstance(a["message"], str) and a["message"].strip()
        if a["code"] in IDENTITY_CODES:
            assert a["check"] in CHECKS
            assert a["field"] == CHECKS[a["check"]]
            assert a["period"] in PERIODS
        else:
            assert a["check"] is None


def mismatch(check, period, severity="error"):
    return ("IDENTITY_MISMATCH", severity, CHECKS[check], period, check)


def unverifiable(check, period):
    return ("IDENTITY_UNVERIFIABLE", "info", CHECKS[check], period, check)


# 1. Les deux fixtures

def test_complete_fixture_has_no_anomaly(complete):
    assert run(complete) == []


def test_partial_fixture_gives_exactly_the_expected_anomalies(partial):
    anomalies = run(partial)
    assert_well_formed(anomalies)
    assert summary(anomalies) == Counter([
        ("UNIT_MULTIPLIER_NOT_REPORTED", "warning", "document.unit_multiplier", None, None),
        unverifiable("total_current_assets", "n_minus_1"),  # other_receivables N-1 missing
        unverifiable("total_liabilities", "n"),  # bank_loans N ambiguous
        unverifiable("total_operating_expenses", "n"),  # depreciation N missing
        unverifiable("net_income", "n_minus_1"),  # income_tax N-1 ambiguous
    ])


def test_partial_fixture_cents_do_not_give_a_false_mismatch(partial):
    """financial_income N = 1000.75 : 1000.75 - 28000 = -26999.25, imprimé -27000."""
    anomalies = run(partial)
    assert not [a for a in anomalies if a["check"] == "financial_result"]


def test_unverifiable_message_names_the_blocking_field(partial):
    anomalies = run(partial)
    by_check = {(a["check"], a["period"]): a for a in of_code(anomalies, "IDENTITY_UNVERIFIABLE")}
    assert "other_receivables" in by_check[("total_current_assets", "n_minus_1")]["message"]
    assert "bank_loans" in by_check[("total_liabilities", "n")]["message"]
    assert "depreciation" in by_check[("total_operating_expenses", "n")]["message"]
    assert "income_tax" in by_check[("net_income", "n_minus_1")]["message"]


# 2. Identités : un écart, au bon contrôle et au bon exercice

@pytest.mark.parametrize("period", PERIODS)
def test_shifted_term_gives_one_mismatch_on_that_check_and_year(complete, period):
    set_amount(complete, "balance_sheet.assets.cash", period,
               node(complete, "balance_sheet.assets.cash")[period]["value"] + 100)
    anomalies = run(complete)
    assert_well_formed(anomalies)
    assert summary(anomalies) == Counter([mismatch("total_current_assets", period)])


@pytest.mark.parametrize(("path", "checks"), [
    ("balance_sheet.assets.intangible_assets", ["total_fixed_assets"]),
    ("balance_sheet.assets.total_fixed_assets", ["total_fixed_assets", "total_assets"]),
    ("balance_sheet.assets.total_assets", ["total_assets", "assets_equal_liabilities"]),
    ("balance_sheet.equity.share_capital", ["total_equity"]),
    ("balance_sheet.liabilities.trade_payables", ["total_liabilities"]),
    ("income_statement.revenue", ["total_operating_income"]),
    ("income_statement.personnel_costs", ["total_operating_expenses"]),
    ("income_statement.financial_expenses", ["financial_result"]),
    ("income_statement.operating_income", ["operating_income", "income_before_tax"]),
])
def test_each_identity_is_checked(complete, path, checks):
    set_amount(complete, path, "n", node(complete, path)["n"]["value"] + 1000)
    anomalies = run(complete)
    assert_well_formed(anomalies)
    assert summary(anomalies) == Counter(mismatch(c, "n") for c in checks)


def test_net_income_mismatch_is_a_warning_mentioning_exceptional_items(complete):
    """Contrôle 13 : un résultat exceptionnel ou une participation, hors CTR-01, peut l'expliquer."""
    set_amount(complete, "income_statement.income_tax", "n", 22000)
    anomalies = run(complete)
    assert_well_formed(anomalies)
    assert summary(anomalies) == Counter([mismatch("net_income", "n", severity="warning")])
    message = anomalies[0]["message"].lower()
    assert "exceptionnel" in message
    assert "participation" in message


def test_balance_sheet_net_income_differs_from_income_statement(complete):
    """Contrôle 14 seul : le compte de résultat reste cohérent (89 600 - 22 300 = 67 300)."""
    set_amount(complete, "income_statement.income_tax", "n", 22300)
    set_amount(complete, "income_statement.net_income", "n", 67300)
    anomalies = run(complete)
    assert_well_formed(anomalies)
    assert summary(anomalies) == Counter([mismatch("net_income_matches_balance_sheet", "n")])


def test_assets_differ_from_liabilities(complete):
    """Contrôle 7 seul : le total passif suit capitaux propres + dettes, l'actif non."""
    for path in ("balance_sheet.liabilities.other_liabilities",
                 "balance_sheet.liabilities.total_liabilities",
                 "balance_sheet.total_equity_and_liabilities"):
        set_amount(complete, path, "n", node(complete, path)["n"]["value"] + 5000)
    anomalies = run(complete)
    assert_well_formed(anomalies)
    assert summary(anomalies) == Counter([mismatch("assets_equal_liabilities", "n")])


# 3. Tolérance : 0,5 × nombre de montants imprimés, en unité imprimée

@pytest.mark.parametrize(("path", "shift", "check"), [
    # contrôle 7 : 2 montants -> 1
    ("balance_sheet.total_equity_and_liabilities", 1, None),
    ("balance_sheet.total_equity_and_liabilities", 1.01, "assets_equal_liabilities"),
    # contrôle 11 : 3 montants -> 1,5
    ("income_statement.financial_income", 1.5, None),
    ("income_statement.financial_income", 1.6, "financial_result"),
    # contrôle 5 : 6 montants -> 3
    ("balance_sheet.liabilities.other_liabilities", 3, None),
    ("balance_sheet.liabilities.other_liabilities", -3, None),
    ("balance_sheet.liabilities.other_liabilities", 3.01, "total_liabilities"),
])
def test_rounding_tolerance_bounds(complete, path, shift, check):
    set_amount(complete, path, "n", node(complete, path)["n"]["value"] + shift)
    anomalies = run(complete)
    assert_well_formed(anomalies)
    expected = Counter([mismatch(check, "n")]) if check else Counter()
    assert summary(anomalies) == expected


def test_cents_within_tolerance_on_the_complete_fixture(complete):
    set_amount(complete, "income_statement.financial_income", "n", 1000.75)
    assert run(complete) == []


def test_tolerance_does_not_depend_on_the_unit_multiplier(complete):
    """En milliers, 2 unités imprimées restent dans la tolérance du contrôle 2 (2,5)."""
    complete["document"]["unit_multiplier"]["value"] = 1000
    set_amount(complete, "balance_sheet.assets.cash", "n", 12002)
    assert run(complete) == []


# 4. Missing / ambiguous : jamais 0, jamais un candidat

def test_missing_term_is_not_replaced_by_zero(complete):
    """Avec cash N = 0, l'actif circulant serait faux : le contrôle doit être non vérifiable."""
    make_missing(complete, "balance_sheet.assets.cash", "n")
    anomalies = run(complete)
    assert_well_formed(anomalies)
    assert summary(anomalies) == Counter([unverifiable("total_current_assets", "n")])
    assert not of_code(anomalies, "IDENTITY_MISMATCH")


def test_ambiguous_term_is_not_replaced_by_a_matching_candidate(complete):
    make_ambiguous(complete, "balance_sheet.assets.cash", "n", [12000, 99999])
    anomalies = run(complete)
    assert_well_formed(anomalies)
    assert summary(anomalies) == Counter([unverifiable("total_current_assets", "n")])


def test_missing_total_makes_every_check_using_it_unverifiable(complete):
    make_missing(complete, "balance_sheet.assets.total_current_assets", "n")
    anomalies = run(complete)
    assert_well_formed(anomalies)
    assert summary(anomalies) == Counter([unverifiable("total_current_assets", "n"),
                                          unverifiable("total_assets", "n")])


def test_missing_value_does_not_hide_a_mismatch_of_the_other_year(complete):
    make_missing(complete, "balance_sheet.assets.cash", "n")
    set_amount(complete, "balance_sheet.assets.cash", "n_minus_1", 210000)
    anomalies = run(complete)
    assert summary(anomalies) == Counter([unverifiable("total_current_assets", "n"),
                                          mismatch("total_current_assets", "n_minus_1")])


# 5. Signes (règle 4)

@pytest.mark.parametrize("path", MUST_BE_POSITIVE)
def test_negative_amount_is_an_anomaly(complete, path):
    set_amount(complete, path, "n", -1)
    anomalies = run(complete)
    assert_well_formed(anomalies)
    negatives = of_code(anomalies, "NEGATIVE_AMOUNT")
    assert summary(negatives) == Counter([("NEGATIVE_AMOUNT", "error", path, "n", None)])


def test_negative_amount_of_previous_year(complete):
    set_amount(complete, "balance_sheet.assets.inventories", "n_minus_1", -380000)
    negatives = of_code(run(complete), "NEGATIVE_AMOUNT")
    assert summary(negatives) == Counter(
        [("NEGATIVE_AMOUNT", "error", "balance_sheet.assets.inventories", "n_minus_1", None)])


@pytest.mark.parametrize("path", sorted(MAY_BE_NEGATIVE))
def test_results_reserves_and_equity_may_be_negative(complete, path):
    set_amount(complete, path, "n", -12345)
    anomalies = run(complete)
    assert_well_formed(anomalies)
    assert of_code(anomalies, "NEGATIVE_AMOUNT") == []


def test_zero_is_not_negative(complete):
    assert node(complete, "balance_sheet.liabilities.bank_overdrafts")["n_minus_1"]["value"] == 0
    set_amount(complete, "balance_sheet.liabilities.bank_overdrafts", "n_minus_1", -0.0)
    assert run(complete) == []


def test_negative_candidate_of_an_ambiguous_value_is_not_checked(partial):
    """Choisir un candidat revient à l'extraction : seuls les montants reported sont contrôlés."""
    make_ambiguous(partial, "balance_sheet.liabilities.bank_loans", "n", [-150000, 394500])
    assert of_code(run(partial), "NEGATIVE_AMOUNT") == []


# 6. Montants non finis (acceptés par le schéma et par json.loads)

@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_non_finite_amount_is_an_anomaly_and_blocks_the_check(complete, value):
    set_amount(complete, "balance_sheet.assets.cash", "n", value)
    anomalies = run(complete)
    assert_well_formed(anomalies)
    assert not of_code(anomalies, "SCHEMA_INVALID")
    assert ("NON_FINITE_AMOUNT", "error", "balance_sheet.assets.cash", "n", None) in summary(anomalies)
    assert unverifiable("total_current_assets", "n") in summary(anomalies)
    assert not of_code(anomalies, "IDENTITY_MISMATCH")
    assert not of_code(anomalies, "NEGATIVE_AMOUNT")


# 7. Unité et N-1

@pytest.mark.parametrize("status", ["missing", "ambiguous"])
def test_unit_multiplier_not_reported_is_a_warning(complete, status):
    if status == "missing":
        complete["document"]["unit_multiplier"] = {
            "status": "missing", "value": None, "source": None, "reason": "Unité non indiquée."}
    else:
        complete["document"]["unit_multiplier"] = {
            "status": "ambiguous", "value": None, "source": None, "reason": "Deux unités.",
            "candidates": [{"value": 1, "source": {"page": 1, "label": "en euros"}},
                           {"value": 1000, "source": {"page": 2, "label": "en milliers d'euros"}}]}
    anomalies = run(complete)
    assert_well_formed(anomalies)
    assert summary(anomalies) == Counter(
        [("UNIT_MULTIPLIER_NOT_REPORTED", "warning", "document.unit_multiplier", None, None)])


def test_identities_are_still_checked_without_a_reported_unit(complete):
    complete["document"]["unit_multiplier"] = {
        "status": "missing", "value": None, "source": None, "reason": "Unité non indiquée."}
    set_amount(complete, "balance_sheet.assets.cash", "n", 12100)
    assert mismatch("total_current_assets", "n") in summary(run(complete))


def test_all_previous_year_amounts_missing_gives_one_warning(complete):
    for path in LINE_ITEMS:
        make_missing(complete, path, "n_minus_1")
    anomalies = run(complete)
    assert_well_formed(anomalies)
    assert summary(anomalies) == Counter([("N_MINUS_1_ABSENT", "warning", None, "n_minus_1", None)])


def test_one_previous_year_amount_left_is_not_an_absent_year(complete):
    for path in LINE_ITEMS:
        if path != "balance_sheet.assets.cash":
            make_missing(complete, path, "n_minus_1")
    anomalies = run(complete)
    assert_well_formed(anomalies)
    assert not of_code(anomalies, "N_MINUS_1_ABSENT")
    assert unverifiable("total_current_assets", "n_minus_1") in summary(anomalies)


def test_missing_previous_year_date_alone_is_not_an_absent_year(complete):
    complete["document"]["fiscal_years"]["n_minus_1"] = {
        "status": "missing", "value": None, "source": None, "reason": "Date non imprimée."}
    assert run(complete) == []


# 8. Document invalide : anomalies SCHEMA_INVALID, jamais d'exception

def _misspelt_key(doc):
    doc["balance_sheet"]["assets"]["cash_and_equivalents"] = doc["balance_sheet"]["assets"].pop("cash")


def _missing_section(doc):
    del doc["income_statement"]


def _amount_as_string(doc):
    doc["balance_sheet"]["assets"]["cash"]["n"]["value"] = "12000"


def _reported_without_source(doc):
    del doc["balance_sheet"]["assets"]["other_receivables"]["n"]["source"]


def _extra_key(doc):
    doc["comment"] = "ajouté"


def _boolean_amount(doc):
    doc["income_statement"]["revenue"]["n"]["value"] = True


@pytest.mark.parametrize("corrupt", [_misspelt_key, _missing_section, _amount_as_string,
                                     _reported_without_source, _extra_key, _boolean_amount])
def test_schema_violation_gives_only_schema_anomalies(complete, corrupt):
    corrupt(complete)
    anomalies = run(complete)
    assert_well_formed(anomalies)
    assert anomalies
    assert {a["code"] for a in anomalies} == {"SCHEMA_INVALID"}


def test_schema_anomaly_points_at_the_field_and_year(complete):
    _amount_as_string(complete)
    anomalies = run(complete)
    assert ("balance_sheet.assets.cash", "n") in {(a["field"], a["period"]) for a in anomalies}


@pytest.mark.parametrize("document", [None, [], "bilan", 42, {}, {"schema_version": "1.0.0"}])
def test_non_document_input_does_not_raise(document):
    anomalies = run(document)
    assert_well_formed(anomalies)
    assert anomalies
    assert {a["code"] for a in anomalies} == {"SCHEMA_INVALID"}


# 9. L'entrée n'est jamais modifiée

def _shifted(doc):
    set_amount(doc, "balance_sheet.assets.cash", "n", 99999)


def _negative(doc):
    set_amount(doc, "balance_sheet.assets.inventories", "n", -1)


def _all_n_minus_1_missing(doc):
    for path in LINE_ITEMS:
        make_missing(doc, path, "n_minus_1")


@pytest.mark.parametrize("prepare", [None, _shifted, _negative, _all_n_minus_1_missing,
                                     _misspelt_key, _amount_as_string])
@pytest.mark.parametrize("fixture_file", [COMPLETE_FILE, PARTIAL_FILE])
def test_input_is_never_modified(fixture_file, prepare):
    document = load(fixture_file)
    if prepare is not None:
        prepare(document)
    before = copy.deepcopy(document)
    run(document)
    assert document == before


def test_result_is_a_new_list_and_deterministic(partial):
    first, second = run(partial), run(partial)
    assert first == second
    assert first is not second
