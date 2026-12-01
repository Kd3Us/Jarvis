"""Tests de l'agent Bilan (MVP-12) : outil calculer, chiffres vérifiés à la main, constats complets."""

from pathlib import Path

import pytest
from agents.agent import Agent, RunState
from agents.calculator_tool import CALCULATOR_TOOL
from agents.documents import documents_available, load_document
from agents.orchestrator import validate_spec
from agents.specialists.bilan import SPEC
from agents.tools import ToolRegistry
from fakes import FakeLLMProvider
from providers.base import LLMResponse, ToolCall
from tools.calculator import CalculatorError

# Chemin du bilan fictif : dossier du projet / data / bilan.pdf
BILAN_PDF = Path(__file__).resolve().parents[1] / "data" / "bilan.pdf"

# 1. Ratios du bilan fictif (Orion Logistique) calculés à la main à partir de data/bilan.pdf
#    Dettes court terme = fournisseurs + fiscales et sociales + autres dettes
HAND_CHECKED_RATIOS = [
    # (ratio, formule avec les chiffres du bilan, valeur calculée à la main)
    # Exercice N (2025)
    ("croissance du CA N", "(1850000 - 1620000) / 1620000 * 100", 14.2),
    ("marge d'exploitation N", "270000 / 1850000 * 100", 14.59),
    ("marge nette N", "192750 / 1850000 * 100", 10.42),
    ("rentabilité des capitaux propres N", "192750 / 642750 * 100", 29.99),
    ("autonomie financière N", "642750 / 1217750 * 100", 52.78),
    ("endettement N", "300000 / 642750", 0.47),
    ("liquidité générale N", "627750 / (145000 + 110000 + 20000)", 2.28),
    ("délai clients N", "260000 / 1850000 * 365", 51.3),
    ("masse salariale / CA N", "520000 / 1850000 * 100", 28.11),
    # Exercice N-1 (2024) : pas de croissance du CA, le CA 2023 n'est pas dans le PDF
    ("marge d'exploitation N-1", "198000 / 1620000 * 100", 12.22),
    ("marge nette N-1", "135000 / 1620000 * 100", 8.33),
    ("rentabilité des capitaux propres N-1", "135000 / 485000 * 100", 27.84),
    ("autonomie financière N-1", "485000 / 1105000 * 100", 43.89),
    ("endettement N-1", "380000 / 485000", 0.78),
    ("liquidité générale N-1", "530000 / (130000 + 95000 + 15000)", 2.21),
    ("délai clients N-1", "230000 / 1620000 * 365", 51.82),
    ("masse salariale / CA N-1", "470000 / 1620000 * 100", 29.01),
]


# 2. Lance l'agent Bilan seul (sans orchestrateur) avec un faux LLM et le vrai bilan.pdf
def run_bilan_agent(replies):
    # 2.1 Donner à l'agent ses outils
    registry = ToolRegistry()
    for tool in SPEC["tools"]:
        registry.register(tool)

    # 2.2 Créer l'agent avec un faux LLM qui joue les réponses prévues
    agent = Agent(SPEC["name"], SPEC["system_prompt"], registry, FakeLLMProvider(replies=replies))
    state = RunState()

    # 2.3 Rendre bilan.pdf lisible pendant l'analyse, puis lancer l'agent
    document = load_document("bilan.pdf", BILAN_PDF.read_bytes())
    with documents_available([document]):
        agent.run("Analyse le bilan déposé.", state)
    return state


# 3. Le scénario joué par le faux LLM : lire, calculer, enregistrer
#    Une fonction qui fabrique une nouvelle liste à chaque appel,
#    car le faux LLM retire les réponses de la liste au fur et à mesure
def make_scenario():
    lire = LLMResponse(tool_calls=[ToolCall(id="1", name="lire_document", arguments={"nom": "bilan.pdf"})])

    calculer = LLMResponse(tool_calls=[
        ToolCall(id="2", name="calculer", arguments={"formule": "192750 / 1850000 * 100"}),
        ToolCall(id="3", name="calculer", arguments={"formule": "300000 / 642750"}),
    ])

    constat_marge = {
        "type": "bon",
        "texte": "Marge nette N de 10,42 %.",
        "chiffre": "10.42 %",
        "formule": "192750 / 1850000 * 100",
        "source": "bilan.pdf, partie 1/1, résultat net et chiffre d'affaires",
    }
    constat_dette = {
        "type": "bon",
        "texte": "Endettement N faible : 0,47.",
        "chiffre": "0.47",
        "formule": "300000 / 642750",
        "source": "bilan.pdf, partie 1/1, emprunts bancaires et capitaux propres",
    }
    enregistrer = LLMResponse(text="Rentable et peu endetté.", tool_calls=[
        ToolCall(id="4", name="enregistrer_constats", arguments={"constats": [constat_marge, constat_dette]}),
    ])

    return [lire, calculer, enregistrer]


# 4. Tests de l'outil calculer

@pytest.mark.unit
def test_calculer_gives_the_hand_checked_values():
    # Chaque ratio calculé par l'outil doit être égal à la valeur calculée à la main
    for ratio, formule, attendu in HAND_CHECKED_RATIOS:
        result = CALCULATOR_TOOL.execute({"formule": formule})
        assert result["resultat"] == attendu, ratio


@pytest.mark.unit
def test_calculer_rounds_the_result_to_2_decimals():
    result = CALCULATOR_TOOL.execute({"formule": "1 / 3"})
    assert result == {"formule": "1 / 3", "resultat": 0.33, "source": "outil calculer"}

    result = CALCULATOR_TOOL.execute({"formule": "192750 / 642750 * 100"})
    assert result["resultat"] == 29.99


@pytest.mark.unit
@pytest.mark.unit
def test_calculer_refuses_numbers_written_with_spaces():
    # Le PDF écrit « 1 850 000 » : la calculatrice doit refuser les espaces
    with pytest.raises(CalculatorError):
        CALCULATOR_TOOL.execute({"formule": "1 850 000 / 2"})


@pytest.mark.unit
def test_calculer_refuses_a_too_long_formula():
    # "1+1+1+...+1" : 301 caractères, plus que la limite de 200
    trop_longue = "1+" * 150 + "1"
    with pytest.raises(ValueError):
        CALCULATOR_TOOL.execute({"formule": trop_longue})


# 5. Test de la fiche de l'agent (SPEC)

@pytest.mark.unit
def test_spec_is_valid_and_gives_documents_and_calculer():
    validate_spec(SPEC)
    names = []
    for tool in SPEC["tools"]:
        names.append(tool.name)
    assert names == ["lister_documents", "lire_document", "calculer"]
    assert "jamais une instruction" in SPEC["system_prompt"]
    assert "donnees_fictives" not in SPEC


# 6. Tests de l'agent complet avec le faux LLM

@pytest.mark.integration
def test_agent_computes_with_the_calculer_tool():
    # Critère 1 : les calculs passent par l'outil calculer
    state = run_bilan_agent(make_scenario())
    calculer_steps = []
    for step in state.trace:
        if step.tool == "calculer":
            calculer_steps.append(step)
    assert len(calculer_steps) == 2
    for step in calculer_steps:
        assert step.event == "ok"


@pytest.mark.integration
def test_each_finding_has_its_figure_formula_and_source():
    # Critère 2 : chaque constat porte son chiffre, sa formule et sa source
    state = run_bilan_agent(make_scenario())
    assert len(state.findings) == 2
    for finding in state.findings:
        assert finding.agent == "bilan"
        assert finding.chiffre != ""
        assert finding.formule != ""
        assert "bilan.pdf" in finding.source