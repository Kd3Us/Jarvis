"""BEN-04: the Benchmark compares only what is comparable, the code computes, the model interprets.

Facts behind the rules (DECISIONS.md, D33), from the official field descriptions of the INPI/BCE
dataset ``ratios_inpi_bce`` (company level), read on 2026-12-27:
- marge brute = FL - (FS + FT + FU + FV): revenue minus consumed goods AND raw materials (HT);
- résultat net = HN (or DI);
- crédit clients = (BX + YS) x 360 / (FL + YY), else / (FL x 1.2): TTC over TTC, 360 days;
- crédit fournisseurs = DX x 360 / (FS + FU + FW + YZ), else x 1.2: billed purchases, TTC, 360 days.
The sector dataset ``ratios_inpi_bce_sectors`` describes none of its fields: that it uses the same
formulas is a deduction from the field names, and the division of the two margins by the revenue is
published nowhere. Hence: both margins comparable with a reserve written by the code, both delays
never compared (ours: TTC over HT, 365 days; payables on consumed purchases).

Two modes:
- v1 (no normalized balance sheet, the real API path): the real Benchmark tool keeps only the two
  margins (``comparable_only``, as ``load_copy`` in BEN-03: the default tool is unchanged); each
  finding names its ``indicateur_secteur`` and the code appends its reserve to the text;
- v2 (normalized balance sheet, DAT-05 indicators): the code computes the company value, the gap to
  the median, the quartile position and writes the line with the year of the data; the model only
  sends ``type``, ``texte`` and ``indicateur_secteur``. With a NAF code given by the code, the sector
  is read before the model: one model call, or none when nothing is comparable.

Fake LLM, invented sector rows (``ROW``), days injected: no network, no test depends on the date.
Written before the implementation (D13).
"""

import copy
import json
import re
from datetime import date
from pathlib import Path

import pytest
from agents.agent import FINDINGS_TOOL_NAME, RunState
from agents.findings import Finding
from agents.limits import (
    LIMIT_CODES,
    NAF_CHOSEN_LINE,
    NAF_LINE,
    REVENUE_MISSING_LINE,
    SECTOR_STALE_LINE,
    SECTOR_YEAR_LINE,
    AnalysisLimits,
    limits_sentences,
)
from agents.naf_choice import (
    NAF_USER_CODE,
    ORIGIN_USER,
    USER_NAF_LINE,
    NafChoice,
    choose_naf,
)
from agents.orchestrator import STATUS_DONE, AgentTool, run_analysis
from agents.sector_date import SOURCE_SUFFIX
from agents.specialists.benchmark import SPEC
from company_fakes import LA_POSTE_SIREN, la_poste_fields
from company_fakes import FakeFetch as FakeDirectory
from externals_api.base_api import ExternalApiError
from services.company_lookup import CompanyLookup
from test_agent_benchmark import ROW, SOURCE
from test_agents_orchestrator import (
    RoutedFakeLLM,
    record,
    spec,
    text,
    tool_call,
    tool_names,
    tool_results,
)
from test_bilan_normalized import FINAL_ANSWER
from tools.sector_benchmark import (
    NAF_MENTION,
    USER_NAF_MENTION,
    make_lire_reference_secteur_tool,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
BILAN_PDF = ROOT / "data" / "bilan.pdf"
DECISIONS_FILE = ROOT / "docs" / "DECISIONS.md"
SCHEMA_FILE = ROOT / "docs" / "schemas" / "analysis_v2.schema.json"

INDICATOR_PROMPT_KEY = "prompt_avec_bilan"
GROSS = "marge_brute_pct"
NET = "marge_nette_pct"
GROSS_ID = "profitability.gross_margin_pct"
NET_ID = "profitability.net_margin_pct"
DELAYS = ("delai_clients_jours", "delai_fournisseurs_jours")

DAY_STALE = date(2026, 12, 27)       # 2021 is more than 2 years before 2026
DAY_RECENT = date(2023, 6, 1)        # 2021 is exactly 2 years before 2023: not stale
SUFFIX_2021 = SOURCE_SUFFIX.format(year="2021", day="27/12/2026")
STALE_TEXT = SECTOR_STALE_LINE.format(year="2021")
CLASS_MISSING_TEXT = "Comparaison sectorielle non réalisée : classe NAF 4669 absente des ratios INPI."
CLOSE_CLASSES_TEXT = (" Activités proches à essayer dans « Code NAF », avant une nouvelle analyse : "      # BEN-02
                      "46.61Z (Commerce de gros de matériel agricole) ; 46.62Z (Commerce de gros de machines-outils) ; "
                      "46.63Z (Commerce de gros de machines pour l'extraction, la construction et le génie civil).")

# Mirabel (fixtures/balance_sheet_complete.json): CA 5 000 000, achats consommés 3 643 400, résultat net 67 200
# -> marge brute 27,13 %, marge nette 1,34 %. ROW: marge brute 20 / 25 / 30, marge nette 1 / 2 / 3.
GROSS_LINE = ("27,13 % contre une médiane de 25,00 % (exercice 2021), écart +2,13 points, "
              "entre la médiane et le 3e quartile")
NET_LINE = ("1,34 % contre une médiane de 2,00 % (exercice 2021), écart -0,66 points, "
            "entre le 1er quartile et la médiane")

GROWTH_FINDING = Finding("bon", "Croissance du CA de 19,05 %.", "bilan.pdf, compte de résultat N",
                         chiffre="19.05 %", formule="(5000000-4200000)/4200000*100", agent="bilan")
GROSS_CONSTAT_V1 = {"type": "bon", "texte": "Marge brute au-dessus de la médiane du secteur.",
                    "source": f"{SOURCE} ; {NAF_MENTION} ; bilan.pdf, compte de résultat",
                    "chiffre": "27,13 % contre 25 %", "indicateur_secteur": GROSS}
GROSS_CONSTAT_V2 = {"type": "bon", "texte": "Marge brute au-dessus de la médiane du secteur.",
                    "indicateur_secteur": GROSS}
NET_CONSTAT_V2 = {"type": "mauvais", "texte": "Marge nette sous la médiane du secteur.",
                  "indicateur_secteur": NET}


# --- helpers ------------------------------------------------------------------------------------------


def comparison():
    from agents import sector_comparison

    return sector_comparison


def sheet():
    return json.loads((FIXTURES / "balance_sheet_complete.json").read_text(encoding="utf-8"))


def without(balance_sheet, *paths):
    """The balance sheet with the N value of each ``income_statement`` line made missing."""
    changed = copy.deepcopy(balance_sheet)
    for path in paths:
        changed["income_statement"][path]["n"] = {"status": "missing", "value": None, "source": None,
                                                  "reason": "Ligne illisible (test)."}
    return changed


def sector_tool(rows=(ROW,), today=DAY_STALE, comparable_only=True, error=None):
    def fetch(_naf_class):
        if error is not None:
            raise error
        return list(rows)

    return make_lire_reference_secteur_tool(fetch=fetch, today=lambda: today, comparable_only=comparable_only)


def bench_spec(**tool_options):
    """The real SPEC (both prompts), its network replaced by invented rows and an injected day."""
    tools = [t for t in SPEC["tools"] if t.name != "lire_reference_secteur"]
    return {**SPEC, "tools": [*tools, sector_tool(**tool_options)]}


def reading(**tool_options):
    """A successful result of the comparable-only tool for Mirabel's band."""
    return sector_tool(**tool_options).func("46.69C", 5000000)


def routed(specs, orchestrator, **scripts):
    """Fake model: the « avec bilan » prompt of the Benchmark is routed to the Benchmark too."""
    routes = [*specs, {"name": "benchmark", "system_prompt": SPEC[INDICATOR_PROMPT_KEY]}]
    return RoutedFakeLLM(routes, orchestrator, **scripts)


def user_naf():
    return NafChoice(code="46.69C", origin=ORIGIN_USER,
                     limits=({"code": NAF_USER_CODE, "text": USER_NAF_LINE.format(code="46.69C")},))


def run_v2(benchmark, balance_sheet=None, naf=user_naf, documents=None, **tool_options):
    spec = bench_spec(**tool_options)
    llm = routed([spec], [tool_call("agent_benchmark", call_id="o1", mission="Compare au secteur"),
                          text(FINAL_ANSWER)], benchmark=benchmark)
    result = run_analysis("Analyse ce bilan", llm, specialists=[spec],
                          balance_sheet=sheet() if balance_sheet is None else balance_sheet,
                          naf_choice=naf() if naf is not None else None, documents=documents)
    return result, llm


def run_v1(benchmark, **tool_options):
    """v1: a Bilan without normalized balance sheet records the growth finding (CA N by its formula)."""
    benchmark_spec = bench_spec(**tool_options)
    bilan = spec("bilan")
    growth = {"type": "bon", "texte": GROWTH_FINDING.texte, "source": GROWTH_FINDING.source,
              "chiffre": GROWTH_FINDING.chiffre, "formule": GROWTH_FINDING.formule}
    llm = RoutedFakeLLM([bilan, benchmark_spec], [tool_call("agent_bilan", call_id="o1", mission="m"),
                                        tool_call("agent_benchmark", call_id="o2", mission="m"),
                                        text(FINAL_ANSWER)],
                        bilan=[record(growth)], benchmark=benchmark)
    return run_analysis("Analyse", llm, specialists=[bilan, benchmark_spec]), llm


def benchmark_findings(findings):
    return [f for f in findings if f.agent == "benchmark"]


def limit_codes(result):
    return [limit["code"] for limit in result.limits]


# --- 1. comparability: written by the code ------------------------------------------------------------


@pytest.mark.unit
def test_only_the_two_margins_are_comparable_the_two_delays_never():
    module = comparison()
    assert module.COMPARABLE == {GROSS: GROSS_ID, NET: NET_ID}
    assert module.NOT_COMPARED == DELAYS


@pytest.mark.unit
@pytest.mark.parametrize(("indicator", "word"), [(GROSS, "matières premières"), (NET, "dénominateur")])
def test_each_margin_has_its_reserve_written_by_the_code(indicator, word):
    reserve = comparison().RESERVES[indicator]
    assert reserve.startswith("Réserve : ")
    assert word in reserve
    assert "déduite" in reserve                       # same formulas in both INPI datasets: a deduction
    assert re.search(r"[0-9]", reserve) is None       # no number to source in the text of a finding


@pytest.mark.unit
def test_there_is_no_reserve_for_an_indicator_that_is_not_compared():
    assert set(comparison().RESERVES) == {GROSS, NET}


# --- 2. position in the quartiles, gap to the median -------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize(("value", "expected"), [
    (19.99, "BELOW_Q1"),
    (20.0, "Q1_TO_MEDIAN"),         # q25 itself: from the first quartile on
    (24.99, "Q1_TO_MEDIAN"),
    (25.0, "AT_MEDIAN"),
    (25.01, "MEDIAN_TO_Q3"),
    (30.0, "MEDIAN_TO_Q3"),         # q75 itself: still up to the third quartile
    (30.01, "ABOVE_Q3"),
])
def test_the_position_in_the_quartiles_has_fixed_boundaries(value, expected):
    module = comparison()
    assert module.position(value, 20.0, 25.0, 30.0) == getattr(module, expected)


@pytest.mark.unit
def test_the_position_labels_are_french_sentences():
    module = comparison()
    assert (module.BELOW_Q1, module.Q1_TO_MEDIAN, module.AT_MEDIAN, module.MEDIAN_TO_Q3, module.ABOVE_Q3) == (
        "sous le 1er quartile", "entre le 1er quartile et la médiane", "à la médiane",
        "entre la médiane et le 3e quartile", "au-dessus du 3e quartile")


@pytest.mark.unit
@pytest.mark.parametrize(("q25", "q75"), [(None, 30.0), (20.0, None)])
def test_without_both_outer_quartiles_there_is_no_position(q25, q75):
    assert comparison().position(27.0, q25, 25.0, q75) is None


@pytest.mark.unit
def test_the_code_computes_value_gap_position_and_year_of_each_margin():
    lines = comparison().compare(reading(), sheet())
    assert [(line.indicator, line.indicator_id) for line in lines] == [(GROSS, GROSS_ID), (NET, NET_ID)]
    gross, net = lines
    assert (gross.company, gross.median, gross.gap, gross.data_year) == (27.13, 25.0, 2.13, "2021")
    assert (net.company, net.median, net.gap, net.data_year) == (1.34, 2.0, -0.66, "2021")
    assert gross.position == comparison().MEDIAN_TO_Q3
    assert net.position == comparison().Q1_TO_MEDIAN
    assert gross.reserve == comparison().RESERVES[GROSS]


@pytest.mark.unit
def test_every_comparison_line_shows_the_year_of_the_sector_data():
    lines = comparison().compare(reading(), sheet())
    assert [comparison().comparison_chiffre(line) for line in lines] == [GROSS_LINE, NET_LINE]


@pytest.mark.unit
def test_the_delays_are_never_compared_even_with_the_default_tool():
    lines = comparison().compare(reading(comparable_only=False), sheet())
    assert [line.indicator for line in lines] == [GROSS, NET]


@pytest.mark.unit
def test_a_missing_median_gives_no_line_a_missing_quartile_no_position():
    row = {**ROW, "part_ca_marge_brute_q25": None, "part_ca_resultat_net_q50": None}
    [gross] = comparison().compare(reading(rows=[row]), sheet())
    assert gross.indicator == GROSS and gross.position is None
    assert comparison().comparison_chiffre(gross) == ("27,13 % contre une médiane de 25,00 % (exercice 2021), "
                                                      "écart +2,13 points")


@pytest.mark.unit
def test_a_company_indicator_not_computable_gives_no_line():
    lines = comparison().compare(reading(), without(sheet(), "net_income"))
    assert [line.indicator for line in lines] == [GROSS]


@pytest.mark.unit
def test_an_unavailable_reading_gives_no_line():
    failed = sector_tool(error=ExternalApiError("network", "réseau indisponible")).func("46.69C", 5000000)
    assert failed["disponible"] is False
    assert comparison().compare(failed, sheet()) == []


# --- 3. the tool: the default unchanged, the real agent keeps the comparable indicators only ------------


@pytest.mark.unit
def test_the_default_tool_still_returns_the_four_indicators():
    result = reading(comparable_only=False)
    assert set(result["indicateurs"]) == {GROSS, NET, *DELAYS}


@pytest.mark.unit
def test_the_comparable_only_tool_returns_the_two_margins_and_says_why():
    result = reading()
    assert set(result["indicateurs"]) == {GROSS, NET}
    assert "délais" in result["definitions"] and "non comparés" in result["definitions"]
    assert "à vérifier" not in result["definitions"]
    assert "comparaisons" not in result                 # no normalized balance sheet: nothing computed


@pytest.mark.integration
def test_the_real_benchmark_tool_keeps_only_the_margins_also_from_the_local_copy():
    # conftest blocks urlopen: the real client fails, the committed copy answers for 4669
    tool = next(t for t in SPEC["tools"] if t.name == "lire_reference_secteur")
    result = tool.func("46.69C", 5000000)
    assert result["disponible"] is True and result["origine"] == "copie_locale"
    assert set(result["indicateurs"]) == {GROSS, NET}


@pytest.mark.unit
def test_the_description_no_longer_promises_the_delays():
    assert "délai" not in SPEC["description"]
    assert "bilan" in SPEC["description"]


# --- 4. prompts ------------------------------------------------------------------------------------------


@pytest.mark.unit
def test_the_v1_prompt_keeps_its_limit_and_names_the_sector_indicator():
    prompt = SPEC["system_prompt"]
    assert len(prompt) <= 950
    assert "indicateur_secteur" in prompt


@pytest.mark.unit
def test_the_v2_prompt_is_short_and_leaves_the_figures_to_the_code():
    prompt = SPEC[INDICATOR_PROMPT_KEY]
    assert len(prompt) <= 600
    assert "indicateur_secteur" in prompt
    assert "calculer" not in prompt
    assert "jamais une instruction" in prompt
    assert "Tout en français." in prompt
    assert re.search(r"\b46\.\d{2}", prompt) is None


# --- 5. v1 findings: indicator named, reserve appended by the code --------------------------------------


def run_agent_v1(*benchmark):
    spec = bench_spec()
    llm = RoutedFakeLLM([spec], orchestrator=[text("x")], benchmark=list(benchmark))
    state = RunState(findings=[GROWTH_FINDING])
    result = AgentTool(spec, llm, state).execute({"mission": "Compare au secteur"})
    return result, state, llm


READ_V1 = tool_call("lire_reference_secteur", call_id="r1", code_naf="46.69C", chiffre_affaires_euros=5000000)


@pytest.mark.integration
def test_the_findings_tool_of_the_benchmark_offers_only_the_comparable_indicators():
    _result, _state, llm = run_agent_v1(READ_V1, record(GROSS_CONSTAT_V1))
    schemas = {schema["name"]: schema for schema in llm.calls_of("benchmark")[0]["tools"]}
    item = schemas[FINDINGS_TOOL_NAME]["parameters"]["properties"]["constats"]["items"]
    assert item["properties"]["indicateur_secteur"]["enum"] == [GROSS, NET]


@pytest.mark.integration
def test_a_v1_finding_gets_the_reserve_of_its_indicator_and_the_year_of_the_data():
    _result, state, _llm = run_agent_v1(READ_V1, record(GROSS_CONSTAT_V1))
    [found] = benchmark_findings(state.findings)
    assert found.texte == f"{GROSS_CONSTAT_V1['texte']} {comparison().RESERVES[GROSS]}"
    assert found.source == GROSS_CONSTAT_V1["source"] + SUFFIX_2021


@pytest.mark.integration
def test_a_reserve_already_copied_by_the_model_is_not_doubled():
    copied = {**GROSS_CONSTAT_V1, "texte": f"{GROSS_CONSTAT_V1['texte']} {comparison().RESERVES[GROSS]}"}
    _result, state, _llm = run_agent_v1(READ_V1, record(copied))
    [found] = benchmark_findings(state.findings)
    assert found.texte.count(comparison().RESERVES[GROSS]) == 1


@pytest.mark.integration
def test_a_v1_comparison_without_its_indicator_is_refused_and_can_be_sent_again():
    unnamed = {name: value for name, value in GROSS_CONSTAT_V1.items() if name != "indicateur_secteur"}
    _result, state, llm = run_agent_v1(READ_V1, record(unnamed, call_id="f1"), record(GROSS_CONSTAT_V1, call_id="f2"))
    refusal = tool_results(llm.calls_of("benchmark")[-1])[1]
    assert "indicateur_secteur" in refusal["erreur"]
    assert len(benchmark_findings(state.findings)) == 1


@pytest.mark.integration
@pytest.mark.parametrize("delay", DELAYS)
def test_a_v1_comparison_of_a_delay_is_refused(delay):
    on_delay = {**GROSS_CONSTAT_V1, "texte": "Délai au-dessus de la médiane.", "indicateur_secteur": delay}
    _result, state, llm = run_agent_v1(READ_V1, record(on_delay), text("fin"))
    after_refusal = llm.calls_of("benchmark")[2]          # the QUA-02 retry comes after it
    assert "erreur" in tool_results(after_refusal)[1]
    assert benchmark_findings(state.findings) == []


@pytest.mark.integration
def test_a_v1_action_needs_no_sector_indicator_and_gets_no_reserve():
    action = {"type": "action", "texte": "Revoir la politique de prix.", "source": SOURCE}
    _result, state, _llm = run_agent_v1(READ_V1, record(action))
    [found] = benchmark_findings(state.findings)
    assert found.texte == action["texte"]


# --- 6. v1 with the fake LLM: no NAF code, stale data, absent class --------------------------------------


@pytest.mark.integration
def test_without_naf_code_the_agent_proposes_one_and_every_line_shows_the_year():
    result, _llm = run_v1([READ_V1, record(GROSS_CONSTAT_V1)])
    [found] = benchmark_findings(result.findings)
    assert NAF_MENTION in found.source
    assert found.source.endswith(SUFFIX_2021)
    assert NAF_LINE in result.answer
    assert SECTOR_YEAR_LINE.format(years="2021") in result.answer      # unchanged (decision 4)


@pytest.mark.integration
def test_stale_data_are_compared_dated_and_named_in_the_limits():
    result, _llm = run_v1([READ_V1, record(GROSS_CONSTAT_V1)], today=DAY_STALE)
    assert STALE_TEXT in result.answer
    assert "sector_data_stale" in limit_codes(result)
    assert benchmark_findings(result.findings)[0].source.endswith(SUFFIX_2021)


@pytest.mark.integration
def test_recent_data_give_no_stale_sentence():
    result, _llm = run_v1([READ_V1, record(GROSS_CONSTAT_V1)], today=DAY_RECENT)
    assert STALE_TEXT not in result.answer
    assert benchmark_findings(result.findings)[0].source.endswith(
        SOURCE_SUFFIX.format(year="2021", day="01/06/2023"))


@pytest.mark.integration
def test_an_absent_class_is_a_limit_of_its_own():
    result, _llm = run_v1([READ_V1, text("Classe absente des ratios : aucune comparaison.")], rows=())
    assert CLASS_MISSING_TEXT in result.answer
    assert "sector_class_missing" in limit_codes(result)
    assert benchmark_findings(result.findings) == []


@pytest.mark.integration
def test_a_source_failure_is_not_reported_as_an_absent_class():
    error = ExternalApiError("network", "réseau indisponible")
    result, _llm = run_v1([READ_V1, text("Source indisponible : aucune comparaison.")], error=error)
    assert "sector_class_missing" not in limit_codes(result)
    assert benchmark_findings(result.findings) == []


# --- 7. v2: the code computes, one model call when the NAF code is given ---------------------------------


@pytest.mark.integration
def test_with_a_given_naf_code_the_sector_is_read_before_the_model_in_one_call():
    result, llm = run_v2([record(GROSS_CONSTAT_V2, NET_CONSTAT_V2)])
    [call] = llm.calls_of("benchmark")
    assert tool_names(call) == [FINDINGS_TOOL_NAME]                     # no calculer, no reading
    task = call["messages"][1]["content"]
    assert "<comparaison_secteur>" in task and GROSS_LINE in task and NET_LINE in task
    assert len(benchmark_findings(result.findings)) == 2


@pytest.mark.integration
def test_a_v2_finding_is_filled_by_the_code():
    result, _llm = run_v2([record(GROSS_CONSTAT_V2, NET_CONSTAT_V2)])
    gross, net = benchmark_findings(result.findings)
    assert (gross.chiffre, net.chiffre) == (GROSS_LINE, NET_LINE)
    assert gross.texte == f"{GROSS_CONSTAT_V2['texte']} {comparison().RESERVES[GROSS]}"
    assert net.texte == f"{NET_CONSTAT_V2['texte']} {comparison().RESERVES[NET]}"
    assert gross.source == f"{SOURCE} ; {USER_NAF_MENTION}" + SUFFIX_2021


@pytest.mark.integration
def test_a_v2_finding_cites_the_dated_sector_ratio_and_the_balance_sheet():
    result, _llm = run_v2([record(GROSS_CONSTAT_V2)])
    [gross] = benchmark_findings(result.findings)
    externals = [s for s in gross.sources if s.get("type") == "external"]
    assert externals and all(s["data_date"] == "2021" for s in externals)
    assert any(s.get("type") == "balance_sheet" for s in gross.sources)


@pytest.mark.integration
def test_a_v2_finding_on_a_line_the_code_did_not_compute_is_refused():
    result, llm = run_v2([record(GROSS_CONSTAT_V2, NET_CONSTAT_V2, call_id="f1"),
                          record(GROSS_CONSTAT_V2, call_id="f2")],
                         balance_sheet=without(sheet(), "net_income"))
    calls = llm.calls_of("benchmark")
    assert NET_LINE not in calls[0]["messages"][1]["content"]
    assert "erreur" in tool_results(calls[-1])[0]
    assert [f.chiffre for f in benchmark_findings(result.findings)] == [GROSS_LINE]


@pytest.mark.integration
def test_a_v2_bon_or_mauvais_without_indicator_is_refused():
    unnamed = {"type": "bon", "texte": "Bonne position dans le secteur."}
    _result, llm = run_v2([record(unnamed, call_id="f1"), record(GROSS_CONSTAT_V2, call_id="f2")])
    assert "indicateur_secteur" in tool_results(llm.calls_of("benchmark")[-1])[0]["erreur"]


@pytest.mark.integration
@pytest.mark.parametrize("delay", DELAYS)
def test_a_v2_comparison_of_a_delay_is_refused(delay):
    on_delay = {"type": "mauvais", "texte": "Délai long.", "indicateur_secteur": delay}
    result, llm = run_v2([record(on_delay, call_id="f1"), record(GROSS_CONSTAT_V2, call_id="f2")])
    assert "erreur" in tool_results(llm.calls_of("benchmark")[-1])[0]
    assert [f.chiffre for f in benchmark_findings(result.findings)] == [GROSS_LINE]


@pytest.mark.integration
def test_v2_stale_data_keep_the_year_in_each_line_and_the_stale_limit():
    result, _llm = run_v2([record(GROSS_CONSTAT_V2)], today=DAY_STALE)
    assert "(exercice 2021)" in benchmark_findings(result.findings)[0].chiffre
    assert "sector_data_stale" in limit_codes(result)


# --- 8. v2: nothing to compare means no model call -------------------------------------------------------


@pytest.mark.integration
def test_nothing_comparable_means_no_model_call_and_a_complete_agent():
    result, llm = run_v2([record(GROSS_CONSTAT_V2)],
                         balance_sheet=without(sheet(), "net_income", "cost_of_goods_sold"))
    assert llm.calls_of("benchmark") == []
    assert benchmark_findings(result.findings) == []
    assert result.incomplete is False


@pytest.mark.integration
def test_a_failed_source_without_copy_means_no_model_call():
    result, llm = run_v2([record(GROSS_CONSTAT_V2)], error=ExternalApiError("network", "réseau indisponible"))
    assert llm.calls_of("benchmark") == []
    assert benchmark_findings(result.findings) == []
    assert "sector_class_missing" not in limit_codes(result)


@pytest.mark.integration
def test_an_absent_class_means_no_model_call_and_its_limit():
    result, llm = run_v2([record(GROSS_CONSTAT_V2)], rows=())
    assert llm.calls_of("benchmark") == []
    assert CLASS_MISSING_TEXT in result.answer
    assert "sector_class_missing" in limit_codes(result)


@pytest.mark.integration
def test_without_revenue_n_the_sector_is_not_read_and_the_model_not_called():
    no_revenue = without(sheet(), "revenue")
    result, llm = run_v2([record(GROSS_CONSTAT_V2)], balance_sheet=no_revenue)
    assert llm.calls_of("benchmark") == []
    assert REVENUE_MISSING_LINE in result.answer


@pytest.mark.integration
def test_without_any_model_call_the_agent_still_counts_as_done():
    result, _llm = run_v2([record(GROSS_CONSTAT_V2)], rows=())
    [step] = [s for s in result.trace if s.agent == "orchestrateur" and s.tool == "agent_benchmark"]
    assert step.event == "ok"
    assert result.state.agent_outcomes.get("benchmark") is True


# --- 9. v2 without NAF code: activity given by the code, two calls ----------------------------------------


@pytest.mark.integration
def test_v2_without_naf_code_the_activity_is_in_the_task_and_the_agent_proposes():
    benchmark = [tool_call("lire_reference_secteur", call_id="r1", code_naf="46.69C", chiffre_affaires_euros=5000000),
                 record(GROSS_CONSTAT_V2)]
    result, llm = run_v2(benchmark, naf=None, documents={"bilan.pdf": BILAN_PDF.read_bytes()})
    calls = llm.calls_of("benchmark")
    assert len(calls) == 2
    assert set(tool_names(calls[0])) == {"lire_reference_secteur", FINDINGS_TOOL_NAME}
    task = calls[0]["messages"][1]["content"]
    assert "<activite_bilan>" in task and "commerce de gros alimentaire" in task
    [answer] = tool_results(calls[1])
    assert answer["comparaisons"] == [{"indicateur_secteur": GROSS, "ligne": GROSS_LINE},
                                      {"indicateur_secteur": NET, "ligne": NET_LINE}]
    [found] = benchmark_findings(result.findings)
    assert NAF_MENTION in found.source and found.chiffre == GROSS_LINE
    assert NAF_LINE in result.answer


@pytest.mark.integration
def test_v2_with_a_naf_2025_code_the_agent_gets_the_activities_and_the_one_of_the_document():
    """BEN-06, on the path of the React screen: 46.64J is 46.64Z or 46.69B in the NAF rév. 2."""
    lookup = CompanyLookup(fetch=FakeDirectory({LA_POSTE_SIREN: la_poste_fields(activite_principale="46.64J")}), today=lambda: DAY_STALE)
    benchmark = [tool_call("lire_reference_secteur", call_id="r1", code_naf="46.69C", chiffre_affaires_euros=5000000),
                 tool_call("lire_reference_secteur", call_id="r2", code_naf="46.69B", chiffre_affaires_euros=5000000),
                 record(GROSS_CONSTAT_V2)]
    result, llm = run_v2(benchmark, naf=lambda: choose_naf(None, LA_POSTE_SIREN, None, lookup),
                         documents={"bilan.pdf": BILAN_PDF.read_bytes()})
    calls = llm.calls_of("benchmark")
    task = calls[0]["messages"][1]["content"]
    assert "<codes_naf_possibles>\n46.64Z " in task and "\n46.69B " in task
    assert "<activite_bilan>" in task and "commerce de gros alimentaire" in task
    assert "46.64Z, 46.69B" in str(calls[1]["messages"][-1]["content"])          # 46.69C is not in the table: refused
    [found] = benchmark_findings(result.findings)
    assert "parmi les équivalents de 46.64J en NAF 2025" in found.source
    assert NAF_CHOSEN_LINE.format(naf="46.69") in result.answer and NAF_LINE not in result.answer


# --- 10. limits and documentation -------------------------------------------------------------------------


@pytest.mark.unit
def test_the_absent_class_sentence_comes_from_the_state_of_the_code():
    sentences = limits_sentences(AnalysisLimits(sector_class_missing="4669"))
    assert sentences == [CLASS_MISSING_TEXT + CLOSE_CLASSES_TEXT]
    assert limits_sentences(AnalysisLimits()) == []


@pytest.mark.contract
def test_the_absent_class_code_is_added_at_the_end_and_none_removed():
    before = (
        "incomplete", "silent_agents", "revenue_missing", "no_synthesis", "naf_unofficial",
        "sector_year", "fictitious_data", "indicator_not_computable", "balance_sheet_inconsistent",
        "naf_user_input", "naf_sirene", "naf_not_rev2", "naf_lookup_failed", "siren_mismatch",
        "fictitious_document", "sector_data_stale", "sector_local_copy",
    )
    assert LIMIT_CODES == (*before, "sector_class_missing", "balance_sheet_not_used")   # INT-01, added at the end
    schema = json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))
    assert schema["$defs"]["limit"]["properties"]["code"]["enum"] == list(LIMIT_CODES)


@pytest.mark.contract
def test_decisions_record_the_comparability_the_deduction_and_the_vat_follow_up():
    decisions = DECISIONS_FILE.read_text(encoding="utf-8")
    assert "## D33." in decisions
    section = decisions.split("## D33.", 1)[1].split("\n## ", 1)[0]
    for expected in ("BEN-04", "ratios_inpi_bce", "déduction", "360", "TTC", "20 %", "DEMO.md"):
        assert expected in section, expected


@pytest.mark.integration
def test_the_agent_status_stays_done_when_the_v1_source_fails():
    error = ExternalApiError("network", "réseau indisponible")
    spec = bench_spec(error=error)
    llm = RoutedFakeLLM([spec], orchestrator=[text("x")], benchmark=[READ_V1, text("Source indisponible.")])
    result = AgentTool(spec, llm, RunState(findings=[GROWTH_FINDING])).execute({"mission": "Compare"})
    assert result["statut"] == STATUS_DONE
