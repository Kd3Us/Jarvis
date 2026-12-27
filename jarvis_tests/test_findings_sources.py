"""DAT-08 : une source typée (CTR-02) pour chaque chiffre d'un constat, posée et vérifiée par le code.

Principe : pendant le passage d'un agent, le code tient un **registre des preuves**
(``RunState.evidence[agent]``, liste de ``agents.evidence.Evidence``) : chaque valeur que le code a
lui-même produite ou lue, avec ses sources typées. Les preuves viennent de ``calculer`` (indicateur :
résultat N et N-1, écart, entrées ; formule libre : seulement si chaque opérande est lui-même une
preuve), de ``lire_table`` (cellules), de ``rechercher_rag`` (nombres des extraits), de
``lire_reference_secteur`` (ratios du secteur), des constats existants transmis à l'agent (``value``
et nombres sourcés de leur texte, jamais un constat fictif pour un agent sur données réelles), du CA N
ajouté par le code et de l'indicateur que le builder du Bilan calcule lui-même.

À l'enregistrement, le code repère les nombres du texte (``agents.text_numbers.find_numbers``), les
compare au registre (``agents.evidence.match_numbers``) et remplit ``Finding.sources`` et
``Finding.text_numbers``. Le texte ``source`` écrit par le modèle reste de la v1 : il n'est jamais lu
pour construire ``sources``. Un nombre sans preuve est enregistré avec un marqueur explicite
(``no_source`` ou ``ambiguous`` et une raison), jamais rattaché à la preuve la plus proche.

Règle des arrondis : un nombre correspond à une preuve si l'écart reste dans la demi-unité du dernier
chiffre écrit (« 79 » = 79,06 ; « 80 » non). Plusieurs preuves : priorité aux entrées de l'indicateur
du constat, sinon une correspondance exacte l'emporte sur un arrondi ; mêmes valeurs : toutes les
sources ; valeurs différentes : nombre ambigu, aucune source choisie.

La chaîne ``source`` v1 des actions du Bilan est corrigée à partir des mêmes preuves ; le format v1
(écran, rapport, fichier enregistré) ne change pas. Faux modèle, aucun réseau. Écrit avant
l'implémentation (D13).
"""

import copy
import importlib
import json
import re
from datetime import date
from pathlib import Path

import pytest
from agents.agent import RunState
from agents.findings import FICTITIOUS_SOURCE_PREFIX, Finding, is_fictitious
from agents.indicator_findings import indicator_findings_builder
from agents.orchestrator import AgentTool, run_analysis
from agents.revenue import find_revenue_n
from agents.saved_analysis import dumps_analysis, loads_analysis
from agents.specialists.bilan import SPEC as BILAN_SPEC
from agents.specialists.interne import SPEC as INTERNE_SPEC
from agents.specialists.synthese import SPEC as SYNTHESE_SPEC
from jsonschema import Draft202012Validator
from test_agent_benchmark import ROW, SOURCE, several_calls, spec_with_fake_source
from test_agents_orchestrator import RoutedFakeLLM, text, tool_call
from test_api import no_real_client  # noqa: F401 - autouse fixture: no Groq client, no .env
from test_bilan_normalized import analyse, finding, record, routed
from tools import rag
from tools.sector_benchmark import NAF_MENTION

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
SCHEMA_FILE = ROOT / "docs" / "schemas" / "analysis_v2.schema.json"
DECISIONS_FILE = ROOT / "docs" / "DECISIONS.md"
CONTRACT_FILE = ROOT / "docs" / "API_CONTRACT.md"

SOURCED, NO_SOURCE, AMBIGUOUS = "sourced", "no_source", "ambiguous"
INVALID_SAVED_PREFIX = "analyse enregistrée invalide"

RECEIVABLES_DAYS = "efficiency.receivables_days"
GROSS_MARGIN = "profitability.gross_margin_pct"
OPERATING_MARGIN = "profitability.operating_margin_pct"


def _bs(page, label):
    return {"type": "balance_sheet", "document": "bilan.pdf", "page": page, "label": label, "fictitious": False}


RECEIVABLES = _bs(1, "Créances clients")
REVENUE = _bs(2, "Chiffre d'affaires net")
COGS = _bs(2, "Achats consommés de marchandises")
OPERATING_INCOME = _bs(2, "Résultat d'exploitation")
NET_INCOME_BS = _bs(1, "Résultat de l'exercice")
NET_INCOME_IS = _bs(2, "RÉSULTAT NET")
CRM_SHARE = {"type": "internal", "document": "crm_clients.csv",
             "locator": "client_id CL-001, colonne part_ca_n_pct", "fictitious": True}
EMAIL_FILE = "emails/2025-10-20_restauval_demande_remise_2026.md"
EMAIL_EXCERPT = "Restauval demande pour 2026 une remise portée à 25 % sur l'ensemble des commandes."

COGS_ACTION = "Renégocier les achats consommés (3 643 400 €) pour relever la marge d'exploitation."


# --- outils -----------------------------------------------------------------------------------


def text_numbers_module():
    return importlib.import_module("agents.text_numbers")


def evidence_module():
    return importlib.import_module("agents.evidence")


def v2(findings):
    from agents.findings_v2 import findings_v2

    return findings_v2(findings)


def schema():
    return json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))


def validator(ref):
    s = schema()
    return Draft202012Validator({"$defs": s["$defs"], "$ref": f"#/$defs/{ref}"})


def errors_of(v, instance):
    return [e.message for e in v.iter_errors(instance)]


def load(name):
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


@pytest.fixture
def sheet():
    return load("balance_sheet_complete")


def unordered(sources):
    return sorted(json.dumps(s, ensure_ascii=False, sort_keys=True) for s in sources)


def data_sources(item):
    return [s for s in item["sources"] if s["type"] != "none"]


def evidence_sources(state, agent):
    return [s for e in state.evidence[agent] for s in e.sources]


def built(sheet, kind, indicator_id, texte):
    """Constat du Bilan construit par le builder seul (sans registre), comme un constat existant."""
    item = {"type": kind, "texte": texte, "indicator_id": indicator_id}
    [found] = indicator_findings_builder(sheet, frozenset())([item], "bilan")
    return found


# --- Contrôle de « Terminé », indépendant de l'implémentation ---------------------------------

# Chiffres qui ne sont pas des chiffres de l'analyse : années, N-1, dates, codes NAF, identifiants
# (CL-001, F7), ordinaux, identifiants d'indicateur. Tout autre chiffre du texte doit être couvert.
# Une « année » (1900 à 2100) suivie d'une unité est un montant (« 2000 € », « 2050 k€ ») : à sourcer.
_UNIT_AFTER = r"(?![ \u00a0\u202f]*(?:[kKM]?€|Md€|EUR|%|points?\b|pts?\b|jours?\b|j\b|millions?\b|milliers?\b))"
_NOT_A_FIGURE = re.compile(
    r"\b(?:19|20)\d{2}-\d{2}-\d{2}\b"
    r"|\b\d{1,2}/\d{1,2}/(?:19|20)\d{2}\b"
    r"|\b\d{2}\.\d{2}[A-Z]\b"
    r"|\b[A-Z]{1,3}-?\d+\b"
    r"|\b(?:19\d{2}|20\d{2}|2100)\b" + _UNIT_AFTER +
    r"|\b\d+(?:er|re|e)\b"
    r"|\b[a-z_]+(?:\.[a-z0-9_]+)+\b"
    # « Priorité 1 » : un numéro d'ordre, sauf si une unité suit (« priorité aux 3 clients » reste à couvrir)
    r"|\b[Pp]riorit[ée][ \u00a0\u202f]+\d+\b" + _UNIT_AFTER
)


def unsourced_numbers(item: dict) -> list[str]:
    """Problèmes d'un constat CTR-02 : un chiffre du texte sans source et sans marqueur « pas de source »."""
    problems = []
    text_ = item["text"]
    entries = item.get("text_numbers")
    if entries is None:
        return ["text_numbers absent"]
    excluded = {i for m in _NOT_A_FIGURE.finditer(text_) for i in range(m.start(), m.end())}
    for position, char in enumerate(text_):
        covered = any(e["start"] <= position < e["end"] for e in entries)
        if char.isdigit() and position not in excluded and not covered:
            problems.append(f"chiffre non couvert à la position {position} : {text_!r}")
    for e in entries:
        if text_[e["start"]:e["end"]] != e["text"]:
            problems.append(f"position fausse pour {e['text']!r}")
        if e["status"] == SOURCED:
            if not e["source_refs"]:
                problems.append(f"{e['text']!r} sourcé sans source")
            for ref in e["source_refs"]:
                if not (0 <= ref < len(item["sources"])) or item["sources"][ref]["type"] == "none":
                    problems.append(f"{e['text']!r} renvoie à une source absente ou « none »")
            if e.get("reason") is not None:
                problems.append(f"{e['text']!r} sourcé avec une raison d'absence")
        elif e["status"] in (NO_SOURCE, AMBIGUOUS):
            if e["source_refs"]:
                problems.append(f"{e['text']!r} sans source mais avec des références")
            if not isinstance(e.get("reason"), str) or not e["reason"].strip():
                problems.append(f"{e['text']!r} sans source et sans raison")
        else:
            problems.append(f"statut inconnu {e['status']!r}")
    return problems


def assert_every_number_sourced_or_marked(items):
    finding_validator = validator("finding")
    for item in items:
        assert unsourced_numbers(item) == [], item
        assert errors_of(finding_validator, item) == [], item


# --- 1. Repérage des nombres du texte ---------------------------------------------------------

NBSP, NNBSP = "\u00a0", "\u202f"

# phrase, valeur, unité, tolérance (demi-unité du dernier chiffre écrit, multiplicateur appliqué)
SINGLE_NUMBERS = [
    ("Le CA atteint 1 083 000 €.", 1083000, "EUR", 0.5),
    (f"Le CA atteint 1{NBSP}083{NBSP}000{NBSP}€.", 1083000, "EUR", 0.5),
    (f"Le CA atteint 1{NNBSP}083{NNBSP}000 €.", 1083000, "EUR", 0.5),
    ("Le CA atteint 1.083.000 €.", 1083000, "EUR", 0.5),
    ("Le CA atteint 5 000 000 EUR.", 5000000, "EUR", 0.5),
    ("Le CA atteint 1,08 M€.", 1080000, "EUR", 5000),
    ("Un achat de 12 k€.", 12000, "EUR", 500),
    ("Un CA de 3 millions d'euros.", 3000000, "EUR", 500000),
    ("Un client pèse 38 % du CA.", 38, "percent", 0.5),
    ("Un client pèse 38% du CA.", 38, "percent", 0.5),
    ("La marge recule de −12,5 %.", -12.5, "percent", 0.05),
    ("La marge recule de -12,5 %.", -12.5, "percent", 0.05),
    ("La marge gagne +3 points.", 3, "points", 0.5),
    ("La marge gagne +3 pts.", 3, "points", 0.5),
    ("Les créances représentent 79 jours de CA.", 79, "days", 0.5),
    ("Les créances représentent 79,06 jours de CA.", 79.06, "days", 0.005),
    ("Un ratio de liquidité de 1,50.", 1.5, None, 0.005),
    # un nombre entre 1900 et 2100 suivi d'une unité est un montant, pas une année
    ("Un achat de 2000 €.", 2000, "EUR", 0.5),
    ("Un achat de 2050 k€.", 2050000, "EUR", 500),
    ("Une remise de 1950 EUR.", 1950, "EUR", 0.5),
]


@pytest.mark.unit
@pytest.mark.parametrize(("sentence", "value", "unit", "tolerance"), SINGLE_NUMBERS)
def test_a_number_is_found_with_its_value_unit_and_rounding_tolerance(sentence, value, unit, tolerance):
    [number] = text_numbers_module().find_numbers(sentence)
    assert number.value == pytest.approx(value)
    assert number.unit == unit
    assert number.tolerance == pytest.approx(tolerance)
    assert sentence[number.start:number.end] == number.text
    assert any(char.isdigit() for char in number.text)


@pytest.mark.unit
def test_a_dot_that_may_be_decimal_or_thousands_keeps_both_readings():
    [number] = text_numbers_module().find_numbers("Un montant de 1.083 €.")
    assert any(r == pytest.approx(1.083) for r in number.readings)
    assert any(r == pytest.approx(1083) for r in number.readings)


@pytest.mark.unit
@pytest.mark.parametrize("sentence", ["Des délais entre 40 et 60 jours.", "Des délais de 40 à 60 jours."])
def test_a_range_gives_two_numbers_with_the_same_unit(sentence):
    numbers = text_numbers_module().find_numbers(sentence)
    assert [(n.value, n.unit) for n in numbers] == [(40, "days"), (60, "days")]


@pytest.mark.unit
@pytest.mark.parametrize("sentence", [
    "En 2025, l'exercice N-1 (exercice 2024) se compare.",
    "Selon l'e-mail du 2025-10-20 ou du 20/10/2025.",
    "Code NAF proposé : 46.69B.",
    "Le client CL-001, voir F7.",
    "Au 1er trimestre, rien.",
    "Indicateur efficiency.receivables_days.",
])
def test_years_dates_codes_identifiers_and_ordinals_are_not_figures(sentence):
    assert text_numbers_module().find_numbers(sentence) == []


@pytest.mark.unit
@pytest.mark.parametrize("sentence", [
    "Priorité 1 — relancer les clients en retard.",
    "Priorité 2 : réduire le stock.",
    f"Priorité{NBSP}3 : renégocier les achats.",
    "priorité 3 : faire relire l'analyse.",
])
def test_a_priority_number_is_an_order_number_not_a_figure(sentence):
    assert text_numbers_module().find_numbers(sentence) == []


@pytest.mark.unit
@pytest.mark.parametrize(("sentence", "expected"), [
    ("Donner la priorité aux 3 clients en retard.", [(3, None)]),
    ("Priorité 1 — réduire les achats de 12 000 €.", [(12000, "EUR")]),
    ("Priorité 2 : ramener les créances sous 60 jours.", [(60, "days")]),
])
def test_numbers_around_a_priority_label_are_still_found(sentence, expected):
    numbers = text_numbers_module().find_numbers(sentence)
    assert [(n.value, n.unit) for n in numbers] == expected


# --- 2. Comparaison au registre : arrondis, unités, signes ------------------------------------


def ev(number, unit, *sources, indicator_id=None):
    return evidence_module().Evidence(number=number, unit=unit, sources=tuple(sources), indicator_id=indicator_id)


def one_match(sentence, evidence, indicator_id=None):
    [match] = evidence_module().match_numbers(sentence, evidence, indicator_id=indicator_id)
    return match


@pytest.mark.unit
@pytest.mark.parametrize(("sentence", "evidence", "status"), [
    ("Créances : 79 jours.", (79.06, "days"), SOURCED),
    ("Créances : 79,1 jours.", (79.06, "days"), SOURCED),
    ("Créances : 80 jours.", (79.06, "days"), NO_SOURCE),
    ("Créances : 1,1 M€.", (1083000, "EUR"), SOURCED),
    ("Créances : 1 083 001 €.", (1083000, "EUR"), NO_SOURCE),
    ("Créances : 79 %.", (79.06, "days"), NO_SOURCE),          # l'unité écrite restreint
    ("La marge gagne +3 points.", (3.0, "percent"), SOURCED),  # points = écart entre deux %
    ("Ratio de 1,50.", (1.5, "ratio"), SOURCED),               # sans unité : toute preuve
    ("Une baisse de 12 %.", (-12.0, "percent"), SOURCED),      # valeur absolue
    ("Une variation de −12 %.", (-12.0, "percent"), SOURCED),
])
def test_matching_follows_the_rounding_of_the_written_number_and_its_unit(sentence, evidence, status):
    match = one_match(sentence, [ev(*evidence, RECEIVABLES)])
    assert match.status == status
    assert match.sources == ([RECEIVABLES] if status == SOURCED else [])


@pytest.mark.unit
def test_a_number_without_evidence_is_marked_with_a_reason_never_attached_to_the_closest():
    match = one_match("Créances : 81 jours.", [ev(79.06, "days", RECEIVABLES)])
    assert match.status == NO_SOURCE
    assert match.sources == []
    assert match.reason.strip()


# Les quatre cas de priorité demandés


@pytest.mark.unit
def test_priority_1_the_entries_of_the_finding_indicator_win():
    internal = {**CRM_SHARE, "locator": "client_id CL-001, colonne ca_n_eur"}
    register = [ev(5000000, "EUR", internal), ev(5000000, "EUR", REVENUE, indicator_id=RECEIVABLES_DAYS)]
    match = one_match("Un CA de 5 000 000 €.", register, indicator_id=RECEIVABLES_DAYS)
    assert (match.status, match.sources) == (SOURCED, [REVENUE])
    # même quand l'entrée de l'indicateur n'est qu'un arrondi et l'autre preuve exacte
    register = [ev(79.0, "days", CRM_SHARE), ev(79.06, "days", RECEIVABLES, indicator_id=RECEIVABLES_DAYS)]
    match = one_match("Créances : 79 jours.", register, indicator_id=RECEIVABLES_DAYS)
    assert (match.status, match.sources) == (SOURCED, [RECEIVABLES])


@pytest.mark.unit
def test_priority_2_an_exact_match_wins_over_a_rounding():
    other = {**CRM_SHARE, "locator": "client_id CL-002, colonne part_ca_n_pct"}
    match = one_match("Un client pèse 38 % du CA.", [ev(37.8, "percent", other), ev(38.0, "percent", CRM_SHARE)])
    assert (match.status, match.sources) == (SOURCED, [CRM_SHARE])


@pytest.mark.unit
@pytest.mark.parametrize("sentence", ["Résultat net : 67 200 €.", "Résultat net : 67 k€."])
def test_priority_3_several_sources_with_the_same_value_are_all_cited_once(sentence):
    register = [ev(67200, "EUR", NET_INCOME_BS), ev(67200, "EUR", NET_INCOME_IS), ev(67200, "EUR", NET_INCOME_BS)]
    match = one_match(sentence, register)
    assert match.status == SOURCED
    assert unordered(match.sources) == unordered([NET_INCOME_BS, NET_INCOME_IS])


@pytest.mark.unit
def test_priority_4_different_values_make_the_number_ambiguous_without_choosing():
    register = [ev(79.06, "days", RECEIVABLES), ev(78.9, "days", CRM_SHARE)]
    match = one_match("Créances : 79 jours.", register)
    assert (match.status, match.sources) == (AMBIGUOUS, [])
    assert "79,06" in match.reason and "78,9" in match.reason
    # même règle entre deux entrées de l'indicateur du constat
    register = [ev(79.06, "days", RECEIVABLES, indicator_id=RECEIVABLES_DAYS),
                ev(78.9, "days", REVENUE, indicator_id=RECEIVABLES_DAYS)]
    assert one_match("Créances : 79 jours.", register, indicator_id=RECEIVABLES_DAYS).status == AMBIGUOUS


# --- 3. Schéma : text_numbers facultatif, marqueur explicite par nombre ------------------------


@pytest.mark.contract
def test_the_schema_has_an_optional_text_numbers_field():
    s = schema()
    assert "text_number" in s["$defs"]
    assert s["$defs"]["finding"]["properties"]["text_numbers"] == {
        "type": "array", "items": {"$ref": "#/$defs/text_number"}}
    assert "text_numbers" not in s["$defs"]["finding"]["required"]


GOOD_SOURCED = {"text": "79 jours", "start": 4, "end": 12, "value": 79, "unit": "days",
                "status": SOURCED, "source_refs": [0], "reason": None}
GOOD_NO_SOURCE = {"text": "45 %", "start": 0, "end": 4, "value": 45, "unit": "percent",
                  "status": NO_SOURCE, "source_refs": [], "reason": "aucune donnée lue ne correspond"}


@pytest.mark.contract
@pytest.mark.parametrize(("instance", "valid"), [
    (GOOD_SOURCED, True),
    (GOOD_NO_SOURCE, True),
    ({**GOOD_NO_SOURCE, "status": AMBIGUOUS}, True),
    ({**GOOD_SOURCED, "source_refs": []}, False),
    ({**GOOD_SOURCED, "reason": "pas de source"}, False),
    ({**GOOD_NO_SOURCE, "source_refs": [0]}, False),
    ({**GOOD_NO_SOURCE, "reason": None}, False),
    ({**GOOD_NO_SOURCE, "reason": "  "}, False),
    ({**GOOD_SOURCED, "status": "devine"}, False),
    ({**GOOD_SOURCED, "unit": "jours"}, False),
    ({k: v for k, v in GOOD_SOURCED.items() if k != "status"}, False),
])
def test_the_schema_of_a_text_number(instance, valid):
    assert (errors_of(validator("text_number"), instance) == []) is valid


# --- 4. Le contrôle de « Terminé » détecte un nombre sans source ni marqueur ------------------


def _item(text_, sources, entries):
    return {"text": text_, "sources": sources, "text_numbers": entries}


NONE_SOURCE = {"type": "none", "reason": "aucune donnée"}


@pytest.mark.unit
@pytest.mark.parametrize(("item", "ok"), [
    (_item("Marge de 12 %.", [REVENUE], [{**GOOD_SOURCED, "text": "12 %", "start": 9, "end": 13}]), True),
    (_item("Marge de 12 %.", [NONE_SOURCE], [{**GOOD_NO_SOURCE, "text": "12 %", "start": 9, "end": 13}]), True),
    (_item("Exercice 2025, client CL-001.", [NONE_SOURCE], []), True),
    (_item("Un achat de 2000 €.", [NONE_SOURCE], []), False),         # montant, pas une année
    (_item("Un achat de 2050 k€.", [NONE_SOURCE], []), False),
    (_item("Un achat de 2000 €.", [NONE_SOURCE],
           [{**GOOD_NO_SOURCE, "text": "2000 €", "start": 12, "end": 18}]), True),
    (_item("Marge de 12 %.", [NONE_SOURCE], []), False),
    (_item("Marge de 12 %.", [REVENUE], [{**GOOD_SOURCED, "text": "12 %", "start": 9, "end": 13,
                                          "source_refs": []}]), False),
    (_item("Marge de 12 %.", [NONE_SOURCE], [{**GOOD_SOURCED, "text": "12 %", "start": 9, "end": 13}]), False),
    (_item("Marge de 12 %.", [REVENUE], [{**GOOD_SOURCED, "text": "12 %", "start": 9, "end": 13,
                                          "source_refs": [3]}]), False),
    (_item("Marge de 12 %.", [NONE_SOURCE], [{**GOOD_NO_SOURCE, "text": "12 %", "start": 9, "end": 13,
                                              "reason": ""}]), False),
    (_item("Marge de 12 % et de 14 %.", [NONE_SOURCE],
           [{**GOOD_NO_SOURCE, "text": "12 %", "start": 9, "end": 13}]), False),
])
def test_the_done_check_fails_on_a_number_without_source_nor_marker(item, ok):
    assert (unsourced_numbers(item) == []) is ok


_PRIORITY_AMOUNT = "Priorité 1 — réduire les achats de 12 000 €."
_PRIORITY_AMOUNT_START = _PRIORITY_AMOUNT.index("12 000 €")


@pytest.mark.unit
@pytest.mark.parametrize(("item", "ok"), [
    (_item("Priorité 1 — relancer les clients.", [NONE_SOURCE], []), True),
    (_item("Priorité 2 : réduire le stock.", [NONE_SOURCE], []), True),
    (_item("Donner la priorité aux 3 clients en retard.", [NONE_SOURCE], []), False),
    (_item(_PRIORITY_AMOUNT, [NONE_SOURCE], []), False),
    (_item(_PRIORITY_AMOUNT, [NONE_SOURCE],
           [{**GOOD_NO_SOURCE, "text": "12 000 €", "start": _PRIORITY_AMOUNT_START,
             "end": _PRIORITY_AMOUNT_START + len("12 000 €")}]), True),
])
def test_the_done_check_skips_priority_numbers_only(item, ok):
    assert (unsourced_numbers(item) == []) is ok


@pytest.mark.integration
def test_done_priority_labels_of_synthese_actions_need_no_source(sheet):
    bilan = built(sheet, "mauvais", RECEIVABLES_DAYS, "Les créances représentent 79 jours de CA.")
    actions = [{"type": "action", "texte": "Priorité 1 — ramener les 79 jours de créances sous la médiane.",
                "source": "constat bilan"},
               {"type": "action", "texte": "Priorité 2 : faire relire l'analyse.", "source": "recommandation"}]
    llm = RoutedFakeLLM([SYNTHESE_SPEC], orchestrator=[text("x")], synthese=[
        record(*actions), tool_call("exporter_rapport", call_id="e1", format="markdown"), text("fin")])
    state = RunState(findings=[bilan])
    AgentTool(SYNTHESE_SPEC, llm, state).execute({"mission": "Synthétise"})
    _bilan, first, second = v2(state.findings)
    assert [(e["text"], e["status"]) for e in first["text_numbers"]] == [("79 jours", "sourced")]
    assert second["text_numbers"] == []
    assert [s["type"] for s in second["sources"]] == ["none"]
    assert_every_number_sourced_or_marked([first, second])


# --- 5. Bilan : constats calculés et actions ---------------------------------------------------


@pytest.mark.integration
def test_a_computed_finding_cites_its_inputs_and_the_numbers_of_its_text(sheet):
    texte = "Les créances clients représentent 79 jours de chiffre d'affaires, contre 46 en N-1."
    result, _llm = analyse(sheet, [tool_call("calculer", call_id="b1", indicator_id=RECEIVABLES_DAYS),
                                   record(finding("mauvais", RECEIVABLES_DAYS, texte=texte)), text("b")])
    [item] = v2(result.findings)
    assert unordered(item["sources"]) == unordered([RECEIVABLES, REVENUE])
    assert [(e["text"][:2], e["status"]) for e in item["text_numbers"]] == [("79", SOURCED), ("46", SOURCED)]
    assert [i["source"] for i in item["inputs"]] == [RECEIVABLES, REVENUE]
    assert_every_number_sourced_or_marked([item])


@pytest.mark.integration
def test_a_wrong_number_in_a_computed_finding_is_marked_and_the_value_stays(sheet):
    texte = "Les créances représentent 99 jours de CA."
    result, _llm = analyse(sheet, [record(finding("mauvais", RECEIVABLES_DAYS, texte=texte)), text("b")])
    [item] = v2(result.findings)
    assert item["value"] == {"number": 79.06, "unit": "days"}
    [number] = item["text_numbers"]
    assert number["status"] == NO_SOURCE and number["reason"].strip()
    assert unordered(item["sources"]) == unordered([RECEIVABLES, REVENUE])   # jamais un « none » en computed
    assert_every_number_sourced_or_marked([item])


@pytest.mark.integration
def test_an_action_cites_the_line_of_the_number_it_quotes_not_the_line_of_its_indicator(sheet):
    """Cas réel : le montant des achats consommés était attribué à la ligne du résultat d'exploitation."""
    result, _llm = analyse(sheet, [tool_call("calculer", call_id="b1", indicator_id=GROSS_MARGIN),
                                   record(finding("action", OPERATING_MARGIN, texte=COGS_ACTION)), text("b")])
    [action] = result.findings
    [item] = v2(result.findings)
    assert item["sources"] == [COGS]
    assert [(e["status"], e["source_refs"]) for e in item["text_numbers"]] == [(SOURCED, [0])]
    assert "Achats consommés de marchandises (N, p. 2)" in action.source
    assert "Résultat d'exploitation" not in action.source
    assert_every_number_sourced_or_marked([item])


@pytest.mark.integration
def test_an_action_quoting_a_number_never_read_attributes_it_to_nothing(sheet):
    result, _llm = analyse(sheet, [record(finding("action", OPERATING_MARGIN, texte=COGS_ACTION)), text("b")])
    [action] = result.findings
    [item] = v2(result.findings)
    [number] = item["text_numbers"]
    assert (number["status"], number["source_refs"]) == (NO_SOURCE, [])
    assert [s["type"] for s in item["sources"]] == ["none"]
    assert action.source.startswith("bilan.pdf, bilan normalisé")
    assert "Résultat d'exploitation" not in action.source
    assert "Achats consommés" not in action.source
    assert_every_number_sourced_or_marked([item])


@pytest.mark.integration
def test_an_action_without_number_keeps_the_sources_of_its_indicator(sheet):
    result, _llm = analyse(sheet, [record(finding("action", OPERATING_MARGIN, texte="Relever la marge.")),
                                   text("b")])
    [item] = v2(result.findings)
    assert unordered(item["sources"]) == unordered([OPERATING_INCOME, REVENUE])
    assert item["text_numbers"] == []


@pytest.mark.integration
def test_an_action_without_number_nor_indicator_has_an_explicit_none(sheet):
    result, _llm = analyse(sheet, [record(finding("action", texte="Revoir la politique de crédit.")), text("b")])
    [item] = v2(result.findings)
    assert [s["type"] for s in item["sources"]] == ["none"]
    assert item["sources"][0]["reason"].strip()


@pytest.mark.integration
def test_every_bilan_source_comes_from_the_register_of_evidence(sheet):
    result, _llm = analyse(sheet, [
        tool_call("calculer", call_id="b1", indicator_id=GROSS_MARGIN),
        record(finding("mauvais", RECEIVABLES_DAYS, texte="Créances : 79 jours de CA."),
               finding("action", OPERATING_MARGIN, texte=COGS_ACTION)),
        text("b")])
    register = evidence_sources(result.state, "bilan")
    for item in v2(result.findings):
        for source in data_sources(item):
            assert source in register, source


# --- 6. Lecteurs de la chaîne source v1 : rien ne change pour eux -----------------------------


@pytest.mark.integration
def test_the_corrected_action_source_changes_nothing_for_its_readers(sheet):
    from agents.report import build_report_markdown
    from api import result_json

    bad = finding("mauvais", RECEIVABLES_DAYS, texte="Les créances pèsent.")
    result, _llm = analyse(sheet, [tool_call("calculer", call_id="b1", indicator_id=GROSS_MARGIN),
                                   record(bad, finding("action", OPERATING_MARGIN, texte=COGS_ACTION)), text("b")])
    computed, action = result.findings
    assert computed.source == "bilan.pdf, bilan normalisé : Créances clients (N, p. 1), Chiffre d'affaires net (N, p. 2)"
    assert not is_fictitious(action)
    assert "exercice" not in action.source                       # limits.py : années du Benchmark
    # revenue.py lit formule, pas source : la formule v1 de l'action (celle de son indicateur) ne change
    # pas, donc le CA N trouvé reste celui d'aujourd'hui (deux ratios sur 5 000 000)
    assert action.formule == "116600/5000000*100"
    assert find_revenue_n(result.findings) == "5000000"
    view = result_json(result)
    rows = [row for group in view["groups"] for row in group["findings"]]
    assert set(rows[0]) == {"texte", "source", "source_affichee", "chiffre", "formule", "agent", "fictive", "indicator_id"}
    assert all(row["source_affichee"] == row["source"] and row["fictive"] is False for row in rows)
    assert action.source in build_report_markdown(result)
    data = json.loads(dumps_analysis(result))
    assert [set(item) for item in data["findings"]] == [{"type", "texte", "source", "chiffre", "formule", "agent"}] * 2


# --- 7. Interne : tables et e-mails, données fictives -----------------------------------------


class FakeIndex:
    def __init__(self):
        self.clients = {"CL-001"}

    def search(self, requete, k=4, client=None):
        return [{"source": EMAIL_FILE, "date": "2025-10-20", "client": "CL-001", "extrait": EMAIL_EXCERPT}]


@pytest.fixture
def interne_run(monkeypatch):
    tool = rag.make_rechercher_rag_tool(FakeIndex())
    monkeypatch.setattr(rag, "get_rechercher_rag_tool", lambda: tool)
    constat = {"type": "mauvais",
               "texte": "Restauval pèse 38 % du CA N et demande une remise portée à 25 % ; 45 % des retards.",
               "source": "data/internal/ventes_mensuelles.csv, 2025-03"}
    llm = RoutedFakeLLM([INTERNE_SPEC], orchestrator=[text("x")], interne=[
        several_calls(("lire_table", {"table": "crm_clients", "cle": "CL-001"}),
                      ("rechercher_rag", {"requete": "remise Restauval", "client": "CL-001"})),
        record(constat), text("fin")])
    state = RunState()
    AgentTool(INTERNE_SPEC, llm, state).execute({"mission": "Analyse les données internes"})
    return state, constat


@pytest.mark.integration
def test_interne_numbers_cite_the_table_cell_and_the_email(interne_run):
    state, constat = interne_run
    [found] = state.findings
    [item] = v2(state.findings)
    assert [e["status"] for e in item["text_numbers"]] == [SOURCED, SOURCED, NO_SOURCE]
    crm, email = item["sources"]
    assert crm == CRM_SHARE
    assert (email["type"], email["document"], email["fictitious"]) == ("internal", EMAIL_FILE, True)
    assert "2025-10-20" in email["locator"] and "CL-001" in email["locator"]
    assert item["fictitious"] is True
    # le texte source du modèle (ventes_mensuelles) n'est jamais une source typée ; v1 inchangée
    assert all("ventes_mensuelles" not in json.dumps(s) for s in item["sources"])
    assert found.source == FICTITIOUS_SOURCE_PREFIX + constat["source"]
    assert_every_number_sourced_or_marked([item])


@pytest.mark.integration
def test_every_interne_source_comes_from_the_register_of_evidence(interne_run):
    state, _constat = interne_run
    register = evidence_sources(state, "interne")
    for item in v2(state.findings):
        for source in data_sources(item):
            assert source in register, source


# --- 8. Benchmark : ratios du secteur, écart vérifié, CA N ------------------------------------


@pytest.fixture
def benchmark_run(sheet):
    bilan = built(sheet, "bon", GROSS_MARGIN, "La marge brute atteint 27,13 % du CA.")
    spec = spec_with_fake_source([ROW])
    source = f"{SOURCE} ; {NAF_MENTION} ; créances clients"
    verified = {"type": "bon", "source": source, "indicateur_secteur": "marge_brute_pct",
                "texte": "La marge brute dépasse de 2,13 points la médiane du secteur (25 %)."}
    invented = {"type": "mauvais", "source": source, "indicateur_secteur": "marge_brute_pct",
                "texte": "Écart de 7 points avec la médiane."}
    llm = RoutedFakeLLM([spec], orchestrator=[text("x")], benchmark=[
        several_calls(("lire_reference_secteur", {"code_naf": "46.69C", "chiffre_affaires_euros": 5000000}),
                      ("calculer", {"formule": "27.13 - 25"})),
        record(verified, invented), text("fin")])
    state = RunState(findings=[bilan])
    AgentTool(spec, llm, state).execute({"mission": "Compare au secteur"})
    return state


def _sector(source):
    return source["type"] == "external"


@pytest.mark.integration
def test_benchmark_cites_the_dated_sector_ratio_and_the_finding_behind_a_verified_gap(benchmark_run):
    _bilan, verified, _invented = v2(benchmark_run.findings)
    assert [(e["text"][:2], e["status"]) for e in verified["text_numbers"]] == [("2,", SOURCED), ("25", SOURCED)]
    [sector] = [s for s in verified["sources"] if _sector(s)]
    assert {k: sector[k] for k in ("provider", "dataset", "data_date", "retrieved_at", "fictitious")} == {
        "provider": "data.economie.gouv.fr", "dataset": "ratios_inpi_bce_sectors", "data_date": "2021",
        "retrieved_at": date.today().isoformat(), "fictitious": False}
    assert "4669" in sector["locator"] and "part_ca_marge_brute_q50" in sector["locator"]
    assert {"type": "finding", "finding_id": "F1", "fictitious": False} in verified["sources"]
    assert verified["fictitious"] is False
    assert_every_number_sourced_or_marked([verified])


@pytest.mark.integration
def test_benchmark_gap_with_an_invented_operand_has_no_source(benchmark_run):
    _bilan, _verified, invented = v2(benchmark_run.findings)
    [number] = invented["text_numbers"]
    assert (number["status"], number["source_refs"]) == (NO_SOURCE, [])
    assert [s["type"] for s in invented["sources"]] == ["none"]
    assert_every_number_sourced_or_marked([invented])


@pytest.mark.integration
def test_every_benchmark_source_comes_from_the_register_of_evidence(benchmark_run):
    register = evidence_sources(benchmark_run, "benchmark")
    for item in v2(benchmark_run.findings)[1:]:
        for source in data_sources(item):
            assert source in register, source


@pytest.mark.integration
def test_benchmark_revenue_given_by_the_code_cites_the_balance_sheet_line(sheet):
    spec = spec_with_fake_source([ROW])
    constat = {"type": "bon", "indicateur_secteur": "marge_brute_pct",
               "texte": "Le CA N de 5 000 000 € place l'entreprise dans sa tranche de taille."}
    # BEN-04: with a normalized balance sheet the Benchmark runs on its « avec bilan » prompt
    routes = [BILAN_SPEC, spec, {"name": "benchmark", "system_prompt": spec["prompt_avec_bilan"]}]
    llm = routed(
        [tool_call("agent_bilan", call_id="o1", mission="Analyse le bilan"),
         tool_call("agent_benchmark", call_id="o2", mission="Compare au secteur"),
         text("Synthèse.")],
        routes,
        bilan=[record(finding("mauvais", RECEIVABLES_DAYS, texte="Les créances pèsent.")), text("b")],
        benchmark=[tool_call("lire_reference_secteur", call_id="r1", code_naf="46.69C",
                             chiffre_affaires_euros=5000000),
                   record(constat), text("fin")])
    result = run_analysis("Analyse ce bilan", llm, specialists=[BILAN_SPEC, spec], balance_sheet=sheet)
    [item] = [i for i in v2(result.findings) if i["agent"] == "benchmark"]
    assert REVENUE in item["sources"]
    assert_every_number_sourced_or_marked([item])


# --- 9. Synthèse : constats existants, jamais un constat fictif, « none » sans nombre ---------


@pytest.fixture
def synthese_run(sheet):
    bilan = built(sheet, "mauvais", RECEIVABLES_DAYS, "Les créances représentent 79 jours de CA.")
    interne = Finding("mauvais", "Restauval pèse 38 % du CA.", FICTITIOUS_SOURCE_PREFIX + "crm_clients.csv",
                      agent="interne")
    actions = [{"type": "action", "texte": "Ramener les 79 jours de créances clients sous la médiane.",
                "source": "constat bilan F1"},
               {"type": "action", "texte": "Renégocier avec le client qui pèse 38 % du CA.",
                "source": "constat interne"},
               {"type": "action", "texte": "Faire relire l'analyse par l'expert-comptable.",
                "source": "recommandation"}]
    llm = RoutedFakeLLM([SYNTHESE_SPEC], orchestrator=[text("x")], synthese=[
        record(*actions), tool_call("exporter_rapport", call_id="e1", format="markdown"), text("fin")])
    state = RunState(findings=[bilan, interne])
    AgentTool(SYNTHESE_SPEC, llm, state).execute({"mission": "Synthétise"})
    return state


@pytest.mark.integration
def test_synthese_cites_the_finding_behind_its_number(synthese_run):
    items = v2(synthese_run.findings)
    assert [i["id"] for i in items] == ["F1", "F2", "F3", "F4", "F5"]
    quoted = items[2]
    assert quoted["sources"] == [{"type": "finding", "finding_id": "F1", "fictitious": False}]
    assert [(e["status"], e["source_refs"]) for e in quoted["text_numbers"]] == [(SOURCED, [0])]


@pytest.mark.integration
def test_synthese_never_sources_a_number_from_a_fictitious_finding(synthese_run):
    fictitious_quote = v2(synthese_run.findings)[3]
    [number] = fictitious_quote["text_numbers"]
    assert (number["status"], number["source_refs"]) == (NO_SOURCE, [])
    assert [s["type"] for s in fictitious_quote["sources"]] == ["none"]
    assert all(s.get("finding_id") != "F2" for s in fictitious_quote["sources"])


@pytest.mark.integration
def test_a_synthese_action_without_number_has_an_explicit_none(synthese_run):
    plain = v2(synthese_run.findings)[4]
    assert plain["text_numbers"] == []
    assert [s["type"] for s in plain["sources"]] == ["none"]
    assert plain["sources"][0]["reason"].strip()


@pytest.mark.integration
def test_every_synthese_source_comes_from_the_register_of_evidence(synthese_run):
    register = evidence_sources(synthese_run, "synthese")
    for item in v2(synthese_run.findings)[2:]:
        for source in data_sources(item):
            assert source in register, source


# --- 10. « Terminé » sur les quatre agents ----------------------------------------------------


@pytest.mark.integration
def test_done_every_number_of_every_agent_has_a_source_or_an_explicit_marker(
        sheet, interne_run, benchmark_run, synthese_run):
    bilan, _llm = analyse(sheet, [
        tool_call("calculer", call_id="b1", indicator_id=GROSS_MARGIN),
        record(finding("mauvais", RECEIVABLES_DAYS, texte="Créances : 79 jours de CA, contre 46 en N-1."),
               finding("bon", GROSS_MARGIN, texte="La marge brute atteint 27 % du CA en 2025."),
               finding("action", OPERATING_MARGIN, texte=COGS_ACTION),
               finding("action", texte="Relancer les 12 plus gros clients.")),
        text("b")])
    items = [*v2(bilan.findings), *v2(interne_run[0].findings), *v2(benchmark_run.findings),
             *v2(synthese_run.findings)]
    assert len(items) == 4 + 1 + 3 + 5
    assert_every_number_sourced_or_marked(items)


@pytest.mark.unit
def test_done_findings_recorded_without_evidence_are_marked_not_sourced():
    findings = [Finding("bon", "CA en hausse de 19 %.", "bilan.pdf", chiffre="19 %", agent="bilan"),
                Finding("mauvais", "Client à 38 %.", FICTITIOUS_SOURCE_PREFIX + "crm.csv", agent="interne")]
    items = v2(findings)
    assert [[e["status"] for e in i["text_numbers"]] for i in items] == [[NO_SOURCE], [NO_SOURCE]]
    assert [[s["type"] for s in i["sources"]] for i in items] == [["none"], ["none"]]
    assert [i["fictitious"] for i in items] == [False, True]
    assert_every_number_sourced_or_marked(items)


# --- 11. Fichier enregistré : sources gardées, ancien fichier, blocs forgés -------------------


@pytest.fixture
def saved(sheet):
    result, _llm = analyse(sheet, [
        tool_call("calculer", call_id="b1", indicator_id=GROSS_MARGIN),
        record(finding("mauvais", RECEIVABLES_DAYS, texte="Créances : 79 jours de CA."),
               finding("action", OPERATING_MARGIN, texte=COGS_ACTION),
               finding("action", texte="Relancer les 12 plus gros clients.")),
        text("b")])
    return result, json.loads(dumps_analysis(result))


@pytest.mark.integration
def test_the_saved_file_keeps_sources_and_text_numbers(saved):
    result, data = saved
    items = v2(result.findings)
    assert [f["sources"] for f in data["ctr02"]["findings"]] == [i["sources"] for i in items]
    assert [f["text_numbers"] for f in data["ctr02"]["findings"]] == [i["text_numbers"] for i in items]
    assert v2(loads_analysis(json.dumps(data)).findings) == items


@pytest.mark.integration
def test_a_file_saved_before_dat08_loads_with_sources_rebuilt_or_none(saved):
    _result, data = saved
    for item in data["ctr02"]["findings"]:
        del item["sources"], item["text_numbers"]
    items = v2(loads_analysis(json.dumps(data)).findings)
    computed, cogs_action, plain = items
    assert unordered(computed["sources"]) == unordered([RECEIVABLES, REVENUE])   # depuis ses inputs
    assert [s["type"] for s in cogs_action["sources"]] == ["none"]               # preuves perdues
    assert [s["type"] for s in plain["sources"]] == ["none"]
    assert_every_number_sourced_or_marked(items)


def _ctr02(index, **changes):
    def corrupt(data):
        data["ctr02"]["findings"][index].update(changes)
    return corrupt


_COGS_TEXT = "3 643 400 €"
_COGS_START = COGS_ACTION.index(_COGS_TEXT)
_COGS_NUMBER = {**GOOD_SOURCED, "text": _COGS_TEXT, "start": _COGS_START, "end": _COGS_START + len(_COGS_TEXT),
                "value": 3643400, "unit": "EUR"}
_TWELVE_START = "Relancer les 12 plus gros clients.".index("12")
_TWELVE_NUMBER = {**GOOD_NO_SOURCE, "text": "12", "start": _TWELVE_START, "end": _TWELVE_START + 2,
                  "value": 12, "unit": None}

CORRUPT_SOURCES = {
    "none_with_another_source": _ctr02(1, sources=[COGS, NONE_SOURCE]),
    "none_on_a_computed_finding": _ctr02(0, sources=[NONE_SOURCE]),
    "empty_sources": _ctr02(1, sources=[]),
    "unknown_source_type": _ctr02(1, sources=[{"type": "modele", "texte": "bilan.pdf"}]),
    "sources_not_a_list": _ctr02(1, sources="bilan.pdf"),
    "ref_out_of_range": _ctr02(1, text_numbers=[{**_COGS_NUMBER, "source_refs": [5]}]),
    "sourced_without_refs": _ctr02(1, text_numbers=[{**_COGS_NUMBER, "source_refs": []}]),
    "position_not_in_the_text": _ctr02(1, text_numbers=[{**_COGS_NUMBER, "start": 0}]),
    "no_source_without_reason": _ctr02(2, text_numbers=[{**_TWELVE_NUMBER, "reason": None}]),
    "text_numbers_not_a_list": _ctr02(1, text_numbers=_COGS_TEXT),
}


@pytest.mark.integration
@pytest.mark.parametrize("name", list(CORRUPT_SOURCES))
def test_a_forged_sources_block_gives_the_invalid_saved_message(saved, name):
    _result, data = saved
    data = copy.deepcopy(data)
    CORRUPT_SOURCES[name](data)
    with pytest.raises(ValueError, match=f"^{INVALID_SAVED_PREFIX} : "):
        loads_analysis(json.dumps(data))


# --- 12. Documentation ------------------------------------------------------------------------


@pytest.mark.contract
def test_d24_explains_the_reversal_of_d23_on_the_numbers_of_the_text():
    decisions = DECISIONS_FILE.read_text(encoding="utf-8")
    assert "| D24 |" in decisions
    assert "## D24." in decisions
    d24 = decisions.split("## D24.", 1)[1]
    assert "D23" in d24 and "text_numbers" in d24


@pytest.mark.contract
def test_the_contract_documents_text_numbers_and_the_typed_sources():
    contract = CONTRACT_FILE.read_text(encoding="utf-8")
    v2_part = contract.split("# Analysis contract v2 (CTR-02)", 1)[1]
    assert "text_numbers" in v2_part
    assert "Typed `sources` and `inputs` are DAT-08" not in v2_part
