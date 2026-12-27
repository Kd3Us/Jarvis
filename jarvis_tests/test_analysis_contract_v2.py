"""CTR-02 : contrat v2 d'un constat et d'une analyse, servi sur demande par l'API (INT-01).

Schéma : docs/schemas/analysis_v2.schema.json. Fixture : jarvis_tests/fixtures/analysis_v2.json,
dont les valeurs du bilan concordent avec balance_sheet_complete.json (CTR-01) et les valeurs
internes avec data/internal/. backend/api.py sert la v2 avec ?contract=2 ; la v1 reste le format
par défaut. Ce que l'API renvoie vraiment est vérifié dans test_result_v2.py.

Règles par origine (origin qualifie value et ses inputs, pas la rédaction de text) :
- extracted : 1 entrée, value = valeur de l'entrée, pas de formule, kind good|bad
- computed  : au moins 1 entrée, formule LaTeX, value recalculable, kind good|bad
- ai        : ni value, ni formule, ni entrée ; seule origine permise pour kind action
Une absence de source s'écrit {"type": "none", "reason": ...}, seule dans sources.

Les règles qu'un schéma JSON ne peut pas exprimer (concordance avec CTR-01 et les CSV,
recalcul, références entre constats, données fictives) sont vérifiées par des fonctions
de contrôle qui renvoient la liste des problèmes : vide pour la fixture, non vide pour
chaque copie volontairement faussée.
"""

import copy
import csv
import json
import re
from datetime import date
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_FILE = ROOT / "docs" / "schemas" / "analysis_v2.schema.json"
CTR01_SCHEMA_FILE = ROOT / "docs" / "schemas" / "balance_sheet.schema.json"
CONTRACT_FILE = ROOT / "docs" / "API_CONTRACT.md"
INTERNAL_DIR = ROOT / "data" / "internal"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
ANALYSIS_FILE = FIXTURES / "analysis_v2.json"
BALANCE_SHEET_FILE = FIXTURES / "balance_sheet_complete.json"

V2_HEADING = "# Analysis contract v2 (CTR-02)"
ROUNDING = 0.005 + 1e-9  # valeurs calculées arrondies à 2 décimales

RECEIVABLES_DAYS = "efficiency.receivables_days"
RECEIVABLES_GAP = "benchmark.receivables_days_gap_vs_sector_median"
SECTOR_MEDIAN = "external.ratios_inpi_bce_sectors.credit_clients_jours_q50"
# Le ratio créances / CA n'est pas un comportement de paiement : aucun de ces mots
PAYMENT_WORDS = re.compile(
    r"\b(pai\w*|pay\w*|r[èe]gl\w*|retard\w*|d[ée]lais?\s+(?:de\s+paiement|clients?))\b", re.IGNORECASE)


def _receivables(v):
    return v("balance_sheet.assets.trade_receivables", "n") / v("income_statement.revenue", "n") * 365


# indicator_id -> (unité, calcul à partir des entrées) ; un indicateur calculé absent d'ici est refusé
COMPUTATIONS = {
    "growth.revenue_yoy_pct": (
        "percent",
        lambda v: (v("income_statement.revenue", "n") - v("income_statement.revenue", "n_minus_1"))
        / v("income_statement.revenue", "n_minus_1") * 100),
    "profitability.net_margin_pct": (
        "percent", lambda v: v("income_statement.net_income", "n") / v("income_statement.revenue", "n") * 100),
    RECEIVABLES_DAYS: ("days", _receivables),
    RECEIVABLES_GAP: ("days", lambda v: _receivables(v) - v(SECTOR_MEDIAN, None)),
}
# suffixe d'une colonne interne -> unité de la valeur extraite
INTERNAL_UNITS = {"_pct": "percent", "_eur": "EUR", "_jours": "days"}


# 1. Outils communs

def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def at(data, dotted):
    for key in dotted.split("."):
        data = data[key]
    return data


def ctr01_paths(schema):
    """Chemins des lignes financières (line_item) du schéma CTR-01, dans l'ordre du schéma."""
    paths = []

    def walk(node, prefix):
        for name, sub in node.get("properties", {}).items():
            path = f"{prefix}.{name}" if prefix else name
            if sub.get("$ref") == "#/$defs/line_item":
                paths.append(path)
            elif sub.get("type") == "object":
                walk(sub, path)

    walk(schema, "")
    return paths


def find(data, **criteria):
    """Premier constat de la fixture qui a toutes ces valeurs."""
    for finding in data["findings"]:
        if all(finding.get(key) == value for key, value in criteria.items()):
            return finding
    raise AssertionError(f"aucun constat {criteria} dans la fixture")


def with_source(data, source_type):
    """Premier constat dont une source est de ce type, et cette source."""
    for finding in data["findings"]:
        for source in finding["sources"]:
            if source["type"] == source_type:
                return finding, source
    raise AssertionError(f"aucune source {source_type} dans la fixture")


def with_input(data, source_type):
    """Premier constat dont une entrée a une source de ce type, et cette entrée."""
    for finding in data["findings"]:
        for item in finding["inputs"]:
            if item["source"]["type"] == source_type:
                return finding, item
    raise AssertionError(f"aucune entrée {source_type} dans la fixture")


def all_sources(data):
    for finding in data["findings"]:
        yield from finding["sources"]
        for item in finding["inputs"]:
            yield item["source"]


def assert_valid(validator, data):
    errors = [f"{list(e.absolute_path)}: {e.message}" for e in validator.iter_errors(data)]
    assert not errors, errors


def assert_invalid(validator, data):
    assert list(validator.iter_errors(data)), "le schéma aurait dû refuser ce document"


# 2. Contrôles hors schéma : chacun renvoie la liste des problèmes

def balance_sheet_input_problems(fid, item, balance_sheet):
    field, period, source = item["field"], item["period"], item["source"]
    try:
        value = at(balance_sheet, field)[period]
    except (KeyError, TypeError):
        return [f"{fid}: {field} {period} absent du bilan CTR-01"]
    if value["status"] != "reported":
        return [f"{fid}: {field} {period} n'est pas reported dans CTR-01 ({value['status']})"]
    problems = []
    if item["value"] != value["value"]:
        problems.append(f"{fid}: {field} {period} vaut {value['value']} dans CTR-01, pas {item['value']}")
    if {"page": source["page"], "label": source["label"]} != value["source"]:
        problems.append(f"{fid}: source de {field} {period} différente de CTR-01")
    if source["document"] != balance_sheet["document"]["source_file"]:
        problems.append(f"{fid}: document de {field} différent de CTR-01")
    return problems


def _expected_period(column):
    if re.search(r"_n_1(_|$)", column):
        return "n_minus_1"
    if re.search(r"_n(_|$)", column):
        return "n"
    return None


def internal_input_problems(fid, item):
    source = item["source"]
    prefix, stem, column = item["field"].split(".", 2)
    problems = []
    if prefix != "internal" or Path(source["document"]).stem != stem:
        problems.append(f"{fid}: {item['field']} ne correspond pas au document {source['document']}")
    if column not in source["locator"]:
        problems.append(f"{fid}: le locator ne nomme pas la colonne {column}")
    expected = _expected_period(column)
    if expected is not None and item["period"] != expected:
        problems.append(f"{fid}: la colonne {column} est de la période {expected}, pas {item['period']}")
    path = INTERNAL_DIR / source["document"]
    if path.suffix != ".csv":
        return problems
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        id_column = reader.fieldnames[0]
        rows = [row for row in reader if row[id_column] in source["locator"]]
    if len(rows) != 1:
        return [*problems, f"{fid}: le locator doit identifier une seule ligne de {source['document']}"]
    row = rows[0]
    if column not in row or float(row[column]) != item["value"]:
        problems.append(f"{fid}: {column} ne vaut pas {item['value']} dans {source['document']}")
    if "fictif" in row and source["fictitious"] != (row["fictif"] == "true"):
        problems.append(f"{fid}: fictitious contredit la colonne fictif de {source['document']}")
    return problems


def input_problems(analysis, balance_sheet):
    problems = []
    for finding in analysis["findings"]:
        for item in finding["inputs"]:
            if item["source"] not in finding["sources"]:
                problems.append(f"{finding['id']}: la source de l'entrée {item['field']} manque dans sources")
            if item["source"]["type"] == "balance_sheet":
                problems += balance_sheet_input_problems(finding["id"], item, balance_sheet)
            elif item["source"]["type"] == "internal":
                problems += internal_input_problems(finding["id"], item)
    return problems


def _extracted_problems(finding, balance_sheet):
    item, value = finding["inputs"][0], finding["value"]
    problems = []
    if finding["indicator_id"] != item["field"]:
        problems.append(f"{finding['id']}: indicator_id doit être le champ de l'entrée ({item['field']})")
    if item["source"]["type"] == "balance_sheet":
        expected = item["value"] * balance_sheet["document"]["unit_multiplier"]["value"]
        unit = balance_sheet["document"]["currency"]["value"]
    else:
        expected = item["value"]
        unit = next((u for suffix, u in INTERNAL_UNITS.items() if item["field"].endswith(suffix)), None)
    if value["number"] != expected:
        problems.append(f"{finding['id']}: value {value['number']} différente de l'entrée {expected}")
    if unit is not None and value["unit"] != unit:
        problems.append(f"{finding['id']}: unité {value['unit']} au lieu de {unit}")
    return problems


def _computed_problems(finding):
    fid, indicator = finding["id"], finding["indicator_id"]
    if indicator not in COMPUTATIONS:
        return [f"{fid}: indicateur calculé inconnu du test : {indicator}"]
    unit, compute = COMPUTATIONS[indicator]
    lookup = {(item["field"], item["period"]): item["value"] for item in finding["inputs"]}
    try:
        expected = compute(lambda field, period: lookup[(field, period)])
    except KeyError as exc:
        return [f"{fid}: entrée manquante pour {indicator} : {exc}"]
    problems = []
    if abs(finding["value"]["number"] - expected) > ROUNDING:
        problems.append(f"{fid}: {finding['value']['number']} ne correspond pas au calcul ({expected:.4f})")
    if finding["value"]["unit"] != unit:
        problems.append(f"{fid}: unité {finding['value']['unit']} au lieu de {unit}")
    return problems


def value_problems(analysis, balance_sheet):
    problems = []
    for finding in analysis["findings"]:
        if finding["origin"] == "extracted":
            problems += _extracted_problems(finding, balance_sheet)
        elif finding["origin"] == "computed":
            problems += _computed_problems(finding)
    return problems


def _cited(finding):
    return [s["finding_id"] for s in finding["sources"] if s["type"] == "finding"]


def _has_cycle(graph):
    state = {}  # absent : non visité, 1 : en cours, 2 : terminé

    def visit(node):
        state[node] = 1
        for target in graph.get(node, []):
            if state.get(target) == 1 or (target not in state and visit(target)):
                return True
        state[node] = 2
        return False

    return any(node not in state and visit(node) for node in graph)


def reference_problems(analysis):
    findings = analysis["findings"]
    ids = [f["id"] for f in findings]
    by_id = {f["id"]: f for f in findings}
    problems = [f"id en double : {fid}" for fid in sorted({i for i in ids if ids.count(i) > 1})]
    for finding in findings:
        for source in finding["sources"]:
            if source["type"] != "finding":
                continue
            cited = by_id.get(source["finding_id"])
            if source["finding_id"] == finding["id"]:
                problems.append(f"{finding['id']}: se cite lui-même")
            elif cited is None:
                problems.append(f"{finding['id']}: cite un constat inconnu {source['finding_id']}")
            elif source["fictitious"] != cited["fictitious"]:
                problems.append(f"{finding['id']}: fictitious de la source {cited['id']} différent du constat cité")
    graph = {f["id"]: [i for i in _cited(f) if i in by_id and i != f["id"]] for f in findings}
    if _has_cycle(graph):
        problems.append("cycle dans les références entre constats")
    for action in analysis["pending_actions"]:
        for fid in action["finding_ids"]:
            if fid not in by_id:
                problems.append(f"pending_actions {action['index']}: constat inconnu {fid}")
    return problems


def fictitious_problems(analysis):
    problems = []
    for finding in analysis["findings"]:
        flags = [s["fictitious"] for s in finding["sources"] if "fictitious" in s]
        if finding["fictitious"] != any(flags):
            problems.append(f"{finding['id']}: fictitious différent de ses sources")
        if finding["agent"] in analysis["fictitious_agents"] and not finding["fictitious"]:
            problems.append(f"{finding['id']}: agent à données fictives, constat non marqué fictif")
    return problems


def all_problems(analysis, balance_sheet):
    return (input_problems(analysis, balance_sheet) + value_problems(analysis, balance_sheet)
            + reference_problems(analysis) + fictitious_problems(analysis))


# 3. Fixtures pytest

@pytest.fixture(scope="module")
def schema():
    return load(SCHEMA_FILE)


@pytest.fixture(scope="module")
def validator(schema):
    return Draft202012Validator(schema)


@pytest.fixture
def analysis():
    return load(ANALYSIS_FILE)


@pytest.fixture
def balance_sheet():
    return load(BALANCE_SHEET_FILE)


# 4. Le schéma et la fixture

@pytest.mark.contract
def test_schema_is_a_valid_draft_2020_12_schema(schema):
    Draft202012Validator.check_schema(schema)
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert {"finding", "source", "balance_sheet_field"} <= set(schema["$defs"])


@pytest.mark.contract
def test_balance_sheet_fields_are_exactly_the_ctr01_line_items(schema):
    expected = ctr01_paths(load(CTR01_SCHEMA_FILE))
    assert len(expected) == 37
    assert schema["$defs"]["balance_sheet_field"]["enum"] == expected


@pytest.mark.contract
def test_fixture_is_valid(validator, analysis):
    assert_valid(validator, analysis)
    assert analysis["contract_version"] == "2.0.0"


@pytest.mark.contract
def test_fixture_covers_every_origin_kind_and_source_type(analysis):
    findings = analysis["findings"]
    assert len(findings) >= 8
    assert {f["origin"] for f in findings} == {"extracted", "computed", "ai"}
    assert {f["kind"] for f in findings} == {"good", "bad", "action"}
    types = {s["type"] for s in all_sources(analysis)}
    assert {"balance_sheet", "internal", "external", "finding", "none"} <= types
    assert any(f["fictitious"] for f in findings) and not all(f["fictitious"] for f in findings)
    assert analysis["fictitious_agents"]


@pytest.mark.contract
def test_fixture_passes_every_check_outside_the_schema(analysis, balance_sheet):
    assert all_problems(analysis, balance_sheet) == []


# 5. Délai de créances clients : formulation prudente et hypothèses

@pytest.mark.contract
def test_receivables_days_finding_text_and_both_years(analysis):
    finding = find(analysis, indicator_id=RECEIVABLES_DAYS)
    assert finding["origin"] == "computed"
    text = finding["text"]
    assert "chiffre d'affaires" in text.lower(), text
    assert re.search(r"\b79\b", text) and re.search(r"\b46\b", text), text
    assert not PAYMENT_WORDS.search(text), text
    periods = {(i["field"], i["period"]) for i in finding["inputs"]}
    for field in ("balance_sheet.assets.trade_receivables", "income_statement.revenue"):
        assert {(field, "n"), (field, "n_minus_1")} <= periods


@pytest.mark.contract
def test_receivables_findings_state_their_assumptions(analysis):
    findings = [f for f in analysis["findings"] if f["indicator_id"] in (RECEIVABLES_DAYS, RECEIVABLES_GAP)]
    assert len(findings) == 2
    for finding in findings:
        text = " ".join(finding["assumptions"]).lower()
        assert "365" in text, finding["id"]
        assert re.search(r"\bttc\b", text) and re.search(r"\bht\b", text), finding["id"]
        assert "clôture" in text and "moyenne" in text, finding["id"]


@pytest.mark.contract
def test_receivables_ratio_is_never_worded_as_payment_behaviour(analysis):
    receivables = {f["id"] for f in analysis["findings"] if f["indicator_id"] in (RECEIVABLES_DAYS, RECEIVABLES_GAP)}
    concerned = [f for f in analysis["findings"] if f["id"] in receivables or set(_cited(f)) & receivables]
    assert len(concerned) >= 3  # F5, F6 et l'action qui les cite
    for finding in concerned:
        assert not PAYMENT_WORDS.search(finding["text"]), (finding["id"], finding["text"])


# 6. Source externe : vraie valeur datée

@pytest.mark.contract
def test_external_sources_are_dated_and_named_in_the_limits(analysis):
    externals = [s for s in all_sources(analysis) if s["type"] == "external"]
    assert externals
    sector_limits = [lim["text"] for lim in analysis["limits"] if lim["code"] == "sector_year"]
    for source in externals:
        assert date.fromisoformat(source["retrieved_at"]) <= date.today()
        assert any(source["data_date"] in text for text in sector_limits), source["data_date"]
    _finding, item = with_input(analysis, "external")
    assert item["field"] == SECTOR_MEDIAN and item["period"] is None


# 7. Le schéma refuse chaque règle cassée

def _set(criteria, key, value):
    def mutate(data):
        find(data, **criteria)[key] = copy.deepcopy(value)
    return mutate


def _del(criteria, key):
    def mutate(data):
        del find(data, **criteria)[key]
    return mutate


def _source(source_type, key, value=None, delete=False):
    def mutate(data):
        _finding, source = with_source(data, source_type)
        if delete:
            del source[key]
        else:
            source[key] = value
    return mutate


def _input(source_type, key, value):
    def mutate(data):
        _finding, item = with_input(data, source_type)
        item[key] = value
    return mutate


def _ai_with_inputs(data):
    item = find(data, origin="extracted")["inputs"][0]
    find(data, origin="ai", kind="bad")["inputs"] = [copy.deepcopy(item)]


def _extracted_two_inputs(data):
    finding = find(data, origin="extracted")
    finding["inputs"].append(copy.deepcopy(finding["inputs"][0]))


def _none_with_other_source(data):
    finding, _none = with_source(data, "none")
    finding["sources"].append(copy.deepcopy(find(data, origin="extracted")["sources"][0]))


def _none_in_computed(data):
    find(data, origin="computed")["sources"] = [{"type": "none", "reason": "Pas de source."}]


def _top(key, value=None, delete=False):
    def mutate(data):
        if delete:
            del data[key]
        else:
            data[key] = value
    return mutate


def _pending_status(data):
    data["pending_actions"][0]["status"] = "en attente"


def _limit_code(data):
    data["limits"][0]["code"] = "autre"


def _limit_not_computable_without_fields(data):
    data["limits"].append({"code": "indicator_not_computable", "text": "CA N manquant.",
                           "indicator_id": "growth.revenue_yoy_pct"})


VALUE = {"number": 1, "unit": "EUR"}
SCHEMA_BREAKS = {
    "extracted_with_formula": _set({"origin": "extracted"}, "formula_latex", "x"),
    "extracted_without_value": _set({"origin": "extracted"}, "value", None),
    "extracted_two_inputs": _extracted_two_inputs,
    "extracted_action": _set({"origin": "extracted"}, "kind", "action"),
    "computed_without_formula": _set({"origin": "computed"}, "formula_latex", None),
    "computed_blank_formula": _set({"origin": "computed"}, "formula_latex", "   "),
    "computed_formula_with_dollars": _set({"origin": "computed"}, "formula_latex", "$x$"),
    "computed_without_inputs": _set({"origin": "computed"}, "inputs", []),
    "computed_without_indicator": _set({"origin": "computed"}, "indicator_id", None),
    "computed_action": _set({"origin": "computed"}, "kind", "action"),
    "ai_with_value": _set({"origin": "ai", "kind": "bad"}, "value", VALUE),
    "ai_with_formula": _set({"origin": "ai", "kind": "bad"}, "formula_latex", "x"),
    "ai_with_inputs": _ai_with_inputs,
    "action_with_value": _set({"kind": "action"}, "value", VALUE),
    "empty_sources": _set({"origin": "ai", "kind": "bad"}, "sources", []),
    "none_without_reason": _source("none", "reason", delete=True),
    "none_blank_reason": _source("none", "reason", " "),
    "none_with_other_source": _none_with_other_source,
    "none_in_computed": _none_in_computed,
    "external_without_data_date": _source("external", "data_date", delete=True),
    "external_without_retrieved_at": _source("external", "retrieved_at", delete=True),
    "external_bad_data_date": _source("external", "data_date", "2022/01"),
    "balance_sheet_without_page": _source("balance_sheet", "page", delete=True),
    "balance_sheet_without_fictitious": _source("balance_sheet", "fictitious", delete=True),
    "finding_source_without_fictitious": _source("finding", "fictitious", delete=True),
    "unknown_source_type": _source("internal", "type", "web"),
    "period_n-1": _input("balance_sheet", "period", "n-1"),
    "balance_sheet_period_null": _input("balance_sheet", "period", None),
    "internal_period_null": _input("internal", "period", None),
    "external_period_n": _input("external", "period", "n"),
    "field_not_in_ctr01": _input("balance_sheet", "field", "income_statement.turnover"),
    "unknown_finding_key": _set({"origin": "computed"}, "chiffre", "19,05 %"),
    "missing_assumptions": _del({"origin": "computed"}, "assumptions"),
    "assumptions_not_a_list": _set({"origin": "computed"}, "assumptions", "base 365"),
    "bad_indicator_id": _set({"origin": "computed"}, "indicator_id", "Efficiency.DSO"),
    "v1_kind": _set({"origin": "computed"}, "kind", "bon"),
    "unknown_origin": _set({"origin": "ai", "kind": "bad"}, "origin", "llm"),
    "bad_unit": _set({"origin": "computed"}, "value", {"number": 1, "unit": "euros"}),
    "number_as_text": _set({"origin": "computed"}, "value", {"number": "19,05", "unit": "percent"}),
    "bad_id": _set({"origin": "computed"}, "id", "f1"),
    "missing_fictitious": _del({"origin": "computed"}, "fictitious"),
    "wrong_contract_version": _top("contract_version", "1.0.0"),
    "v1_groups_key": _top("groups", []),
    "missing_findings": _top("findings", delete=True),
    "missing_limits": _top("limits", delete=True),
    "pending_status_in_french": _pending_status,
    "unknown_limit_code": _limit_code,
    "not_computable_limit_without_fields": _limit_not_computable_without_fields,
}


@pytest.mark.contract
@pytest.mark.parametrize("name", list(SCHEMA_BREAKS))
def test_schema_refuses(validator, analysis, name):
    broken = copy.deepcopy(analysis)
    SCHEMA_BREAKS[name](broken)
    assert_invalid(validator, broken)


@pytest.mark.contract
def test_schema_accepts_an_explicit_not_computable_limit(validator, analysis):
    analysis["limits"].append({"code": "indicator_not_computable", "text": "CA N manquant dans le bilan.",
                               "indicator_id": "growth.revenue_yoy_pct",
                               "fields": ["income_statement.revenue"]})
    assert_valid(validator, analysis)


# 8. Les contrôles hors schéma détectent chaque incohérence

def _ctr01_status(status):
    def mutate(_analysis, balance_sheet):
        value = {"status": status, "value": None, "source": None, "reason": "Illisible."}
        if status == "ambiguous":
            value["candidates"] = [{"value": 5000000, "source": {"page": 2, "label": "Chiffre d'affaires net"}},
                                   {"value": 5025000, "source": {"page": 2, "label": "Total produits"}}]
        balance_sheet["income_statement"]["revenue"]["n"] = value
    return mutate


def _bs_value(analysis, _balance_sheet):
    _finding, item = with_input(analysis, "balance_sheet")
    item["value"] += 1


def _bs_label(analysis, _balance_sheet):
    finding, item = with_input(analysis, "balance_sheet")
    old = copy.deepcopy(item["source"])
    item["source"]["label"] = "Autre libellé"
    finding["sources"] = [item["source"] if s == old else s for s in finding["sources"]]


def _input_source_not_listed(analysis, _balance_sheet):
    finding, item = with_input(analysis, "balance_sheet")
    finding["sources"] = [s for s in finding["sources"] if s != item["source"]] or [
        {"type": "none", "reason": "x"}]


def _internal(key, value):
    def mutate(analysis, _balance_sheet):
        finding, item = with_input(analysis, "internal")
        old = copy.deepcopy(item["source"])
        if key in ("locator", "fictitious"):
            item["source"][key] = value
            finding["sources"] = [item["source"] if s == old else s for s in finding["sources"]]
        else:
            item[key] = value
    return mutate


def _extracted_value(analysis, _balance_sheet):
    find(analysis, origin="extracted")["value"]["number"] += 1


def _computed_value(analysis, _balance_sheet):
    find(analysis, origin="computed")["value"]["number"] += 1


def _computed_unknown_indicator(analysis, _balance_sheet):
    find(analysis, origin="computed")["indicator_id"] = "growth.unknown_pct"


def _finding_source_fictitious(analysis, _balance_sheet):
    _finding, source = with_source(analysis, "finding")
    source["fictitious"] = not source["fictitious"]


def _cycle(analysis, _balance_sheet):
    citing, source = with_source(analysis, "finding")
    cited = find(analysis, id=source["finding_id"])
    cited["sources"].append({"type": "finding", "finding_id": citing["id"], "fictitious": citing["fictitious"]})


def _self_reference(analysis, _balance_sheet):
    finding, source = with_source(analysis, "finding")
    source["finding_id"] = finding["id"]


def _dangling_reference(analysis, _balance_sheet):
    _finding, source = with_source(analysis, "finding")
    source["finding_id"] = "F999"


def _finding_fictitious(analysis, _balance_sheet):
    finding = find(analysis, origin="computed")
    finding["fictitious"] = not finding["fictitious"]


def _fictitious_agent_unmarked(analysis, _balance_sheet):
    finding = find(analysis, fictitious=False)
    analysis["fictitious_agents"].append(finding["agent"])


def _pending_dangling(analysis, _balance_sheet):
    analysis["pending_actions"][0]["finding_ids"] = ["F999"]


def _duplicate_id(analysis, _balance_sheet):
    analysis["findings"][1]["id"] = analysis["findings"][0]["id"]


CHECK_BREAKS = {
    "ctr01_missing": (_ctr01_status("missing"), "reported"),
    "ctr01_ambiguous": (_ctr01_status("ambiguous"), "reported"),
    "balance_sheet_value": (_bs_value, "CTR-01"),
    "balance_sheet_label": (_bs_label, "source"),
    "input_source_not_listed": (_input_source_not_listed, "manque dans sources"),
    "internal_value": (_internal("value", 99.0), "ne vaut pas"),
    "internal_locator_without_column": (_internal("locator", "client_id CL-001"), "colonne"),
    "internal_locator_without_row": (_internal("locator", "colonne part_ca_n_pct"), "une seule ligne"),
    "internal_wrong_period": (_internal("period", "n_minus_1"), "période"),
    "internal_not_fictitious": (_internal("fictitious", False), "fictif"),
    "extracted_value": (_extracted_value, "différente de l'entrée"),
    "computed_value": (_computed_value, "calcul"),
    "computed_unknown_indicator": (_computed_unknown_indicator, "inconnu"),
    "finding_source_fictitious": (_finding_source_fictitious, "constat cité"),
    "cycle": (_cycle, "cycle"),
    "self_reference": (_self_reference, "lui-même"),
    "dangling_reference": (_dangling_reference, "inconnu"),
    "finding_fictitious": (_finding_fictitious, "ses sources"),
    "fictitious_agent_unmarked": (_fictitious_agent_unmarked, "agent à données fictives"),
    "pending_dangling": (_pending_dangling, "pending_actions"),
    "duplicate_id": (_duplicate_id, "double"),
}


@pytest.mark.unit
@pytest.mark.parametrize("name", list(CHECK_BREAKS))
def test_checks_detect(analysis, balance_sheet, name):
    mutate, expected = CHECK_BREAKS[name]
    mutate(analysis, balance_sheet)
    problems = all_problems(analysis, balance_sheet)
    assert any(expected in problem for problem in problems), problems


# 9. Le document

def contract_parts():
    text = CONTRACT_FILE.read_text(encoding="utf-8")
    assert V2_HEADING in text, f"section « {V2_HEADING} » absente de API_CONTRACT.md"
    return text.split(V2_HEADING, 1)


def breaking_changes(v2):
    assert "\n## Breaking changes" in v2
    return v2.split("\n## Breaking changes", 1)[1].split("\n## ", 1)[0]


@pytest.mark.contract
def test_v1_is_still_documented_as_the_implemented_api():
    v1, _v2 = contract_parts()
    assert "Version: 1.0. Implemented in `backend/api.py`" in v1


@pytest.mark.contract
def test_v2_is_marked_served_on_request_and_points_to_its_files():
    _v1, v2 = contract_parts()
    head = v2[:800]
    assert "Served on request" in head and "servie sur demande" in head   # INT-01: ?contract=2
    assert "Not implemented" not in head and "non implémentée" not in head
    assert "docs/schemas/analysis_v2.schema.json" in v2
    assert "jarvis_tests/fixtures/analysis_v2.json" in v2


@pytest.mark.contract
def test_v2_says_origin_qualifies_value_not_text():
    _v1, v2 = contract_parts()
    assert "`origin` qualifies `value` and its `inputs`, not the wording of `text`" in v2


@pytest.mark.contract
def test_v2_lists_the_breaking_changes():
    _v1, v2 = contract_parts()
    section = breaking_changes(v2)
    for v1_name in ("`type`", "`texte`", "`chiffre`", "`formule`", "`source`", "`source_affichee`",
                    "`fictive`", "`groups`", "`pending`", "## Limites", "DONNÉES FICTIVES"):
        assert v1_name in section, v1_name
    assert "no structured value" in section  # le modèle ne fournit plus aucune valeur structurée


@pytest.mark.contract
def test_v2_lists_the_fixture_indicator_ids_as_provisional():
    _v1, v2 = contract_parts()
    assert "DAT-04" in v2
    for finding in load(ANALYSIS_FILE)["findings"]:
        if finding["indicator_id"] is not None:
            assert f"`{finding['indicator_id']}`" in v2, finding["indicator_id"]
