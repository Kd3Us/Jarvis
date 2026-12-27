"""BEN-01: which NAF code the Benchmark uses, and the « Limites » sentence of each case. No network.

1. choose_naf: typed code > Sirene code (typed SIREN/SIRET, else the document's) > agent proposal.
   A Sirene code not guaranteed in NAF rev. 2 (consulted from 2027-01-01) is never given to the
   Benchmark. A document that says it is fictitious gets no Sirene data.
2. « Limites »: NAF_LINE and the agent's mention stay word for word when the code comes from the
   agent; the new sentences carry new CTR-02 codes (added, none removed).
3. Benchmark: the code given by the code reaches its task, lire_reference_secteur refuses any other.
4. run_analysis(naf_choice=...): sentences and structured limits; nothing changes without it.
"""

import json
from datetime import date
from pathlib import Path

import pytest
from agents.agent import RunState
from agents.findings import Finding
from agents.limits import LIMIT_CODES, NAF_LINE, AnalysisLimits, limits_sentences
from agents.naf_choice import (
    CEASED_LINE,
    FICTITIOUS_DOCUMENT_CODE,
    FICTITIOUS_DOCUMENT_LINE,
    LOOKUP_FAILED_LINE,
    NAF_GIVEN_INSTRUCTION,
    NAF_LOOKUP_FAILED_CODE,
    NAF_NOT_REV2_CODE,
    NAF_NOT_REV2_LINE,
    NAF_SIRENE_CODE,
    NAF_USER_CODE,
    ORIGIN_AGENT,
    ORIGIN_SIRENE,
    ORIGIN_USER,
    SIREN_MISMATCH_CODE,
    SIREN_MISMATCH_LINE,
    SIRENE_NAF_LINE,
    USER_NAF_LINE,
    InvalidNafCode,
    NafChoice,
    choose_naf,
    current_naf_choice,
    naf_available,
    validate_naf_code,
)
from agents.orchestrator import (
    NAF_KEY,
    REVENUE_N_KEY,
    AgentTool,
    run_analysis,
    validate_spec,
)
from agents.specialists import benchmark
from company_fakes import (
    FIRST_UNGUARANTEED_DAY,
    LA_POSTE_SIREN,
    LA_POSTE_SIRET,
    Clock,
    FakeFetch,
    Today,
    la_poste_fields,
)
from externals_api.base_api import ExternalApiError
from extraction.document_company import DocumentCompany
from services.company_lookup import CompanyLookup
from test_agents_orchestrator import RoutedFakeLLM, record, spec, text, tool_call
from test_limits import ANSWER, GROWTH, REAL, SECTOR
from test_sector_benchmark_tool import ROWS
from test_sector_benchmark_tool import FakeFetch as FakeSectorFetch
from tools.sector_benchmark import (
    NAF_MENTION,
    SIRENE_NAF_MENTION,
    USER_NAF_MENTION,
    make_lire_reference_secteur_tool,
)

ROOT = Path(__file__).resolve().parents[1]
REAL_DOCUMENT = DocumentCompany(siren=None, fictitious=False)
FICTITIOUS_DOCUMENT = DocumentCompany(siren=None, fictitious=True)
OTHER_SIREN = "552100554"


def lookup_with(answers=None, error=None, today=None):
    fetch = FakeFetch(answers if answers is not None else {LA_POSTE_SIREN: la_poste_fields(),
                                                           LA_POSTE_SIRET: la_poste_fields(),
                                                           OTHER_SIREN: la_poste_fields(siren=OTHER_SIREN)},
                      error=error)
    return CompanyLookup(fetch=fetch, clock=Clock(), today=today or Today()), fetch


def texts(choice: NafChoice) -> list[str]:
    return [limit["text"] for limit in choice.limits]


def codes(choice: NafChoice) -> list[str]:
    return [limit["code"] for limit in choice.limits]


# --- 1. typed NAF code -------------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize(("raw", "expected"), [("46.69C", "46.69C"), (" 46.69C ", "46.69C"), ("46.69c", "46.69C")])
def test_a_typed_naf_code_is_cleaned(raw, expected):
    assert validate_naf_code(raw) == expected


@pytest.mark.security
@pytest.mark.parametrize("raw", ["", "4669", "46.69", "4669C", "46-69C", "46.69CC", "46.69C\n46.69D",
                                 '46.69C" OR 1=1', None, 4669])
def test_a_typed_naf_code_of_another_format_is_refused(raw):
    with pytest.raises(InvalidNafCode) as error:
        validate_naf_code(raw)
    assert "00.00A" in str(error.value)


# --- 1. priority ---------------------------------------------------------------------------------------


@pytest.mark.unit
def test_a_typed_code_wins_and_no_lookup_is_made():
    lookup, fetch = lookup_with()
    choice = choose_naf("46.69C", LA_POSTE_SIREN, DocumentCompany(siren=OTHER_SIREN, fictitious=False), lookup)
    assert (choice.code, choice.origin) == ("46.69C", ORIGIN_USER)
    assert fetch.calls == []
    assert choice.limits == ({"code": NAF_USER_CODE, "text": USER_NAF_LINE.format(code="46.69C")},)
    assert texts(choice) == ["Code NAF 46.69C saisi par l'utilisateur : non vérifié auprès du répertoire Sirene."]


@pytest.mark.unit
def test_a_typed_code_is_used_even_for_a_fictitious_document():
    lookup, fetch = lookup_with()
    choice = choose_naf("46.69C", None, FICTITIOUS_DOCUMENT, lookup)
    assert (choice.code, choice.origin) == ("46.69C", ORIGIN_USER)
    assert codes(choice) == [NAF_USER_CODE]
    assert fetch.calls == []


@pytest.mark.unit
def test_a_typed_siren_gives_the_sirene_code():
    lookup, fetch = lookup_with()
    choice = choose_naf(None, LA_POSTE_SIREN, REAL_DOCUMENT, lookup)
    assert (choice.code, choice.origin) == ("53.10Z", ORIGIN_SIRENE)
    assert fetch.calls == [LA_POSTE_SIREN]
    assert texts(choice) == [
        ("Code NAF 53.10Z lu dans le répertoire Sirene (API Recherche d'entreprises) le 27/12/2026 : "
         "activité principale déclarée, qui peut différer de l'activité réelle.")]
    assert texts(choice) == [SIRENE_NAF_LINE.format(code="53.10Z", date="27/12/2026")]
    assert codes(choice) == [NAF_SIRENE_CODE]


@pytest.mark.unit
def test_a_typed_siret_is_looked_up_as_a_siret():
    lookup, fetch = lookup_with()
    assert choose_naf(None, "356 000 000 00048", REAL_DOCUMENT, lookup).origin == ORIGIN_SIRENE
    assert fetch.calls == [LA_POSTE_SIRET]


@pytest.mark.unit
def test_without_a_typed_siren_the_siren_of_the_document_is_used():
    lookup, fetch = lookup_with()
    choice = choose_naf(None, None, DocumentCompany(siren=LA_POSTE_SIREN, fictitious=False), lookup)
    assert (choice.code, choice.origin) == ("53.10Z", ORIGIN_SIRENE)
    assert fetch.calls == [LA_POSTE_SIREN]


@pytest.mark.unit
def test_a_typed_siren_different_from_the_document_wins_and_is_said():
    lookup, fetch = lookup_with()
    choice = choose_naf(None, LA_POSTE_SIREN, DocumentCompany(siren=OTHER_SIREN, fictitious=False), lookup)
    assert fetch.calls == [LA_POSTE_SIREN]
    assert codes(choice) == [SIREN_MISMATCH_CODE, NAF_SIRENE_CODE]
    assert texts(choice)[0] == SIREN_MISMATCH_LINE == (
        "SIREN saisi différent de celui du document : le SIREN saisi a été utilisé.")


@pytest.mark.unit
def test_a_siret_of_the_document_siren_is_no_mismatch():
    lookup, _ = lookup_with()
    choice = choose_naf(None, LA_POSTE_SIRET, DocumentCompany(siren=LA_POSTE_SIREN, fictitious=False), lookup)
    assert SIREN_MISMATCH_CODE not in codes(choice)


@pytest.mark.unit
def test_nothing_typed_and_no_siren_leaves_the_agent_without_any_sentence():
    lookup, fetch = lookup_with()
    choice = choose_naf(None, None, REAL_DOCUMENT, lookup)
    assert choice == NafChoice(code=None, origin=ORIGIN_AGENT, limits=())
    assert fetch.calls == []


@pytest.mark.unit
def test_no_document_information_at_all_is_accepted():
    lookup, _ = lookup_with()
    assert choose_naf(None, LA_POSTE_SIREN, None, lookup).origin == ORIGIN_SIRENE
    assert choose_naf(None, None, None, lookup).origin == ORIGIN_AGENT


@pytest.mark.unit
def test_a_ceased_company_adds_its_sentence():
    lookup, _ = lookup_with({LA_POSTE_SIREN: la_poste_fields(etat_administratif="C")})
    choice = choose_naf(None, LA_POSTE_SIREN, REAL_DOCUMENT, lookup)
    assert choice.origin == ORIGIN_SIRENE
    assert texts(choice)[-1] == CEASED_LINE == "Entreprise cessée selon Sirene."
    assert codes(choice) == [NAF_SIRENE_CODE, NAF_SIRENE_CODE]


# --- 1. fictitious document guard ----------------------------------------------------------------------


@pytest.mark.security
@pytest.mark.parametrize("typed", [LA_POSTE_SIREN, None])
def test_no_sirene_data_is_attached_to_a_fictitious_document(typed):
    lookup, fetch = lookup_with()
    choice = choose_naf(None, typed, DocumentCompany(siren=LA_POSTE_SIREN, fictitious=True), lookup)
    assert fetch.calls == []
    assert (choice.code, choice.origin) == (None, ORIGIN_AGENT)
    assert choice.limits == ({"code": FICTITIOUS_DOCUMENT_CODE, "text": FICTITIOUS_DOCUMENT_LINE},)
    assert FICTITIOUS_DOCUMENT_LINE == ("Document déclaré fictif : aucune donnée Sirene n'a été rattachée "
                                        "à cette analyse.")


@pytest.mark.unit
def test_the_demo_without_anything_typed_has_no_extra_sentence():
    lookup, fetch = lookup_with()
    assert choose_naf(None, None, FICTITIOUS_DOCUMENT, lookup).limits == ()
    assert fetch.calls == []


# --- 1. NAF 2025: code not guaranteed in rev. 2 ---------------------------------------------------------


@pytest.mark.unit
def test_from_2027_the_sirene_code_is_not_given_to_the_benchmark():
    lookup, _ = lookup_with(today=Today(FIRST_UNGUARANTEED_DAY))
    choice = choose_naf(None, LA_POSTE_SIREN, REAL_DOCUMENT, lookup)
    assert (choice.code, choice.origin) == (None, ORIGIN_AGENT)
    assert codes(choice) == [NAF_NOT_REV2_CODE]
    assert texts(choice) == [NAF_NOT_REV2_LINE.format(code="53.10Z", date="01/01/2027")]
    assert texts(choice) == [
        ("Code NAF 53.10Z lu dans le répertoire Sirene le 01/01/2027 : nomenclature non garantie en NAF rév. 2, "
         "celle des ratios sectoriels ; il n'a pas été transmis au Benchmark.")]


@pytest.mark.unit
def test_from_2027_a_typed_code_still_wins():
    lookup, fetch = lookup_with(today=Today(FIRST_UNGUARANTEED_DAY))
    assert choose_naf("46.69C", LA_POSTE_SIREN, REAL_DOCUMENT, lookup).code == "46.69C"
    assert fetch.calls == []


# --- 1. lookup failures --------------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize(("error", "answers", "reason"), [
    (ExternalApiError("timeout", "délai dépassé"), None, "service indisponible"),
    (ExternalApiError("http_503", "erreur HTTP 503"), None, "service indisponible"),
    (ExternalApiError("rate_limit", "trop de requêtes (HTTP 429)"), None, "trop de recherches en peu de temps"),
    (ExternalApiError("invalid", "réponse illisible"), None, "réponse illisible"),
    (None, {}, "entreprise introuvable ou non diffusible"),
    (None, {LA_POSTE_SIREN: la_poste_fields(activite_principale="51.4S")}, "code NAF non reconnu"),
])
def test_a_failed_lookup_falls_back_to_the_agent_and_says_why(error, answers, reason):
    lookup, _ = lookup_with(answers=answers, error=error)
    choice = choose_naf(None, LA_POSTE_SIREN, REAL_DOCUMENT, lookup)
    assert (choice.code, choice.origin) == (None, ORIGIN_AGENT)
    assert choice.limits == ({"code": NAF_LOOKUP_FAILED_CODE, "text": LOOKUP_FAILED_LINE.format(reason=reason)},)
    assert LOOKUP_FAILED_LINE.format(reason="service indisponible") == (
        "Recherche du code NAF officiel impossible (service indisponible).")


@pytest.mark.security
def test_no_sentence_contains_the_siren():
    cases = [
        choose_naf(None, LA_POSTE_SIREN, DocumentCompany(siren=OTHER_SIREN, fictitious=False), lookup_with()[0]),
        choose_naf(None, LA_POSTE_SIREN, REAL_DOCUMENT, lookup_with(error=ExternalApiError("timeout", "x"))[0]),
        choose_naf(None, LA_POSTE_SIREN, REAL_DOCUMENT, lookup_with(today=Today(FIRST_UNGUARANTEED_DAY))[0]),
    ]
    for choice in cases:
        assert not any(LA_POSTE_SIREN in t or OTHER_SIREN in t for t in texts(choice))


# --- 2. « Limites » sentences --------------------------------------------------------------------------


def benchmark_finding():
    return Finding("mauvais", "Délai clients au-dessus de la médiane.", SECTOR["source"], agent="benchmark")


@pytest.mark.unit
def test_the_agent_sentence_is_unchanged_by_default():
    assert limits_sentences(AnalysisLimits(findings=[benchmark_finding()]))[0] == NAF_LINE


@pytest.mark.unit
@pytest.mark.parametrize("origin", [ORIGIN_USER, ORIGIN_SIRENE])
def test_a_code_given_by_the_code_replaces_the_agent_sentence(origin):
    line = "Code NAF 46.69C saisi par l'utilisateur : non vérifié auprès du répertoire Sirene."
    sentences = limits_sentences(AnalysisLimits(findings=[benchmark_finding()], naf_origin=origin, naf_lines=[line]))
    assert NAF_LINE not in sentences
    assert sentences[0] == line
    assert sentences[1].startswith("Ratios sectoriels de l'exercice 2021")


@pytest.mark.unit
def test_with_the_agent_code_the_failure_sentence_comes_before_the_agent_one():
    failed = LOOKUP_FAILED_LINE.format(reason="service indisponible")
    sentences = limits_sentences(AnalysisLimits(findings=[benchmark_finding()], naf_origin=ORIGIN_AGENT,
                                                naf_lines=[failed]))
    assert sentences[:2] == [failed, NAF_LINE]


@pytest.mark.unit
def test_naf_sentences_are_kept_even_without_a_benchmark_finding():
    line = USER_NAF_LINE.format(code="46.69C")
    assert limits_sentences(AnalysisLimits(naf_origin=ORIGIN_USER, naf_lines=[line])) == [line]


@pytest.mark.contract
def test_the_new_limit_codes_are_added_and_none_removed():
    before = ("incomplete", "silent_agents", "revenue_missing", "no_synthesis", "naf_unofficial",
              "sector_year", "fictitious_data", "indicator_not_computable", "balance_sheet_inconsistent")
    new = (NAF_USER_CODE, NAF_SIRENE_CODE, NAF_NOT_REV2_CODE, NAF_LOOKUP_FAILED_CODE, SIREN_MISMATCH_CODE,
           FICTITIOUS_DOCUMENT_CODE)
    assert new == ("naf_user_input", "naf_sirene", "naf_not_rev2", "naf_lookup_failed", "siren_mismatch",
                   "fictitious_document")
    assert LIMIT_CODES[:len(before)] == before
    assert set(new) <= set(LIMIT_CODES)
    schema = json.loads((ROOT / "docs" / "schemas" / "analysis_v2.schema.json").read_text(encoding="utf-8"))
    enum = schema["$defs"]["limit"]["properties"]["code"]["enum"]
    assert list(enum) == list(LIMIT_CODES)


# --- 3. Benchmark: tool and task -----------------------------------------------------------------------


def sector_tool():
    fetch = FakeSectorFetch(ROWS)
    return make_lire_reference_secteur_tool(fetch=fetch, clock=Clock()), fetch


@pytest.mark.unit
def test_without_a_given_code_the_tool_keeps_the_agent_mention():
    tool, fetch = sector_tool()
    result = tool.execute({"code_naf": "46.69C", "chiffre_affaires_euros": 5000000})
    assert result["mention_code"] == NAF_MENTION
    assert fetch.calls == ["4669"]


@pytest.mark.unit
def test_with_an_agent_choice_the_tool_keeps_the_agent_mention():
    tool, _ = sector_tool()
    with naf_available(NafChoice(code=None, origin=ORIGIN_AGENT, limits=())):
        result = tool.execute({"code_naf": "46.69C", "chiffre_affaires_euros": 5000000})
    assert result["mention_code"] == NAF_MENTION


@pytest.mark.security
def test_the_tool_refuses_any_other_code_than_the_given_one():
    tool, fetch = sector_tool()
    choice = NafChoice(code="46.39B", origin=ORIGIN_USER, limits=())
    with naf_available(choice), pytest.raises(ValueError) as error:
        tool.execute({"code_naf": "46.69C", "chiffre_affaires_euros": 5000000})
    assert "46.39B" in str(error.value)
    assert fetch.calls == []


@pytest.mark.unit
@pytest.mark.parametrize(("origin", "mention"), [(ORIGIN_USER, USER_NAF_MENTION), (ORIGIN_SIRENE, SIRENE_NAF_MENTION)])
def test_the_given_code_is_used_with_the_mention_of_its_origin(origin, mention):
    tool, fetch = sector_tool()
    with naf_available(NafChoice(code="46.69C", origin=origin, limits=())):
        result = tool.execute({"code_naf": "46.69C", "chiffre_affaires_euros": 5000000})
    assert fetch.calls == ["4669"]
    assert result["mention_code"] == mention
    assert USER_NAF_MENTION == "code NAF saisi par l'utilisateur (non vérifié auprès de Sirene)"
    assert SIRENE_NAF_MENTION == "code NAF du répertoire Sirene (activité principale déclarée)"


@pytest.mark.unit
def test_the_choice_is_only_available_inside_its_block():
    assert current_naf_choice() is None
    choice = NafChoice(code="46.69C", origin=ORIGIN_USER, limits=())
    with naf_available(choice):
        assert current_naf_choice() == choice
    assert current_naf_choice() is None


@pytest.mark.unit
def test_the_real_benchmark_asks_for_the_given_code():
    assert benchmark.SPEC[NAF_KEY] is True
    validate_spec(benchmark.SPEC)
    with pytest.raises(ValueError, match=NAF_KEY):
        validate_spec({**spec("benchmark"), NAF_KEY: "oui"})


def benchmark_task(choice):
    agent_spec = {**spec("benchmark"), NAF_KEY: True}
    llm = RoutedFakeLLM([agent_spec], orchestrator=[text("x")], benchmark=[text("Résumé.")])
    with naf_available(choice):
        AgentTool(agent_spec, llm, RunState()).execute({"mission": "Compare au secteur"})
    return llm.calls_of("benchmark")[0]["messages"][1]["content"]


@pytest.mark.integration
@pytest.mark.parametrize("origin", [ORIGIN_USER, ORIGIN_SIRENE])
def test_the_benchmark_task_carries_the_given_code(origin):
    task = benchmark_task(NafChoice(code="46.69C", origin=origin, limits=()))
    assert "<code_naf>\n46.69C\n</code_naf>" in task
    assert NAF_GIVEN_INSTRUCTION in task


@pytest.mark.integration
def test_without_a_given_code_the_task_has_no_code_block():
    assert "code_naf>" not in benchmark_task(NafChoice(code=None, origin=ORIGIN_AGENT, limits=()))
    assert "code_naf>" not in benchmark_task(None)


# --- 4. run_analysis ---------------------------------------------------------------------------------


BENCHMARK = {**spec("benchmark"), REVENUE_N_KEY: True, NAF_KEY: True}
ORCHESTRATOR = [
    tool_call("agent_bilan", call_id="o1", mission="m"),
    tool_call("agent_benchmark", call_id="o2", mission="m"),
    text(ANSWER),
]


def run(naf_choice=None):
    llm = RoutedFakeLLM([REAL, BENCHMARK], orchestrator=list(ORCHESTRATOR), bilan=[record(GROWTH)],
                        benchmark=[record(SECTOR)])
    result = run_analysis("Analyse", llm, specialists=[REAL, BENCHMARK], naf_choice=naf_choice)
    return result, llm


@pytest.mark.integration
def test_without_a_choice_nothing_changes():
    result, llm = run()
    assert NAF_LINE in result.answer
    assert not any(limit["code"].startswith("naf_") for limit in result.limits)
    assert "code_naf>" not in llm.calls_of("benchmark")[0]["messages"][1]["content"]


@pytest.mark.integration
def test_a_typed_code_reaches_the_benchmark_and_the_limits():
    line = USER_NAF_LINE.format(code="46.69C")
    choice = NafChoice(code="46.69C", origin=ORIGIN_USER, limits=({"code": NAF_USER_CODE, "text": line},))
    result, llm = run(choice)
    assert line in result.answer
    assert NAF_LINE not in result.answer
    assert {"code": NAF_USER_CODE, "text": line} in result.limits
    assert "<code_naf>\n46.69C\n</code_naf>" in llm.calls_of("benchmark")[0]["messages"][1]["content"]
    assert current_naf_choice() is None                              # released after the analysis


@pytest.mark.integration
def test_a_failed_lookup_keeps_the_agent_sentence_and_adds_its_own():
    failed = LOOKUP_FAILED_LINE.format(reason="service indisponible")
    choice = NafChoice(code=None, origin=ORIGIN_AGENT, limits=({"code": NAF_LOOKUP_FAILED_CODE, "text": failed},))
    result, _ = run(choice)
    assert result.answer.index(failed) < result.answer.index(NAF_LINE)
    assert {"code": NAF_LOOKUP_FAILED_CODE, "text": failed} in result.limits


@pytest.mark.unit
def test_dates_of_the_sentences_are_french():
    lookup = CompanyLookup(fetch=FakeFetch({LA_POSTE_SIREN: la_poste_fields()}), clock=Clock(),
                           today=Today(date(2026, 3, 5)))
    assert "le 05/03/2026" in texts(choose_naf(None, LA_POSTE_SIREN, REAL_DOCUMENT, lookup))[0]
