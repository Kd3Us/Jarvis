"""BEN-07 (D73): two cautions on the comparison with the sector, written by the code.

1. **An unusual year.** The ratios are those of 2021. In the class and the size of the demo company, the median of the net margin was 3.13 %
   that year, against 1.21 to 1.54 % from 2017 to 2020. The reserve of the finding says so first, with these figures and their sources.
2. **The gross margin, for the companies that resell goods only.** For the others the source does not measure it as Echo does: about 0 to 3 %
   for a hotel or a carrier, under the net margin of the same companies most of the time. It is not compared, and « Limites » say so.

The tool does not give the medians of the other years to the Benchmark: the code writes the reserve. Rows of the source recorded on 2026-12-27
(``fixtures/ratios_inpi_bce``), or invented ones (``ROW``). Fake LLM, no network. Written before the implementation (D13).
"""

from pathlib import Path

import pytest
from agents.agent import RunState
from agents.evidence import Evidence, match_numbers, tool_evidence
from agents.limits import (
    SECTOR_STALE_LINE,
    SECTOR_YEAR_LINE,
    AnalysisLimits,
    limits_sentences,
    split_limits,
)
from agents.limits_v2 import limits_v2
from agents.naf_choice import NAF_USER_CODE, ORIGIN_USER, USER_NAF_LINE, NafChoice
from agents.orchestrator import AgentTool
from agents.sector_comparison import RESERVES
from agents.sector_date import SectorReading, reading_from_result
from test_agent_benchmark import ROW, SOURCE
from test_agents_orchestrator import (
    RoutedFakeLLM,
    record,
    text,
    tool_call,
    tool_results,
)
from test_benchmark_comparable import (
    GROSS,
    GROSS_CONSTAT_V1,
    GROSS_CONSTAT_V2,
    GROSS_LINE,
    GROWTH_FINDING,
    NET,
    NET_CONSTAT_V2,
    NET_LINE,
    READ_V1,
    bench_spec,
    benchmark_findings,
    limit_codes,
    reading,
    run_v1,
    run_v2,
    sector_tool,
    sheet,
    without,
)
from test_end_to_end_integration import agents_llm, analysed, v2
from test_result_v2 import problems
from test_sector_freshness import real_rows
from tools.sector_benchmark import (
    EARLIER_MEDIANS_KEY,
    complete_rows,
    make_lire_reference_secteur_tool,
    sells_goods,
    unusual_medians,
)

ROOT = Path(__file__).resolve().parents[1]
DECISION = ROOT / "docs" / "decisions" / "D73-sector-cautions.md"

NET_RESERVE = RESERVES[NET].removeprefix("Réserve : ")
RESERVE_4639 = ("Réserve : données de 2021, année inhabituelle (de 2017 à 2020, la médiane du secteur était entre 1,21 et 1,54 %) ; "
                f"{NET_RESERVE}")
RESERVE_4669 = ("Réserve : données de 2021, année inhabituelle (de 2017 à 2020, la médiane du secteur était entre 3,00 et 3,24 %) ; "
                f"{NET_RESERVE}")
GROSS_LIMIT = "Marge brute non comparée au secteur : pour cette activité, les ratios de l'INPI ne la mesurent pas comme Echo."
GROSS_CODE = "sector_class_missing"      # no new code: the list is part of the project files of the users (CTR-03)
NET_CONSTAT_V1 = {"type": "mauvais", "texte": "Marge nette sous la médiane du secteur.", "source": SOURCE,
                  "chiffre": "1,34 % contre 4,14 %", "indicateur_secteur": NET}
READ_HOTEL = tool_call("lire_reference_secteur", call_id="r1", code_naf="55.10Z", chiffre_affaires_euros=5000000)


def typed(code):
    """The NAF code typed by the user."""
    return lambda: NafChoice(code=code, origin=ORIGIN_USER,
                             limits=({"code": NAF_USER_CODE, "text": USER_NAF_LINE.format(code=code)},))


def years(*medians, band="2M-10M", last=2021):
    """Invented rows of one band, a net margin per year up to ``last``; None: the median is missing."""
    first = last - len(medians) + 1
    return [{**ROW, "exercice": str(first + i), "classe_ca": band, "part_ca_resultat_net_q50": median}
            for i, median in enumerate(medians)]


def unusual(rows, revenue=5000000, code="46.69C"):
    """Margin -> (first year, last year, lowest median, highest median) said by the tool."""
    result = sector_tool(rows=rows).func(code, revenue)
    return {name: (found["de"], found["a"], found["basse"]["indicateurs"][name]["q50"], found["haute"]["indicateurs"][name]["q50"])
            for name, found in result.get(EARLIER_MEDIANS_KEY, {}).items()}


# --- 1. an unusual year: the rule, on the real medians and on its limits ----------------------------------


@pytest.mark.contract
@pytest.mark.parametrize(("naf_class", "revenue", "expected"), [
    ("4639", 7200000, (2017, 2020, 1.21, 1.54)),      # the demo company: 3.13 in 2021
    ("4639", 1000000, (2017, 2020, 1.61, 2.06)),      # 3.74
    ("4639", 20000000, None),                         # 1.80 against 1.13 to 1.58: not further than they are from one another
    ("4669", 5000000, (2017, 2020, 3.0, 3.24)),       # 4.14
    ("4669", 1000000, None),                          # 3.65 against 3.00 to 3.19: less than half a point
    ("4669", 60000000, None),                         # 2.91 against 2.16 to 2.64
])
def test_the_real_medians_of_2021_are_unusual_for_some_sizes_only(naf_class, revenue, expected):
    assert unusual(real_rows(naf_class), revenue) == ({NET: expected} if expected else {})   # the gross margin of 2021 is usual


@pytest.mark.unit
@pytest.mark.parametrize(("medians", "expected"), [
    ((2.0, 2.2, 2.1, 2.7), (2018, 2020, 2.0, 2.2)),   # half a point over the highest
    ((1.7, 1.8, 1.75, 2.3), (2018, 2020, 1.7, 1.8)),  # the same, that a computer counts as 0.4999999999999998
    ((2.0, 2.2, 2.1, 2.69), None),
    ((1.0, 2.0, 1.5, 3.0), None),                     # one point over, as far as they are from one another
    ((1.3, 1.9, 1.5, 2.5), None),                     # the same with 0.60 and 0.60, that a computer finds different
    ((1.0, 2.0, 1.5, 3.01), (2018, 2020, 1.0, 2.0)),
    ((2.0, 2.2, 2.1, 1.5), (2018, 2020, 2.0, 2.2)),   # under the lowest: unusual too
    ((2.0, 2.2, 2.1, 1.51), None),
    ((2.0, 2.0, 2.0, 3.0), (2018, 2020, 2.0, 2.0)),
    ((2.0, 2.1, 9.0), None),                          # two years before: too few to know what is usual
    ((9.0, None, 2.0, 2.2, 2.1, 4.0), (2018, 2020, 2.0, 2.2)),   # the years just before, without a gap
    ((2.0, 2.2, None, 2.1, 4.0), None),
    ((2.0, 2.2, 2.1, None), None),
])
def test_a_year_is_unusual_when_it_is_further_from_the_years_before_than_they_are_from_one_another(medians, expected):
    assert unusual(years(*medians)) == ({NET: expected} if expected else {})


@pytest.mark.unit
def test_the_years_before_are_those_of_the_same_size_of_company():
    small, large = years(2.0, 2.1, 2.2, 4.0), years(4.0, 4.1, 3.9, 4.0, band="10M-50M")
    assert unusual([*small, *large], 5000000) == {NET: (2018, 2020, 2.0, 2.2)}
    assert unusual([*small, *large], 20000000) == {}


@pytest.mark.unit
def test_a_year_set_aside_because_it_is_incomplete_does_not_count():
    rows = years(9.0, 2.0, 2.1, 2.2, 4.0)
    rows[0]["cohorte"] = 1                            # under half of the others (D32)
    assert len(complete_rows(rows)) == 4
    assert unusual(rows) == {NET: (2018, 2020, 2.0, 2.2)}


@pytest.mark.unit
def test_the_gross_margin_follows_the_same_rule():
    rows = [{**row, "part_ca_marge_brute_q50": gross} for row, gross in zip(years(2.0, 2.0, 2.0, 2.0), (20.0, 21.0, 20.5, 25.0), strict=True)]
    assert unusual(rows) == {GROSS: (2018, 2020, 20.0, 21.0)}
    assert unusual(rows, code="55.10Z") == {}         # it is not compared there


@pytest.mark.unit
def test_a_usual_year_adds_nothing_to_the_result():
    assert EARLIER_MEDIANS_KEY not in reading()
    assert unusual_medians([], {"exercice": "2021", "band": "2M-10M", "indicators": {GROSS: {"q50": 1.0}, NET: {"q50": None}}}) == {}


@pytest.mark.unit
def test_the_default_tool_does_not_change():
    tool = make_lire_reference_secteur_tool(fetch=lambda _naf: real_rows("4639"))
    assert EARLIER_MEDIANS_KEY not in tool.func("46.39B", 7200000)


# --- 2. an unusual year: said in the finding, next to the comparison ---------------------------------------


@pytest.mark.integration
def test_the_reserve_of_the_finding_says_first_that_the_year_is_unusual():
    result, _llm = run_v2([record(GROSS_CONSTAT_V2, NET_CONSTAT_V2)], naf=typed("46.39B"), rows=real_rows("4639"))
    gross, net = benchmark_findings(result.findings)
    assert net.texte == f"{NET_CONSTAT_V2['texte']} {RESERVE_4639}"
    assert gross.texte == f"{GROSS_CONSTAT_V2['texte']} {RESERVES[GROSS]}"       # its median is usual
    assert net.chiffre.startswith("1,34 % contre une médiane de 3,13 % (exercice 2021), écart -1,79 points")
    assert "inhabituelle" not in net.chiffre                                     # shown in large letters


@pytest.mark.integration
def test_each_figure_of_the_reserve_has_the_source_of_its_own_year():
    result, _llm = run_v2([record(NET_CONSTAT_V2)], naf=typed("46.39B"), rows=real_rows("4639"))
    [net] = benchmark_findings(result.findings)
    cited = {number["text"]: [net.sources[i] for i in number["source_refs"]] for number in net.text_numbers}
    assert set(cited) == {"1,21", "1,54 %"}
    for number, year, companies in (("1,21", "2019", 220), ("1,54 %", "2017", 253)):
        [source] = cited[number]
        assert (source["data_date"], source["retrieved_at"]) == (year, "2026-12-27")
        assert source["locator"] == (f"classe NAF 4639, exercice {year}, CA 2M-10M, {companies} entreprises, "
                                     "champ part_ca_resultat_net_q50")
    assert net.sources[0]["data_date"] == "2021"                                 # the comparison itself comes first


@pytest.mark.integration
@pytest.mark.parametrize(("code", "said", "status"), [
    ("46.39B", "près de 2 points", "sourced"),        # the gap is 1.79; 1.54 % in 2017 would be close enough too
    ("46.69C", "environ 3 points", "ambiguous"),      # the gaps are 2.67 and 2.80; the median of 2020 is exactly 3.00 %
    ("46.39B", "1,5 point", "no_source"),
])
def test_these_figures_prove_no_number_of_the_model(code, said, status):
    """A number of the model has the same mark, and the same sources, as without the other years."""
    rows, constat = real_rows(code[:2] + code[3:5]), {**NET_CONSTAT_V2, "texte": f"Marge nette sous la médiane du secteur, de {said}."}
    marks = []
    for read in (rows, [row for row in rows if row["exercice"] == "2021"]):
        result, _llm = run_v2([record(constat)], naf=typed(code), rows=read)
        [net] = benchmark_findings(result.findings)
        number = net.text_numbers[0]
        marks.append((number["status"], number["reason"], [net.sources[i] for i in number["source_refs"]]))
        assert ("inhabituelle" in net.texte) is (read is rows)
    assert marks[0] == marks[1] and marks[0][0] == status


@pytest.mark.unit
def test_these_figures_prove_no_operand_of_a_free_calculation():
    register = tool_evidence("lire_reference_secteur", {}, sector_tool(rows=real_rows("4669")).func("46.69C", 5000000), [])
    assert 3.0 in [evidence.number for evidence in register if evidence.quoted]                  # the median of 2020
    assert tool_evidence("calculer", {"formule": "4.14-3"}, {"formule": "4.14-3", "resultat": 1.14}, register) == []


@pytest.mark.unit
def test_the_words_of_the_reserve_written_by_a_model_change_nothing():
    said = "2021 est une année inhabituelle (7 200 000 € contre 6 000 000 €)."
    known = [Evidence(7200000.0, "EUR", ({"type": "balance_sheet"},)), Evidence(6000000.0, "EUR", ({"type": "balance_sheet"},))]
    assert [match.status for match in match_numbers(said, known)] == ["sourced", "sourced"]


@pytest.mark.integration
def test_these_figures_prove_no_target_of_another_agent():
    action = {"type": "action", "texte": "Viser une marge nette de 2 %.", "source": "constat du Benchmark"}
    client, _view, _llm = analysed(agents=agents_llm(synthese=[record(action), tool_call("exporter_rapport", format="markdown"),
                                                                text("Fini.")]))
    [target] = [finding for finding in v2(client)["findings"] if finding["kind"] == "action"]
    assert [number["status"] for number in target["text_numbers"]] == ["no_source"]


@pytest.mark.integration
def test_the_model_does_not_read_the_medians_of_the_other_years():
    _result, llm = run_v2([record(NET_CONSTAT_V2)], naf=typed("46.39B"), rows=real_rows("4639"))
    [call] = llm.calls_of("benchmark")
    task = call["messages"][1]["content"]
    assert "3,13 %" in task and "1,21" not in task and "inhabituelle" not in task


@pytest.mark.integration
def test_without_a_balance_sheet_the_reserve_says_it_too_and_the_model_reads_nothing_of_it():
    result, llm = run_v1([READ_V1, record(NET_CONSTAT_V1)], rows=real_rows("4669"))
    [net] = benchmark_findings(result.findings)
    assert net.texte == f"{NET_CONSTAT_V1['texte']} {RESERVE_4669}"
    assert [number["status"] for number in net.text_numbers] == ["sourced", "sourced"]
    [read] = tool_results(llm.calls_of("benchmark")[1])
    assert read["indicateurs"][NET]["q50"] == 4.14 and EARLIER_MEDIANS_KEY not in read


@pytest.mark.integration
@pytest.mark.parametrize("reserve", [RESERVE_4639, RESERVES[NET]])
def test_a_reserve_copied_by_the_model_is_not_doubled(reserve):
    copied = {**NET_CONSTAT_V2, "texte": f"{NET_CONSTAT_V2['texte']} {reserve}"}
    result, _llm = run_v2([record(copied)], naf=typed("46.39B"), rows=real_rows("4639"))
    [net] = benchmark_findings(result.findings)
    assert net.texte == f"{NET_CONSTAT_V2['texte']} {RESERVE_4639}"


@pytest.mark.integration
def test_medians_that_did_not_move_are_written_once():
    result, _llm = run_v2([record(NET_CONSTAT_V2)], rows=years(2.0, 2.0, 2.0, 3.0))
    [net] = benchmark_findings(result.findings)
    assert "année inhabituelle (de 2018 à 2020, la médiane du secteur était de 2,00 %)" in net.texte


@pytest.mark.integration
def test_the_demo_says_it_from_the_pdf_to_the_report():
    client, _view, _llm = analysed()
    result = v2(client)
    assert problems(result) == []
    gross, net = [finding for finding in result["findings"] if finding["agent"] == "benchmark"]
    assert net["text"].endswith(RESERVE_4639) and "inhabituelle" not in gross["text"]   # net: the model had forgotten it
    assert {number["status"] for number in net["text_numbers"]} == {"sourced"}
    assert GROSS_CODE not in [limit["code"] for limit in result["limits"]]       # it resells goods
    client.post("/api/analysis/pending/0/approve", headers={"X-Echo": "1"})
    assert RESERVE_4639 in client.get("/api/analysis/report").text


# --- 3. the gross margin: compared for the companies that resell goods only -------------------------------


@pytest.mark.unit
@pytest.mark.parametrize(("naf_class", "expected"), [
    ("4639", True), ("4669", True), ("4511", True), ("4532", True), ("4711", True), ("4724", True), ("4777", True), ("4799", True),
    ("4520", False),                                  # repair of cars
    ("4611", False), ("4619", False),                 # agents, paid on commission
    ("4726", False),                                  # tobacconists, on commission too: 13.47 % gross, 16.92 % net in the source
    ("5510", False), ("5610", False), ("4941", False), ("1071", False), ("6201", False), ("0111", False),
])
def test_the_companies_that_resell_goods_are_those_of_the_trade(naf_class, expected):
    assert sells_goods(naf_class) is expected


@pytest.mark.unit
def test_outside_trade_the_tool_gives_the_net_margin_only_and_says_why():
    result = sector_tool().func("55.10Z", 5000000)
    assert set(result["indicateurs"]) == {NET}
    assert "marge brute non comparée" in result["definitions"] and "délais" in result["definitions"]
    assert "marge brute non comparée" not in reading()["definitions"]
    assert set(sector_tool(comparable_only=False).func("55.10Z", 5000000)["indicateurs"]) == {
        GROSS, NET, "delai_clients_jours", "delai_fournisseurs_jours"}           # the default tool does not change


@pytest.mark.integration
def test_outside_trade_only_the_net_margin_is_compared_and_the_limits_say_it():
    result, llm = run_v2([record(GROSS_CONSTAT_V2, NET_CONSTAT_V2, call_id="f1"), record(NET_CONSTAT_V2, call_id="f2")],
                         naf=typed("55.10Z"))
    calls = llm.calls_of("benchmark")
    task = calls[0]["messages"][1]["content"]
    assert NET_LINE in task and GROSS_LINE not in task
    assert GROSS in tool_results(calls[1])[0]["erreur"]                          # refused: no figure to compare
    assert [finding.chiffre for finding in benchmark_findings(result.findings)] == [NET_LINE]
    assert {"code": GROSS_CODE, "text": GROSS_LIMIT} in result.limits
    _answer, limits = split_limits(result.answer)
    assert limits[-3:] == [SECTOR_YEAR_LINE.format(years="2021"), GROSS_LIMIT, SECTOR_STALE_LINE.format(year="2021")]


@pytest.mark.integration
def test_in_trade_the_two_margins_are_compared_and_the_limits_do_not_change():
    result, _llm = run_v2([record(GROSS_CONSTAT_V2, NET_CONSTAT_V2)])
    assert [finding.chiffre for finding in benchmark_findings(result.findings)] == [GROSS_LINE, NET_LINE]
    assert GROSS_LIMIT not in result.answer and GROSS_CODE not in limit_codes(result)


@pytest.mark.integration
def test_without_a_balance_sheet_a_gross_margin_that_the_tool_did_not_give_is_left_out_alone():
    result, llm = run_v1([READ_HOTEL, record(GROSS_CONSTAT_V1, NET_CONSTAT_V1)])
    assert len(llm.calls_of("benchmark")) == 2                                   # the net margin is not asked for again
    assert [finding.texte for finding in benchmark_findings(result.findings)] == [f"{NET_CONSTAT_V1['texte']} {RESERVES[NET]}"]
    assert GROSS_LIMIT in result.answer and result.incomplete is False


@pytest.mark.integration
def test_alone_it_is_refused_and_the_agent_may_have_nothing_else_to_compare():
    result, llm = run_v1([READ_HOTEL, record(GROSS_CONSTAT_V1), text("Pas de marge nette dans les constats.")])
    [_read, refusal] = tool_results(llm.calls_of("benchmark")[2])
    assert GROSS in refusal["erreur"] and len(llm.calls_of("benchmark")) == 3
    assert benchmark_findings(result.findings) == [] and result.incomplete is False


@pytest.mark.integration
def test_the_last_reading_counts_when_the_agent_tries_two_activities():
    result, _llm = run_v1([READ_V1, READ_HOTEL, record(GROSS_CONSTAT_V1, NET_CONSTAT_V1)])
    assert len(benchmark_findings(result.findings)) == 1 and GROSS_LIMIT in result.answer
    result, _llm = run_v1([READ_HOTEL, READ_V1, record(GROSS_CONSTAT_V1)])
    assert len(benchmark_findings(result.findings)) == 1 and GROSS_LIMIT not in result.answer


@pytest.mark.integration
def test_nothing_left_to_compare_calls_no_model_and_the_limits_say_why():
    result, llm = run_v2([record(NET_CONSTAT_V2)], balance_sheet=without(sheet(), "net_income"), naf=typed("55.10Z"))
    assert llm.calls_of("benchmark") == []
    assert result.incomplete is False and benchmark_findings(result.findings) == []
    assert GROSS_LIMIT in result.answer and SECTOR_YEAR_LINE.format(years="2021") not in result.answer


@pytest.mark.integration
def test_nothing_left_to_compare_is_not_a_partial_analysis_when_the_agent_chose_the_activity():
    result, llm = run_v2([READ_HOTEL, text("Aucune comparaison possible.")], balance_sheet=without(sheet(), "net_income"),
                         naf=None, documents={"bilan.pdf": (ROOT / "data" / "bilan.pdf").read_bytes()})
    assert len(llm.calls_of("benchmark")) == 2                                   # not asked again
    assert result.incomplete is False and benchmark_findings(result.findings) == []


@pytest.mark.integration
def test_a_margin_that_can_be_compared_is_still_asked_for_again():
    result, llm = run_v2([READ_HOTEL, text("Fini."), READ_HOTEL, record(NET_CONSTAT_V2)], naf=None,
                         documents={"bilan.pdf": (ROOT / "data" / "bilan.pdf").read_bytes()})
    assert len(llm.calls_of("benchmark")) == 4
    assert [finding.chiffre for finding in benchmark_findings(result.findings)] == [NET_LINE]


@pytest.mark.integration
@pytest.mark.parametrize(("read", "complete"), [(READ_HOTEL, True), (READ_V1, False)])
def test_without_a_balance_sheet_silence_is_accepted_outside_trade_only(read, complete):
    """The code does not know whether the Bilan gave a net margin: nothing may be left to compare."""
    spec = bench_spec()
    llm = RoutedFakeLLM([spec], orchestrator=[text("x")], benchmark=[read, text("Pas de marge nette dans les constats."), text("Rien.")])
    state = RunState(findings=[GROWTH_FINDING])
    AgentTool(spec, llm, state).execute({"mission": "Compare"})
    assert state.agent_outcomes["benchmark"] is complete


# --- 4. the limit: its code, its place, the contract -------------------------------------------------------


@pytest.mark.unit
def test_the_reading_says_whether_the_gross_margin_is_compared():
    assert reading_from_result(sector_tool().func("55.10Z", 5000000)).gross_margin is False
    assert reading_from_result(reading()).gross_margin is True
    assert SectorReading("2021", "2026-12-27", "source", True).gross_margin is True


@pytest.mark.contract
def test_the_limit_has_its_code_also_after_a_reload():
    limits = AnalysisLimits(sector_reading=SectorReading("2021", "2026-12-27", "source", True, gross_margin=False))
    assert limits_sentences(limits) == [GROSS_LIMIT]                             # said without any finding
    assert limits_v2([GROSS_LIMIT], []) == [{"code": GROSS_CODE, "text": GROSS_LIMIT}]
    assert "« Marge brute non comparée au secteur : … »" in (ROOT / "docs" / "API_CONTRACT.md").read_text(encoding="utf-8")


@pytest.mark.contract
def test_the_decision_gives_the_two_rules_and_their_figures():
    decision = DECISION.read_text(encoding="utf-8")
    for expected in ("BEN-07", "1.21", "1.54", "3.13", "0.5 point", "45", "46", "47", "4726", "ratios_inpi_bce_sectors"):
        assert expected in decision, expected
