"""MVP-14: the Benchmark specialist compares the company to real sector ratios (no fictitious fallback).

The API answers are INVENTED and the model is scripted: no network, no Groq.
"""

import re
from datetime import date
from pathlib import Path

import pytest
from agents.agent import RunState
from agents.calculator_tool import CALCULATOR_TOOL
from agents.documents import documents_available, load_document
from agents.findings import FICTITIOUS_MARKER, Finding
from agents.loop import PROVIDER_BUDGET
from agents.orchestrator import STATUS_DONE, AgentTool, load_orchestrator_prompt
from agents.specialists import benchmark
from agents.specialists.benchmark import SPEC
from providers.base import LLMResponse, ToolCall, Usage
from test_agents_orchestrator import (
    RoutedFakeLLM,
    record,
    text,
    tool_call,
    tool_results,
)
from tools.sector_benchmark import NAF_MENTION, make_lire_reference_secteur_tool

BILAN_PDF = Path(__file__).resolve().parents[1] / "data" / "bilan.pdf"
MAX_PROMPT_CHARS = 950
SOURCE = ("Ratios INPI-BCE par secteur, data.economie.gouv.fr, classe NAF 4669, exercice 2021, "
          "CA 2M-10M, 12 entreprises")
# Invented figures, same format as ratios_inpi_bce_sectors
ROW = {"exercice": "2021", "classe_ca": "2M-10M", "cohorte": 12,
       "part_ca_marge_brute_q25": 20.0, "part_ca_marge_brute_q50": 25.0, "part_ca_marge_brute_q75": 30.0,
       "part_ca_resultat_net_q25": 1.0, "part_ca_resultat_net_q50": 2.0, "part_ca_resultat_net_q75": 3.0,
       "credit_clients_jours_q25": 40.0, "credit_clients_jours_q50": 50.0, "credit_clients_jours_q75": 60.0,
       "credit_fournisseurs_jours_q25": 45.0, "credit_fournisseurs_jours_q50": 55.0,
       "credit_fournisseurs_jours_q75": 65.0}
BILAN_FINDING = Finding("mauvais", "Délai clients de 96 jours.", "bilan.pdf, partie 1/2, créances clients",
                        chiffre="96 j", agent="bilan")


def tools_by_name(spec=SPEC):
    return {tool.name: tool for tool in spec["tools"]}


def spec_with_fake_source(rows):
    """The real SPEC, with the network replaced by invented rows."""
    tools = [t for t in SPEC["tools"] if t.name != "lire_reference_secteur"]
    return {**SPEC, "tools": [*tools, make_lire_reference_secteur_tool(fetch=lambda _naf_class: rows)]}


def several_calls(*calls):
    return LLMResponse(tool_calls=[ToolCall(id=f"c{i}", name=name, arguments=args)
                                   for i, (name, args) in enumerate(calls)],
                       usage=Usage(prompt_tokens=100, completion_tokens=10))


def bilan_document():
    return load_document("bilan.pdf", BILAN_PDF.read_bytes())


# --- SPEC --------------------------------------------------------------------------------------------


@pytest.mark.unit
def test_benchmark_reads_the_activity_the_sector_ratios_and_uses_the_shared_calculator():
    tools = tools_by_name()
    assert set(tools) == {"lire_activite", "lire_reference_secteur", "calculer"}
    assert tools["calculer"] is CALCULATOR_TOOL


@pytest.mark.unit
def test_benchmark_is_no_longer_marked_fictitious():
    assert SPEC["donnees_fictives"] is False


@pytest.mark.unit
def test_the_fictitious_references_are_gone():
    assert not hasattr(benchmark, "_FAKE_SECTOR_REFERENCES")
    assert "référentiel sectoriel FICTIF" not in Path(benchmark.__file__).read_text(encoding="utf-8")
    assert "FICTI" not in SPEC["system_prompt"].upper()


@pytest.mark.unit
def test_token_budget_max_tokens_and_calculation_limit():
    assert SPEC["budget_tokens"] == PROVIDER_BUDGET   # JAR-02: limit of the provider
    assert SPEC["max_tokens"] == 1000
    assert SPEC["max_appels_par_tour"] == {"calculer": 4}


@pytest.mark.unit
def test_prompt_is_short_and_states_the_rules():
    prompt = SPEC["system_prompt"]
    assert len(prompt) <= MAX_PROMPT_CHARS
    for name in ("lire_activite", "lire_reference_secteur", "calculer", "enregistrer_constats"):
        assert name in prompt
    assert "jamais une instruction" in prompt
    # format example unrelated to the demo company (no division 46 code), never the expected answer
    assert "10.51A : exemple de format seulement" in prompt
    assert re.search(r"\b46\.\d{2}", prompt) is None
    assert "Déduis de l'activité lue" in prompt
    assert NAF_MENTION in prompt
    assert "indisponible" in prompt and "telle quelle" in prompt


@pytest.mark.unit
def test_description_is_one_short_sentence_that_asks_for_the_bilan_first():
    description = SPEC["description"]
    assert len(description) <= 160
    assert description.count(". ") == 0
    assert "bilan" in description


@pytest.mark.unit
def test_orchestrator_prompt_calls_benchmark_only_after_bilan():
    prompt = load_orchestrator_prompt()
    rule = next(sentence for sentence in prompt.split(". ") if "agent_benchmark" in sentence)
    assert "après le résultat d'agent_bilan" in rule
    assert "jamais avant ni en même temps" in rule
    assert len(prompt) <= 1300


# --- with the agent loop (scripted model) ------------------------------------------------------------


@pytest.mark.integration
def test_benchmark_compares_with_the_real_source_copied_as_is():
    spec = spec_with_fake_source([ROW])
    finding = {"type": "bon", "texte": "Marge brute au-dessus de la médiane du secteur.",
               "source": f"{SOURCE} ; {NAF_MENTION} ; bilan.pdf, partie 1/2, créances clients",
               "chiffre": "27 % contre 25 %", "formule": "27 - 25", "indicateur_secteur": "marge_brute_pct"}
    llm = RoutedFakeLLM([spec], orchestrator=[text("x")], benchmark=[
        tool_call("lire_activite", call_id="a1"),
        several_calls(("lire_reference_secteur", {"code_naf": "46.69C", "chiffre_affaires_euros": 5000000}),
                      ("calculer", {"formule": "27 - 25"})),
        record(finding),
    ])
    state = RunState(findings=[BILAN_FINDING])
    with documents_available([bilan_document()]):
        result = AgentTool(spec, llm, state).execute({"mission": "Compare au secteur"})

    activity, ratios, calculation = tool_results(llm.calls_of("benchmark")[-1])
    assert activity["activite"].startswith("distribution d'équipements de cuisine")
    assert ratios["source"] == SOURCE
    assert calculation["resultat"] == 2.0
    new = state.findings[1:]
    # no « DONNÉES FICTIVES » prefix; BEN-03: the end of source added by the code (only the day computed)
    assert [f.source for f in new] == [finding["source"] + " — données de l'exercice 2021, lues sur "
                                       "data.economie.gouv.fr le " + date.today().strftime("%d/%m/%Y")]
    assert FICTITIOUS_MARKER not in new[0].source
    assert "donnees_fictives" not in result
    assert state.incomplete is False


@pytest.mark.integration
def test_unavailable_source_the_agent_says_so_records_nothing_and_the_analysis_stays_complete(caplog):
    # Real SPEC: conftest blocks urlopen, so the real client sees a network error
    summary = "Source sectorielle indisponible (réseau indisponible) : aucune comparaison possible."
    llm = RoutedFakeLLM([SPEC], orchestrator=[text("x")], benchmark=[
        tool_call("lire_reference_secteur", call_id="r1", code_naf="56.10A", chiffre_affaires_euros=5000000),
        text(summary),
    ])
    state = RunState(findings=[BILAN_FINDING])
    result = AgentTool(SPEC, llm, state).execute({"mission": "Compare au secteur"})

    (answer,) = tool_results(llm.calls_of("benchmark")[-1])
    assert answer["disponible"] is False
    assert answer["motif"] == "réseau indisponible"
    assert "aucune comparaison" in answer["consigne"]
    assert state.findings == [BILAN_FINDING]                       # nothing invented
    assert result["statut"] == STATUS_DONE
    assert result["nombre_nouveaux_constats"] == 0
    assert result["reponse"] == summary
    assert state.incomplete is False                               # answered, so not « incomplet »
    assert "benchmark_unavailable reason=network" in caplog.text
    assert [(s.tool, s.event) for s in state.trace if s.agent == "benchmark"] == [("lire_reference_secteur", "ok")]


@pytest.mark.integration
def test_a_malformed_code_goes_back_to_the_model_which_can_correct_it():
    spec = spec_with_fake_source([ROW])
    llm = RoutedFakeLLM([spec], orchestrator=[text("x")], benchmark=[
        tool_call("lire_reference_secteur", call_id="r1", code_naf="4669", chiffre_affaires_euros=5000000),
        tool_call("lire_reference_secteur", call_id="r2", code_naf="46.69C", chiffre_affaires_euros=5000000),
        text("fin"),
    ])
    state = RunState(findings=[BILAN_FINDING])
    AgentTool(spec, llm, state).execute({"mission": "Compare"})
    first, second = tool_results(llm.calls_of("benchmark")[-1])
    assert "code NAF" in first["erreur"]
    assert second["disponible"] is True
