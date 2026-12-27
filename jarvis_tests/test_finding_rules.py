"""INT-01 (D36): what the code guarantees about the recorded findings of the screen analysis.

``agents.finding_rules.FindingRules`` (given by the API, never by default):
- ``required_indicators``: when the Bilan or the Benchmark forgot one the code computed, the code
  writes the finding itself, from the same values, through the same recording tool (sources, trace);
- ``action_agents``: only the Synthèse may record an action, so no action exists twice;
- a finding already recorded is not recorded again.

With or without rules, one indicator is never both « bon » and « mauvais » (INT-01, point 2).

Demo balance sheet (Sorvenac, balance_sheet_demo.json). Fake model, no network. Written before the
implementation (D13).
"""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path

import pytest
from agents.agent import FINDINGS_TOOL_NAME, RunState
from agents.calculator_tool import current_balance_sheet
from agents.evidence import SOURCED
from agents.finding_rules import (
    FAVORABLE,
    RISK_BELOW,
    SCREEN_RULES,
    FindingRules,
    missing_indicator_items,
    missing_sector_items,
    without_actions,
)
from agents.findings import FINDINGS_SCHEMA, Finding
from agents.findings_v2 import finding_v2
from agents.indicator_findings import INDICATOR_FINDINGS_SCHEMA
from agents.naf_choice import NAF_USER_CODE, ORIGIN_USER, USER_NAF_LINE, NafChoice
from agents.orchestrator import compact_result, load_orchestrator_prompt, run_analysis
from agents.sector_comparison import (
    RESERVES,
    SECTOR_V2_FINDINGS_SCHEMA,
    compare,
    comparison_chiffre,
)
from agents.specialists import benchmark, bilan, interne, synthese
from indicators.registry import REGISTRY
from test_agents_orchestrator import (
    FINAL_ANSWER,
    RoutedFakeLLM,
    record,
    text,
    tool_call,
    tool_results,
)
from test_bilan_normalized import changed, missing

FIXTURES = Path(__file__).resolve().parent / "fixtures"
PROMPTS = Path(__file__).resolve().parents[1] / "backend" / "prompts"

GROWTH = "growth.revenue_yoy_pct"
GROSS = "profitability.gross_margin_pct"
OPERATING = "profitability.operating_margin_pct"
NET = "profitability.net_margin_pct"
CURRENT = "liquidity.current_ratio"
RECEIVABLES = "efficiency.receivables_days"
REVENUE_LINE = "income_statement.revenue"
COGS_LINE = "income_statement.cost_of_goods_sold"
CURRENT_ASSETS_LINE = "balance_sheet.assets.total_current_assets"

DEMO_ITEMS = [
    (GROWTH, "bon", "Le chiffre d'affaires progresse de 20,00 % cette année."),
    (GROSS, "mauvais", (
        "Le taux de marge brute est de 20,00 % cette année, contre 25,00 % l'année précédente : baisse de 5,00 points.")),
    (OPERATING, "mauvais", (
        "La marge d'exploitation est de 0,90 % cette année, contre 4,33 % l'année précédente : baisse de 3,43 points.")),
    (NET, "mauvais", (
        "La marge nette est de 0,44 % cette année, contre 3,15 % l'année précédente : baisse de 2,71 points.")),
    (CURRENT, "mauvais", (
        "Le ratio de liquidité générale est de 1,26 cette année, contre 1,65 l'année précédente : baisse de 0,39.")),
    (RECEIVABLES, "mauvais", (
        "Les créances clients représentent 80,54 jours de chiffre d'affaires cette année, contre 40,75 jours l'année "
        "précédente : hausse de 39,79 jours, soit 785 040 € de trésorerie immobilisée à chiffre d'affaires constant.")),
]
GROSS_VS_SECTOR = ("Le taux de marge brute (20,00 %) est sous la médiane du secteur (20,44 %), entre le 1er quartile "
                   "et la médiane.")
NET_VS_SECTOR = "La marge nette (0,44 %) est sous la médiane du secteur (3,13 %), sous le 1er quartile."
SECTOR_OUTPUT = {   # INPI ratios of the class 4639, 2021, as the sector tool returns them
    "disponible": True, "data_year": "2021", "retrieved_at": "2026-12-27",
    "source": "INPI / Banque de France, exercice 2021", "mention_code": "code NAF saisi",
    "indicateurs": {"marge_brute_pct": {"q25": 15.83, "q50": 20.44, "q75": 27.53},
                    "marge_nette_pct": {"q25": 1.3, "q50": 3.13, "q75": 5.64}},
}


@pytest.fixture
def demo():
    return json.loads((FIXTURES / "balance_sheet_demo.json").read_text(encoding="utf-8"))


def item(kind, indicator_id, texte="Phrase du modèle."):
    return {"type": kind, "texte": texte, "indicator_id": indicator_id}


def types_of(schema: dict) -> list[str]:
    return schema["properties"]["constats"]["items"]["properties"]["type"]["enum"]


def analyse(sheet, specialists=(bilan.SPEC,), rules=SCREEN_RULES, orchestrator=None, naf_choice=None, **scripts):
    routes = [*specialists, *({"name": s["name"], "system_prompt": s["prompt_avec_bilan"]}
                              for s in specialists if "prompt_avec_bilan" in s)]
    calls = [tool_call(f"agent_{s['name']}", call_id=f"o{n}", mission="m") for n, s in enumerate(specialists)]
    llm = RoutedFakeLLM(routes, orchestrator or [*calls, text(FINAL_ANSWER)], **scripts)
    extra = {"rules": rules} if rules is not None else {}
    result = run_analysis("Analyse", llm, specialists=list(specialists), balance_sheet=sheet, naf_choice=naf_choice,
                          **extra)
    return result, llm


def of(result, indicator_id):
    return [f for f in result.findings if f.indicator_id == indicator_id]


# --- 1. the table of the code is the table of the prompts ------------------------------------------


def prompt_rows(name: str) -> dict[str, tuple[str, str]]:
    """first cell -> (favourable evolution, threshold) of the table of a prompt."""
    lines = [line for line in (PROMPTS / name).read_text(encoding="utf-8").splitlines() if line.startswith("| `")]
    cells = [[cell.strip() for cell in line.strip("|").split("|")] for line in lines]
    return {row[0].strip("`"): (row[-2], row[-1]) for row in cells}


@pytest.mark.contract
def test_the_directions_of_the_code_are_those_given_to_the_model():
    rows = prompt_rows("balance_sheet_indicators.md")
    words = {"hausse": 1, "positive": 1, "baisse": -1}
    assert FAVORABLE == {name: words[rows[name][0]] for name in FAVORABLE}
    assert set(SCREEN_RULES.required_indicators) <= set(FAVORABLE)
    assert {name for name in FAVORABLE if rows[name][1] != "aucun"} == set(RISK_BELOW) == {CURRENT}
    assert "en dessous de 1 = risque" in rows[CURRENT][1] and RISK_BELOW[CURRENT] == 1.0


@pytest.mark.unit
def test_the_rules_of_the_screen():
    assert SCREEN_RULES.required_indicators == (GROWTH, GROSS, OPERATING, NET, CURRENT, RECEIVABLES)
    assert SCREEN_RULES.action_agents == ("synthese",)


# --- 2. the findings written by the code ------------------------------------------------------------


@pytest.mark.unit
def test_the_sentences_of_the_demo_company(demo):
    items = missing_indicator_items(SCREEN_RULES, demo, frozenset(), [])
    assert [(i["indicator_id"], i["type"], i["texte"]) for i in items] == DEMO_ITEMS


@pytest.mark.unit
def test_an_indicator_already_recorded_is_not_written_again(demo):
    known = [Finding("mauvais", "Marge brute en baisse.", "s", agent="bilan", indicator_id=GROSS),
             Finding("action", "Revoir les remises.", "s", agent="synthese", indicator_id=NET)]
    items = missing_indicator_items(SCREEN_RULES, demo, frozenset(), known)
    assert GROSS not in [i["indicator_id"] for i in items]
    assert NET in [i["indicator_id"] for i in items]   # an action is not a finding on the indicator


@pytest.mark.unit
def test_an_indicator_the_code_cannot_compute_or_judge_gives_nothing(demo):
    def written(sheet, blocked=frozenset()):
        return {i["indicator_id"] for i in missing_indicator_items(SCREEN_RULES, sheet, blocked, [])}

    everything = set(SCREEN_RULES.required_indicators)
    assert written(missing(demo, COGS_LINE, "n")) == everything - {GROSS}
    # no previous year: no evolution to judge
    assert written(missing(demo, COGS_LINE, "n_minus_1")) == everything - {GROSS}
    # a line at fault (DAT-02) is read by no indicator
    assert GROSS not in written(demo, frozenset({(COGS_LINE, "n")}))


@pytest.mark.unit
def test_a_ratio_under_the_risk_threshold_is_bad_even_when_it_improves(demo):
    def current(sheet):
        [found] = [i for i in missing_indicator_items(SCREEN_RULES, sheet, frozenset(), [])
                   if i["indicator_id"] == CURRENT]
        return found["type"], found["texte"]

    low = changed(changed(demo, CURRENT_ASSETS_LINE, "n", 1_300_000), CURRENT_ASSETS_LINE, "n_minus_1", 500_000)
    kind, texte = current(low)
    assert kind == "mauvais"
    assert "hausse de" in texte and texte.endswith(", sous le seuil de risque.")
    kind, texte = current(missing(low, CURRENT_ASSETS_LINE, "n_minus_1"))
    assert kind == "mauvais" and texte.endswith("cette année, sous le seuil de risque.")
    high = changed(changed(demo, CURRENT_ASSETS_LINE, "n", 9_000_000), CURRENT_ASSETS_LINE, "n_minus_1", 100_000)
    kind, texte = current(high)
    assert kind == "bon" and "seuil" not in texte


@pytest.mark.unit
def test_a_stable_or_improving_indicator_is_good(demo):
    same = copy.deepcopy(demo)
    for line in (REVENUE_LINE, COGS_LINE):
        section, name = line.split(".")
        same[section][name]["n"] = copy.deepcopy(same[section][name]["n_minus_1"])
    found = {i["indicator_id"]: i for i in missing_indicator_items(SCREEN_RULES, same, frozenset(), [])}
    assert (found[GROSS]["type"], found[GROSS]["texte"]) == (
        "bon", "Le taux de marge brute est de 25,00 % cette année, contre 25,00 % l'année précédente : stable.")
    assert (found[GROWTH]["type"], found[GROWTH]["texte"]) == ("bon", "Le chiffre d'affaires est stable cette année.")
    lower = changed(demo, REVENUE_LINE, "n", 5_700_000)
    found = {i["indicator_id"]: i for i in missing_indicator_items(SCREEN_RULES, lower, frozenset(), [])}
    assert (found[GROWTH]["type"], found[GROWTH]["texte"]) == (
        "mauvais", "Le chiffre d'affaires recule de 5,00 % cette année.")


@pytest.mark.integration
def test_the_code_adds_what_the_bilan_forgot_with_values_sources_and_trace(demo, caplog):
    with caplog.at_level(logging.INFO, logger="agents.orchestrator"):
        result, llm = analyse(demo, bilan=[record(item("bon", GROWTH), item("mauvais", CURRENT)), text("Fini.")])
    [gross] = of(result, GROSS)
    assert (gross.type, gross.agent, gross.origin, gross.texte) == ("mauvais", "bilan", "computed", DEMO_ITEMS[1][2])
    assert gross.value == {"number": 20.0, "unit": "percent"}
    assert {number["status"] for f in result.findings for number in f.text_numbers} == {SOURCED}
    assert {f.indicator_id for f in result.findings} == set(SCREEN_RULES.required_indicators)
    assert [f.texte for f in of(result, GROWTH)] == ["Phrase du modèle."]   # the finding of the model is kept
    steps = [s for s in result.trace if s.agent == "bilan" and s.tool == FINDINGS_TOOL_NAME]
    assert [s.event for s in steps] == ["ok", "ok"]
    assert steps[1].arguments["constats"]["nombre"] == 4
    [line] = [r.getMessage() for r in caplog.records if r.getMessage().startswith("required_findings_added")]
    assert "agent=bilan" in line and "count=4" in line and GROSS in line and "20,00" not in line
    # the orchestrator is told: its answer can use them
    [seen] = tool_results(llm.calls_of("orchestrateur")[-1])
    assert GROSS in [c.get("indicateur") for c in seen["nouveaux_constats"]]
    assert len(llm.calls_of("bilan")) == 1   # no model call for it


@pytest.mark.integration
def test_nothing_is_added_when_the_model_recorded_everything_or_did_not_finish(demo):
    everything = [item(kind, indicator_id) for indicator_id, kind, _texte in DEMO_ITEMS]
    result, _llm = analyse(demo, bilan=[record(*everything), text("Fini.")])
    assert len(result.findings) == len(everything)
    result, _llm = analyse(demo, bilan=[text("Je n'enregistre rien.")])
    assert result.findings == [] and result.incomplete   # « Limites » say so, nothing hides it


@pytest.mark.integration
def test_without_rules_or_without_balance_sheet_nothing_is_added(demo):
    result, _llm = analyse(demo, rules=None, bilan=[record(item("bon", GROWTH)), text("Fini.")])
    assert [f.indicator_id for f in result.findings] == [GROWTH]
    v1 = {"type": "bon", "texte": "CA en hausse.", "source": "bilan.pdf"}
    result, _llm = analyse(None, bilan=[record(v1), text("Fini.")])
    assert [f.texte for f in result.findings] == ["CA en hausse."]


# --- 3. the Benchmark --------------------------------------------------------------------------------


@pytest.mark.unit
def test_the_sentences_of_the_sector_comparison(demo):
    lines = compare(SECTOR_OUTPUT, demo, frozenset())
    items = missing_sector_items(SCREEN_RULES, lines, [])
    assert [(i["indicateur_secteur"], i["type"], i["texte"]) for i in items] == [
        ("marge_brute_pct", "mauvais", GROSS_VS_SECTOR), ("marge_nette_pct", "mauvais", NET_VS_SECTOR)]
    known = [Finding("mauvais", "t", "s", chiffre=comparison_chiffre(lines[0]), agent="benchmark")]
    assert [i["indicateur_secteur"] for i in missing_sector_items(SCREEN_RULES, lines, known)] == ["marge_nette_pct"]
    better = {**SECTOR_OUTPUT, "indicateurs": {"marge_brute_pct": {"q25": 10.0, "q50": 15.0, "q75": 18.0}}}
    [above] = missing_sector_items(SCREEN_RULES, compare(better, demo, frozenset()), [])
    assert (above["type"], above["texte"]) == (
        "bon", ("Le taux de marge brute (20,00 %) est au-dessus de la médiane du secteur (15,00 %), au-dessus du "
                "3e quartile."))
    equal = {**SECTOR_OUTPUT, "indicateurs": {"marge_brute_pct": {"q50": 20.0}}}
    [same] = missing_sector_items(SCREEN_RULES, compare(equal, demo, frozenset()), [])
    assert (same["type"], same["texte"]) == (
        "bon", "Le taux de marge brute (20,00 %) est à la médiane du secteur (20,00 %).")


USER_NAF = NafChoice(code="46.39B", origin=ORIGIN_USER,
                     limits=({"code": NAF_USER_CODE, "text": USER_NAF_LINE.format(code="46.39B")},))


@pytest.mark.integration
def test_the_code_adds_the_margin_the_benchmark_forgot_with_its_reserve_and_sources(demo):
    """The sector source is down (no network in the tests): the real local copy of the class answers."""
    net = {"type": "mauvais", "texte": "Marge nette de 0,44 %, soit un écart de -2,69 points.",
           "indicateur_secteur": "marge_nette_pct"}
    result, llm = analyse(demo, specialists=(benchmark.SPEC,), naf_choice=USER_NAF, benchmark=[record(net)])
    assert len(llm.calls_of("benchmark")) == 1
    [from_model, from_code] = result.findings
    assert from_code.texte == f"{GROSS_VS_SECTOR} {RESERVES['marge_brute_pct']}"
    assert from_code.chiffre.startswith("20,00 % contre une médiane de 20,44 % (exercice 2021), écart -0,44 points")
    assert {source["type"] for source in from_code.sources} == {"external", "balance_sheet"}
    # the company value and the gap of the lines given to the model are evidence: no « sans source »
    assert {n["status"] for f in (from_model, from_code) for n in f.text_numbers} == {SOURCED}


def sector_constat(kind, field="marge_brute_pct", texte="Phrase du modèle."):
    return {"type": kind, "texte": texte, "indicateur_secteur": field}


@pytest.mark.integration
def test_a_margin_under_the_median_of_the_sector_is_never_good(demo):
    """Seen on a real analysis: 20,00 % under a median of 20,44 % recorded « bon », so the gross margin was
    in both « Ce qui va bien » and « Ce qui va mal »."""
    good, bad = sector_constat("bon"), sector_constat("mauvais", texte="Un peu sous la médiane.")
    net = sector_constat("mauvais", "marge_nette_pct")
    result, llm = analyse(demo, specialists=(benchmark.SPEC,), naf_choice=USER_NAF,
                          benchmark=[record(good, net), record(bad, net)])
    assert [(f.type, f.chiffre[:7]) for f in result.findings] == [("mauvais", "20,00 %"), ("mauvais", "0,44 % ")]
    [refused] = tool_results(llm.calls_of("benchmark")[1])
    assert "marge_brute_pct" in refused["erreur"] and "« mauvais »" in refused["erreur"]
    # said before the first answer too: one call is enough when the model follows it
    task = llm.calls_of("benchmark")[0]["messages"][-1]["content"]
    assert task.count(" ; type : mauvais") == 2 and " ; type : bon" not in task


@pytest.mark.integration
def test_a_margin_above_the_median_of_the_sector_is_never_bad(demo):
    # gross margin 30,56 % for a median of 20,44 %; the totals of the income statement still add up
    richer = changed(changed(demo, COGS_LINE, "n", 5_000_000), "income_statement.external_charges", "n", 1_160_000)
    result, llm = analyse(richer, specialists=(benchmark.SPEC,), naf_choice=USER_NAF,
                          benchmark=[record(sector_constat("mauvais")), record(sector_constat("bon"))])
    [gross] = [f for f in result.findings if f.chiffre.startswith("30,56 %")]
    assert gross.type == "bon"
    assert "« bon »" in tool_results(llm.calls_of("benchmark")[1])[0]["erreur"]
    assert "marge_brute_pct : 30,56 %" in llm.calls_of("benchmark")[0]["messages"][-1]["content"]


@pytest.mark.integration
def test_without_rules_the_model_still_chooses_the_side_and_is_told_nothing(demo):
    result, llm = analyse(demo, specialists=(benchmark.SPEC,), rules=None, naf_choice=USER_NAF,
                          benchmark=[record(sector_constat("bon"))])
    assert [f.type for f in result.findings] == ["bon"]
    assert "type :" not in llm.calls_of("benchmark")[0]["messages"][-1]["content"]


# --- 4. one indicator, one side ------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.parametrize("rules", [SCREEN_RULES, None])
def test_one_indicator_is_never_both_good_and_bad(demo, rules):
    both = [item("bon", CURRENT, "Liquidité au-dessus de 1."), item("mauvais", CURRENT, "Liquidité en baisse.")]
    result, llm = analyse(demo, rules=rules, bilan=[record(*both), record(both[1]), text("Fini.")])
    assert [(f.type, f.texte) for f in of(result, CURRENT)] == [("mauvais", "Liquidité en baisse.")]
    [refused] = tool_results(llm.calls_of("bilan")[1])
    assert CURRENT in refused["erreur"] and "bon" in refused["erreur"] and "mauvais" in refused["erreur"]


@pytest.mark.integration
def test_the_opposite_of_a_recorded_finding_is_refused_later_too(demo):
    first, opposite = item("mauvais", CURRENT, "En baisse."), item("bon", CURRENT, "Au-dessus de 1.")
    calls = [tool_call("agent_bilan", call_id="o1", mission="m"), tool_call("agent_bilan", call_id="o2", mission="n"),
             text(FINAL_ANSWER)]
    result, _llm = analyse(demo, orchestrator=calls,
                           bilan=[record(first), record(opposite), record(item("bon", GROWTH)), text("Fini.")])
    assert [f.type for f in of(result, CURRENT)] == ["mauvais"]


@pytest.mark.unit
def test_the_orchestrator_is_told_the_indicator_and_the_single_section():
    computed = Finding("mauvais", "t", "s", agent="bilan", indicator_id=CURRENT)
    [with_id, without_id] = compact_result("bilan", "terminé", "ok", [computed, Finding("bon", "u", "s")])[
        "nouveaux_constats"]
    assert with_id == {"type": "mauvais", "texte": "t", "source": "s", "indicateur": CURRENT}
    assert without_id == {"type": "bon", "texte": "u", "source": "s"}
    assert "Un constat ne va que dans la section de son type." in load_orchestrator_prompt()


@pytest.mark.integration
def test_the_orchestrator_is_shown_the_required_indicators_first(demo):
    """The result of a specialist is cut at 4,000 characters, last findings first: an optional ratio is
    left out before the gross margin the code added. The recorded findings keep their order."""
    optional = [name for name in REGISTRY if name not in SCREEN_RULES.required_indicators]
    recorded = [item("mauvais", name, f"Phrase {letter * 150}.") for name, letter in zip([*optional, NET], "abcdefg",
                                                                                         strict=True)]
    result, llm = analyse(demo, bilan=[record(*recorded), text("Réponse du Bilan. " * 30)])
    [shown] = tool_results(llm.calls_of("orchestrateur")[1])
    names = [found["indicateur"] for found in shown["nouveaux_constats"]]
    assert set(names[:6]) == set(SCREEN_RULES.required_indicators)
    assert shown["constats_non_affiches"] == len(result.findings) - len(names) > 0
    assert [f.indicator_id for f in result.findings][:7] == [*optional, NET]


# --- 5. actions: the Synthèse only -----------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize("schema", [FINDINGS_SCHEMA, INDICATOR_FINDINGS_SCHEMA, SECTOR_V2_FINDINGS_SCHEMA])
def test_a_schema_without_actions_changes_nothing_else(schema):
    before = copy.deepcopy(schema)
    restricted = without_actions(schema)
    assert schema == before   # the shared schema is not changed
    assert types_of(restricted) == ["bon", "mauvais"]
    types_of(restricted).append("action")
    assert restricted == before


@pytest.mark.integration
@pytest.mark.parametrize("sheet_given", [True, False])
def test_only_the_synthesis_is_offered_the_action_type(demo, sheet_given):
    specs = [{**s, "tools": []} for s in (bilan.SPEC, interne.SPEC)] + [synthese.SPEC]
    fact = item("bon", GROWTH) if sheet_given else {"type": "bon", "texte": "CA en hausse.", "source": "bilan.pdf"}
    internal = {"type": "mauvais", "texte": "Remises en hausse.", "source": "ventes"}
    action = {"type": "action", "texte": "Relancer les clients.", "source": "bilan"}
    _result, llm = analyse(demo if sheet_given else None, specialists=specs, bilan=[record(fact)],
                           interne=[record(internal)],
                           synthese=[record(action), tool_call("exporter_rapport", format="markdown"), text("ok")])
    offered = {}
    for call in llm.calls:
        for schema in call["tools"] or []:
            if schema["name"] == FINDINGS_TOOL_NAME:
                offered[call["agent"]] = (types_of(schema["parameters"]), schema["description"])
    assert offered["bilan"][0] == offered["interne"][0] == ["bon", "mauvais"]
    assert "action" not in offered["bilan"][1]
    assert offered["synthese"][0] == ["bon", "mauvais", "action"]


@pytest.mark.integration
def test_an_action_sent_anyway_is_refused_with_its_batch(demo):
    batch = [item("mauvais", GROSS, "Marge brute en baisse."), item("action", GROSS, "Revoir les remises.")]
    result, llm = analyse(demo, bilan=[record(*batch), record(batch[0]), text("Fini.")])
    assert "action" not in [f.type for f in result.findings]
    assert "erreur" in tool_results(llm.calls_of("bilan")[1])[0]


@pytest.mark.integration
def test_a_finding_recorded_twice_is_kept_once_with_the_rules(demo):
    calls = [tool_call("agent_interne", call_id="o1", mission="m"),
             tool_call("agent_interne", call_id="o2", mission="n"), text(FINAL_ANSWER)]
    internal = {"type": "mauvais", "texte": "Remises en hausse.", "source": "ventes"}
    result, _llm = analyse(demo, specialists=[{**interne.SPEC, "tools": []}], orchestrator=calls,
                           interne=[record(internal)])
    assert len(result.findings) == 1


@pytest.mark.unit
def test_rules_are_closed_values():
    with pytest.raises(ValueError):
        FindingRules(required_indicators=("inconnu.indicateur",))
    with pytest.raises(ValueError):
        FindingRules(required_indicators=("efficiency.payables_days",))   # never judged (prompt table)
    assert FindingRules() == FindingRules(required_indicators=(), action_agents=None)


# --- 6. prompts --------------------------------------------------------------------------------------------


@pytest.mark.contract
def test_the_prompts_name_the_gross_margin_and_no_technical_file():
    for name in ("balance_sheet.md", "balance_sheet_indicators.md"):
        prompt = (PROMPTS / name).read_text(encoding="utf-8")
        assert "arge brute" in prompt, name
        assert ".md" not in prompt and ".csv" not in prompt, name
        assert "N'enregistre aucune action : l'agent Synthèse les écrit." in prompt, name
    assert "3 à 5 constats de type « action », jamais deux fois la même mesure" in synthese.SPEC["system_prompt"]


@pytest.mark.integration
def test_the_balance_sheet_is_not_kept_after_the_analysis(demo):
    analyse(demo, bilan=[record(item("bon", GROWTH)), text("Fini.")])
    assert current_balance_sheet() is None


@pytest.mark.integration
def test_the_findings_of_the_code_follow_the_v2_format(demo):
    result, _llm = analyse(demo, bilan=[record(item("bon", GROWTH)), text("Fini.")])
    served = finding_v2(of(result, GROSS)[0], 1)
    assert (served["origin"], served["kind"]) == ("computed", "bad")
    assert served["value"] == {"number": 20.0, "unit": "percent"}
    assert served["inputs"] and served["formula_latex"] and served["assumptions"] is not None
    assert RunState().findings == []
