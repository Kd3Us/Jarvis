"""DAT-06 : créances clients en jours de CA, formulation honnête et effet sur la trésorerie.

- L'indicateur ``efficiency.receivables_days`` est un agrégat (solde de clôture des créances
  rapporté au CA) : il est nommé « (agrégé) » et son explication vient en tête des hypothèses.
- ``indicators.cash.cash_tied_up(CA, jours_avant, jours_après)`` = CA / 365 × écart de jours, en
  Decimal, arrondi à 2 décimales (demi loin de zéro).
- ``calculer(efficiency.receivables_days, n)`` renvoie un bloc ``effet_tresorerie`` calculé par le
  code entre N-1 et N, à chiffre d'affaires constant : « trésorerie immobilisée » si le montant est
  positif, « trésorerie libérée » s'il est négatif, aucun bloc s'il est nul.
- Le montant est une preuve du registre DAT-08 avec les 4 lignes du bilan comme sources.
- Ni l'interface, ni les prompts, ni la fiche interpretation_ratios.md ne disent « délai moyen de
  paiement client » ou « délai de règlement » ; les délais CRM (autre donnée) ne sont pas renommés.
"""

from __future__ import annotations

import copy
import csv
import json
import re
from decimal import Decimal
from pathlib import Path

import pytest
from agents.calculator_tool import BILAN_CALCULATOR_TOOL, balance_sheet_available
from agents.evidence import SOURCED, indicator_evidence, match_numbers
from indicators import REGISTRY, compute
from tools.calculator import Calculator

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
PROMPT = ROOT / "backend" / "prompts" / "balance_sheet_indicators.md"
RATIO_SHEET = ROOT / "data" / "internal" / "interpretation_ratios.md"
CRM = ROOT / "data" / "internal" / "crm_clients.csv"

RECEIVABLES_DAYS = "efficiency.receivables_days"
NET_MARGIN = "profitability.net_margin_pct"
RECEIVABLES = "balance_sheet.assets.trade_receivables"
REVENUE = "income_statement.revenue"
BLOCK = "effet_tresorerie"
CONSTANT_REVENUE = "à chiffre d'affaires constant"
TIED_UP = "trésorerie immobilisée"
RELEASED = "trésorerie libérée"

# Les deux expressions interdites pour cet indicateur (et leurs variantes d'accord)
FORBIDDEN = re.compile(
    r"d[ée]lais?\s+moyens?\s+de\s+paiement\s+(?:des\s+|du\s+)?clients?"
    r"|d[ée]lais?\s+de\s+r[èe]glement",
    re.IGNORECASE)

# Mirabel (fixture complète) : créances 1 083 000 / 527 800, CA 5 000 000 / 4 200 000.
# Jours exacts : 1 083 000 − 527 800 × 5 000 000 / 4 200 000 = 454 666,67 €.
MIRABEL_AMOUNT = 454666.67


# --- aides ------------------------------------------------------------------------------------


def load(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


@pytest.fixture
def complete() -> dict:
    return load("balance_sheet_complete")


def with_value(sheet: dict, path: str, period: str, value: float) -> dict:
    sheet = copy.deepcopy(sheet)
    node = sheet
    for key in path.split("."):
        node = node[key]
    node[period] = {**node[period], "value": value}
    return sheet


def missing(sheet: dict, path: str, period: str) -> dict:
    sheet = copy.deepcopy(sheet)
    node = sheet
    for key in path.split("."):
        node = node[key]
    node[period] = {"status": "missing", "value": None, "source": None,
                    "reason": "absent du document (test)"}
    return sheet


def run(sheet: dict, **arguments) -> dict:
    with balance_sheet_available(sheet):
        return BILAN_CALCULATOR_TOOL.execute(arguments)


def balance_sources(sheet: dict) -> list[dict]:
    """Les 4 lignes lues : créances et CA, en N et en N-1."""
    sources = []
    for path in (RECEIVABLES, REVENUE):
        for period in ("n", "n_minus_1"):
            node = sheet
            for key in path.split("."):
                node = node[key]
            entry = node[period]
            sources.append({"type": "balance_sheet", "document": sheet["document"]["source_file"],
                            "page": entry["source"]["page"], "label": entry["source"]["label"],
                            "fictitious": False})
    return sources


def key(source: dict) -> str:
    return json.dumps(source, sort_keys=True, ensure_ascii=False)


# --- 1. fonction pure cash_tied_up ---------------------------------------------------------------


@pytest.mark.unit
def test_cash_tied_up_45_days_against_79_days():
    from indicators.cash import cash_tied_up

    # 5 000 000 / 365 × (79 − 45) = 170 000 000 / 365 = 465 753,4246…
    assert cash_tied_up(5_000_000, 45, 79) == Decimal("465753.42")


@pytest.mark.unit
def test_cash_tied_up_is_negative_when_the_days_go_down():
    from indicators.cash import cash_tied_up

    assert cash_tied_up(5_000_000, 79, 45) == Decimal("-465753.42")


@pytest.mark.unit
def test_cash_tied_up_is_zero_without_gap():
    from indicators.cash import cash_tied_up

    assert cash_tied_up(5_000_000, 60, 60) == Decimal(0)


@pytest.mark.unit
def test_cash_tied_up_computes_in_decimal_and_rounds_half_up():
    from indicators.cash import cash_tied_up

    result = cash_tied_up(Decimal(5000000), Decimal("45.87"), Decimal("79.06"))
    assert isinstance(result, Decimal)
    assert result == Decimal("454657.53")   # 5 000 000 × 33,19 / 365 = 454 657,5342…
    assert cash_tied_up(365, 0, Decimal("0.005")) == Decimal("0.01")   # demi loin de zéro


@pytest.mark.unit
@pytest.mark.parametrize("revenue", [0, -1, -5_000_000])
def test_cash_tied_up_refuses_a_revenue_not_positive(revenue):
    from indicators.cash import cash_tied_up

    with pytest.raises(ValueError):
        cash_tied_up(revenue, 45, 79)


@pytest.mark.unit
@pytest.mark.parametrize("arguments", [
    (float("nan"), 45, 79), (float("inf"), 45, 79),
    (5_000_000, float("nan"), 79), (5_000_000, 45, float("inf")),
])
def test_cash_tied_up_refuses_a_non_finite_number(arguments):
    from indicators.cash import cash_tied_up

    with pytest.raises(ValueError):
        cash_tied_up(*arguments)


# --- 2. nom et explication de l'indicateur -------------------------------------------------------


@pytest.mark.unit
def test_receivables_days_is_named_aggregate():
    indicator = REGISTRY[RECEIVABLES_DAYS]
    assert indicator.name_en == "Receivable days (aggregate)"
    assert indicator.name_fr == "Créances clients en jours de chiffre d'affaires (agrégé)"


@pytest.mark.unit
def test_explanation_comes_first_in_the_assumptions(complete):
    explanation = REGISTRY[RECEIVABLES_DAYS].assumptions[0]
    assert "solde" in explanation and "clôture" in explanation
    assert "agrégat" in explanation
    assert "facture par facture" in explanation
    # le constat reçoit les hypothèses du calcul : l'explication y est aussi en tête
    assert compute(RECEIVABLES_DAYS, complete).assumptions[0] == explanation


@pytest.mark.unit
def test_assumptions_say_the_cash_amount_is_at_constant_revenue_and_not_vat_corrected():
    assumptions = " ".join(REGISTRY[RECEIVABLES_DAYS].assumptions)
    assert CONSTANT_REVENUE in assumptions
    assert "TVA" in assumptions
    assert "HT" in assumptions and "TTC" in assumptions


# --- 3. effet sur la trésorerie renvoyé par calculer ---------------------------------------------


@pytest.mark.unit
def test_calculer_gives_tied_up_cash_on_mirabel(complete):
    block = run(complete, indicator_id=RECEIVABLES_DAYS)[BLOCK]
    assert block["sens"] == TIED_UP
    assert block["montant"] == MIRABEL_AMOUNT
    assert block["unite"] == "EUR"
    assert CONSTANT_REVENUE in block["formulation"]
    assert TIED_UP in block["formulation"]


@pytest.mark.unit
def test_calculer_formula_of_the_cash_effect_gives_the_amount(complete):
    block = run(complete, indicator_id=RECEIVABLES_DAYS)[BLOCK]
    signed = Calculator().calculate(block["formule"])
    assert signed > 0
    assert round(signed, 2) == block["montant"]


@pytest.mark.unit
def test_calculer_gives_released_cash_when_receivables_days_go_down(complete):
    # créances N 400 000 : 400 000 − 628 333,33 = −228 333,33
    sheet = with_value(complete, RECEIVABLES, "n", 400000)
    block = run(sheet, indicator_id=RECEIVABLES_DAYS)[BLOCK]
    assert block["sens"] == RELEASED
    assert block["montant"] == 228333.33          # montant écrit sans signe, le sens le porte
    assert RELEASED in block["formulation"] and CONSTANT_REVENUE in block["formulation"]
    assert TIED_UP not in block["formulation"]
    assert round(Calculator().calculate(block["formule"]), 2) == -228333.33


@pytest.mark.unit
def test_calculer_gives_no_cash_effect_without_gap(complete):
    # N identique à N-1 : même nombre de jours, aucun effet à mentionner
    sheet = with_value(complete, RECEIVABLES, "n", 527800)
    sheet = with_value(sheet, REVENUE, "n", 4200000)
    result = run(sheet, indicator_id=RECEIVABLES_DAYS)
    assert result["ecart"] == 0
    assert BLOCK not in result


@pytest.mark.unit
def test_no_cash_effect_for_the_previous_year(complete):
    assert BLOCK not in run(complete, indicator_id=RECEIVABLES_DAYS, period="n_minus_1")


@pytest.mark.unit
def test_no_cash_effect_when_the_previous_year_is_not_computable(complete):
    sheet = missing(complete, RECEIVABLES, "n_minus_1")
    result = run(sheet, indicator_id=RECEIVABLES_DAYS)
    assert "resultat" in result
    assert BLOCK not in result


@pytest.mark.unit
def test_no_cash_effect_for_another_indicator(complete):
    assert BLOCK not in run(complete, indicator_id=NET_MARGIN)


# --- 4. montant sourcé au sens de DAT-08 ---------------------------------------------------------


@pytest.mark.unit
def test_cash_amount_is_evidence_with_the_four_balance_sheet_lines(complete):
    found = [e for e in indicator_evidence(RECEIVABLES_DAYS, complete)
             if abs(e.number) == MIRABEL_AMOUNT]
    assert len(found) == 1
    evidence = found[0]
    assert evidence.unit == "EUR"
    assert evidence.indicator_id == RECEIVABLES_DAYS
    assert {key(s) for s in evidence.sources} == {key(s) for s in balance_sources(complete)}


@pytest.mark.unit
@pytest.mark.parametrize("written", ["454 666,67 €", "455 k€"])
def test_a_text_quoting_the_cash_amount_is_sourced(complete, written):
    text = (f"Les créances clients immobilisent {written} de trésorerie supplémentaire "
            f"{CONSTANT_REVENUE}.")
    matches = match_numbers(text, indicator_evidence(RECEIVABLES_DAYS, complete), RECEIVABLES_DAYS)
    amount = [m for m in matches if m.number.unit == "EUR"]
    assert len(amount) == 1, matches
    assert amount[0].status == SOURCED
    assert {key(s) for s in amount[0].sources} == {key(s) for s in balance_sources(complete)}


@pytest.mark.unit
def test_no_cash_evidence_for_another_indicator(complete):
    assert not [e for e in indicator_evidence(NET_MARGIN, complete) if abs(e.number) == MIRABEL_AMOUNT]


# --- 5. prompt Bilan -------------------------------------------------------------------------------


@pytest.mark.unit
def test_bilan_prompt_uses_the_new_name():
    row = next(line for line in PROMPT.read_text(encoding="utf-8").splitlines()
               if f"`{RECEIVABLES_DAYS}`" in line)
    assert REGISTRY[RECEIVABLES_DAYS].name_fr in row


@pytest.mark.unit
def test_bilan_prompt_forbids_presenting_it_as_the_time_customers_take_to_pay():
    prompt = PROMPT.read_text(encoding="utf-8")
    assert "jamais le temps que mettent les clients à payer" in prompt


@pytest.mark.unit
def test_bilan_prompt_tells_how_to_write_the_cash_effect():
    prompt = PROMPT.read_text(encoding="utf-8")
    assert BLOCK in prompt
    for words in (CONSTANT_REVENUE, TIED_UP, RELEASED):
        assert words in prompt, words


# --- 6. vocabulaire : interface, prompts, fiche des ratios ---------------------------------------


def scanned_files() -> list[Path]:
    files = sorted((ROOT / "backend" / "prompts").glob("*.md"))
    files += sorted((ROOT / "backend" / "agents" / "specialists").glob("*.py"))
    files += [p for p in sorted((ROOT / "frontend" / "src").rglob("*"))
              if p.suffix in {".ts", ".tsx", ".js", ".jsx", ".html", ".css", ".json"}]
    files += [ROOT / "frontend" / "index.html", ROOT / "backend" / "indicators" / "registry.py",
              ROOT / "backend" / "agents" / "calculator_tool.py", RATIO_SHEET]
    return files


@pytest.mark.unit
def test_scanned_files_exist():
    files = scanned_files()
    assert RATIO_SHEET in files and PROMPT in files
    assert all(path.is_file() for path in files)


@pytest.mark.unit
@pytest.mark.parametrize("path", scanned_files(), ids=lambda p: p.relative_to(ROOT).as_posix())
def test_forbidden_wording_is_absent(path):
    text = path.read_text(encoding="utf-8")
    found = FORBIDDEN.findall(text)
    assert not found, f"{path.relative_to(ROOT)}: {found}"


@pytest.mark.unit
def test_forbidden_wording_is_absent_from_the_names_and_from_calculer(complete):
    indicator = REGISTRY[RECEIVABLES_DAYS]
    texts = [indicator.name_fr, indicator.name_en, *indicator.assumptions,
             json.dumps(run(complete, indicator_id=RECEIVABLES_DAYS), ensure_ascii=False)]
    for text in texts:
        assert not FORBIDDEN.search(text), text


@pytest.mark.unit
def test_ratio_sheet_section_is_renamed_and_keeps_its_formula():
    sheet = RATIO_SHEET.read_text(encoding="utf-8")
    assert "## Créances clients en jours de CA (agrégé)" in sheet
    section = sheet.split("## Créances clients en jours de CA (agrégé)", 1)[1].split("\n## ", 1)[0]
    assert "créances clients / CA TTC" in section          # cité par le RAG (test_rag_index)
    assert "crm_clients.csv" in section                    # les délais par client : le CRM
    assert "DSO" not in sheet


@pytest.mark.unit
def test_crm_payment_delays_keep_their_names():
    with open(CRM, encoding="utf-8") as f:
        header = next(csv.reader(f))
    for column in ("conditions_paiement_jours", "delai_paiement_moyen_n_1_jours",
                   "delai_paiement_moyen_n_jours"):
        assert column in header
    interne = (ROOT / "backend" / "agents" / "specialists" / "interne.py").read_text(encoding="utf-8")
    assert "délais de paiement" in interne


# --- 7. documentation ------------------------------------------------------------------------------


@pytest.mark.unit
def test_docs_say_per_customer_analysis_needs_invoice_level_data():
    docs = " ".join(p.read_text(encoding="utf-8")
                    for p in (ROOT / "README.md", ROOT / "docs" / "ARCHITECTURE.md"))
    assert "facture par facture" in docs
    assert re.search(r"(?i)feuille de route|roadmap", docs)


@pytest.mark.unit
def test_decisions_and_contract_document_dat06():
    decisions = (ROOT / "docs" / "DECISIONS.md").read_text(encoding="utf-8")
    assert re.search(r"^## D25\..*$", decisions, re.MULTILINE)
    assert "DAT-06" in decisions
    contract = (ROOT / "docs" / "API_CONTRACT.md").read_text(encoding="utf-8")
    assert BLOCK in contract
    assert "Receivable days (aggregate)" in contract
