"""DAT-04 : bibliothèque d'indicateurs financiers (backend/indicators/), en Python pur.

Toutes les formules vivent dans du code testé qu'aucun modèle ne peut altérer. Entrée : un bilan
normalisé CTR-01 (docs/schemas/balance_sheet.schema.json). Sortie : un IndicatorResult par
indicateur et par période, dont les identifiants, unités et arrondis sont ceux de CTR-02.

Règles vérifiées ici, dans l'ordre où le code les applique :
1. unit_multiplier non « reported » : aucun indicateur n'est calculé (règle 2 de CTR-01) ;
2. devise non « reported » : seul l'indicateur monétaire est bloqué ;
3. champ requis missing ou ambiguous : « not computable: missing X », jamais un nombre, jamais
   un candidat ;
4. valeur négative interdite hors résultats, reserves et total_equity (règle 4 de CTR-01) ;
5. dénominateur nul : « division by zero » ; fonds propres négatifs pour le ratio de dette :
   « not meaningful » ;
6. arrondi à 2 décimales, demi vers le haut (loin de zéro).

Le module n'importe aucun LLM ni aucun autre module du projet (liste blanche vérifiée par AST).
"""

import ast
import copy
import json
import re
from pathlib import Path

import pytest
from indicators import REGISTRY, compute, compute_all

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_DIR = ROOT / "backend" / "indicators"
CTR01_SCHEMA_FILE = ROOT / "docs" / "schemas" / "balance_sheet.schema.json"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
COMPLETE_FILE = FIXTURES / "balance_sheet_complete.json"
PARTIAL_FILE = FIXTURES / "balance_sheet_partial.json"
ANALYSIS_FILE = FIXTURES / "analysis_v2.json"

INDICATOR_ID = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z0-9_]+)+$")
UNITS = {"percent", "ratio", "days", "currency"}
PERIODS = ("n", "n_minus_1")
ALLOWED_IMPORTS = {"__future__", "dataclasses", "decimal", "typing", "indicators"}

# Recopiée de test_analysis_contract_v2.py (on n'importe pas un module de test)
PAYMENT_WORDS = re.compile(
    r"\b(pai\w*|pay\w*|r[èe]gl\w*|retard\w*|d[ée]lais?\s+(?:de\s+paiement|clients?))\b", re.IGNORECASE)
# Pour les dettes fournisseurs, « payables » est le nom de la ligne : on vise le comportement
SUPPLIER_PAYMENT_WORDS = re.compile(
    r"\b(paiements?|payments?|paid|pay|paie\w*|r[èe]gl\w*|retard\w*|d[ée]lais?\s+(?:de\s+)?"
    r"(?:paiement|r[èe]glement|fournisseurs?)|DPO|DSO)\b", re.IGNORECASE)

REVENUE = "income_statement.revenue"
COGS = "income_statement.cost_of_goods_sold"
EXTERNAL = "income_statement.external_charges"
OPERATING_INCOME = "income_statement.operating_income"
NET_INCOME = "income_statement.net_income"
CURRENT_ASSETS = "balance_sheet.assets.total_current_assets"
FIXED_ASSETS = "balance_sheet.assets.total_fixed_assets"
TOTAL_ASSETS = "balance_sheet.assets.total_assets"
INVENTORIES = "balance_sheet.assets.inventories"
RECEIVABLES = "balance_sheet.assets.trade_receivables"
EQUITY = "balance_sheet.equity.total_equity"
BANK_LOANS = "balance_sheet.liabilities.bank_loans"
OVERDRAFTS = "balance_sheet.liabilities.bank_overdrafts"
PAYABLES = "balance_sheet.liabilities.trade_payables"
TAX_SOCIAL = "balance_sheet.liabilities.tax_and_social_liabilities"
OTHER_LIABILITIES = "balance_sheet.liabilities.other_liabilities"
TOTAL_LIABILITIES = "balance_sheet.liabilities.total_liabilities"
SHORT_TERM = (OVERDRAFTS, PAYABLES, TAX_SOCIAL, OTHER_LIABILITIES)

GROWTH = "growth.revenue_yoy_pct"
GROSS_MARGIN = "profitability.gross_margin_pct"
OPERATING_MARGIN = "profitability.operating_margin_pct"
NET_MARGIN = "profitability.net_margin_pct"
CURRENT_RATIO = "liquidity.current_ratio"
QUICK_RATIO = "liquidity.quick_ratio"
WORKING_CAPITAL = "liquidity.working_capital"
DEBT_TO_EQUITY = "solvency.financial_debt_to_equity"
EQUITY_RATIO = "solvency.equity_ratio_pct"
RECEIVABLES_DAYS = "efficiency.receivables_days"
PAYABLES_DAYS = "efficiency.payables_days"
INVENTORY_DAYS = "efficiency.inventory_days"
BENCHMARK_GAP = "benchmark.receivables_days_gap_vs_sector_median"

# indicator_id -> (unité, champs requis dans l'ordre de la formule, valeur N, valeur N-1)
# Valeurs de balance_sheet_complete.json (unit_multiplier 1, EUR) ; None : non calculable
EXPECTED = {
    GROWTH: ("percent", (REVENUE,), 19.05, None),
    GROSS_MARGIN: ("percent", (REVENUE, COGS), 27.13, 34.01),
    OPERATING_MARGIN: ("percent", (OPERATING_INCOME, REVENUE), 2.33, 7.69),
    NET_MARGIN: ("percent", (NET_INCOME, REVENUE), 1.34, 5.57),
    CURRENT_RATIO: ("ratio", (CURRENT_ASSETS, *SHORT_TERM), 1.50, 2.08),
    QUICK_RATIO: ("ratio", (CURRENT_ASSETS, INVENTORIES, *SHORT_TERM), 1.10, 1.39),
    WORKING_CAPITAL: ("currency", (EQUITY, BANK_LOANS, FIXED_ASSETS), 521200.0, 594000.0),
    DEBT_TO_EQUITY: ("ratio", (BANK_LOANS, OVERDRAFTS, EQUITY), 0.58, 0.28),
    EQUITY_RATIO: ("percent", (EQUITY, TOTAL_ASSETS), 36.53, 48.81),
    RECEIVABLES_DAYS: ("days", (RECEIVABLES, REVENUE), 79.06, 45.87),
    PAYABLES_DAYS: ("days", (PAYABLES, COGS, EXTERNAL), 53.44, 42.71),
    INVENTORY_DAYS: ("days", (INVENTORIES, COGS), 42.08, 50.05),
}

# Règle 4 de CTR-01 (docs/schemas/balance_sheet.md) : seules ces lignes peuvent être négatives
NEGATIVE_ALLOWED = {
    "income_statement.operating_income", "income_statement.financial_result",
    "income_statement.income_before_tax", NET_INCOME, "balance_sheet.equity.net_income_for_year",
    "balance_sheet.equity.reserves", EQUITY,
}

# Candidats de bank_loans N dans balance_sheet_partial.json : aucun ne doit apparaître
AMBIGUOUS_CANDIDATES = ("150000", "394500")


# 1. Outils

def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def complete():
    return load(COMPLETE_FILE)


@pytest.fixture
def partial():
    return load(PARTIAL_FILE)


@pytest.fixture
def analysis():
    return load(ANALYSIS_FILE)


def item(balance_sheet, path):
    node = balance_sheet
    for key in path.split("."):
        node = node[key]
    return node


def amount(balance_sheet, path, period):
    value = item(balance_sheet, path)[period]
    assert value["status"] == "reported", (path, period)
    return value["value"]


def set_value(balance_sheet, path, period, value):
    entry = item(balance_sheet, path)[period]
    source = entry["source"] or {"page": 1, "label": "Ligne de test"}
    item(balance_sheet, path)[period] = {"status": "reported", "value": value, "source": source}


def set_missing(balance_sheet, path, period):
    item(balance_sheet, path)[period] = {
        "status": "missing", "value": None, "source": None, "reason": "Absent (test)."}


def set_ambiguous(balance_sheet, path, period):
    item(balance_sheet, path)[period] = {
        "status": "ambiguous", "value": None, "source": None, "reason": "Deux lignes (test).",
        "candidates": [{"value": 111111, "source": {"page": 1, "label": "Ligne A"}},
                       {"value": 222222, "source": {"page": 1, "label": "Ligne B"}}]}


def set_document(balance_sheet, name, status, value=None):
    if status == "reported":
        entry = {"status": "reported", "value": value, "source": {"page": 1, "label": "Montants en euros"}}
    elif status == "missing":
        entry = {"status": "missing", "value": None, "source": None, "reason": "Absent (test)."}
    else:
        entry = {"status": "ambiguous", "value": None, "source": None, "reason": "Deux lectures (test).",
                 "candidates": [{"value": value, "source": {"page": 1, "label": "A"}},
                                {"value": value, "source": {"page": 1, "label": "B"}}]}
    balance_sheet["document"][name] = entry


def required_pairs(indicator_id, period):
    """Couples (champ, période) qu'un indicateur lit pour une période."""
    fields = EXPECTED[indicator_id][1]
    if indicator_id == GROWTH:
        return [(REVENUE, "n"), (REVENUE, "n_minus_1")]
    return [(field, period) for field in fields]


def ctr01_paths():
    """Chemins des lignes financières (line_item) du schéma CTR-01, dans l'ordre du schéma."""
    paths = []

    def walk(node, prefix):
        for name, sub in node.get("properties", {}).items():
            path = f"{prefix}.{name}" if prefix else name
            if sub.get("$ref") == "#/$defs/line_item":
                paths.append(path)
            elif sub.get("type") == "object":
                walk(sub, path)

    walk(load(CTR01_SCHEMA_FILE), "")
    return paths


def assert_computed(result, number, unit):
    assert result.status == "computed", result.reason
    assert result.value == {"number": number, "unit": unit}
    assert result.reason is None
    assert list(result.fields) == []


def assert_not_computable(result, *fragments):
    assert result.status == "not_computable"
    assert result.value is None
    assert list(result.inputs) == []
    assert result.reason.startswith("not computable:"), result.reason
    for fragment in fragments:
        assert fragment in result.reason, (fragment, result.reason)


def computable_cases():
    cases = []
    for indicator_id, (_unit, _fields, n_value, n1_value) in EXPECTED.items():
        cases.append((indicator_id, "n", n_value))
        if n1_value is not None:
            cases.append((indicator_id, "n_minus_1", n1_value))
    return cases


def field_cases():
    """(indicateur, période, champ, période du champ) pour chaque entrée requise."""
    cases = []
    for indicator_id in EXPECTED:
        periods = ("n",) if indicator_id == GROWTH else PERIODS
        for period in periods:
            for field, field_period in required_pairs(indicator_id, period):
                cases.append((indicator_id, period, field, field_period))
    return cases


# 2. Registre

def test_registry_has_exactly_the_twelve_indicators():
    assert set(REGISTRY) == set(EXPECTED)
    assert BENCHMARK_GAP not in REGISTRY


@pytest.mark.parametrize("indicator_id", list(EXPECTED))
def test_registry_entry_is_complete(indicator_id):
    indicator = REGISTRY[indicator_id]
    unit, fields, _n, _n1 = EXPECTED[indicator_id]
    assert indicator.indicator_id == indicator_id
    assert INDICATOR_ID.match(indicator_id)
    assert indicator.unit == unit and indicator.unit in UNITS
    assert tuple(indicator.required_fields) == fields
    assert indicator.name_fr.strip() and indicator.name_en.strip()
    assert indicator.formula_latex.strip() and "$" not in indicator.formula_latex
    assert all(isinstance(text, str) and text.strip() for text in indicator.assumptions)
    assert callable(indicator.compute)


def test_required_fields_are_ctr01_line_items():
    paths = set(ctr01_paths())
    for indicator in REGISTRY.values():
        assert set(indicator.required_fields) <= paths, indicator.indicator_id


def test_names_are_unique():
    assert len({i.name_fr for i in REGISTRY.values()}) == len(REGISTRY)
    assert len({i.name_en for i in REGISTRY.values()}) == len(REGISTRY)


# 3. Valeurs connues (balance_sheet_complete.json)

@pytest.mark.parametrize("indicator_id,period,number", computable_cases())
def test_known_values(complete, indicator_id, period, number):
    unit = EXPECTED[indicator_id][0]
    result = compute(indicator_id, complete, period)
    assert result.indicator_id == indicator_id and result.period == period
    assert_computed(result, number, "EUR" if unit == "currency" else unit)
    assert result.formula_latex == REGISTRY[indicator_id].formula_latex
    assert list(result.assumptions) == list(REGISTRY[indicator_id].assumptions)


@pytest.mark.parametrize("indicator_id,period,number", computable_cases())
def test_inputs_are_the_reported_ctr01_values_with_their_source(complete, indicator_id, period, number):
    result = compute(indicator_id, complete, period)
    expected = []
    for field, field_period in required_pairs(indicator_id, period):
        entry = item(complete, field)[field_period]
        expected.append({
            "field": field, "period": field_period, "value": entry["value"],
            "source": {"type": "balance_sheet", "document": complete["document"]["source_file"],
                       "page": entry["source"]["page"], "label": entry["source"]["label"],
                       "fictitious": False}})
    assert list(result.inputs) == expected


def test_growth_has_no_previous_year_for_n_minus_1(complete):
    assert_not_computable(compute(GROWTH, complete, "n_minus_1"))


def test_compute_all_matches_compute(complete):
    for period in PERIODS:
        results = compute_all(complete, period)
        assert list(results) == list(REGISTRY)
        for indicator_id, result in results.items():
            assert result == compute(indicator_id, complete, period)


def test_short_term_liabilities_are_total_liabilities_minus_bank_loans(complete):
    """Dettes CT = découverts + fournisseurs + fiscales et sociales + autres = total − emprunts."""
    for period in PERIODS:
        components = sum(amount(complete, path, period) for path in SHORT_TERM)
        rest = amount(complete, TOTAL_LIABILITIES, period) - amount(complete, BANK_LOANS, period)
        assert components == rest, period
        ratio = amount(complete, CURRENT_ASSETS, period) / rest
        assert compute(CURRENT_RATIO, complete, period).value["number"] == round(ratio, 2)


# 4. Concordance avec analysis_v2.json (CTR-02)

def test_values_match_the_ctr02_fixture(complete, analysis):
    matched = set()
    for finding in analysis["findings"]:
        if finding["origin"] != "computed" or finding["indicator_id"] not in REGISTRY:
            continue
        result = compute(finding["indicator_id"], complete, "n")
        assert result.value == finding["value"], finding["id"]
        assert result.formula_latex == finding["formula_latex"], finding["id"]
        assert list(result.assumptions) == finding["assumptions"], finding["id"]
        # F5 porte aussi les entrées N-1 de son texte : on garde celles du calcul de N
        used = required_pairs(finding["indicator_id"], "n")
        expected = [i for i in finding["inputs"] if (i["field"], i["period"]) in used]
        assert list(result.inputs) == expected, finding["id"]
        matched.add(finding["indicator_id"])
    assert matched == {GROWTH, NET_MARGIN, RECEIVABLES_DAYS}


# 5. Données manquantes ou ambiguës

@pytest.mark.parametrize("indicator_id,period,field,field_period", field_cases())
def test_missing_input_is_never_a_number(complete, indicator_id, period, field, field_period):
    set_missing(complete, field, field_period)
    result = compute(indicator_id, complete, period)
    assert_not_computable(result, f"missing {field} ({field_period})")
    assert list(result.fields) == [field]


@pytest.mark.parametrize("indicator_id,period,field,field_period", field_cases())
def test_ambiguous_input_is_never_a_candidate(complete, indicator_id, period, field, field_period):
    set_ambiguous(complete, field, field_period)
    result = compute(indicator_id, complete, period)
    assert_not_computable(result, f"ambiguous {field} ({field_period})")
    assert list(result.fields) == [field]
    assert "111111" not in result.reason and "222222" not in result.reason


def test_every_blocking_field_is_listed_once_in_schema_order(complete):
    set_missing(complete, REVENUE, "n")
    set_ambiguous(complete, RECEIVABLES, "n")
    result = compute(RECEIVABLES_DAYS, complete, "n")
    assert_not_computable(result, f"missing {REVENUE} (n)", f"ambiguous {RECEIVABLES} (n)")
    assert list(result.fields) == [RECEIVABLES, REVENUE]

    set_missing(complete, REVENUE, "n_minus_1")
    result = compute(GROWTH, complete, "n")
    assert_not_computable(result, f"{REVENUE} (n)", f"{REVENUE} (n_minus_1)")
    assert list(result.fields) == [REVENUE]


@pytest.mark.parametrize("status", ["missing", "ambiguous"])
def test_unit_multiplier_not_reported_blocks_every_indicator(complete, status):
    set_document(complete, "unit_multiplier", status, 1000)
    for period in PERIODS:
        for result in compute_all(complete, period).values():
            assert_not_computable(result, "unit_multiplier")
            assert list(result.fields) == []


def test_partial_fixture_as_is_computes_nothing(partial):
    assert partial["document"]["unit_multiplier"]["status"] == "ambiguous"
    for period in PERIODS:
        for result in compute_all(partial, period).values():
            assert_not_computable(result, "unit_multiplier")


def test_unit_multiplier_is_checked_before_the_fields(complete):
    set_document(complete, "unit_multiplier", "missing")
    set_missing(complete, REVENUE, "n")
    assert_not_computable(compute(NET_MARGIN, complete, "n"), "unit_multiplier")


def test_partial_fixture_with_a_reported_unit(partial):
    set_document(partial, "unit_multiplier", "reported", 1)
    for indicator_id in (WORKING_CAPITAL, DEBT_TO_EQUITY):
        result = compute(indicator_id, partial, "n")
        assert_not_computable(result, f"ambiguous {BANK_LOANS} (n)")
        assert list(result.fields) == [BANK_LOANS]
        assert not any(candidate in result.reason for candidate in AMBIGUOUS_CANDIDATES)
    # Les dettes CT ne contiennent pas les emprunts : la liquidité reste calculable
    assert_computed(compute(CURRENT_RATIO, partial, "n"), 1.50, "ratio")
    assert_computed(compute(WORKING_CAPITAL, partial, "n_minus_1"), 594000.0, "EUR")
    assert_computed(compute(DEBT_TO_EQUITY, partial, "n_minus_1"), 0.28, "ratio")


# 6. Unité et devise

def test_multiplier_scales_only_the_monetary_indicator(complete):
    set_document(complete, "unit_multiplier", "reported", 1000)
    for indicator_id, period, number in computable_cases():
        result = compute(indicator_id, complete, period)
        if indicator_id == WORKING_CAPITAL:
            assert_computed(result, number * 1000, "EUR")
        else:
            assert_computed(result, number, EXPECTED[indicator_id][0])
    # Les entrées restent telles qu'imprimées
    inputs = compute(WORKING_CAPITAL, complete, "n").inputs
    assert [i["value"] for i in inputs] == [681200, 150000, 310000]


@pytest.mark.parametrize("status", ["missing", "ambiguous"])
def test_currency_not_reported_blocks_only_the_monetary_indicator(complete, status):
    set_document(complete, "currency", status, "EUR")
    for indicator_id, result in compute_all(complete, "n").items():
        if indicator_id == WORKING_CAPITAL:
            assert_not_computable(result, "document.currency")
        else:
            assert result.status == "computed", indicator_id


def test_monetary_unit_is_the_document_currency(complete):
    set_document(complete, "currency", "reported", "USD")
    assert_computed(compute(WORKING_CAPITAL, complete, "n"), 521200.0, "USD")


# 7. Valeurs limites

def negative_cases():
    cases = []
    for indicator_id, period, field, field_period in field_cases():
        if field not in NEGATIVE_ALLOWED:
            cases.append((indicator_id, period, field, field_period))
    return cases


@pytest.mark.parametrize("indicator_id,period,field,field_period", negative_cases())
def test_negative_value_outside_results_and_equity_is_refused(
        complete, indicator_id, period, field, field_period):
    set_value(complete, field, field_period, -1)
    result = compute(indicator_id, complete, period)
    assert_not_computable(result, f"negative {field} ({field_period})")
    assert list(result.fields) == []


def test_negative_results_give_negative_margins(complete):
    set_value(complete, NET_INCOME, "n", -67200)
    set_value(complete, OPERATING_INCOME, "n", -116600)
    assert_computed(compute(NET_MARGIN, complete, "n"), -1.34, "percent")
    assert_computed(compute(OPERATING_MARGIN, complete, "n"), -2.33, "percent")


def test_negative_equity(complete):
    set_value(complete, EQUITY, "n", -100000)
    assert_not_computable(compute(DEBT_TO_EQUITY, complete, "n"), EQUITY, "not meaningful")
    assert_computed(compute(WORKING_CAPITAL, complete, "n"), -260000.0, "EUR")
    assert_computed(compute(EQUITY_RATIO, complete, "n"), -5.36, "percent")


def test_zero_equity(complete):
    set_value(complete, EQUITY, "n", 0)
    assert_not_computable(compute(DEBT_TO_EQUITY, complete, "n"), "division by zero")
    assert_computed(compute(WORKING_CAPITAL, complete, "n"), -160000.0, "EUR")
    assert_computed(compute(EQUITY_RATIO, complete, "n"), 0.0, "percent")


def test_zero_revenue(complete):
    set_value(complete, REVENUE, "n", 0)
    for indicator_id in (GROSS_MARGIN, OPERATING_MARGIN, NET_MARGIN, RECEIVABLES_DAYS):
        assert_not_computable(compute(indicator_id, complete, "n"), "division by zero")
    assert_computed(compute(GROWTH, complete, "n"), -100.0, "percent")


def test_zero_previous_revenue(complete):
    set_value(complete, REVENUE, "n_minus_1", 0)
    assert_not_computable(compute(GROWTH, complete, "n"), "division by zero")


def test_zero_short_term_liabilities(complete):
    for path in SHORT_TERM:
        set_value(complete, path, "n", 0)
    for indicator_id in (CURRENT_RATIO, QUICK_RATIO):
        assert_not_computable(compute(indicator_id, complete, "n"), "division by zero")


def test_zero_purchases(complete):
    set_value(complete, COGS, "n", 0)
    assert_not_computable(compute(INVENTORY_DAYS, complete, "n"), "division by zero")
    assert_computed(compute(GROSS_MARGIN, complete, "n"), 100.0, "percent")
    set_value(complete, EXTERNAL, "n", 0)
    assert_not_computable(compute(PAYABLES_DAYS, complete, "n"), "division by zero")


def test_zero_total_assets(complete):
    set_value(complete, TOTAL_ASSETS, "n", 0)
    assert_not_computable(compute(EQUITY_RATIO, complete, "n"), "division by zero")


@pytest.mark.parametrize("net_income,number", [(1, 0.13), (-1, -0.13)])
def test_rounding_is_half_up_away_from_zero(complete, net_income, number):
    """1 / 800 × 100 = 0,125 exactement : 0,13 (round() de Python donnerait 0,12)."""
    set_value(complete, NET_INCOME, "n", net_income)
    set_value(complete, REVENUE, "n", 800)
    assert_computed(compute(NET_MARGIN, complete, "n"), number, "percent")


def test_cents_are_accepted(complete):
    set_value(complete, NET_INCOME, "n", 67200.5)
    assert_computed(compute(NET_MARGIN, complete, "n"), 1.34, "percent")


def test_status_and_value_are_always_consistent(complete, partial):
    variants = [complete, partial]
    for mutate in (lambda b: set_value(b, REVENUE, "n", 0),
                   lambda b: set_value(b, EQUITY, "n", -1),
                   lambda b: set_missing(b, COGS, "n"),
                   lambda b: set_ambiguous(b, PAYABLES, "n_minus_1"),
                   lambda b: set_document(b, "currency", "missing")):
        variant = copy.deepcopy(complete)
        mutate(variant)
        variants.append(variant)
    for balance_sheet in variants:
        for period in PERIODS:
            for result in compute_all(balance_sheet, period).values():
                assert result.status in {"computed", "not_computable"}
                if result.status == "computed":
                    assert result.value is not None and result.reason is None
                    assert list(result.inputs) and not list(result.fields)
                else:
                    assert_not_computable(result)


# 8. Nommage et hypothèses

def test_receivables_days_is_named_as_an_aggregate():
    indicator = REGISTRY[RECEIVABLES_DAYS]
    assert indicator.name_fr == "Créances clients en jours de chiffre d'affaires"
    assert indicator.name_en == "Trade receivables in days of revenue"
    for text in (indicator.name_fr, indicator.name_en, *indicator.assumptions):
        assert not PAYMENT_WORDS.search(text), text
        assert "DSO" not in text, text


def test_payables_days_is_named_as_an_aggregate():
    indicator = REGISTRY[PAYABLES_DAYS]
    for text in (indicator.name_fr, indicator.name_en, *indicator.assumptions):
        assert not SUPPLIER_PAYMENT_WORDS.search(text), text


def test_debt_to_equity_names_say_financial():
    indicator = REGISTRY[DEBT_TO_EQUITY]
    assert "financière" in indicator.name_fr.lower()
    assert "financial" in indicator.name_en.lower()
    assert "trésorerie" in " ".join(indicator.assumptions)


def test_receivables_assumptions_are_those_of_the_ctr02_fixture(analysis):
    finding = next(f for f in analysis["findings"] if f["indicator_id"] == RECEIVABLES_DAYS)
    assert list(REGISTRY[RECEIVABLES_DAYS].assumptions) == finding["assumptions"]


def test_payables_assumptions_are_their_own():
    payables = list(REGISTRY[PAYABLES_DAYS].assumptions)
    assert not set(payables) & set(REGISTRY[RECEIVABLES_DAYS].assumptions)
    text = " ".join(payables)
    for fragment in ("TTC", "HT", "365", "clôture", "variation de stock", "achats facturés"):
        assert fragment in text, fragment


@pytest.mark.parametrize("indicator_id", [GROSS_MARGIN, PAYABLES_DAYS, INVENTORY_DAYS])
def test_consumed_purchases_are_not_invoiced_purchases(indicator_id):
    text = " ".join(REGISTRY[indicator_id].assumptions)
    assert "variation de stock" in text and "achats facturés" in text


@pytest.mark.parametrize("indicator_id", [CURRENT_RATIO, QUICK_RATIO, WORKING_CAPITAL])
def test_bank_loans_maturity_is_an_assumption(indicator_id):
    assert "plus d'un an" in " ".join(REGISTRY[indicator_id].assumptions)


# 9. Pureté et erreurs d'appel

def test_module_imports_no_llm_and_no_project_module():
    files = sorted(PACKAGE_DIR.glob("*.py"))
    assert PACKAGE_DIR / "__init__.py" in files
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                if node.level:  # import relatif, dans le paquet
                    continue
                names = [node.module]
            elif isinstance(node, ast.Call) and getattr(node.func, "id", None) == "__import__":
                pytest.fail(f"{path.name}: __import__ interdit")
            else:
                continue
            for name in names:
                assert name.split(".")[0] in ALLOWED_IMPORTS, f"{path.name}: import {name}"


def test_compute_does_not_modify_the_balance_sheet(complete):
    before = copy.deepcopy(complete)
    for period in PERIODS:
        compute_all(complete, period)
    assert complete == before


def test_unknown_indicator_is_a_programming_error(complete):
    with pytest.raises(ValueError):
        compute("growth.unknown_pct", complete, "n")


@pytest.mark.parametrize("period", ["n_minus_2", "N", ""])
def test_unknown_period_is_a_programming_error(complete, period):
    with pytest.raises(ValueError):
        compute(NET_MARGIN, complete, period)
