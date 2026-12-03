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

# 1. Ratios du bilan fictif (Mirabel Équipements) calculés à la main à partir de data/bilan.pdf
#    Dettes court terme = concours bancaires courants + fournisseurs + fiscales et sociales + autres dettes
HAND_CHECKED_RATIOS = [
    # (ratio, formule avec les chiffres du bilan, valeur calculée à la main)
    # Exercice N (2025)
    ("croissance du CA N", "(5000000 - 4200000) / 4200000 * 100", 19.05),
    ("marge brute N", "(5000000 - 3643400) / 5000000 * 100", 27.13),
    ("marge d'exploitation N", "116600 / 5000000 * 100", 2.33),
    ("marge nette N", "67200 / 5000000 * 100", 1.34),
    ("rentabilité des capitaux propres N", "67200 / 681200 * 100", 9.86),
    ("autonomie financière N", "681200 / 1865000 * 100", 36.53),
    ("endettement N", "150000 / 681200", 0.22),
    ("liquidité générale N", "1555000 / (244500 + 599300 + 165000 + 25000)", 1.5),
    ("délai clients N", "1083000 / 5000000 * 365", 79.06),
    ("masse salariale / CA N", "700000 / 5000000 * 100", 14.0),
    # Exercice N-1 (2024) : pas de croissance du CA, le CA 2023 n'est pas dans le PDF
    ("marge brute N-1", "(4200000 - 2771500) / 4200000 * 100", 34.01),
    ("marge d'exploitation N-1", "323000 / 4200000 * 100", 7.69),
    ("marge nette N-1", "234000 / 4200000 * 100", 5.57),
    ("rentabilité des capitaux propres N-1", "234000 / 714000 * 100", 32.77),
    ("autonomie financière N-1", "714000 / 1462800 * 100", 48.81),
    ("endettement N-1", "200000 / 714000", 0.28),
    ("liquidité générale N-1", "1142800 / (368800 + 160000 + 20000)", 2.08),
    ("délai clients N-1", "527800 / 4200000 * 365", 45.87),
    ("masse salariale / CA N-1", "640000 / 4200000 * 100", 15.24),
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
        ToolCall(id="2", name="calculer", arguments={"formule": "67200 / 5000000 * 100"}),
        ToolCall(id="3", name="calculer", arguments={"formule": "150000 / 681200"}),
    ])

    constat_marge = {
        "type": "mauvais",
        "texte": "Marge nette N de 1,34 %.",
        "chiffre": "1.34 %",
        "formule": "67200 / 5000000 * 100",
        "source": "bilan.pdf, partie 1/1, résultat net et chiffre d'affaires",
    }
    constat_dette = {
        "type": "bon",
        "texte": "Endettement N faible : 0,22.",
        "chiffre": "0.22",
        "formule": "150000 / 681200",
        "source": "bilan.pdf, partie 1/1, emprunts bancaires et capitaux propres",
    }
    enregistrer = LLMResponse(text="Peu rentable mais peu endetté.", tool_calls=[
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

    result = CALCULATOR_TOOL.execute({"formule": "67200 / 681200 * 100"})
    assert result["resultat"] == 9.86


@pytest.mark.unit
@pytest.mark.unit
def test_calculer_refuses_numbers_written_with_spaces():
    # Le PDF écrit « 5 000 000 » : la calculatrice doit refuser les espaces
    with pytest.raises(CalculatorError):
        CALCULATOR_TOOL.execute({"formule": "5 000 000 / 2"})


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