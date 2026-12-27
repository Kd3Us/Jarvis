"""CTR-01 : schéma normalisé du bilan (docs/schemas/balance_sheet.schema.json).

Une seule structure lue par tous les agents et écrans. Chaque valeur porte un statut :
- reported  : valeur + source {page, label}
- missing   : value null, source null, raison obligatoire
- ambiguous : value null, source null, raison + au moins 2 candidats sourcés

Fixtures : jarvis_tests/fixtures/balance_sheet_complete.json (exemple complet, entreprise fictive
Mirabel), balance_sheet_demo.json (= data/bilan.pdf, DAT-11) et balance_sheet_partial.json
(inventée : champs manquants et ambigus).
"""

import copy
import json
from pathlib import Path

import make_bilan_pdf
import pytest
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_FILE = ROOT / "docs" / "schemas" / "balance_sheet.schema.json"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
COMPLETE_FILE = FIXTURES / "balance_sheet_complete.json"
DEMO_FILE = FIXTURES / "balance_sheet_demo.json"
PARTIAL_FILE = FIXTURES / "balance_sheet_partial.json"

# 1. Correspondance lignes du PDF -> champs (même ordre que make_bilan_pdf)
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

# (chemin dans le JSON, lignes du générateur, page du PDF)
PDF_MAPPING = [
    (("balance_sheet", "assets"), ASSETS, make_bilan_pdf.ACTIF, 1),
    (("balance_sheet", "equity"), EQUITY, make_bilan_pdf.PASSIF[:4], 1),
    (("balance_sheet", "liabilities"), LIABILITIES, make_bilan_pdf.PASSIF[4:10], 1),
    (("income_statement",), INCOME, make_bilan_pdf.RESULTAT, 2),
]


# 2. Outils communs

def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def at(data, path):
    for key in path:
        data = data[key]
    return data


def line_items(data):
    """(nom lisible, élément {n, n_minus_1}) pour chaque ligne financière."""
    for path, names, _rows, _page in PDF_MAPPING:
        for name in names:
            yield ".".join((*path, name)), at(data, path)[name]
    yield "balance_sheet.total_equity_and_liabilities", data["balance_sheet"]["total_equity_and_liabilities"]


def all_values(data):
    """(nom lisible, valeur à statut) pour chaque valeur du document, métadonnées comprises."""
    doc = data["document"]
    for key in ("company_name", "siren", "currency", "unit_multiplier"):
        yield f"document.{key}", doc[key]
    for key in ("n", "n_minus_1"):
        yield f"document.fiscal_years.{key}", doc["fiscal_years"][key]
    for name, item in line_items(data):
        for key in ("n", "n_minus_1"):
            yield f"{name}.{key}", item[key]


def luhn_valid(digits):
    total = 0
    for index, char in enumerate(reversed(digits)):
        value = int(char) * (2 if index % 2 else 1)
        total += value - 9 if value > 9 else value
    return total % 10 == 0


@pytest.fixture(scope="module")
def validator():
    schema = load(SCHEMA_FILE)
    return Draft202012Validator(schema)


@pytest.fixture
def complete():
    return load(COMPLETE_FILE)


@pytest.fixture
def demo():
    return load(DEMO_FILE)


@pytest.fixture
def partial():
    return load(PARTIAL_FILE)


def assert_invalid(validator, data):
    errors = list(validator.iter_errors(data))
    assert errors, "le schéma aurait dû refuser ce document"


def assert_valid(validator, data):
    errors = [f"{list(e.absolute_path)}: {e.message}" for e in validator.iter_errors(data)]
    assert not errors, errors


# 3. Le schéma lui-même

@pytest.mark.contract
def test_schema_is_a_valid_draft_2020_12_schema():
    schema = load(SCHEMA_FILE)
    Draft202012Validator.check_schema(schema)
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"


# 4. Les deux fixtures passent la validation

@pytest.mark.contract
def test_complete_fixture_is_valid(validator, complete):
    assert_valid(validator, complete)


@pytest.mark.contract
def test_partial_fixture_is_valid(validator, partial):
    assert_valid(validator, partial)


# 5. La fixture complète reprend exactement data/bilan.pdf (sans le schéma)

@pytest.mark.unit
def test_complete_fixture_reports_every_line_with_a_source(complete):
    for name, value in all_values(complete):
        if name == "document.siren":
            continue  # le bilan de démo n'a pas de SIREN
        assert value["status"] == "reported", name
        assert value["source"]["page"] >= 1, name
        assert value["source"]["label"].strip(), name


@pytest.mark.unit
def test_complete_fixture_matches_the_pdf_generator(demo):
    for path, names, rows, page in PDF_MAPPING:
        block = at(demo, path)
        assert list(block) == names, path
        for name, row in zip(names, rows):
            for key, expected in (("n", row.n), ("n_minus_1", row.n1)):
                value = block[name][key]
                assert value["value"] == expected, (name, key)
                assert value["source"] == {"page": page, "label": row.label}, (name, key)
    total = demo["balance_sheet"]["total_equity_and_liabilities"]
    last = make_bilan_pdf.PASSIF[10]
    assert (total["n"]["value"], total["n_minus_1"]["value"]) == (last.n, last.n1)
    assert total["n"]["source"] == {"page": 1, "label": last.label}


@pytest.mark.unit
def test_complete_fixture_metadata_labels_are_quoted_from_the_pdf(demo):
    doc = demo["document"]
    assert doc["company_name"]["value"] == make_bilan_pdf.COMPANY
    assert doc["currency"]["value"] == "EUR"
    assert doc["unit_multiplier"]["value"] == 1
    assert doc["unit_multiplier"]["source"]["label"] == "Montants en euros"
    assert doc["fiscal_years"]["n"]["value"] == "2025-12-31"
    assert doc["fiscal_years"]["n_minus_1"]["value"] == "2024-12-31"
    for key in ("currency", "unit_multiplier"):
        assert doc[key]["source"]["label"] in make_bilan_pdf.PERIOD, key
    for key in ("n", "n_minus_1"):
        assert doc["fiscal_years"][key]["source"]["label"] in make_bilan_pdf.PERIOD, key


@pytest.mark.unit
def test_complete_fixture_totals_add_up(complete):
    bs, inc = complete["balance_sheet"], complete["income_statement"]
    for key in ("n", "n_minus_1"):
        def v(block, name, key=key):
            return block[name][key]["value"]
        a, e, li = bs["assets"], bs["equity"], bs["liabilities"]
        assert v(a, "total_fixed_assets") == sum(v(a, x) for x in ASSETS[:3])
        assert v(a, "total_current_assets") == sum(v(a, x) for x in ASSETS[4:8])
        assert v(a, "total_assets") == v(a, "total_fixed_assets") + v(a, "total_current_assets")
        assert v(e, "total_equity") == sum(v(e, x) for x in EQUITY[:3])
        assert v(li, "total_liabilities") == sum(v(li, x) for x in LIABILITIES[:5])
        assert bs["total_equity_and_liabilities"][key]["value"] == v(e, "total_equity") + v(li, "total_liabilities")
        assert bs["total_equity_and_liabilities"][key]["value"] == v(a, "total_assets")
        assert v(inc, "net_income") == v(e, "net_income_for_year")


# 6. La fixture partielle contient bien des manques et des ambiguïtés

@pytest.mark.unit
def test_partial_fixture_has_missing_and_ambiguous_values_in_both_years(partial):
    statuses = {}
    for name, value in all_values(partial):
        statuses.setdefault(value["status"], []).append(name)
    assert any(n.endswith(".n") for n in statuses.get("missing", []))
    assert any(n.endswith(".n_minus_1") for n in statuses.get("missing", []))
    assert any(n.endswith(".n") for n in statuses.get("ambiguous", []))
    assert any(n.endswith(".n_minus_1") for n in statuses.get("ambiguous", []))
    assert partial["document"]["unit_multiplier"]["status"] == "ambiguous"


# 7. Une valeur ne disparaît jamais en silence

@pytest.mark.contract
@pytest.mark.parametrize("path", [
    ("schema_version",),
    ("document", "siren"),
    ("document", "currency"),
    ("document", "unit_multiplier"),
    ("document", "fiscal_years", "n_minus_1"),
    ("balance_sheet", "equity"),
    ("balance_sheet", "assets", "cash"),
    ("balance_sheet", "liabilities", "bank_loans", "n_minus_1"),
    ("income_statement", "revenue", "n"),
])
def test_a_removed_field_is_rejected(validator, complete, path):
    del at(complete, path[:-1])[path[-1]]
    assert_invalid(validator, complete)


@pytest.mark.contract
@pytest.mark.parametrize("key", ["status", "value", "source"])
def test_a_value_without_one_of_its_keys_is_rejected(validator, complete, key):
    del complete["income_statement"]["revenue"]["n"][key]
    assert_invalid(validator, complete)


# 8. missing : value null + raison non vide

def missing(reason="Line not present in the document."):
    return {"status": "missing", "value": None, "source": None, "reason": reason}


@pytest.mark.contract
def test_a_missing_value_with_a_reason_is_accepted(validator, complete):
    complete["income_statement"]["revenue"]["n"] = missing()
    assert_valid(validator, complete)


@pytest.mark.contract
@pytest.mark.parametrize("change", [
    {"value": 5000000},                                   # valeur non null
    {"reason": ""},                                       # raison vide
    {"reason": "   "},                                    # raison blanche
    {"source": {"page": 2, "label": "Chiffre d'affaires net"}},  # source alors que rien n'est lu
])
def test_an_invalid_missing_value_is_rejected(validator, complete, change):
    complete["income_statement"]["revenue"]["n"] = {**missing(), **change}
    assert_invalid(validator, complete)


@pytest.mark.contract
def test_a_missing_value_without_reason_is_rejected(validator, complete):
    value = missing()
    del value["reason"]
    complete["income_statement"]["revenue"]["n"] = value
    assert_invalid(validator, complete)


# 9. reported : source {page >= 1, label non vide}

@pytest.mark.contract
@pytest.mark.parametrize("source", [
    None,
    {"page": 0, "label": "Chiffre d'affaires net"},
    {"page": 2, "label": ""},
    {"page": 2},
    {"label": "Chiffre d'affaires net"},
    {"page": "2", "label": "Chiffre d'affaires net"},
    {"page": 2, "label": "Chiffre d'affaires net", "extra": True},
])
def test_a_reported_value_with_a_bad_source_is_rejected(validator, complete, source):
    complete["income_statement"]["revenue"]["n"]["source"] = source
    assert_invalid(validator, complete)


@pytest.mark.contract
@pytest.mark.parametrize("value", [None, "5000000", "5 000 000", True])
def test_a_reported_amount_must_be_a_number(validator, complete, value):
    complete["income_statement"]["revenue"]["n"]["value"] = value
    assert_invalid(validator, complete)


@pytest.mark.contract
@pytest.mark.parametrize("value", [5000000.5, 1000.75, -27000.25])
def test_an_amount_with_decimals_is_accepted(validator, complete, value):
    complete["income_statement"]["revenue"]["n"]["value"] = value
    assert_valid(validator, complete)


@pytest.mark.contract
def test_a_reported_value_with_a_reason_is_rejected(validator, complete):
    complete["income_statement"]["revenue"]["n"]["reason"] = "not needed"
    assert_invalid(validator, complete)


@pytest.mark.contract
def test_an_unknown_status_is_rejected(validator, complete):
    complete["income_statement"]["revenue"]["n"]["status"] = "estimated"
    assert_invalid(validator, complete)


# 10. ambiguous : value null, raison, au moins 2 candidats sourcés

def ambiguous(candidates=None):
    return {
        "status": "ambiguous", "value": None, "source": None,
        "reason": "Two lines could match.",
        "candidates": candidates if candidates is not None else [
            {"value": 150000, "source": {"page": 1, "label": "Emprunts bancaires"}},
            {"value": 394500, "source": {"page": 1, "label": "Emprunts et dettes financières"}},
        ],
    }


@pytest.mark.contract
def test_an_ambiguous_value_with_two_candidates_is_accepted(validator, complete):
    complete["balance_sheet"]["liabilities"]["bank_loans"]["n"] = ambiguous()
    assert_valid(validator, complete)


@pytest.mark.contract
@pytest.mark.parametrize("change", [
    {"value": 150000},                                          # une valeur choisie en douce
    {"reason": ""},
    {"candidates": []},
    {"candidates": [{"value": 150000, "source": {"page": 1, "label": "Emprunts bancaires"}}]},
    {"candidates": [{"value": 150000, "source": None}, {"value": 394500, "source": None}]},
    {"candidates": [{"value": "150000", "source": {"page": 1, "label": "a"}},
                    {"value": 394500, "source": {"page": 1, "label": "b"}}]},
])
def test_an_invalid_ambiguous_value_is_rejected(validator, complete, change):
    complete["balance_sheet"]["liabilities"]["bank_loans"]["n"] = {**ambiguous(), **change}
    assert_invalid(validator, complete)


@pytest.mark.contract
def test_an_ambiguous_value_without_candidates_key_is_rejected(validator, complete):
    value = ambiguous()
    del value["candidates"]
    complete["balance_sheet"]["liabilities"]["bank_loans"]["n"] = value
    assert_invalid(validator, complete)


@pytest.mark.contract
def test_a_missing_value_with_candidates_is_rejected(validator, complete):
    complete["income_statement"]["revenue"]["n"] = {**missing(), "candidates": ambiguous()["candidates"]}
    assert_invalid(validator, complete)


# 11. Aucun champ inconnu (faute de frappe)

@pytest.mark.contract
@pytest.mark.parametrize("path", [
    (),
    ("document",),
    ("document", "fiscal_years"),
    ("balance_sheet",),
    ("balance_sheet", "assets"),
    ("balance_sheet", "equity"),
    ("balance_sheet", "liabilities"),
    ("income_statement",),
    ("income_statement", "revenue"),
    ("income_statement", "revenue", "n"),
])
def test_an_unknown_field_is_rejected(validator, complete, path):
    at(complete, path)["revenu"] = 1
    assert_invalid(validator, complete)


# 12. SIREN : 9 chiffres, jamais un SIREN réel dans les fixtures

def reported_siren(value):
    return {"status": "reported", "value": value, "source": {"page": 1, "label": "SIREN 123 456 789"}}


@pytest.mark.contract
def test_a_nine_digit_siren_is_accepted(validator, complete):
    assert not luhn_valid("123456789")  # échoue à la clé de Luhn : ne peut pas être un SIREN attribué
    complete["document"]["siren"] = reported_siren("123456789")
    assert_valid(validator, complete)


@pytest.mark.contract
@pytest.mark.parametrize("value", ["12345678", "1234567890", "12345678A", "123 456 789", 123456789])
def test_a_malformed_siren_is_rejected(validator, complete, value):
    complete["document"]["siren"] = reported_siren(value)
    assert_invalid(validator, complete)


@pytest.mark.unit
@pytest.mark.parametrize("path", [COMPLETE_FILE, PARTIAL_FILE], ids=["complete", "partial"])
def test_no_fixture_contains_a_luhn_valid_siren(path):
    siren = load(path)["document"]["siren"]
    candidates = [siren.get("value")] + [c["value"] for c in siren.get("candidates", [])]
    for value in candidates:
        if isinstance(value, str) and value.isdigit():
            assert not luhn_valid(value), f"{path.name} contient un SIREN potentiellement réel"


# 13. Devise, exercices, multiplicateur d'unité

@pytest.mark.contract
@pytest.mark.parametrize("value", ["eur", "EURO", "€", "", 978])
def test_a_bad_currency_is_rejected(validator, complete, value):
    complete["document"]["currency"]["value"] = value
    assert_invalid(validator, complete)


@pytest.mark.contract
@pytest.mark.parametrize("value", ["31/12/2025", "2025", "2025-12-31T00:00:00", "", 2025])
def test_a_bad_fiscal_year_end_is_rejected(validator, complete, value):
    complete["document"]["fiscal_years"]["n"]["value"] = value
    assert_invalid(validator, complete)


@pytest.mark.contract
@pytest.mark.parametrize("value", [1, 1000, 1000000])
def test_an_allowed_unit_multiplier_is_accepted(validator, complete, value):
    complete["document"]["unit_multiplier"]["value"] = value
    assert_valid(validator, complete)


@pytest.mark.contract
@pytest.mark.parametrize("value", [10, 100, 0, -1, 1000.5, "1000", None])
def test_another_unit_multiplier_is_rejected(validator, complete, value):
    complete["document"]["unit_multiplier"]["value"] = value
    assert_invalid(validator, complete)


@pytest.mark.contract
def test_an_uncertain_unit_multiplier_is_missing_or_ambiguous_never_assumed(validator, complete):
    complete["document"]["unit_multiplier"] = missing("No unit statement found in the document.")
    assert_valid(validator, complete)
    complete["document"]["unit_multiplier"] = ambiguous([
        {"value": 1, "source": {"page": 1, "label": "Montants en euros"}},
        {"value": 1000, "source": {"page": 2, "label": "(en milliers d'euros)"}},
    ])
    assert_valid(validator, complete)


@pytest.mark.contract
def test_an_ambiguous_unit_multiplier_with_a_forbidden_candidate_is_rejected(validator, complete):
    complete["document"]["unit_multiplier"] = ambiguous([
        {"value": 1, "source": {"page": 1, "label": "Montants en euros"}},
        {"value": 100, "source": {"page": 2, "label": "(en centaines d'euros)"}},
    ])
    assert_invalid(validator, complete)


# 14. Les candidats d'une valeur ambiguous respectent les contraintes de value pour ce champ
#     (champ, deux candidats valides, valeurs interdites pour un candidat)
#     Les SIREN de test échouent à la clé de Luhn : aucun ne peut être un SIREN attribué.
CANDIDATE_RULES = [
    (("document", "siren"), ["123456789", "987654321"],
     ["12345678", "1234567890", "12345678A", "123 456 789", 123456789, None]),
    (("document", "currency"), ["EUR", "USD"], ["eur", "EURO", "€", "", 978, None]),
    (("document", "unit_multiplier"), [1, 1000000], [10, 100, 0, -1, 1000.5, "1000", None]),
    (("document", "fiscal_years", "n"), ["2025-12-31", "2025-06-30"],
     ["31/12/2025", "2025", "2025-12-31T00:00:00", "", 2025, None]),
    (("document", "company_name"), ["Mirabel Équipements SAS", "Mirabel Équipements"], ["", "   ", 42, None]),
    (("income_statement", "revenue", "n"), [5000000, 5000000.5], [None, "5000000", "5 000 000", True]),
]


def ambiguous_with(values):
    return ambiguous([{"value": v, "source": {"page": 1, "label": f"candidate {i}"}} for i, v in enumerate(values)])


@pytest.mark.contract
def test_the_test_sirens_are_not_real():
    for value in CANDIDATE_RULES[0][1]:
        assert not luhn_valid(value), value


@pytest.mark.contract
@pytest.mark.parametrize("path, good, _bad", CANDIDATE_RULES, ids=lambda x: ".".join(x) if isinstance(x, tuple) else "")
def test_ambiguous_candidates_respecting_the_field_constraint_are_accepted(validator, complete, path, good, _bad):
    at(complete, path[:-1])[path[-1]] = ambiguous_with(good)
    assert_valid(validator, complete)


@pytest.mark.contract
@pytest.mark.parametrize("path, bad_value", [
    (path, bad) for path, _good, bads in CANDIDATE_RULES for bad in bads
], ids=lambda x: ".".join(x) if isinstance(x, tuple) else repr(x))
def test_an_ambiguous_candidate_breaking_the_field_constraint_is_rejected(validator, complete, path, bad_value):
    good = next(g for p, g, _b in CANDIDATE_RULES if p == path)
    at(complete, path[:-1])[path[-1]] = ambiguous_with([good[0], bad_value])
    assert_invalid(validator, complete)


# 15. Copie profonde : un test ne modifie jamais le fichier lu par un autre

@pytest.mark.unit
def test_fixtures_are_loaded_fresh(complete):
    snapshot = copy.deepcopy(complete)
    complete["income_statement"]["revenue"]["n"]["value"] = 0
    assert load(COMPLETE_FILE) == snapshot
